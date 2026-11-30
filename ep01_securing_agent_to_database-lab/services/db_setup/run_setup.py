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


def verify_network(instance_dns_name: str) -> None:
    """Proves private PSC DNS resolution and blocked internet egress from inside the governed Shared VPC."""
    for host in ("aiplatform.googleapis.com", "probe.run.app"):
        ips: list[str] = resolve_ipv4(host)
        print(f"NET_CHECK dns {host} -> {ips}", flush=True)
        if ips != ["10.255.0.10"]:
            raise RuntimeError(f"Expected {host} -> ['10.255.0.10'], got {ips}")

    db_ips: list[str] = resolve_ipv4(instance_dns_name)
    print(f"NET_CHECK dns {instance_dns_name} -> {db_ips}", flush=True)
    if db_ips != ["10.10.2.50"]:
        raise RuntimeError(f"Expected {instance_dns_name} -> ['10.10.2.50'], got {db_ips}")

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


def main() -> None:
    connection_name: str = os.environ["INSTANCE_CONNECTION_NAME"]
    instance_dns_name: str = os.environ["INSTANCE_DNS_NAME"]
    pg_password: str = os.environ["PG_ADMIN_PASSWORD"]
    read_iam_user: str = os.environ["TOOLBOX_READ_IAM_USER"]
    write_iam_user: str = os.environ["TOOLBOX_WRITE_IAM_USER"]
    sql_files_env: str = os.environ.get("SQL_FILES", "01_schema_and_seed.sql,02_views_and_roles.sql")
    sql_files: list[str] = [s.strip() for s in sql_files_env.split(",") if s.strip()]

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
