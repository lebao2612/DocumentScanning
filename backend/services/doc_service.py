import base64
from io import BytesIO
import re
from typing import List, Optional, Tuple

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
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn as pptx_qn
from pptx.util import Inches as PptxInches, Pt as PptxPt

from models.schemas import (
    AnimationTrigger,
    AnimationType,
    ChapterItem,
    KpiMetric,
    LayoutType,
    LessonPlan,
    OverlayElement,
    ResearchSuggestion,
    SectionItem,
    SlideOverride,
    SubItem,
    TransitionType,
)
from services.pptx_animations import apply_entrance_animations, apply_slide_transition
from services.themes import ThemeSpec, Variant, get_theme, hex_to_rgb, render_slide_background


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


def _is_light_hex(hex_color: Optional[str]) -> bool:
    """Returns True if a hex color has high perceived luminance (needs dark text for readability)."""
    if not hex_color or not hex_color.startswith("#"):
        return False
    try:
        r, g, b = hex_to_rgb(hex_color)
        return (0.299 * r + 0.587 * g + 0.114 * b) > 150
    except Exception:
        return False


def _clean_section_numbering(raw_num: Optional[str], fallback_idx: Optional[int] = None) -> str:
    """Strips redundant Roman compound prefixes like 'I.1', 'II.3' -> '1', '3'."""
    cleaned = (raw_num or "").strip().rstrip(".").strip()
    if not cleaned:
        return f"{fallback_idx + 1}" if fallback_idx is not None else ""
    m = re.match(r"^[IVXLCDM]+\.\s*(\d+)$", cleaned, re.IGNORECASE)
    if m:
        return m.group(1)
    return cleaned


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
        # Gracefully fall back if specialized data payload is missing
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
# WORD (.DOCX) GENERATION
# ============================================================


def _set_cell_background(cell, hex_color: str):
    shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{_hex_no_hash(hex_color)}"/>')
    cell._tc.get_or_add_tcPr().append(shading_elm)


def _set_cell_margins(cell, top=120, bottom=120, left=180, right=180):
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


def generate_word(data: LessonPlan) -> bytes:
    """
    Generates a cleanly structured, theme-coordinated Microsoft Word (.docx) document
    organized by Chapters -> Numbered Sections -> SubItems & Highlight Callouts.
    """
    theme = get_theme(data.style.theme_id if data.style else "academic_navy")
    primary_hex = theme.cover_start if theme.is_dark else theme.primary
    accent_hex = theme.accent
    tint_hex = "#F1F5F9" if theme.is_dark else theme.badge_bg
    text_dark = RGBColor(15, 23, 42)
    text_muted = RGBColor(71, 85, 105)

    doc = Document()
    for s in doc.sections:
        s.top_margin = Inches(0.85)
        s.bottom_margin = Inches(0.85)
        s.left_margin = Inches(0.9)
        s.right_margin = Inches(0.9)

    # 1. Cover Header Box
    title_table = doc.add_table(rows=1, cols=1)
    title_table.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = title_table.cell(0, 0)
    _set_cell_background(cell, primary_hex)
    _set_cell_margins(cell, top=240, bottom=240, left=280, right=280)

    p_title = cell.paragraphs[0]
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_title = p_title.add_run((data.title or "GIÁO ÁN BÀI GIẢNG").upper())
    r_title.font.name = "Arial"
    r_title.font.size = Pt(19)
    r_title.font.bold = True
    r_title.font.color.rgb = RGBColor(255, 255, 255)

    if data.subtitle:
        p_sub_t = cell.add_paragraph()
        p_sub_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_sub_t.paragraph_format.space_before = Pt(4)
        r_st = p_sub_t.add_run(data.subtitle)
        r_st.font.name = "Arial"
        r_st.font.size = Pt(11.5)
        r_st.font.color.rgb = RGBColor(226, 232, 240)

    meta_parts = []
    if data.teacher_name:
        meta_parts.append(f"Giáo viên: {data.teacher_name}")
    if data.subject:
        meta_parts.append(f"Môn học / Lớp: {data.subject}")
    if meta_parts:
        p_meta = cell.add_paragraph()
        p_meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_meta.paragraph_format.space_before = Pt(8)
        r_m = p_meta.add_run("   •   ".join(meta_parts))
        r_m.font.name = "Arial"
        r_m.font.size = Pt(10.5)
        r_m.font.italic = True
        r_m.font.color.rgb = RGBColor(241, 245, 249)

    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # 2. Table of Contents / Overview Box
    if data.chapters and (not data.style or data.style.include_toc):
        toc_tbl = doc.add_table(rows=1, cols=1)
        toc_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tcell = toc_tbl.cell(0, 0)
        _set_cell_background(tcell, tint_hex)
        _set_cell_margins(tcell, top=140, bottom=140, left=200, right=200)
        _set_cell_borders(tcell, left_color=primary_hex, border_color=theme.card_border)

        p_th = tcell.paragraphs[0]
        r_th = p_th.add_run("MỤC LỤC NỘI DUNG")
        r_th.font.name = "Arial"
        r_th.font.size = Pt(11)
        r_th.font.bold = True
        r_th.font.color.rgb = _docx_rgb(primary_hex)

        for ch_idx, ch in enumerate(data.chapters):
            p_c = tcell.add_paragraph()
            p_c.paragraph_format.space_before = Pt(4)
            p_c.paragraph_format.space_after = Pt(1)
            ch_lbl = _format_chapter_label(ch, ch_idx)
            r_c = p_c.add_run(f"{ch_lbl}: {ch.title}")
            r_c.font.name = "Arial"
            r_c.font.size = Pt(10.5)
            r_c.font.bold = True
            r_c.font.color.rgb = text_dark

            if ch.sections:
                for sec in ch.sections:
                    p_s = tcell.add_paragraph()
                    p_s.paragraph_format.left_indent = Inches(0.28)
                    p_s.paragraph_format.space_before = Pt(1.5)
                    p_s.paragraph_format.space_after = Pt(1.5)
                    r_s = p_s.add_run(f"•  {_format_section_title(sec)}")
                    r_s.font.name = "Arial"
                    r_s.font.size = Pt(9.5)
                    r_s.font.color.rgb = text_muted

        doc.add_paragraph().paragraph_format.space_after = Pt(8)

    # 3. Chapters -> Sections -> SubItems
    for ch_idx, ch in enumerate(data.chapters):
        ch_lbl = _format_chapter_label(ch, ch_idx)

        # Chapter Banner
        ch_tbl = doc.add_table(rows=1, cols=1)
        ch_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        ccell = ch_tbl.cell(0, 0)
        _set_cell_background(ccell, tint_hex)
        _set_cell_margins(ccell, top=110, bottom=110, left=180, right=180)
        _set_cell_borders(ccell, left_color=accent_hex, border_color=theme.card_border)

        p_ch = ccell.paragraphs[0]
        r_ch = p_ch.add_run(f"{ch_lbl.upper()}: {ch.title.upper()}")
        r_ch.font.name = "Arial"
        r_ch.font.size = Pt(13.5)
        r_ch.font.bold = True
        r_ch.font.color.rgb = _docx_rgb(primary_hex)

        if ch.overview:
            p_ov = ccell.add_paragraph()
            p_ov.paragraph_format.space_before = Pt(3)
            r_ov = p_ov.add_run(ch.overview)
            r_ov.font.name = "Arial"
            r_ov.font.size = Pt(10)
            r_ov.font.italic = True
            r_ov.font.color.rgb = text_muted

        for sec in ch.sections:
            p_sec = doc.add_paragraph()
            p_sec.paragraph_format.space_before = Pt(12)
            p_sec.paragraph_format.space_after = Pt(4)
            r_sec = p_sec.add_run(_format_section_title(sec))
            r_sec.font.name = "Arial"
            r_sec.font.size = Pt(12.5)
            r_sec.font.bold = True
            r_sec.font.color.rgb = _docx_rgb(primary_hex)

            if sec.summary:
                p_sum = doc.add_paragraph()
                p_sum.paragraph_format.space_after = Pt(6)
                r_sum = p_sum.add_run(sec.summary)
                r_sum.font.name = "Arial"
                r_sum.font.size = Pt(10.5)
                r_sum.font.italic = True
                r_sum.font.color.rgb = text_muted

            for item in sec.items:
                p_it = doc.add_paragraph()
                p_it.paragraph_format.space_before = Pt(6)
                p_it.paragraph_format.space_after = Pt(2)
                p_it.paragraph_format.left_indent = Inches(0.12)

                if item.label:
                    r_lbl = p_it.add_run(f"{item.label.strip()} ")
                    r_lbl.font.name = "Arial"
                    r_lbl.font.size = Pt(11)
                    r_lbl.font.bold = True
                    r_lbl.font.color.rgb = _docx_rgb(primary_hex)

                r_it = p_it.add_run(item.title.strip())
                r_it.font.name = "Arial"
                r_it.font.size = Pt(11)
                r_it.font.bold = bool(item.details or item.label)
                r_it.font.color.rgb = text_dark

                for det in item.details:
                    clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
                    if not clean_det:
                        continue
                    p_d = doc.add_paragraph(style="List Bullet")
                    p_d.paragraph_format.left_indent = Inches(0.45)
                    p_d.paragraph_format.space_after = Pt(2)
                    r_d = p_d.add_run(clean_det)
                    r_d.font.name = "Arial"
                    r_d.font.size = Pt(10.5)
                    r_d.font.color.rgb = text_dark

                if item.highlight:
                    hl_tbl = doc.add_table(rows=1, cols=1)
                    hl_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                    hcell = hl_tbl.cell(0, 0)
                    _set_cell_background(hcell, "#FFFBEB")
                    _set_cell_margins(hcell, top=80, bottom=80, left=160, right=140)
                    _set_cell_borders(hcell, left_color=accent_hex, border_color="FDE68A")
                    p_hl = hcell.paragraphs[0]
                    r_hl = p_hl.add_run(f"★ Ghi chú / Trọng tâm: {item.highlight.strip()}")
                    r_hl.font.name = "Arial"
                    r_hl.font.size = Pt(10)
                    r_hl.font.bold = True
                    r_hl.font.color.rgb = RGBColor(146, 64, 14)

            # Word support for Research KPIs, Tables, Charts & Research Suggestions
            if sec.kpi_metrics:
                kpi_tbl = doc.add_table(rows=1, cols=min(4, len(sec.kpi_metrics)))
                kpi_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                for k_i, km in enumerate(sec.kpi_metrics[:4]):
                    kc = kpi_tbl.cell(0, k_i)
                    _set_cell_background(kc, tint_hex)
                    _set_cell_margins(kc, top=100, bottom=100, left=120, right=120)
                    _set_cell_borders(kc, left_color=primary_hex, border_color=theme.card_border)
                    pk1 = kc.paragraphs[0]
                    rk1 = pk1.add_run(km.value)
                    rk1.font.name = "Arial"
                    rk1.font.size = Pt(14)
                    rk1.font.bold = True
                    rk1.font.color.rgb = _docx_rgb(primary_hex)
                    pk2 = kc.add_paragraph()
                    rk2 = pk2.add_run(km.label)
                    rk2.font.name = "Arial"
                    rk2.font.size = Pt(9.5)
                    rk2.font.bold = True
                    rk2.font.color.rgb = text_dark
                    if km.description:
                        pk3 = kc.add_paragraph()
                        rk3 = pk3.add_run(km.description)
                        rk3.font.name = "Arial"
                        rk3.font.size = Pt(8.5)
                        rk3.font.color.rgb = text_muted

            if sec.table_data and sec.table_data.headers:
                ncols = len(sec.table_data.headers)
                nrows = 1 + len(sec.table_data.rows)
                wtbl = doc.add_table(rows=nrows, cols=ncols)
                wtbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                for c_i, hdr_t in enumerate(sec.table_data.headers):
                    hc = wtbl.cell(0, c_i)
                    _set_cell_background(hc, primary_hex)
                    _set_cell_margins(hc, top=90, bottom=90, left=120, right=120)
                    ph = hc.paragraphs[0]
                    rh = ph.add_run(hdr_t)
                    rh.font.name = "Arial"
                    rh.font.size = Pt(10)
                    rh.font.bold = True
                    rh.font.color.rgb = RGBColor(255, 255, 255)
                for r_i, row_vals in enumerate(sec.table_data.rows, 1):
                    bg_r = "#F8FAFC" if r_i % 2 == 0 else "#FFFFFF"
                    for c_i in range(ncols):
                        val = row_vals[c_i] if c_i < len(row_vals) else ""
                        rc = wtbl.cell(r_i, c_i)
                        _set_cell_background(rc, bg_r)
                        _set_cell_margins(rc, top=75, bottom=75, left=120, right=120)
                        _set_cell_borders(rc, border_color="E2E8F0")
                        pr = rc.paragraphs[0]
                        rr = pr.add_run(val)
                        rr.font.name = "Arial"
                        rr.font.size = Pt(9.5)
                        rr.font.bold = c_i == 0
                        rr.font.color.rgb = text_dark

            if sec.chart_data and sec.chart_data.categories and sec.chart_data.series:
                p_ch_t = doc.add_paragraph()
                p_ch_t.paragraph_format.space_before = Pt(6)
                r_ct = p_ch_t.add_run(
                    f"Biểu đồ ({sec.chart_data.chart_type.upper()}): {sec.chart_data.title or sec.header}"
                )
                r_ct.font.name = "Arial"
                r_ct.font.size = Pt(10.5)
                r_ct.font.bold = True
                r_ct.font.color.rgb = _docx_rgb(primary_hex)
                for ser in sec.chart_data.series:
                    pairs = ", ".join(
                        f"{cat}: {val}{sec.chart_data.unit or ''}"
                        for cat, val in zip(sec.chart_data.categories, ser.values)
                    )
                    p_ser = doc.add_paragraph(style="List Bullet")
                    r_ser = p_ser.add_run(f"{ser.name}: {pairs}")
                    r_ser.font.name = "Arial"
                    r_ser.font.size = Pt(9.5)

            if sec.research_suggestion:
                rs = sec.research_suggestion
                rs_tbl = doc.add_table(rows=1, cols=1)
                rs_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
                rcell = rs_tbl.cell(0, 0)
                _set_cell_background(rcell, "#FFFBEB")
                _set_cell_margins(rcell, top=90, bottom=90, left=160, right=140)
                _set_cell_borders(rcell, left_color="#D97706", border_color="FDE68A")
                p_rs1 = rcell.paragraphs[0]
                r_rs1 = p_rs1.add_run(f"🔍 GỢI Ý TÌM SỐ LIỆU NGHIÊN CỨU: {rs.missing_data}")
                r_rs1.font.name = "Arial"
                r_rs1.font.size = Pt(10)
                r_rs1.font.bold = True
                r_rs1.font.color.rgb = RGBColor(146, 64, 14)
                if rs.suggested_sources:
                    p_rs2 = rcell.add_paragraph()
                    r_rs2 = p_rs2.add_run("Nguồn đề xuất: " + " • ".join(rs.suggested_sources))
                    r_rs2.font.name = "Arial"
                    r_rs2.font.size = Pt(9.5)
                    r_rs2.font.color.rgb = text_dark
                if rs.search_queries:
                    p_rs3 = rcell.add_paragraph()
                    r_rs3 = p_rs3.add_run("Từ khóa tìm kiếm: " + " | ".join(rs.search_queries))
                    r_rs3.font.name = "Arial"
                    r_rs3.font.size = Pt(9.0)
                    r_rs3.font.italic = True
                    r_rs3.font.color.rgb = text_muted

        doc.add_paragraph().paragraph_format.space_after = Pt(8)

    buffer = BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()


# ============================================================
# POWERPOINT (.PPTX) GENERATION WITH BACKGROUNDS, LAYOUTS & ANIMATIONS
# ============================================================


def _decode_data_url_image(data_url: Optional[str]) -> Optional[bytes]:
    """Safely decodes a base64 image data URL into clean PNG bytes for PowerPoint embedding."""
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

    P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
    A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
    R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"

    # Priority 1: Per-slide solid color
    if override and override.custom_bg_color and override.custom_bg_color.startswith("#"):
        hex_val = _hex_no_hash(override.custom_bg_color)
        bg_xml = (
            f'<p:bg xmlns:p="{P_NS}" xmlns:a="{A_NS}">'
            f'<p:bgPr><a:solidFill><a:srgbClr val="{hex_val}"/></a:solidFill><a:effectLst/></p:bgPr>'
            f"</p:bg>"
        )
        cSld.insert(0, etree.fromstring(bg_xml))
        return override.custom_bg_color

    # Priority 2: Per-slide uploaded image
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

    # Priority 3: Global solid color (when slide did not explicitly override theme_id)
    if (
        not (override and override.theme_id)
        and global_custom_bg_color
        and global_custom_bg_color.startswith("#")
    ):
        hex_val = _hex_no_hash(global_custom_bg_color)
        bg_xml = (
            f'<p:bg xmlns:p="{P_NS}" xmlns:a="{A_NS}">'
            f'<p:bgPr><a:solidFill><a:srgbClr val="{hex_val}"/></a:solidFill><a:effectLst/></p:bgPr>'
            f"</p:bg>"
        )
        cSld.insert(0, etree.fromstring(bg_xml))
        return global_custom_bg_color

    # Priority 4: Global uploaded image (when slide did not explicitly override theme_id) -> Priority 5: Theme PNG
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
    """Renders freeform user-positioned overlay elements (text, images, shapes, arrows, callouts)."""
    groups: List[List[int]] = []
    if not elements:
        return groups

    align_map = {
        "left": PP_ALIGN.LEFT,
        "center": PP_ALIGN.CENTER,
        "right": PP_ALIGN.RIGHT,
    }

    for el in elements:
        left = PptxInches((el.x / 100.0) * 13.333)
        top = PptxInches((el.y / 100.0) * 7.5)
        width = PptxInches(max(0.3, (el.w / 100.0) * 13.333))
        height = PptxInches(max(0.25, (el.h / 100.0) * 7.5))

        if el.kind == "image":
            img_bytes = _decode_data_url_image(el.image_data)
            if not img_bytes:
                continue
            pic = slide.shapes.add_picture(BytesIO(img_bytes), left, top, width=width, height=height)
            groups.append([pic.shape_id])
            continue

        shape_map = {
            "text": MSO_SHAPE.ROUNDED_RECTANGLE,
            "rect": MSO_SHAPE.ROUNDED_RECTANGLE,
            "circle": MSO_SHAPE.OVAL,
            "arrow": MSO_SHAPE.RIGHT_ARROW,
            "callout": MSO_SHAPE.RECTANGULAR_CALLOUT,
        }
        mso = shape_map.get(el.kind, MSO_SHAPE.ROUNDED_RECTANGLE)
        shape = slide.shapes.add_shape(mso, left, top, width, height)
        if el.kind in ("text", "rect"):
            try:
                shape.adjustments[0] = 0.08
            except Exception:
                pass

        # Fill
        if el.fill_color and el.fill_color.lower() != "transparent" and el.fill_color.startswith("#"):
            shape.fill.solid()
            shape.fill.fore_color.rgb = _pptx_rgb(el.fill_color)
        else:
            shape.fill.background()

        # Border
        if el.border_color and el.border_color.lower() != "none" and el.border_color.startswith("#"):
            shape.line.color.rgb = _pptx_rgb(el.border_color)
            shape.line.width = PptxPt(1.5)
        else:
            shape.line.fill.background()

        # Text inside element
        if el.text:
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
                if el.text_color and el.text_color.startswith("#"):
                    p.font.color.rgb = _pptx_rgb(el.text_color)
                else:
                    p.font.color.rgb = PptxRGBColor(15, 23, 42)

        groups.append([shape.shape_id])

    return groups


def _finalize_slide(
    slide,
    override: Optional[SlideOverride],
    global_font: str,
    shape_groups: List[List[int]],
    default_transition: TransitionType,
    default_animation: AnimationType,
    trigger: AnimationTrigger,
    default_speaker_notes: Optional[str] = None,
) -> None:
    """
    Applies per-slide font/formatting overrides, freeform overlays, native speaker notes,
    and per-slide OOXML transitions + entrance animations.
    """
    font_family = (override.font_family if override and override.font_family else global_font) or "Segoe UI"
    font_scale = (override.font_scale if override and override.font_scale else 1.0)
    align_map = {
        "left": PP_ALIGN.LEFT,
        "center": PP_ALIGN.CENTER,
        "right": PP_ALIGN.RIGHT,
    }

    # Apply font family, scale, and optional text overrides to existing structured shapes
    for sh in slide.shapes:
        if not sh.has_text_frame:
            continue
        tf = getattr(sh, "text_frame", None)
        if tf is None:
            continue
        for p in tf.paragraphs:
            if override and override.text_align and override.text_align in align_map:
                # Preserve centered pills/badges; apply align to main content textboxes
                if sh.width.inches > 2.2:
                    p.alignment = align_map[override.text_align]
            if p.font.size and abs(font_scale - 1.0) > 0.01:
                p.font.size = PptxPt(max(9.0, p.font.size.pt * font_scale))
            if p.font.name:
                p.font.name = font_family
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
                    if override.text_color and override.text_color.startswith("#") and sh.width.inches > 2.2:
                        r.font.color.rgb = _pptx_rgb(override.text_color)

    # Render user freeform overlays on top of slide
    overlay_groups: List[List[int]] = []
    if override and override.elements:
        overlay_groups = _render_overlay_elements(slide, override.elements, font_family)

    # Native PowerPoint Speaker Notes (user override takes priority over AI speaker notes / research suggestion)
    final_notes = (
        override.speaker_notes.strip()
        if (override and override.speaker_notes and override.speaker_notes.strip())
        else (default_speaker_notes.strip() if (default_speaker_notes and default_speaker_notes.strip()) else "")
    )
    if final_notes:
        notes_slide = slide.notes_slide
        if notes_slide.notes_text_frame is not None:
            notes_slide.notes_text_frame.text = final_notes

    # Transitions & Animations (per-slide override or global)
    trans: TransitionType = override.transition if (override and override.transition) else default_transition
    anim: AnimationType = override.animation if (override and override.animation) else default_animation
    apply_slide_transition(slide, trans)
    apply_entrance_animations(slide, shape_groups + overlay_groups, anim, trigger)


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
    max_details: int = 5,
    first_para_override: bool = True,
    include_highlight: bool = True,
):
    p = tf.paragraphs[0] if first_para_override else tf.add_paragraph()
    p.space_before = PptxPt(0 if first_para_override else para_gap_pt + 4)
    p.space_after = PptxPt(max(4.0, para_gap_pt * 0.7))
    p.line_spacing = max(1.18, line_spacing - 0.08)

    if item.label:
        r_lbl = p.add_run()
        r_lbl.text = f"{item.label.strip()}  "
        r_lbl.font.name = "Segoe UI"
        r_lbl.font.size = PptxPt(title_pt)
        r_lbl.font.bold = True
        r_lbl.font.color.rgb = _pptx_rgb(theme.accent if theme.is_dark else theme.primary)

    r_t = p.add_run()
    r_t.text = item.title.strip()
    r_t.font.name = "Segoe UI"
    r_t.font.size = PptxPt(title_pt)
    r_t.font.bold = True
    r_t.font.color.rgb = _pptx_rgb(theme.text_primary)

    for det in (item.details or [])[:max_details]:
        clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
        if not clean_det:
            continue
        pd = tf.add_paragraph()
        pd.space_before = PptxPt(para_gap_pt * 0.65)
        pd.space_after = PptxPt(para_gap_pt * 0.35)
        pd.line_spacing = line_spacing
        r_b = pd.add_run()
        r_b.text = "•  "
        r_b.font.name = "Segoe UI"
        r_b.font.size = PptxPt(detail_pt)
        r_b.font.bold = True
        r_b.font.color.rgb = _pptx_rgb(theme.secondary)

        r_d = pd.add_run()
        r_d.text = clean_det
        r_d.font.name = "Segoe UI"
        r_d.font.size = PptxPt(detail_pt)
        r_d.font.color.rgb = _pptx_rgb(theme.text_secondary if theme.is_dark else theme.text_primary)

    if include_highlight and item.highlight:
        ph = tf.add_paragraph()
        ph.space_before = PptxPt(para_gap_pt + 4)
        ph.line_spacing = 1.25
        r_h = ph.add_run()
        r_h.text = f"★  {item.highlight.strip()}"
        r_h.font.name = "Segoe UI"
        r_h.font.size = PptxPt(max(13.5, detail_pt - 1.0))
        r_h.font.bold = True
        r_h.font.italic = True
        r_h.font.color.rgb = _pptx_rgb(theme.accent if theme.is_dark else theme.secondary)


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
    """Adds a clean wrapped highlight callout box at the bottom of a card or column."""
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


def _apply_block_offset(shape, block_offsets: Optional[dict], key: str) -> None:
    """Applies a user's dragged (% of 16:9 slide) offset 1:1 to a PowerPoint shape."""
    if not block_offsets or key not in block_offsets:
        return
    off = block_offsets[key]
    dx = getattr(off, "dx", 0.0) or 0.0
    dy = getattr(off, "dy", 0.0) or 0.0
    if abs(dx) > 0.01:
        shape.left = int(shape.left + PptxInches((dx / 100.0) * 13.333))
    if abs(dy) > 0.01:
        shape.top = int(shape.top + PptxInches((dy / 100.0) * 7.5))


def _add_content_header(
    slide,
    theme: ThemeSpec,
    chapter_badge: str,
    title_text: str,
    summary_text: Optional[str],
    is_data_placeholder: bool = False,
    hidden_blocks: Optional[set] = None,
    block_offsets: Optional[dict] = None,
    badge_key: str = "sec_badge",
    title_key: str = "sec_title",
) -> List[int]:
    """Adds breadcrumb pill, optional placeholder badge, bold section heading, and optional 1-line summary."""
    ids: List[int] = []
    hidden = hidden_blocks or set()

    if "sec_badge" not in hidden and "toc_badge" not in hidden and chapter_badge:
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
        _apply_block_offset(pill, block_offsets, badge_key)
        ids.append(pill.shape_id)

    if is_data_placeholder and "sec_placeholder_badge" not in hidden:
        ph_fill = "#78350F" if theme.is_dark else "#FEF3C7"
        ph_text = "#FDE68A" if theme.is_dark else "#B45309"
        ph_pill = _add_pill(
            slide,
            left=13.333 - 0.65 - 3.65,
            top=0.30,
            width=3.65,
            height=0.36,
            text="★ SLIDE MẪU • CẦN BỔ SUNG SỐ LIỆU",
            fill_hex=ph_fill,
            text_hex=ph_text,
            font_size=10.5,
        )
        _apply_block_offset(ph_pill, block_offsets, "sec_placeholder_badge")
        ids.append(ph_pill.shape_id)

    if "sec_title" not in hidden and "toc_title" not in hidden and title_text:
        title_box = slide.shapes.add_textbox(
            PptxInches(0.65), PptxInches(0.72), PptxInches(12.0), PptxInches(0.70)
        )
        tf = title_box.text_frame
        _set_tf_margins(tf, left=0, right=0, top=0, bottom=0)
        p = tf.paragraphs[0]
        p.text = title_text
        p.font.name = "Segoe UI"
        p.font.size = PptxPt(28 if len(title_text) < 46 else 24)
        p.font.bold = True
        p.font.color.rgb = _pptx_rgb(theme.primary if theme.is_dark else theme.text_primary)
        _apply_block_offset(title_box, block_offsets, title_key)
        ids.append(title_box.shape_id)

    if summary_text and "sec_summary" not in hidden:
        sum_box = slide.shapes.add_textbox(
            PptxInches(0.65), PptxInches(1.42), PptxInches(12.0), PptxInches(0.45)
        )
        tfs = sum_box.text_frame
        _set_tf_margins(tfs, left=0, right=0, top=0, bottom=0)
        ps = tfs.paragraphs[0]
        ps.text = summary_text
        ps.font.name = "Segoe UI"
        ps.font.size = PptxPt(15.0)
        ps.font.italic = True
        ps.font.color.rgb = _pptx_rgb(theme.text_secondary)
        _apply_block_offset(sum_box, block_offsets, "sec_summary")
        ids.append(sum_box.shape_id)

    return ids


def _add_footer(slide, theme: ThemeSpec, doc_title: str, slide_num: int, total_slides: int):
    progress_ratio = max(0.05, min(1.0, slide_num / max(1, total_slides)))
    bar = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        PptxInches(0),
        PptxInches(7.42),
        PptxInches(13.333 * progress_ratio),
        PptxInches(0.08),
    )
    bar.fill.solid()
    bar.fill.fore_color.rgb = _pptx_rgb(theme.accent)
    bar.line.fill.background()

    f_left = slide.shapes.add_textbox(
        PptxInches(0.65), PptxInches(7.00), PptxInches(8.5), PptxInches(0.34)
    )
    tfl = f_left.text_frame
    _set_tf_margins(tfl, left=0, right=0, top=0, bottom=0)
    pl = tfl.paragraphs[0]
    pl.text = doc_title or "Giáo Án Số Hóa AI"
    pl.font.name = "Segoe UI"
    pl.font.size = PptxPt(11)
    pl.font.color.rgb = _pptx_rgb(theme.text_secondary)

    f_right = slide.shapes.add_textbox(
        PptxInches(11.3), PptxInches(7.00), PptxInches(1.38), PptxInches(0.34)
    )
    tfr = f_right.text_frame
    _set_tf_margins(tfr, left=0, right=0, top=0, bottom=0)
    pr = tfr.paragraphs[0]
    pr.alignment = PP_ALIGN.RIGHT
    pr.text = f"{slide_num:02d} / {total_slides:02d}"
    pr.font.name = "Segoe UI"
    pr.font.size = PptxPt(11.5)
    pr.font.bold = True
    pr.font.color.rgb = _pptx_rgb(theme.primary)


def _normalize_badge_label(item: SubItem, idx: int) -> str:
    """Normalizes item numbering into uniform clean pill format ('01', '02', or 'A', 'B')."""
    raw = (item.label or "").strip().rstrip(".)").strip()
    if not raw:
        return f"{idx + 1:02d}"
    if raw.isdigit():
        return f"{int(raw):02d}"
    return raw.upper()[:4]


def _estimate_header_height(titles: List[str], avail_width_in: float, font_pt: float, min_h: float = 0.50) -> float:
    """Computes exact uniform Header Zone height in inches from actual title wrap count."""
    import math
    chars_per_line = max(10, int(avail_width_in / max(0.08, font_pt * 0.54 / 72.0)))
    max_lines = max((max(1, math.ceil(len((t or "").strip()) / chars_per_line)) for t in titles), default=1)
    max_lines = min(3, max_lines)
    line_h = font_pt * 1.28 / 72.0
    return max(min_h, max_lines * line_h + 0.14)


def _add_card_header_divider(slide, theme: ThemeSpec, left: float, top: float, width: float):
    """Adds a subtle horizontal hairline under a card's fixed Header Zone."""
    line = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        PptxInches(left),
        PptxInches(top),
        PptxInches(width),
        PptxInches(0.015),
    )
    line.fill.solid()
    line.fill.fore_color.rgb = _pptx_rgb(theme.card_border)
    line.line.fill.background()
    return line


def _render_cards_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
) -> List[List[int]]:
    """
    Renders 1 to 4 cards using Strict 3-Zone Horizontal Alignment per row:
    - Zone 1 (Header): uniform badge + fixed-height title + hairline divider at identical Y
    - Zone 2 (Body): top-aligned bullets starting at identical Y across all cards in row
    - Zone 3 (Footer): uniform-height bottom highlight box aligned across all cards in row
    """
    groups: List[List[int]] = []
    n = len(items)
    avail_h = 6.82 - content_top
    margin_x = 0.65
    gap_x = 0.28
    gap_y = 0.24
    total_w = 13.333 - 2 * margin_x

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

    card_w = (total_w - gap_x * (cols - 1)) / cols
    card_h = (avail_h - gap_y * (rows - 1)) / rows
    accent_cycle = [theme.primary, theme.secondary, theme.accent, theme.primary]

    # Pre-compute uniform Zone 1 (header) and Zone 3 (highlight footer) heights per row
    for r in range(rows):
        row_indices = [i for i in range(r * cols, min(n, (r + 1) * cols))]
        row_items = [items[i] for i in row_indices]

        # Header height: exact width-aware line wrap calculation uniform across entire row
        avail_title_w = card_w - 0.44 - (0.80 if is_hero_single else 0.68) - 0.14
        hdr_h = _estimate_header_height(
            [it.title for it in row_items],
            avail_width_in=avail_title_w,
            font_pt=title_pt,
            min_h=0.62 if is_hero_single else (0.52 if rows == 1 else 0.44),
        )

        # Footer highlight height: uniform across entire row if any card in row has highlight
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
            item = items[idx]
            left = margin_x + c * (card_w + gap_x)
            top = content_top + r * (card_h + gap_y)
            accent_c = accent_cycle[idx % len(accent_cycle)]

            card = _add_rounded_card(
                slide, left, top, card_w, card_h, theme.card_bg, theme.card_border, border_pt=1.25, radius=0.05
            )
            strip = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                PptxInches(left + 0.16),
                PptxInches(top + 0.02),
                PptxInches(card_w - 0.32),
                PptxInches(0.08),
            )
            strip.fill.solid()
            strip.fill.fore_color.rgb = _pptx_rgb(accent_c)
            strip.line.fill.background()

            # ZONE 1: Fixed-height Header (Uniform Badge + Title vertically centered in header zone)
            hdr_top = top + (0.30 if is_hero_single else 0.22)
            badge_w = 0.78 if is_hero_single else 0.68
            badge_h = 0.48 if is_hero_single else (0.40 if rows == 1 else 0.36)
            pad_x = 0.34 if is_hero_single else 0.22
            badge = _add_pill(
                slide,
                left=left + pad_x,
                top=hdr_top + (hdr_h - badge_h) / 2,
                width=badge_w,
                height=badge_h,
                text=_normalize_badge_label(item, idx),
                fill_hex=accent_c,
                text_hex="#FFFFFF",
                font_size=15 if is_hero_single else (13 if rows == 1 else 12),
            )

            title_box = slide.shapes.add_textbox(
                PptxInches(left + pad_x + badge_w + 0.16),
                PptxInches(hdr_top),
                PptxInches(card_w - 2 * pad_x - badge_w - 0.16),
                PptxInches(hdr_h),
            )
            tft = title_box.text_frame
            _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
            tft.vertical_anchor = MSO_ANCHOR.MIDDLE
            pt_hdr = tft.paragraphs[0]
            pt_hdr.text = item.title.strip()
            pt_hdr.font.name = "Segoe UI"
            pt_hdr.font.size = PptxPt(title_pt)
            pt_hdr.font.bold = True
            pt_hdr.font.color.rgb = _pptx_rgb(theme.text_primary)
            pt_hdr.line_spacing = 1.12

            divider_y = hdr_top + hdr_h + 0.12
            divider = _add_card_header_divider(slide, theme, left + 0.22, divider_y, card_w - 0.44)

            grp_ids = [card.shape_id, strip.shape_id, badge.shape_id, title_box.shape_id, divider.shape_id]

            # ZONE 2: Top-aligned Body starting at exact same Y across row
            body_top = divider_y + 0.16
            reserved_bottom = (row_hl_h + 0.28) if row_hl_h > 0 else 0.22
            body_h = max(0.8, (top + card_h) - body_top - reserved_bottom)

            tbox = slide.shapes.add_textbox(
                PptxInches(left + (0.36 if is_hero_single else 0.24)),
                PptxInches(body_top),
                PptxInches(card_w - (0.72 if is_hero_single else 0.48)),
                PptxInches(body_h),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = (
                MSO_ANCHOR.MIDDLE if (is_hero_single and len(item.details or []) <= 4) else MSO_ANCHOR.TOP
            )

            first_d = True
            for det in (item.details or [])[:5]:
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
                rb.font.size = PptxPt(detail_pt)
                rb.font.bold = True
                rb.font.color.rgb = _pptx_rgb(theme.secondary)

                rd = pd.add_run()
                rd.text = clean_det
                rd.font.name = "Segoe UI"
                rd.font.size = PptxPt(detail_pt)
                rd.font.color.rgb = _pptx_rgb(theme.text_secondary if theme.is_dark else theme.text_primary)

            grp_ids.append(tbox.shape_id)

            # ZONE 3: Fixed-height bottom Highlight Callout aligned horizontally across the row
            if row_hl_h > 0 and item.highlight and item.highlight.strip():
                hl_box = _add_highlight_callout(
                    slide,
                    theme,
                    left=left + 0.22,
                    top=top + card_h - row_hl_h - 0.18,
                    width=card_w - 0.44,
                    height=row_hl_h,
                    text=item.highlight,
                    font_pt=hl_font_pt,
                )
                grp_ids.append(hl_box.shape_id)

            groups.append(grp_ids)

    return groups


def _render_numbered_steps_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
) -> List[List[int]]:
    """
    Modern Connected Step Layout (1:1 synced with Web Preview):
    - 2-3 steps: Horizontal Connected Stepper Rail (01 -> 02 -> 03) over equal-height symmetric cards
    - 1 step: Full-width Hero Step Card with top accent bar
    - 4-6 steps: Equal-height 2x2 or 3x2 process card grid with clean top accent bars
    """
    groups: List[List[int]] = []
    n = len(items)
    if n == 0:
        return groups

    avail_h = 6.82 - content_top
    margin_x = 0.65
    total_w = 13.333 - 2 * margin_x
    accent_cycle = [theme.primary, theme.secondary, theme.accent]

    if n in (2, 3):
        # Connected Horizontal Stepper Rail: 01 ──▶ 02 ──▶ 03
        gap_x = 0.28
        card_w = (total_w - gap_x * (n - 1)) / n
        node_size = 0.58
        node_top = content_top + 0.04
        track_y = node_top + node_size / 2 - 0.02

        spine_left = margin_x + card_w / 2
        spine_w = total_w - card_w
        spine = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            PptxInches(spine_left),
            PptxInches(track_y),
            PptxInches(spine_w),
            PptxInches(0.04),
        )
        spine.fill.solid()
        spine.fill.fore_color.rgb = _pptx_rgb(theme.card_border)
        spine.line.fill.background()
        rail_ids = [spine.shape_id]

        # Directional arrows centered between consecutive steps
        for k in range(n - 1):
            arr_cx = margin_x + (k + 1) * card_w + (k + 0.5) * gap_x
            arr_box = _add_rounded_card(
                slide,
                arr_cx - 0.17,
                node_top + (node_size - 0.34) / 2,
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
            rail_ids.append(arr_box.shape_id)
        groups.append(rail_ids)

        card_top = node_top + node_size + 0.22
        card_h = 6.82 - card_top

        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            items,
            base_title=21.0 if n == 2 else 19.0,
            base_detail=18.0 if n == 2 else 16.0,
            dense_threshold=240,
            very_dense_threshold=360,
        )
        shared_hdr_h = _estimate_header_height(
            [it.title for it in items],
            avail_width_in=card_w - 0.44,
            font_pt=title_pt,
            min_h=0.50,
        )
        hl_texts = [it.highlight.strip() for it in items if it.highlight and it.highlight.strip()]
        row_hl_h = (1.02 if max(len(t) for t in hl_texts) > 64 else 0.84) if hl_texts else 0.0
        hl_font_pt = 15.0 if n == 2 else 13.8

        for idx, item in enumerate(items):
            left = margin_x + idx * (card_w + gap_x)
            acc = accent_cycle[idx % len(accent_cycle)]

            node = slide.shapes.add_shape(
                MSO_SHAPE.OVAL,
                PptxInches(left + (card_w - node_size) / 2),
                PptxInches(node_top),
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
            pn.font.size = PptxPt(16)
            pn.font.bold = True
            pn.font.color.rgb = PptxRGBColor(255, 255, 255)

            card = _add_rounded_card(
                slide, left, card_top, card_w, card_h, theme.card_bg, theme.card_border, border_pt=1.2, radius=0.05
            )
            strip = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE,
                PptxInches(left + 0.16),
                PptxInches(card_top + 0.02),
                PptxInches(card_w - 0.32),
                PptxInches(0.08),
            )
            strip.fill.solid()
            strip.fill.fore_color.rgb = _pptx_rgb(acc)
            strip.line.fill.background()

            hdr_top = card_top + 0.24
            t_title = slide.shapes.add_textbox(
                PptxInches(left + 0.24),
                PptxInches(hdr_top),
                PptxInches(card_w - 0.48),
                PptxInches(shared_hdr_h),
            )
            tft = t_title.text_frame
            _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
            tft.vertical_anchor = MSO_ANCHOR.MIDDLE
            pt_hdr = tft.paragraphs[0]
            pt_hdr.text = (item.title or "").strip()
            pt_hdr.font.name = "Segoe UI"
            pt_hdr.font.size = PptxPt(title_pt)
            pt_hdr.font.bold = True
            pt_hdr.font.color.rgb = _pptx_rgb(theme.text_primary)
            pt_hdr.line_spacing = 1.15

            div_y = hdr_top + shared_hdr_h + 0.12
            divider = _add_card_header_divider(slide, theme, left + 0.24, div_y, card_w - 0.48)

            body_top = div_y + 0.16
            reserved_bottom = (row_hl_h + 0.28) if row_hl_h > 0 else 0.22
            t_body = slide.shapes.add_textbox(
                PptxInches(left + 0.24),
                PptxInches(body_top),
                PptxInches(card_w - 0.48),
                PptxInches(max(0.8, (card_top + card_h) - body_top - reserved_bottom)),
            )
            tfb = t_body.text_frame
            _set_tf_margins(tfb, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tfb.vertical_anchor = MSO_ANCHOR.TOP

            first_d = True
            for det in (item.details or [])[:5]:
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
                rb.font.size = PptxPt(detail_pt)
                rb.font.bold = True
                rb.font.color.rgb = _pptx_rgb(acc)
                rd = pd.add_run()
                rd.text = clean_det
                rd.font.name = "Segoe UI"
                rd.font.size = PptxPt(detail_pt)
                rd.font.color.rgb = _pptx_rgb(theme.text_secondary if theme.is_dark else theme.text_primary)

            grp_ids = [node.shape_id, card.shape_id, strip.shape_id, t_title.shape_id, divider.shape_id, t_body.shape_id]
            if row_hl_h > 0 and item.highlight and item.highlight.strip():
                hl_box = _add_highlight_callout(
                    slide,
                    theme,
                    left=left + 0.22,
                    top=card_top + card_h - row_hl_h - 0.18,
                    width=card_w - 0.44,
                    height=row_hl_h,
                    text=item.highlight,
                    font_pt=hl_font_pt,
                )
                grp_ids.append(hl_box.shape_id)
            groups.append(grp_ids)
        return groups

    # 1 step (Hero Card) or 4-6 steps (Symmetric Process Grid with top accent bars)
    is_hero = n == 1
    cols = 1 if is_hero else (2 if n == 4 else 3)
    rows = (n + cols - 1) // cols
    gap_x = 0.24
    gap_y = 0.20
    card_w = (total_w - gap_x * (cols - 1)) / cols
    card_h = (avail_h - gap_y * (rows - 1)) / rows
    title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
        items,
        base_title=25.0 if is_hero else (17.5 if n == 4 else 15.5),
        base_detail=21.0 if is_hero else (14.5 if n == 4 else 13.5),
        dense_threshold=340 if is_hero else 180,
        very_dense_threshold=520 if is_hero else 280,
    )
    for idx, item in enumerate(items):
        r = idx // cols
        c = idx % cols
        left = margin_x + c * (card_w + gap_x)
        top = content_top + r * (card_h + gap_y)
        acc = accent_cycle[idx % len(accent_cycle)]

        card = _add_rounded_card(
            slide, left, top, card_w, card_h, theme.card_bg, theme.card_border, border_pt=1.1, radius=0.05
        )
        strip = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            PptxInches(left + 0.16),
            PptxInches(top + 0.02),
            PptxInches(card_w - 0.32),
            PptxInches(0.08),
        )
        strip.fill.solid()
        strip.fill.fore_color.rgb = _pptx_rgb(acc)
        strip.line.fill.background()

        badge_sz = 0.56 if is_hero else 0.42
        pad_x = 0.34 if is_hero else 0.20
        hdr_top = top + (0.28 if is_hero else 0.18)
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
        pb.font.size = PptxPt(16 if is_hero else 12.5)
        pb.font.bold = True
        pb.font.color.rgb = PptxRGBColor(255, 255, 255)

        t_title = slide.shapes.add_textbox(
            PptxInches(left + pad_x + badge_sz + 0.14),
            PptxInches(hdr_top),
            PptxInches(card_w - 2 * pad_x - badge_sz - 0.14),
            PptxInches(badge_sz),
        )
        tft = t_title.text_frame
        _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
        tft.vertical_anchor = MSO_ANCHOR.MIDDLE
        pt_h = tft.paragraphs[0]
        pt_h.text = (item.title or "").strip()
        pt_h.font.name = "Segoe UI"
        pt_h.font.size = PptxPt(title_pt)
        pt_h.font.bold = True
        pt_h.font.color.rgb = _pptx_rgb(theme.text_primary)

        div_y = hdr_top + badge_sz + 0.10
        divider = _add_card_header_divider(slide, theme, left + pad_x, div_y, card_w - 2 * pad_x)

        body_top = div_y + 0.12
        tbox = slide.shapes.add_textbox(
            PptxInches(left + pad_x),
            PptxInches(body_top),
            PptxInches(card_w - 2 * pad_x),
            PptxInches(max(0.6, (top + card_h) - body_top - 0.16)),
        )
        tf = tbox.text_frame
        _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE if (is_hero and len(item.details or []) <= 4) else MSO_ANCHOR.TOP
        item_clean = SubItem(label=None, title="", details=item.details, highlight=item.highlight)
        _populate_item_text(
            tf,
            item_clean,
            theme,
            title_pt=title_pt,
            detail_pt=detail_pt,
            line_spacing=line_sp,
            para_gap_pt=para_gap * 0.65,
            max_details=5 if is_hero else 3,
        )
        groups.append([card.shape_id, strip.shape_id, badge.shape_id, t_title.shape_id, divider.shape_id, tbox.shape_id])

    return groups


def _render_comparison_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
) -> List[List[int]]:
    """Side-by-side 2-column comparison cards (or full-width hero card if 1 item) with strict equal zones."""
    groups: List[List[int]] = []
    avail_h = 6.82 - content_top
    margin_x = 0.65
    gap_x = 0.36
    header_colors = [theme.primary, theme.secondary]
    pair = items[:2]
    cols = max(1, len(pair))
    is_single_cmp = cols == 1
    col_w = (13.333 - 2 * margin_x - gap_x * (cols - 1)) / cols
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
        left = margin_x + idx * (col_w + gap_x)
        h_color = header_colors[idx % 2]

        card = _add_rounded_card(
            slide, left, content_top, col_w, avail_h, theme.card_bg, theme.card_border, border_pt=1.25, radius=0.04
        )
        hdr = _add_rounded_card(
            slide, left, content_top, col_w, 0.84, h_color, None, radius=0.06
        )
        tfh = hdr.text_frame
        _set_tf_margins(tfh, left=0.26, right=0.26, top=0.06, bottom=0.06)
        tfh.vertical_anchor = MSO_ANCHOR.MIDDLE
        ph = tfh.paragraphs[0]
        ph.text = f"{_normalize_badge_label(item, idx)}  •  {item.title.strip()}"
        ph.font.name = "Segoe UI"
        ph.font.size = PptxPt(hdr_pt)
        ph.font.bold = True
        ph.font.color.rgb = PptxRGBColor(255, 255, 255)

        body_box = slide.shapes.add_textbox(
            PptxInches(left + 0.28),
            PptxInches(content_top + 1.06),
            PptxInches(col_w - 0.56),
            PptxInches(avail_h - 1.28 - (row_hl_h + 0.22 if row_hl_h > 0 else 0.0)),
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
            rb.font.size = PptxPt(max(14.0, body_pt - 1.5))
            rb.font.color.rgb = _pptx_rgb(h_color)
            rt = p.add_run()
            rt.text = clean_det
            rt.font.name = "Segoe UI"
            rt.font.size = PptxPt(body_pt)
            rt.font.color.rgb = _pptx_rgb(theme.text_primary)

        grp_ids = [card.shape_id, hdr.shape_id, body_box.shape_id]
        if row_hl_h > 0 and item.highlight and item.highlight.strip():
            hl_box = _add_highlight_callout(
                slide,
                theme,
                left=left + 0.24,
                top=content_top + avail_h - row_hl_h - 0.22,
                width=col_w - 0.48,
                height=row_hl_h,
                text=item.highlight,
                font_pt=cmp_hl_pt,
            )
            grp_ids.append(hl_box.shape_id)

        groups.append(grp_ids)

    return groups


def _render_two_columns_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
) -> List[List[int]]:
    """
    Splits items across two equal panels with Strict Alignment Rules:
    - Shared typography across both columns
    - Identical top-aligned Header Zone + divider + Body Zone starting at exact same Y
    - Identical bottom Highlight Zone height when single-item columns have highlights
    """
    groups: List[List[int]] = []
    avail_h = 6.82 - content_top
    margin_x = 0.65
    gap_x = 0.32

    mid = (len(items) + 1) // 2
    columns = [c for c in [items[:mid], items[mid:]] if c]
    num_cols = max(1, len(columns))
    col_w = (13.333 - 2 * margin_x - gap_x * (num_cols - 1)) / num_cols
    both_single = all(len(c) == 1 for c in columns)
    is_hero_single_col = num_cols == 1 and both_single
    max_col_items = max((len(c) for c in columns), default=1)

    base_t = 25.0 if is_hero_single_col else (21.5 if both_single else (18.5 if max_col_items == 2 else 16.0))
    base_d = 21.5 if is_hero_single_col else (18.0 if both_single else (15.5 if max_col_items == 2 else 13.8))
    # Shared font size computed across BOTH columns so left & right match identically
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

    # Uniform header & footer zone metrics for 1-item-per-column mode
    if both_single:
        avail_title_w = col_w - 0.60 - 0.68 - 0.16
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
        left = margin_x + col_idx * (col_w + gap_x)
        col_accent = theme.primary if col_idx == 0 else theme.secondary

        card = _add_rounded_card(
            slide, left, content_top, col_w, avail_h, theme.card_bg, theme.card_border, border_pt=1.2, radius=0.04
        )
        accent_bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            PptxInches(left + 0.02),
            PptxInches(content_top + 0.20),
            PptxInches(0.09),
            PptxInches(avail_h - 0.40),
        )
        accent_bar.fill.solid()
        accent_bar.fill.fore_color.rgb = _pptx_rgb(col_accent)
        accent_bar.line.fill.background()

        grp_ids = [card.shape_id, accent_bar.shape_id]

        if both_single:
            item = col_items[0]
            hdr_top = content_top + 0.28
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
                text_hex="#FFFFFF",
                font_size=13.5,
            )
            title_box = slide.shapes.add_textbox(
                PptxInches(left + 0.34 + badge_w + 0.16),
                PptxInches(hdr_top),
                PptxInches(col_w - 0.60 - badge_w - 0.16),
                PptxInches(shared_hdr_h),
            )
            tft = title_box.text_frame
            _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
            tft.vertical_anchor = MSO_ANCHOR.MIDDLE
            pt_h = tft.paragraphs[0]
            pt_h.text = item.title.strip()
            pt_h.font.name = "Segoe UI"
            pt_h.font.size = PptxPt(title_pt)
            pt_h.font.bold = True
            pt_h.font.color.rgb = _pptx_rgb(theme.text_primary)

            divider_y = hdr_top + shared_hdr_h + 0.14
            divider = _add_card_header_divider(slide, theme, left + 0.34, divider_y, col_w - 0.60)
            grp_ids.extend([badge.shape_id, title_box.shape_id, divider.shape_id])

            body_top = divider_y + 0.20
            reserved_bottom = (shared_hl_h + 0.30) if shared_hl_h > 0 else 0.26
            tbox = slide.shapes.add_textbox(
                PptxInches(left + 0.34),
                PptxInches(body_top),
                PptxInches(col_w - 0.60),
                PptxInches(max(1.0, (content_top + avail_h) - body_top - reserved_bottom)),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = (
                MSO_ANCHOR.MIDDLE if (is_hero_single_col and len(item.details or []) <= 4) else MSO_ANCHOR.TOP
            )

            first_d = True
            for det in (item.details or [])[:5]:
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
                rb.font.size = PptxPt(detail_pt)
                rb.font.bold = True
                rb.font.color.rgb = _pptx_rgb(theme.secondary)
                rd = pd.add_run()
                rd.text = clean_det
                rd.font.name = "Segoe UI"
                rd.font.size = PptxPt(detail_pt)
                rd.font.color.rgb = _pptx_rgb(theme.text_secondary if theme.is_dark else theme.text_primary)

            grp_ids.append(tbox.shape_id)

            if shared_hl_h > 0 and item.highlight and item.highlight.strip():
                hl_box = _add_highlight_callout(
                    slide,
                    theme,
                    left=left + 0.30,
                    top=content_top + avail_h - shared_hl_h - 0.22,
                    width=col_w - 0.56,
                    height=shared_hl_h,
                    text=item.highlight,
                    font_pt=col_hl_pt,
                )
                grp_ids.append(hl_box.shape_id)
            item_global_idx += 1
        else:
            tbox = slide.shapes.add_textbox(
                PptxInches(left + 0.34),
                PptxInches(content_top + 0.28),
                PptxInches(col_w - 0.58),
                PptxInches(avail_h - 0.56),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = MSO_ANCHOR.TOP

            for idx, item in enumerate(col_items):
                _populate_item_text(
                    tf,
                    item,
                    theme,
                    title_pt=title_pt,
                    detail_pt=detail_pt,
                    line_spacing=line_sp,
                    para_gap_pt=para_gap,
                    max_details=5,
                    first_para_override=(idx == 0),
                    include_highlight=True,
                )
                item_global_idx += 1
            grp_ids.append(tbox.shape_id)

        groups.append(grp_ids)

    return groups


def _render_highlight_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    summary: Optional[str],
    content_top: float,
) -> List[List[int]]:
    """Features a prominent spotlight/key-takeaway card plus bold supporting cards below."""
    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = 13.333 - 2 * margin_x
    avail_h = 6.82 - content_top

    spotlight_text = (
        next((it.highlight for it in items if it.highlight), None)
        or summary
        or (items[0].title if items else "Nội dung trọng tâm")
    )
    banner_h = 1.28
    banner = _add_rounded_card(
        slide,
        margin_x,
        content_top,
        total_w,
        banner_h,
        theme.primary if not theme.is_dark else theme.card_bg,
        theme.accent,
        border_pt=2.0,
        radius=0.08,
    )
    tfb = banner.text_frame
    _set_tf_margins(tfb, left=0.34, right=0.34, top=0.12, bottom=0.12)
    tfb.vertical_anchor = MSO_ANCHOR.MIDDLE
    pb = tfb.paragraphs[0]
    pb.text = f"★  TRỌNG TÂM:  {spotlight_text}"
    pb.font.name = "Segoe UI"
    pb.font.size = PptxPt(18.5 if len(spotlight_text) < 90 else 16.0)
    pb.font.bold = True
    pb.font.color.rgb = PptxRGBColor(255, 255, 255) if not theme.is_dark else _pptx_rgb(theme.accent)
    groups.append([banner.shape_id])

    sub_top = content_top + banner_h + 0.26
    sub_h = avail_h - banner_h - 0.26
    if items:
        cols = min(2, len(items))
        gap_x = 0.30
        col_w = (total_w - gap_x * (cols - 1)) / cols
        is_single_hl = cols == 1
        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            items[:2],
            base_title=24.0 if is_single_hl else 20.5,
            base_detail=20.5 if is_single_hl else 17.0,
            dense_threshold=300 if is_single_hl else 230,
            very_dense_threshold=460 if is_single_hl else 380,
        )
        for idx, item in enumerate(items[:2]):
            left = margin_x + idx * (col_w + gap_x)
            card = _add_rounded_card(
                slide, left, sub_top, col_w, sub_h, theme.card_bg, theme.card_border, border_pt=1.2, radius=0.05
            )
            tbox = slide.shapes.add_textbox(
                PptxInches(left + 0.30),
                PptxInches(sub_top + 0.22),
                PptxInches(col_w - 0.60),
                PptxInches(sub_h - 0.44),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = MSO_ANCHOR.TOP
            _populate_item_text(
                tf, item, theme, title_pt=title_pt, detail_pt=detail_pt, line_spacing=line_sp, para_gap_pt=para_gap, max_details=5
            )
            groups.append([card.shape_id, tbox.shape_id])

    return groups


def _render_bullets_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
) -> List[List[int]]:
    """Clean full-width structured card with adaptive large hierarchical bullet groups."""
    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = 13.333 - 2 * margin_x
    avail_h = 6.82 - content_top

    card = _add_rounded_card(
        slide, margin_x, content_top, total_w, avail_h, theme.card_bg, theme.card_border, border_pt=1.2, radius=0.04
    )
    tbox = slide.shapes.add_textbox(
        PptxInches(margin_x + 0.40),
        PptxInches(content_top + 0.26),
        PptxInches(total_w - 0.80),
        PptxInches(avail_h - 0.52),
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
            title_pt=title_pt,
            detail_pt=detail_pt,
            line_spacing=line_sp,
            para_gap_pt=para_gap,
            max_details=5,
            first_para_override=(idx == 0),
        )

    groups.append([card.shape_id, tbox.shape_id])
    return groups


def _format_section_speaker_notes(sec: SectionItem) -> Optional[str]:
    """Combines AI speaker notes and Research Suggestion guidance into native PPTX Speaker Notes."""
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
) -> List[int]:
    """Adds a compact amber Research Suggestion callout bar at the bottom of a placeholder slide."""
    fill = "#451A03" if theme.is_dark else "#FFFBEB"
    border = "#F59E0B"
    box = _add_rounded_card(slide, left, top, width, height, fill, border, border_pt=1.25, radius=0.14)
    tf = box.text_frame
    _set_tf_margins(tf, left=0.20, right=0.20, top=0.06, bottom=0.06)
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.line_spacing = 1.15

    r1 = p.add_run()
    r1.text = "GỢI Ý TÌM SỐ LIỆU:  "
    r1.font.name = "Segoe UI"
    r1.font.size = PptxPt(12.0)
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
    r2.font.size = PptxPt(11.8)
    r2.font.color.rgb = _pptx_rgb("#FEF3C7" if theme.is_dark else "#78350F")
    return [box.shape_id]


def _render_stats_kpi_layout(
    slide,
    theme: ThemeSpec,
    sec: SectionItem,
    content_top: float,
) -> List[List[int]]:
    """Renders 2-4 aligned Hero KPI metric cards with optional bottom research suggestion bar."""
    metrics: List[KpiMetric] = list(sec.kpi_metrics or [])[:4]
    if not metrics:
        # Graceful fallback if user switched layout to stats_kpi without kpi_metrics yet
        return _render_cards_layout(slide, theme, sec.items or [], content_top)

    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = 13.333 - 2 * margin_x
    show_rs_bar = bool(sec.is_data_placeholder and sec.research_suggestion)
    rs_bar_h = 0.78 if show_rs_bar else 0.0
    avail_h = 6.82 - content_top - (rs_bar_h + 0.18 if show_rs_bar else 0.0)

    cols = len(metrics)
    gap_x = 0.28 if cols <= 3 else 0.22
    card_w = (total_w - gap_x * (cols - 1)) / max(1, cols)
    accent_cycle = [theme.primary, theme.secondary, theme.accent, theme.primary]

    # Synchronize label heights across all KPI cards
    label_pt = 17.5 if cols <= 3 else 15.5
    desc_pt = 15.0 if cols <= 3 else 14.0
    shared_label_h = _estimate_header_height(
        [m.label for m in metrics],
        avail_width_in=card_w - 0.52,
        font_pt=label_pt,
        min_h=0.52,
    )

    for idx, m in enumerate(metrics):
        left = margin_x + idx * (card_w + gap_x)
        acc = "#F59E0B" if sec.is_data_placeholder else accent_cycle[idx % len(accent_cycle)]
        border_hex = "#F59E0B" if sec.is_data_placeholder else theme.card_border
        card = _add_rounded_card(
            slide,
            left,
            content_top,
            card_w,
            avail_h,
            theme.card_bg,
            border_hex,
            border_pt=1.4 if sec.is_data_placeholder else 1.2,
            radius=0.05,
        )
        strip = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            PptxInches(left + 0.16),
            PptxInches(content_top + 0.02),
            PptxInches(card_w - 0.32),
            PptxInches(0.09),
        )
        strip.fill.solid()
        strip.fill.fore_color.rgb = _pptx_rgb(acc)
        strip.line.fill.background()

        grp_ids = [card.shape_id, strip.shape_id]

        # Optional trend pill at top
        if m.trend and m.trend.strip():
            tr_w = min(card_w - 0.50, max(1.15, len(m.trend.strip()) * 0.11 + 0.45))
            tr_fill = "#78350F" if (sec.is_data_placeholder and theme.is_dark) else (
                "#FEF3C7" if sec.is_data_placeholder else theme.badge_bg
            )
            tr_txt = "#FDE68A" if (sec.is_data_placeholder and theme.is_dark) else (
                "#B45309" if sec.is_data_placeholder else theme.badge_text
            )
            tpill = _add_pill(
                slide,
                left=left + 0.24,
                top=content_top + 0.24,
                width=tr_w,
                height=0.34,
                text=m.trend.strip(),
                fill_hex=tr_fill,
                text_hex=tr_txt,
                font_size=11.0,
            )
            grp_ids.append(tpill.shape_id)

        # Hero KPI value
        val_top = content_top + 0.72
        val_h = 1.15
        val_text = (m.value or "--").strip()
        val_pt = 42.0 if len(val_text) <= 6 else (34.0 if len(val_text) <= 10 else 26.0)
        if cols == 4:
            val_pt = max(24.0, val_pt - 5.0)
        vbox = slide.shapes.add_textbox(
            PptxInches(left + 0.24),
            PptxInches(val_top),
            PptxInches(card_w - 0.48),
            PptxInches(val_h),
        )
        tfv = vbox.text_frame
        _set_tf_margins(tfv, left=0, right=0, top=0, bottom=0)
        tfv.vertical_anchor = MSO_ANCHOR.MIDDLE
        pv = tfv.paragraphs[0]
        pv.text = val_text
        pv.font.name = "Segoe UI"
        pv.font.size = PptxPt(val_pt)
        pv.font.bold = True
        pv.font.color.rgb = _pptx_rgb(acc if not theme.is_dark else theme.accent)
        grp_ids.append(vbox.shape_id)

        # Synchronized divider
        div_y = val_top + val_h + 0.08
        divider = _add_card_header_divider(slide, theme, left + 0.24, div_y, card_w - 0.48)
        grp_ids.append(divider.shape_id)

        # Label (synchronized height across cards)
        lbl_top = div_y + 0.16
        lbox = slide.shapes.add_textbox(
            PptxInches(left + 0.24),
            PptxInches(lbl_top),
            PptxInches(card_w - 0.48),
            PptxInches(shared_label_h),
        )
        tfl = lbox.text_frame
        _set_tf_margins(tfl, left=0, right=0, top=0, bottom=0)
        tfl.vertical_anchor = MSO_ANCHOR.TOP
        pl = tfl.paragraphs[0]
        pl.text = (m.label or "").strip()
        pl.font.name = "Segoe UI"
        pl.font.size = PptxPt(label_pt)
        pl.font.bold = True
        pl.font.color.rgb = _pptx_rgb(theme.text_primary)
        pl.line_spacing = 1.16
        grp_ids.append(lbox.shape_id)

        # Description
        desc_top = lbl_top + shared_label_h + 0.12
        desc_h = max(0.8, (content_top + avail_h) - desc_top - 0.22)
        if m.description and m.description.strip():
            dbox = slide.shapes.add_textbox(
                PptxInches(left + 0.24),
                PptxInches(desc_top),
                PptxInches(card_w - 0.48),
                PptxInches(desc_h),
            )
            tfd = dbox.text_frame
            _set_tf_margins(tfd, left=0, right=0, top=0, bottom=0)
            tfd.vertical_anchor = MSO_ANCHOR.TOP
            pd = tfd.paragraphs[0]
            pd.text = m.description.strip()
            pd.font.name = "Segoe UI"
            pd.font.size = PptxPt(desc_pt)
            pd.font.color.rgb = _pptx_rgb(theme.text_secondary)
            pd.line_spacing = 1.28
            grp_ids.append(dbox.shape_id)

        groups.append(grp_ids)

    if show_rs_bar and sec.research_suggestion:
        rs_ids = _add_research_suggestion_bar(
            slide,
            theme,
            sec.research_suggestion,
            left=margin_x,
            top=content_top + avail_h + 0.16,
            width=total_w,
            height=rs_bar_h,
        )
        groups.append(rs_ids)

    return groups


def _render_chart_layout(
    slide,
    theme: ThemeSpec,
    sec: SectionItem,
    content_top: float,
) -> List[List[int]]:
    """
    Renders a native editable PowerPoint Chart (Bar / Line / Pie) on the left ~61%
    paired with structured Key Insights (and Research Suggestion callout if placeholder) on the right ~37%.
    """
    cd = sec.chart_data
    if not cd or not cd.categories or not cd.series:
        return _render_bullets_layout(slide, theme, sec.items or [], content_top)

    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = 13.333 - 2 * margin_x
    avail_h = 6.82 - content_top

    has_right_panel = bool(sec.items) or bool(sec.is_data_placeholder and sec.research_suggestion)
    gap_x = 0.28
    chart_card_w = (total_w - gap_x) * 0.615 if has_right_panel else total_w
    right_w = total_w - chart_card_w - gap_x

    # 1. Left Chart Container Card
    border_hex = "#F59E0B" if sec.is_data_placeholder else theme.card_border
    chart_card = _add_rounded_card(
        slide,
        margin_x,
        content_top,
        chart_card_w,
        avail_h,
        theme.card_bg,
        border_hex,
        border_pt=1.35 if sec.is_data_placeholder else 1.2,
        radius=0.04,
    )
    chart_grp = [chart_card.shape_id]

    chart_inner_top = content_top + 0.18
    if cd.title:
        title_str = cd.title.strip()
        if cd.unit and cd.unit.strip():
            title_str = f"{title_str} ({cd.unit.strip()})"
        ct_box = slide.shapes.add_textbox(
            PptxInches(margin_x + 0.24),
            PptxInches(chart_inner_top),
            PptxInches(chart_card_w - 0.48),
            PptxInches(0.40),
        )
        tfct = ct_box.text_frame
        _set_tf_margins(tfct, left=0, right=0, top=0, bottom=0)
        pct = tfct.paragraphs[0]
        pct.text = title_str
        pct.font.name = "Segoe UI"
        pct.font.size = PptxPt(14.5)
        pct.font.bold = True
        pct.font.color.rgb = _pptx_rgb(theme.text_primary)
        chart_grp.append(ct_box.shape_id)
        chart_inner_top += 0.42

    source_h = 0.34 if cd.source_note else 0.12
    chart_h = max(2.2, (content_top + avail_h) - chart_inner_top - source_h - 0.10)

    # Build native CategoryChartData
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
        PptxInches(margin_x + 0.18),
        PptxInches(chart_inner_top),
        PptxInches(chart_card_w - 0.36),
        PptxInches(chart_h),
        chart_data,
    )
    chart = graphic_frame.chart
    chart.has_title = False
    chart_grp.append(graphic_frame.shape_id)

    palette = [theme.primary, theme.secondary, theme.accent, "#10B981", "#EC4899", "#8B5CF6"]
    label_rgb = _pptx_rgb(theme.text_primary)
    axis_rgb = _pptx_rgb(theme.text_secondary)

    # Style series & plot
    try:
        plot = chart.plots[0]
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.show_value = True
        dl.font.name = "Segoe UI"
        dl.font.size = PptxPt(10.5)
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

    # Legend & Axes
    try:
        show_legend = cd.chart_type == "pie" or len(series_list) > 1
        chart.has_legend = show_legend
        if show_legend:
            chart.legend.position = XL_LEGEND_POSITION.BOTTOM
            chart.legend.include_in_layout = False
            chart.legend.font.name = "Segoe UI"
            chart.legend.font.size = PptxPt(11.0)
            chart.legend.font.color.rgb = label_rgb
    except Exception:
        pass

    if cd.chart_type != "pie":
        try:
            cat_ax = chart.category_axis
            cat_ax.tick_labels.font.name = "Segoe UI"
            cat_ax.tick_labels.font.size = PptxPt(11.0)
            cat_ax.tick_labels.font.color.rgb = axis_rgb
            val_ax = chart.value_axis
            val_ax.tick_labels.font.name = "Segoe UI"
            val_ax.tick_labels.font.size = PptxPt(10.5)
            val_ax.tick_labels.font.color.rgb = axis_rgb
        except Exception:
            pass

    if cd.source_note:
        src_box = slide.shapes.add_textbox(
            PptxInches(margin_x + 0.24),
            PptxInches(content_top + avail_h - 0.36),
            PptxInches(chart_card_w - 0.48),
            PptxInches(0.30),
        )
        tfs = src_box.text_frame
        _set_tf_margins(tfs, left=0, right=0, top=0, bottom=0)
        ps = tfs.paragraphs[0]
        ps.text = cd.source_note.strip()
        ps.font.name = "Segoe UI"
        ps.font.size = PptxPt(10.5)
        ps.font.italic = True
        ps.font.color.rgb = _pptx_rgb(theme.text_secondary)
        chart_grp.append(src_box.shape_id)

    groups.append(chart_grp)

    # 2. Right Key Insights & Suggestion Panel
    if has_right_panel:
        right_left = margin_x + chart_card_w + gap_x
        right_card = _add_rounded_card(
            slide,
            right_left,
            content_top,
            right_w,
            avail_h,
            theme.card_bg,
            theme.card_border,
            border_pt=1.2,
            radius=0.04,
        )
        right_grp = [right_card.shape_id]

        hdr_pill = _add_pill(
            slide,
            left=right_left + 0.24,
            top=content_top + 0.22,
            width=min(right_w - 0.48, 2.75),
            height=0.36,
            text="PHÂN TÍCH & NHẬN ĐỊNH",
            fill_hex=theme.badge_bg,
            text_hex=theme.badge_text,
            font_size=11.0,
        )
        right_grp.append(hdr_pill.shape_id)

        show_rs_box = bool(sec.is_data_placeholder and sec.research_suggestion)
        rs_h = 1.38 if show_rs_box else 0.0
        body_top = content_top + 0.72
        body_h = max(1.2, (content_top + avail_h) - body_top - (rs_h + 0.26 if show_rs_box else 0.22))

        if sec.items:
            ins_items = sec.items[:3]
            t_pt, d_pt, lsp, pgap = _compute_adaptive_sizes(
                ins_items, base_title=16.5, base_detail=14.5, per_item=False
            )
            tbox = slide.shapes.add_textbox(
                PptxInches(right_left + 0.24),
                PptxInches(body_top),
                PptxInches(right_w - 0.48),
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
                    title_pt=max(15.5, t_pt),
                    detail_pt=max(14.0, d_pt),
                    line_spacing=lsp,
                    para_gap_pt=pgap,
                    max_details=3,
                    first_para_override=(idx == 0),
                )
            right_grp.append(tbox.shape_id)

        if show_rs_box and sec.research_suggestion:
            rs = sec.research_suggestion
            rs_fill = "#451A03" if theme.is_dark else "#FFFBEB"
            rs_box = _add_rounded_card(
                slide,
                right_left + 0.20,
                content_top + avail_h - rs_h - 0.18,
                right_w - 0.40,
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
            right_grp.append(rs_box.shape_id)

        groups.append(right_grp)

    return groups


def _render_table_layout(
    slide,
    theme: ThemeSpec,
    sec: SectionItem,
    content_top: float,
) -> List[List[int]]:
    """Renders a clean, themed native PowerPoint Table with header row, zebra striping, and optional caption."""
    td = sec.table_data
    if not td or not td.headers or not td.rows:
        return _render_bullets_layout(slide, theme, sec.items or [], content_top)

    groups: List[List[int]] = []
    margin_x = 0.65
    total_w = 13.333 - 2 * margin_x
    show_rs_bar = bool(sec.is_data_placeholder and sec.research_suggestion)
    rs_h = 0.76 if show_rs_bar else 0.0
    cap_h = 0.36 if td.caption else 0.0
    avail_h = 6.82 - content_top - (cap_h + 0.10 if td.caption else 0.0) - (rs_h + 0.14 if show_rs_bar else 0.0)

    headers = td.headers[:6]
    n_cols = len(headers)
    rows_data = td.rows[:7]
    n_rows = 1 + len(rows_data)

    # Calculate comfortable table height (don't over-stretch if only 2-3 rows)
    row_h_pref = 0.68 if n_rows <= 4 else (0.58 if n_rows <= 6 else 0.50)
    table_h = min(avail_h, max(2.2, n_rows * row_h_pref + 0.12))

    tbl_shape = slide.shapes.add_table(
        n_rows,
        n_cols,
        PptxInches(margin_x),
        PptxInches(content_top),
        PptxInches(total_w),
        PptxInches(table_h),
    )
    table = tbl_shape.table

    # Proportional column widths based on max text length per column
    col_weights: List[float] = []
    for c in range(n_cols):
        max_len = max(
            [len(str(headers[c]))]
            + [len(str(r[c])) if c < len(r) else 0 for r in rows_data]
        )
        col_weights.append(max(10.0, min(42.0, float(max_len))))
    total_wt = sum(col_weights) or 1.0
    for c, wt in enumerate(col_weights):
        table.columns[c].width = PptxInches(total_w * (wt / total_wt))

    header_pt = 14.5 if n_cols <= 4 else 13.0
    cell_pt = 14.0 if (n_rows <= 5 and n_cols <= 4) else 12.8
    alt_bg = "#1E293B" if theme.is_dark else theme.badge_bg

    # Style Header Row (auto-contrast on bright dark-mode primaries like #38BDF8)
    hdr_txt_rgb = PptxRGBColor(15, 23, 42) if _is_light_hex(theme.primary) else PptxRGBColor(255, 255, 255)
    for c, h_text in enumerate(headers):
        cell = table.cell(0, c)
        cell.fill.solid()
        cell.fill.fore_color.rgb = _pptx_rgb(theme.primary)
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

    # Style Body Rows
    for r_idx, row in enumerate(rows_data):
        bg_hex = alt_bg if (r_idx % 2 == 1) else theme.card_bg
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
                (theme.accent if theme.is_dark else theme.primary) if c == 0 else theme.text_primary
            )

    groups.append([tbl_shape.shape_id])

    cur_y = content_top + table_h + 0.12
    if td.caption:
        cap_box = slide.shapes.add_textbox(
            PptxInches(margin_x),
            PptxInches(cur_y),
            PptxInches(total_w),
            PptxInches(cap_h),
        )
        tfc = cap_box.text_frame
        _set_tf_margins(tfc, left=0.04, right=0.04, top=0, bottom=0)
        pc = tfc.paragraphs[0]
        pc.text = td.caption.strip()
        pc.font.name = "Segoe UI"
        pc.font.size = PptxPt(12.0)
        pc.font.italic = True
        pc.font.color.rgb = _pptx_rgb(theme.text_secondary)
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
        )
        groups.append(rs_ids)

    return groups


def _render_timeline_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
) -> List[List[int]]:
    """Renders a horizontal progression timeline (2-5 milestones) with synced card headers."""
    if not items:
        return []
    milestones = items[:5]
    n = len(milestones)
    groups: List[List[int]] = []

    margin_x = 0.65
    total_w = 13.333 - 2 * margin_x
    gap_x = 0.24 if n <= 4 else 0.18
    card_w = (total_w - gap_x * (n - 1)) / max(1, n)
    accent_cycle = [theme.primary, theme.secondary, theme.accent]

    # Horizontal spine connecting all milestone nodes
    node_h = 0.44
    node_top = content_top + 0.08
    spine_y = node_top + node_h / 2 - 0.025
    if n > 1:
        spine_left = margin_x + card_w / 2
        spine_w = total_w - card_w
        spine = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            PptxInches(spine_left),
            PptxInches(spine_y),
            PptxInches(spine_w),
            PptxInches(0.05),
        )
        spine.fill.solid()
        spine.fill.fore_color.rgb = _pptx_rgb(theme.card_border)
        spine.line.fill.background()
        groups.append([spine.shape_id])

    card_top = node_top + node_h + 0.28
    card_h = 6.82 - card_top

    base_t = 18.0 if n <= 3 else (16.5 if n == 4 else 15.5)
    base_d = 15.5 if n <= 3 else (14.2 if n == 4 else 13.8)
    title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
        milestones, base_title=base_t, base_detail=base_d, per_item=True
    )
    shared_hdr_h = _estimate_header_height(
        [it.title for it in milestones],
        avail_width_in=card_w - 0.44,
        font_pt=title_pt,
        min_h=0.52,
    )

    for idx, item in enumerate(milestones):
        left = margin_x + idx * (card_w + gap_x)
        acc = accent_cycle[idx % len(accent_cycle)]
        node_lbl = (item.label or f"GĐ {idx + 1}").strip()
        pill_w = min(card_w - 0.16, max(1.15, len(node_lbl) * 0.115 + 0.45))
        pill_left = left + (card_w - pill_w) / 2

        node = _add_pill(
            slide,
            left=pill_left,
            top=node_top,
            width=pill_w,
            height=node_h,
            text=node_lbl.upper(),
            fill_hex=acc,
            text_hex="#FFFFFF",
            font_size=12.0,
        )
        tick = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            PptxInches(left + card_w / 2 - 0.02),
            PptxInches(node_top + node_h),
            PptxInches(0.04),
            PptxInches(0.28),
        )
        tick.fill.solid()
        tick.fill.fore_color.rgb = _pptx_rgb(acc)
        tick.line.fill.background()

        card = _add_rounded_card(
            slide, left, card_top, card_w, card_h, theme.card_bg, theme.card_border, border_pt=1.2, radius=0.05
        )
        strip = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE,
            PptxInches(left + 0.14),
            PptxInches(card_top + 0.02),
            PptxInches(card_w - 0.28),
            PptxInches(0.08),
        )
        strip.fill.solid()
        strip.fill.fore_color.rgb = _pptx_rgb(acc)
        strip.line.fill.background()

        title_top = card_top + 0.24
        t_title = slide.shapes.add_textbox(
            PptxInches(left + 0.20),
            PptxInches(title_top),
            PptxInches(card_w - 0.40),
            PptxInches(shared_hdr_h),
        )
        tft = t_title.text_frame
        _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
        tft.vertical_anchor = MSO_ANCHOR.TOP
        pt_it = tft.paragraphs[0]
        pt_it.text = (item.title or "").strip()
        pt_it.font.name = "Segoe UI"
        pt_it.font.size = PptxPt(title_pt)
        pt_it.font.bold = True
        pt_it.font.color.rgb = _pptx_rgb(theme.text_primary)
        pt_it.line_spacing = 1.15

        div_y = title_top + shared_hdr_h + 0.12
        divider = _add_card_header_divider(slide, theme, left + 0.20, div_y, card_w - 0.40)

        body_top = div_y + 0.16
        body_h = max(0.8, (card_top + card_h) - body_top - 0.22)
        t_body = slide.shapes.add_textbox(
            PptxInches(left + 0.20),
            PptxInches(body_top),
            PptxInches(card_w - 0.40),
            PptxInches(body_h),
        )
        tfb = t_body.text_frame
        _set_tf_margins(tfb, left=0.02, right=0.02, top=0.02, bottom=0.02)
        tfb.vertical_anchor = MSO_ANCHOR.TOP
        first_d = True
        for det in (item.details or [])[:4]:
            clean_det = re.sub(r"^[•\-\*\s]+", "", det.strip()).strip()
            if not clean_det:
                continue
            pd = tfb.paragraphs[0] if first_d else tfb.add_paragraph()
            pd.space_before = PptxPt(0 if first_d else para_gap * 0.7)
            pd.space_after = PptxPt(para_gap * 0.3)
            pd.line_spacing = line_sp
            first_d = False
            rb = pd.add_run()
            rb.text = "• "
            rb.font.name = "Segoe UI"
            rb.font.size = PptxPt(detail_pt)
            rb.font.bold = True
            rb.font.color.rgb = _pptx_rgb(theme.secondary)
            rd = pd.add_run()
            rd.text = clean_det
            rd.font.name = "Segoe UI"
            rd.font.size = PptxPt(detail_pt)
            rd.font.color.rgb = _pptx_rgb(theme.text_secondary if theme.is_dark else theme.text_primary)

        if item.highlight and item.highlight.strip():
            ph = tfb.paragraphs[0] if first_d else tfb.add_paragraph()
            ph.space_before = PptxPt(8)
            ph.line_spacing = 1.2
            rh = ph.add_run()
            rh.text = f"★ {item.highlight.strip()}"
            rh.font.name = "Segoe UI"
            rh.font.size = PptxPt(max(13.0, detail_pt - 0.8))
            rh.font.bold = True
            rh.font.color.rgb = _pptx_rgb(theme.accent if theme.is_dark else theme.primary)

        groups.append([
            node.shape_id,
            tick.shape_id,
            card.shape_id,
            strip.shape_id,
            t_title.shape_id,
            divider.shape_id,
            t_body.shape_id,
        ])

    return groups


def _estimate_item_visual_lines(item: SubItem, chars_per_line: int = 44) -> int:
    """Estimates visual line height of a SubItem on a 16:9 slide."""
    import math
    lines = max(1, math.ceil(len((item.title or "").strip()) / max(16, chars_per_line - 6)))
    for d in item.details or []:
        clean = (d or "").strip()
        if clean:
            lines += max(1, math.ceil(len(clean) / max(18, chars_per_line)))
    if item.highlight and item.highlight.strip():
        lines += max(2, math.ceil(len(item.highlight.strip()) / max(18, chars_per_line)) + 1)
    return lines


def _split_heavy_items(items: List[SubItem], max_details_per_part: int = 5) -> List[SubItem]:
    """Splits any single oversized SubItem (> max_details_per_part bullets) into clean continuation items."""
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
                    label=item.label if is_first else item.label,
                    title=item.title if is_first else f"{item.title} (tiếp)",
                    details=part_dets,
                    highlight=item.highlight if is_last else None,
                )
            )
    return result


def _chunk_items_for_layout(items: List[SubItem], layout: LayoutType) -> List[List[SubItem]]:
    """
    Content-Aware Auto-Pagination:
    Splits items across slides based on BOTH item count AND real visual line/character weight
    so text stays large (>= 14pt body), airy, and readable without ever cramping a slide.
    """
    # Visual data slides (chart / table / stats_kpi) always render as a single self-contained slide
    if layout in ("chart", "table", "stats_kpi"):
        return [list(items or [])[:4]]

    if not items:
        return [[]]

    # Layout-specific comfort budgets (max_items, max_visual_lines_per_slide, chars_per_line, max_details_per_item)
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

    # Special rule for cards: only allow 4 cards (2x2) when all items are concise (<= 4 lines & no heavy highlight)
    if layout == "cards" and len(normalized) >= 4:
        has_heavy_card = any(
            _estimate_item_visual_lines(it, chars_per_line=36) >= 5
            or (bool(it.highlight and it.highlight.strip()) and len(it.details or []) >= 2)
            for it in normalized
        )
        if has_heavy_card:
            max_items = 3

    # Special rule for numbered_steps: 2-3 steps render as horizontal flow columns; cap 4+ heavy steps cleanly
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

    # Anti-orphan rebalancing: avoid [3, 1] split on multi-card/column/step layouts -> rebalance to [2, 2]
    if layout in ("cards", "two_columns", "numbered_steps") and len(chunks) >= 2 and len(chunks[-1]) == 1 and len(chunks[-2]) == 3:
        moved = chunks[-2].pop()
        chunks[-1].insert(0, moved)

    return chunks or [[]]


def generate_ppt(data: LessonPlan) -> bytes:
    """
    Generates a presentation-ready 16:9 PowerPoint (.pptx) deck with:
    - True OOXML <p:bg> Slide Backgrounds (sample HD themes, solid colors, or uploaded images)
    - Per-slide style overrides (theme, font, scale, colors, align, B/I/U, transitions, animations)
    - Freeform overlay elements (textboxes, images, shapes, arrows, callouts)
    - Native PowerPoint Speaker Notes
    - Real OOXML Slide Transitions & Entrance Animations
    """
    style = data.style
    global_theme = get_theme(style.theme_id)
    global_font = style.font_family or "Segoe UI"
    overrides = data.slide_overrides or {}

    def resolve_slide_ctx(slide_key: str) -> Tuple[Optional[SlideOverride], ThemeSpec]:
        ov = overrides.get(slide_key)
        t = get_theme(ov.theme_id) if (ov and ov.theme_id) else global_theme
        return ov, t

    prs = Presentation()
    prs.slide_width = PptxInches(13.333)
    prs.slide_height = PptxInches(7.5)
    blank_layout = prs.slide_layouts[6]

    chapters = data.chapters or []
    doc_title = data.title or "KẾ HOẠCH BÀI DẠY"

    # Pre-calculate slide count for accurate footers & progress bars
    total_slides = 1  # Cover
    if style.include_toc and chapters:
        total_slides += 1
    for ch in chapters:
        if style.include_chapter_dividers:
            total_slides += 1
        for sec in ch.sections:
            resolved = _resolve_layout(sec)
            total_slides += len(_chunk_items_for_layout(sec.items, resolved))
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
            text_hex="#0F172A" if theme.accent in ("#F59E0B", "#EAB308", "#34D399", "#22D3EE") else "#FFFFFF",
            font_size=13.0,
        )
        _apply_block_offset(cover_badge, cover_offs, "cover_badge")
        cover_groups.append([cover_badge.shape_id])

    title_grp: List[int] = []
    if "cover_title" not in cover_hidden:
        title_box = s_cover.shapes.add_textbox(
            PptxInches(0.95), PptxInches(1.85), PptxInches(11.0), PptxInches(2.15)
        )
        tft = title_box.text_frame
        _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
        pt = tft.paragraphs[0]
        pt.text = doc_title
        pt.font.name = "Segoe UI"
        pt.font.size = PptxPt(46 if len(doc_title) <= 34 else 38)
        pt.font.bold = True
        pt.font.color.rgb = _pptx_rgb(cover_txt_hex)
        pt.line_spacing = 1.15
        _apply_block_offset(title_box, cover_offs, "cover_title")
        title_grp.append(title_box.shape_id)

    if "cover_divider" not in cover_hidden:
        accent_rule = s_cover.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, PptxInches(0.95), PptxInches(4.12), PptxInches(2.1), PptxInches(0.10)
        )
        accent_rule.fill.solid()
        accent_rule.fill.fore_color.rgb = _pptx_rgb(theme.accent)
        accent_rule.line.fill.background()
        _apply_block_offset(accent_rule, cover_offs, "cover_divider")
        title_grp.append(accent_rule.shape_id)
    if title_grp:
        cover_groups.append(title_grp)

    if data.subtitle and "cover_subtitle" not in cover_hidden:
        sub_box = s_cover.shapes.add_textbox(
            PptxInches(0.95), PptxInches(4.42), PptxInches(10.6), PptxInches(0.85)
        )
        tfs = sub_box.text_frame
        _set_tf_margins(tfs, left=0, right=0, top=0, bottom=0)
        ps = tfs.paragraphs[0]
        ps.text = data.subtitle
        ps.font.name = "Segoe UI"
        ps.font.size = PptxPt(21)
        ps.font.color.rgb = _pptx_rgb(cover_muted_hex)
        _apply_block_offset(sub_box, cover_offs, "cover_subtitle")
        cover_groups.append([sub_box.shape_id])

    meta_grp: List[int] = []
    if "cover_teacher" not in cover_hidden:
        teacher_box = s_cover.shapes.add_textbox(
            PptxInches(0.95), PptxInches(5.60), PptxInches(11.0), PptxInches(0.55)
        )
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
        _apply_block_offset(teacher_box, cover_offs, "cover_teacher")
        meta_grp.append(teacher_box.shape_id)

    if "cover_stats" not in cover_hidden:
        stats_box = s_cover.shapes.add_textbox(
            PptxInches(0.95), PptxInches(6.18), PptxInches(11.0), PptxInches(0.50)
        )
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
        _apply_block_offset(stats_box, cover_offs, "cover_stats")
        meta_grp.append(stats_box.shape_id)
    if meta_grp:
        cover_groups.append(meta_grp)

    _finalize_slide(s_cover, ov_cover, global_font, cover_groups, style.transition, style.animation, "auto")

    # ==========================================
    # 2. AGENDA / TABLE OF CONTENTS SLIDE
    # ==========================================
    if style.include_toc and chapters:
        slide_index += 1
        ov_toc, theme = resolve_slide_ctx("toc")
        toc_hidden = set(ov_toc.hidden_blocks or []) if ov_toc else set()
        toc_ctext = (ov_toc.custom_texts or {}) if ov_toc else {}
        toc_offs = (ov_toc.block_offsets or {}) if ov_toc else {}
        s_toc = prs.slides.add_slide(blank_layout)
        _set_slide_background(
            s_toc, theme.id, "content", ov_toc, style.custom_bg_image, style.custom_bg_color
        )
        toc_groups: List[List[int]] = []

        hdr_ids = _add_content_header(
            s_toc,
            theme,
            chapter_badge=toc_ctext.get("toc_badge", "TỔNG QUAN"),
            title_text=toc_ctext.get("toc_title", "Mục Lục Nội Dung Bài Giảng"),
            summary_text=None,
            hidden_blocks=toc_hidden,
            block_offsets=toc_offs,
            badge_key="toc_badge",
            title_key="toc_title",
        )
        if hdr_ids:
            toc_groups.append(hdr_ids)

        visible_ch = chapters[:6]
        total_ch = len(visible_ch)
        cols = total_ch if total_ch <= 3 else (2 if total_ch == 4 else 3)
        rows = 1 if total_ch <= 3 else 2
        is_single_row = rows == 1

        margin_x = 0.65
        gap_x = 0.28
        gap_y = 0.24
        top_start = 1.62
        avail_h = 6.80 - top_start
        card_w = (13.333 - 2 * margin_x - gap_x * (cols - 1)) / max(1, cols)
        card_h = (avail_h - gap_y * (rows - 1)) / rows
        accent_cycle = [theme.primary, theme.secondary, theme.accent]

        import math
        toc_cpl = 72 if cols == 1 else (34 if cols == 2 else 22)
        max_toc_visual_lines = max(
            (
                sum(max(1, math.ceil(len((s.header or "").strip()) / toc_cpl)) for s in ch.sections[: (9 if is_single_row else 6)])
                for ch in visible_ch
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
            row_indices = [i for i in range(r * cols, min(total_ch, (r + 1) * cols))]
            row_chs = [visible_ch[i] for i in row_indices]
            avail_title_w = card_w - 0.52
            shared_title_h = _estimate_header_height(
                [ch.title for ch in row_chs],
                avail_width_in=avail_title_w,
                font_pt=title_pt,
                min_h=0.58 if is_single_row else 0.44,
            )

            for c, idx in enumerate(row_indices):
                ch = visible_ch[idx]
                left = margin_x + c * (card_w + gap_x)
                top = top_start + r * (card_h + gap_y)
                acc = accent_cycle[idx % len(accent_cycle)]

                card = _add_rounded_card(
                    s_toc, left, top, card_w, card_h, theme.card_bg, theme.card_border, border_pt=1.25, radius=0.05
                )
                strip = s_toc.shapes.add_shape(
                    MSO_SHAPE.RECTANGLE,
                    PptxInches(left + 0.16),
                    PptxInches(top + 0.02),
                    PptxInches(card_w - 0.32),
                    PptxInches(0.08),
                )
                strip.fill.solid()
                strip.fill.fore_color.rgb = _pptx_rgb(acc)
                strip.line.fill.background()

                ch_pill_h = 0.40 if is_single_row else 0.34
                ch_pill = _add_pill(
                    s_toc,
                    left=left + 0.24,
                    top=top + 0.24,
                    width=1.55 if is_single_row else 1.35,
                    height=ch_pill_h,
                    text=_format_chapter_label(ch, idx).upper(),
                    fill_hex=acc,
                    text_hex="#FFFFFF",
                    font_size=12.5 if is_single_row else 11.0,
                )

                title_top = top + 0.24 + ch_pill_h + 0.12
                tbox_title = s_toc.shapes.add_textbox(
                    PptxInches(left + 0.24),
                    PptxInches(title_top),
                    PptxInches(card_w - 0.48),
                    PptxInches(shared_title_h),
                )
                tft = tbox_title.text_frame
                _set_tf_margins(tft, left=0, right=0, top=0, bottom=0)
                tft.vertical_anchor = MSO_ANCHOR.TOP
                pt_ch = tft.paragraphs[0]
                pt_ch.text = ch.title
                pt_ch.font.name = "Segoe UI"
                pt_ch.font.size = PptxPt(title_pt)
                pt_ch.font.bold = True
                pt_ch.font.color.rgb = _pptx_rgb(theme.text_primary)
                pt_ch.line_spacing = 1.15

                divider_y = title_top + shared_title_h + 0.12
                divider = _add_card_header_divider(s_toc, theme, left + 0.24, divider_y, card_w - 0.48)

                sec_top = divider_y + 0.18
                sec_h = max(0.8, (top + card_h) - sec_top - 0.22)

                tbox_secs = s_toc.shapes.add_textbox(
                    PptxInches(left + 0.24),
                    PptxInches(sec_top),
                    PptxInches(card_w - 0.48),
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
                    rn.font.size = PptxPt(sec_pt)
                    rn.font.bold = True
                    rn.font.color.rgb = _pptx_rgb(acc if not theme.is_dark else theme.accent)

                    rh = ps.add_run()
                    rh.text = (sec.header or "").strip()
                    rh.font.name = "Segoe UI"
                    rh.font.size = PptxPt(sec_pt)
                    rh.font.bold = False
                    rh.font.color.rgb = _pptx_rgb(theme.text_primary)

                toc_groups.append([
                    card.shape_id,
                    strip.shape_id,
                    ch_pill.shape_id,
                    tbox_title.shape_id,
                    divider.shape_id,
                    tbox_secs.shape_id,
                ])

        _add_footer(s_toc, theme, doc_title, slide_index, total_slides)
        _finalize_slide(s_toc, ov_toc, global_font, toc_groups, style.transition, style.animation, style.animation_trigger)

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
                    text_hex="#0F172A" if theme.accent in ("#F59E0B", "#EAB308", "#34D399", "#22D3EE") else "#FFFFFF",
                    font_size=15,
                )
                _apply_block_offset(lbl_pill, div_offs, "div_badge")
                div_groups.append([lbl_pill.shape_id])

            if "div_title" not in div_hidden:
                ch_title_box = s_div.shapes.add_textbox(
                    PptxInches(0.95), PptxInches(1.88), PptxInches(11.2), PptxInches(1.75)
                )
                tfc = ch_title_box.text_frame
                _set_tf_margins(tfc, left=0, right=0, top=0, bottom=0)
                pc = tfc.paragraphs[0]
                pc.text = ch.title
                pc.font.name = "Segoe UI"
                pc.font.size = PptxPt(44 if len(ch.title) < 38 else 36)
                pc.font.bold = True
                pc.font.color.rgb = _pptx_rgb(div_txt_hex)
                pc.line_spacing = 1.15
                _apply_block_offset(ch_title_box, div_offs, "div_title")
                div_groups.append([ch_title_box.shape_id])

            if ch.overview and "div_overview" not in div_hidden:
                ov_box = s_div.shapes.add_textbox(
                    PptxInches(0.95), PptxInches(3.75), PptxInches(10.8), PptxInches(0.95)
                )
                tfo = ov_box.text_frame
                _set_tf_margins(tfo, left=0, right=0, top=0, bottom=0)
                po = tfo.paragraphs[0]
                po.text = ch.overview
                po.font.name = "Segoe UI"
                po.font.size = PptxPt(19.5)
                po.font.color.rgb = _pptx_rgb(div_muted_hex)
                po.line_spacing = 1.25
                _apply_block_offset(ov_box, div_offs, "div_overview")
                div_groups.append([ov_box.shape_id])

            if ch.sections and "div_sections" not in div_hidden:
                sec_list_box = s_div.shapes.add_textbox(
                    PptxInches(0.95), PptxInches(4.92), PptxInches(11.2), PptxInches(1.95)
                )
                tfl = sec_list_box.text_frame
                _set_tf_margins(tfl, left=0, right=0, top=0, bottom=0)
                for s_idx, sec in enumerate(ch.sections[:5]):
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
                _apply_block_offset(sec_list_box, div_offs, "div_sections")
                div_groups.append([sec_list_box.shape_id])

            _finalize_slide(s_div, ov_div, global_font, div_groups, style.transition, style.animation, "auto")

        # 3b. Content Slides for each Section
        for sec_idx, sec in enumerate(ch.sections):
            resolved_layout = _resolve_layout(sec)
            chunks = _chunk_items_for_layout(sec.items, resolved_layout)
            sec_title_base = _format_section_title(sec)

            for chunk_idx, chunk_items in enumerate(chunks):
                slide_index += 1
                ov_sec, theme = resolve_slide_ctx(f"sec-{ch_idx}-{sec_idx}-{chunk_idx}")
                sec_hidden = set(ov_sec.hidden_blocks or []) if ov_sec else set()
                sec_ctext = (ov_sec.custom_texts or {}) if ov_sec else {}
                sec_offs = (ov_sec.block_offsets or {}) if ov_sec else {}
                s_sec = prs.slides.add_slide(blank_layout)
                _set_slide_background(
                    s_sec, theme.id, "content", ov_sec, style.custom_bg_image, style.custom_bg_color
                )

                slide_title = (
                    f"{sec_title_base} ({chunk_idx + 1}/{len(chunks)})"
                    if len(chunks) > 1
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
                )

                content_top = 2.02 if (sec.summary and chunk_idx == 0 and "sec_summary" not in sec_hidden) else 1.60

                if resolved_layout == "stats_kpi":
                    body_groups = _render_stats_kpi_layout(s_sec, theme, sec, content_top)
                elif resolved_layout == "chart":
                    body_groups = _render_chart_layout(s_sec, theme, sec, content_top)
                elif resolved_layout == "table":
                    body_groups = _render_table_layout(s_sec, theme, sec, content_top)
                elif resolved_layout == "timeline":
                    body_groups = _render_timeline_layout(s_sec, theme, chunk_items, content_top)
                elif resolved_layout == "cards":
                    body_groups = _render_cards_layout(s_sec, theme, chunk_items, content_top)
                elif resolved_layout == "numbered_steps":
                    body_groups = _render_numbered_steps_layout(s_sec, theme, chunk_items, content_top)
                elif resolved_layout == "comparison":
                    body_groups = _render_comparison_layout(s_sec, theme, chunk_items, content_top)
                elif resolved_layout == "two_columns":
                    body_groups = _render_two_columns_layout(s_sec, theme, chunk_items, content_top)
                elif resolved_layout == "highlight":
                    body_groups = _render_highlight_layout(s_sec, theme, chunk_items, sec.summary, content_top)
                else:
                    body_groups = _render_bullets_layout(s_sec, theme, chunk_items, content_top)

                all_groups = [header_ids] + body_groups
                _add_footer(s_sec, theme, doc_title, slide_index, total_slides)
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
            tfe = t_end.text_frame
            _set_tf_margins(tfe, left=0, right=0, top=0, bottom=0)
            pe = tfe.paragraphs[0]
            pe.alignment = PP_ALIGN.CENTER
            pe.text = end_ctext.get("closing_title", "CẢM ƠN ĐÃ LẮNG NGHE!")
            pe.font.name = "Segoe UI"
            pe.font.size = PptxPt(42)
            pe.font.bold = True
            pe.font.color.rgb = _pptx_rgb(end_txt_hex)
            _apply_block_offset(t_end, end_offs, "closing_title")
            end_groups.append([t_end.shape_id])

        sub_grp: List[int] = []
        if "closing_divider" not in end_hidden:
            line_end = s_end.shapes.add_shape(
                MSO_SHAPE.RECTANGLE, PptxInches(5.66), PptxInches(3.7), PptxInches(2.0), PptxInches(0.08)
            )
            line_end.fill.solid()
            line_end.fill.fore_color.rgb = _pptx_rgb(theme.accent)
            line_end.line.fill.background()
            _apply_block_offset(line_end, end_offs, "closing_divider")
            sub_grp.append(line_end.shape_id)

        if "closing_subtitle" not in end_hidden:
            sub_end1 = s_end.shapes.add_textbox(
                PptxInches(1.5), PptxInches(4.05), PptxInches(10.3), PptxInches(0.65)
            )
            tfse1 = sub_end1.text_frame
            _set_tf_margins(tfse1, left=0, right=0, top=0, bottom=0)
            pse1 = tfse1.paragraphs[0]
            pse1.alignment = PP_ALIGN.CENTER
            pse1.text = end_ctext.get("closing_subtitle", doc_title)
            pse1.font.name = "Segoe UI"
            pse1.font.size = PptxPt(20)
            pse1.font.bold = True
            pse1.font.color.rgb = _pptx_rgb(end_muted_hex)
            _apply_block_offset(sub_end1, end_offs, "closing_subtitle")
            sub_grp.append(sub_end1.shape_id)

        if "closing_meta" not in end_hidden:
            sub_end2 = s_end.shapes.add_textbox(
                PptxInches(1.5), PptxInches(4.78), PptxInches(10.3), PptxInches(0.65)
            )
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
            _apply_block_offset(sub_end2, end_offs, "closing_meta")
            sub_grp.append(sub_end2.shape_id)
        if sub_grp:
            end_groups.append(sub_grp)

        _finalize_slide(s_end, ov_end, global_font, end_groups, style.transition, style.animation, "auto")

    buffer = BytesIO()
    prs.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
