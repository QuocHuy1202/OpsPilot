"""Read-only local Git fixture and deployment manifest provider."""

import json
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.tools.contracts import (
    EvidenceRecord,
    ExecutionContext,
    ProviderFailureError,
    ProviderOutput,
    utc_now,
)

_REV_RE = re.compile(r"^(HEAD(~\d+)?|main|[0-9a-fA-F]{7,40})$")
_FORBIDDEN_PATH_PARTS = frozenset({".git", ".env", "evaluation", "secrets", "credentials"})


class RecentCommitsInput(BaseModel):
    """Input for get_recent_commits."""

    limit: int = Field(default=10, ge=1, le=30)


class GitDiffInput(BaseModel):
    """Input for get_git_diff."""

    base_rev: str = Field(default="HEAD~1", max_length=64)
    target_rev: str = Field(default="HEAD", max_length=64)
    file_path: str | None = Field(default=None, max_length=256)


class RecentDeploymentsInput(BaseModel):
    """Input for get_recent_deployments."""

    service_name: str | None = Field(default="orders-api-sandbox", max_length=64)
    limit: int = Field(default=10, ge=1, le=30)


class SourceFileInput(BaseModel):
    """Input for get_source_file."""

    file_path: str = Field(min_length=1, max_length=256)
    revision: str = Field(default="HEAD", max_length=64)
    start_line: int = Field(default=1, ge=1, le=2000)
    end_line: int = Field(default=100, ge=1, le=2200)


def _repo_root() -> Path:
    root = Path(get_settings().git_fixture_path)
    if not root.exists() or not (root / ".git").exists():
        raise ProviderFailureError(
            status="UNAVAILABLE",
            code="GIT_FIXTURE_UNAVAILABLE",
            message="Git fixture repository is not initialized or mounted",
        )
    return root.resolve()


def _validate_rev(rev: str) -> str:
    if not _REV_RE.match(rev) or rev.startswith("-"):
        raise ProviderFailureError(
            status="INVALID_INPUT", code="INVALID_REVISION", message=f"Invalid revision: {rev}"
        )
    return rev


def _validate_repo_relpath(repo_root: Path, rel_path: str) -> str:
    if rel_path.startswith(("/", "\\", "-")) or ".." in Path(rel_path).parts:
        raise ProviderFailureError(
            status="FORBIDDEN", code="PATH_TRAVERSAL", message="Invalid relative file path"
        )
    parts_lower = {p.lower() for p in Path(rel_path).parts}
    if parts_lower & _FORBIDDEN_PATH_PARTS or rel_path.lower().endswith((".pem", ".key", ".env")):
        raise ProviderFailureError(
            status="FORBIDDEN", code="FORBIDDEN_PATH", message="Access to path is forbidden"
        )
    resolved = (repo_root / rel_path).resolve()
    if not resolved.is_relative_to(repo_root):
        raise ProviderFailureError(
            status="FORBIDDEN", code="PATH_TRAVERSAL", message="Path escapes repository root"
        )
    if resolved.is_symlink():
        raise ProviderFailureError(
            status="FORBIDDEN", code="SYMLINK_FORBIDDEN", message="Symlink access is forbidden"
        )
    return rel_path


def _run_git(repo_root: Path, *args: str) -> str:
    git_exe = shutil.which("git") or "git"
    try:
        proc = subprocess.run(  # noqa: S603
            [
                git_exe,
                "-c",
                "diff.external=",
                "-c",
                "core.autocrlf=false",
                "-c",
                "safe.directory=*",
                *args,
            ],
            cwd=str(repo_root),
            capture_output=True,
            text=True,
            timeout=5.0,
            check=True,
        )
        return proc.stdout
    except subprocess.TimeoutExpired as exc:
        raise ProviderFailureError(
            status="TIMEOUT", code="GIT_TIMEOUT", message="Git command timed out"
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise ProviderFailureError(
            status="INVALID_INPUT",
            code="GIT_ERROR",
            message=f"Git operation failed: {(exc.stderr or '').strip()[:200]}",
        ) from exc


async def handle_get_recent_commits(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve bounded Git commit history from the local read-only fixture repo."""
    parsed = RecentCommitsInput.model_validate(args)
    root = _repo_root()
    raw = _run_git(
        root,
        "log",
        f"-n{parsed.limit}",
        "--pretty=format:%H|%an|%aI|%s",
        "--stat",
    )
    commits: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for line in raw.splitlines():
        if "|" in line and len(line.split("|", 3)) == 4 and len(line.split("|", 1)[0]) == 40:
            sha, author, ts, msg = line.split("|", 3)
            current = {
                "commit_sha": sha,
                "author": author,
                "committed_at": ts,
                "message": msg,
                "files": [],
            }
            commits.append(current)
        elif current is not None and line.strip():
            current["files"].append(line.strip())

    obs = {"commits": commits}
    ev = EvidenceRecord(
        evidence_id="ev_git_commits",
        source_type="git_fixture",
        source_service="orders-api-sandbox",
        collected_at=utc_now(),
        resource_id="demo-repo",
        observation={"commit_count": len(commits)},
        source_ref="git-fixture:log",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="local-git-fixture")


async def handle_get_git_diff(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve actual Git diff between two validated revisions."""
    parsed = GitDiffInput.model_validate(args)
    root = _repo_root()
    base = _validate_rev(parsed.base_rev)
    target = _validate_rev(parsed.target_rev)
    cmd = ["diff", "--no-ext-diff", base, target]
    if parsed.file_path:
        rel = _validate_repo_relpath(root, parsed.file_path)
        cmd.extend(["--", rel])

    diff_text = _run_git(root, *cmd)
    obs = {
        "base_rev": base,
        "target_rev": target,
        "file_path": parsed.file_path,
        "diff": diff_text[:16_000],
    }
    ev = EvidenceRecord(
        evidence_id=f"ev_git_diff_{target}",
        source_type="git_fixture",
        source_service="orders-api-sandbox",
        collected_at=utc_now(),
        resource_id=parsed.file_path or "demo-repo",
        observation={"base_rev": base, "target_rev": target, "bytes": len(diff_text)},
        source_ref=f"git-fixture:diff:{base}..{target}",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="local-git-fixture")


async def handle_get_recent_deployments(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Read explicit synthetic deployment manifests (never inferred from commit timestamps)."""
    parsed = RecentDeploymentsInput.model_validate(args)
    dep_path = Path(get_settings().deployments_fixture_path)
    if not dep_path.exists():
        raise ProviderFailureError(
            status="UNAVAILABLE",
            code="DEPLOYMENTS_UNAVAILABLE",
            message="Deployment fixture manifest not found",
        )
    items: list[dict[str, Any]] = json.loads(dep_path.read_text(encoding="utf-8"))
    if parsed.service_name:
        items = [d for d in items if d.get("service_name") == parsed.service_name]
    items = list(reversed(items))[: parsed.limit]

    obs = {"synthetic_demo_data": True, "deployments": items}
    ev = EvidenceRecord(
        evidence_id="ev_deployments_sandbox",
        source_type="deployment_manifest",
        source_service=parsed.service_name or "orders-api-sandbox",
        collected_at=utc_now(),
        resource_id=parsed.service_name or "all",
        observation={"count": len(items), "synthetic": True},
        source_ref="fixtures:deployments.json",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="deployment-fixture")


async def handle_get_source_file(args: BaseModel, _ctx: ExecutionContext) -> ProviderOutput:
    """Retrieve bounded source code from an approved path & revision in the Git fixture repo."""
    parsed = SourceFileInput.model_validate(args)
    if parsed.end_line < parsed.start_line or (parsed.end_line - parsed.start_line) > 200:
        raise ProviderFailureError(
            status="INVALID_INPUT",
            code="INVALID_LINE_RANGE",
            message="Line range must be valid and <= 200 lines",
        )
    root = _repo_root()
    rev = _validate_rev(parsed.revision)
    rel = _validate_repo_relpath(root, parsed.file_path)

    content = _run_git(root, "show", f"{rev}:{rel}")
    if "\x00" in content:
        raise ProviderFailureError(
            status="FORBIDDEN", code="BINARY_FORBIDDEN", message="Binary files are forbidden"
        )
    lines = content.splitlines()
    selected = lines[parsed.start_line - 1 : parsed.end_line]
    commit_sha = _run_git(root, "rev-parse", rev).strip()

    obs = {
        "file_path": rel,
        "commit_sha": commit_sha,
        "start_line": parsed.start_line,
        "end_line": min(parsed.end_line, len(lines)),
        "content": "\n".join(selected),
    }
    ev = EvidenceRecord(
        evidence_id=f"ev_source_{commit_sha[:8]}",
        source_type="git_fixture",
        source_service="orders-api-sandbox",
        collected_at=utc_now(),
        resource_id=rel,
        observation={"commit_sha": commit_sha, "lines": len(selected)},
        source_ref=f"git-fixture:{commit_sha}:{rel}",
    )
    return ProviderOutput(data=obs, evidence=[ev], source="local-git-fixture")
