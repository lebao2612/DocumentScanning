#!/usr/bin/env python3
"""SessionStart hook: injects concise project harness & environment readiness context."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent.parent


def _git_summary() -> str:
    try:
        branch = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--abbrev-ref", "HEAD"],
            capture_output=True,
            text=True,
            timeout=3,
        ).stdout.strip()
        status_lines = [
            ln
            for ln in subprocess.run(
                ["git", "-C", str(REPO_ROOT), "status", "--porcelain"],
                capture_output=True,
                text=True,
                timeout=3,
            ).stdout.splitlines()
            if ln.strip()
        ]
        return f"branch={branch or 'unknown'}, dirty_files={len(status_lines)}"
    except Exception:
        return "git=unavailable"


def main() -> int:
    try:
        _ = sys.stdin.read()
    except Exception:
        pass

    venv_ok = (REPO_ROOT / "backend" / ".venv").exists()
    node_ok = (REPO_ROOT / "frontend" / "node_modules").exists()
    msg = (
        f"[DocumentScanning Harness Active] {_git_summary()} | "
        f"backend_venv={'ready' if venv_ok else 'missing'} | "
        f"frontend_deps={'ready' if node_ok else 'missing'}. "
        "Before completing any code change, run: "
        "`backend\\.venv\\Scripts\\python.exe scripts\\verify_all.py` (or `--quick` during iteration)."
    )
    out = {"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}
    print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
