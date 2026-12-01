# Lab-only Keycloak 26.8.0 image (dev-mem in-memory DB, KC_HOSTNAME_STRICT=false).
# Production deployments must use an external Cloud SQL/PostgreSQL backend, strict hostname verification,
# and OIDC Authorization Code + PKCE (never the password grant or in-memory dev storage).
FROM quay.io/keycloak/keycloak:26.8.0

COPY services/keycloak/realm-ep01.json /opt/keycloak/data/import/realm-ep01.json

ENV KC_HTTP_ENABLED=true
ENV KC_HOSTNAME_STRICT=false
ENV KC_PROXY_HEADERS=xforwarded
ENV KC_HEALTH_ENABLED=true

# Only standard RFC 8693 token exchange is enabled (preview token-exchange-delegation is not needed).
ENTRYPOINT ["/opt/keycloak/bin/kc.sh", "start-dev", "--import-realm", "--http-port=8080", "--db=dev-mem"]
