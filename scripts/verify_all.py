#!/usr/bin/env python3
"""
Unified Autonomous Verification Harness for DocumentScanning.

Runs all engineering quality gates in order:
  [1/5] Architecture, Cross-Stack Schema Parity & Security Invariants (scripts/check_invariants.py)
  [2/5] Python Bytecode Syntax Compilation across backend/, scripts/, .agents/hooks/
  [3/5] Backend Automated Test Suite (unittest discover -s backend/tests -v)
  [4/5] Frontend TypeScript Strict Typecheck (npx tsc --noEmit)
  [5/5] Frontend Production Bundle Build (npm run build) [skipped when --quick is passed]

On success, writes a verification stamp to .agents/.state/harness_state.json so the
Stop lifecycle hook knows all edits have been verified.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import py_compile
import shutil
import subprocess
import sys
import time

REPO_ROOT = Path(__file__).resolve().parent.parent
STATE_FILE = REPO_ROOT / ".agents" / ".state" / "harness_state.json"


def _resolve_backend_python() -> str:
    win_venv = REPO_ROOT / "backend" / ".venv" / "Scripts" / "python.exe"
    unix_venv = REPO_ROOT / "backend" / ".venv" / "bin" / "python"
    if win_venv.exists():
        return str(win_venv)
    if unix_venv.exists():
        return str(unix_venv)
    return sys.executable


def _resolve_npm() -> str:
    return shutil.which("npm.cmd") or shutil.which("npm") or "npm"


def _resolve_npx() -> str:
    return shutil.which("npx.cmd") or shutil.which("npx") or "npx"


def _run_step(label: str, cmd: list[str], cwd: Path) -> float:
    print(f"\n==> {label}", flush=True)
    t0 = time.time()
    proc = subprocess.run(cmd, cwd=str(cwd))
    elapsed = time.time() - t0
    if proc.returncode != 0:
        raise RuntimeError(f"Step failed ({proc.returncode}): {label}")
    print(f"    OK ({elapsed:.1f}s)", flush=True)
    return elapsed


def _compile_all_python() -> float:
    print("\n==> [2/5] Python syntax compilation (backend/, scripts/, .agents/hooks/)", flush=True)
    t0 = time.time()
    skip_dirs = {".venv", "venv", "__pycache__", "node_modules", ".state"}
    count = 0
    for folder in (REPO_ROOT / "backend", REPO_ROOT / "scripts", REPO_ROOT / ".agents" / "hooks"):
        if not folder.exists():
            continue
        for py_file in sorted(folder.rglob("*.py")):
            if any(part in skip_dirs for part in py_file.parts):
                continue
            py_compile.compile(str(py_file), doraise=True)
            count += 1
    elapsed = time.time() - t0
    print(f"    OK ({count} Python files compiled in {elapsed:.2f}s)", flush=True)
    return elapsed


def _record_verify_state(passed: bool, mode: str) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        data = {}
        if STATE_FILE.exists():
            try:
                data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data["last_verify_ts"] = time.time()
        data["last_verify_passed"] = passed
        data["last_verify_mode"] = mode
        if passed:
            data["stop_retries"] = {}
        STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except OSError:
        pass


def main() -> int:
    parser = argparse.ArgumentParser(description="Run DocumentScanning unified verification harness.")
    parser.add_argument(
        "--quick",
        action="store_true",
        help="Run fast gate (invariants + py_compile + backend unittest + tsc --noEmit; skip vite build).",
    )
    args = parser.parse_args()

    py_bin = _resolve_backend_python()
    npm_bin = _resolve_npm()
    npx_bin = _resolve_npx()
    frontend_dir = REPO_ROOT / "frontend"
    mode = "quick" if args.quick else "full"
    t_total = time.time()

    try:
        _run_step(
            "[1/5] Architecture, Schema Parity & Security Invariants",
            [py_bin, str(REPO_ROOT / "scripts" / "check_invariants.py")],
            cwd=REPO_ROOT,
        )
        _compile_all_python()
        _run_step(
            "[3/5] Backend Automated Test Suite (unittest)",
            [py_bin, "-m", "unittest", "discover", "-s", str(REPO_ROOT / "backend" / "tests"), "-v"],
            cwd=REPO_ROOT,
        )
        _run_step(
            "[4/5] Frontend TypeScript Strict Typecheck (tsc --noEmit)",
            [npx_bin, "tsc", "--noEmit"],
            cwd=frontend_dir,
        )
        if not args.quick:
            _run_step(
                "[5/5] Frontend Production Bundle Build (npm run build)",
                [npm_bin, "run", "build"],
                cwd=frontend_dir,
            )
        else:
            print("\n==> [5/5] Frontend Production Bundle Build (skipped in --quick mode)", flush=True)
    except Exception as exc:
        _record_verify_state(passed=False, mode=mode)
        print(f"\nVERIFICATION HARNESS FAILED: {exc}", file=sys.stderr)
        return 1

    _record_verify_state(passed=True, mode=mode)
    print(f"\nALL VERIFICATION GATES PASSED ({mode}) in {time.time() - t_total:.1f}s.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
