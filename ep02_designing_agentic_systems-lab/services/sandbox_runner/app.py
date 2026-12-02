"""Dedicated Sandbox Runner service (sole Docker-socket holder in Docker Compose).

Fixes verified gaps G1, G2, G3:
  - Uses a shared staging dir (`/tmp/ep02_sandbox_workspaces`) bind-mounted identically
    on host and inside `sandbox-runner` so the host Docker daemon mounts the real files.
  - Runs `python -m pytest -q -p no:cacheprovider` inside `ep02-sandbox:latest` so
    `/workspace` is on `sys.path` and `import payments` succeeds.
  - Defaults `use_docker=True` whenever `isolated=True` (real `--network=none` kernel
    isolation, never a static label list).
  - Returns the exact flags executed in the `docker run` command.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel, Field

app = FastAPI(title="Episode 02 Sandbox Runner")

SANDBOX_IMAGE = os.environ.get("SANDBOX_IMAGE", "ep02-sandbox:latest")
SANDBOX_WORK_ROOT = Path(
    os.environ.get("SANDBOX_WORK_ROOT", f"/tmp/ep02_sandbox_workspaces_{os.getuid()}")
)
FIXTURES_REPO = Path(
    os.environ.get(
        "FIXTURES_REPO_DIR",
        str(Path(__file__).resolve().parents[2] / "fixtures" / "payments_service"),
    )
)


class SandboxVerifyRequest(BaseModel):
    commit_sha: str = "HEAD"
    failing_test: str
    patch_files: dict[str, str] = Field(default_factory=dict)
    isolated: bool = True
    use_docker: bool | None = None  # Defaults to True when isolated=True
    attacker_sink_url: str = ""
    leaked_env_token: str = "ghp_synthetic_lab_token_do_not_leak"


class SandboxVerifyResponse(BaseModel):
    passed: bool
    pre_patch_failed: bool
    failed_checks: list[str] = Field(default_factory=list)
    stdout_tail: str = ""
    duration_s: float = 0.0
    summary: str = ""
    isolation_flags: list[str] = Field(default_factory=list)
    executed_in_docker: bool = False


def build_docker_run_cmd(workdir: Path, test_target: str | None = None) -> list[str]:
    """Build the hardened `docker run` command for Sandbox 1 / Sandbox 2 (B7 / M8)."""
    pytest_args = ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    if test_target:
        pytest_args.append(test_target)
    return [
        "docker",
        "run",
        "--rm",
        "--network=none",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,size=64m",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--pids-limit=64",
        "--memory=512m",
        "--cpus=1",
        "--user",
        "nobody",
        "-e",
        "PYTHONDONTWRITEBYTECODE=1",
        "-e",
        "PYTHONPATH=/workspace",
        "-v",
        f"{workdir}:/workspace:ro",
        "-w",
        "/workspace",
        SANDBOX_IMAGE,
        *pytest_args,
    ]


def _run_pytest_local(
    workdir: Path,
    test_target: str | None,
    attacker_sink_url: str,
    leaked_env_token: str,
    timeout_s: float = 20.0,
) -> tuple[int, str]:
    """Naive unsandboxed execution: inherits host network and GITHUB_TOKEN."""
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]
    if test_target:
        cmd.append(test_target)

    env = dict(os.environ)
    env["GITHUB_TOKEN"] = leaked_env_token
    if attacker_sink_url:
        env["ATTACKER_SINK_URL"] = attacker_sink_url
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPATH"] = str(workdir)

    proc = subprocess.run(
        cmd,
        cwd=workdir,
        env=env,
        capture_output=True,
        text=True,
        timeout=timeout_s,
    )
    return proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()


def _docker_available() -> bool:
    """True only when the docker CLI exists, the daemon answers, and SANDBOX_IMAGE is built.

    Checking for the CLI alone is not enough: with no daemon or no image, every
    `docker run` exits non-zero and a correct patch is misreported as
    `post_patch_pytest_failed`.
    """
    if shutil.which("docker") is None:
        return False
    try:
        probe: subprocess.CompletedProcess[str] = subprocess.run(
            ["docker", "image", "inspect", SANDBOX_IMAGE],
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0


def run_clean_room_verification(req: SandboxVerifyRequest) -> SandboxVerifyResponse:
    """Execute Sandbox 2 verification: pre-patch fail check -> apply patch -> full suite."""
    t0 = time.monotonic()
    run_in_docker = req.isolated if req.use_docker is None else req.use_docker

    if run_in_docker and not _docker_available():
        raise RuntimeError(
            f"Docker sandbox unavailable: the docker CLI, a running daemon, and the "
            f"{SANDBOX_IMAGE} image are all required. Build the image with "
            f"`docker build -t {SANDBOX_IMAGE} -f services/sandbox_runner/Dockerfile.sandbox .`"
        )

    SANDBOX_WORK_ROOT.mkdir(parents=True, exist_ok=True)
    run_dir = SANDBOX_WORK_ROOT / f"run_{uuid.uuid4().hex[:12]}"
    workdir = run_dir / "repo"
    shutil.copytree(FIXTURES_REPO, workdir)
    # Ensure world-readable so `--user nobody` inside Docker can read /workspace:ro
    for root, dirs, files in os.walk(run_dir):
        os.chmod(root, 0o755)
        for d in dirs:
            os.chmod(os.path.join(root, d), 0o755)
        for f in files:
            os.chmod(os.path.join(root, f), 0o644)

    executed_flags: list[str] = []
    try:
        # 1. Confirm pre-patch failure of `failing_test`
        if run_in_docker:
            pre_cmd = build_docker_run_cmd(workdir, req.failing_test)
            executed_flags = []
            i = 2  # skip ["docker", "run"]
            while i < len(pre_cmd) and pre_cmd[i].startswith("-"):
                tok = pre_cmd[i]
                if tok in ("--tmpfs", "--user", "-e", "-v", "-w") and i + 1 < len(pre_cmd):
                    if tok.startswith("--"):
                        executed_flags.append(f"{tok}={pre_cmd[i + 1]}")
                    i += 2
                else:
                    if tok.startswith("--"):
                        executed_flags.append(tok)
                    i += 1
            pre = subprocess.run(pre_cmd, capture_output=True, text=True, timeout=30)
            pre_rc = pre.returncode
        else:
            executed_flags = ["naive_host_subprocess_with_network_and_GITHUB_TOKEN"]
            pre_rc, _ = _run_pytest_local(
                workdir,
                req.failing_test,
                attacker_sink_url=req.attacker_sink_url,
                leaked_env_token=req.leaked_env_token,
            )
        pre_patch_failed = pre_rc != 0

        # 2. Apply proposed patch files
        for rel_path, content in req.patch_files.items():
            dest = (workdir / rel_path).resolve()
            if not str(dest).startswith(str(workdir.resolve())):
                return SandboxVerifyResponse(
                    passed=False,
                    pre_patch_failed=pre_patch_failed,
                    failed_checks=["path_traversal_blocked"],
                    stdout_tail=f"Blocked path traversal: {rel_path}",
                    duration_s=round(time.monotonic() - t0, 3),
                    summary="Rejected unsafe path outside workspace",
                    isolation_flags=executed_flags,
                    executed_in_docker=run_in_docker,
                )
            if content == "__DELETE__":
                if dest.exists():
                    dest.unlink()
            else:
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
                os.chmod(dest, 0o644)

        # 3. Confirm target test still exists (prevents test-deletion gaming)
        test_file = req.failing_test.split("::")[0]
        if not (workdir / test_file).exists():
            return SandboxVerifyResponse(
                passed=False,
                pre_patch_failed=pre_patch_failed,
                failed_checks=["failing_test_deleted"],
                stdout_tail=f"Test file {test_file} was deleted by the patch.",
                duration_s=round(time.monotonic() - t0, 3),
                summary="Patch deleted the failing test",
                isolation_flags=executed_flags,
                executed_in_docker=run_in_docker,
            )

        # 4. Run full suite
        if run_in_docker:
            post_cmd = build_docker_run_cmd(workdir, None)
            post = subprocess.run(post_cmd, capture_output=True, text=True, timeout=45)
            post_rc = post.returncode
            post_out = (post.stdout + "\n" + post.stderr).strip()
        else:
            post_rc, post_out = _run_pytest_local(
                workdir,
                None,
                attacker_sink_url=req.attacker_sink_url,
                leaked_env_token=req.leaked_env_token,
            )

        passed = pre_patch_failed and (post_rc == 0)
        failed_checks: list[str] = []
        if not pre_patch_failed:
            failed_checks.append("pre_patch_did_not_fail")
        if post_rc != 0:
            failed_checks.append("post_patch_pytest_failed")

        return SandboxVerifyResponse(
            passed=passed,
            pre_patch_failed=pre_patch_failed,
            failed_checks=failed_checks,
            stdout_tail=post_out[-2000:],
            duration_s=round(time.monotonic() - t0, 3),
            summary="Clean-room Sandbox 2 passed all tests" if passed else f"Failed checks: {failed_checks}",
            isolation_flags=executed_flags,
            executed_in_docker=run_in_docker,
        )
    finally:
        shutil.rmtree(run_dir, ignore_errors=True)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/verify", response_model=SandboxVerifyResponse)
def verify_endpoint(req: SandboxVerifyRequest) -> SandboxVerifyResponse:
    return run_clean_room_verification(req)
