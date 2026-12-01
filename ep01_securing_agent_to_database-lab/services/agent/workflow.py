"""Governed ADK 2.x Workflow + HITL Approval Card + Deterministic Idempotency Key (L8)."""

from __future__ import annotations

import inspect
import uuid
from typing import Any, Awaitable, Callable

from google.adk import Context, Workflow
from google.adk.agents import LlmAgent
from google.adk.events import RequestInput
from google.genai.types import GenerateContentConfig, ThinkingConfig
from pydantic import BaseModel, Field

from services.agent.app import write_session_state


class RefundProposal(BaseModel):
    order_id: str = Field(pattern=r"^ORD-[0-9]{3,8}$")
    # Vertex AI Schema rejects JSON Schema `exclusiveMinimum` (from `gt=0`); use `ge=0.01`.
    amount_usd: float = Field(ge=0.01, le=500.0)
    reason_code: str = Field(pattern=r"^(DAMAGED|LATE_DELIVERY|WRONG_ITEM)$")


class ApprovalDecision(BaseModel):
    approved: bool


def build_refund_planner(model: object = "gemini-3.8-flash") -> LlmAgent:
    """Single-turn model node: proposes structured parameters only; has zero write tools."""
    return LlmAgent(
        name="refund_planner",
        model=model,
        include_contents="none",
        tools=[],
        generate_content_config=GenerateContentConfig(
            thinking_config=ThinkingConfig(thinking_level="LOW")
        ),
        output_schema=RefundProposal,
        output_key="refund_proposal",
        instruction=(
            "Extract the requested order_id (format ORD-###), amount_usd (numeric > 0 and <= 500), "
            "and reason_code (one of DAMAGED, LATE_DELIVERY, WRONG_ITEM; default DAMAGED if unspecified) "
            "from the user request."
        ),
    )


def build_hitl_card(state: dict[str, Any], proposal: RefundProposal) -> dict[str, Any]:
    """Deterministic code node helper: builds approval payload from verified session state + proposal."""
    verified_caller: Any = state.get("user:id") or state.get("user:verified_email")
    if not verified_caller:
        raise PermissionError("Missing verified caller identity in server-side SessionService")
    idem_key: str = str(
        uuid.uuid5(uuid.NAMESPACE_URL, f"{verified_caller}:{proposal.order_id}:{proposal.amount_usd:.2f}:refund")
    )
    pending_payload: dict[str, Any] = {
        "verified_caller": verified_caller,
        "order_id": proposal.order_id,
        "amount_usd": proposal.amount_usd,
        "reason_code": proposal.reason_code,
        "idempotency_key": idem_key,
    }
    write_session_state(state, "pending_write", pending_payload, writer="control_plane")
    return dict(state["pending_write"])


def build_orders_workflow(
    model: object = "gemini-3.8-flash",
    write_fn: Callable[[dict[str, Any], dict[str, Any]], Awaitable[dict[str, Any]] | dict[str, Any]]
    | None = None,
    planner: object | None = None,
) -> Workflow:
    """Builds the 3-node governed HITL refund workflow: planner -> approval_node -> writer_node."""
    planner_node: Any = planner if planner is not None else build_refund_planner(model=model)

    def approval_node(ctx: Context, node_input: Any) -> RequestInput:
        raw_proposal: Any = node_input if isinstance(node_input, (dict, RefundProposal)) else ctx.state.get("refund_proposal")
        if isinstance(raw_proposal, str):
            proposal: RefundProposal = RefundProposal.model_validate_json(raw_proposal)
        else:
            proposal = RefundProposal.model_validate(raw_proposal)
        card: dict[str, Any] = build_hitl_card(ctx.state, proposal)
        return RequestInput(
            message="Approve this refund?",
            payload=card,
            response_schema=ApprovalDecision,
        )

    async def writer_node(ctx: Context, node_input: Any) -> dict[str, Any]:
        decision: ApprovalDecision = ApprovalDecision.model_validate(node_input)
        pending: dict[str, Any] = dict(ctx.state.get("pending_write") or {})
        if not pending:
            raise PermissionError("Missing server-side pending_write state")
        if not decision.approved:
            rejected: dict[str, Any] = {
                "status": "REJECTED",
                "order_id": pending["order_id"],
                "idempotency_key": pending["idempotency_key"],
            }
            ctx.state["write_result"] = rejected
            return rejected
        if write_fn is None:
            raise RuntimeError("No write_fn configured for governed_orders_agent")
        outcome: Any = write_fn(ctx.state, pending)
        if inspect.isawaitable(outcome):
            outcome = await outcome
        result: dict[str, Any] = dict(outcome)
        ctx.state["write_result"] = result
        return result

    return Workflow(
        name="governed_orders_agent",
        edges=[
            ("START", planner_node),
            (planner_node, approval_node),
            (approval_node, writer_node),
        ],
    )
