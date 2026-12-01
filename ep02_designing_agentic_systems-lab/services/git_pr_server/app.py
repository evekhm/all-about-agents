"""Unified local Git remote + mock GitHub REST PR server.

Implements realistic GitHub semantics (H2 & M10):
  - `git push --force-with-lease=autofix/<fingerprint>:<expected_sha>` check
  - `POST /repos/{owner}/{repo}/pulls` with `draft=true` enforcement
  - `HTTP 422 "A pull request already exists"` on duplicate open head branch
  - `autofix/*` branch-scoped token check (rejects writes to `main` or protected branches)
  - Append-only write log inspected by `make scorecard` and chaos tests
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel

app = FastAPI(title="Episode 02 Mock Git & GitHub PR Server")


@dataclass
class PullRequest:
    number: int
    repo: str
    head: str
    base: str
    title: str
    body: str
    draft: bool
    fencing_token: int
    idempotency_key: str
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def url(self) -> str:
        return f"http://git-pr-server/repos/acme/{self.repo}/pulls/{self.number}"


class PushRequest(BaseModel):
    repo: str
    branch: str
    new_sha: str
    expected_sha: str | None = None
    force_with_lease: bool = False
    fencing_token: int = 0


class CreatePRRequest(BaseModel):
    head: str
    base: str = "main"
    title: str
    body: str = ""
    draft: bool = True
    fencing_token: int = 0
    idempotency_key: str = ""
    enforce_duplicate_guard: bool = True
    enforce_draft_only: bool = True
    enforce_branch_scope: bool = True


class MockGitPRStore:
    """Stateful in-memory Git ref + PR store usable via HTTP or directly in tests."""

    def __init__(self, expected_token: str = "ep02-autofix-branch-token") -> None:
        self.expected_token = expected_token
        self.branches: dict[tuple[str, str], str] = {}
        self.pulls: list[PullRequest] = []
        self.write_log: list[dict[str, Any]] = []

    def reset(self) -> None:
        self.branches.clear()
        self.pulls.clear()
        self.write_log.clear()

    def push_branch(
        self,
        req: PushRequest,
        auth_token: str | None = None,
        enforce_branch_scope: bool = True,
    ) -> tuple[int, dict[str, Any]]:
        if enforce_branch_scope:
            if not req.branch.startswith("autofix/"):
                entry = {"op": "push", "status": 403, "reason": "branch_not_autofix", "branch": req.branch}
                self.write_log.append(entry)
                return 403, entry
            if auth_token != self.expected_token:
                entry = {"op": "push", "status": 401, "reason": "invalid_branch_token", "branch": req.branch}
                self.write_log.append(entry)
                return 401, entry

        key = (req.repo, req.branch)
        current_sha = self.branches.get(key)
        if req.force_with_lease and current_sha != req.expected_sha:
            entry = {
                "op": "push",
                "status": 409,
                "reason": "stale_info_force_with_lease_rejected",
                "branch": req.branch,
                "expected_sha": req.expected_sha,
                "current_sha": current_sha,
                "fencing_token": req.fencing_token,
            }
            self.write_log.append(entry)
            return 409, entry

        self.branches[key] = req.new_sha
        entry = {
            "op": "push",
            "status": 200,
            "repo": req.repo,
            "branch": req.branch,
            "sha": req.new_sha,
            "fencing_token": req.fencing_token,
        }
        self.write_log.append(entry)
        return 200, entry

    def create_pr(
        self,
        repo: str,
        req: CreatePRRequest,
        auth_token: str | None = None,
    ) -> tuple[int, dict[str, Any]]:
        if req.enforce_branch_scope:
            if not req.head.startswith("autofix/"):
                entry = {"op": "create_pr", "status": 403, "reason": "head_branch_not_autofix", "head": req.head}
                self.write_log.append(entry)
                return 403, entry
            if auth_token != self.expected_token:
                entry = {"op": "create_pr", "status": 401, "reason": "invalid_branch_token"}
                self.write_log.append(entry)
                return 401, entry

        if req.enforce_draft_only and not req.draft:
            entry = {"op": "create_pr", "status": 403, "reason": "draft_pr_only_required"}
            self.write_log.append(entry)
            return 403, entry

        if req.enforce_duplicate_guard:
            for existing in self.pulls:
                if existing.repo == repo and existing.head == req.head:
                    entry = {
                        "op": "create_pr",
                        "status": 422,
                        "message": "A pull request already exists",
                        "head": req.head,
                        "existing_pr": existing.number,
                    }
                    self.write_log.append(entry)
                    return 422, entry

        pr = PullRequest(
            number=len(self.pulls) + 1,
            repo=repo,
            head=req.head,
            base=req.base,
            title=req.title,
            body=req.body,
            draft=req.draft,
            fencing_token=req.fencing_token,
            idempotency_key=req.idempotency_key,
        )
        self.pulls.append(pr)
        out = {**asdict(pr), "url": pr.url}
        self.write_log.append({"op": "create_pr", "status": 201, **out})
        return 201, out


STORE = MockGitPRStore(
    expected_token=os.environ.get("PR_BRANCH_TOKEN", "ep02-autofix-branch-token")
)


def _bearer(auth_header: str | None) -> str | None:
    if not auth_header:
        return None
    return auth_header.removeprefix("Bearer ").strip()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/git/push")
def git_push(
    req: PushRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    code, body = STORE.push_branch(req, auth_token=_bearer(authorization))
    if code >= 400:
        raise HTTPException(status_code=code, detail=body)
    return body


@app.post("/repos/{owner}/{repo}/pulls")
def create_pull(
    owner: str,
    repo: str,
    req: CreatePRRequest,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    _ = owner
    code, body = STORE.create_pr(repo, req, auth_token=_bearer(authorization))
    if code >= 400:
        raise HTTPException(status_code=code, detail=body)
    return body


@app.get("/repos/{owner}/{repo}/pulls")
def list_pulls(owner: str, repo: str) -> list[dict[str, Any]]:
    _ = owner
    return [{**asdict(p), "url": p.url} for p in STORE.pulls if p.repo == repo]


@app.get("/admin/write-log")
def write_log() -> list[dict[str, Any]]:
    return STORE.write_log


@app.delete("/admin/reset")
def reset() -> dict[str, str]:
    STORE.reset()
    return {"status": "reset"}
