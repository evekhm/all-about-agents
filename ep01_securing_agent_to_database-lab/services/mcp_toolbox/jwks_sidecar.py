"""Step 3 localhost OIDC discovery + JWKS sidecar for MCP Toolbox generic authService (replaced by Keycloak in Step 5)."""

from __future__ import annotations

import base64
import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey


def _b64url_uint(value: int) -> str:
    raw: bytes = value.to_bytes((value.bit_length() + 7) // 8, byteorder="big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def build_jwks(public_key_pem: str, kid: str = "ep01-step3-key-1") -> dict[str, Any]:
    pub = serialization.load_pem_public_key(public_key_pem.encode("utf-8"))
    if not isinstance(pub, RSAPublicKey):
        raise TypeError("Expected an RSA public key")
    nums = pub.public_numbers()
    return {
        "keys": [
            {
                "kty": "RSA",
                "alg": "RS256",
                "use": "sig",
                "kid": kid,
                "n": _b64url_uint(nums.n),
                "e": _b64url_uint(nums.e),
            }
        ]
    }


def main() -> None:
    port: int = int(os.environ.get("PORT", "9000"))
    issuer: str = os.environ.get("OIDC_ISSUER", f"http://127.0.0.1:{port}")
    jwks_bytes: bytes = json.dumps(build_jwks(os.environ["OIDC_PUBLIC_KEY_PEM"])).encode("utf-8")
    openid_bytes: bytes = json.dumps(
        {
            "issuer": issuer,
            "jwks_uri": f"{issuer}/jwks.json",
            "id_token_signing_alg_values_supported": ["RS256"],
        }
    ).encode("utf-8")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            if self.path == "/.well-known/openid-configuration":
                self._send(200, openid_bytes)
            elif self.path == "/jwks.json":
                self._send(200, jwks_bytes)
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

    server: HTTPServer = HTTPServer(("0.0.0.0", port), Handler)
    print(f"jwks_sidecar listening on 0.0.0.0:{port} issuer={issuer}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
