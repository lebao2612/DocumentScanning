#!/usr/bin/env python3
"""
PostToolUse syntax & edit-tracking hook:
- Immediately compiles edited .py files via py_compile and validates edited .json files.
- Records last_edit_ts in .agents/.state/harness_state.json for code changes so Stop gate can enforce verification.
"""

from __future__ import annotations

import json
from pathlib import Path
import py_compile
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STATE_FILE = REPO_ROOT / ".agents" / ".state" / "harness_state.json"
CODE_EXTS = {".py", ".ts", ".tsx", ".css", ".js", ".jsx"}


def _record_code_edit(rel_path: str) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = {}
        if STATE_FILE.exists():
            try:
                data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data["last_edit_ts"] = time.time()
        data["last_edited_file"] = rel_path
        STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        print("{}")
        return 0

    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        print("{}")
        return 0

    tc = payload.get("toolCall") or {}
    args = tc.get("args") or {}
    path_str = str(args.get("Path") or args.get("path") or "")
    if not path_str:
        print("{}")
        return 0

    target = Path(path_str)
    if not target.exists() or not target.is_file():
        print("{}")
        return 0

    try:
        rel = str(target.resolve().relative_to(REPO_ROOT.resolve())).replace("\\", "/")
    except ValueError:
        # Outside repository (e.g. artifact file) -> ignore
        print("{}")
        return 0

    if target.suffix.lower() in CODE_EXTS and (
        rel.startswith("backend/") or rel.startswith("frontend/src/") or rel.startswith("scripts/")
    ):
        _record_code_edit(rel)

    # Fast deterministic syntax check (<50ms)
    if target.suffix.lower() == ".py":
        try:
            py_compile.compile(str(target), doraise=True)
        except py_compile.PyCompileError as exc:
            print(
                json.dumps(
                    {
                        "overwriteResult": (
                            f"[HARNESS SYNTAX ERROR] Python syntax error in {rel}:\n{exc.msg}\n"
                            "Fix this syntax error immediately before proceeding."
                        )
                    },
                    ensure_ascii=False,
                )
            )
            return 0
    elif target.suffix.lower() == ".json":
        try:
            json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            print(
                json.dumps(
                    {
                        "overwriteResult": (
                            f"[HARNESS JSON ERROR] Invalid JSON in {rel}: {exc}\n"
                            "Fix this JSON error immediately before proceeding."
                        )
                    },
                    ensure_ascii=False,
                )
            )
            return 0

    print("{}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
