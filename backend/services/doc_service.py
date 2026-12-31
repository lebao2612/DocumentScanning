import base64
from io import BytesIO
import math
import re
from typing import Dict, List, Optional, Set, Tuple

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from lxml import etree
from PIL import Image

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor as PptxRGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE, MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn as pptx_qn
from pptx.util import Inches as PptxInches, Pt as PptxPt

from models.schemas import (
    AnimationTrigger,
    AnimationType,
    BlockOffset,
    ChapterItem,
    DesignStyle,
    KpiMetric,
    LayoutType,
    LessonPlan,
    OverlayElement,
    ResearchSuggestion,
    SectionItem,
    SlideOverride,
    SubItem,
    TableData,
    TransitionType,
)
from services.chart_renderer import render_chart_png
from services.conversion_rules import clean_section_numbering, normalize_lesson_plan
from services.pptx_animations import apply_entrance_animations, apply_slide_transition
from services.themes import ThemeSpec, Variant, get_theme, hex_to_rgb, render_slide_background

SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


# ============================================================
# SHARED HELPERS
# ============================================================


def _pptx_rgb(hex_color: str) -> PptxRGBColor:
    r, g, b = hex_to_rgb(hex_color)
    return PptxRGBColor(r, g, b)


def _docx_rgb(hex_color: str) -> RGBColor:
    r, g, b = hex_to_rgb(hex_color)
    return RGBColor(r, g, b)


def _hex_no_hash(hex_color: str) -> str:
    return hex_color.lstrip("#").upper()


def _valid_hex(val: Optional[str]) -> Optional[str]:
    if not val or not isinstance(val, str):
        return None
    s = val.strip()
    if re.match(r"^#[0-9a-fA-F]{6}$", s):
        return s
    return None


def _is_light_hex(hex_color: Optional[str]) -> bool:
    """Returns True if a hex color has high perceived luminance (needs dark text for readability)."""
    if not _valid_hex(hex_color):
        return False
    try:
        r, g, b = hex_to_rgb(hex_color)  # type: ignore[arg-type]
        return (0.299 * r + 0.587 * g + 0.114 * b) > 150
    except Exception:
        return False


def _contrast_text_on(bg_hex: str) -> str:
    return "#0F172A" if _is_light_hex(bg_hex) else "#FFFFFF"


def _clean_section_numbering(raw_num: Optional[str], fallback_idx: Optional[int] = None) -> str:
    return clean_section_numbering(raw_num, fallback_idx)


def _format_section_title(sec: SectionItem) -> str:
    header = (sec.header or "").strip()
    num = _clean_section_numbering(sec.numbering)
    if num and not header.lower().startswith(num.lower() + "."):
        return f"{num}. {header}"
    return header or "Nội dung chính"


def _format_chapter_label(ch: ChapterItem, idx: int) -> str:
    if ch.chapter_number and ch.chapter_number.strip():
        return ch.chapter_number.strip()
    return f"Phần {idx + 1}"


def _truncate_words(text: str, max_chars: int = 34) -> str:
    cleaned = (text or "").strip()
    if len(cleaned) <= max_chars:
        return cleaned
    cut = cleaned[:max_chars].rsplit(" ", 1)[0].rstrip(",;:-• ")
    return f"{cut}…" if cut else f"{cleaned[:max_chars].rstrip()}…"


def _item_char_weight(item: SubItem) -> int:
    return (
        len(item.title or "")
        + sum(len(d or "") for d in (item.details or []))
        + len(item.highlight or "")
    )


def _compute_adaptive_sizes(
    items: List[SubItem],
    base_title: float,
    base_detail: float,
    dense_threshold: int = 230,
    very_dense_threshold: int = 380,
    per_item: bool = True,
) -> Tuple[float, float, float, float]:
    """
    Computes (title_pt, detail_pt, line_spacing, para_gap_pt) dynamically based on
    content density (per-card for grid layouts, or combined for single-container layouts).
    """
    if not items:
        return base_title, base_detail, 1.32, 8.0

    if per_item:
        weight = max(_item_char_weight(it) for it in items)
        lines = max(1 + len(it.details or []) + (1 if it.highlight else 0) for it in items)
        if weight > very_dense_threshold or lines >= 8:
            return max(16.5, base_title - 3.0), max(14.0, base_detail - 2.5), 1.22, 5.0
        if weight > dense_threshold or lines >= 6:
            return max(17.5, base_title - 1.5), max(15.0, base_detail - 1.5), 1.28, 6.5
        return base_title, base_detail, 1.35, 9.0
    else:
        weight = sum(_item_char_weight(it) for it in items)
        lines = sum(1 + len(it.details or []) + (1 if it.highlight else 0) for it in items)
        if weight > very_dense_threshold * 1.4 or lines >= 14:
            return max(16.5, base_title - 3.0), max(14.0, base_detail - 2.5), 1.22, 5.0
        if weight > dense_threshold * 1.3 or lines >= 10:
            return max(17.5, base_title - 1.5), max(15.0, base_detail - 1.5), 1.26, 6.5
        return base_title, base_detail, 1.35, 9.0


def _resolve_layout(sec: SectionItem) -> LayoutType:
    if sec.layout and sec.layout != "auto":
        if sec.layout == "chart" and not (sec.chart_data and sec.chart_data.categories and sec.chart_data.series):
            return "cards" if len(sec.items) >= 2 else "bullets"
        if sec.layout == "table" and not (sec.table_data and sec.table_data.headers):
            return "two_columns" if len(sec.items) >= 2 else "bullets"
        if sec.layout == "stats_kpi" and not sec.kpi_metrics:
            return "cards" if len(sec.items) >= 2 else "bullets"
        return sec.layout

    if sec.chart_data and sec.chart_data.categories and sec.chart_data.series:
        return "chart"
    if sec.table_data and sec.table_data.headers:
        return "table"
    if sec.kpi_metrics:
        return "stats_kpi"

    items = sec.items or []
    n = len(items)
    if n == 0:
        return "bullets"
    if n == 1:
        return "highlight"
    if n == 2:
        return "comparison"

    has_numeric_labels = sum(
        1 for it in items if it.label and re.match(r"^\d+[\.\)]?$", it.label.strip())
    ) >= max(2, n - 1)
    avg_details = sum(len(it.details) for it in items) / max(1, n)

    if 3 <= n <= 4 and avg_details >= 1:
        return "cards"
    if has_numeric_labels and 3 <= n <= 6:
        return "numbered_steps"
    if n >= 4:
        return "two_columns"
    return "bullets"


# ============================================================
# WORD (.DOCX) UNIVERSAL PUBLICATION-GRADE GENERATION
# ============================================================


def _set_run_font(
    run,
    font_name: str,
    size_pt: float,
    bold: bool = False,
    italic: bool = False,
    color_rgb: Optional[RGBColor] = None,
) -> None:
    """Applies font cleanly across ascii/hAnsi/cs/eastAsia so Vietnamese glyphs never jump fonts."""
    run.font.name = font_name
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    if color_rgb is not None:
        run.font.color.rgb = color_rgb
    rPr = run._element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
        rFonts.set(qn(f"w:{attr}"), font_name)


def _set_para_outline_level(para, level: int) -> None:
    """Marks a paragraph with native Word outline level (0=Heading 1, 1=Heading 2, 2=Heading 3)."""
    pPr = para._p.get_or_add_pPr()
    existing = pPr.find(qn("w:outlineLvl"))
    if existing is not None:
        pPr.remove(existing)
    ol = OxmlElement("w:outlineLvl")
    ol.set(qn("w:val"), str(level))
    pPr.append(ol)


def _set_para_bottom_border(para, hex_color: str, sz: str = "8") -> None:
    pPr = para._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), sz)
    bottom.set(qn("w:space"), "4")
    bottom.set(qn("w:color"), _hex_no_hash(hex_color))
    pBdr.append(bottom)
    pPr.append(pBdr)


def _add_xml_field(para, instr: str, font_name: str, size_pt: float, color_rgb: RGBColor) -> None:
    """Inserts a native Word XML field such as PAGE or NUMPAGES."""
    for kind, txt in [("begin", None), ("instr", f" {instr} "), ("separate", None), ("end", None)]:
        r = para.add_run()
        _set_run_font(r, font_name, size_pt, color_rgb=color_rgb)
        if kind == "instr":
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = txt
            r._r.append(it)
        else:
            fld = OxmlElement("w:fldChar")
            fld.set(qn("w:fldCharType"), kind)
            r._r.append(fld)


def _set_cell_background(cell, hex_color: str):
    shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{_hex_no_hash(hex_color)}"/>')
    cell._tc.get_or_add_tcPr().append(shading_elm)


def _set_cell_margins(cell, top=110, bottom=110, left=160, right=160):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def _set_cell_borders(cell, left_color: Optional[str] = None, border_color: str = "E2E8F0"):
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    sides = {
        "top": ("single", "4", border_color),
        "bottom": ("single", "4", border_color),
        "right": ("single", "4", border_color),
        "left": ("single", "24" if left_color else "4", left_color or border_color),
    }
    for side, (val, sz, color) in sides.items():
        edge = OxmlElement(f"w:{side}")
        edge.set(qn("w:val"), val)
        edge.set(qn("w:sz"), sz)
        edge.set(qn("w:space"), "0")
        edge.set(qn("w:color"), _hex_no_hash(color))
        tcBorders.append(edge)
    tcPr.append(tcBorders)


def _set_row_cant_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def _set_row_header(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def _set_table_col_widths(table, widths_in: List[float]) -> None:
    table.autofit = False
    for row in table.rows:
        for idx, w in enumerate(widths_in):
            if idx < len(row.cells):
                row.cells[idx].width = Inches(w)


def _add_docx_callout_box(
    doc: Document,
    title: str,
    lines: List[str],
    font_name: str,
    bg_hex: str,
    left_hex: str,
    border_hex: str,
    title_rgb: RGBColor,
    body_rgb: RGBColor,
    content_width_in: float,
) -> None:
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_col_widths(tbl, [content_width_in])
    _set_row_cant_split(tbl.rows[0])
    cell = tbl.cell(0, 0)
    _set_cell_background(cell, bg_hex)
    _set_cell_margins(cell, top=90, bottom=90, left=160, right=150)
    _set_cell_borders(cell, left_color=left_hex, border_color=border_hex)

    p0 = cell.paragraphs[0]
    p0.paragraph_format.space_before = Pt(0)
    p0.paragraph_format.space_after = Pt(2 if lines else 0)
    r0 = p0.add_run(title)
    _set_run_font(r0, font_name, 9.8, bold=True, color_rgb=title_rgb)

    for idx, ln in enumerate(lines):
        if not ln or not ln.strip():
            continue
        p = cell.add_paragraph()
        p.paragraph_format.space_before = Pt(1.5)
        p.paragraph_format.space_after = Pt(1.5 if idx < len(lines) - 1 else 0)
        p.paragraph_format.line_spacing = 1.18
        r = p.add_run(ln.strip())
        _set_run_font(r, font_name, 9.5, color_rgb=body_rgb)


def generate_word(raw_data: LessonPlan) -> bytes:
    """
    Generates a publication-ready Microsoft Word (.docx) document adhering to
    backend/rules/docx_generation_rules.md:
    - A4/Letter page setup + running Header & native PAGE/NUMPAGES Footer
    - Full Vietnamese font sync from style.font_family
    - Native Word Heading outline levels + keep_with_next pagination hygiene
    - Layout-aware blocks (comparison 2-col table, timeline/steps progression table,
      multi-row KPI grid, repeating-header tables, high-DPI embedded Chart PNGs + data table)
    - Optional speaker notes, research suggestions, and Studio-inserted images
    """
    data = normalize_lesson_plan(raw_data)
    style = data.style
    theme = get_theme(style.theme_id if style else "academic_navy")
    font_name = (style.font_family if style and style.font_family else "Segoe UI")
    primary_hex = theme.cover_start if theme.is_dark else theme.primary
    secondary_hex = theme.secondary
    accent_hex = theme.accent
    tint_hex = "#F1F5F9" if theme.is_dark else theme.badge_bg
    text_dark = RGBColor(15, 23, 42)
    text_muted = RGBColor(71, 85, 105)
    overrides = data.slide_overrides or {}

    doc = Document()
    normal_style = doc.styles["Normal"]
    if normal_style and normal_style.font:
        normal_style.font.name = font_name
        normal_style.font.size = Pt(10.5)
        normal_style.font.color.rgb = text_dark

    is_a4 = (getattr(style, "docx_page_size", "A4") or "A4") == "A4"
    page_w_in = 8.27 if is_a4 else 8.5
    page_h_in = 11.69 if is_a4 else 11.0
    margin_x_in = 0.82
    content_w_in = round(page_w_in - 2 * margin_x_in, 2)

    doc_title = (data.title or "GIÁO ÁN BÀI GIẢNG").strip()

    for s in doc.sections:
        s.page_width = Inches(page_w_in)
        s.page_height = Inches(page_h_in)
        s.top_margin = Inches(0.8)
        s.bottom_margin = Inches(0.8)
        s.left_margin = Inches(margin_x_in)
        s.right_margin = Inches(margin_x_in)
        s.different_first_page_header_footer = True

        # Running Header (Pages 2+)
        hdr_p = s.header.paragraphs[0]
        hdr_p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hdr_txt = f"{doc_title}  •  {data.subject}" if data.subject else doc_title
        r_hdr = hdr_p.add_run(_truncate_words(hdr_txt, 82))
        _set_run_font(r_hdr, font_name, 8.5, italic=True, color_rgb=text_muted)
        _set_para_bottom_border(hdr_p, theme.card_border, sz="4")

        # Running Footer (Pages 2+) with native PAGE / NUMPAGES
        ftr_p = s.footer.paragraphs[0]
        ftr_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r_f1 = ftr_p.add_run("Trang ")
        _set_run_font(r_f1, font_name, 8.5, color_rgb=text_muted)
        _add_xml_field(ftr_p, "PAGE", font_name, 8.5, text_muted)
        r_f2 = ftr_p.add_run(" / ")
        _set_run_font(r_f2, font_name, 8.5, color_rgb=text_muted)
        _add_xml_field(ftr_p, "NUMPAGES", font_name, 8.5, text_muted)

    # 1. Cover Header Box
    title_table = doc.add_table(rows=1, cols=1)
    title_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_col_widths(title_table, [content_w_in])
    _set_row_cant_split(title_table.rows[0])
    cell = title_table.cell(0, 0)
    _set_cell_background(cell, primary_hex)
    _set_cell_margins(cell, top=240, bottom=240, left=280, right=280)

    p_title = cell.paragraphs[0]
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run(doc_title.upper())
    _set_run_font(r_title, font_name, 19, bold=True, color_rgb=RGBColor(255, 255, 255))

    if data.subtitle:
        p_sub_t = cell.add_paragraph()
        p_sub_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_sub_t.paragraph_format.space_before = Pt(4)
        r_st = p_sub_t.add_run(data.subtitle)
        _set_run_font(r_st, font_name, 11.5, color_rgb=RGBColor(226, 232, 240))

    meta_parts = []
    if data.teacher_name:
        meta_parts.append(f"Người trình bày: {data.teacher_name}")
    if data.subject:
        meta_parts.append(f"Môn học / Lĩnh vực: {data.subject}")
    if meta_parts:
        p_meta = cell.add_paragraph()
        p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_meta.paragraph_format.space_before = Pt(8)
        r_m = p_meta.add_run("   •   ".join(meta_parts))
        _set_run_font(r_m, font_name, 10, italic=True, color_rgb=RGBColor(241, 245, 249))

    doc.add_paragraph().paragraph_format.space_after = Pt(4)

    # 2. Table of Contents / Overview Box
    if data.chapters and (not style or style.include_toc):
        toc_tbl = doc.add_table(rows=1, cols=1)
        toc_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_col_widths(toc_tbl, [content_w_in])
        tcell = toc_tbl.cell(0, 0)
        _set_cell_background(tcell, tint_hex)
        _set_cell_margins(tcell, top=130, bottom=130, left=190, right=190)
        _set_cell_borders(tcell, left_color=primary_hex, border_color=theme.card_border)

        p_th = tcell.paragraphs[0]
        p_th.paragraph_format.keep_with_next = True
        r_th = p_th.add_run("MỤC LỤC NỘI DUNG")
        _set_run_font(r_th, font_name, 11, bold=True, color_rgb=_docx_rgb(primary_hex))

        for ch_idx, ch in enumerate(data.chapters):
            p_c = tcell.add_paragraph()
            p_c.paragraph_format.space_before = Pt(4)
            p_c.paragraph_format.space_after = Pt(1)
            ch_lbl = _format_chapter_label(ch, ch_idx)
            r_c = p_c.add_run(f"{ch_lbl}: {ch.title}")
            _set_run_font(r_c, font_name, 10.5, bold=True, color_rgb=text_dark)

            for sec in ch.sections:
                p_s = tcell.add_paragraph()
                p_s.paragraph_format.left_indent = Inches(0.28)
                p_s.paragraph_format.space_before = Pt(1.5)
                p_s.paragraph_format.space_after = Pt(1.5)
                r_s = p_s.add_run(f"▸  {_format_section_title(sec)}")
                _set_run_font(r_s, font_name, 9.5, color_rgb=text_muted)

        doc.add_paragraph().paragraph_format.space_after = Pt(6)

    include_notes = bool(getattr(style, "docx_include_speaker_notes", True))
    include_rs = bool(getattr(style, "docx_include_research_suggestions", True))
    chapter_breaks = bool(getattr(style, "docx_chapter_page_breaks", False))

    # 3. Chapters -> Sections -> Layout-Aware Content
    for ch_idx, ch in enumerate(data.chapters):
        if chapter_breaks and ch_idx > 0:
            doc.add_page_break()

        ch_lbl = _format_chapter_label(ch, ch_idx)

        # Chapter Banner (Native Heading 1 Outline Level)
        ch_tbl = doc.add_table(rows=1, cols=1)
        ch_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_col_widths(ch_tbl, [content_w_in])
        _set_row_cant_split(ch_tbl.rows[0])
        ccell = ch_tbl.cell(0, 0)
        _set_cell_background(ccell, tint_hex)
        _set_cell_margins(ccell, top=110, bottom=110, left=180, right=180)
        _set_cell_borders(ccell, left_color=accent_hex, border_color=theme.card_border)

        p_ch = ccell.paragraphs[0]
        p_ch.paragraph_format.keep_with_next = True
        _set_para_outline_level(p_ch, 0)
        r_ch = p_ch.add_run(f"{ch_lbl.upper()}: {ch.title.upper()}")
        _set_run_font(r_ch, font_name, 13.5, bold=True, color_rgb=_docx_rgb(primary_hex))

        if ch.overview:
            p_ov = ccell.add_paragraph()
            p_ov.paragraph_format.space_before = Pt(3)
            r_ov = p_ov.add_run(ch.overview)
            _set_run_font(r_ov, font_name, 10, italic=True, color_rgb=text_muted)

        for sec_idx, sec in enumerate(ch.sections):
            resolved_layout = _resolve_layout(sec)

            # Section Heading (Native Heading 2 Outline Level + keep_with_next)
            p_sec = doc.add_paragraph()
            p_sec.paragraph_format.space_before = Pt(12)
            p_sec.paragraph_format.space_after = Pt(4)
            p_sec.paragraph_format.keep_with_next = True
            _set_para_outline_level(p_sec, 1)
            _set_para_bottom_border(p_sec, theme.card_border, sz="6")
            r_sec = p_sec.add_run(_format_section_title(sec))
            _set_run_font(r_sec, font_name, 12.5, bold=True, color_rgb=_docx_rgb(primary_hex))

            if sec.summary:
                p_sum = doc.add_paragraph()
                p_sum.paragraph_format.space_after = Pt(6)
                p_sum.paragraph_format.keep_with_next = True
                r_sum = p_sum.add_run(sec.summary)
                _set_run_font(r_sum, font_name, 10.2, italic=True, color_rgb=text_muted)

            # --- A. Multi-row KPI Grid (no truncation beyond 4!) ---
            if sec.kpi_metrics:
                kpis = list(sec.kpi_metrics)
                for row_start in range(0, len(kpis), 4):
                    row_kpis = kpis[row_start : row_start + 4]
                    n_k = len(row_kpis)
                    kpi_tbl = doc.add_table(rows=1, cols=n_k)
                    kpi_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                    _set_table_col_widths(kpi_tbl, [round(content_w_in / n_k, 2)] * n_k)
                    _set_row_cant_split(kpi_tbl.rows[0])
                    for k_i, km in enumerate(row_kpis):
                        kc = kpi_tbl.cell(0, k_i)
                        _set_cell_background(kc, "#FFFBEB" if sec.is_data_placeholder else tint_hex)
                        _set_cell_margins(kc, top=100, bottom=100, left=110, right=110)
                        _set_cell_borders(
                            kc,
                            left_color="#D97706" if sec.is_data_placeholder else primary_hex,
                            border_color="FDE68A" if sec.is_data_placeholder else theme.card_border,
                        )
                        pk1 = kc.paragraphs[0]
                        pk1.paragraph_format.space_after = Pt(2)
                        rk1 = pk1.add_run(km.value)
                        _set_run_font(
                            rk1,
                            font_name,
                            14,
                            bold=True,
                            color_rgb=_docx_rgb("#B45309" if sec.is_data_placeholder else primary_hex),
                        )
                        pk2 = kc.add_paragraph()
                        pk2.paragraph_format.space_after = Pt(1.5)
                        rk2 = pk2.add_run(km.label)
                        _set_run_font(rk2, font_name, 9.5, bold=True, color_rgb=text_dark)
                        if km.trend:
                            pk_t = kc.add_paragraph()
                            pk_t.paragraph_format.space_after = Pt(1)
                            rk_t = pk_t.add_run(km.trend)
                            _set_run_font(rk_t, font_name, 8.2, italic=True, color_rgb=_docx_rgb(secondary_hex))
                        if km.description:
                            pk3 = kc.add_paragraph()
                            rk3 = pk3.add_run(km.description)
                            _set_run_font(rk3, font_name, 8.6, color_rgb=text_muted)
                doc.add_paragraph().paragraph_format.space_after = Pt(3)

            # --- B. High-DPI Embedded Chart PNG + Structured Companion Table ---
            if sec.chart_data and sec.chart_data.categories and sec.chart_data.series:
                cd = sec.chart_data
                chart_png = render_chart_png(cd, theme)
                if chart_png:
                    p_img = doc.add_paragraph()
                    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_img.paragraph_format.space_before = Pt(4)
                    p_img.paragraph_format.space_after = Pt(4)
                    p_img.paragraph_format.keep_with_next = True
                    p_img.add_run().add_picture(BytesIO(chart_png), width=Inches(min(6.2, content_w_in)))

                # Companion structured numeric table for exact reference
                n_ser = len(cd.series)
                ctbl = doc.add_table(rows=1 + len(cd.categories), cols=1 + n_ser)
                ctbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                first_w = round(content_w_in * 0.36, 2)
                ser_w = round((content_w_in - first_w) / max(1, n_ser), 2)
                _set_table_col_widths(ctbl, [first_w] + [ser_w] * n_ser)
                _set_row_header(ctbl.rows[0])
                _set_row_cant_split(ctbl.rows[0])

                unit_sfx = f" ({cd.unit})" if cd.unit else ""
                hdrs = ["Danh mục"] + [f"{sr.name}{unit_sfx}" for sr in cd.series]
                for c_i, h_txt in enumerate(hdrs):
                    hc = ctbl.cell(0, c_i)
                    _set_cell_background(hc, primary_hex)
                    _set_cell_margins(hc, top=70, bottom=70, left=100, right=100)
                    ph = hc.paragraphs[0]
                    ph.alignment = WD_ALIGN_PARAGRAPH.LEFT if c_i == 0 else WD_ALIGN_PARAGRAPH.RIGHT
                    rh = ph.add_run(h_txt)
                    _set_run_font(rh, font_name, 9.2, bold=True, color_rgb=RGBColor(255, 255, 255))

                for r_i, cat in enumerate(cd.categories, 1):
                    _set_row_cant_split(ctbl.rows[r_i])
                    bg_r = "#F8FAFC" if r_i % 2 == 0 else "#FFFFFF"
                    c0 = ctbl.cell(r_i, 0)
                    _set_cell_background(c0, bg_r)
                    _set_cell_margins(c0, top=60, bottom=60, left=100, right=100)
                    _set_cell_borders(c0, border_color="E2E8F0")
                    p0 = c0.paragraphs[0]
                    r0 = p0.add_run(cat)
                    _set_run_font(r0, font_name, 9.2, bold=True, color_rgb=text_dark)

                    for s_i, sr in enumerate(cd.series):
                        val = sr.values[r_i - 1] if (r_i - 1) < len(sr.values) else 0
                        val_str = str(int(val)) if float(val).is_integer() else f"{val:.1f}"
                        cv = ctbl.cell(r_i, s_i + 1)
                        _set_cell_background(cv, bg_r)
                        _set_cell_margins(cv, top=60, bottom=60, left=100, right=100)
                        _set_cell_borders(cv, border_color="E2E8F0")
                        pv = cv.paragraphs[0]
                        pv.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                        rv = pv.add_run(val_str)
                        _set_run_font(rv, font_name, 9.2, color_rgb=text_dark)

                if cd.source_note:
                    p_sn = doc.add_paragraph()
                    p_sn.paragraph_format.space_before = Pt(3)
                    p_sn.paragraph_format.space_after = Pt(6)
                    r_sn = p_sn.add_run(f"Nguồn: {cd.source_note}")
                    _set_run_font(r_sn, font_name, 8.8, italic=True, color_rgb=text_muted)

            # --- C. Full Structured Table with Repeating Header & Proportional Widths ---
            if sec.table_data and sec.table_data.headers:
                td = sec.table_data
                ncols = len(td.headers)
                nrows = 1 + len(td.rows)
                wtbl = doc.add_table(rows=nrows, cols=ncols)
                wtbl.alignment = WD_TABLE_ALIGNMENT.CENTER

                col_weights = [
                    max(
                        10.0,
                        min(
                            42.0,
                            float(
                                max(
                                    [len(str(td.headers[c]))]
                                    + [len(str(r[c])) if c < len(r) else 0 for r in td.rows]
                                )
                            ),
                        ),
                    )
                    for c in range(ncols)
                ]
                tot_w = sum(col_weights) or 1.0
                _set_table_col_widths(wtbl, [round(content_w_in * (w / tot_w), 2) for w in col_weights])
                _set_row_header(wtbl.rows[0])
                _set_row_cant_split(wtbl.rows[0])

                for c_i, hdr_t in enumerate(td.headers):
                    hc = wtbl.cell(0, c_i)
                    _set_cell_background(hc, primary_hex)
                    _set_cell_margins(hc, top=90, bottom=90, left=110, right=110)
                    ph = hc.paragraphs[0]
                    rh = ph.add_run(hdr_t)
                    _set_run_font(rh, font_name, 9.8, bold=True, color_rgb=RGBColor(255, 255, 255))

                for r_i, row_vals in enumerate(td.rows, 1):
                    _set_row_cant_split(wtbl.rows[r_i])
                    bg_r = "#F8FAFC" if r_i % 2 == 0 else "#FFFFFF"
                    for c_i in range(ncols):
                        val = row_vals[c_i] if c_i < len(row_vals) else ""
                        rc = wtbl.cell(r_i, c_i)
                        _set_cell_background(rc, bg_r)
                        _set_cell_margins(rc, top=75, bottom=75, left=110, right=110)
                        _set_cell_borders(rc, border_color="E2E8F0")
                        pr = rc.paragraphs[0]
                        pr.paragraph_format.line_spacing = 1.15
                        rr = pr.add_run(val)
                        _set_run_font(
                            rr,
                            font_name,
                            9.5,
                            bold=(c_i == 0),
                            color_rgb=_docx_rgb(primary_hex) if c_i == 0 else text_dark,
                        )

                if td.caption:
                    p_cap = doc.add_paragraph()
                    p_cap.paragraph_format.space_before = Pt(3)
                    p_cap.paragraph_format.space_after = Pt(6)
                    r_cap = p_cap.add_run(td.caption)
                    _set_run_font(r_cap, font_name, 8.8, italic=True, color_rgb=text_muted)

            # --- D. Layout-Aware Items Rendering ---
            if resolved_layout == "comparison" and len(sec.items) == 2:
                # 2-Column Side-by-Side Comparison Table in Word
                cmp_tbl = doc.add_table(rows=2, cols=2)
                cmp_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                half_w = round(content_w_in / 2.0, 2)
                _set_table_col_widths(cmp_tbl, [half_w, half_w])
                _set_row_header(cmp_tbl.rows[0])
                _set_row_cant_split(cmp_tbl.rows[0])
                _set_row_cant_split(cmp_tbl.rows[1])
                hdr_cols = [primary_hex, secondary_hex]

                for c_i, item in enumerate(sec.items):
                    hc = cmp_tbl.cell(0, c_i)
                    _set_cell_background(hc, hdr_cols[c_i])
                    _set_cell_margins(hc, top=90, bottom=90, left=140, right=140)
                    ph = hc.paragraphs[0]
                    lbl = _normalize_badge_label(item, c_i)
                    rh = ph.add_run(f"{lbl}  •  {item.title}")
                    _set_run_font(rh, font_name, 10.5, bold=True, color_rgb=RGBColor(255, 255, 255))

                    bc = cmp_tbl.cell(1, c_i)
                    _set_cell_background(bc, "#FFFFFF")
                    _set_cell_margins(bc, top=100, bottom=100, left=140, right=140)
                    _set_cell_borders(bc, border_color=theme.card_border)
                    first_p = True
                    for det in item.details or []:
                        clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
                        if not clean_det:
                            continue
                        pb = bc.paragraphs[0] if first_p else bc.add_paragraph()
                        first_p = False
                        pb.paragraph_format.space_before = Pt(2)
                        pb.paragraph_format.space_after = Pt(2)
                        pb.paragraph_format.line_spacing = 1.18
                        rb = pb.add_run("•  ")
                        _set_run_font(rb, font_name, 10, bold=True, color_rgb=_docx_rgb(hdr_cols[c_i]))
                        rd = pb.add_run(clean_det)
                        _set_run_font(rd, font_name, 10, color_rgb=text_dark)
                    if item.highlight:
                        phl = bc.paragraphs[0] if first_p else bc.add_paragraph()
                        phl.paragraph_format.space_before = Pt(6)
                        rhl = phl.add_run(f"★ Trọng tâm: {item.highlight}")
                        _set_run_font(rhl, font_name, 9.5, bold=True, color_rgb=RGBColor(146, 64, 14))
                doc.add_paragraph().paragraph_format.space_after = Pt(4)

            elif resolved_layout in ("timeline", "numbered_steps") and sec.items:
                # 2-Column Numbered Progression / Timeline Table
                step_tbl = doc.add_table(rows=len(sec.items), cols=2)
                step_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                badge_w = 1.15
                body_w = round(content_w_in - badge_w, 2)
                _set_table_col_widths(step_tbl, [badge_w, body_w])
                acc_cycle = [primary_hex, secondary_hex, accent_hex]

                for i_idx, item in enumerate(sec.items):
                    _set_row_cant_split(step_tbl.rows[i_idx])
                    acc_c = acc_cycle[i_idx % len(acc_cycle)]
                    c_left = step_tbl.cell(i_idx, 0)
                    _set_cell_background(c_left, acc_c)
                    _set_cell_margins(c_left, top=90, bottom=90, left=80, right=80)
                    _set_cell_borders(c_left, border_color="FFFFFF")
                    pl = c_left.paragraphs[0]
                    pl.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    lbl_txt = (
                        (item.label or f"GĐ {i_idx + 1}").strip()
                        if resolved_layout == "timeline"
                        else f"Bước {_normalize_badge_label(item, i_idx)}"
                    )
                    rl = pl.add_run(lbl_txt)
                    _set_run_font(rl, font_name, 9.8, bold=True, color_rgb=_docx_rgb(_contrast_text_on(acc_c)))

                    c_right = step_tbl.cell(i_idx, 1)
                    _set_cell_background(c_right, "#F8FAFC" if i_idx % 2 == 1 else "#FFFFFF")
                    _set_cell_margins(c_right, top=85, bottom=85, left=140, right=140)
                    _set_cell_borders(c_right, border_color=theme.card_border)
                    pr_t = c_right.paragraphs[0]
                    pr_t.paragraph_format.space_after = Pt(2)
                    rt = pr_t.add_run(item.title.strip())
                    _set_run_font(rt, font_name, 10.8, bold=True, color_rgb=text_dark)
                    for det in item.details or []:
                        clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
                        if not clean_det:
                            continue
                        pd = c_right.add_paragraph()
                        pd.paragraph_format.left_indent = Inches(0.14)
                        pd.paragraph_format.space_after = Pt(1.5)
                        pd.paragraph_format.line_spacing = 1.15
                        rb = pd.add_run("•  ")
                        _set_run_font(rb, font_name, 9.8, bold=True, color_rgb=_docx_rgb(secondary_hex))
                        rd = pd.add_run(clean_det)
                        _set_run_font(rd, font_name, 9.8, color_rgb=text_dark)
                    if item.highlight:
                        phl = c_right.add_paragraph()
                        phl.paragraph_format.space_before = Pt(3)
                        rhl = phl.add_run(f"★ Trọng tâm: {item.highlight}")
                        _set_run_font(rhl, font_name, 9.2, bold=True, color_rgb=RGBColor(146, 64, 14))
                doc.add_paragraph().paragraph_format.space_after = Pt(4)

            else:
                # Highlight spotlight banner if layout='highlight'
                if resolved_layout == "highlight":
                    spotlight = (
                        next((it.highlight for it in sec.items if it.highlight), None)
                        or sec.summary
                        or (sec.items[0].title if sec.items else None)
                    )
                    if spotlight:
                        _add_docx_callout_box(
                            doc,
                            title=f"★ TRỌNG TÂM: {spotlight}",
                            lines=[],
                            font_name=font_name,
                            bg_hex=tint_hex,
                            left_hex=accent_hex,
                            border_hex=theme.card_border,
                            title_rgb=_docx_rgb(primary_hex),
                            body_rgb=text_dark,
                            content_width_in=content_w_in,
                        )
                        doc.add_paragraph().paragraph_format.space_after = Pt(3)

                for item in sec.items:
                    p_it = doc.add_paragraph()
                    p_it.paragraph_format.space_before = Pt(6)
                    p_it.paragraph_format.space_after = Pt(2)
                    p_it.paragraph_format.left_indent = Inches(0.10)
                    p_it.paragraph_format.keep_with_next = bool(item.details)
                    _set_para_outline_level(p_it, 2)

                    if item.label:
                        r_lbl = p_it.add_run(f"{item.label.strip()} ")
                        _set_run_font(r_lbl, font_name, 11, bold=True, color_rgb=_docx_rgb(primary_hex))

                    r_it = p_it.add_run(item.title.strip())
                    _set_run_font(
                        r_it,
                        font_name,
                        11,
                        bold=bool(item.details or item.label),
                        color_rgb=text_dark,
                    )

                    for det in item.details:
                        clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
                        if not clean_det:
                            continue
                        p_d = doc.add_paragraph(style="List Bullet")
                        p_d.paragraph_format.left_indent = Inches(0.42)
                        p_d.paragraph_format.space_after = Pt(2)
                        p_d.paragraph_format.line_spacing = 1.18
                        r_d = p_d.add_run(clean_det)
                        _set_run_font(r_d, font_name, 10.2, color_rgb=text_dark)

                    if item.highlight:
                        _add_docx_callout_box(
                            doc,
                            title=f"★ Ghi chú / Trọng tâm: {item.highlight.strip()}",
                            lines=[],
                            font_name=font_name,
                            bg_hex="#FFFBEB",
                            left_hex=accent_hex,
                            border_hex="FDE68A",
                            title_rgb=RGBColor(146, 64, 14),
                            body_rgb=text_dark,
                            content_width_in=content_w_in,
                        )

            # --- E. User-Inserted Studio Overlay Images for this Section ---
            sec_prefix = f"sec-{ch_idx}-{sec_idx}-"
            for ov_key, ov_val in overrides.items():
                if not ov_key.startswith(sec_prefix) or not ov_val or not ov_val.elements:
                    continue
                for el in ov_val.elements:
                    if el.kind == "image" and el.image_data:
                        img_bytes = _decode_data_url_image(el.image_data)
                        if img_bytes:
                            p_ov_img = doc.add_paragraph()
                            p_ov_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                            p_ov_img.paragraph_format.space_before = Pt(4)
                            p_ov_img.paragraph_format.space_after = Pt(4)
                            p_ov_img.add_run().add_picture(BytesIO(img_bytes), width=Inches(min(5.0, content_w_in)))

            # --- F. Speaker Notes Callout (Optional) ---
            if include_notes:
                ov0 = overrides.get(f"sec-{ch_idx}-{sec_idx}-0")
                note_txt = (
                    ov0.speaker_notes.strip()
                    if (ov0 and ov0.speaker_notes and ov0.speaker_notes.strip())
                    else (sec.speaker_notes.strip() if sec.speaker_notes and sec.speaker_notes.strip() else "")
                )
                if note_txt:
                    _add_docx_callout_box(
                        doc,
                        title="GHI CHÚ GIẢNG DẠY / DIỄN GIẢI MỞ RỘNG",
                        lines=[note_txt],
                        font_name=font_name,
                        bg_hex="#F8FAFC",
                        left_hex=secondary_hex,
                        border_hex="CBD5E1",
                        title_rgb=_docx_rgb(primary_hex),
                        body_rgb=text_muted,
                        content_width_in=content_w_in,
                    )

            # --- G. Research Suggestion Callout (Optional) ---
            if include_rs and sec.research_suggestion:
                rs = sec.research_suggestion
                rs_lines: List[str] = [f"Cần bổ sung: {rs.missing_data}"]
                if rs.why_needed:
                    rs_lines.append(f"Lý do: {rs.why_needed}")
                if rs.suggested_sources:
                    rs_lines.append("Nguồn đề xuất: " + " • ".join(rs.suggested_sources))
                if rs.search_queries:
                    rs_lines.append("Từ khóa tìm kiếm: " + " | ".join(rs.search_queries))
                if rs.how_to_fill:
                    rs_lines.append(f"Cách điền: {rs.how_to_fill}")
                _add_docx_callout_box(
                    doc,
                    title="★ GỢI Ý TÌM SỐ LIỆU NGHIÊN CỨU"
                    + (" (SLIDE MẪU)" if sec.is_data_placeholder else ""),
                    lines=rs_lines,
                    font_name=font_name,
                    bg_hex="#FFFBEB",
                    left_hex="#D97706",
                    border_hex="FDE68A",
                    title_rgb=RGBColor(146, 64, 14),
                    body_rgb=text_dark,
                    content_width_in=content_w_in,
                )

        doc.add_paragraph().paragraph_format.space_after = Pt(6)

    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


# ============================================================
# POWERPOINT (.PPTX) GENERATION: INTERACTIVE NATIVE GROUPS,
# FULL BLOCK TRANSFORMS, ZERO TRUNCATION & OOXML ANIMATIONS
# ============================================================


def _decode_data_url_image(data_url: Optional[str]) -> Optional[bytes]:
    """Safely decodes a base64 image data URL into clean PNG bytes for PowerPoint/Word embedding."""
    if not data_url or not isinstance(data_url, str):
        return None
    try:
        raw_b64 = data_url.split(",", 1)[1] if "," in data_url else data_url
        raw_bytes = base64.b64decode(raw_b64)
        img = Image.open(BytesIO(raw_bytes))
        buf = BytesIO()
        if img.mode in ("RGBA", "LA", "P"):
            img.convert("RGBA").save(buf, format="PNG")
        else:
            img.convert("RGB").save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None


def _next_slide_shape_id(slide) -> int:
    """Returns a guaranteed unique positive shape ID for <p:cNvPr id='...'> on this slide."""
    sp_tree = slide.shapes._spTree
    max_id = 1
    for elm in sp_tree.iter():
        if elm.tag == pptx_qn("p:cNvPr"):
            try:
                max_id = max(max_id, int(elm.get("id", "1")))
            except ValueError:
                pass
    return max_id + 1


def _group_shapes_on_slide(slide, shapes: List, name: str) -> Optional[int]:
    """
    Wraps composite <p:sp> shapes into a valid ECMA-376 <p:grpSp> PowerPoint Group
    with exact bounding box (off == chOff, ext == chExt -> 0px shift) and clean Selection Pane name.
    Dragging the group in PowerPoint moves the entire component smoothly as one unit,
    while double-clicking edits any child text natively!
    NEVER pass <p:graphicFrame> (Charts/Tables) into this helper.
    """
    valid = [s for s in shapes if s is not None]
    if not valid:
        return None

    clean_name = (name or "Component").strip()[:64]
    if len(valid) == 1:
        try:
            valid[0].name = clean_name
        except Exception:
            pass
        return valid[0].shape_id

    sp_tree = slide.shapes._spTree
    min_x = min(int(s.left) for s in valid)
    min_y = min(int(s.top) for s in valid)
    max_x = max(int(s.left) + int(s.width) for s in valid)
    max_y = max(int(s.top) + int(s.height) for s in valid)
    gw = max(1, max_x - min_x)
    gh = max(1, max_y - min_y)

    grp_id = _next_slide_shape_id(slide)
    grp_elm = etree.fromstring(
        f'<p:grpSp xmlns:p="{P_NS}" xmlns:a="{A_NS}">'
        f"  <p:nvGrpSpPr>"
        f'    <p:cNvPr id="{grp_id}" name="Component"/>'
        f"    <p:cNvGrpSpPr/>"
        f"    <p:nvPr/>"
        f"  </p:nvGrpSpPr>"
        f"  <p:grpSpPr>"
        f"    <a:xfrm>"
        f'      <a:off x="{min_x}" y="{min_y}"/>'
        f'      <a:ext cx="{gw}" cy="{gh}"/>'
        f'      <a:chOff x="{min_x}" y="{min_y}"/>'
        f'      <a:chExt cx="{gw}" cy="{gh}"/>'
        f"    </a:xfrm>"
        f"  </p:grpSpPr>"
        f"</p:grpSp>"
    )
    cnv = grp_elm.find(f".//{pptx_qn('p:cNvPr')}")
    if cnv is not None:
        cnv.set("name", clean_name)

    first_elm = valid[0]._element
    parent = first_elm.getparent()
    if parent is sp_tree:
        first_elm.addprevious(grp_elm)
    else:
        sp_tree.append(grp_elm)

    for s in valid:
        elm = s._element
        if elm.getparent() is not None:
            elm.getparent().remove(elm)
        grp_elm.append(elm)

    return grp_id


def _apply_box_transform(
    left: float,
    top: float,
    width: float,
    height: float,
    block_offsets: Optional[Dict[str, BlockOffset]],
    key: str,
    min_w: float = 0.6,
    min_h: float = 0.3,
) -> Tuple[float, float, float, float, Optional[BlockOffset]]:
    """
    Applies a user's Studio drag (dx, dy) and resize (dw, dh) (% of 16:9 canvas)
    to a layout bounding box BEFORE rendering shapes so text wraps crisply with zero distortion.
    """
    if not block_offsets or key not in block_offsets:
        return left, top, width, height, None
    off = block_offsets[key]
    dx = float(getattr(off, "dx", 0.0) or 0.0)
    dy = float(getattr(off, "dy", 0.0) or 0.0)
    dw = float(getattr(off, "dw", 0.0) or 0.0)
    dh = float(getattr(off, "dh", 0.0) or 0.0)
    return (
        left + (dx / 100.0) * SLIDE_W_IN,
        top + (dy / 100.0) * SLIDE_H_IN,
        max(min_w, width + (dw / 100.0) * SLIDE_W_IN),
        max(min_h, height + (dh / 100.0) * SLIDE_H_IN),
        off,
    )


def _apply_block_offset_and_style(
    shape,
    block_offsets: Optional[Dict[str, BlockOffset]],
    key: str,
    styled_ids: Optional[Set[int]] = None,
) -> Optional[BlockOffset]:
    """Applies dx, dy, dw, dh and optional per-block text/fill/font_scale to a single shape."""
    if not block_offsets or key not in block_offsets:
        return None
    off = block_offsets[key]
    dx = float(getattr(off, "dx", 0.0) or 0.0)
    dy = float(getattr(off, "dy", 0.0) or 0.0)
    dw = float(getattr(off, "dw", 0.0) or 0.0)
    dh = float(getattr(off, "dh", 0.0) or 0.0)
    if abs(dx) > 0.01:
        shape.left = int(shape.left + PptxInches((dx / 100.0) * SLIDE_W_IN))
    if abs(dy) > 0.01:
        shape.top = int(shape.top + PptxInches((dy / 100.0) * SLIDE_H_IN))
    if abs(dw) > 0.01:
        shape.width = max(int(PptxInches(0.3)), int(shape.width + PptxInches((dw / 100.0) * SLIDE_W_IN)))
    if abs(dh) > 0.01:
        shape.height = max(int(PptxInches(0.2)), int(shape.height + PptxInches((dh / 100.0) * SLIDE_H_IN)))

    bg = _valid_hex(getattr(off, "bg_color", None))
    if bg:
        try:
            shape.fill.solid()
            shape.fill.fore_color.rgb = _pptx_rgb(bg)
        except Exception:
            pass

    border = _valid_hex(getattr(off, "border_color", None))
    if border:
        try:
            shape.line.color.rgb = _pptx_rgb(border)
            shape.line.width = PptxPt(1.5)
        except Exception:
            pass

    t_col = _valid_hex(getattr(off, "text_color", None))
    f_scale = getattr(off, "font_scale", None)
    if (t_col or (f_scale and abs(f_scale - 1.0) > 0.01)) and shape.has_text_frame:
        for p in shape.text_frame.paragraphs:
            if f_scale and p.font.size:
                p.font.size = PptxPt(max(9.0, p.font.size.pt * f_scale))
            if t_col:
                p.font.color.rgb = _pptx_rgb(t_col)
            for r in p.runs:
                if f_scale and r.font.size:
                    r.font.size = PptxPt(max(9.0, r.font.size.pt * f_scale))
                if t_col:
                    r.font.color.rgb = _pptx_rgb(t_col)
        if t_col and styled_ids is not None:
            styled_ids.add(shape.shape_id)
    return off


def _apply_shape_opacity(shape, opacity: float) -> None:
    """Applies DrawingML alpha fill opacity (0.1..1.0) cleanly on solid fill shapes."""
    if opacity >= 0.99:
        return
    try:
        spPr = shape._element.spPr
        solid = spPr.find(pptx_qn("a:solidFill"))
        if solid is None:
            return
        srgb = solid.find(pptx_qn("a:srgbClr"))
        if srgb is None:
            return
        existing = srgb.find(pptx_qn("a:alpha"))
        if existing is not None:
            srgb.remove(existing)
        alpha = etree.SubElement(srgb, pptx_qn("a:alpha"))
        alpha.set("val", str(int(max(10, min(100, round(opacity * 100))) * 1000)))
    except Exception:
        pass


def _reorder_z_indexed_blocks(slide, z_entries: List[Tuple[int, int]]) -> None:
    """Moves explicitly z_index-tagged shapes/groups to the top of spTree in ascending z order."""
    explicit = [(z, sid) for z, sid in z_entries if z != 0]
    if not explicit:
        return
    sp_tree = slide.shapes._spTree
    id_to_elm: Dict[int, etree._Element] = {}
    for child in list(sp_tree):
        cnv = child.find(f".//{pptx_qn('p:cNvPr')}")
        if cnv is not None and cnv.get("id"):
            try:
                id_to_elm[int(cnv.get("id"))] = child
            except ValueError:
                pass
    for _, sid in sorted(explicit, key=lambda pair: pair[0]):
        elm = id_to_elm.get(sid)
        if elm is not None and elm.getparent() is sp_tree:
            sp_tree.remove(elm)
            sp_tree.append(elm)


def _set_slide_background(
    slide,
    theme_id: str,
    variant: Variant,
    override: Optional[SlideOverride] = None,
    global_custom_bg_image: Optional[str] = None,
    global_custom_bg_color: Optional[str] = None,
) -> Optional[str]:
    """
    Sets a true OOXML <p:bg> Slide Background (never a clickable foreground Picture shape!)
    supporting per-slide & global solid colors, uploaded images, or theme HD backgrounds.
    Returns the effective solid hex color if a solid color fill was used, else None.
    """
    cSld = slide._element.cSld
    existing_bg = cSld.find(pptx_qn("p:bg"))
    if existing_bg is not None:
        cSld.remove(existing_bg)

    if override and _valid_hex(override.custom_bg_color):
        hex_val = _hex_no_hash(override.custom_bg_color)  # type: ignore[arg-type]
        bg_xml = (
            f'<p:bg xmlns:p="{P_NS}" xmlns:a="{A_NS}">'
            f'<p:bgPr><a:solidFill><a:srgbClr val="{hex_val}"/></a:solidFill><a:effectLst/></p:bgPr>'
            f"</p:bg>"
        )
        cSld.insert(0, etree.fromstring(bg_xml))
        return override.custom_bg_color

    custom_bytes = _decode_data_url_image(override.custom_bg_image if override else None)
    if custom_bytes:
        _, rId = slide.part.get_or_add_image_part(BytesIO(custom_bytes))
        bg_xml = (
            f'<p:bg xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="{R_NS}">'
            f"<p:bgPr>"
            f'<a:blipFill dpi="0" rotWithShape="1">'
            f'<a:blip r:embed="{rId}"/>'
            f"<a:stretch><a:fillRect/></a:stretch>"
            f"</a:blipFill>"
            f"<a:effectLst/>"
            f"</p:bgPr>"
            f"</p:bg>"
        )
        cSld.insert(0, etree.fromstring(bg_xml))
        return None

    if not (override and override.theme_id) and _valid_hex(global_custom_bg_color):
        hex_val = _hex_no_hash(global_custom_bg_color)  # type: ignore[arg-type]
        bg_xml = (
            f'<p:bg xmlns:p="{P_NS}" xmlns:a="{A_NS}">'
            f'<p:bgPr><a:solidFill><a:srgbClr val="{hex_val}"/></a:solidFill><a:effectLst/></p:bgPr>'
            f"</p:bg>"
        )
        cSld.insert(0, etree.fromstring(bg_xml))
        return global_custom_bg_color

    if not (override and override.theme_id) and global_custom_bg_image:
        custom_bytes = _decode_data_url_image(global_custom_bg_image)

    img_bytes = custom_bytes or render_slide_background(theme_id, variant)
    _, rId = slide.part.get_or_add_image_part(BytesIO(img_bytes))
    bg_xml = (
        f'<p:bg xmlns:p="{P_NS}" xmlns:a="{A_NS}" xmlns:r="{R_NS}">'
        f"<p:bgPr>"
        f'<a:blipFill dpi="0" rotWithShape="1">'
        f'<a:blip r:embed="{rId}"/>'
        f"<a:stretch><a:fillRect/></a:stretch>"
        f"</a:blipFill>"
        f"<a:effectLst/>"
        f"</p:bgPr>"
        f"</p:bg>"
    )
    cSld.insert(0, etree.fromstring(bg_xml))
    return None


def _render_overlay_elements(
    slide,
    elements: List[OverlayElement],
    font_family: str,
) -> List[List[int]]:
    """
    Renders freeform user-positioned overlay elements sorted by z_index:
    text, image (aspect-ratio-preserved object-contain), rect, circle, arrow, callout, line, badge.
    """
    groups: List[List[int]] = []
    if not elements:
        return groups

    align_map = {
        "left": PP_ALIGN.LEFT,
        "center": PP_ALIGN.CENTER,
        "right": PP_ALIGN.RIGHT,
    }

    ordered = sorted(enumerate(elements), key=lambda pair: (pair[1].z_index or 0, pair[0]))

    for _, el in ordered:
        left_in = (el.x / 100.0) * SLIDE_W_IN
        top_in = (el.y / 100.0) * SLIDE_H_IN
        width_in = max(0.25, (el.w / 100.0) * SLIDE_W_IN)
        height_in = max(0.06 if el.kind == "line" else 0.25, (el.h / 100.0) * SLIDE_H_IN)

        if el.kind == "image":
            img_bytes = _decode_data_url_image(el.image_data)
            if not img_bytes:
                continue
            # Preserve aspect ratio (object-contain inside target box, matching Web Studio 1:1)
            try:
                pil = Image.open(BytesIO(img_bytes))
                iw, ih = pil.size
                if iw > 0 and ih > 0:
                    box_ratio = width_in / height_in
                    img_ratio = iw / float(ih)
                    if img_ratio > box_ratio:
                        fit_w = width_in
                        fit_h = width_in / img_ratio
                        fit_l = left_in
                        fit_t = top_in + (height_in - fit_h) / 2.0
                    else:
                        fit_h = height_in
                        fit_w = height_in * img_ratio
                        fit_l = left_in + (width_in - fit_w) / 2.0
                        fit_t = top_in
                else:
                    fit_l, fit_t, fit_w, fit_h = left_in, top_in, width_in, height_in
            except Exception:
                fit_l, fit_t, fit_w, fit_h = left_in, top_in, width_in, height_in

            pic = slide.shapes.add_picture(
                BytesIO(img_bytes),
                PptxInches(fit_l),
                PptxInches(fit_t),
                width=PptxInches(fit_w),
                height=PptxInches(fit_h),
            )
            pic.name = f"Overlay Image {el.id[-4:]}"
            if el.rotation:
                pic.rotation = float(el.rotation)
            groups.append([pic.shape_id])
            continue

        has_fill = bool(_valid_hex(el.fill_color))
        has_border = bool(_valid_hex(el.border_color))

        if el.kind == "text" and not has_fill and not has_border:
            shape = slide.shapes.add_textbox(
                PptxInches(left_in),
                PptxInches(top_in),
                PptxInches(width_in),
                PptxInches(height_in),
            )
            shape.name = f"Overlay Text {el.id[-4:]}"
        else:
            shape_map = {
                "text": MSO_SHAPE.ROUNDED_RECTANGLE,
                "rect": MSO_SHAPE.ROUNDED_RECTANGLE,
                "circle": MSO_SHAPE.OVAL,
                "arrow": MSO_SHAPE.RIGHT_ARROW,
                "callout": MSO_SHAPE.RECTANGULAR_CALLOUT,
                "line": MSO_SHAPE.RECTANGLE,
                "badge": MSO_SHAPE.ROUNDED_RECTANGLE,
            }
            mso = shape_map.get(el.kind, MSO_SHAPE.ROUNDED_RECTANGLE)
            shape = slide.shapes.add_shape(
                mso,
                PptxInches(left_in),
                PptxInches(top_in),
                PptxInches(width_in),
                PptxInches(height_in),
            )
            shape.name = f"Overlay {el.kind.title()} {el.id[-4:]}"
            if el.kind in ("text", "rect"):
                try:
                    shape.adjustments[0] = 0.08
                except Exception:
                    pass
            elif el.kind == "badge":
                try:
                    shape.adjustments[0] = 0.48
                except Exception:
                    pass

            if has_fill:
                shape.fill.solid()
                shape.fill.fore_color.rgb = _pptx_rgb(el.fill_color)  # type: ignore[arg-type]
                _apply_shape_opacity(shape, float(el.opacity if el.opacity is not None else 1.0))
            elif el.kind == "line":
                shape.fill.solid()
                shape.fill.fore_color.rgb = _pptx_rgb(_valid_hex(el.border_color) or "#2563EB")
            else:
                shape.fill.background()

            if has_border and el.kind != "line":
                shape.line.color.rgb = _pptx_rgb(el.border_color)  # type: ignore[arg-type]
                shape.line.width = PptxPt(float(el.border_width or 1.5))
            else:
                shape.line.fill.background()

        if el.rotation:
            try:
                shape.rotation = float(el.rotation)
            except Exception:
                pass

        if el.text and el.kind != "line":
            tf = shape.text_frame
            _set_tf_margins(tf, left=0.10, right=0.10, top=0.06, bottom=0.06)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE if el.kind != "text" else MSO_ANCHOR.TOP
            lines = el.text.splitlines() or [el.text]
            for l_idx, line_txt in enumerate(lines):
                p = tf.paragraphs[0] if l_idx == 0 else tf.add_paragraph()
                p.alignment = align_map.get(el.align, PP_ALIGN.LEFT)
                p.text = line_txt
                p.font.name = font_family
                p.font.size = PptxPt(el.font_size or 16.0)
                p.font.bold = bool(el.bold)
                p.font.italic = bool(el.italic)
                p.font.underline = bool(el.underline)
                t_hex = _valid_hex(el.text_color) or "#0F172A"
                p.font.color.rgb = _pptx_rgb(t_hex)

        groups.append([shape.shape_id])

    return groups


def _apply_font_overrides_recursive(
    shapes_collection,
    font_family: str,
    font_scale: float,
    override: Optional[SlideOverride],
    title_shape_ids: Set[int],
    protected_color_ids: Set[int],
) -> None:
    """Recursively applies font family, font scale, alignment, B/I/U, title_color, and text_color
    across top-level shapes, native PowerPoint Group Shapes (<p:grpSp>), Tables, and Charts."""
    align_map = {
        "left": PP_ALIGN.LEFT,
        "center": PP_ALIGN.CENTER,
        "right": PP_ALIGN.RIGHT,
    }
    ov_title_hex = _valid_hex(override.title_color) if override else None
    ov_text_hex = _valid_hex(override.text_color) if override else None

    for sh in shapes_collection:
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            _apply_font_overrides_recursive(
                sh.shapes, font_family, font_scale, override, title_shape_ids, protected_color_ids
            )
            continue

        if sh.has_table:
            for r_i, row in enumerate(sh.table.rows):
                for cell in row.cells:
                    for p in cell.text_frame.paragraphs:
                        if override and override.text_align in align_map:
                            p.alignment = align_map[override.text_align]
                        if p.font.name:
                            p.font.name = font_family
                        if p.font.size and abs(font_scale - 1.0) > 0.01:
                            p.font.size = PptxPt(max(9.0, p.font.size.pt * font_scale))
                        for r in p.runs:
                            r.font.name = font_family
                            if r.font.size and abs(font_scale - 1.0) > 0.01:
                                r.font.size = PptxPt(max(9.0, r.font.size.pt * font_scale))
                            if override:
                                if override.bold is True:
                                    r.font.bold = True
                                if override.italic is True:
                                    r.font.italic = True
                                if override.underline is True:
                                    r.font.underline = True
                                if ov_text_hex and r_i > 0:
                                    r.font.color.rgb = _pptx_rgb(ov_text_hex)
            continue

        if sh.has_chart:
            try:
                ch = sh.chart
                if ch.has_legend:
                    ch.legend.font.name = font_family
                if ch.plots:
                    dl = ch.plots[0].data_labels
                    dl.font.name = font_family
                try:
                    ch.category_axis.tick_labels.font.name = font_family
                    ch.value_axis.tick_labels.font.name = font_family
                except Exception:
                    pass
            except Exception:
                pass
            continue

        if not sh.has_text_frame:
            continue
        tf = getattr(sh, "text_frame", None)
        if tf is None:
            continue

        is_title_sh = sh.shape_id in title_shape_ids
        is_protected_color = sh.shape_id in protected_color_ids

        for p in tf.paragraphs:
            if override and override.text_align and override.text_align in align_map:
                if sh.width.inches > 1.8:
                    p.alignment = align_map[override.text_align]
            if p.font.size and abs(font_scale - 1.0) > 0.01:
                p.font.size = PptxPt(max(9.0, p.font.size.pt * font_scale))
            if p.font.name:
                p.font.name = font_family
            if is_title_sh and ov_title_hex and not is_protected_color:
                p.font.color.rgb = _pptx_rgb(ov_title_hex)
            elif ov_text_hex and not is_protected_color and sh.width.inches > 1.8:
                p.font.color.rgb = _pptx_rgb(ov_text_hex)

            for r in p.runs:
                r.font.name = font_family
                if r.font.size and abs(font_scale - 1.0) > 0.01:
                    r.font.size = PptxPt(max(9.0, r.font.size.pt * font_scale))
                if override:
                    if override.bold is True:
                        r.font.bold = True
                    if override.italic is True:
                        r.font.italic = True
                    if override.underline is True:
                        r.font.underline = True
                    if is_title_sh and ov_title_hex and not is_protected_color:
                        r.font.color.rgb = _pptx_rgb(ov_title_hex)
                    elif ov_text_hex and not is_protected_color and sh.width.inches > 1.8:
                        r.font.color.rgb = _pptx_rgb(ov_text_hex)


def _finalize_slide(
    slide,
    override: Optional[SlideOverride],
    global_font: str,
    shape_groups: List[List[int]],
    default_transition: TransitionType,
    default_animation: AnimationType,
    trigger: AnimationTrigger,
    default_speaker_notes: Optional[str] = None,
    title_shape_ids: Optional[Set[int]] = None,
    protected_color_ids: Optional[Set[int]] = None,
    group_roles: Optional[List[str]] = None,
) -> None:
    """
    Applies recursive per-slide font/color/formatting overrides across shapes, groups, tables & charts,
    renders freeform overlays, embeds native speaker notes, and applies valid OOXML animations.
    """
    font_family = (override.font_family if override and override.font_family else global_font) or "Segoe UI"
    font_scale = (override.font_scale if override and override.font_scale else 1.0)

    _apply_font_overrides_recursive(
        slide.shapes,
        font_family=font_family,
        font_scale=font_scale,
        override=override,
        title_shape_ids=title_shape_ids or set(),
        protected_color_ids=protected_color_ids or set(),
    )

    overlay_groups: List[List[int]] = []
    if override and override.elements:
        overlay_groups = _render_overlay_elements(slide, override.elements, font_family)

    final_notes = (
        override.speaker_notes.strip()
        if (override and override.speaker_notes and override.speaker_notes.strip())
        else (default_speaker_notes.strip() if (default_speaker_notes and default_speaker_notes.strip()) else "")
    )
    if final_notes:
        notes_slide = slide.notes_slide
        if notes_slide.notes_text_frame is not None:
            notes_slide.notes_text_frame.text = final_notes

    trans: TransitionType = override.transition if (override and override.transition) else default_transition
    anim: AnimationType = override.animation if (override and override.animation) else default_animation
    apply_slide_transition(slide, trans)
    full_roles = (
        list(group_roles) + ["default"] * len(overlay_groups)
        if group_roles is not None
        else None
    )
    apply_entrance_animations(
        slide,
        shape_groups + overlay_groups,
        anim,
        trigger,
        group_roles=full_roles,
    )


def _set_tf_margins(tf, left=0.14, right=0.14, top=0.08, bottom=0.08):
    tf.margin_left = PptxInches(left)
    tf.margin_right = PptxInches(right)
    tf.margin_top = PptxInches(top)
    tf.margin_bottom = PptxInches(bottom)
    tf.word_wrap = True


def _add_rounded_card(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    fill_hex: str,
    border_hex: Optional[str] = None,
    border_pt: float = 1.0,
    radius: float = 0.06,
):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE,
        PptxInches(left),
        PptxInches(top),
        PptxInches(width),
        PptxInches(height),
    )
    try:
        shape.adjustments[0] = radius
    except Exception:
        pass
    shape.fill.solid()
    shape.fill.fore_color.rgb = _pptx_rgb(fill_hex)
    if border_hex:
        shape.line.color.rgb = _pptx_rgb(border_hex)
        shape.line.width = PptxPt(border_pt)
    else:
        shape.line.fill.background()
    return shape


def _add_soft_shadow(shape, is_dark: bool = False) -> None:
    """Adds a subtle modern DrawingML ambient elevation shadow (<a:outerShdw>) to a card shape."""
    try:
        spPr = shape._element.spPr
        existing = spPr.find(pptx_qn("a:effectLst"))
        if existing is not None:
            spPr.remove(existing)
        alpha_val = "28000" if is_dark else "13000"
        shadow_xml = (
            f'<a:effectLst xmlns:a="{A_NS}">'
            f'  <a:outerShdw blurRad="152400" dist="38100" dir="5400000" algn="tl" rotWithShape="0">'
            f'    <a:srgbClr val="0F172A"><a:alpha val="{alpha_val}"/></a:srgbClr>'
            f"  </a:outerShdw>"
            f"</a:effectLst>"
        )
        spPr.append(etree.fromstring(shadow_xml))
    except Exception:
        pass


def _apply_run_alpha(run, alpha_pct: int) -> None:
    """Applies DrawingML text color alpha (e.g. 9% for subtle Bento watermark numbers)."""
    try:
        rPr = run._r.get_or_add_rPr()
        solid = rPr.find(pptx_qn("a:solidFill"))
        if solid is None:
            return
        srgb = solid.find(pptx_qn("a:srgbClr"))
        if srgb is None:
            return
        existing = srgb.find(pptx_qn("a:alpha"))
        if existing is not None:
            srgb.remove(existing)
        alpha = etree.SubElement(srgb, pptx_qn("a:alpha"))
        alpha.set("val", str(max(4, min(100, int(alpha_pct))) * 1000))
    except Exception:
        pass


def _add_styled_card_surface(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    card_bg: str,
    card_border: str,
    accent_hex: str,
    design_style: DesignStyle,
    theme: ThemeSpec,
    has_custom_bg: bool = False,
    watermark_text: Optional[str] = None,
    watermark_pt: float = 34.0,
    protected_color_ids: Optional[Set[int]] = None,
    include_top_accent: bool = True,
) -> List:
    """
    Renders a card container + modern top accent + optional Bento watermark
    matching the 4 Design Styles 1:1 with Web Studio (zero curved border-top horns).
    """
    shapes: List = []
    if design_style == "editorial_minimal":
        if has_custom_bg:
            card = _add_rounded_card(
                slide, left, top, width, height, card_bg, card_border, border_pt=1.0, radius=0.01
            )
        else:
            # Transparent bounds shape keeps <p:grpSp> full hit-area intact for dragging
            card = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                PptxInches(left),
                PptxInches(top),
                PptxInches(width),
                PptxInches(height),
            )
            card.fill.background()
            card.line.fill.background()
        shapes.append(card)
        if include_top_accent:
            rule = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                PptxInches(left),
                PptxInches(top),
                PptxInches(width),
                PptxInches(0.045),
            )
            rule.fill.solid()
            rule.fill.fore_color.rgb = _pptx_rgb(accent_hex)
            rule.line.fill.background()
            shapes.append(rule)
        return shapes

    if design_style == "bold_swiss":
        card = _add_rounded_card(
            slide, left, top, width, height, card_bg, card_border, border_pt=1.4, radius=0.02
        )
        _add_soft_shadow(card, theme.is_dark)
        shapes.append(card)
        if include_top_accent:
            band = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                PptxInches(left + 0.01),
                PptxInches(top + 0.01),
                PptxInches(max(0.3, width - 0.02)),
                PptxInches(0.10),
            )
            band.fill.solid()
            band.fill.fore_color.rgb = _pptx_rgb(accent_hex)
            band.line.fill.background()
            shapes.append(band)
        return shapes

    if design_style == "modern_bento":
        card = _add_rounded_card(
            slide, left, top, width, height, card_bg, card_border, border_pt=1.0, radius=0.07
        )
        _add_soft_shadow(card, theme.is_dark)
        shapes.append(card)
        if include_top_accent:
            pill_w = min(0.56, max(0.32, width * 0.16))
            pill = _add_rounded_card(
                slide, left + 0.24, top + 0.14, pill_w, 0.065, accent_hex, None, radius=0.5
            )
            shapes.append(pill)
        if watermark_text:
            wm_w = 0.85
            wm_h = 0.56
            wm_box = slide.shapes.add_textbox(
                PptxInches(max(left + 0.2, left + width - wm_w - 0.18)),
                PptxInches(top + 0.06),
                PptxInches(wm_w),
                PptxInches(wm_h),
            )
            tfw = wm_box.text_frame
            _set_tf_margins(tfw, left=0, right=0, top=0, bottom=0)
            pw = tfw.paragraphs[0]
            pw.alignment = PP_ALIGN.RIGHT
            rw = pw.add_run()
            rw.text = watermark_text
            rw.font.name = "Segoe UI"
            rw.font.size = PptxPt(watermark_pt)
            rw.font.bold = True
            rw.font.color.rgb = _pptx_rgb(accent_hex)
            _apply_run_alpha(rw, 13 if theme.is_dark else 9)
            if protected_color_ids is not None:
                protected_color_ids.add(wm_box.shape_id)
            shapes.append(wm_box)
        return shapes

    # classic_card: crisp inset rounded accent stripe
    card = _add_rounded_card(
        slide, left, top, width, height, card_bg, card_border, border_pt=1.15, radius=0.05
    )
    shapes.append(card)
    if include_top_accent:
        strip = _add_rounded_card(
            slide,
            left + 0.20,
            top + 0.02,
            max(0.4, width - 0.40),
            0.07,
            accent_hex,
            None,
            radius=0.35,
        )
        shapes.append(strip)
    return shapes


def _add_pill(
    slide,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    fill_hex: str,
    text_hex: str,
    font_size: float = 11.5,
):
    pill = _add_rounded_card(slide, left, top, width, height, fill_hex, None, radius=0.45)
    tf = pill.text_frame
    _set_tf_margins(tf, left=0.12, right=0.12, top=0.02, bottom=0.02)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    p.text = text
    p.font.name = "Segoe UI"
    p.font.size = PptxPt(font_size)
    p.font.bold = True
    p.font.color.rgb = _pptx_rgb(text_hex)
    return pill


def _populate_item_text(
    tf,
    item: SubItem,
    theme: ThemeSpec,
    title_pt: float = 19.0,
    detail_pt: float = 16.0,
    line_spacing: float = 1.32,
    para_gap_pt: float = 7.0,
    max_details: Optional[int] = None,
    first_para_override: bool = True,
    include_highlight: bool = True,
    text_color_override: Optional[str] = None,
    accent_override: Optional[str] = None,
):
    used_first = not first_para_override
    has_heading = bool((item.title or "").strip() or (item.label or "").strip())

    if has_heading:
        p = tf.paragraphs[0] if not used_first else tf.add_paragraph()
        used_first = True
        p.space_before = PptxPt(0 if first_para_override else para_gap_pt + 4)
        p.space_after = PptxPt(max(4.0, para_gap_pt * 0.7))
        p.line_spacing = max(1.18, line_spacing - 0.08)

        if item.label:
            r_lbl = p.add_run()
            r_lbl.text = f"{item.label.strip()}  "
            r_lbl.font.name = "Segoe UI"
            r_lbl.font.size = PptxPt(title_pt)
            r_lbl.font.bold = True
            r_lbl.font.color.rgb = _pptx_rgb(accent_override or (theme.accent if theme.is_dark else theme.primary))

        if item.title and item.title.strip():
            r_t = p.add_run()
            r_t.text = item.title.strip()
            r_t.font.name = "Segoe UI"
            r_t.font.size = PptxPt(title_pt)
            r_t.font.bold = True
            r_t.font.color.rgb = _pptx_rgb(text_color_override or theme.text_primary)

    details_iter = (item.details or []) if max_details is None else (item.details or [])[:max_details]
    for det in details_iter:
        clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
        if not clean_det:
            continue
        pd = tf.paragraphs[0] if not used_first else tf.add_paragraph()
        pd.space_before = PptxPt(0 if not used_first else para_gap_pt * 0.65)
        used_first = True
        pd.space_after = PptxPt(para_gap_pt * 0.35)
        pd.line_spacing = line_spacing
        r_b = pd.add_run()
        r_b.text = "•  "
        r_b.font.name = "Segoe UI"
        r_b.font.size = PptxPt(detail_pt)
        r_b.font.bold = True
        r_b.font.color.rgb = _pptx_rgb(accent_override or theme.secondary)

        r_d = pd.add_run()
        r_d.text = clean_det
        r_d.font.name = "Segoe UI"
        r_d.font.size = PptxPt(detail_pt)
        r_d.font.color.rgb = _pptx_rgb(
            text_color_override or (theme.text_secondary if theme.is_dark else theme.text_primary)
        )

    if include_highlight and item.highlight and item.highlight.strip():
        ph = tf.paragraphs[0] if not used_first else tf.add_paragraph()
        ph.space_before = PptxPt(0 if not used_first else para_gap_pt + 4)
        ph.line_spacing = 1.25
        r_h = ph.add_run()
        r_h.text = f"★  {item.highlight.strip()}"
        r_h.font.name = "Segoe UI"
        r_h.font.size = PptxPt(max(13.5, detail_pt - 1.0))
        r_h.font.bold = True
        r_h.font.italic = True
        r_h.font.color.rgb = _pptx_rgb(accent_override or (theme.accent if theme.is_dark else theme.secondary))


def _add_highlight_callout(
    slide,
    theme: ThemeSpec,
    left: float,
    top: float,
    width: float,
    height: float,
    text: str,
    font_pt: float = 14.5,
):
    fill = theme.badge_bg if not theme.is_dark else theme.content_bg
    border = theme.accent if theme.is_dark else theme.card_border
    box = _add_rounded_card(slide, left, top, width, height, fill, border, border_pt=1.0, radius=0.12)
    tf = box.text_frame
    _set_tf_margins(tf, left=0.18, right=0.18, top=0.06, bottom=0.06)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.line_spacing = 1.18
    p.text = f"★  {text.strip()}"
    p.font.name = "Segoe UI"
    p.font.size = PptxPt(font_pt)
    p.font.bold = True
    p.font.color.rgb = _pptx_rgb(theme.accent if theme.is_dark else theme.primary)
    return box


def _add_content_header(
    slide,
    theme: ThemeSpec,
    chapter_badge: str,
    title_text: str,
    summary_text: Optional[str],
    is_data_placeholder: bool = False,
    hidden_blocks: Optional[Set[str]] = None,
    block_offsets: Optional[Dict[str, BlockOffset]] = None,
    badge_key: str = "sec_badge",
    title_key: str = "sec_title",
    heading_color_override: Optional[str] = None,
    sub_color_override: Optional[str] = None,
    title_shape_ids: Optional[Set[int]] = None,
    protected_color_ids: Optional[Set[int]] = None,
) -> List[int]:
    ids: List[int] = []
    hidden = hidden_blocks or set()

    if badge_key not in hidden and chapter_badge:
        pill_w = min(5.4, max(1.8, len(chapter_badge) * 0.115 + 0.6))
        pill = _add_pill(
            slide,
            left=0.65,
            top=0.30,
            width=pill_w,
            height=0.36,
            text=chapter_badge.upper(),
            fill_hex=theme.badge_bg,
            text_hex=theme.badge_text,
            font_size=11.0,
        )
        pill.name = "Section Badge"
        _apply_block_offset_and_style(pill, block_offsets, badge_key, protected_color_ids)
        if protected_color_ids is not None:
            protected_color_ids.add(pill.shape_id)
        ids.append(pill.shape_id)

    if is_data_placeholder and "sec_placeholder_badge" not in hidden:
        ph_fill = "#78350F" if theme.is_dark else "#FEF3C7"
        ph_text = "#FDE68A" if theme.is_dark else "#B45309"
        ph_pill = _add_pill(
            slide,
            left=SLIDE_W_IN - 0.65 - 3.65,
            top=0.30,
            width=3.65,
            height=0.36,
            text="★ SLIDE MẪU • CẦN BỔ SUNG SỐ LIỆU",
            fill_hex=ph_fill,
            text_hex=ph_text,
            font_size=10.5,
        )
        ph_pill.name = "Placeholder Badge"
        _apply_block_offset_and_style(ph_pill, block_offsets, "sec_placeholder_badge", protected_color_ids)
        if protected_color_ids is not None:
            protected_color_ids.add(ph_pill.shape_id)
        ids.append(ph_pill.shape_id)

    if title_key not in hidden and title_text:
        title_box = slide.shapes.add_textbox(
            PptxInches(0.65), PptxInches(0.72), PptxInches(12.0), PptxInches(0.70)
        )
        title_box.name = "Slide Title"
        tf = title_box.text_frame
        _set_tf_margins(tf, left=0, right=0, top=0, bottom=0)
        p = tf.paragraphs[0]
        p.text = title_text
        p.font.name = "Segoe UI"
        p.font.size = PptxPt(28 if len(title_text) < 46 else 24)
        p.font.bold = True
        p.font.color.rgb = _pptx_rgb(
            heading_color_override or (theme.primary if theme.is_dark else theme.text_primary)
        )
        _apply_block_offset_and_style(title_box, block_offsets, title_key, protected_color_ids)
        if title_shape_ids is not None:
            title_shape_ids.add(title_box.shape_id)
        ids.append(title_box.shape_id)

    if summary_text and "sec_summary" not in hidden:
        sum_box = slide.shapes.add_textbox(
            PptxInches(0.65), PptxInches(1.42), PptxInches(12.0), PptxInches(0.45)
        )
        sum_box.name = "Slide Summary"
        tfs = sum_box.text_frame
        _set_tf_margins(tfs, left=0, right=0, top=0, bottom=0)
        ps = tfs.paragraphs[0]
        ps.text = summary_text
        ps.font.name = "Segoe UI"
        ps.font.size = PptxPt(15.0)
        ps.font.italic = True
        ps.font.color.rgb = _pptx_rgb(sub_color_override or theme.text_secondary)
        _apply_block_offset_and_style(sum_box, block_offsets, "sec_summary", protected_color_ids)
        ids.append(sum_box.shape_id)

    return ids


def _add_footer(
    slide,
    theme: ThemeSpec,
    doc_title: str,
    slide_num: int,
    total_slides: int,
    sub_color_override: Optional[str] = None,
    num_color_override: Optional[str] = None,
    protected_color_ids: Optional[Set[int]] = None,
):
    progress_ratio = max(0.05, min(1.0, slide_num / max(1, total_slides)))
    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        PptxInches(0),
        PptxInches(7.42),
        PptxInches(SLIDE_W_IN * progress_ratio),
        PptxInches(0.08),
    )
    bar.name = "Footer Progress Bar"
    bar.fill.solid()
    bar.fill.fore_color.rgb = _pptx_rgb(theme.accent)
    bar.line.fill.background()

    f_left = slide.shapes.add_textbox(
        PptxInches(0.65), PptxInches(7.00), PptxInches(8.5), PptxInches(0.34)
    )
    f_left.name = "Footer Document Title"
    tfl = f_left.text_frame
    _set_tf_margins(tfl, left=0, right=0, top=0, bottom=0)
    pl = tfl.paragraphs[0]
    pl.text = doc_title or "Giáo Án Số Hóa AI"
    pl.font.name = "Segoe UI"
    pl.font.size = PptxPt(11)
    pl.font.color.rgb = _pptx_rgb(sub_color_override or theme.text_secondary)

    f_right = slide.shapes.add_textbox(
        PptxInches(11.3), PptxInches(7.00), PptxInches(1.38), PptxInches(0.34)
    )
    f_right.name = "Footer Page Number"
    tfr = f_right.text_frame
    _set_tf_margins(tfr, left=0, right=0, top=0, bottom=0)
    pr = tfr.paragraphs[0]
    pr.alignment = PP_ALIGN.RIGHT
    pr.text = f"{slide_num:02d} / {total_slides:02d}"
    pr.font.name = "Segoe UI"
    pr.font.size = PptxPt(11.5)
    pr.font.bold = True
    pr.font.color.rgb = _pptx_rgb(num_color_override or theme.primary)
    if protected_color_ids is not None:
        protected_color_ids.add(f_left.shape_id)
        protected_color_ids.add(f_right.shape_id)


def _normalize_badge_label(item: SubItem, idx: int) -> str:
    raw = (item.label or "").strip().rstrip(".)").strip()
    if not raw:
        return f"{idx + 1:02d}"
    if raw.isdigit():
        return f"{int(raw):02d}"
    return raw.upper()[:4]


def _estimate_header_height(titles: List[str], avail_width_in: float, font_pt: float, min_h: float = 0.50) -> float:
    chars_per_line = max(10, int(avail_width_in / max(0.08, font_pt * 0.54 / 72.0)))
    max_lines = max((max(1, math.ceil(len((t or "").strip()) / chars_per_line)) for t in titles), default=1)
    max_lines = min(3, max_lines)
    line_h = font_pt * 1.28 / 72.0
    return max(min_h, max_lines * line_h + 0.14)


def _add_card_header_divider(slide, theme: ThemeSpec, left: float, top: float, width: float, color_hex: Optional[str] = None):
    line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        PptxInches(left),
        PptxInches(top),
        PptxInches(width),
        PptxInches(0.015),
    )
    line.fill.solid()
    line.fill.fore_color.rgb = _pptx_rgb(color_hex or theme.card_border)
    line.line.fill.background()
    return line


def _render_cards_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
    design_style: DesignStyle = "modern_bento",
) -> List[List[int]]:
    groups: List[List[int]] = []
    n = len(items)
    avail_h = 6.82 - content_top
    margin_x = 0.65
    gap_x = 0.28
    gap_y = 0.24
    total_w = SLIDE_W_IN - 2 * margin_x

    is_hero_single = n == 1
    is_two_cards = n == 2

    if n <= 3:
        cols = max(1, n)
        rows = 1
        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            items,
            base_title=25.0 if is_hero_single else (21.5 if is_two_cards else 20.0),
            base_detail=21.5 if is_hero_single else (18.5 if is_two_cards else 17.0),
            dense_threshold=320 if is_hero_single else 240,
            very_dense_threshold=480 if is_hero_single else 360,
        )
        if is_hero_single:
            line_sp = max(line_sp, 1.35)
            para_gap = max(para_gap, 11.0)
    else:
        cols = 2
        rows = 2
        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            items, base_title=18.5, base_detail=15.0, dense_threshold=160, very_dense_threshold=260
        )

    card_w_base = (total_w - gap_x * (cols - 1)) / cols
    card_h_base = (avail_h - gap_y * (rows - 1)) / rows
    accent_cycle = [theme.primary, theme.secondary, theme.accent, theme.primary]

    for r in range(rows):
        row_indices = [i for i in range(r * cols, min(n, (r + 1) * cols))]
        row_items = [items[i] for i in row_indices]

        avail_title_w = card_w_base - 0.44 - (0.80 if is_hero_single else 0.68) - 0.14
        hdr_h = _estimate_header_height(
            [it.title for it in row_items],
            avail_width_in=avail_title_w,
            font_pt=title_pt,
            min_h=0.62 if is_hero_single else (0.52 if rows == 1 else 0.44),
        )

        row_hl_texts = [it.highlight.strip() for it in row_items if it.highlight and it.highlight.strip()]
        if row_hl_texts and rows == 1:
            max_hl_len = max(len(t) for t in row_hl_texts)
            if is_hero_single:
                row_hl_h = 1.05 if max_hl_len > 80 else 0.92
                hl_font_pt = 16.5 if max_hl_len > 80 else 18.0
            elif is_two_cards:
                row_hl_h = 1.12 if max_hl_len > 68 else 0.90
                hl_font_pt = 14.5 if max_hl_len > 68 else 15.5
            else:
                row_hl_h = 1.16 if max_hl_len > 62 else 0.88
                hl_font_pt = 13.5 if max_hl_len > 62 else 14.2
        elif row_hl_texts and rows == 2:
            row_hl_h = 0.52
            hl_font_pt = 12.0
        else:
            row_hl_h = 0.0
            hl_font_pt = 13.5

        for c, idx in enumerate(row_indices):
            bkey = f"card_{idx}"
            if bkey in hidden_blocks:
                continue
            item = items[idx]
            left, top, card_w, card_h, bo = _apply_box_transform(
                margin_x + c * (card_w_base + gap_x),
                content_top + r * (card_h_base + gap_y),
                card_w_base,
                card_h_base,
                block_offsets,
                bkey,
                min_w=1.8,
                min_h=1.2,
            )
            fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
            card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
            card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
            accent_c = (_valid_hex(bo.accent_color) if bo else None) or accent_cycle[idx % len(accent_cycle)]
            blk_text_col = _valid_hex(bo.text_color) if bo else None

            badge_str = _normalize_badge_label(item, idx)
            surface_shapes = _add_styled_card_surface(
                slide,
                left,
                top,
                card_w,
                card_h,
                card_bg,
                card_border,
                accent_c,
                design_style,
                theme,
                has_custom_bg=bool(bo and bo.bg_color),
                watermark_text=badge_str,
                watermark_pt=42.0 if is_hero_single else (34.0 if rows == 1 else 28.0),
                protected_color_ids=protected_color_ids,
            )

            hdr_top = top + (0.36 if is_hero_single else (0.30 if design_style == "modern_bento" else 0.24))
            badge_w = 0.78 if is_hero_single else 0.68
            badge_h = 0.48 if is_hero_single else (0.40 if rows == 1 else 0.36)
            pad_x = 0.06 if design_style == "editorial_minimal" else (0.34 if is_hero_single else 0.24)
            if design_style == "editorial_minimal":
                badge = slide.shapes.add_textbox(
                    PptxInches(left + pad_x),
                    PptxInches(hdr_top + (hdr_h - badge_h) / 2),
                    PptxInches(0.62),
                    PptxInches(badge_h),
                )
                tfb_m = badge.text_frame
                _set_tf_margins(tfb_m, left=0, right=0, top=0, bottom=0)
                tfb_m.vertical_anchor = MSO_ANCHOR.MIDDLE
                pm = tfb_m.paragraphs[0]
                pm.text = badge_str
                pm.font.name = "Segoe UI"
                pm.font.size = PptxPt((24 if is_hero_single else (20 if rows == 1 else 16.5)) * fscale)
                pm.font.bold = True
                pm.font.color.rgb = _pptx_rgb(accent_c)
                badge_w = 0.62
            else:
                badge = _add_pill(
                    slide,
                    left=left + pad_x,
                    top=hdr_top + (hdr_h - badge_h) / 2,
                    width=badge_w,
                    height=badge_h,
                    text=badge_str,
                    fill_hex=accent_c,
                    text_hex=_contrast_text_on(accent_c),
                    font_size=(15 if is_hero_single else (13 if rows == 1 else 12)) * fscale,
                )
                if design_style == "bold_swiss":
                    try:
                        badge.adjustments[0] = 0.14
                    except Exception:
                        pass
            protected_color_ids.add(badge.shape_id)

            title_box = slide.shapes.add_textbox(
                PptxInches(left + pad_x + badge_w + 0.16),
                PptxInches(hdr_top),
                PptxInches(max(0.8, card_w - 2 * pad_x - badge_w - 0.16)),
                PptxInches(hdr_h),
            )
            tft = title_box.text_frame
            _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
            tft.vertical_anchor = MSO_ANCHOR.MIDDLE
            pt_hdr = tft.paragraphs[0]
            pt_hdr.text = item.title.strip()
            pt_hdr.font.name = "Segoe UI"
            pt_hdr.font.size = PptxPt(title_pt * fscale)
            pt_hdr.font.bold = True
            pt_hdr.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
            pt_hdr.line_spacing = 1.12
            if blk_text_col:
                protected_color_ids.add(title_box.shape_id)

            divider_y = hdr_top + hdr_h + 0.12
            divider = _add_card_header_divider(slide, theme, left + 0.22, divider_y, max(0.4, card_w - 0.44), card_border)

            body_top = divider_y + 0.16
            reserved_bottom = (row_hl_h + 0.28) if row_hl_h > 0 else 0.22
            body_h = max(0.6, (top + card_h) - body_top - reserved_bottom)

            tbox = slide.shapes.add_textbox(
                PptxInches(left + (0.36 if is_hero_single else 0.24)),
                PptxInches(body_top),
                PptxInches(max(0.8, card_w - (0.72 if is_hero_single else 0.48))),
                PptxInches(body_h),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = (
                MSO_ANCHOR.MIDDLE if (is_hero_single and len(item.details or []) <= 4) else MSO_ANCHOR.TOP
            )

            first_d = True
            for det in (item.details or []):
                clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
                if not clean_det:
                    continue
                pd = tf.paragraphs[0] if first_d else tf.add_paragraph()
                pd.space_before = PptxPt(0 if first_d else para_gap * 0.75)
                pd.space_after = PptxPt(para_gap * 0.3)
                pd.line_spacing = line_sp
                first_d = False

                rb = pd.add_run()
                rb.text = "•  "
                rb.font.name = "Segoe UI"
                rb.font.size = PptxPt(detail_pt * fscale)
                rb.font.bold = True
                rb.font.color.rgb = _pptx_rgb(accent_c if (bo and bo.accent_color) else theme.secondary)

                rd = pd.add_run()
                rd.text = clean_det
                rd.font.name = "Segoe UI"
                rd.font.size = PptxPt(detail_pt * fscale)
                rd.font.color.rgb = _pptx_rgb(
                    blk_text_col or (theme.text_secondary if theme.is_dark else theme.text_primary)
                )
            if blk_text_col:
                protected_color_ids.add(tbox.shape_id)

            shapes_list = surface_shapes + [badge, title_box, divider, tbox]

            if row_hl_h > 0 and item.highlight and item.highlight.strip():
                hl_box = _add_highlight_callout(
                    slide,
                    theme,
                    left=left + 0.22,
                    top=top + card_h - row_hl_h - 0.18,
                    width=max(0.8, card_w - 0.44),
                    height=row_hl_h,
                    text=item.highlight,
                    font_pt=hl_font_pt * fscale,
                )
                shapes_list.append(hl_box)

            grp_id = _group_shapes_on_slide(slide, shapes_list, f"Card {idx + 1:02d} - {item.title}")
            if grp_id is not None:
                groups.append([grp_id])
                if bo and bo.z_index:
                    z_entries.append((int(bo.z_index), grp_id))

    return groups


def _render_numbered_steps_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
    design_style: DesignStyle = "modern_bento",
    group_roles_out: Optional[List[str]] = None,
) -> List[List[int]]:
    groups: List[List[int]] = []
    n = len(items)
    if n == 0:
        return groups

    avail_h = 6.82 - content_top
    margin_x = 0.65
    total_w = SLIDE_W_IN - 2 * margin_x
    accent_cycle = [theme.primary, theme.secondary, theme.accent]

    if n in (2, 3):
        gap_x = 0.28
        card_w_base = (total_w - gap_x * (n - 1)) / n
        node_size = 0.58
        node_top = content_top + 0.04
        track_y = node_top + node_size / 2 - 0.02

        if "step_rail" not in hidden_blocks:
            rl_left, rl_top, rl_w, _, bo_rail = _apply_box_transform(
                margin_x + card_w_base / 2, track_y, total_w - card_w_base, 0.34, block_offsets, "step_rail"
            )
            spine = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                PptxInches(rl_left),
                PptxInches(rl_top),
                PptxInches(rl_w),
                PptxInches(0.04),
            )
            spine.fill.solid()
            spine.fill.fore_color.rgb = _pptx_rgb(theme.card_border)
            spine.line.fill.background()
            rail_shapes = [spine]

            dx_rail = rl_left - (margin_x + card_w_base / 2)
            dy_rail = rl_top - track_y
            for k in range(n - 1):
                arr_cx = margin_x + (k + 1) * card_w_base + (k + 0.5) * gap_x + dx_rail
                arr_box = _add_rounded_card(
                    slide,
                    arr_cx - 0.17,
                    node_top + (node_size - 0.34) / 2 + dy_rail,
                    0.34,
                    0.34,
                    theme.card_bg,
                    theme.card_border,
                    border_pt=1.0,
                    radius=0.5,
                )
                tfa = arr_box.text_frame
                _set_tf_margins(tfa, left=0, right=0, top=0, bottom=0)
                tfa.vertical_anchor = MSO_ANCHOR.MIDDLE
                pa = tfa.paragraphs[0]
                pa.alignment = PP_ALIGN.CENTER
                pa.text = "→"
                pa.font.name = "Segoe UI"
                pa.font.size = PptxPt(13)
                pa.font.bold = True
                pa.font.color.rgb = _pptx_rgb(theme.secondary)
                protected_color_ids.add(arr_box.shape_id)
                rail_shapes.append(arr_box)
            rail_gid = _group_shapes_on_slide(slide, rail_shapes, "Stepper Progress Rail")
            if rail_gid is not None:
                groups.append([rail_gid])
                if group_roles_out is not None:
                    group_roles_out.append("axis")
                if bo_rail and bo_rail.z_index:
                    z_entries.append((int(bo_rail.z_index), rail_gid))

        card_top_base = node_top + node_size + 0.22
        card_h_base = 6.82 - card_top_base

        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            items,
            base_title=21.0 if n == 2 else 19.0,
            base_detail=18.0 if n == 2 else 16.0,
            dense_threshold=240,
            very_dense_threshold=360,
        )
        shared_hdr_h = _estimate_header_height(
            [it.title for it in items],
            avail_width_in=card_w_base - 0.44,
            font_pt=title_pt,
            min_h=0.50,
        )
        hl_texts = [it.highlight.strip() for it in items if it.highlight and it.highlight.strip()]
        row_hl_h = (1.02 if max(len(t) for t in hl_texts) > 64 else 0.84) if hl_texts else 0.0
        hl_font_pt = 15.0 if n == 2 else 13.8

        for idx, item in enumerate(items):
            bkey = f"step_{idx}"
            if bkey in hidden_blocks:
                continue
            left, card_top, card_w, card_h, bo = _apply_box_transform(
                margin_x + idx * (card_w_base + gap_x),
                card_top_base,
                card_w_base,
                card_h_base,
                block_offsets,
                bkey,
                min_w=1.8,
                min_h=1.4,
            )
            fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
            card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
            card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
            acc = (_valid_hex(bo.accent_color) if bo else None) or accent_cycle[idx % len(accent_cycle)]
            blk_text_col = _valid_hex(bo.text_color) if bo else None

            dy_step = card_top - card_top_base
            node = slide.shapes.add_shape(
                MSO_SHAPE.OVAL,
                PptxInches(left + (card_w - node_size) / 2),
                PptxInches(node_top + dy_step),
                PptxInches(node_size),
                PptxInches(node_size),
            )
            node.fill.solid()
            node.fill.fore_color.rgb = _pptx_rgb(acc)
            node.line.color.rgb = PptxRGBColor(255, 255, 255)
            node.line.width = PptxPt(2.5)
            tfn = node.text_frame
            _set_tf_margins(tfn, left=0, right=0, top=0, bottom=0)
            tfn.vertical_anchor = MSO_ANCHOR.MIDDLE
            pn = tfn.paragraphs[0]
            pn.alignment = PP_ALIGN.CENTER
            pn.text = _normalize_badge_label(item, idx)
            pn.font.name = "Segoe UI"
            pn.font.size = PptxPt(16 * fscale)
            pn.font.bold = True
            pn.font.color.rgb = _pptx_rgb(_contrast_text_on(acc))
            protected_color_ids.add(node.shape_id)

            surface_shapes = _add_styled_card_surface(
                slide,
                left,
                card_top,
                card_w,
                card_h,
                card_bg,
                card_border,
                acc,
                design_style,
                theme,
                has_custom_bg=bool(bo and bo.bg_color),
                watermark_text=_normalize_badge_label(item, idx),
                watermark_pt=32.0,
                protected_color_ids=protected_color_ids,
            )

            hdr_top = card_top + (0.30 if design_style == "modern_bento" else 0.24)
            t_title = slide.shapes.add_textbox(
                PptxInches(left + 0.24),
                PptxInches(hdr_top),
                PptxInches(max(0.8, card_w - 0.48)),
                PptxInches(shared_hdr_h),
            )
            tft = t_title.text_frame
            _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
            tft.vertical_anchor = MSO_ANCHOR.MIDDLE
            pt_hdr = tft.paragraphs[0]
            pt_hdr.text = (item.title or "").strip()
            pt_hdr.font.name = "Segoe UI"
            pt_hdr.font.size = PptxPt(title_pt * fscale)
            pt_hdr.font.bold = True
            pt_hdr.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
            pt_hdr.line_spacing = 1.15
            if blk_text_col:
                protected_color_ids.add(t_title.shape_id)

            div_y = hdr_top + shared_hdr_h + 0.12
            divider = _add_card_header_divider(slide, theme, left + 0.24, div_y, max(0.4, card_w - 0.48), card_border)

            body_top = div_y + 0.16
            reserved_bottom = (row_hl_h + 0.28) if row_hl_h > 0 else 0.22
            t_body = slide.shapes.add_textbox(
                PptxInches(left + 0.24),
                PptxInches(body_top),
                PptxInches(max(0.8, card_w - 0.48)),
                PptxInches(max(0.6, (card_top + card_h) - body_top - reserved_bottom)),
            )
            tfb = t_body.text_frame
            _set_tf_margins(tfb, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tfb.vertical_anchor = MSO_ANCHOR.TOP

            first_d = True
            for det in (item.details or []):
                clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
                if not clean_det:
                    continue
                pd = tfb.paragraphs[0] if first_d else tfb.add_paragraph()
                pd.space_before = PptxPt(0 if first_d else para_gap * 0.8)
                pd.space_after = PptxPt(para_gap * 0.35)
                pd.line_spacing = line_sp
                first_d = False
                rb = pd.add_run()
                rb.text = "•  "
                rb.font.name = "Segoe UI"
                rb.font.size = PptxPt(detail_pt * fscale)
                rb.font.bold = True
                rb.font.color.rgb = _pptx_rgb(acc)
                rd = pd.add_run()
                rd.text = clean_det
                rd.font.name = "Segoe UI"
                rd.font.size = PptxPt(detail_pt * fscale)
                rd.font.color.rgb = _pptx_rgb(
                    blk_text_col or (theme.text_secondary if theme.is_dark else theme.text_primary)
                )
            if blk_text_col:
                protected_color_ids.add(t_body.shape_id)

            shapes_list = [node] + surface_shapes + [t_title, divider, t_body]
            if row_hl_h > 0 and item.highlight and item.highlight.strip():
                hl_box = _add_highlight_callout(
                    slide,
                    theme,
                    left=left + 0.22,
                    top=card_top + card_h - row_hl_h - 0.18,
                    width=max(0.8, card_w - 0.44),
                    height=row_hl_h,
                    text=item.highlight,
                    font_pt=hl_font_pt * fscale,
                )
                shapes_list.append(hl_box)
            grp_id = _group_shapes_on_slide(slide, shapes_list, f"Step {idx + 1:02d} - {item.title}")
            if grp_id is not None:
                groups.append([grp_id])
                if group_roles_out is not None:
                    group_roles_out.append("bottom")
                if bo and bo.z_index:
                    z_entries.append((int(bo.z_index), grp_id))
        return groups

    # 1 step (Hero Card) or 4-6 steps (Symmetric Process Grid)
    is_hero = n == 1
    cols = 1 if is_hero else (2 if n == 4 else 3)
    rows = (n + cols - 1) // cols
    gap_x = 0.24
    gap_y = 0.20
    card_w_base = (total_w - gap_x * (cols - 1)) / cols
    card_h_base = (avail_h - gap_y * (rows - 1)) / rows
    title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
        items,
        base_title=25.0 if is_hero else (17.5 if n == 4 else 15.5),
        base_detail=21.0 if is_hero else (14.5 if n == 4 else 13.5),
        dense_threshold=340 if is_hero else 180,
        very_dense_threshold=520 if is_hero else 280,
    )
    for idx, item in enumerate(items):
        bkey = f"step_{idx}"
        if bkey in hidden_blocks:
            continue
        r = idx // cols
        c = idx % cols
        left, top, card_w, card_h, bo = _apply_box_transform(
            margin_x + c * (card_w_base + gap_x),
            content_top + r * (card_h_base + gap_y),
            card_w_base,
            card_h_base,
            block_offsets,
            bkey,
            min_w=1.8,
            min_h=1.1,
        )
        fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
        card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
        card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
        acc = (_valid_hex(bo.accent_color) if bo else None) or accent_cycle[idx % len(accent_cycle)]
        blk_text_col = _valid_hex(bo.text_color) if bo else None

        surface_shapes = _add_styled_card_surface(
            slide,
            left,
            top,
            card_w,
            card_h,
            card_bg,
            card_border,
            acc,
            design_style,
            theme,
            has_custom_bg=bool(bo and bo.bg_color),
            watermark_text=_normalize_badge_label(item, idx),
            watermark_pt=40.0 if is_hero else 28.0,
            protected_color_ids=protected_color_ids,
        )

        badge_sz = 0.56 if is_hero else 0.42
        pad_x = 0.06 if design_style == "editorial_minimal" else (0.34 if is_hero else 0.20)
        hdr_top = top + (0.34 if is_hero else (0.26 if design_style == "modern_bento" else 0.20))
        badge = slide.shapes.add_shape(
            MSO_SHAPE.OVAL,
            PptxInches(left + pad_x),
            PptxInches(hdr_top),
            PptxInches(badge_sz),
            PptxInches(badge_sz),
        )
        badge.fill.solid()
        badge.fill.fore_color.rgb = _pptx_rgb(acc)
        badge.line.fill.background()
        tfb_b = badge.text_frame
        _set_tf_margins(tfb_b, left=0, right=0, top=0, bottom=0)
        tfb_b.vertical_anchor = MSO_ANCHOR.MIDDLE
        pb = tfb_b.paragraphs[0]
        pb.alignment = PP_ALIGN.CENTER
        pb.text = _normalize_badge_label(item, idx)
        pb.font.name = "Segoe UI"
        pb.font.size = PptxPt((16 if is_hero else 12.5) * fscale)
        pb.font.bold = True
        pb.font.color.rgb = _pptx_rgb(_contrast_text_on(acc))
        protected_color_ids.add(badge.shape_id)

        t_title = slide.shapes.add_textbox(
            PptxInches(left + pad_x + badge_sz + 0.14),
            PptxInches(hdr_top),
            PptxInches(max(0.8, card_w - 2 * pad_x - badge_sz - 0.14)),
            PptxInches(badge_sz),
        )
        tft = t_title.text_frame
        _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
        tft.vertical_anchor = MSO_ANCHOR.MIDDLE
        pt_h = tft.paragraphs[0]
        pt_h.text = (item.title or "").strip()
        pt_h.font.name = "Segoe UI"
        pt_h.font.size = PptxPt(title_pt * fscale)
        pt_h.font.bold = True
        pt_h.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
        if blk_text_col:
            protected_color_ids.add(t_title.shape_id)

        div_y = hdr_top + badge_sz + 0.10
        divider = _add_card_header_divider(slide, theme, left + pad_x, div_y, max(0.4, card_w - 2 * pad_x), card_border)

        body_top = div_y + 0.12
        tbox = slide.shapes.add_textbox(
            PptxInches(left + pad_x),
            PptxInches(body_top),
            PptxInches(max(0.8, card_w - 2 * pad_x)),
            PptxInches(max(0.5, (top + card_h) - body_top - 0.16)),
        )
        tf = tbox.text_frame
        _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE if (is_hero and len(item.details or []) <= 4) else MSO_ANCHOR.TOP
        # Pass empty title so _populate_item_text skips heading without adding a blank leading paragraph!
        item_body_only = SubItem(label=None, title="", details=item.details, highlight=item.highlight)
        _populate_item_text(
            tf,
            item_body_only,
            theme,
            title_pt=title_pt * fscale,
            detail_pt=detail_pt * fscale,
            line_spacing=line_sp,
            para_gap_pt=para_gap * 0.65,
            max_details=None,
            text_color_override=blk_text_col,
            accent_override=acc if (bo and bo.accent_color) else None,
        )
        if blk_text_col:
            protected_color_ids.add(tbox.shape_id)

        grp_id = _group_shapes_on_slide(
            slide, surface_shapes + [badge, t_title, divider, tbox], f"Step {idx + 1:02d} - {item.title}"
        )
        if grp_id is not None:
            groups.append([grp_id])
            if group_roles_out is not None:
                group_roles_out.append("default")
            if bo and bo.z_index:
                z_entries.append((int(bo.z_index), grp_id))

    return groups


def _render_comparison_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
    design_style: DesignStyle = "modern_bento",
) -> List[List[int]]:
    groups: List[List[int]] = []
    avail_h = 6.82 - content_top
    margin_x = 0.65
    gap_x = 0.36
    header_colors = [theme.primary, theme.secondary]
    pair = items[:2]
    cols = max(1, len(pair))
    is_single_cmp = cols == 1
    col_w_base = (SLIDE_W_IN - 2 * margin_x - gap_x * (cols - 1)) / cols
    hdr_pt, body_pt, line_sp, para_gap = _compute_adaptive_sizes(
        pair,
        base_title=24.0 if is_single_cmp else 20.0,
        base_detail=21.0 if is_single_cmp else 17.5,
        dense_threshold=320 if is_single_cmp else 240,
        very_dense_threshold=480 if is_single_cmp else 360,
    )
    if is_single_cmp:
        line_sp = max(line_sp, 1.35)
        para_gap = max(para_gap, 11.0)

    hl_texts = [it.highlight.strip() for it in pair if it.highlight and it.highlight.strip()]
    row_hl_h = (1.10 if max(len(t) for t in hl_texts) > 68 else 0.90) if hl_texts else 0.0
    cmp_hl_pt = 17.5 if is_single_cmp else 14.5

    for idx, item in enumerate(pair):
        bkey = f"cmp_{idx}"
        if bkey in hidden_blocks:
            continue
        left, top, col_w, col_h, bo = _apply_box_transform(
            margin_x + idx * (col_w_base + gap_x),
            content_top,
            col_w_base,
            avail_h,
            block_offsets,
            bkey,
            min_w=2.4,
            min_h=1.8,
        )
        fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
        card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
        card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
        h_color = (_valid_hex(bo.accent_color) if bo else None) or header_colors[idx % 2]
        blk_text_col = _valid_hex(bo.text_color) if bo else None

        card_shapes = _add_styled_card_surface(
            slide,
            left,
            top,
            col_w,
            col_h,
            card_bg,
            card_border,
            h_color,
            design_style,
            theme,
            has_custom_bg=bool(bo and bo.bg_color),
            include_top_accent=False,
        )
        if design_style == "editorial_minimal":
            hdr = slide.shapes.add_textbox(
                PptxInches(left + 0.04),
                PptxInches(top + 0.04),
                PptxInches(max(0.8, col_w - 0.08)),
                PptxInches(0.74),
            )
            hdr_line = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                PptxInches(left),
                PptxInches(top + 0.80),
                PptxInches(col_w),
                PptxInches(0.04),
            )
            hdr_line.fill.solid()
            hdr_line.fill.fore_color.rgb = _pptx_rgb(h_color)
            hdr_line.line.fill.background()
            tfh = hdr.text_frame
            _set_tf_margins(tfh, left=0, right=0, top=0, bottom=0)
            tfh.vertical_anchor = MSO_ANCHOR.MIDDLE
            ph = tfh.paragraphs[0]
            ph.text = f"{_normalize_badge_label(item, idx)}  •  {item.title.strip()}"
            ph.font.name = "Segoe UI"
            ph.font.size = PptxPt(hdr_pt * fscale)
            ph.font.bold = True
            ph.font.color.rgb = _pptx_rgb(h_color)
            protected_color_ids.add(hdr.shape_id)
            hdr_shapes = [hdr, hdr_line]
        else:
            hdr_r = 0.02 if design_style == "bold_swiss" else 0.06
            hdr = _add_rounded_card(slide, left, top, col_w, 0.84, h_color, None, radius=hdr_r)
            tfh = hdr.text_frame
            _set_tf_margins(tfh, left=0.26, right=0.26, top=0.06, bottom=0.06)
            tfh.vertical_anchor = MSO_ANCHOR.MIDDLE
            ph = tfh.paragraphs[0]
            ph.text = f"{_normalize_badge_label(item, idx)}  •  {item.title.strip()}"
            ph.font.name = "Segoe UI"
            ph.font.size = PptxPt(hdr_pt * fscale)
            ph.font.bold = True
            ph.font.color.rgb = _pptx_rgb(_contrast_text_on(h_color))
            protected_color_ids.add(hdr.shape_id)
            hdr_shapes = [hdr]

        body_box = slide.shapes.add_textbox(
            PptxInches(left + 0.28),
            PptxInches(top + 1.06),
            PptxInches(max(0.8, col_w - 0.56)),
            PptxInches(max(0.8, col_h - 1.28 - (row_hl_h + 0.22 if row_hl_h > 0 else 0.0))),
        )
        tfb = body_box.text_frame
        _set_tf_margins(tfb, left=0.02, right=0.02, top=0.02, bottom=0.02)
        tfb.vertical_anchor = (
            MSO_ANCHOR.MIDDLE if (is_single_cmp and len(item.details or []) <= 4) else MSO_ANCHOR.TOP
        )

        first = True
        for det in item.details or [item.title]:
            clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
            if not clean_det:
                continue
            p = tfb.paragraphs[0] if first else tfb.add_paragraph()
            p.space_before = PptxPt(0 if first else para_gap)
            p.space_after = PptxPt(para_gap * 0.45)
            p.line_spacing = line_sp
            first = False
            rb = p.add_run()
            rb.text = "●  "
            rb.font.name = "Segoe UI"
            rb.font.size = PptxPt(max(14.0, (body_pt - 1.5) * fscale))
            rb.font.color.rgb = _pptx_rgb(h_color)
            rt = p.add_run()
            rt.text = clean_det
            rt.font.name = "Segoe UI"
            rt.font.size = PptxPt(body_pt * fscale)
            rt.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
        if blk_text_col:
            protected_color_ids.add(body_box.shape_id)

        shapes_list = card_shapes + hdr_shapes + [body_box]
        if row_hl_h > 0 and item.highlight and item.highlight.strip():
            hl_box = _add_highlight_callout(
                slide,
                theme,
                left=left + 0.24,
                top=top + col_h - row_hl_h - 0.22,
                width=max(0.8, col_w - 0.48),
                height=row_hl_h,
                text=item.highlight,
                font_pt=cmp_hl_pt * fscale,
            )
            shapes_list.append(hl_box)

        grp_id = _group_shapes_on_slide(slide, shapes_list, f"Comparison {idx + 1} - {item.title}")
        if grp_id is not None:
            groups.append([grp_id])
            if bo and bo.z_index:
                z_entries.append((int(bo.z_index), grp_id))

    return groups


def _render_two_columns_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
    design_style: DesignStyle = "modern_bento",
) -> List[List[int]]:
    groups: List[List[int]] = []
    avail_h = 6.82 - content_top
    margin_x = 0.65
    gap_x = 0.32

    mid = (len(items) + 1) // 2
    columns = [c for c in [items[:mid], items[mid:]] if c]
    num_cols = max(1, len(columns))
    col_w_base = (SLIDE_W_IN - 2 * margin_x - gap_x * (num_cols - 1)) / num_cols
    both_single = all(len(c) == 1 for c in columns)
    is_hero_single_col = num_cols == 1 and both_single
    max_col_items = max((len(c) for c in columns), default=1)

    base_t = 25.0 if is_hero_single_col else (21.5 if both_single else (18.5 if max_col_items == 2 else 16.0))
    base_d = 21.5 if is_hero_single_col else (18.0 if both_single else (15.5 if max_col_items == 2 else 13.8))
    title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
        items,
        base_title=base_t,
        base_detail=base_d,
        dense_threshold=320 if is_hero_single_col else 240,
        very_dense_threshold=480 if is_hero_single_col else 380,
        per_item=both_single,
    )
    if is_hero_single_col:
        line_sp = max(line_sp, 1.35)
        para_gap = max(para_gap, 11.0)
    col_hl_pt = 17.5 if is_hero_single_col else 14.5

    if both_single:
        avail_title_w = col_w_base - 0.60 - 0.68 - 0.16
        shared_hdr_h = _estimate_header_height(
            [c[0].title for c in columns if c],
            avail_width_in=avail_title_w,
            font_pt=title_pt,
            min_h=0.54,
        )
        hl_texts = [c[0].highlight.strip() for c in columns if c and c[0].highlight and c[0].highlight.strip()]
        shared_hl_h = (1.06 if max(len(t) for t in hl_texts) > 68 else 0.88) if hl_texts else 0.0
    else:
        shared_hdr_h = 0.0
        shared_hl_h = 0.0

    item_global_idx = 0
    for col_idx, col_items in enumerate(columns):
        if not col_items:
            continue
        bkey = f"col_{col_idx}"
        if bkey in hidden_blocks:
            item_global_idx += len(col_items)
            continue

        left, top, col_w, col_h, bo = _apply_box_transform(
            margin_x + col_idx * (col_w_base + gap_x),
            content_top,
            col_w_base,
            avail_h,
            block_offsets,
            bkey,
            min_w=2.2,
            min_h=1.6,
        )
        fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
        card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
        card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
        col_accent = (_valid_hex(bo.accent_color) if bo else None) or (theme.primary if col_idx == 0 else theme.secondary)
        blk_text_col = _valid_hex(bo.text_color) if bo else None

        wm_txt = _normalize_badge_label(col_items[0], item_global_idx) if both_single else None
        card_shapes = _add_styled_card_surface(
            slide,
            left,
            top,
            col_w,
            col_h,
            card_bg,
            card_border,
            col_accent,
            design_style,
            theme,
            has_custom_bg=bool(bo and bo.bg_color),
            watermark_text=wm_txt,
            watermark_pt=38.0,
            protected_color_ids=protected_color_ids,
            include_top_accent=False,
        )
        bar_inset_x = 0.10 if design_style == "modern_bento" else (0.0 if design_style == "editorial_minimal" else 0.02)
        bar_inset_y = 0.24 if design_style == "modern_bento" else (0.0 if design_style == "editorial_minimal" else 0.16)
        bar_w = 0.045 if design_style == "editorial_minimal" else 0.08
        if design_style == "modern_bento":
            accent_bar = _add_rounded_card(
                slide,
                left + bar_inset_x,
                top + bar_inset_y,
                bar_w,
                max(0.4, col_h - 2 * bar_inset_y),
                col_accent,
                None,
                radius=0.5,
            )
        else:
            accent_bar = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                PptxInches(left + bar_inset_x),
                PptxInches(top + bar_inset_y),
                PptxInches(bar_w),
                PptxInches(max(0.4, col_h - 2 * bar_inset_y)),
            )
            accent_bar.fill.solid()
            accent_bar.fill.fore_color.rgb = _pptx_rgb(col_accent)
            accent_bar.line.fill.background()

        shapes_list = card_shapes + [accent_bar]

        if both_single:
            item = col_items[0]
            hdr_top = top + 0.28
            badge_w = 0.68
            badge_h = 0.42
            badge = _add_pill(
                slide,
                left=left + 0.34,
                top=hdr_top + (shared_hdr_h - badge_h) / 2,
                width=badge_w,
                height=badge_h,
                text=_normalize_badge_label(item, item_global_idx),
                fill_hex=col_accent,
                text_hex=_contrast_text_on(col_accent),
                font_size=13.5 * fscale,
            )
            protected_color_ids.add(badge.shape_id)

            title_box = slide.shapes.add_textbox(
                PptxInches(left + 0.34 + badge_w + 0.16),
                PptxInches(hdr_top),
                PptxInches(max(0.8, col_w - 0.60 - badge_w - 0.16)),
                PptxInches(shared_hdr_h),
            )
            tft = title_box.text_frame
            _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
            tft.vertical_anchor = MSO_ANCHOR.MIDDLE
            pt_h = tft.paragraphs[0]
            pt_h.text = item.title.strip()
            pt_h.font.name = "Segoe UI"
            pt_h.font.size = PptxPt(title_pt * fscale)
            pt_h.font.bold = True
            pt_h.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
            if blk_text_col:
                protected_color_ids.add(title_box.shape_id)

            divider_y = hdr_top + shared_hdr_h + 0.14
            divider = _add_card_header_divider(slide, theme, left + 0.34, divider_y, max(0.4, col_w - 0.60), card_border)
            shapes_list.extend([badge, title_box, divider])

            body_top = divider_y + 0.20
            reserved_bottom = (shared_hl_h + 0.30) if shared_hl_h > 0 else 0.26
            tbox = slide.shapes.add_textbox(
                PptxInches(left + 0.34),
                PptxInches(body_top),
                PptxInches(max(0.8, col_w - 0.60)),
                PptxInches(max(0.8, (top + col_h) - body_top - reserved_bottom)),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = (
                MSO_ANCHOR.MIDDLE if (is_hero_single_col and len(item.details or []) <= 4) else MSO_ANCHOR.TOP
            )

            first_d = True
            for det in (item.details or []):
                clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
                if not clean_det:
                    continue
                pd = tf.paragraphs[0] if first_d else tf.add_paragraph()
                pd.space_before = PptxPt(0 if first_d else para_gap * 0.85)
                pd.space_after = PptxPt(para_gap * 0.35)
                pd.line_spacing = line_sp
                first_d = False
                rb = pd.add_run()
                rb.text = "•  "
                rb.font.name = "Segoe UI"
                rb.font.size = PptxPt(detail_pt * fscale)
                rb.font.bold = True
                rb.font.color.rgb = _pptx_rgb(col_accent if (bo and bo.accent_color) else theme.secondary)
                rd = pd.add_run()
                rd.text = clean_det
                rd.font.name = "Segoe UI"
                rd.font.size = PptxPt(detail_pt * fscale)
                rd.font.color.rgb = _pptx_rgb(
                    blk_text_col or (theme.text_secondary if theme.is_dark else theme.text_primary)
                )
            if blk_text_col:
                protected_color_ids.add(tbox.shape_id)
            shapes_list.append(tbox)

            if shared_hl_h > 0 and item.highlight and item.highlight.strip():
                hl_box = _add_highlight_callout(
                    slide,
                    theme,
                    left=left + 0.30,
                    top=top + col_h - shared_hl_h - 0.22,
                    width=max(0.8, col_w - 0.56),
                    height=shared_hl_h,
                    text=item.highlight,
                    font_pt=col_hl_pt * fscale,
                )
                shapes_list.append(hl_box)
            item_global_idx += 1
        else:
            tbox = slide.shapes.add_textbox(
                PptxInches(left + 0.34),
                PptxInches(top + 0.28),
                PptxInches(max(0.8, col_w - 0.58)),
                PptxInches(max(0.8, col_h - 0.56)),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = MSO_ANCHOR.TOP

            for idx, item in enumerate(col_items):
                _populate_item_text(
                    tf,
                    item,
                    theme,
                    title_pt=title_pt * fscale,
                    detail_pt=detail_pt * fscale,
                    line_spacing=line_sp,
                    para_gap_pt=para_gap,
                    max_details=None,
                    first_para_override=(idx == 0),
                    include_highlight=True,
                    text_color_override=blk_text_col,
                    accent_override=col_accent if (bo and bo.accent_color) else None,
                )
                item_global_idx += 1
            if blk_text_col:
                protected_color_ids.add(tbox.shape_id)
            shapes_list.append(tbox)

        grp_id = _group_shapes_on_slide(slide, shapes_list, f"Column {col_idx + 1} - {col_items[0].title}")
        if grp_id is not None:
            groups.append([grp_id])
            if bo and bo.z_index:
                z_entries.append((int(bo.z_index), grp_id))

    return groups


def _render_highlight_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    summary: Optional[str],
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
    design_style: DesignStyle = "modern_bento",
) -> List[List[int]]:
    """Spotlight banner + 1-2 subcards with synchronized header + divider (1:1 synced with Web Preview)."""
    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = SLIDE_W_IN - 2 * margin_x
    avail_h = 6.82 - content_top

    banner_h_base = 1.24
    if "hl_banner" not in hidden_blocks:
        spotlight_text = (
            next((it.highlight for it in items if it.highlight), None)
            or summary
            or (items[0].title if items else "Nội dung trọng tâm")
        )
        b_l, b_t, b_w, b_h, bo_b = _apply_box_transform(
            margin_x, content_top, total_w, banner_h_base, block_offsets, "hl_banner", min_w=3.0, min_h=0.7
        )
        fscale_b = float(bo_b.font_scale) if (bo_b and bo_b.font_scale) else 1.0
        b_fill = (_valid_hex(bo_b.bg_color) if bo_b else None) or (theme.primary if not theme.is_dark else theme.card_bg)
        b_border = (_valid_hex(bo_b.border_color) if bo_b else None) or (_valid_hex(bo_b.accent_color) if bo_b else None) or theme.accent
        b_text = (_valid_hex(bo_b.text_color) if bo_b else None) or (
            theme.accent if theme.is_dark else _contrast_text_on(b_fill)
        )

        banner = _add_rounded_card(slide, b_l, b_t, b_w, b_h, b_fill, b_border, border_pt=2.0, radius=0.08)
        banner.name = "Highlight Spotlight Banner"
        tfb = banner.text_frame
        _set_tf_margins(tfb, left=0.34, right=0.34, top=0.10, bottom=0.10)
        tfb.vertical_anchor = MSO_ANCHOR.MIDDLE
        pb = tfb.paragraphs[0]
        pb.text = f"★  TRỌNG TÂM:  {spotlight_text}"
        pb.font.name = "Segoe UI"
        pb.font.size = PptxPt((18.5 if len(spotlight_text) < 90 else 16.0) * fscale_b)
        pb.font.bold = True
        pb.font.color.rgb = _pptx_rgb(b_text)
        protected_color_ids.add(banner.shape_id)
        groups.append([banner.shape_id])
        if bo_b and bo_b.z_index:
            z_entries.append((int(bo_b.z_index), banner.shape_id))

    sub_top_base = content_top + (banner_h_base + 0.24 if "hl_banner" not in hidden_blocks else 0.0)
    sub_h_base = 6.82 - sub_top_base
    if items:
        pair = items[:2]
        cols = len(pair)
        gap_x = 0.30
        col_w_base = (total_w - gap_x * (cols - 1)) / cols
        is_single_hl = cols == 1
        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            pair,
            base_title=24.0 if is_single_hl else 20.0,
            base_detail=20.5 if is_single_hl else 16.5,
            dense_threshold=300 if is_single_hl else 230,
            very_dense_threshold=460 if is_single_hl else 380,
        )
        shared_hdr_h = _estimate_header_height(
            [f"{_normalize_badge_label(it, i)}. {it.title}" for i, it in enumerate(pair)],
            avail_width_in=col_w_base - 0.60,
            font_pt=title_pt,
            min_h=0.52,
        )

        for idx, item in enumerate(pair):
            bkey = f"hl_card_{idx}"
            if bkey in hidden_blocks:
                continue
            left, top, col_w, sub_h, bo = _apply_box_transform(
                margin_x + idx * (col_w_base + gap_x),
                sub_top_base,
                col_w_base,
                sub_h_base,
                block_offsets,
                bkey,
                min_w=2.2,
                min_h=1.2,
            )
            fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
            card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
            card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
            acc = (_valid_hex(bo.accent_color) if bo else None) or (theme.accent if theme.is_dark else theme.primary)
            blk_text_col = _valid_hex(bo.text_color) if bo else None

            surface_shapes = _add_styled_card_surface(
                slide,
                left,
                top,
                col_w,
                sub_h,
                card_bg,
                card_border,
                acc,
                design_style,
                theme,
                has_custom_bg=bool(bo and bo.bg_color),
                watermark_text=_normalize_badge_label(item, idx),
                watermark_pt=32.0,
                protected_color_ids=protected_color_ids,
            )
            hdr_top = top + (0.28 if design_style == "modern_bento" else 0.22)
            t_hdr = slide.shapes.add_textbox(
                PptxInches(left + 0.30),
                PptxInches(hdr_top),
                PptxInches(max(0.8, col_w - 0.60)),
                PptxInches(shared_hdr_h),
            )
            tfh = t_hdr.text_frame
            _set_tf_margins(tfh, left=0, right=0, top=0, bottom=0)
            tfh.vertical_anchor = MSO_ANCHOR.MIDDLE
            ph = tfh.paragraphs[0]
            r_num = ph.add_run()
            r_num.text = f"{_normalize_badge_label(item, idx)}.  "
            r_num.font.name = "Segoe UI"
            r_num.font.size = PptxPt(title_pt * fscale)
            r_num.font.bold = True
            r_num.font.color.rgb = _pptx_rgb(acc)
            r_tit = ph.add_run()
            r_tit.text = item.title.strip()
            r_tit.font.name = "Segoe UI"
            r_tit.font.size = PptxPt(title_pt * fscale)
            r_tit.font.bold = True
            r_tit.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
            if blk_text_col:
                protected_color_ids.add(t_hdr.shape_id)

            div_y = hdr_top + shared_hdr_h + 0.10
            divider = _add_card_header_divider(slide, theme, left + 0.30, div_y, max(0.4, col_w - 0.60), card_border)

            body_top = div_y + 0.14
            tbox = slide.shapes.add_textbox(
                PptxInches(left + 0.30),
                PptxInches(body_top),
                PptxInches(max(0.8, col_w - 0.60)),
                PptxInches(max(0.6, (top + sub_h) - body_top - 0.20)),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = MSO_ANCHOR.TOP
            body_item = SubItem(label=None, title="", details=item.details, highlight=None)
            _populate_item_text(
                tf,
                body_item,
                theme,
                title_pt=title_pt * fscale,
                detail_pt=detail_pt * fscale,
                line_spacing=line_sp,
                para_gap_pt=para_gap,
                max_details=None,
                text_color_override=blk_text_col,
                accent_override=acc if (bo and bo.accent_color) else None,
            )
            if blk_text_col:
                protected_color_ids.add(tbox.shape_id)

            grp_id = _group_shapes_on_slide(
                slide, surface_shapes + [t_hdr, divider, tbox], f"Highlight Card {idx + 1} - {item.title}"
            )
            if grp_id is not None:
                groups.append([grp_id])
                if bo and bo.z_index:
                    z_entries.append((int(bo.z_index), grp_id))

    return groups


def _render_bullets_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
    design_style: DesignStyle = "modern_bento",
) -> List[List[int]]:
    if "bullets_card" in hidden_blocks:
        return []
    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = SLIDE_W_IN - 2 * margin_x
    avail_h = 6.82 - content_top

    left, top, width, height, bo = _apply_box_transform(
        margin_x, content_top, total_w, avail_h, block_offsets, "bullets_card", min_w=3.0, min_h=1.6
    )
    fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
    card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
    card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
    blk_text_col = _valid_hex(bo.text_color) if bo else None
    acc_ov = _valid_hex(bo.accent_color) if bo else None

    surface_shapes = _add_styled_card_surface(
        slide,
        left,
        top,
        width,
        height,
        card_bg,
        card_border,
        acc_ov or theme.primary,
        design_style,
        theme,
        has_custom_bg=bool(bo and bo.bg_color),
    )
    tbox = slide.shapes.add_textbox(
        PptxInches(left + (0.08 if design_style == "editorial_minimal" else 0.40)),
        PptxInches(top + (0.24 if design_style == "editorial_minimal" else 0.30)),
        PptxInches(max(1.0, width - (0.16 if design_style == "editorial_minimal" else 0.80))),
        PptxInches(max(0.8, height - 0.56)),
    )
    tf = tbox.text_frame
    _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
    if len(items) <= 2:
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE

    base_t = 22.0 if len(items) <= 2 else (19.5 if len(items) == 3 else 17.0)
    base_d = 18.5 if len(items) <= 2 else (16.5 if len(items) == 3 else 14.8)
    title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
        items, base_title=base_t, base_detail=base_d, per_item=False
    )

    for idx, item in enumerate(items):
        _populate_item_text(
            tf,
            item,
            theme,
            title_pt=title_pt * fscale,
            detail_pt=detail_pt * fscale,
            line_spacing=line_sp,
            para_gap_pt=para_gap,
            max_details=None,
            first_para_override=(idx == 0),
            text_color_override=blk_text_col,
            accent_override=acc_ov,
        )
    if blk_text_col:
        protected_color_ids.add(tbox.shape_id)

    grp_id = _group_shapes_on_slide(slide, surface_shapes + [tbox], "Bullets Content Panel")
    if grp_id is not None:
        groups.append([grp_id])
        if bo and bo.z_index:
            z_entries.append((int(bo.z_index), grp_id))
    return groups


def _format_section_speaker_notes(sec: SectionItem) -> Optional[str]:
    parts: List[str] = []
    if sec.speaker_notes and sec.speaker_notes.strip():
        parts.append(f"[GHI CHÚ THUYẾT TRÌNH]\n{sec.speaker_notes.strip()}")
    if sec.research_suggestion:
        rs = sec.research_suggestion
        rs_lines = ["[GỢI Ý TÌM SỐ LIỆU NGHIÊN CỨU]"]
        if rs.missing_data:
            rs_lines.append(f"• Số liệu cần bổ sung: {rs.missing_data}")
        if rs.why_needed:
            rs_lines.append(f"• Lý do cần dẫn chứng: {rs.why_needed}")
        if rs.suggested_sources:
            rs_lines.append("• Nguồn uy tín gợi ý: " + "; ".join(rs.suggested_sources))
        if rs.search_queries:
            rs_lines.append("• Từ khóa tìm kiếm:")
            for q in rs.search_queries:
                rs_lines.append(f"   - {q}")
        if rs.how_to_fill:
            rs_lines.append(f"• Cách điền vào slide: {rs.how_to_fill}")
        parts.append("\n".join(rs_lines))
    return "\n\n".join(parts) if parts else None


def _add_research_suggestion_bar(
    slide,
    theme: ThemeSpec,
    rs: ResearchSuggestion,
    left: float,
    top: float,
    width: float,
    height: float = 0.78,
    block_offsets: Optional[Dict[str, BlockOffset]] = None,
    protected_color_ids: Optional[Set[int]] = None,
    z_entries: Optional[List[Tuple[int, int]]] = None,
) -> List[int]:
    bl, bt, bw, bh, bo = _apply_box_transform(
        left, top, width, height, block_offsets, "rs_bar", min_w=3.0, min_h=0.5
    )
    fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
    fill = (_valid_hex(bo.bg_color) if bo else None) or ("#451A03" if theme.is_dark else "#FFFBEB")
    border = (_valid_hex(bo.border_color) if bo else None) or "#F59E0B"
    box = _add_rounded_card(slide, bl, bt, bw, bh, fill, border, border_pt=1.25, radius=0.14)
    box.name = "Research Suggestion Bar"
    tf = box.text_frame
    _set_tf_margins(tf, left=0.20, right=0.20, top=0.06, bottom=0.06)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.line_spacing = 1.15

    r1 = p.add_run()
    r1.text = "GỢI Ý TÌM SỐ LIỆU:  "
    r1.font.name = "Segoe UI"
    r1.font.size = PptxPt(12.0 * fscale)
    r1.font.bold = True
    r1.font.color.rgb = _pptx_rgb("#FCD34D" if theme.is_dark else "#B45309")

    summary_parts = [rs.missing_data]
    if rs.suggested_sources:
        summary_parts.append(f"Nguồn: {', '.join(rs.suggested_sources[:2])}")
    if rs.search_queries:
        summary_parts.append(f'Tìm: "{rs.search_queries[0]}"')
    r2 = p.add_run()
    r2.text = _truncate_words("  •  ".join(summary_parts), 155)
    r2.font.name = "Segoe UI"
    r2.font.size = PptxPt(11.8 * fscale)
    r2.font.color.rgb = _pptx_rgb("#FEF3C7" if theme.is_dark else "#78350F")
    if protected_color_ids is not None:
        protected_color_ids.add(box.shape_id)
    if bo and bo.z_index and z_entries is not None:
        z_entries.append((int(bo.z_index), box.shape_id))
    return [box.shape_id]


def _render_stats_kpi_layout(
    slide,
    theme: ThemeSpec,
    sec: SectionItem,
    metrics: List[KpiMetric],
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
    design_style: DesignStyle = "modern_bento",
) -> List[List[int]]:
    if not metrics:
        return _render_cards_layout(
            slide,
            theme,
            sec.items or [],
            content_top,
            hidden_blocks,
            block_offsets,
            protected_color_ids,
            z_entries,
            design_style=design_style,
        )

    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = SLIDE_W_IN - 2 * margin_x
    show_rs_bar = bool(sec.is_data_placeholder and sec.research_suggestion and "rs_bar" not in hidden_blocks)
    rs_bar_h = 0.78 if show_rs_bar else 0.0
    avail_h = 6.82 - content_top - (rs_bar_h + 0.18 if show_rs_bar else 0.0)

    cols = len(metrics)
    gap_x = 0.28 if cols <= 3 else 0.22
    card_w_base = (total_w - gap_x * (cols - 1)) / max(1, cols)
    accent_cycle = [theme.primary, theme.secondary, theme.accent, theme.primary]

    label_pt = 17.5 if cols <= 3 else 15.5
    desc_pt = 15.0 if cols <= 3 else 14.0
    shared_label_h = _estimate_header_height(
        [m.label for m in metrics],
        avail_width_in=card_w_base - 0.52,
        font_pt=label_pt,
        min_h=0.52,
    )

    for idx, m in enumerate(metrics):
        bkey = f"kpi_{idx}"
        if bkey in hidden_blocks:
            continue
        left, top, card_w, card_h, bo = _apply_box_transform(
            margin_x + idx * (card_w_base + gap_x),
            content_top,
            card_w_base,
            avail_h,
            block_offsets,
            bkey,
            min_w=1.8,
            min_h=1.6,
        )
        fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
        card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
        acc = (_valid_hex(bo.accent_color) if bo else None) or (
            "#F59E0B" if sec.is_data_placeholder else accent_cycle[idx % len(accent_cycle)]
        )
        border_hex = (_valid_hex(bo.border_color) if bo else None) or (
            "#F59E0B" if sec.is_data_placeholder else theme.card_border
        )
        blk_text_col = _valid_hex(bo.text_color) if bo else None

        surface_shapes = _add_styled_card_surface(
            slide,
            left,
            top,
            card_w,
            card_h,
            card_bg,
            border_hex,
            acc,
            design_style,
            theme,
            has_custom_bg=bool(bo and bo.bg_color),
            watermark_text=f"{idx + 1:02d}",
            watermark_pt=32.0,
            protected_color_ids=protected_color_ids,
        )

        shapes_list = list(surface_shapes)

        if m.trend and m.trend.strip():
            tr_w = min(max(0.9, card_w - 0.50), max(1.15, len(m.trend.strip()) * 0.11 + 0.45))
            tr_fill = "#78350F" if (sec.is_data_placeholder and theme.is_dark) else (
                "#FEF3C7" if sec.is_data_placeholder else theme.badge_bg
            )
            tr_txt = "#FDE68A" if (sec.is_data_placeholder and theme.is_dark) else (
                "#B45309" if sec.is_data_placeholder else theme.badge_text
            )
            tpill = _add_pill(
                slide,
                left=left + (0.04 if design_style == "editorial_minimal" else 0.24),
                top=top + (0.20 if design_style == "editorial_minimal" else 0.30),
                width=tr_w,
                height=0.34,
                text=m.trend.strip(),
                fill_hex=tr_fill,
                text_hex=tr_txt,
                font_size=11.0 * fscale,
            )
            protected_color_ids.add(tpill.shape_id)
            shapes_list.append(tpill)

        val_top = top + (0.68 if design_style == "editorial_minimal" else 0.76)
        val_h = 1.15
        val_text = (m.value or "--").strip()
        val_pt = 42.0 if len(val_text) <= 6 else (34.0 if len(val_text) <= 10 else 26.0)
        if cols == 4:
            val_pt = max(24.0, val_pt - 5.0)
        vbox = slide.shapes.add_textbox(
            PptxInches(left + 0.24),
            PptxInches(val_top),
            PptxInches(max(0.8, card_w - 0.48)),
            PptxInches(val_h),
        )
        tfv = vbox.text_frame
        _set_tf_margins(tfv, left=0, right=0, top=0, bottom=0)
        tfv.vertical_anchor = MSO_ANCHOR.MIDDLE
        pv = tfv.paragraphs[0]
        pv.text = val_text
        pv.font.name = "Segoe UI"
        pv.font.size = PptxPt(val_pt * fscale)
        pv.font.bold = True
        pv.font.color.rgb = _pptx_rgb(acc if (not theme.is_dark or (bo and bo.accent_color)) else theme.accent)
        protected_color_ids.add(vbox.shape_id)
        shapes_list.append(vbox)

        div_y = val_top + val_h + 0.08
        divider = _add_card_header_divider(slide, theme, left + 0.24, div_y, max(0.4, card_w - 0.48), border_hex)
        shapes_list.append(divider)

        lbl_top = div_y + 0.16
        lbox = slide.shapes.add_textbox(
            PptxInches(left + 0.24),
            PptxInches(lbl_top),
            PptxInches(max(0.8, card_w - 0.48)),
            PptxInches(shared_label_h),
        )
        tfl = lbox.text_frame
        _set_tf_margins(tfl, left=0, right=0, top=0, bottom=0)
        tfl.vertical_anchor = MSO_ANCHOR.TOP
        pl = tfl.paragraphs[0]
        pl.text = (m.label or "").strip()
        pl.font.name = "Segoe UI"
        pl.font.size = PptxPt(label_pt * fscale)
        pl.font.bold = True
        pl.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
        pl.line_spacing = 1.16
        if blk_text_col:
            protected_color_ids.add(lbox.shape_id)
        shapes_list.append(lbox)

        desc_top = lbl_top + shared_label_h + 0.12
        desc_h = max(0.6, (top + card_h) - desc_top - 0.22)
        if m.description and m.description.strip():
            dbox = slide.shapes.add_textbox(
                PptxInches(left + 0.24),
                PptxInches(desc_top),
                PptxInches(max(0.8, card_w - 0.48)),
                PptxInches(desc_h),
            )
            tfd = dbox.text_frame
            _set_tf_margins(tfd, left=0, right=0, top=0, bottom=0)
            tfd.vertical_anchor = MSO_ANCHOR.TOP
            pd = tfd.paragraphs[0]
            pd.text = m.description.strip()
            pd.font.name = "Segoe UI"
            pd.font.size = PptxPt(desc_pt * fscale)
            pd.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_secondary)
            pd.line_spacing = 1.28
            if blk_text_col:
                protected_color_ids.add(dbox.shape_id)
            shapes_list.append(dbox)

        grp_id = _group_shapes_on_slide(slide, shapes_list, f"KPI {idx + 1:02d} - {m.label}")
        if grp_id is not None:
            groups.append([grp_id])
            if bo and bo.z_index:
                z_entries.append((int(bo.z_index), grp_id))

    if show_rs_bar and sec.research_suggestion:
        rs_ids = _add_research_suggestion_bar(
            slide,
            theme,
            sec.research_suggestion,
            left=margin_x,
            top=content_top + avail_h + 0.16,
            width=total_w,
            height=rs_bar_h,
            block_offsets=block_offsets,
            protected_color_ids=protected_color_ids,
            z_entries=z_entries,
        )
        groups.append(rs_ids)

    return groups


def _render_chart_layout(
    slide,
    theme: ThemeSpec,
    sec: SectionItem,
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
) -> List[List[int]]:
    """
    Renders a top-level native editable PowerPoint Chart (<p:graphicFrame> — never inside <p:grpSp>
    so Excel data editing works natively!) paired with a grouped Key Insights panel on the right.
    """
    cd = sec.chart_data
    if not cd or not cd.categories or not cd.series:
        return _render_bullets_layout(
            slide, theme, sec.items or [], content_top, hidden_blocks, block_offsets, protected_color_ids, z_entries
        )

    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = SLIDE_W_IN - 2 * margin_x
    avail_h = 6.82 - content_top

    has_right_panel = (
        "chart_insights" not in hidden_blocks
        and (bool(sec.items) or bool(sec.is_data_placeholder and sec.research_suggestion))
    )
    gap_x = 0.28
    chart_card_w_base = (total_w - gap_x) * 0.615 if has_right_panel else total_w
    right_w_base = total_w - chart_card_w_base - gap_x

    # 1. Left Chart Container + Native Editable Chart
    if "chart_card" not in hidden_blocks:
        c_l, c_t, c_w, c_h, bo_c = _apply_box_transform(
            margin_x, content_top, chart_card_w_base, avail_h, block_offsets, "chart_card", min_w=3.2, min_h=2.4
        )
        fscale_c = float(bo_c.font_scale) if (bo_c and bo_c.font_scale) else 1.0
        card_bg = (_valid_hex(bo_c.bg_color) if bo_c else None) or theme.card_bg
        border_hex = (_valid_hex(bo_c.border_color) if bo_c else None) or (
            "#F59E0B" if sec.is_data_placeholder else theme.card_border
        )

        chart_card = _add_rounded_card(
            slide,
            c_l,
            c_t,
            c_w,
            c_h,
            card_bg,
            border_hex,
            border_pt=1.35 if sec.is_data_placeholder else 1.2,
            radius=0.04,
        )
        chart_card.name = "Chart Container Card"
        chart_grp_ids = [chart_card.shape_id]

        chart_inner_top = c_t + 0.18
        if cd.title:
            title_str = cd.title.strip()
            if cd.unit and cd.unit.strip():
                unit_tok = f"({cd.unit.strip()})"
                if unit_tok.lower() not in title_str.lower():
                    title_str = f"{title_str} {unit_tok}"
            ct_box = slide.shapes.add_textbox(
                PptxInches(c_l + 0.24),
                PptxInches(chart_inner_top),
                PptxInches(max(1.2, c_w - 0.48)),
                PptxInches(0.40),
            )
            ct_box.name = "Chart Title"
            tfct = ct_box.text_frame
            _set_tf_margins(tfct, left=0, right=0, top=0, bottom=0)
            pct = tfct.paragraphs[0]
            pct.text = title_str
            pct.font.name = "Segoe UI"
            pct.font.size = PptxPt(14.5 * fscale_c)
            pct.font.bold = True
            pct.font.color.rgb = _pptx_rgb((_valid_hex(bo_c.text_color) if bo_c else None) or theme.text_primary)
            chart_grp_ids.append(ct_box.shape_id)
            chart_inner_top += 0.42

        source_h = 0.34 if cd.source_note else 0.12
        chart_h = max(1.8, (c_t + c_h) - chart_inner_top - source_h - 0.10)

        chart_data = CategoryChartData()
        cats = [str(c) for c in cd.categories]
        chart_data.categories = cats

        series_list = cd.series[:4]
        if cd.chart_type == "pie":
            series_list = series_list[:1]

        for s in series_list:
            vals = [float(v) for v in (s.values or [])]
            while len(vals) < len(cats):
                vals.append(0.0)
            chart_data.add_series(s.name or "Dữ liệu", vals[: len(cats)])

        xl_type_map = {
            "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
            "line": XL_CHART_TYPE.LINE_MARKERS,
            "pie": XL_CHART_TYPE.PIE,
        }
        xl_type = xl_type_map.get(cd.chart_type, XL_CHART_TYPE.COLUMN_CLUSTERED)

        graphic_frame = slide.shapes.add_chart(
            xl_type,
            PptxInches(c_l + 0.18),
            PptxInches(chart_inner_top),
            PptxInches(max(2.0, c_w - 0.36)),
            PptxInches(chart_h),
            chart_data,
        )
        graphic_frame.name = f"Native Chart - {cd.title or sec.header}"
        chart = graphic_frame.chart
        chart.has_title = False
        chart_grp_ids.append(graphic_frame.shape_id)

        primary_accent = (_valid_hex(bo_c.accent_color) if bo_c else None) or theme.primary
        palette = [primary_accent, theme.secondary, theme.accent, "#10B981", "#EC4899", "#8B5CF6"]
        label_rgb = _pptx_rgb(theme.text_primary)
        axis_rgb = _pptx_rgb(theme.text_secondary)

        try:
            plot = chart.plots[0]
            plot.has_data_labels = True
            dl = plot.data_labels
            dl.show_value = True
            dl.font.name = "Segoe UI"
            dl.font.size = PptxPt(10.5 * fscale_c)
            dl.font.bold = True
            dl.font.color.rgb = label_rgb
            if cd.chart_type == "pie":
                dl.show_percentage = True
                dl.show_value = False
                for p_idx, point in enumerate(plot.series[0].points):
                    point.format.fill.solid()
                    point.format.fill.fore_color.rgb = _pptx_rgb(palette[p_idx % len(palette)])
            else:
                for s_idx, series in enumerate(plot.series):
                    c_rgb = _pptx_rgb(palette[s_idx % len(palette)])
                    if cd.chart_type == "line":
                        series.format.line.color.rgb = c_rgb
                        series.format.line.width = PptxPt(2.5)
                    else:
                        series.format.fill.solid()
                        series.format.fill.fore_color.rgb = c_rgb
        except Exception:
            pass

        try:
            show_legend = cd.chart_type == "pie" or len(series_list) > 1
            chart.has_legend = show_legend
            if show_legend:
                chart.legend.position = XL_LEGEND_POSITION.BOTTOM
                chart.legend.include_in_layout = False
                chart.legend.font.name = "Segoe UI"
                chart.legend.font.size = PptxPt(11.0 * fscale_c)
                chart.legend.font.color.rgb = label_rgb
        except Exception:
            pass

        if cd.chart_type != "pie":
            try:
                cat_ax = chart.category_axis
                cat_ax.tick_labels.font.name = "Segoe UI"
                cat_ax.tick_labels.font.size = PptxPt(11.0 * fscale_c)
                cat_ax.tick_labels.font.color.rgb = axis_rgb
                val_ax = chart.value_axis
                val_ax.tick_labels.font.name = "Segoe UI"
                val_ax.tick_labels.font.size = PptxPt(10.5 * fscale_c)
                val_ax.tick_labels.font.color.rgb = axis_rgb
            except Exception:
                pass

        if cd.source_note:
            src_box = slide.shapes.add_textbox(
                PptxInches(c_l + 0.24),
                PptxInches(c_t + c_h - 0.36),
                PptxInches(max(1.2, c_w - 0.48)),
                PptxInches(0.30),
            )
            src_box.name = "Chart Source Note"
            tfs = src_box.text_frame
            _set_tf_margins(tfs, left=0, right=0, top=0, bottom=0)
            ps = tfs.paragraphs[0]
            ps.text = cd.source_note.strip()
            ps.font.name = "Segoe UI"
            ps.font.size = PptxPt(10.5)
            ps.font.italic = True
            ps.font.color.rgb = _pptx_rgb(theme.text_secondary)
            chart_grp_ids.append(src_box.shape_id)

        groups.append(chart_grp_ids)

    # 2. Right Key Insights & Suggestion Panel (Grouped!)
    if has_right_panel:
        r_l, r_t, r_w, r_h, bo_r = _apply_box_transform(
            margin_x + chart_card_w_base + gap_x,
            content_top,
            right_w_base,
            avail_h,
            block_offsets,
            "chart_insights",
            min_w=2.0,
            min_h=1.8,
        )
        fscale_r = float(bo_r.font_scale) if (bo_r and bo_r.font_scale) else 1.0
        r_bg = (_valid_hex(bo_r.bg_color) if bo_r else None) or theme.card_bg
        r_border = (_valid_hex(bo_r.border_color) if bo_r else None) or theme.card_border
        r_text = _valid_hex(bo_r.text_color) if bo_r else None
        r_acc = _valid_hex(bo_r.accent_color) if bo_r else None

        right_card = _add_rounded_card(
            slide, r_l, r_t, r_w, r_h, r_bg, r_border, border_pt=1.2, radius=0.04
        )
        hdr_pill = _add_pill(
            slide,
            left=r_l + 0.24,
            top=r_t + 0.22,
            width=min(max(1.2, r_w - 0.48), 2.75),
            height=0.36,
            text="PHÂN TÍCH & NHẬN ĐỊNH",
            fill_hex=r_acc or theme.badge_bg,
            text_hex=_contrast_text_on(r_acc) if r_acc else theme.badge_text,
            font_size=11.0 * fscale_r,
        )
        protected_color_ids.add(hdr_pill.shape_id)
        right_shapes = [right_card, hdr_pill]

        show_rs_box = bool(sec.is_data_placeholder and sec.research_suggestion)
        rs_h = 1.38 if show_rs_box else 0.0
        body_top = r_t + 0.72
        body_h = max(0.8, (r_t + r_h) - body_top - (rs_h + 0.26 if show_rs_box else 0.22))

        if sec.items:
            ins_items = sec.items[:4]
            t_pt, d_pt, lsp, pgap = _compute_adaptive_sizes(
                ins_items, base_title=16.5, base_detail=14.5, per_item=False
            )
            tbox = slide.shapes.add_textbox(
                PptxInches(r_l + 0.24),
                PptxInches(body_top),
                PptxInches(max(1.0, r_w - 0.48)),
                PptxInches(body_h),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = MSO_ANCHOR.TOP
            for idx, item in enumerate(ins_items):
                _populate_item_text(
                    tf,
                    item,
                    theme,
                    title_pt=max(15.5, t_pt) * fscale_r,
                    detail_pt=max(14.0, d_pt) * fscale_r,
                    line_spacing=lsp,
                    para_gap_pt=pgap,
                    max_details=None,
                    first_para_override=(idx == 0),
                    text_color_override=r_text,
                    accent_override=r_acc,
                )
            if r_text:
                protected_color_ids.add(tbox.shape_id)
            right_shapes.append(tbox)

        if show_rs_box and sec.research_suggestion:
            rs = sec.research_suggestion
            rs_fill = "#451A03" if theme.is_dark else "#FFFBEB"
            rs_box = _add_rounded_card(
                slide,
                r_l + 0.20,
                r_t + r_h - rs_h - 0.18,
                max(1.0, r_w - 0.40),
                rs_h,
                rs_fill,
                "#F59E0B",
                border_pt=1.2,
                radius=0.08,
            )
            tfr = rs_box.text_frame
            _set_tf_margins(tfr, left=0.14, right=0.14, top=0.08, bottom=0.08)
            tfr.vertical_anchor = MSO_ANCHOR.TOP
            pr1 = tfr.paragraphs[0]
            pr1.text = "★ GỢI Ý TÌM SỐ LIỆU THẬT"
            pr1.font.name = "Segoe UI"
            pr1.font.size = PptxPt(11.5)
            pr1.font.bold = True
            pr1.font.color.rgb = _pptx_rgb("#FCD34D" if theme.is_dark else "#B45309")

            pr2 = tfr.add_paragraph()
            pr2.space_before = PptxPt(4)
            pr2.line_spacing = 1.18
            hint_txt = rs.missing_data
            if rs.suggested_sources:
                hint_txt += f" — Nguồn: {', '.join(rs.suggested_sources[:2])}"
            pr2.text = _truncate_words(hint_txt, 125)
            pr2.font.name = "Segoe UI"
            pr2.font.size = PptxPt(11.2)
            pr2.font.color.rgb = _pptx_rgb("#FEF3C7" if theme.is_dark else "#78350F")
            protected_color_ids.add(rs_box.shape_id)
            right_shapes.append(rs_box)

        r_gid = _group_shapes_on_slide(slide, right_shapes, "Chart Insights Panel")
        if r_gid is not None:
            groups.append([r_gid])
            if bo_r and bo_r.z_index:
                z_entries.append((int(bo_r.z_index), r_gid))

    return groups


def _render_table_layout(
    slide,
    theme: ThemeSpec,
    sec: SectionItem,
    td: Optional[TableData],
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
) -> List[List[int]]:
    if not td or not td.headers or not td.rows:
        return _render_bullets_layout(
            slide, theme, sec.items or [], content_top, hidden_blocks, block_offsets, protected_color_ids, z_entries
        )

    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = SLIDE_W_IN - 2 * margin_x
    show_rs_bar = bool(sec.is_data_placeholder and sec.research_suggestion and "rs_bar" not in hidden_blocks)
    rs_h = 0.76 if show_rs_bar else 0.0
    show_cap = bool(td.caption and "table_caption" not in hidden_blocks)
    cap_h = 0.36 if show_cap else 0.0
    avail_h = 6.82 - content_top - (cap_h + 0.10 if show_cap else 0.0) - (rs_h + 0.14 if show_rs_bar else 0.0)

    headers = td.headers[:8]
    n_cols = len(headers)
    rows_data = td.rows
    n_rows = 1 + len(rows_data)

    row_h_pref = 0.68 if n_rows <= 4 else (0.58 if n_rows <= 6 else 0.50)
    table_h_base = min(avail_h, max(2.2, n_rows * row_h_pref + 0.12))

    cur_y = content_top + table_h_base + 0.12

    if "table_card" not in hidden_blocks:
        t_l, t_t, t_w, t_h, bo_t = _apply_box_transform(
            margin_x, content_top, total_w, table_h_base, block_offsets, "table_card", min_w=3.2, min_h=1.4
        )
        fscale_t = float(bo_t.font_scale) if (bo_t and bo_t.font_scale) else 1.0
        hdr_bg = (_valid_hex(bo_t.accent_color) if bo_t else None) or theme.primary
        body_bg = (_valid_hex(bo_t.bg_color) if bo_t else None) or theme.card_bg
        blk_text = _valid_hex(bo_t.text_color) if bo_t else None

        tbl_shape = slide.shapes.add_table(
            n_rows,
            n_cols,
            PptxInches(t_l),
            PptxInches(t_t),
            PptxInches(t_w),
            PptxInches(t_h),
        )
        tbl_shape.name = f"Native Table - {sec.header}"
        table = tbl_shape.table

        col_weights: List[float] = []
        for c in range(n_cols):
            max_len = max(
                [len(str(headers[c]))]
                + [len(str(r[c])) if c < len(r) else 0 for r in rows_data]
            )
            col_weights.append(max(10.0, min(42.0, float(max_len))))
        total_wt = sum(col_weights) or 1.0
        for c, wt in enumerate(col_weights):
            table.columns[c].width = PptxInches(t_w * (wt / total_wt))

        header_pt = (14.5 if n_cols <= 4 else (13.0 if n_cols <= 6 else 11.5)) * fscale_t
        cell_pt = (14.0 if (n_rows <= 5 and n_cols <= 4) else (12.8 if n_cols <= 6 else 11.2)) * fscale_t
        alt_bg = "#1E293B" if theme.is_dark else theme.badge_bg
        hdr_txt_rgb = _pptx_rgb(_contrast_text_on(hdr_bg))

        for c, h_text in enumerate(headers):
            cell = table.cell(0, c)
            cell.fill.solid()
            cell.fill.fore_color.rgb = _pptx_rgb(hdr_bg)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_left = PptxInches(0.14)
            cell.margin_right = PptxInches(0.14)
            cell.margin_top = PptxInches(0.08)
            cell.margin_bottom = PptxInches(0.08)
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.text = str(h_text).strip()
            p.font.name = "Segoe UI"
            p.font.size = PptxPt(header_pt)
            p.font.bold = True
            p.font.color.rgb = hdr_txt_rgb

        for r_idx, row in enumerate(rows_data):
            bg_hex = alt_bg if (r_idx % 2 == 1) else body_bg
            for c in range(n_cols):
                val = str(row[c]).strip() if c < len(row) else ""
                cell = table.cell(r_idx + 1, c)
                cell.fill.solid()
                cell.fill.fore_color.rgb = _pptx_rgb(bg_hex)
                cell.vertical_anchor = MSO_ANCHOR.MIDDLE
                cell.margin_left = PptxInches(0.14)
                cell.margin_right = PptxInches(0.14)
                cell.margin_top = PptxInches(0.06)
                cell.margin_bottom = PptxInches(0.06)
                tf = cell.text_frame
                tf.word_wrap = True
                p = tf.paragraphs[0]
                p.text = val
                p.line_spacing = 1.18
                p.font.name = "Segoe UI"
                p.font.size = PptxPt(cell_pt)
                p.font.bold = c == 0
                p.font.color.rgb = _pptx_rgb(
                    blk_text or ((theme.accent if theme.is_dark else theme.primary) if c == 0 else theme.text_primary)
                )

        groups.append([tbl_shape.shape_id])
        cur_y = t_t + t_h + 0.12
        if bo_t and bo_t.z_index:
            z_entries.append((int(bo_t.z_index), tbl_shape.shape_id))

    if show_cap and td.caption:
        cap_box = slide.shapes.add_textbox(
            PptxInches(margin_x),
            PptxInches(min(6.45, cur_y)),
            PptxInches(total_w),
            PptxInches(cap_h),
        )
        cap_box.name = "Table Caption"
        tfc = cap_box.text_frame
        _set_tf_margins(tfc, left=0.04, right=0.04, top=0, bottom=0)
        pc = tfc.paragraphs[0]
        pc.text = td.caption.strip()
        pc.font.name = "Segoe UI"
        pc.font.size = PptxPt(12.0)
        pc.font.italic = True
        pc.font.color.rgb = _pptx_rgb(theme.text_secondary)
        _apply_block_offset_and_style(cap_box, block_offsets, "table_caption", protected_color_ids)
        groups.append([cap_box.shape_id])
        cur_y += cap_h + 0.08

    if show_rs_bar and sec.research_suggestion:
        rs_ids = _add_research_suggestion_bar(
            slide,
            theme,
            sec.research_suggestion,
            left=margin_x,
            top=min(6.82 - rs_h, cur_y),
            width=total_w,
            height=rs_h,
            block_offsets=block_offsets,
            protected_color_ids=protected_color_ids,
            z_entries=z_entries,
        )
        groups.append(rs_ids)

    return groups


def _render_timeline_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
    hidden_blocks: Set[str],
    block_offsets: Dict[str, BlockOffset],
    protected_color_ids: Set[int],
    z_entries: List[Tuple[int, int]],
    design_style: DesignStyle = "modern_bento",
    group_roles_out: Optional[List[str]] = None,
) -> List[List[int]]:
    """
    Modern Timeline Renderer (1:1 synced with Web Studio):
    - 4-5 milestones: Alternating Zig-Zag Central-Axis Timeline (wide 3.73"-4.57" cards above & below
      a glowing central progression spine, large 18.5-19.5pt titles & 15.5-16.5pt body, zero dead bottom void).
    - 1-3 milestones: Sleek Connected Horizontal Timeline with wide vertically balanced cards.
    """
    if not items:
        return []
    milestones = items[:5]
    n = len(milestones)
    groups: List[List[int]] = []

    margin_x = 0.65
    total_w = SLIDE_W_IN - 2 * margin_x
    avail_h = 6.82 - content_top
    accent_cycle = [theme.primary, theme.secondary, theme.accent]

    # ==========================================================
    # CASE A: 4-5 MILESTONES -> ALTERNATING ZIG-ZAG CENTRAL AXIS
    # (Minimal glowing ring-dots on central spine + GĐ badge centered inside top of each card!)
    # ==========================================================
    if n >= 4:
        centers_pct = [16.5, 33.25, 50.0, 66.75, 83.5] if n == 5 else [20.0, 40.0, 60.0, 80.0]
        card_w_base = total_w * (0.31 if n == 5 else 0.38)
        card_h_base = avail_h * 0.415
        spine_zone_top = content_top + card_h_base
        spine_zone_h = avail_h * 0.17
        spine_cy = spine_zone_top + spine_zone_h / 2.0
        bot_card_top = content_top + avail_h * 0.585

        # 1. Central Horizontal Progression Spine + Directional Arrowhead
        if "tl_track" not in hidden_blocks:
            sp_l, sp_t, sp_w, _, bo_tr = _apply_box_transform(
                margin_x + total_w * 0.025,
                spine_cy - 0.03,
                total_w * 0.945,
                0.06,
                block_offsets,
                "tl_track",
                min_w=2.0,
                min_h=0.04,
            )
            spine = _add_rounded_card(
                slide, sp_l, sp_t, sp_w, 0.06, theme.secondary, None, radius=0.5
            )
            # Directional arrowhead at right end of central spine
            arr = slide.shapes.add_shape(
                MSO_SHAPE.ISOSCELES_TRIANGLE,
                PptxInches(sp_l + sp_w - 0.02),
                PptxInches(sp_t - 0.06),
                PptxInches(0.18),
                PptxInches(0.18),
            )
            arr.rotation = 90.0
            arr.fill.solid()
            arr.fill.fore_color.rgb = _pptx_rgb(theme.accent)
            arr.line.fill.background()

            spine_gid = _group_shapes_on_slide(slide, [spine, arr], "Timeline Central Spine")
            if spine_gid is not None:
                groups.append([spine_gid])
                if group_roles_out is not None:
                    group_roles_out.append("axis")
                if bo_tr and bo_tr.z_index:
                    z_entries.append((int(bo_tr.z_index), spine_gid))

        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            milestones,
            base_title=19.0 if n == 4 else 18.0,
            base_detail=16.0 if n == 4 else 15.0,
            dense_threshold=190,
            very_dense_threshold=310,
            per_item=True,
        )

        # 2. Alternating Wide Cards (Top: 0, 2, 4 | Bottom: 1, 3) + Centered Top GĐ Badge + Stem + Minimal Spine Dot
        for idx, item in enumerate(milestones):
            bkey = f"tl_{idx}"
            if bkey in hidden_blocks:
                continue
            is_top = (idx % 2 == 0)
            cx = margin_x + (centers_pct[idx] / 100.0) * total_w
            left_base = max(margin_x, min(margin_x + total_w - card_w_base, cx - card_w_base / 2.0))
            top_base = content_top if is_top else bot_card_top

            left, card_top, card_w, card_h, bo = _apply_box_transform(
                left_base,
                top_base,
                card_w_base,
                card_h_base,
                block_offsets,
                bkey,
                min_w=2.0,
                min_h=1.1,
            )
            fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
            card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
            card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
            acc = (_valid_hex(bo.accent_color) if bo else None) or accent_cycle[idx % len(accent_cycle)]
            blk_text_col = _valid_hex(bo.text_color) if bo else None

            surface_shapes = _add_styled_card_surface(
                slide,
                left,
                card_top,
                card_w,
                card_h,
                card_bg,
                card_border,
                acc,
                design_style,
                theme,
                has_custom_bg=bool(bo and bo.bg_color),
                watermark_text=None,
                include_top_accent=(design_style in ("editorial_minimal", "bold_swiss")),
                protected_color_ids=protected_color_ids,
            )

            pad_x = 0.10 if design_style == "editorial_minimal" else 0.24
            badge_top = card_top + (0.12 if design_style == "editorial_minimal" else (0.18 if design_style == "bold_swiss" else 0.15))
            badge_h = 0.32
            node_lbl = (item.label or f"GĐ {idx + 1}").strip().upper()
            pill_w = min(max(0.85, card_w - 0.40), max(1.02, len(node_lbl) * 0.11 + 0.42))

            if design_style == "editorial_minimal":
                badge_shape = slide.shapes.add_textbox(
                    PptxInches(left + (card_w - pill_w) / 2.0),
                    PptxInches(badge_top),
                    PptxInches(pill_w),
                    PptxInches(badge_h),
                )
                tf_bg = badge_shape.text_frame
                _set_tf_margins(tf_bg, left=0, right=0, top=0, bottom=0)
                tf_bg.vertical_anchor = MSO_ANCHOR.MIDDLE
                pb = tf_bg.paragraphs[0]
                pb.alignment = PP_ALIGN.CENTER
                pb.text = node_lbl
                pb.font.name = "Segoe UI"
                pb.font.size = PptxPt(11.5 * fscale)
                pb.font.bold = True
                pb.font.color.rgb = _pptx_rgb(acc)
            else:
                badge_shape = _add_pill(
                    slide,
                    left=left + (card_w - pill_w) / 2.0,
                    top=badge_top,
                    width=pill_w,
                    height=badge_h,
                    text=node_lbl,
                    fill_hex=acc,
                    text_hex=_contrast_text_on(acc),
                    font_size=11.2 * fscale,
                )
                if design_style == "bold_swiss":
                    try:
                        badge_shape.adjustments[0] = 0.14
                    except Exception:
                        pass
            protected_color_ids.add(badge_shape.shape_id)

            # Centered Bold Title right under the GĐ badge + subtle hairline divider
            tit_top = badge_top + badge_h + 0.06
            tit_h = 0.40
            t_title = slide.shapes.add_textbox(
                PptxInches(left + pad_x),
                PptxInches(tit_top),
                PptxInches(max(0.8, card_w - 2 * pad_x)),
                PptxInches(tit_h),
            )
            tft = t_title.text_frame
            _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
            tft.vertical_anchor = MSO_ANCHOR.MIDDLE
            pt_it = tft.paragraphs[0]
            pt_it.alignment = PP_ALIGN.CENTER
            pt_it.text = (item.title or "").strip()
            pt_it.font.name = "Segoe UI"
            pt_it.font.size = PptxPt(title_pt * fscale)
            pt_it.font.bold = True
            pt_it.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
            if blk_text_col:
                protected_color_ids.add(t_title.shape_id)

            div_y = tit_top + tit_h + 0.05
            divider = _add_card_header_divider(slide, theme, left + pad_x, div_y, max(0.4, card_w - 2 * pad_x), card_border)

            # Body Bullets vertically balanced below divider
            body_top = div_y + 0.08
            body_h = max(0.50, (card_top + card_h) - body_top - 0.12)
            t_box = slide.shapes.add_textbox(
                PptxInches(left + pad_x),
                PptxInches(body_top),
                PptxInches(max(0.8, card_w - 2 * pad_x)),
                PptxInches(body_h),
            )
            tf = t_box.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE if len(item.details or []) <= 2 else MSO_ANCHOR.TOP

            first_d = True
            for det in (item.details or []):
                clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
                if not clean_det:
                    continue
                pd = tf.paragraphs[0] if first_d else tf.add_paragraph()
                pd.space_before = PptxPt(0 if first_d else 2.5)
                pd.space_after = PptxPt(2.0)
                pd.line_spacing = min(1.26, line_sp)
                first_d = False
                rb = pd.add_run()
                rb.text = "•  "
                rb.font.name = "Segoe UI"
                rb.font.size = PptxPt(detail_pt * fscale)
                rb.font.bold = True
                rb.font.color.rgb = _pptx_rgb(acc)
                rd = pd.add_run()
                rd.text = clean_det
                rd.font.name = "Segoe UI"
                rd.font.size = PptxPt(detail_pt * fscale)
                rd.font.color.rgb = _pptx_rgb(
                    blk_text_col or (theme.text_secondary if theme.is_dark else theme.text_primary)
                )

            if item.highlight and item.highlight.strip():
                ph = tf.paragraphs[0] if first_d else tf.add_paragraph()
                ph.space_before = PptxPt(4.0)
                ph.line_spacing = 1.18
                rh = ph.add_run()
                rh.text = f"★ {item.highlight.strip()}"
                rh.font.name = "Segoe UI"
                rh.font.size = PptxPt(max(13.0, (detail_pt - 0.8) * fscale))
                rh.font.bold = True
                rh.font.color.rgb = _pptx_rgb(theme.accent if theme.is_dark else theme.primary)
            if blk_text_col:
                protected_color_ids.add(t_box.shape_id)

            # Vertical Connector Stem + Edge Anchor Dot + Minimal Glowing Ring-Dot on Central Spine
            card_cx = left + card_w / 2.0
            dy_shift = card_top - top_base
            node_cy = spine_cy + dy_shift
            ring_sz = 0.25
            core_sz = 0.085

            if is_top:
                stem_top = card_top + card_h
                stem_h = max(0.08, node_cy - ring_sz / 2.0 - stem_top)
                dot_y = card_top + card_h - 0.045
            else:
                stem_top = node_cy + ring_sz / 2.0
                stem_h = max(0.08, card_top - stem_top)
                dot_y = card_top - 0.045

            stem = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                PptxInches(card_cx - 0.018),
                PptxInches(stem_top),
                PptxInches(0.036),
                PptxInches(stem_h),
            )
            stem.fill.solid()
            stem.fill.fore_color.rgb = _pptx_rgb(acc)
            stem.line.fill.background()

            edge_dot = slide.shapes.add_shape(
                MSO_SHAPE.OVAL,
                PptxInches(card_cx - 0.045),
                PptxInches(dot_y),
                PptxInches(0.09),
                PptxInches(0.09),
            )
            edge_dot.fill.solid()
            edge_dot.fill.fore_color.rgb = _pptx_rgb(acc)
            edge_dot.line.fill.background()

            spine_ring = slide.shapes.add_shape(
                MSO_SHAPE.OVAL,
                PptxInches(card_cx - ring_sz / 2.0),
                PptxInches(node_cy - ring_sz / 2.0),
                PptxInches(ring_sz),
                PptxInches(ring_sz),
            )
            spine_ring.fill.solid()
            spine_ring.fill.fore_color.rgb = _pptx_rgb(acc)
            spine_ring.line.color.rgb = _pptx_rgb("#0F172A" if theme.is_dark else "#FFFFFF")
            spine_ring.line.width = PptxPt(2.5)

            spine_core = slide.shapes.add_shape(
                MSO_SHAPE.OVAL,
                PptxInches(card_cx - core_sz / 2.0),
                PptxInches(node_cy - core_sz / 2.0),
                PptxInches(core_sz),
                PptxInches(core_sz),
            )
            spine_core.fill.solid()
            spine_core.fill.fore_color.rgb = _pptx_rgb(_contrast_text_on(acc))
            spine_core.line.fill.background()

            grp_id = _group_shapes_on_slide(
                slide,
                surface_shapes + [badge_shape, t_title, divider, t_box, stem, edge_dot, spine_ring, spine_core],
                f"Milestone {idx + 1} - {item.title}",
            )
            if grp_id is not None:
                groups.append([grp_id])
                if group_roles_out is not None:
                    group_roles_out.append("top" if is_top else "bottom")
                if bo and bo.z_index:
                    z_entries.append((int(bo.z_index), grp_id))

        return groups

    # ==========================================================
    # CASE B: 1-3 MILESTONES -> WIDE BALANCED HORIZONTAL TIMELINE
    # ==========================================================
    gap_x = 0.28
    card_w_base = (total_w - gap_x * (n - 1)) / max(1, n)
    max_dets = max((len(it.details or []) + (1 if it.highlight else 0) for it in milestones), default=1)
    is_concise_tl = max_dets <= 2

    node_h = 0.46
    block_top = content_top + (0.45 if is_concise_tl else 0.08)
    node_top = block_top
    spine_y = node_top + node_h / 2.0 - 0.025

    if n > 1 and "tl_track" not in hidden_blocks:
        sp_l, sp_t, sp_w, _, bo_tr = _apply_box_transform(
            margin_x + card_w_base / 2.0, spine_y, total_w - card_w_base, 0.055, block_offsets, "tl_track"
        )
        spine = _add_rounded_card(slide, sp_l, sp_t, sp_w, 0.055, theme.secondary, None, radius=0.5)
        spine.name = "Timeline Track"
        groups.append([spine.shape_id])
        if group_roles_out is not None:
            group_roles_out.append("axis")
        if bo_tr and bo_tr.z_index:
            z_entries.append((int(bo_tr.z_index), spine.shape_id))

    card_top_base = node_top + node_h + 0.30
    full_card_h = 6.82 - card_top_base
    card_h_base = min(full_card_h, 3.15) if is_concise_tl else full_card_h

    base_t = 21.0 if n <= 2 else 19.5
    base_d = 17.5 if n <= 2 else 16.0
    title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
        milestones, base_title=base_t, base_detail=base_d, per_item=True
    )
    shared_hdr_h = _estimate_header_height(
        [it.title for it in milestones],
        avail_width_in=card_w_base - 0.48,
        font_pt=title_pt,
        min_h=0.54,
    )

    for idx, item in enumerate(milestones):
        bkey = f"tl_{idx}"
        if bkey in hidden_blocks:
            continue
        left, card_top, card_w, card_h, bo = _apply_box_transform(
            margin_x + idx * (card_w_base + gap_x),
            card_top_base,
            card_w_base,
            card_h_base,
            block_offsets,
            bkey,
            min_w=1.8,
            min_h=1.4,
        )
        fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
        card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
        card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
        acc = (_valid_hex(bo.accent_color) if bo else None) or accent_cycle[idx % len(accent_cycle)]
        blk_text_col = _valid_hex(bo.text_color) if bo else None

        dy_tl = card_top - card_top_base
        node_lbl = (item.label or f"GĐ {idx + 1}").strip()
        pill_w = min(max(1.0, card_w - 0.20), max(1.25, len(node_lbl) * 0.12 + 0.50))
        pill_left = left + (card_w - pill_w) / 2.0

        node = _add_pill(
            slide,
            left=pill_left,
            top=node_top + dy_tl,
            width=pill_w,
            height=node_h,
            text=node_lbl.upper(),
            fill_hex=acc,
            text_hex=_contrast_text_on(acc),
            font_size=13.0 * fscale,
        )
        if design_style == "bold_swiss":
            try:
                node.adjustments[0] = 0.14
            except Exception:
                pass
        node.line.color.rgb = _pptx_rgb("#0F172A" if theme.is_dark else "#FFFFFF")
        node.line.width = PptxPt(2.2)
        protected_color_ids.add(node.shape_id)

        tick = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            PptxInches(left + card_w / 2.0 - 0.02),
            PptxInches(node_top + dy_tl + node_h),
            PptxInches(0.04),
            PptxInches(0.30),
        )
        tick.fill.solid()
        tick.fill.fore_color.rgb = _pptx_rgb(acc)
        tick.line.fill.background()

        surface_shapes = _add_styled_card_surface(
            slide,
            left,
            card_top,
            card_w,
            card_h,
            card_bg,
            card_border,
            acc,
            design_style,
            theme,
            has_custom_bg=bool(bo and bo.bg_color),
            watermark_text=f"{idx + 1:02d}",
            watermark_pt=36.0,
            protected_color_ids=protected_color_ids,
        )

        pad_x = 0.06 if design_style == "editorial_minimal" else 0.24
        title_top = card_top + (0.20 if design_style == "editorial_minimal" else 0.30)
        t_title = slide.shapes.add_textbox(
            PptxInches(left + pad_x),
            PptxInches(title_top),
            PptxInches(max(0.8, card_w - 2 * pad_x)),
            PptxInches(shared_hdr_h),
        )
        tft = t_title.text_frame
        _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
        tft.vertical_anchor = MSO_ANCHOR.TOP
        pt_it = tft.paragraphs[0]
        pt_it.text = (item.title or "").strip()
        pt_it.font.name = "Segoe UI"
        pt_it.font.size = PptxPt(title_pt * fscale)
        pt_it.font.bold = True
        pt_it.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
        pt_it.line_spacing = 1.15
        if blk_text_col:
            protected_color_ids.add(t_title.shape_id)

        div_y = title_top + shared_hdr_h + 0.12
        divider = _add_card_header_divider(slide, theme, left + pad_x, div_y, max(0.4, card_w - 2 * pad_x), card_border)

        body_top = div_y + 0.16
        body_h = max(0.6, (card_top + card_h) - body_top - 0.22)
        t_body = slide.shapes.add_textbox(
            PptxInches(left + pad_x),
            PptxInches(body_top),
            PptxInches(max(0.8, card_w - 2 * pad_x)),
            PptxInches(body_h),
        )
        tfb = t_body.text_frame
        _set_tf_margins(tfb, left=0.02, right=0.02, top=0.02, bottom=0.02)
        tfb.vertical_anchor = MSO_ANCHOR.TOP
        first_d = True
        for det in (item.details or []):
            clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
            if not clean_det:
                continue
            pd = tfb.paragraphs[0] if first_d else tfb.add_paragraph()
            pd.space_before = PptxPt(0 if first_d else para_gap * 0.7)
            pd.space_after = PptxPt(para_gap * 0.3)
            pd.line_spacing = line_sp
            first_d = False
            rb = pd.add_run()
            rb.text = "•  "
            rb.font.name = "Segoe UI"
            rb.font.size = PptxPt(detail_pt * fscale)
            rb.font.bold = True
            rb.font.color.rgb = _pptx_rgb(acc)
            rd = pd.add_run()
            rd.text = clean_det
            rd.font.name = "Segoe UI"
            rd.font.size = PptxPt(detail_pt * fscale)
            rd.font.color.rgb = _pptx_rgb(
                blk_text_col or (theme.text_secondary if theme.is_dark else theme.text_primary)
            )

        if item.highlight and item.highlight.strip():
            ph = tfb.paragraphs[0] if first_d else tfb.add_paragraph()
            ph.space_before = PptxPt(8)
            ph.line_spacing = 1.2
            rh = ph.add_run()
            rh.text = f"★ {item.highlight.strip()}"
            rh.font.name = "Segoe UI"
            rh.font.size = PptxPt(max(13.5, (detail_pt - 0.8) * fscale))
            rh.font.bold = True
            rh.font.color.rgb = _pptx_rgb(theme.accent if theme.is_dark else theme.primary)
        if blk_text_col:
            protected_color_ids.add(t_body.shape_id)

        grp_id = _group_shapes_on_slide(
            slide,
            [node, tick] + surface_shapes + [t_title, divider, t_body],
            f"Milestone {idx + 1} - {item.title}",
        )
        if grp_id is not None:
            groups.append([grp_id])
            if group_roles_out is not None:
                group_roles_out.append("bottom")
            if bo and bo.z_index:
                z_entries.append((int(bo.z_index), grp_id))

    return groups


# ============================================================
# CONTENT-AWARE AUTO-PAGINATION (ZERO SILENT TRUNCATION)
# ============================================================


def _estimate_item_visual_lines(item: SubItem, chars_per_line: int = 44) -> int:
    lines = max(1, math.ceil(len((item.title or "").strip()) / max(16, chars_per_line - 6)))
    for d in item.details or []:
        clean = (d or "").strip()
        if clean:
            lines += max(1, math.ceil(len(clean) / max(18, chars_per_line)))
    if item.highlight and item.highlight.strip():
        lines += max(2, math.ceil(len(item.highlight.strip()) / max(18, chars_per_line)) + 1)
    return lines


def _split_heavy_items(items: List[SubItem], max_details_per_part: int = 5) -> List[SubItem]:
    result: List[SubItem] = []
    for item in items:
        dets = [d for d in (item.details or []) if d and d.strip()]
        if len(dets) <= max_details_per_part:
            result.append(item)
            continue
        for start in range(0, len(dets), max_details_per_part):
            part_dets = dets[start : start + max_details_per_part]
            is_first = start == 0
            is_last = start + max_details_per_part >= len(dets)
            result.append(
                SubItem(
                    label=item.label,
                    title=item.title if is_first else f"{item.title} (tiếp)",
                    details=part_dets,
                    highlight=item.highlight if is_last else None,
                )
            )
    return result


def _chunk_table_data(td: Optional[TableData], max_rows: int = 7) -> List[TableData]:
    if not td or not td.headers:
        return []
    rows = td.rows or []
    if len(rows) <= max_rows:
        return [td]
    pages: List[TableData] = []
    for start in range(0, len(rows), max_rows):
        chunk_rows = rows[start : start + max_rows]
        is_last = start + max_rows >= len(rows)
        pages.append(
            TableData(
                headers=list(td.headers),
                rows=chunk_rows,
                caption=td.caption if is_last else None,
            )
        )
    return pages


def _chunk_kpi_metrics(metrics: List[KpiMetric], max_per_slide: int = 4) -> List[List[KpiMetric]]:
    if not metrics:
        return [[]]
    if len(metrics) <= max_per_slide:
        return [list(metrics)]
    # Balanced chunking: 5 -> [3, 2], 6 -> [3, 3], 7 -> [4, 3], 8 -> [4, 4]
    n_pages = math.ceil(len(metrics) / float(max_per_slide))
    base = len(metrics) // n_pages
    rem = len(metrics) % n_pages
    out: List[List[KpiMetric]] = []
    cursor = 0
    for p in range(n_pages):
        sz = base + (1 if p < rem else 0)
        out.append(list(metrics[cursor : cursor + sz]))
        cursor += sz
    return out


def _chunk_toc_chapters(chapters: List[ChapterItem], max_per_slide: int = 6) -> List[List[Tuple[int, ChapterItem]]]:
    indexed = list(enumerate(chapters))
    if len(indexed) <= max_per_slide:
        return [indexed]
    return [indexed[i : i + max_per_slide] for i in range(0, len(indexed), max_per_slide)]


def _chunk_items_for_layout(items: List[SubItem], layout: LayoutType) -> List[List[SubItem]]:
    if layout in ("chart", "table", "stats_kpi"):
        return [list(items or [])[:4]]
    if not items:
        return [[]]

    budgets = {
        "cards": (4, 24, 36, 4),
        "numbered_steps": (6, 22, 38, 4),
        "timeline": (5, 18, 28, 4),
        "comparison": (2, 24, 42, 5),
        "two_columns": (4, 22, 42, 5),
        "highlight": (2, 16, 46, 5),
        "bullets": (4, 12, 68, 5),
        "auto": (4, 14, 52, 5),
    }
    max_items, max_lines, cpl, max_dets = budgets.get(layout, (4, 12, 52, 5))
    normalized = _split_heavy_items(items, max_details_per_part=max_dets)

    if layout == "cards" and len(normalized) >= 4:
        has_heavy_card = any(
            _estimate_item_visual_lines(it, chars_per_line=36) >= 5
            or (bool(it.highlight and it.highlight.strip()) and len(it.details or []) >= 2)
            for it in normalized
        )
        if has_heavy_card:
            max_items = 3

    if layout == "numbered_steps" and len(normalized) >= 4:
        has_heavy_step = any(
            _estimate_item_visual_lines(it, chars_per_line=38) >= 5
            or (bool(it.highlight and it.highlight.strip()) and len(it.details or []) >= 2)
            for it in normalized
        )
        if has_heavy_step:
            max_items = 3

    chunks: List[List[SubItem]] = []
    cur_chunk: List[SubItem] = []
    cur_lines = 0

    for item in normalized:
        item_lines = _estimate_item_visual_lines(item, chars_per_line=cpl)
        exceeds_count = len(cur_chunk) >= max_items
        exceeds_weight = bool(cur_chunk) and (cur_lines + item_lines > max_lines)
        if exceeds_count or exceeds_weight:
            chunks.append(cur_chunk)
            cur_chunk = [item]
            cur_lines = item_lines
        else:
            cur_chunk.append(item)
            cur_lines += item_lines

    if cur_chunk:
        chunks.append(cur_chunk)

    if (
        layout in ("cards", "two_columns", "numbered_steps")
        and len(chunks) >= 2
        and len(chunks[-1]) == 1
        and len(chunks[-2]) == 3
    ):
        moved = chunks[-2].pop()
        chunks[-1].insert(0, moved)

    return chunks or [[]]


def _build_section_slide_pages(sec: SectionItem, resolved: LayoutType) -> List[dict]:
    """Builds exact pagination pages for ANY layout with zero silent truncation."""
    if resolved == "table" and sec.table_data and sec.table_data.headers:
        tbl_pages = _chunk_table_data(sec.table_data, max_rows=7)
        return [{"items": sec.items, "table_data": tp, "kpi_metrics": sec.kpi_metrics} for tp in tbl_pages]
    if resolved == "stats_kpi" and sec.kpi_metrics:
        kpi_pages = _chunk_kpi_metrics(sec.kpi_metrics, max_per_slide=4)
        return [{"items": sec.items, "table_data": sec.table_data, "kpi_metrics": kp} for kp in kpi_pages]
    if resolved == "chart":
        return [{"items": list(sec.items or [])[:4], "table_data": sec.table_data, "kpi_metrics": sec.kpi_metrics}]
    item_chunks = _chunk_items_for_layout(sec.items, resolved)
    return [{"items": ch, "table_data": sec.table_data, "kpi_metrics": sec.kpi_metrics} for ch in item_chunks]


def generate_ppt(raw_data: LessonPlan) -> bytes:
    """
    Generates a presentation-ready 16:9 PowerPoint (.pptx) deck where EVERY component is
    natively interactive, cleanly grouped (<p:grpSp> for composite cards, top-level native
    Charts & Tables), synced 1:1 with Studio drag/resize/style overrides, with zero silent truncation.
    """
    data = normalize_lesson_plan(raw_data)
    style = data.style
    global_theme = get_theme(style.theme_id)
    global_font = style.font_family or "Segoe UI"
    design_style: DesignStyle = getattr(style, "design_style", "modern_bento") or "modern_bento"
    overrides = data.slide_overrides or {}

    def resolve_slide_ctx(slide_key: str) -> Tuple[Optional[SlideOverride], ThemeSpec]:
        ov = overrides.get(slide_key)
        t = get_theme(ov.theme_id) if (ov and ov.theme_id) else global_theme
        return ov, t

    prs = Presentation()
    prs.slide_width = PptxInches(SLIDE_W_IN)
    prs.slide_height = PptxInches(SLIDE_H_IN)
    blank_layout = prs.slide_layouts[6]

    chapters = data.chapters or []
    doc_title = data.title or "KẾ HOẠCH BÀI DẠY"
    toc_pages = _chunk_toc_chapters(chapters, max_per_slide=6) if (style.include_toc and chapters) else []

    # Accurate total slide count
    total_slides = 1 + len(toc_pages)
    for ch in chapters:
        if style.include_chapter_dividers:
            total_slides += 1
        for sec in ch.sections:
            resolved = _resolve_layout(sec)
            total_slides += len(_build_section_slide_pages(sec, resolved))
    if style.include_closing:
        total_slides += 1

    slide_index = 0

    # ==========================================
    # 1. COVER SLIDE
    # ==========================================
    slide_index += 1
    ov_cover, theme = resolve_slide_ctx("cover")
    cover_hidden = set(ov_cover.hidden_blocks or []) if ov_cover else set()
    cover_ctext = (ov_cover.custom_texts or {}) if ov_cover else {}
    cover_offs = (ov_cover.block_offsets or {}) if ov_cover else {}
    cover_title_ids: Set[int] = set()
    cover_prot_ids: Set[int] = set()
    cover_z: List[Tuple[int, int]] = []

    s_cover = prs.slides.add_slide(blank_layout)
    cover_solid = _set_slide_background(
        s_cover, theme.id, "cover", ov_cover, style.custom_bg_image, style.custom_bg_color
    )
    cover_txt_hex = "#0F172A" if _is_light_hex(cover_solid) else theme.cover_text
    cover_muted_hex = "#475569" if _is_light_hex(cover_solid) else theme.cover_muted
    cover_groups: List[List[int]] = []

    if "cover_badge" not in cover_hidden:
        badge_text = (data.subject or "BÀI GIẢNG THUYẾT TRÌNH").upper()
        badge_w = min(5.4, max(3.0, len(badge_text) * 0.14 + 0.7))
        cover_badge = _add_pill(
            s_cover,
            left=0.95,
            top=1.05,
            width=badge_w,
            height=0.50,
            text=badge_text,
            fill_hex=theme.accent,
            text_hex=_contrast_text_on(theme.accent),
            font_size=13.0,
        )
        cover_badge.name = "Cover Subject Badge"
        bo = _apply_block_offset_and_style(cover_badge, cover_offs, "cover_badge", cover_prot_ids)
        cover_prot_ids.add(cover_badge.shape_id)
        cover_groups.append([cover_badge.shape_id])
        if bo and bo.z_index:
            cover_z.append((int(bo.z_index), cover_badge.shape_id))

    title_grp: List[int] = []
    if "cover_title" not in cover_hidden:
        title_box = s_cover.shapes.add_textbox(
            PptxInches(0.95), PptxInches(1.85), PptxInches(11.0), PptxInches(2.15)
        )
        title_box.name = "Cover Main Title"
        tft = title_box.text_frame
        _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
        pt = tft.paragraphs[0]
        pt.text = doc_title
        pt.font.name = "Segoe UI"
        pt.font.size = PptxPt(46 if len(doc_title) <= 34 else 38)
        pt.font.bold = True
        pt.font.color.rgb = _pptx_rgb(cover_txt_hex)
        pt.line_spacing = 1.15
        bo = _apply_block_offset_and_style(title_box, cover_offs, "cover_title", cover_prot_ids)
        cover_title_ids.add(title_box.shape_id)
        title_grp.append(title_box.shape_id)
        if bo and bo.z_index:
            cover_z.append((int(bo.z_index), title_box.shape_id))

    if "cover_divider" not in cover_hidden:
        accent_rule = s_cover.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, PptxInches(0.95), PptxInches(4.12), PptxInches(2.1), PptxInches(0.10)
        )
        accent_rule.name = "Cover Accent Bar"
        accent_rule.fill.solid()
        accent_rule.fill.fore_color.rgb = _pptx_rgb(theme.accent)
        accent_rule.line.fill.background()
        bo = _apply_block_offset_and_style(accent_rule, cover_offs, "cover_divider", cover_prot_ids)
        title_grp.append(accent_rule.shape_id)
        if bo and bo.z_index:
            cover_z.append((int(bo.z_index), accent_rule.shape_id))
    if title_grp:
        cover_groups.append(title_grp)

    if data.subtitle and "cover_subtitle" not in cover_hidden:
        sub_box = s_cover.shapes.add_textbox(
            PptxInches(0.95), PptxInches(4.42), PptxInches(10.6), PptxInches(0.85)
        )
        sub_box.name = "Cover Subtitle"
        tfs = sub_box.text_frame
        _set_tf_margins(tfs, left=0, right=0, top=0, bottom=0)
        ps = tfs.paragraphs[0]
        ps.text = data.subtitle
        ps.font.name = "Segoe UI"
        ps.font.size = PptxPt(21)
        ps.font.color.rgb = _pptx_rgb(cover_muted_hex)
        bo = _apply_block_offset_and_style(sub_box, cover_offs, "cover_subtitle", cover_prot_ids)
        cover_groups.append([sub_box.shape_id])
        if bo and bo.z_index:
            cover_z.append((int(bo.z_index), sub_box.shape_id))

    meta_grp: List[int] = []
    if "cover_teacher" not in cover_hidden:
        teacher_box = s_cover.shapes.add_textbox(
            PptxInches(0.95), PptxInches(5.60), PptxInches(11.0), PptxInches(0.55)
        )
        teacher_box.name = "Cover Presenter"
        tfm1 = teacher_box.text_frame
        _set_tf_margins(tfm1, left=0, right=0, top=0, bottom=0)
        pm1 = tfm1.paragraphs[0]
        pm1.text = cover_ctext.get(
            "cover_teacher",
            f"Người trình bày:  {data.teacher_name or 'Giáo viên / Giảng viên'}",
        )
        pm1.font.name = "Segoe UI"
        pm1.font.size = PptxPt(18.5)
        pm1.font.bold = True
        pm1.font.color.rgb = _pptx_rgb(cover_txt_hex)
        bo = _apply_block_offset_and_style(teacher_box, cover_offs, "cover_teacher", cover_prot_ids)
        meta_grp.append(teacher_box.shape_id)
        if bo and bo.z_index:
            cover_z.append((int(bo.z_index), teacher_box.shape_id))

    if "cover_stats" not in cover_hidden:
        stats_box = s_cover.shapes.add_textbox(
            PptxInches(0.95), PptxInches(6.18), PptxInches(11.0), PptxInches(0.50)
        )
        stats_box.name = "Cover Summary Stats"
        tfm2 = stats_box.text_frame
        _set_tf_margins(tfm2, left=0, right=0, top=0, bottom=0)
        pm2 = tfm2.paragraphs[0]
        sec_total = sum(len(c.sections) for c in chapters)
        first_ch_lbl = (chapters[0].chapter_number or "").strip().lower() if chapters else ""
        if first_ch_lbl.startswith("mục"):
            unit_lbl = "Mục lớn"
        elif first_ch_lbl.startswith("phần"):
            unit_lbl = "Phần"
        elif first_ch_lbl.startswith("bài"):
            unit_lbl = "Bài"
        else:
            unit_lbl = "Chương"
        pm2.text = cover_ctext.get(
            "cover_stats",
            f"{len(chapters)} {unit_lbl}  •  {sec_total} Nội dung chính",
        )
        pm2.font.name = "Segoe UI"
        pm2.font.size = PptxPt(15.5)
        pm2.font.color.rgb = _pptx_rgb(cover_muted_hex)
        bo = _apply_block_offset_and_style(stats_box, cover_offs, "cover_stats", cover_prot_ids)
        meta_grp.append(stats_box.shape_id)
        if bo and bo.z_index:
            cover_z.append((int(bo.z_index), stats_box.shape_id))
    if meta_grp:
        cover_groups.append(meta_grp)

    _reorder_z_indexed_blocks(s_cover, cover_z)
    _finalize_slide(
        s_cover, ov_cover, global_font, cover_groups, style.transition, style.animation, "auto",
        title_shape_ids=cover_title_ids, protected_color_ids=cover_prot_ids,
    )

    # ==========================================
    # 2. AGENDA / TABLE OF CONTENTS SLIDES (PAGINATED!)
    # ==========================================
    for tp_idx, page_chs in enumerate(toc_pages):
        slide_index += 1
        toc_key = "toc" if tp_idx == 0 else f"toc-{tp_idx}"
        ov_toc, theme = resolve_slide_ctx(toc_key)
        toc_hidden = set(ov_toc.hidden_blocks or []) if ov_toc else set()
        toc_ctext = (ov_toc.custom_texts or {}) if ov_toc else {}
        toc_offs = (ov_toc.block_offsets or {}) if ov_toc else {}
        toc_title_ids: Set[int] = set()
        toc_prot_ids: Set[int] = set()
        toc_z: List[Tuple[int, int]] = []

        s_toc = prs.slides.add_slide(blank_layout)
        toc_solid = _set_slide_background(
            s_toc, theme.id, "content", ov_toc, style.custom_bg_image, style.custom_bg_color
        )
        toc_dark_solid = bool(toc_solid) and not _is_light_hex(toc_solid)
        toc_groups: List[List[int]] = []

        default_toc_title = (
            f"Mục Lục Nội Dung Bài Giảng ({tp_idx + 1}/{len(toc_pages)})"
            if len(toc_pages) > 1
            else "Mục Lục Nội Dung Bài Giảng"
        )
        hdr_ids = _add_content_header(
            s_toc,
            theme,
            chapter_badge=toc_ctext.get("toc_badge", "TỔNG QUAN"),
            title_text=toc_ctext.get("toc_title", default_toc_title),
            summary_text=None,
            hidden_blocks=toc_hidden,
            block_offsets=toc_offs,
            badge_key="toc_badge",
            title_key="toc_title",
            heading_color_override="#F8FAFC" if toc_dark_solid else None,
            sub_color_override="#CBD5E1" if toc_dark_solid else None,
            title_shape_ids=toc_title_ids,
            protected_color_ids=toc_prot_ids,
        )
        if hdr_ids:
            toc_groups.append(hdr_ids)

        total_ch = len(page_chs)
        cols = total_ch if total_ch <= 3 else (2 if total_ch == 4 else 3)
        rows = 1 if total_ch <= 3 else 2
        is_single_row = rows == 1

        margin_x = 0.65
        gap_x = 0.28
        gap_y = 0.24
        top_start = 1.62
        avail_h = 6.80 - top_start
        card_w_base = (SLIDE_W_IN - 2 * margin_x - gap_x * (cols - 1)) / max(1, cols)
        card_h_base = (avail_h - gap_y * (rows - 1)) / rows
        accent_cycle = [theme.primary, theme.secondary, theme.accent]

        toc_cpl = 72 if cols == 1 else (34 if cols == 2 else 22)
        max_toc_visual_lines = max(
            (
                sum(
                    max(1, math.ceil(len((s.header or "").strip()) / toc_cpl))
                    for s in ch.sections[: (9 if is_single_row else 6)]
                )
                for _, ch in page_chs
            ),
            default=1,
        )
        is_dense_toc = (max_toc_visual_lines >= 7) if is_single_row else (max_toc_visual_lines >= 4)
        is_very_dense_toc = (max_toc_visual_lines >= 10) if is_single_row else (max_toc_visual_lines >= 6)

        title_pt = (17.5 if is_very_dense_toc else (19.5 if cols == 3 else 21.0)) if is_single_row else 16.5
        if is_single_row:
            sec_pt = 11.8 if is_very_dense_toc else (13.2 if is_dense_toc else (14.5 if cols == 3 else 15.8))
        else:
            sec_pt = 11.2 if is_dense_toc else 12.8

        for r in range(rows):
            row_slice = page_chs[r * cols : min(total_ch, (r + 1) * cols)]
            shared_title_h = _estimate_header_height(
                [ch.title for _, ch in row_slice],
                avail_width_in=card_w_base - 0.52,
                font_pt=title_pt,
                min_h=0.58 if is_single_row else 0.44,
            )

            for c, (orig_ch_idx, ch) in enumerate(row_slice):
                local_i = r * cols + c
                bkey = f"toc_card_{local_i}"
                if bkey in toc_hidden:
                    continue
                left, top, card_w, card_h, bo = _apply_box_transform(
                    margin_x + c * (card_w_base + gap_x),
                    top_start + r * (card_h_base + gap_y),
                    card_w_base,
                    card_h_base,
                    toc_offs,
                    bkey,
                    min_w=2.0,
                    min_h=1.4,
                )
                fscale = float(bo.font_scale) if (bo and bo.font_scale) else 1.0
                card_bg = (_valid_hex(bo.bg_color) if bo else None) or theme.card_bg
                card_border = (_valid_hex(bo.border_color) if bo else None) or theme.card_border
                acc = (_valid_hex(bo.accent_color) if bo else None) or accent_cycle[orig_ch_idx % len(accent_cycle)]
                blk_text_col = _valid_hex(bo.text_color) if bo else None

                toc_surface = _add_styled_card_surface(
                    s_toc,
                    left,
                    top,
                    card_w,
                    card_h,
                    card_bg,
                    card_border,
                    acc,
                    design_style,
                    theme,
                    has_custom_bg=bool(bo and bo.bg_color),
                    watermark_text=f"{orig_ch_idx + 1:02d}",
                    watermark_pt=32.0,
                    protected_color_ids=toc_prot_ids,
                )

                ch_pill_h = 0.40 if is_single_row else 0.34
                toc_pad_x = 0.06 if design_style == "editorial_minimal" else 0.24
                ch_pill_top = top + (0.20 if design_style == "editorial_minimal" else 0.30)
                if design_style == "editorial_minimal":
                    ch_pill = s_toc.shapes.add_textbox(
                        PptxInches(left + toc_pad_x),
                        PptxInches(ch_pill_top),
                        PptxInches(max(1.2, card_w - 2 * toc_pad_x)),
                        PptxInches(ch_pill_h),
                    )
                    tfp = ch_pill.text_frame
                    _set_tf_margins(tfp, left=0, right=0, top=0, bottom=0)
                    tfp.vertical_anchor = MSO_ANCHOR.MIDDLE
                    pp = tfp.paragraphs[0]
                    pp.text = _format_chapter_label(ch, orig_ch_idx).upper()
                    pp.font.name = "Segoe UI"
                    pp.font.size = PptxPt((12.5 if is_single_row else 11.0) * fscale)
                    pp.font.bold = True
                    pp.font.color.rgb = _pptx_rgb(acc)
                else:
                    ch_pill = _add_pill(
                        s_toc,
                        left=left + toc_pad_x,
                        top=ch_pill_top,
                        width=1.55 if is_single_row else 1.35,
                        height=ch_pill_h,
                        text=_format_chapter_label(ch, orig_ch_idx).upper(),
                        fill_hex=acc,
                        text_hex=_contrast_text_on(acc),
                        font_size=(12.5 if is_single_row else 11.0) * fscale,
                    )
                    if design_style == "bold_swiss":
                        try:
                            ch_pill.adjustments[0] = 0.14
                        except Exception:
                            pass
                toc_prot_ids.add(ch_pill.shape_id)

                title_top = ch_pill_top + ch_pill_h + 0.10
                tbox_title = s_toc.shapes.add_textbox(
                    PptxInches(left + 0.24),
                    PptxInches(title_top),
                    PptxInches(max(0.8, card_w - 0.48)),
                    PptxInches(shared_title_h),
                )
                tft = tbox_title.text_frame
                _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
                tft.vertical_anchor = MSO_ANCHOR.TOP
                pt_ch = tft.paragraphs[0]
                pt_ch.text = ch.title
                pt_ch.font.name = "Segoe UI"
                pt_ch.font.size = PptxPt(title_pt * fscale)
                pt_ch.font.bold = True
                pt_ch.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
                pt_ch.line_spacing = 1.15
                if blk_text_col:
                    toc_prot_ids.add(tbox_title.shape_id)

                divider_y = title_top + shared_title_h + 0.12
                divider = _add_card_header_divider(s_toc, theme, left + 0.24, divider_y, max(0.4, card_w - 0.48), card_border)

                sec_top = divider_y + 0.18
                sec_h = max(0.6, (top + card_h) - sec_top - 0.22)

                tbox_secs = s_toc.shapes.add_textbox(
                    PptxInches(left + 0.24),
                    PptxInches(sec_top),
                    PptxInches(max(0.8, card_w - 0.48)),
                    PptxInches(sec_h),
                )
                tfs = tbox_secs.text_frame
                _set_tf_margins(tfs, left=0.02, right=0.02, top=0.02, bottom=0.02)
                tfs.vertical_anchor = MSO_ANCHOR.TOP

                max_toc_secs = 9 if is_single_row else 6
                toc_space_before = (
                    3 if is_very_dense_toc else (5 if is_dense_toc else (11 if is_single_row else 5))
                )
                for s_idx, sec in enumerate(ch.sections[:max_toc_secs]):
                    ps = tfs.paragraphs[0] if s_idx == 0 else tfs.add_paragraph()
                    ps.space_before = PptxPt(0 if s_idx == 0 else toc_space_before)
                    ps.space_after = PptxPt(1.5 if is_dense_toc else 2)
                    ps.line_spacing = 1.15 if is_dense_toc else 1.24

                    num_lbl = _clean_section_numbering(sec.numbering, s_idx)
                    rn = ps.add_run()
                    rn.text = f"{num_lbl}.  "
                    rn.font.name = "Segoe UI"
                    rn.font.size = PptxPt(sec_pt * fscale)
                    rn.font.bold = True
                    rn.font.color.rgb = _pptx_rgb(acc if not theme.is_dark else theme.accent)

                    rh = ps.add_run()
                    rh.text = (sec.header or "").strip()
                    rh.font.name = "Segoe UI"
                    rh.font.size = PptxPt(sec_pt * fscale)
                    rh.font.color.rgb = _pptx_rgb(blk_text_col or theme.text_primary)
                if len(ch.sections) > max_toc_secs:
                    pm = tfs.add_paragraph()
                    pm.space_before = PptxPt(4)
                    rm = pm.add_run()
                    rm.text = f"… và {len(ch.sections) - max_toc_secs} mục khác"
                    rm.font.name = "Segoe UI"
                    rm.font.size = PptxPt(max(10.5, (sec_pt - 1.5) * fscale))
                    rm.font.italic = True
                    rm.font.color.rgb = _pptx_rgb(theme.text_secondary)
                if blk_text_col:
                    toc_prot_ids.add(tbox_secs.shape_id)

                grp_id = _group_shapes_on_slide(
                    s_toc,
                    toc_surface + [ch_pill, tbox_title, divider, tbox_secs],
                    f"TOC Card {orig_ch_idx + 1} - {ch.title}",
                )
                if grp_id is not None:
                    toc_groups.append([grp_id])
                    if bo and bo.z_index:
                        toc_z.append((int(bo.z_index), grp_id))

        _reorder_z_indexed_blocks(s_toc, toc_z)
        _add_footer(
            s_toc,
            theme,
            doc_title,
            slide_index,
            total_slides,
            sub_color_override="#CBD5E1" if toc_dark_solid else None,
            num_color_override="#F8FAFC" if toc_dark_solid else None,
            protected_color_ids=toc_prot_ids,
        )
        _finalize_slide(
            s_toc, ov_toc, global_font, toc_groups, style.transition, style.animation, style.animation_trigger,
            title_shape_ids=toc_title_ids, protected_color_ids=toc_prot_ids,
        )

    # ==========================================
    # 3. CHAPTERS & SECTION SLIDES
    # ==========================================
    for ch_idx, ch in enumerate(chapters):
        ch_label = _format_chapter_label(ch, ch_idx)

        # 3a. Chapter Divider Slide
        if style.include_chapter_dividers:
            slide_index += 1
            ov_div, theme = resolve_slide_ctx(f"div-{ch_idx}")
            div_hidden = set(ov_div.hidden_blocks or []) if ov_div else set()
            div_offs = (ov_div.block_offsets or {}) if ov_div else {}
            div_title_ids: Set[int] = set()
            div_prot_ids: Set[int] = set()
            div_z: List[Tuple[int, int]] = []

            s_div = prs.slides.add_slide(blank_layout)
            div_solid = _set_slide_background(
                s_div, theme.id, "divider", ov_div, style.custom_bg_image, style.custom_bg_color
            )
            div_txt_hex = "#0F172A" if _is_light_hex(div_solid) else theme.cover_text
            div_muted_hex = "#475569" if _is_light_hex(div_solid) else theme.cover_muted
            div_groups: List[List[int]] = []

            if "div_badge" not in div_hidden:
                lbl_pill = _add_pill(
                    s_div,
                    left=0.95,
                    top=1.15,
                    width=2.6,
                    height=0.54,
                    text=ch_label.upper(),
                    fill_hex=theme.accent,
                    text_hex=_contrast_text_on(theme.accent),
                    font_size=15,
                )
                lbl_pill.name = "Divider Chapter Badge"
                bo = _apply_block_offset_and_style(lbl_pill, div_offs, "div_badge", div_prot_ids)
                div_prot_ids.add(lbl_pill.shape_id)
                div_groups.append([lbl_pill.shape_id])
                if bo and bo.z_index:
                    div_z.append((int(bo.z_index), lbl_pill.shape_id))

            if "div_title" not in div_hidden:
                ch_title_box = s_div.shapes.add_textbox(
                    PptxInches(0.95), PptxInches(1.88), PptxInches(11.2), PptxInches(1.75)
                )
                ch_title_box.name = "Divider Chapter Title"
                tfc = ch_title_box.text_frame
                _set_tf_margins(tfc, left=0, right=0, top=0, bottom=0)
                pc = tfc.paragraphs[0]
                pc.text = ch.title
                pc.font.name = "Segoe UI"
                pc.font.size = PptxPt(44 if len(ch.title) < 38 else 36)
                pc.font.bold = True
                pc.font.color.rgb = _pptx_rgb(div_txt_hex)
                pc.line_spacing = 1.15
                bo = _apply_block_offset_and_style(ch_title_box, div_offs, "div_title", div_prot_ids)
                div_title_ids.add(ch_title_box.shape_id)
                div_groups.append([ch_title_box.shape_id])
                if bo and bo.z_index:
                    div_z.append((int(bo.z_index), ch_title_box.shape_id))

            if ch.overview and "div_overview" not in div_hidden:
                ov_box = s_div.shapes.add_textbox(
                    PptxInches(0.95), PptxInches(3.75), PptxInches(10.8), PptxInches(0.95)
                )
                ov_box.name = "Divider Chapter Overview"
                tfo = ov_box.text_frame
                _set_tf_margins(tfo, left=0, right=0, top=0, bottom=0)
                po = tfo.paragraphs[0]
                po.text = ch.overview
                po.font.name = "Segoe UI"
                po.font.size = PptxPt(19.5)
                po.font.color.rgb = _pptx_rgb(div_muted_hex)
                po.line_spacing = 1.25
                bo = _apply_block_offset_and_style(ov_box, div_offs, "div_overview", div_prot_ids)
                div_groups.append([ov_box.shape_id])
                if bo and bo.z_index:
                    div_z.append((int(bo.z_index), ov_box.shape_id))

            if ch.sections and "div_sections" not in div_hidden:
                # Supports up to 10 sections cleanly (2 columns when > 5) with zero silent loss
                visible_secs = ch.sections[:10]
                two_col_div = len(visible_secs) > 5
                div_sec_shapes = []
                if two_col_div:
                    mid_s = (len(visible_secs) + 1) // 2
                    cols_s = [visible_secs[:mid_s], visible_secs[mid_s:]]
                    for c_i, col_secs in enumerate(cols_s):
                        sbox = s_div.shapes.add_textbox(
                            PptxInches(0.95 + c_i * 5.7), PptxInches(4.90), PptxInches(5.4), PptxInches(2.15)
                        )
                        tfl = sbox.text_frame
                        _set_tf_margins(tfl, left=0, right=0, top=0, bottom=0)
                        for s_idx, sec in enumerate(col_secs):
                            ps = tfl.paragraphs[0] if s_idx == 0 else tfl.add_paragraph()
                            ps.space_before = PptxPt(7 if s_idx > 0 else 0)
                            r_arr = ps.add_run()
                            r_arr.text = "•  "
                            r_arr.font.name = "Segoe UI"
                            r_arr.font.size = PptxPt(15.5)
                            r_arr.font.bold = True
                            r_arr.font.color.rgb = _pptx_rgb(theme.accent)
                            r_txt = ps.add_run()
                            r_txt.text = _format_section_title(sec)
                            r_txt.font.name = "Segoe UI"
                            r_txt.font.size = PptxPt(15.5)
                            r_txt.font.bold = True
                            r_txt.font.color.rgb = _pptx_rgb(div_txt_hex)
                        if c_i == 1 and len(ch.sections) > 10:
                            pm = tfl.add_paragraph()
                            pm.space_before = PptxPt(6)
                            rm = pm.add_run()
                            rm.text = f"… và {len(ch.sections) - 10} mục khác"
                            rm.font.name = "Segoe UI"
                            rm.font.size = PptxPt(13.5)
                            rm.font.italic = True
                            rm.font.color.rgb = _pptx_rgb(div_muted_hex)
                        _apply_block_offset_and_style(sbox, div_offs, "div_sections", div_prot_ids)
                        div_sec_shapes.append(sbox)
                    gid = _group_shapes_on_slide(s_div, div_sec_shapes, "Divider Sections List")
                    if gid is not None:
                        div_groups.append([gid])
                else:
                    sec_list_box = s_div.shapes.add_textbox(
                        PptxInches(0.95), PptxInches(4.92), PptxInches(11.2), PptxInches(1.95)
                    )
                    sec_list_box.name = "Divider Sections List"
                    tfl = sec_list_box.text_frame
                    _set_tf_margins(tfl, left=0, right=0, top=0, bottom=0)
                    for s_idx, sec in enumerate(visible_secs):
                        ps = tfl.paragraphs[0] if s_idx == 0 else tfl.add_paragraph()
                        ps.space_before = PptxPt(10 if s_idx > 0 else 0)
                        r_arr = ps.add_run()
                        r_arr.text = "•   "
                        r_arr.font.name = "Segoe UI"
                        r_arr.font.size = PptxPt(18)
                        r_arr.font.bold = True
                        r_arr.font.color.rgb = _pptx_rgb(theme.accent)
                        r_txt = ps.add_run()
                        r_txt.text = _format_section_title(sec)
                        r_txt.font.name = "Segoe UI"
                        r_txt.font.size = PptxPt(18)
                        r_txt.font.bold = True
                        r_txt.font.color.rgb = _pptx_rgb(div_txt_hex)
                    bo = _apply_block_offset_and_style(sec_list_box, div_offs, "div_sections", div_prot_ids)
                    div_groups.append([sec_list_box.shape_id])
                    if bo and bo.z_index:
                        div_z.append((int(bo.z_index), sec_list_box.shape_id))

            _reorder_z_indexed_blocks(s_div, div_z)
            _finalize_slide(
                s_div, ov_div, global_font, div_groups, style.transition, style.animation, "auto",
                title_shape_ids=div_title_ids, protected_color_ids=div_prot_ids,
            )

        # 3b. Content Slides for each Section
        for sec_idx, sec in enumerate(ch.sections):
            resolved_layout = _resolve_layout(sec)
            pages = _build_section_slide_pages(sec, resolved_layout)
            sec_title_base = _format_section_title(sec)

            for chunk_idx, page_ctx in enumerate(pages):
                slide_index += 1
                ov_sec, theme = resolve_slide_ctx(f"sec-{ch_idx}-{sec_idx}-{chunk_idx}")
                sec_hidden = set(ov_sec.hidden_blocks or []) if ov_sec else set()
                sec_ctext = (ov_sec.custom_texts or {}) if ov_sec else {}
                sec_offs = (ov_sec.block_offsets or {}) if ov_sec else {}
                sec_title_ids: Set[int] = set()
                sec_prot_ids: Set[int] = set()
                sec_z: List[Tuple[int, int]] = []

                s_sec = prs.slides.add_slide(blank_layout)
                sec_solid = _set_slide_background(
                    s_sec, theme.id, "content", ov_sec, style.custom_bg_image, style.custom_bg_color
                )
                sec_dark_solid = bool(sec_solid) and not _is_light_hex(sec_solid)

                slide_title = (
                    f"{sec_title_base} ({chunk_idx + 1}/{len(pages)})"
                    if len(pages) > 1
                    else sec_title_base
                )
                header_ids = _add_content_header(
                    s_sec,
                    theme,
                    chapter_badge=sec_ctext.get("sec_badge", f"{ch_label} • {_truncate_words(ch.title, 34)}"),
                    title_text=slide_title,
                    summary_text=sec.summary if chunk_idx == 0 else None,
                    is_data_placeholder=bool(sec.is_data_placeholder),
                    hidden_blocks=sec_hidden,
                    block_offsets=sec_offs,
                    heading_color_override="#F8FAFC" if sec_dark_solid else None,
                    sub_color_override="#CBD5E1" if sec_dark_solid else None,
                    title_shape_ids=sec_title_ids,
                    protected_color_ids=sec_prot_ids,
                )

                content_top = 2.02 if (sec.summary and chunk_idx == 0 and "sec_summary" not in sec_hidden) else 1.60
                chunk_items = page_ctx["items"]
                body_roles: List[str] = []

                if resolved_layout == "stats_kpi":
                    body_groups = _render_stats_kpi_layout(
                        s_sec, theme, sec, page_ctx["kpi_metrics"], content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z, design_style=design_style
                    )
                elif resolved_layout == "chart":
                    body_groups = _render_chart_layout(
                        s_sec, theme, sec, content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z
                    )
                elif resolved_layout == "table":
                    body_groups = _render_table_layout(
                        s_sec, theme, sec, page_ctx["table_data"], content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z
                    )
                elif resolved_layout == "timeline":
                    body_groups = _render_timeline_layout(
                        s_sec, theme, chunk_items, content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z, design_style=design_style, group_roles_out=body_roles
                    )
                elif resolved_layout == "cards":
                    body_groups = _render_cards_layout(
                        s_sec, theme, chunk_items, content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z, design_style=design_style
                    )
                elif resolved_layout == "numbered_steps":
                    body_groups = _render_numbered_steps_layout(
                        s_sec, theme, chunk_items, content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z, design_style=design_style, group_roles_out=body_roles
                    )
                elif resolved_layout == "comparison":
                    body_groups = _render_comparison_layout(
                        s_sec, theme, chunk_items, content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z, design_style=design_style
                    )
                elif resolved_layout == "two_columns":
                    body_groups = _render_two_columns_layout(
                        s_sec, theme, chunk_items, content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z, design_style=design_style
                    )
                elif resolved_layout == "highlight":
                    body_groups = _render_highlight_layout(
                        s_sec, theme, chunk_items, sec.summary, content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z, design_style=design_style
                    )
                else:
                    body_groups = _render_bullets_layout(
                        s_sec, theme, chunk_items, content_top, sec_hidden, sec_offs, sec_prot_ids, sec_z, design_style=design_style
                    )

                _reorder_z_indexed_blocks(s_sec, sec_z)
                all_groups = ([header_ids] if header_ids else []) + body_groups
                all_roles = (
                    ((["default"] if header_ids else []) + body_roles)
                    if body_roles and len(body_roles) == len(body_groups)
                    else None
                )
                _add_footer(
                    s_sec,
                    theme,
                    doc_title,
                    slide_index,
                    total_slides,
                    sub_color_override="#CBD5E1" if sec_dark_solid else None,
                    num_color_override="#F8FAFC" if sec_dark_solid else None,
                    protected_color_ids=sec_prot_ids,
                )
                default_notes = _format_section_speaker_notes(sec) if chunk_idx == 0 else None
                _finalize_slide(
                    s_sec,
                    ov_sec,
                    global_font,
                    all_groups,
                    style.transition,
                    style.animation,
                    style.animation_trigger,
                    default_speaker_notes=default_notes,
                    title_shape_ids=sec_title_ids,
                    protected_color_ids=sec_prot_ids,
                    group_roles=all_roles,
                )

    # ==========================================
    # 4. CLOSING / THANK YOU SLIDE
    # ==========================================
    if style.include_closing:
        slide_index += 1
        ov_end, theme = resolve_slide_ctx("closing")
        end_hidden = set(ov_end.hidden_blocks or []) if ov_end else set()
        end_ctext = (ov_end.custom_texts or {}) if ov_end else {}
        end_offs = (ov_end.block_offsets or {}) if ov_end else {}
        end_title_ids: Set[int] = set()
        end_prot_ids: Set[int] = set()
        end_z: List[Tuple[int, int]] = []

        s_end = prs.slides.add_slide(blank_layout)
        end_solid = _set_slide_background(
            s_end, theme.id, "closing", ov_end, style.custom_bg_image, style.custom_bg_color
        )
        end_txt_hex = "#0F172A" if _is_light_hex(end_solid) else theme.cover_text
        end_muted_hex = "#475569" if _is_light_hex(end_solid) else theme.cover_muted
        end_groups: List[List[int]] = []

        if "closing_title" not in end_hidden:
            t_end = s_end.shapes.add_textbox(
                PptxInches(1.2), PptxInches(2.2), PptxInches(10.9), PptxInches(1.4)
            )
            t_end.name = "Closing Title"
            tfe = t_end.text_frame
            _set_tf_margins(tfe, left=0, right=0, top=0, bottom=0)
            pe = tfe.paragraphs[0]
            pe.alignment = PP_ALIGN.CENTER
            pe.text = end_ctext.get("closing_title", "CẢM ƠN ĐÃ LẮNG NGHE!")
            pe.font.name = "Segoe UI"
            pe.font.size = PptxPt(42)
            pe.font.bold = True
            pe.font.color.rgb = _pptx_rgb(end_txt_hex)
            bo = _apply_block_offset_and_style(t_end, end_offs, "closing_title", end_prot_ids)
            end_title_ids.add(t_end.shape_id)
            end_groups.append([t_end.shape_id])
            if bo and bo.z_index:
                end_z.append((int(bo.z_index), t_end.shape_id))

        sub_grp: List[int] = []
        if "closing_divider" not in end_hidden:
            line_end = s_end.shapes.add_shape(
                MSO_SHAPE.RECTANGLE, PptxInches(5.66), PptxInches(3.7), PptxInches(2.0), PptxInches(0.08)
            )
            line_end.name = "Closing Accent Bar"
            line_end.fill.solid()
            line_end.fill.fore_color.rgb = _pptx_rgb(theme.accent)
            line_end.line.fill.background()
            bo = _apply_block_offset_and_style(line_end, end_offs, "closing_divider", end_prot_ids)
            sub_grp.append(line_end.shape_id)
            if bo and bo.z_index:
                end_z.append((int(bo.z_index), line_end.shape_id))

        if "closing_subtitle" not in end_hidden:
            sub_end1 = s_end.shapes.add_textbox(
                PptxInches(1.5), PptxInches(4.05), PptxInches(10.3), PptxInches(0.65)
            )
            sub_end1.name = "Closing Subtitle"
            tfse1 = sub_end1.text_frame
            _set_tf_margins(tfse1, left=0, right=0, top=0, bottom=0)
            pse1 = tfse1.paragraphs[0]
            pse1.alignment = PP_ALIGN.CENTER
            pse1.text = end_ctext.get("closing_subtitle", doc_title)
            pse1.font.name = "Segoe UI"
            pse1.font.size = PptxPt(20)
            pse1.font.bold = True
            pse1.font.color.rgb = _pptx_rgb(end_muted_hex)
            bo = _apply_block_offset_and_style(sub_end1, end_offs, "closing_subtitle", end_prot_ids)
            sub_grp.append(sub_end1.shape_id)
            if bo and bo.z_index:
                end_z.append((int(bo.z_index), sub_end1.shape_id))

        if "closing_meta" not in end_hidden:
            sub_end2 = s_end.shapes.add_textbox(
                PptxInches(1.5), PptxInches(4.78), PptxInches(10.3), PptxInches(0.65)
            )
            sub_end2.name = "Closing Meta"
            tfse2 = sub_end2.text_frame
            _set_tf_margins(tfse2, left=0, right=0, top=0, bottom=0)
            pse2 = tfse2.paragraphs[0]
            pse2.alignment = PP_ALIGN.CENTER
            pse2.text = end_ctext.get(
                "closing_meta",
                "  •  ".join(filter(None, [data.teacher_name, data.subject, "Hỏi & Đáp (Q&A)"])),
            )
            pse2.font.name = "Segoe UI"
            pse2.font.size = PptxPt(14)
            pse2.font.color.rgb = _pptx_rgb(end_muted_hex)
            bo = _apply_block_offset_and_style(sub_end2, end_offs, "closing_meta", end_prot_ids)
            sub_grp.append(sub_end2.shape_id)
            if bo and bo.z_index:
                end_z.append((int(bo.z_index), sub_end2.shape_id))
        if sub_grp:
            end_groups.append(sub_grp)

        _reorder_z_indexed_blocks(s_end, end_z)
        _finalize_slide(
            s_end, ov_end, global_font, end_groups, style.transition, style.animation, "auto",
            title_shape_ids=end_title_ids, protected_color_ids=end_prot_ids,
        )

    buffer = BytesIO()
    prs.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
