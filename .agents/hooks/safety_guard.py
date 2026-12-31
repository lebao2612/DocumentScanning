#!/usr/bin/env python3
"""
PreToolUse safety hook:
- Blocks catastrophic shell commands (git reset --hard, force push, destructive deletes, secret exfiltration).
- Blocks modifying secret files (.env, mcp_config.json, *.pem, *.key) via write_file/edit_file.
"""

from __future__ import annotations

import json
from pathlib import Path
import re
import sys

FORBIDDEN_COMMAND_PATTERNS = [
    (re.compile(r"\bgit\s+reset\s+--hard\b", re.IGNORECASE), "Blocked destructive 'git reset --hard'."),
    (re.compile(r"\bgit\s+push\s+.*(--force|-f)\b", re.IGNORECASE), "Blocked destructive force-push."),
    (re.compile(r"\bgit\s+clean\s+-[a-z]*f[a-z]*d", re.IGNORECASE), "Blocked destructive 'git clean -fd'."),
    (re.compile(r"\brm\s+-rf\s+(/|~|\*|\.\.)", re.IGNORECASE), "Blocked destructive recursive delete."),
    (
        re.compile(r"(get-content|cat|type|more|head|tail)\s+[^\n]*(\.env(\b|\.(?!example))|mcp_config\.json)", re.IGNORECASE),
        "Blocked reading secret file (.env / mcp_config.json) via shell.",
    ),
]

SECRET_BASENAMES = {".env", ".env.local", ".env.production", "mcp_config.json"}
SECRET_SUFFIXES = {".pem", ".key", ".p12", ".pfx"}


def _deny(reason: str) -> int:
    print(json.dumps({"decision": "deny", "reason": reason}, ensure_ascii=False))
    return 0


def _allow() -> int:
    print(json.dumps({"decision": "allow"}))
    return 0


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        return _allow()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return _allow()

    tc = payload.get("toolCall") or {}
    tool_name = str(tc.get("name") or "").lower()
    args = tc.get("args") or {}

    if tool_name == "run_command":
        cmd = str(args.get("CommandLine") or args.get("command") or "")
        for pattern, reason in FORBIDDEN_COMMAND_PATTERNS:
            if pattern.search(cmd):
                return _deny(f"[Safety Guard] {reason}")
        return _allow()

    if tool_name in ("write_file", "edit_file"):
        path_str = str(args.get("Path") or args.get("path") or "")
        if path_str:
            p = Path(path_str)
            name_lower = p.name.lower()
            if name_lower in SECRET_BASENAMES or (name_lower.startswith(".env.") and name_lower != ".env.example"):
                return _deny(f"[Safety Guard] Modifying secret file '{p.name}' is prohibited.")
            if p.suffix.lower() in SECRET_SUFFIXES:
                return _deny(f"[Safety Guard] Modifying private key/certificate '{p.name}' is prohibited.")

    return _allow()


if __name__ == "__main__":
    raise SystemExit(main())
