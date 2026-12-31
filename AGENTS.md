# AGENTS.md — DocumentScanning (SlideScan AI Studio)

Root engineering contract and operational map for autonomous AI coding agents working in this repository.

## 1. Repository Map

| Area | Path | Responsibility |
| :--- | :--- | :--- |
| **Backend API** | `backend/main.py` | FastAPI endpoints (`/api/health`, `/api/scan`, `/api/export`, `/api/validate-plan`, `/api/rules`, `/api/themes`) |
| **Canonical Schemas** | `backend/models/schemas.py` | Pydantic v2 AST (`LessonPlan`, `ChapterItem`, `SectionItem`, `PresentationStyle`, `SlideOverride`, `BlockOffset`, `OverlayElement`) |
| **Export Engine** | `backend/services/doc_service.py` | Native 16:9 `.pptx` (`<p:grpSp>`, `<p:bg>`, `<a:outerShdw>`) & publication-grade `.docx` generator |
| **OOXML Animations** | `backend/services/pptx_animations.py` | ECMA-376 Part 1 slide transitions (10) & entrance choreography (9) |
| **Rule Engine** | `backend/services/conversion_rules.py` | Deterministic AST normalizer & auditor enforcing `backend/rules/*.md` |
| **Input Extraction** | `backend/services/input_extractor.py` | Multi-format PDF/DOCX/Image/Text extractor with visual `(y0, x0)` reading order & noise filter |
| **DOCX Chart Renderer** | `backend/services/chart_renderer.py` | High-DPI Pillow chart PNG renderer for Word exports |
| **MCP Server** | `backend/mcp_server.py` | Model Context Protocol server (`stdio` / `streamable-http`) exposing scan, patch, validate, and export tools |
| **Backend Tests** | `backend/tests/test_conversion_pipeline.py` | Automated unit, OOXML integrity, DOCX structure, and FastAPI integration tests |
| **Frontend Types** | `frontend/src/types/index.ts` | TypeScript mirror of `backend/models/schemas.py` (MUST stay 100% synced) |
| **Frontend Themes/FX** | `frontend/src/data/themes.ts` & `frontend/src/index.css` | 8 HD themes, 4 `DesignStyle`s, 10 transitions, 9 animations |
| **Slide Studio UI** | `frontend/src/components/SlidePreview.tsx` | Interactive 16:9 canvas with CSS Subgrid, drag/resize (`EditableSlideBlock`), overlays (`OverlayCanvasLayer`), and `SlideInspector` |
| **Agent Harness** | `.agents/rules/`, `.agents/skills/`, `.agents/hooks.json`, `scripts/` | Workspace rules, actionable runbooks, lifecycle guardrails, and unified verification scripts |

## 2. Golden Verification Commands

Always run from repository root (`d:\Project\DocumentScanning`):

- **Full Verification Gate (Required before completing code changes)**:
  `backend\.venv\Scripts\python.exe scripts\verify_all.py`
- **Fast Iteration Gate (Invariants + Python compile + Backend tests + `tsc --noEmit`)**:
  `backend\.venv\Scripts\python.exe scripts\verify_all.py --quick`
- **Architecture & Schema Parity Check Only (< 1s)**:
  `backend\.venv\Scripts\python.exe scripts\check_invariants.py`
- **Backend Tests Only**:
  `backend\.venv\Scripts\python.exe -m unittest discover -s backend\tests -v`
- **Frontend Typecheck & Production Build**:
  `Set-Location frontend; npm run typecheck; npm run build`
- **Start Dev Servers (Windows PowerShell)**:
  `.\scripts\dev.ps1` (or start Backend `uvicorn` on `:8000` and Frontend `vite` on `:3000` outside sandbox for browser access)

## 3. Mandatory Cross-Stack Sync Matrix

When changing ANY shared domain contract, update ALL synced files in the same task:

1. **Schema / Enum change** (`LayoutType`, `DesignStyle`, `TransitionType`, `AnimationType`, `OverlayKind`):
   - `backend/models/schemas.py` ↔ `frontend/src/types/index.ts` ↔ `frontend/src/data/themes.ts` ↔ `backend/mcp_server.py`
2. **Slide Layout / Design Style change**:
   - `frontend/src/components/SlidePreview.tsx` ↔ `backend/services/doc_service.py` (strict 1:1 parity per `.agents/rules/slide-design.md`)
3. **Transition / Animation change**:
   - `frontend/src/index.css` ↔ `backend/services/pptx_animations.py` (strict ECMA-376 Part 1 XML)
4. **Conversion Rule change**:
   - `backend/rules/*.md` ↔ `backend/services/conversion_rules.py` ↔ `backend/tests/test_conversion_pipeline.py`

## 4. Non-Negotiable Engineering Guardrails

- **Never touch or expose secrets**: Do not read, print, commit, or overwrite `.env`, `mcp_config.json`, or API keys.
- **Never skip verification**: No code task is complete until `scripts/verify_all.py` exits `0` (invariants + tests + typecheck + build).
- **Regression test every fix**: Every bug fix or new layout/export capability MUST add or extend a test in `backend/tests/test_conversion_pipeline.py`.
- **Windows PowerShell 5.1 shell discipline**: Use `;` (never `&&`/`||`) when chaining commands in PowerShell 5.1; use `backend\.venv\Scripts\python.exe` for Python tasks.
- **Read workspace rules & skills**: Follow `.agents/rules/slide-design.md` and `.agents/rules/engineering-workflow.md`; load `.agents/skills/*/SKILL.md` for specialized procedures.
