"""Step 5 MCP ingress guard: Envoy ext_authz verifier (RS256 JWKS + act.sub/aud/scp/TTL) and localhost JWKS proxy."""

from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

import google.auth.transport.requests
import google.oauth2.id_token
import jwt

from services.envoy_sidecar.tokenx_service import validate_obo_claims


class KeycloakJwksCache:
    """Fetches and caches Keycloak's realm JWKS over internal Cloud Run IAM auth."""

    def __init__(self, keycloak_url: str, realm: str = "ep01", ttl_seconds: int = 120) -> None:
        self.base_url: str = keycloak_url.rstrip("/")
        self.realm: str = realm
        self.issuer: str = f"{self.base_url}/realms/{self.realm}"
        self.certs_url: str = f"{self.issuer}/protocol/openid-connect/certs"
        self.ttl_seconds: int = ttl_seconds
        self._lock: threading.Lock = threading.Lock()
        self._fetched_at: float = 0.0
        self._jwks_raw: bytes = b'{"keys":[]}'
        self._keys_by_kid: dict[str, Any] = {}

    def _refresh(self) -> None:
        headers: dict[str, str] = {}
        if self.base_url.startswith("https://"):
            req_auth = google.auth.transport.requests.Request()
            id_tok: str = str(google.oauth2.id_token.fetch_id_token(req_auth, self.base_url))
            headers["Authorization"] = f"Bearer {id_tok}"
        req = urllib.request.Request(self.certs_url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            raw: bytes = resp.read()
        data: dict[str, Any] = json.loads(raw.decode("utf-8"))
        keys_by_kid: dict[str, Any] = {}
        for jwk_dict in data.get("keys", []):
            if jwk_dict.get("use") == "sig" and jwk_dict.get("kty") == "RSA" and "kid" in jwk_dict:
                keys_by_kid[str(jwk_dict["kid"])] = jwt.PyJWK.from_dict(jwk_dict).key
        self._jwks_raw = raw
        self._keys_by_kid = keys_by_kid
        self._fetched_at = time.monotonic()

    def get_jwks_bytes(self) -> bytes:
        with self._lock:
            if time.monotonic() - self._fetched_at > self.ttl_seconds or not self._keys_by_kid:
                self._refresh()
            return self._jwks_raw

    def get_public_key(self, kid: str) -> Any:
        with self._lock:
            if time.monotonic() - self._fetched_at > self.ttl_seconds or kid not in self._keys_by_kid:
                self._refresh()
            if kid not in self._keys_by_kid:
                raise ValueError(f"unknown signing key kid={kid}")
            return self._keys_by_kid[kid]


def verify_and_validate_obo_token(
    token: str,
    *,
    jwks_cache: KeycloakJwksCache,
    expected_audience: str,
    required_scope: str,
    expected_actor_prefix: str = "spiffe://",
) -> tuple[bool, str]:
    """Verifies RS256 signature against Keycloak JWKS, then runs validate_obo_claims."""
    if not token:
        return False, "missing orders_obo_jwt_token header"
    try:
        header: dict[str, Any] = jwt.get_unverified_header(token)
        kid: str = str(header.get("kid", ""))
        key: Any = jwks_cache.get_public_key(kid)
        claims: dict[str, Any] = jwt.decode(
            token,
            key=key,
            algorithms=["RS256"],
            issuer=jwks_cache.issuer,
            options={"verify_aud": False, "verify_exp": False},
        )
    except Exception as exc:
        return False, f"signature/issuer verification failed: {exc}"

    result = validate_obo_claims(
        claims,
        expected_audience=expected_audience,
        required_scope=required_scope,
        expected_actor_prefix=expected_actor_prefix,
    )
    return result.valid, result.reason


def main() -> None:
    keycloak_url: str = os.environ["KEYCLOAK_URL"].rstrip("/")
    realm: str = os.environ.get("KEYCLOAK_REALM", "ep01")
    expected_audience: str = os.environ["EXPECTED_AUDIENCE"]
    required_scope: str = os.environ["REQUIRED_SCOPE"]
    expected_actor_prefix: str = os.environ.get("EXPECTED_ACTOR_PREFIX", "spiffe://")
    token_header: str = os.environ.get("TOKEN_HEADER", "orders_obo_jwt_token")
    jwks_port: int = int(os.environ.get("JWKS_PORT", "9000"))
    authz_port: int = int(os.environ.get("AUTHZ_PORT", "9001"))

    cache: KeycloakJwksCache = KeycloakJwksCache(keycloak_url, realm=realm)
    openid_bytes: bytes = json.dumps(
        {
            "issuer": cache.issuer,
            "jwks_uri": f"http://127.0.0.1:{jwks_port}/jwks.json",
            "id_token_signing_alg_values_supported": ["RS256"],
        }
    ).encode("utf-8")

    class JwksHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/.well-known/openid-configuration":
                self._send(200, openid_bytes)
            elif self.path == "/jwks.json":
                self._send(200, cache.get_jwks_bytes())
            elif self.path == "/healthz":
                self._send(200, b'{"status":"ok"}')
            else:
                self._send(404, b'{"error":"not found"}')

        def _send(self, code: int, body: bytes) -> None:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    class AuthzHandler(BaseHTTPRequestHandler):
        def _handle(self) -> None:
            if self.path == "/healthz":
                self._send(200, b'{"status":"ok"}')
                return
            token: str = self.headers.get(token_header, "")
            if token.lower().startswith("bearer "):
                token = token[7:].strip()
            ok, reason = verify_and_validate_obo_token(
                token,
                jwks_cache=cache,
                expected_audience=expected_audience,
                required_scope=required_scope,
                expected_actor_prefix=expected_actor_prefix,
            )
            if ok:
                print(f"EXT_AUTHZ ALLOW aud={expected_audience} scope={required_scope}", flush=True)
                self._send(200, b'{"status":"allow"}')
            else:
                print(f"EXT_AUTHZ DENY aud={expected_audience} reason={reason}", flush=True)
                self._send(403, json.dumps({"error": "obo_token_rejected", "reason": reason}).encode("utf-8"))

        def do_GET(self) -> None:  # noqa: N802
            self._handle()

        def do_POST(self) -> None:  # noqa: N802
            self._handle()

        def _send(self, code: int, body: bytes) -> None:
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    jwks_server: HTTPServer = HTTPServer(("0.0.0.0", jwks_port), JwksHandler)
    authz_server: HTTPServer = HTTPServer(("0.0.0.0", authz_port), AuthzHandler)
    threading.Thread(target=jwks_server.serve_forever, daemon=True).start()
    print(
        f"mcp_ingress_guard listening jwks=0.0.0.0:{jwks_port} authz=0.0.0.0:{authz_port} "
        f"issuer={cache.issuer} aud={expected_audience} scope={required_scope}",
        flush=True,
    )
    authz_server.serve_forever()


if __name__ == "__main__":
    main()
