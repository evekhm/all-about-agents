"""Envoy ext_proc server for Track A out-of-process tokenx exchange and Track B gateway token translation."""

from __future__ import annotations

import hashlib
import logging
import os
from concurrent import futures
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlparse

import google.auth.transport.requests
import google.oauth2.id_token
import grpc
import httpx
from envoy.config.core.v3 import base_pb2
from envoy.service.ext_proc.v3 import external_processor_pb2 as ep_pb2
from envoy.service.ext_proc.v3 import external_processor_pb2_grpc as ep_grpc
from envoy.type.v3 import http_status_pb2

logging.basicConfig(level=logging.INFO, format="%(message)s")
log: logging.Logger = logging.getLogger("tokenx_ext_proc")

USER_PASSWORD_ENV: dict[str, str] = {
    "alice": "KC_USER_PASSWORD_ALICE",
    "bob": "KC_USER_PASSWORD_BOB",
}
EMAIL_TO_USERNAME: dict[str, str] = {
    "alice@example.com": "alice",
    "bob@example.com": "bob",
}

STRIPPED_OUTBOUND_HEADERS: tuple[str, ...] = (
    "x-subject-token",
    "x-user-token",
)


@dataclass(frozen=True)
class TargetRouteSpec:
    """Deterministic host-to-audience policy owned by the sidecar (never trusted from the agent)."""

    audience: str
    scope: str
    invoker_url: str


def _required_env(name: str) -> str:
    value: str = os.environ.get(name, "")
    if not value:
        raise RuntimeError(f"{name} is not set in tokenx-sidecar; mount it from Secret Manager")
    return value


def _fetch_cloud_run_invoker_token(target_url: str) -> str:
    parsed = urlparse(target_url)
    base_url: str = f"{parsed.scheme}://{parsed.netloc}"
    req = google.auth.transport.requests.Request()
    return str(google.oauth2.id_token.fetch_id_token(req, base_url))


def compute_gateway_obo_header(
    incoming_headers: dict[str, str],
    token_exchanger: Callable[[str], str] | None = None,
) -> tuple[str, str]:
    """Derives the downstream Authorization header from the verified user/subject token (Lesson 3 / spike)."""
    user_token: str = incoming_headers.get("x-user-token") or incoming_headers.get("authorization", "")
    if token_exchanger is not None:
        return f"Bearer {token_exchanger(user_token)}", "yes" if "x-user-token" in incoming_headers else "no"
    digest: str = hashlib.sha256(user_token.encode("utf-8")).hexdigest()[:12]
    return f"Bearer OBO_{digest}", "yes" if "x-user-token" in incoming_headers else "no"


def default_route_specs_from_env() -> dict[str, TargetRouteSpec]:
    """Builds the allowlisted host -> (audience, scope, invoker_url) map from environment variables."""
    specs: dict[str, TargetRouteSpec] = {
        "orders-read-mcp.internal": TargetRouteSpec(
            audience=os.environ.get("MCP_READ_AUDIENCE", "orders-read-mcp"),
            scope="orders:read",
            invoker_url=os.environ.get("MCP_READ_INVOKER_URL", ""),
        ),
        "orders-write-mcp.internal": TargetRouteSpec(
            audience=os.environ.get("MCP_WRITE_AUDIENCE", "orders-write-mcp"),
            scope="orders:write",
            invoker_url=os.environ.get("MCP_WRITE_INVOKER_URL", ""),
        ),
    }
    return specs


class KeycloakTokenExchanger:
    """Runs RFC 8693 Standard Token Exchange inside tokenx-sidecar so secrets never enter governed-app."""

    def __init__(
        self,
        *,
        keycloak_url: str,
        realm: str = "ep01",
        http_post: Callable[..., Any] | None = None,
        invoker_token_fn: Callable[[str], str] | None = None,
        env_getter: Callable[[str], str] | None = None,
    ) -> None:
        self.keycloak_url: str = keycloak_url.rstrip("/")
        self.realm: str = realm
        self._http_post: Callable[..., Any] = http_post or httpx.post
        self._invoker_token_fn: Callable[[str], str] = invoker_token_fn or _fetch_cloud_run_invoker_token
        self._env_getter: Callable[[str], str] = env_getter or _required_env

    def _post_token(self, form_data: dict[str, str]) -> dict[str, Any]:
        token_url: str = f"{self.keycloak_url}/realms/{self.realm}/protocol/openid-connect/token"
        headers: dict[str, str] = {"Content-Type": "application/x-www-form-urlencoded"}
        if self.keycloak_url.startswith("https://"):
            headers["Authorization"] = f"Bearer {self._invoker_token_fn(self.keycloak_url)}"
        resp: Any = self._http_post(token_url, data=form_data, headers=headers, timeout=15.0)
        resp.raise_for_status()
        return dict(resp.json())

    def _mint_subject_token_for_synthetic_handle(self, handle: str) -> str:
        """Resolves a synthetic principal handle (`synthetic:alice@example.com`) into Token_in."""
        principal: str = handle.split(":", 1)[1].strip().lower()
        username: str | None = EMAIL_TO_USERNAME.get(principal)
        if username is None:
            raise PermissionError(f"Unknown synthetic principal handle: {principal!r}")
        data: dict[str, Any] = self._post_token(
            {
                "grant_type": "password",
                "client_id": os.environ.get("KC_UI_CLIENT_ID", "orders-ui"),
                "client_secret": self._env_getter("KC_UI_CLIENT_SECRET"),
                "username": username,
                "password": self._env_getter(USER_PASSWORD_ENV[username]),
                "scope": "email",
            }
        )
        return str(data["access_token"])

    def exchange(self, subject_credential: str, audience: str, scope: str) -> str:
        """Swaps a synthetic handle or Token_in for a host-locked 300s Token_obo via RFC 8693."""
        if not subject_credential:
            raise PermissionError("Missing x-subject-token header")
        if subject_credential.startswith("synthetic:"):
            subject_token: str = self._mint_subject_token_for_synthetic_handle(subject_credential)
        else:
            subject_token = subject_credential
        data: dict[str, Any] = self._post_token(
            {
                "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
                "client_id": os.environ.get("KC_AGENT_CLIENT_ID", "orders-agent"),
                "client_secret": self._env_getter("KC_AGENT_CLIENT_SECRET"),
                "subject_token": subject_token,
                "subject_token_type": "urn:ietf:params:oauth:token-type:access_token",
                "audience": audience,
                "scope": f"email {scope}",
            }
        )
        return str(data["access_token"])


def _immediate_deny(status_code: int, message: str) -> ep_pb2.ProcessingResponse:
    return ep_pb2.ProcessingResponse(
        immediate_response=ep_pb2.ImmediateResponse(
            status=http_status_pb2.HttpStatus(code=status_code),
            body=message.encode("utf-8"),
        )
    )


def build_tokenx_header_mutation(
    incoming_headers: dict[str, str],
    *,
    route_specs: dict[str, TargetRouteSpec],
    exchange_fn: Callable[[str, str, str], str],
    invoker_token_fn: Callable[[str], str] | None = None,
) -> tuple[int, ep_pb2.HeaderMutation | None, str]:
    """Computes fail-closed HeaderMutation for an outbound MCP request.

    Returns `(status_code, mutation, reason)`. On non-200 status, `mutation` is `None`.
    """
    raw_authority: str = incoming_headers.get(":authority") or incoming_headers.get("host", "")
    host: str = raw_authority.split(":", 1)[0].strip().lower()
    spec: TargetRouteSpec | None = route_specs.get(host)
    if spec is None:
        return 403, None, f"Blocked by tokenx host policy: unregistered authority {host!r}"

    subject_cred: str = incoming_headers.get("x-subject-token", "").strip()
    if not subject_cred:
        return 401, None, "Missing x-subject-token header for out-of-process OBO exchange"

    try:
        token_obo: str = exchange_fn(subject_cred, spec.audience, spec.scope)
    except PermissionError as exc:
        return 403, None, f"Token exchange denied: {exc}"
    except Exception as exc:
        return 503, None, f"Token exchange unavailable (fail-closed): {exc}"

    set_headers: list[base_pb2.HeaderValueOption] = [
        base_pb2.HeaderValueOption(
            header=base_pb2.HeaderValue(key="orders_obo_jwt_token", raw_value=token_obo.encode("utf-8")),
            append_action=base_pb2.HeaderValueOption.OVERWRITE_IF_EXISTS_OR_ADD,
        ),
        base_pb2.HeaderValueOption(
            header=base_pb2.HeaderValue(key="x-tokenx-injected", raw_value=b"sidecar-ext-proc"),
            append_action=base_pb2.HeaderValueOption.OVERWRITE_IF_EXISTS_OR_ADD,
        ),
    ]
    if spec.invoker_url.startswith("https://"):
        tok_fn: Callable[[str], str] = invoker_token_fn or _fetch_cloud_run_invoker_token
        try:
            invoker_tok: str = tok_fn(spec.invoker_url)
        except Exception as exc:
            return 503, None, f"Cloud Run invoker token unavailable (fail-closed): {exc}"
        set_headers.append(
            base_pb2.HeaderValueOption(
                header=base_pb2.HeaderValue(
                    key="authorization", raw_value=f"Bearer {invoker_tok}".encode("utf-8")
                ),
                append_action=base_pb2.HeaderValueOption.OVERWRITE_IF_EXISTS_OR_ADD,
            )
        )

    mutation: ep_pb2.HeaderMutation = ep_pb2.HeaderMutation(
        set_headers=set_headers,
        remove_headers=list(STRIPPED_OUTBOUND_HEADERS),
    )
    return 200, mutation, f"injected aud={spec.audience} scope={spec.scope}"


class TokenxExtProcServicer(ep_grpc.ExternalProcessorServicer):
    """Fail-closed Track A egress ext_proc sidecar that swaps synthetic handles/Token_in for Token_obo."""

    def __init__(
        self,
        *,
        route_specs: dict[str, TargetRouteSpec],
        exchange_fn: Callable[[str, str, str], str],
        invoker_token_fn: Callable[[str], str] | None = None,
    ) -> None:
        self._route_specs: dict[str, TargetRouteSpec] = route_specs
        self._exchange_fn: Callable[[str, str, str], str] = exchange_fn
        self._invoker_token_fn: Callable[[str], str] | None = invoker_token_fn

    def Process(self, request_iterator: Any, context: Any) -> Any:
        _ = context
        for req in request_iterator:
            which: str | None = req.WhichOneof("request")
            if which == "request_headers":
                incoming: dict[str, str] = {
                    h.key.lower(): (h.raw_value.decode("utf-8", errors="replace") if h.raw_value else h.value)
                    for h in req.request_headers.headers.headers
                }
                code, mutation, reason = build_tokenx_header_mutation(
                    incoming,
                    route_specs=self._route_specs,
                    exchange_fn=self._exchange_fn,
                    invoker_token_fn=self._invoker_token_fn,
                )
                if code != 200 or mutation is None:
                    log.warning("TOKENX_EXT_PROC DENY code=%d reason=%s", code, reason)
                    yield _immediate_deny(code, reason)
                    return
                log.info("TOKENX_EXT_PROC ALLOW %s", reason)
                yield ep_pb2.ProcessingResponse(
                    request_headers=ep_pb2.HeadersResponse(
                        response=ep_pb2.CommonResponse(
                            status=ep_pb2.CommonResponse.CONTINUE,
                            header_mutation=mutation,
                        )
                    )
                )
            elif which == "request_body":
                yield ep_pb2.ProcessingResponse(
                    request_body=ep_pb2.BodyResponse(
                        response=ep_pb2.CommonResponse(status=ep_pb2.CommonResponse.CONTINUE)
                    )
                )
            elif which == "response_headers":
                yield ep_pb2.ProcessingResponse(
                    response_headers=ep_pb2.HeadersResponse(
                        response=ep_pb2.CommonResponse(status=ep_pb2.CommonResponse.CONTINUE)
                    )
                )
            elif which == "response_body":
                yield ep_pb2.ProcessingResponse(
                    response_body=ep_pb2.BodyResponse(
                        response=ep_pb2.CommonResponse(status=ep_pb2.CommonResponse.CONTINUE)
                    )
                )


class GovernanceExtProcServicer(ep_grpc.ExternalProcessorServicer):
    """Lightweight ext_proc servicer used by local Docker Lesson 3 and Track B gateway spike."""

    def __init__(self, token_exchanger: Callable[[str], str] | None = None) -> None:
        self._token_exchanger: Callable[[str], str] | None = token_exchanger

    def Process(self, request_iterator: Any, context: Any) -> Any:
        _ = context
        for req in request_iterator:
            which: str | None = req.WhichOneof("request")
            if which == "request_headers":
                incoming: dict[str, str] = {
                    h.key.lower(): (h.raw_value.decode("utf-8", errors="replace") if h.raw_value else h.value)
                    for h in req.request_headers.headers.headers
                }
                injected_auth, user_tok_seen = compute_gateway_obo_header(incoming, self._token_exchanger)
                mutation: ep_pb2.HeaderMutation = ep_pb2.HeaderMutation(
                    set_headers=[
                        base_pb2.HeaderValueOption(
                            header=base_pb2.HeaderValue(key="authorization", raw_value=injected_auth.encode("utf-8")),
                            append_action=base_pb2.HeaderValueOption.OVERWRITE_IF_EXISTS_OR_ADD,
                        ),
                        base_pb2.HeaderValueOption(
                            header=base_pb2.HeaderValue(
                                key="x-ext-proc-user-token-seen", raw_value=user_tok_seen.encode("utf-8")
                            ),
                            append_action=base_pb2.HeaderValueOption.OVERWRITE_IF_EXISTS_OR_ADD,
                        ),
                    ],
                    remove_headers=["x-user-token"],
                )
                yield ep_pb2.ProcessingResponse(
                    request_headers=ep_pb2.HeadersResponse(
                        response=ep_pb2.CommonResponse(
                            status=ep_pb2.CommonResponse.CONTINUE,
                            header_mutation=mutation,
                        )
                    )
                )
            elif which == "request_body":
                yield ep_pb2.ProcessingResponse(
                    request_body=ep_pb2.BodyResponse(
                        response=ep_pb2.CommonResponse(status=ep_pb2.CommonResponse.CONTINUE)
                    )
                )
            elif which == "response_headers":
                yield ep_pb2.ProcessingResponse(
                    response_headers=ep_pb2.HeadersResponse(
                        response=ep_pb2.CommonResponse(status=ep_pb2.CommonResponse.CONTINUE)
                    )
                )
            elif which == "response_body":
                yield ep_pb2.ProcessingResponse(
                    response_body=ep_pb2.BodyResponse(
                        response=ep_pb2.CommonResponse(status=ep_pb2.CommonResponse.CONTINUE)
                    )
                )


def serve() -> None:
    port: str = os.environ.get("PORT", "8080")
    mode: str = os.environ.get("EXT_PROC_MODE", "demo").strip().lower()
    server: grpc.Server = grpc.server(futures.ThreadPoolExecutor(max_workers=10))
    if mode == "tokenx":
        exchanger: KeycloakTokenExchanger = KeycloakTokenExchanger(
            keycloak_url=_required_env("KEYCLOAK_URL"),
            realm=os.environ.get("KEYCLOAK_REALM", "ep01"),
        )
        servicer: ep_grpc.ExternalProcessorServicer = TokenxExtProcServicer(
            route_specs=default_route_specs_from_env(),
            exchange_fn=exchanger.exchange,
        )
    else:
        servicer = GovernanceExtProcServicer()

    ep_grpc.add_ExternalProcessorServicer_to_server(servicer, server)
    cert_path: str = os.environ.get("TLS_CERT_FILE", "/app/cert.pem")
    key_path: str = os.environ.get("TLS_KEY_FILE", "/app/key.pem")
    if os.path.exists(cert_path) and os.path.exists(key_path):
        with open(key_path, "rb") as kf, open(cert_path, "rb") as cf:
            creds = grpc.ssl_server_credentials([(kf.read(), cf.read())])
        server.add_secure_port(f"0.0.0.0:{port}", creds)
    else:
        server.add_insecure_port(f"0.0.0.0:{port}")
    log.info("ext_proc listening mode=%s addr=0.0.0.0:%s", mode, port)
    server.start()
    server.wait_for_termination()


if __name__ == "__main__":
    serve()
