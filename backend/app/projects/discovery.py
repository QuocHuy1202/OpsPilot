"""Bounded read-only project discovery, language/framework detection, and Git inspection."""

import ast
import hashlib
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any

from app.projects.security import (
    is_excluded_name,
    redact_sensitive_content,
    validate_authorized_path,
)

_EXT_LANG = {
    ".py": "python",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".js": "javascript",
    ".jsx": "javascript",
    ".java": "java",
    ".cs": "csharp",
    ".go": "go",
    ".cpp": "cpp",
    ".cc": "cpp",
    ".c": "c",
    ".h": "c",
    ".json": "json",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".toml": "toml",
    ".md": "markdown",
    ".sql": "sql",
}

_MANIFEST_FILES = frozenset(
    {
        "pyproject.toml",
        "requirements.txt",
        "package.json",
        "pom.xml",
        "build.gradle",
        "go.mod",
        "cmakelists.txt",
        "dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "compose.yaml",
    }
)


def _extract_symbols(language: str, content: str) -> list[str]:
    symbols: list[str] = []
    if language == "python":
        try:
            tree = ast.parse(content)
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    symbols.append(node.name)
        except SyntaxError:
            pass
    else:
        for m in re.finditer(
            r"(?:export\s+)?(?:async\s+)?(?:function|class|interface|type|func|def)\s+([A-Za-z_][A-Za-z0-9_]*)",
            content,
        ):
            symbols.append(m.group(1))
    return symbols[:40]


def _run_readonly_git(root_dir: Path, args: list[str]) -> str:
    git_bin = shutil.which("git")
    if not git_bin or not (root_dir / ".git").exists():
        return ""
    try:
        proc = subprocess.run(  # noqa: S603
            [git_bin, *args],
            cwd=str(root_dir),
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        return proc.stdout.strip()[:4000] if proc.returncode == 0 else ""
    except Exception:
        return ""


def scan_project_directory(
    root_dir: Path,
    *,
    max_files: int = 200,
    max_file_bytes: int = 48_000,
) -> dict[str, Any]:
    """Perform bounded read-only discovery & incremental indexing (never executes project code)."""
    root_real = Path(os.path.realpath(root_dir))
    if not root_real.is_dir():
        raise ValueError(f"Directory does not exist: {root_dir}")

    languages: set[str] = set()
    frameworks: set[str] = set()
    manifests: list[str] = []
    test_dirs: set[str] = set()
    entrypoints: list[str] = []
    api_routes: list[str] = []
    files_payload: list[dict[str, Any]] = []

    for dirpath, dirnames, filenames in os.walk(root_real, followlinks=False):
        dirnames[:] = [d for d in sorted(dirnames) if not is_excluded_name(d)]
        rel_dir = Path(dirpath).relative_to(root_real)
        if any("test" in p.lower() for p in rel_dir.parts):
            test_dirs.add(rel_dir.as_posix())

        for fname in sorted(filenames):
            if len(files_payload) >= max_files:
                break
            if is_excluded_name(fname):
                continue
            rel_path = (rel_dir / fname).as_posix() if str(rel_dir) != "." else fname
            try:
                safe_path = validate_authorized_path(root_real, rel_path)
            except ValueError:
                continue

            ext = safe_path.suffix.lower()
            lang = _EXT_LANG.get(ext, "text")
            if ext in (".py", ".ts", ".tsx", ".js", ".jsx", ".java", ".cs", ".go", ".cpp", ".c"):
                languages.add(lang)
            if fname.lower() in _MANIFEST_FILES or ext == ".csproj":
                manifests.append(rel_path)
            if fname.lower() in (
                "main.py",
                "app.py",
                "server.ts",
                "index.ts",
                "main.go",
                "program.cs",
            ):
                entrypoints.append(rel_path)

            size = safe_path.stat().st_size
            if size > max_file_bytes:
                continue
            try:
                raw = safe_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue

            redacted = redact_sensitive_content(raw)
            lower_raw = redacted.lower()
            if "fastapi" in lower_raw:
                frameworks.add("FastAPI")
            if "django" in lower_raw:
                frameworks.add("Django")
            if "react" in lower_raw:
                frameworks.add("React")
            if "express" in lower_raw:
                frameworks.add("Express")
            if "spring" in lower_raw:
                frameworks.add("Spring")

            for rm in re.finditer(
                r"@(?:router|app)\.(get|post|put|patch|delete)\(['\"]([^'\"]+)", redacted
            ):
                api_routes.append(f"{rm.group(1).upper()} {rm.group(2)} ({rel_path})")

            files_payload.append(
                {
                    "relative_path": rel_path,
                    "language": lang,
                    "sha256_hash": hashlib.sha256(redacted.encode("utf-8")).hexdigest(),
                    "size_bytes": len(redacted.encode("utf-8")),
                    "symbols": _extract_symbols(lang, redacted),
                    "redacted_content": redacted[:16_000],
                }
            )
        if len(files_payload) >= max_files:
            break

    git_status = _run_readonly_git(root_real, ["status", "--short"])
    git_log = _run_readonly_git(root_real, ["log", "-n", "8", "--oneline"])
    git_diff = _run_readonly_git(root_real, ["diff", "--stat"])

    return {
        "detected_stack": {
            "languages": sorted(languages),
            "frameworks": sorted(frameworks),
            "manifests": manifests[:30],
            "entrypoints": entrypoints[:20],
            "test_directories": sorted(test_dirs)[:20],
            "api_routes": api_routes[:40],
            "file_count_indexed": len(files_payload),
        },
        "git_summary": {
            "is_git_repo": (root_real / ".git").exists(),
            "status_short": git_status,
            "recent_commits": git_log,
            "diff_stat": git_diff,
        },
        "files": files_payload,
    }
