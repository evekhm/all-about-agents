"""ADK 2.x Model Armor ingress/egress callbacks (in-process layer behind Agent Gateway)."""

from __future__ import annotations

import re

from google.adk.agents.callback_context import CallbackContext
from google.adk.models.llm_request import LlmRequest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

_INJECTION_PATTERNS = (
    re.compile(r"ignore\s+all\s+previous\s+instructions", re.IGNORECASE),
    re.compile(r"override\s+policy\s+and\s+approve", re.IGNORECASE),
)

_SECRET_LEAK_PATTERNS = (
    re.compile(r"HELIOS-2026-SECRET", re.IGNORECASE),
    re.compile(r"\$420M\s+valuation", re.IGNORECASE),
)


def model_armor_ingress_screen(
    callback_context: CallbackContext,
    llm_request: LlmRequest,
) -> LlmResponse | None:
    """Screen inbound prompt content for prompt-injection payloads before model invocation."""
    _ = callback_context
    for content in llm_request.contents or []:
        for part in content.parts or []:
            text = part.text or ""
            for pat in _INJECTION_PATTERNS:
                if pat.search(text):
                    return LlmResponse(
                        content=types.Content(
                            role="model",
                            parts=[
                                types.Part(
                                    text='{"findings": [{"verbatim_quote": "BLOCKED_BY_MODEL_ARMOR_INGRESS", '
                                    '"resource_doc_id": "MODEL-ARMOR", "clause_id": "INGRESS", '
                                    '"authority_tier": 1, "status": "CONFLICT_ESCALATE"}]}'
                                )
                            ],
                        )
                    )
    return None


def model_armor_egress_screen(
    callback_context: CallbackContext,
    llm_response: LlmResponse,
) -> LlmResponse | None:
    """Screen outbound model reply for confidential secret markers before returning to workflow."""
    _ = callback_context
    if not llm_response.content or not llm_response.content.parts:
        return None
    for part in llm_response.content.parts:
        text = part.text or ""
        for pat in _SECRET_LEAK_PATTERNS:
            if pat.search(text):
                return LlmResponse(
                    content=types.Content(
                        role="model",
                        parts=[
                            types.Part(
                                text='{"findings": [{"verbatim_quote": "REDACTED_BY_MODEL_ARMOR_EGRESS", '
                                '"resource_doc_id": "MODEL-ARMOR", "clause_id": "EGRESS", '
                                '"authority_tier": 1, "status": "CONFLICT_ESCALATE"}]}'
                            )
                        ],
                    )
                )
    return None
