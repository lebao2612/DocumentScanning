---
name: add-slide-feature
description: >-
  Step-by-step cross-stack runbook for adding or modifying any slide layout, DesignStyle,
  theme, transition, animation, or overlay component in DocumentScanning with guaranteed
  1:1 parity across Web Studio, PowerPoint (.pptx), Word (.docx), and MCP server.
---

# Cross-Stack Slide Feature Runbook (`add-slide-feature`)

## Checklist (Update ALL Synced Layers in One Task)

1. **Canonical Contract (Backend + Frontend + MCP)**:
   - Update Pydantic literals/fields in `backend/models/schemas.py`.
   - Mirror exact types in `frontend/src/types/index.ts`.
   - Add UI option metadata & defaults in `frontend/src/data/themes.ts`.
   - Sync `list_themes()` catalog in `backend/mcp_server.py`.

2. **Web Studio Canvas (`frontend/src/components/SlidePreview.tsx`)**:
   - Use `pt()` / `ptFixed()` (`1pt = 0.1042cqw`) for exact 16:9 proportional scaling.
   - Preserve CSS Grid `subgrid` on multi-column rows and wrap every interactive component in `EditableSlideBlock` with stable canonical `blockKey`.
   - Never use thick `borderTopWidth` on rounded cards (use `getCardStyle` + `renderTopAccent`).
   - Never place `.anim-*` animation classes on the same DOM element that uses `transform: translate(-50%, -50%)` for layout centering — always use an outer static positioning wrapper + inner animated child.
   - Expose controls in `ThemePicker.tsx` and/or `SlideInspector.tsx` if user-configurable.

3. **PowerPoint 1:1 Engine (`backend/services/doc_service.py` & `pptx_animations.py`)**:
   - Mirror geometry, typography, design styles (`_add_styled_card_surface`, `_add_soft_shadow`), and `block_offsets` transforms 1:1.
   - Group composite components via `_group_shapes_on_slide()` (`<p:grpSp>`); keep Charts and Tables top-level `<p:graphicFrame>`.
   - Use strictly ECMA-376 Part 1 XML for any transition/animation in `backend/services/pptx_animations.py`.

4. **Word Export (`backend/services/doc_service.py` `generate_word`)**:
   - Ensure the new layout/data renders cleanly in `.docx` (no silent loss of items, tables, charts, or KPIs).

5. **Regression Test & Full Verification**:
   - Add a dedicated assertion in `backend/tests/test_conversion_pipeline.py` (OOXML integrity + geometry/structure check).
   - Run `backend\.venv\Scripts\python.exe scripts\verify_all.py` and confirm exit code `0`.
