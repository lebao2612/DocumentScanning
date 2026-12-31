---
name: visual-qa-slide
description: >-
  Visual QA and geometric audit workflow for SlideScan AI Studio: inspecting rendered slides,
  exported PPTX bounding boxes, DOCX chart PNGs, contrast ratios, and CSS animation alignment.
  Use whenever fixing visual defects, spacing, overlapping text, or verifying UI polish.
---

# Visual QA & Geometry Audit (`visual-qa-slide`)

## Audit Procedure

1. **Inspect Geometry Programmatically (PPTX)**:
   - Export sample decks (`get_sample_lesson_plan()` and `get_sample_research_plan()`) via `generate_ppt()`.
   - Verify bounding boxes of `<p:grpSp>` cards stay inside 16:9 safe margins (`left >= 0.55"`, `right <= 12.78"`, `bottom <= 6.90"`), have comfortable non-cramped width, and do not overlap sibling groups.
   - Verify readable typography (`title >= 16.5pt`, `body >= 14pt`) and non-zero contrast against custom dark/light backgrounds.

2. **Inspect Rendered Images (DOCX Charts & Backgrounds)**:
   - Render Pillow PNGs via `services/chart_renderer.py` or `services/themes.py` to scratch files inside the conversation artifact scratch directory, then open with `read_file` to visually inspect Vietnamese diacritics, label padding, legend clipping, and tick formatting.

3. **Web Studio Live Check**:
   - Check CSS `transform` conflicts: verify no animated child overwrites an inline centering `translate(-50%, -50%)`.
   - Check all 4 `DesignStyle`s (`modern_bento`, `editorial_minimal`, `bold_swiss`, `classic_card`) across light and dark themes (`academic_navy`, `midnight_tech`).
   - Confirm Edit Mode (`overflow-visible`) allows dragging/resizing without clipping, while Present Mode (`overflow-hidden`) plays transitions & logical choreography cleanly.
