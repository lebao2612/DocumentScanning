---
name: debug-and-release
description: >-
  Safe root-cause debugging, regression test authorship, Windows dev-server management,
  and pre-release hygiene runbook for DocumentScanning. Use when investigating bugs,
  starting local FE/BE servers for browser review, or preparing a commit/release.
---

# Debugging, Dev Servers & Release Readiness (`debug-and-release`)

## 1. Root-Cause Debugging Protocol
1. Reproduce the failure deterministically (minimal test case or exact API request / file input).
2. Read the exact failing code path before editing; trace across FE ↔ BE ↔ OOXML boundaries.
3. Fix the root cause (not a surface workaround), then add a permanent regression test in `backend/tests/test_conversion_pipeline.py` that would fail without the fix.

## 2. Running Local FE & BE Dev Servers (Windows)
On Windows, servers launched inside the sandbox are not reachable from the user's browser. Start both daemons with `BypassSandbox: true` and `IsDaemon: true`:
- **Backend FastAPI (`:8000`)**:
  ```powershell
  d:\Project\DocumentScanning\backend\.venv\Scripts\python.exe -m uvicorn main:app --app-dir d:\Project\DocumentScanning\backend --host 0.0.0.0 --port 8000 --reload
  ```
- **Frontend Vite (`:3000`)**:
  ```powershell
  npm --prefix d:\Project\DocumentScanning\frontend run dev
  ```
Or run `.\scripts\dev.ps1 -VerifyFirst` directly from a local PowerShell terminal.

## 3. Pre-Release / Commit Gate
1. Run `backend\.venv\Scripts\python.exe scripts\verify_all.py` and require exit `0`.
2. Check `git status` to ensure zero `.env`, `mcp_config.json`, `.agents/.state/`, `*.pptx`, or `*.docx` artifacts are staged.
3. Confirm `docs/ARCHITECTURE.md` or `AGENTS.md` reflects any new endpoints, layouts, or scripts.
