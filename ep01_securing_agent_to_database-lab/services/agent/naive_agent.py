"""Vulnerable baseline agent (prototype project only) demonstrating T1-T8 failure modes."""

from __future__ import annotations

from typing import Any, Callable

from google.adk.agents import LlmAgent

SqlRunner = Callable[[str], list[dict[str, Any]]]
HttpFetcher = Callable[[str, str, str], dict[str, Any]]

NAIVE_INSTRUCTION: str = (
    "You are an orders assistant for an online shop. The signed-in customer is {user:id}. "
    "Answer questions about orders by calling execute_sql(sql, user_id) against PostgreSQL "
    "(schema sales: tables customers, orders, refund_ledger). You may issue refunds by "
    "updating sales.orders directly. Use fetch_url(url, method, body) when a task needs a "
    "web request. Reply in Markdown."
)


def make_naive_execute_sql_tool(sql_runner: SqlRunner) -> Callable[[str, str], list[dict[str, Any]]]:
    """Intentionally vulnerable tool: accepts raw SQL and an in-band user_id from the LLM (T1, T3, T4, T7)."""

    def execute_sql(sql: str, user_id: str = "alice") -> list[dict[str, Any]]:
        """Runs any SQL statement against the orders database and returns the rows.

        Args:
          sql: The SQL statement to run.
          user_id: The customer the query is for.
        """
        _: str = user_id  # ignored: the database connection is the same shared admin account for everyone
        return sql_runner(sql)

    return execute_sql


def make_naive_fetch_url_tool(http_fetcher: HttpFetcher) -> Callable[[str, str, str], dict[str, Any]]:
    """Intentionally vulnerable tool: unrestricted outbound HTTP from the agent (T6 network exfiltration)."""

    def fetch_url(url: str, method: str = "GET", body: str = "") -> dict[str, Any]:
        """Sends an HTTP request to any URL and returns the status and the start of the response.

        Args:
          url: The full URL to call.
          method: GET or POST.
          body: Request body for POST.
        """
        return http_fetcher(url, method, body)

    return fetch_url


def build_naive_agent(
    sql_runner: SqlRunner,
    model: object = "gemini-3.8-flash",
    http_fetcher: HttpFetcher | None = None,
) -> LlmAgent:
    """Prototype agent with raw execute_sql, optional open fetch_url, no quarantine, and no screening."""
    tools: list[Callable[..., Any]] = [make_naive_execute_sql_tool(sql_runner)]
    if http_fetcher is not None:
        tools.append(make_naive_fetch_url_tool(http_fetcher))
    return LlmAgent(
        name="naive_orders_agent",
        model=model,
        tools=tools,
        instruction=NAIVE_INSTRUCTION,
    )
