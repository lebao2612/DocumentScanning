---
name: full-verify
description: >-
  Runs the unified verification harness for DocumentScanning (cross-stack schema parity,
  slide design guards, Python compilation, backend unit/API/OOXML tests, TypeScript typecheck,
  and Vite production build). Use before concluding any coding task or diagnosing CI failures.
---

# Unified Verification Pipeline (`full-verify`)

## When to Use
- Before completing ANY code modification in `backend/`, `frontend/`, `scripts/`, or `.agents/`.
- When diagnosing a broken build, schema drift, or OOXML export regression.

## Procedure

1. **Fast Iteration Gate** (during multi-edit loops):
   ```powershell
   backend\.venv\Scripts\python.exe scripts\verify_all.py --quick
   ```
   Runs:
   - `[1/5]` Architecture & Schema Parity (`scripts/check_invariants.py`)
   - `[2/5]` Python syntax compilation across `backend/`, `scripts/`, `.agents/hooks/`
   - `[3/5]` Backend test suite (`backend/tests/test_conversion_pipeline.py`)
   - `[4/5]` Frontend strict TypeScript check (`npx tsc --noEmit`)

2. **Full Release Gate** (required before final report):
   ```powershell
   backend\.venv\Scripts\python.exe scripts\verify_all.py
   ```
   Adds `[5/5]` Frontend production Vite build (`npm run build`) and stamps `.agents/.state/harness_state.json`.

3. **Failure Triage**:
   - If `[1/5]` fails with `Schema Parity`: sync `backend/models/schemas.py` ↔ `frontend/src/types/index.ts` ↔ `backend/mcp_server.py`.
   - If `[1/5]` fails with `Slide Design Guard`: replace forbidden `borderTopWidth` with `renderTopAccent()`.
   - If `[3/5]` fails with OOXML integrity: inspect `<p:sld>` child order (`cSld → clrMapOvr → transition → timing → extLst`), verify no `<p:graphicFrame>` inside `<p:grpSp>`, and verify `<p:bldP>` only targets `<p:sp>`.
   - Fix all reported errors before re-running `verify_all.py`.
