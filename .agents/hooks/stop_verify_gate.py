#!/usr/bin/env python3
"""
Stop lifecycle verification gate with Bounded 3-Loop Self-Healing (Circuit Breaker).

Behavior:
- Green on first run (no unverified code edits): immediately allows stop (0 extra loops).
- Unverified or failed code edits: forces continuation up to MAX_REPAIR_LOOPS (3) attempts
  within a turn so the agent can self-heal cascading cross-stack failures (FE <-> BE <-> OOXML).
- After 3 failed attempts (circuit breaker) or any non-normal termination reason:
  immediately allows stop so the agent reports the root blocker cleanly instead of looping forever.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
STATE_FILE = REPO_ROOT / ".agents" / ".state" / "harness_state.json"
MAX_REPAIR_LOOPS = 3


def _allow() -> int:
    print(json.dumps({"decision": "allow"}))
    return 0


def _load_state() -> dict:
    if not STATE_FILE.exists():
        return {}
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_state(state: dict) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        STATE_FILE.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError:
        pass


def main() -> int:
    raw = sys.stdin.read().strip()
    if not raw:
        return _allow()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return _allow()

    # Only gate normal model completions; never block errors, cancels, or budget limits.
    if str(payload.get("terminationReason") or "") != "NO_TOOL_CALL":
        return _allow()

    state = _load_state()
    if not state:
        return _allow()

    conv_id = str(payload.get("conversationId") or "default")
    continuation_active = bool(payload.get("continuationActive"))
    exec_num = int(payload.get("executionNum") or 0)

    last_edit_ts = float(state.get("last_edit_ts") or 0.0)
    last_verify_ts = float(state.get("last_verify_ts") or 0.0)
    last_verify_passed = bool(state.get("last_verify_passed"))
    last_file = state.get("last_edited_file") or "source files"

    retries_map = state.get("stop_retries")
    if not isinstance(retries_map, dict):
        retries_map = {}

    # Fresh user turn resets the per-turn circuit breaker counter
    if not continuation_active:
        retries_map[conv_id] = 0

    needs_verify = last_edit_ts > 0 and (not last_verify_passed or last_edit_ts > last_verify_ts)
    if not needs_verify:
        if retries_map.get(conv_id, 0) != 0:
            retries_map[conv_id] = 0
            state["stop_retries"] = retries_map
            _save_state(state)
        return _allow()

    prev_attempts = int(retries_map.get(conv_id) or 0)

    # Hardware & state double circuit breaker: max 3 repair loops per turn
    if prev_attempts >= MAX_REPAIR_LOOPS or exec_num > MAX_REPAIR_LOOPS:
        retries_map[conv_id] = 0
        state["stop_retries"] = retries_map
        _save_state(state)
        return _allow()

    attempt = prev_attempts + 1
    retries_map[conv_id] = attempt
    state["stop_retries"] = retries_map
    _save_state(state)

    status_note = (
        "Last verification FAILED"
        if (last_verify_ts >= last_edit_ts and not last_verify_passed)
        else f"`{last_file}` was modified after the last passing verification"
    )
    final_warning = (
        " This is the final auto-repair attempt (3/3): if verification still fails, stop and report the exact root cause to the user."
        if attempt == MAX_REPAIR_LOOPS
        else ""
    )
    reason = (
        f"[Harness 3-Loop Self-Healing Gate — Attempt {attempt}/{MAX_REPAIR_LOOPS}] "
        f"{status_note}. Diagnose/fix any errors and run "
        "`backend\\.venv\\Scripts\\python.exe scripts\\verify_all.py` "
        f"until all gates exit 0.{final_warning}"
    )
    print(json.dumps({"decision": "continue", "reason": reason}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
