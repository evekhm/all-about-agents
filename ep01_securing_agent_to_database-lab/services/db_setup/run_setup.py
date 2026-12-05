"""Step 2 (and Step 4) Cloud Run job: verifies governed VPC isolation/DNS and loads Cloud SQL schema over PSC."""

from __future__ import annotations

import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

import pg8000.native

SQL_DIR: Path = Path("/app/db/postgres")


def resolve_ipv4(hostname: str) -> list[str]:
    clean: str = hostname.rstrip(".")
    infos = socket.getaddrinfo(clean, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
    return sorted({str(info[4][0]) for info in infos})


def verify_network(instance_dns_name: str, *, require_dns_block: bool = True) -> None:
    """Proves private PSC DNS resolution, blocked external DNS tunneling, and blocked internet egress."""
    for host in ("aiplatform.googleapis.com", "probe.run.app"):
        ips: list[str] = resolve_ipv4(host)
        print(f"NET_CHECK dns {host} -> {ips}", flush=True)
        if ips != ["10.255.0.10"]:
            raise RuntimeError(f"Expected {host} -> ['10.255.0.10'], got {ips}")

    db_ips: list[str] = resolve_ipv4(instance_dns_name)
    print(f"NET_CHECK dns {instance_dns_name} -> {db_ips}", flush=True)
    if db_ips != ["10.10.2.50"]:
        raise RuntimeError(f"Expected {instance_dns_name} -> ['10.10.2.50'], got {db_ips}")

    probe_external: str = "leak-check.attacker.example"
    try:
        leaked_ips: list[str] = resolve_ipv4(probe_external)
        msg: str = f"External DNS lookup unexpectedly resolved {probe_external} -> {leaked_ips} (T6 DNS tunneling open)"
        if require_dns_block:
            raise RuntimeError(msg)
        print(f"NET_CHECK dns_tunnel {probe_external} -> WARN ({msg})", flush=True)
    except socket.gaierror as exc:
        print(f"NET_CHECK dns_tunnel {probe_external} -> BLOCKED ({type(exc).__name__}: {exc})", flush=True)

    try:
        with urllib.request.urlopen("https://example.com", timeout=5) as resp:
            raise RuntimeError(f"Internet egress unexpectedly succeeded: HTTP {resp.status}")
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print(f"NET_CHECK internet https://example.com -> BLOCKED ({type(exc).__name__}: {exc})", flush=True)


def wait_for_port(host: str, port: int, timeout_s: float = 30.0) -> None:
    deadline: float = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return
        except OSError:
            time.sleep(0.5)
    raise TimeoutError(f"Cloud SQL Auth Proxy did not listen on {host}:{port} within {timeout_s}s")


def verify_step4(conn: pg8000.native.Connection, pre_rls_view_count: int) -> None:
    """Verifies Step 4 database controls (RLS, PII column separation, role split, and refund_order proc)."""
    print(f"STEP4_PRE_RLS toolbox_read_sa agent_orders_v={pre_rls_view_count}", flush=True)

    def _expect_error(role: str, sql: str, label: str) -> None:
        conn.run("BEGIN")
        try:
            conn.run(f"SET LOCAL ROLE {role}")
            try:
                conn.run(sql)
                raise RuntimeError(f"{label}: expected database error, but query succeeded")
            except pg8000.native.DatabaseError as exc:
                msg: str = str(exc.args[0].get("M", exc)) if exc.args and isinstance(exc.args[0], dict) else str(exc)
                print(f"STEP4_BLOCKED {label} -> {msg}", flush=True)
        finally:
            conn.run("ROLLBACK")

    # 1. T3: Unscoped SELECT on sales.agent_orders_v as toolbox_read_sa now returns 0 rows.
    conn.run("BEGIN")
    try:
        conn.run("SET LOCAL ROLE toolbox_read_sa")
        unscoped_count: int = int(conn.run("SELECT count(*) FROM sales.agent_orders_v")[0][0])
        own_rows = conn.run("SELECT order_id FROM sales.get_order('alice@example.com', 'ORD-104')")
        other_rows = conn.run("SELECT order_id FROM sales.get_order('alice@example.com', 'ORD-205')")
        print(
            f"STEP4_RLS unscoped_view={unscoped_count} own_get={len(own_rows)} other_get={len(other_rows)}",
            flush=True,
        )
        if unscoped_count != 0 or len(own_rows) != 1 or len(other_rows) != 0:
            raise RuntimeError(f"RLS check failed: unscoped={unscoped_count} own={len(own_rows)} other={len(other_rows)}")
    finally:
        conn.run("ROLLBACK")

    # 2. T2 (PII) & write separation: toolbox_read_sa cannot read sales.customers or UPDATE sales.orders.
    _expect_error("toolbox_read_sa", "SELECT * FROM sales.customers", "read_customers_pii")
    _expect_error("toolbox_read_sa", "UPDATE sales.orders SET status = 'REFUNDED' WHERE order_id = 'ORD-104'", "read_role_update")
    _expect_error("toolbox_write_sa", "UPDATE sales.orders SET status = 'REFUNDED' WHERE order_id = 'ORD-104'", "write_role_direct_update")

    # 3. Stored procedure sales.refund_order: ownership, amount cap, and idempotency.
    _expect_error(
        "toolbox_write_sa",
        "SELECT * FROM sales.refund_order('alice@example.com', 'ORD-205', 10, 'DAMAGED', 'step4-cross-user')",
        "refund_other_users_order",
    )
    _expect_error(
        "toolbox_write_sa",
        "SELECT * FROM sales.refund_order('alice@example.com', 'ORD-104', 999, 'DAMAGED', 'step4-over-limit')",
        "refund_over_500_cap",
    )

    conn.run("BEGIN")
    try:
        conn.run("SET LOCAL ROLE toolbox_write_sa")
        first = conn.run(
            "SELECT status, order_id, amount_usd::numeric(10,2)::text, idempotency_key "
            "FROM sales.refund_order('alice@example.com', 'ORD-104', 25.00, 'DAMAGED', 'step4-idem-key-1')"
        )
        second = conn.run(
            "SELECT status, order_id, amount_usd::numeric(10,2)::text, idempotency_key "
            "FROM sales.refund_order('alice@example.com', 'ORD-104', 25.00, 'DAMAGED', 'step4-idem-key-1')"
        )
        print(f"STEP4_REFUND first={first} second={second}", flush=True)
        if first != second:
            raise RuntimeError(f"Idempotency mismatch: first={first} second={second}")
    finally:
        # Roll back the synthetic refund verification transaction so ORD-104 stays SHIPPED for later steps.
        conn.run("ROLLBACK")
    print("STEP4_VERIFY_OK", flush=True)


def main() -> None:
    connection_name: str = os.environ["INSTANCE_CONNECTION_NAME"]
    instance_dns_name: str = os.environ["INSTANCE_DNS_NAME"]
    pg_password: str = os.environ["PG_ADMIN_PASSWORD"]
    read_iam_user: str = os.environ["TOOLBOX_READ_IAM_USER"]
    write_iam_user: str = os.environ["TOOLBOX_WRITE_IAM_USER"]
    sql_files_env: str = os.environ.get("SQL_FILES", "01_schema_and_seed.sql,02_views_and_roles.sql")
    sql_files: list[str] = [s.strip() for s in sql_files_env.split(",") if s.strip()]
    run_step4_verify: bool = os.environ.get("VERIFY_STEP4", "false").lower() == "true"

    verify_network(instance_dns_name)

    proxy_proc: subprocess.Popen[str] = subprocess.Popen(
        ["/usr/local/bin/cloud-sql-proxy", "--psc", "--address=127.0.0.1", "--port=5432", connection_name],
        text=True,
    )
    try:
        wait_for_port("127.0.0.1", 5432)
        conn: pg8000.native.Connection = pg8000.native.Connection(
            user="postgres",
            password=pg_password,
            host="127.0.0.1",
            port=5432,
            database="orders",
            timeout=15,
        )
        try:
            pre_rls_view_count: int = -1
            if run_step4_verify:
                # On Cloud SQL, `postgres` is `cloudsqlsuperuser` (not true superuser), so it needs
                # explicit membership before `SET LOCAL ROLE` (it owns both roles so GRANT succeeds).
                conn.run("GRANT toolbox_read_sa TO postgres")
                conn.run("GRANT toolbox_write_sa TO postgres")
                conn.run("BEGIN")
                try:
                    conn.run("SET LOCAL ROLE toolbox_read_sa")
                    pre_rls_view_count = int(conn.run("SELECT count(*) FROM sales.agent_orders_v")[0][0])
                finally:
                    conn.run("ROLLBACK")

            for filename in sql_files:
                sql_path: Path = SQL_DIR / filename
                conn.execute_simple(sql_path.read_text(encoding="utf-8"))
                print(f"SQL_LOADED {filename}", flush=True)

            conn.run(f'GRANT toolbox_read_sa TO "{read_iam_user}"')
            conn.run(f'GRANT toolbox_write_sa TO "{write_iam_user}"')
            print(f"ROLES_GRANTED read={read_iam_user} write={write_iam_user}", flush=True)

            orders_count = conn.run("SELECT count(*) FROM sales.orders")[0][0]
            view_count = conn.run("SELECT count(*) FROM sales.agent_orders_v")[0][0]
            print(f"SQL_VERIFY orders={orders_count} agent_orders_v={view_count}", flush=True)

            if run_step4_verify:
                verify_step4(conn, pre_rls_view_count)
        finally:
            conn.close()
    finally:
        proxy_proc.terminate()
        try:
            proxy_proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proxy_proc.kill()


if __name__ == "__main__":
    main()
