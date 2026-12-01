FROM quay.io/keycloak/keycloak:26.8.0 AS builder

ENV KC_DB=dev-mem
ENV KC_HTTP_ENABLED=true
ENV KC_FEATURES=token-exchange-delegation,parameterized-scopes
RUN /opt/keycloak/bin/kc.sh build

FROM quay.io/keycloak/keycloak:26.8.0
COPY --from=builder /opt/keycloak/ /opt/keycloak/
COPY services/keycloak/realm-ep01.json /opt/keycloak/data/import/realm-ep01.json

ENV KC_HTTP_ENABLED=true
ENV KC_HTTP_PORT=8080
ENV KC_PROXY_HEADERS=xforwarded
ENV KC_HOSTNAME_STRICT=false
ENV KC_FEATURES=token-exchange-delegation,parameterized-scopes

ENTRYPOINT ["/opt/keycloak/bin/kc.sh", "start", "--optimized", "--import-realm"]
