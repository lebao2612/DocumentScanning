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
from pptx.dml.color import RGBColor as PptxRGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn as pptx_qn
from pptx.util import Inches as PptxInches, Pt as PptxPt

from models.schemas import (
    AnimationTrigger,
    AnimationType,
    ChapterItem,
    LayoutType,
    LessonPlan,
    OverlayElement,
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


def _format_section_title(sec: SectionItem) -> str:
    header = (sec.header or "").strip()
    num = (sec.numbering or "").strip().rstrip(".")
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
        return sec.layout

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
                    r_s = p_s.add_run(f"▸  {_format_section_title(sec)}")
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
) -> None:
    """
    Sets a true OOXML <p:bg> Slide Background (never a clickable foreground Picture shape!)
    supporting solid custom colors, uploaded custom images, or theme HD backgrounds.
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
        return

    # Priority 2: Per-slide uploaded image -> Priority 3: Global uploaded image -> Priority 4: Theme PNG
    custom_bytes = _decode_data_url_image(override.custom_bg_image if override else None)
    if not custom_bytes and global_custom_bg_image:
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

    # Native PowerPoint Speaker Notes
    if override and override.speaker_notes and override.speaker_notes.strip():
        notes_slide = slide.notes_slide
        if notes_slide.notes_text_frame is not None:
            notes_slide.notes_text_frame.text = override.speaker_notes.strip()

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
        r_b.text = "▸  "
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


def _add_content_header(
    slide,
    theme: ThemeSpec,
    chapter_badge: str,
    title_text: str,
    summary_text: Optional[str],
) -> List[int]:
    """Adds breadcrumb pill, bold section heading, and optional 1-line summary. Returns animated shape IDs."""
    ids: List[int] = []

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
    ids.append(pill.shape_id)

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
    ids.append(title_box.shape_id)

    if summary_text:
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

    if n <= 3:
        cols = max(1, n)
        rows = 1
        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            items, base_title=20.0, base_detail=17.0, dense_threshold=220, very_dense_threshold=340
        )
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
        avail_title_w = card_w - 0.44 - 0.68 - 0.14
        hdr_h = _estimate_header_height(
            [it.title for it in row_items],
            avail_width_in=avail_title_w,
            font_pt=title_pt,
            min_h=0.52 if rows == 1 else 0.44,
        )

        # Footer highlight height: uniform across entire row if any card in row has highlight
        row_hl_texts = [it.highlight.strip() for it in row_items if it.highlight and it.highlight.strip()]
        if row_hl_texts and rows == 1:
            max_hl_len = max(len(t) for t in row_hl_texts)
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
            hdr_top = top + 0.22
            badge_w = 0.68
            badge_h = 0.40 if rows == 1 else 0.36
            badge = _add_pill(
                slide,
                left=left + 0.22,
                top=hdr_top + (hdr_h - badge_h) / 2,
                width=badge_w,
                height=badge_h,
                text=_normalize_badge_label(item, idx),
                fill_hex=accent_c,
                text_hex="#FFFFFF",
                font_size=13 if rows == 1 else 12,
            )

            title_box = slide.shapes.add_textbox(
                PptxInches(left + 0.22 + badge_w + 0.14),
                PptxInches(hdr_top),
                PptxInches(card_w - 0.44 - badge_w - 0.14),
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
                PptxInches(left + 0.24),
                PptxInches(body_top),
                PptxInches(card_w - 0.48),
                PptxInches(body_h),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = MSO_ANCHOR.TOP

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
                rb.text = "▸  "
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
    """Renders ordered sequential steps with uniform badge sizes, equal heights, and shared typography."""
    groups: List[List[int]] = []
    n = len(items)
    avail_h = 6.82 - content_top
    margin_x = 0.65
    total_w = 13.333 - 2 * margin_x

    if n <= 4:
        gap_y = 0.20
        step_h = (avail_h - gap_y * (n - 1)) / max(1, n)
        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            items, base_title=20.0, base_detail=16.5
        )
        for idx, item in enumerate(items):
            top = content_top + idx * (step_h + gap_y)
            card = _add_rounded_card(
                slide, margin_x, top, total_w, step_h, theme.card_bg, theme.card_border, border_pt=1.0, radius=0.08
            )
            num_badge = _add_pill(
                slide,
                left=margin_x + 0.24,
                top=top + (step_h - 0.64) / 2,
                width=0.76,
                height=0.64,
                text=_normalize_badge_label(item, idx),
                fill_hex=theme.primary if idx % 2 == 0 else theme.secondary,
                text_hex="#FFFFFF",
                font_size=17,
            )
            tbox = slide.shapes.add_textbox(
                PptxInches(margin_x + 1.20),
                PptxInches(top + 0.10),
                PptxInches(total_w - 1.44),
                PptxInches(step_h - 0.20),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            item_clean = SubItem(label=None, title=item.title, details=item.details, highlight=item.highlight)
            _populate_item_text(
                tf, item_clean, theme, title_pt=title_pt, detail_pt=detail_pt, line_spacing=line_sp, para_gap_pt=para_gap * 0.6, max_details=3
            )
            groups.append([card.shape_id, num_badge.shape_id, tbox.shape_id])
    else:
        cols = 2
        rows = (n + 1) // 2
        gap_x = 0.28
        gap_y = 0.20
        card_w = (total_w - gap_x) / 2
        card_h = (avail_h - gap_y * (rows - 1)) / rows
        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            items, base_title=18.0, base_detail=15.0
        )
        for idx, item in enumerate(items):
            r = idx // cols
            c = idx % cols
            left = margin_x + c * (card_w + gap_x)
            top = content_top + r * (card_h + gap_y)
            card = _add_rounded_card(
                slide, left, top, card_w, card_h, theme.card_bg, theme.card_border, border_pt=1.0, radius=0.08
            )
            num_badge = _add_pill(
                slide,
                left=left + 0.20,
                top=top + (card_h - 0.58) / 2,
                width=0.68,
                height=0.58,
                text=_normalize_badge_label(item, idx),
                fill_hex=theme.primary if idx % 2 == 0 else theme.secondary,
                text_hex="#FFFFFF",
                font_size=16,
            )
            tbox = slide.shapes.add_textbox(
                PptxInches(left + 1.06),
                PptxInches(top + 0.08),
                PptxInches(card_w - 1.26),
                PptxInches(card_h - 0.16),
            )
            tf = tbox.text_frame
            _set_tf_margins(tf, left=0.02, right=0.02, top=0.02, bottom=0.02)
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            item_clean = SubItem(label=None, title=item.title, details=item.details, highlight=item.highlight)
            _populate_item_text(
                tf, item_clean, theme, title_pt=title_pt, detail_pt=detail_pt, line_spacing=line_sp, para_gap_pt=para_gap * 0.5, max_details=2
            )
            groups.append([card.shape_id, num_badge.shape_id, tbox.shape_id])

    return groups


def _render_comparison_layout(
    slide,
    theme: ThemeSpec,
    items: List[SubItem],
    content_top: float,
) -> List[List[int]]:
    """Side-by-side 2-column comparison cards with strict top-aligned body & equal footer zones."""
    groups: List[List[int]] = []
    avail_h = 6.82 - content_top
    margin_x = 0.65
    gap_x = 0.36
    col_w = (13.333 - 2 * margin_x - gap_x) / 2
    header_colors = [theme.primary, theme.secondary]
    pair = items[:2]
    hdr_pt, body_pt, line_sp, para_gap = _compute_adaptive_sizes(
        pair, base_title=20.0, base_detail=17.5, dense_threshold=220, very_dense_threshold=340
    )

    hl_texts = [it.highlight.strip() for it in pair if it.highlight and it.highlight.strip()]
    row_hl_h = (1.10 if max(len(t) for t in hl_texts) > 68 else 0.90) if hl_texts else 0.0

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
        tfb.vertical_anchor = MSO_ANCHOR.TOP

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
                font_pt=14.5,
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
    col_w = (13.333 - 2 * margin_x - gap_x) / 2

    mid = (len(items) + 1) // 2
    columns = [items[:mid], items[mid:]]
    both_single = all(len(c) == 1 for c in columns if c)
    max_col_items = max((len(c) for c in columns), default=1)

    base_t = 21.5 if both_single else (18.5 if max_col_items == 2 else 16.0)
    base_d = 18.0 if both_single else (15.5 if max_col_items == 2 else 13.8)
    # Shared font size computed across BOTH columns so left & right match identically
    title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
        items,
        base_title=base_t,
        base_detail=base_d,
        dense_threshold=240,
        very_dense_threshold=380,
        per_item=both_single,
    )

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
            tf.vertical_anchor = MSO_ANCHOR.TOP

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
                rb.text = "▸  "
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
                    font_pt=14.5,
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
        title_pt, detail_pt, line_sp, para_gap = _compute_adaptive_sizes(
            items[:2], base_title=20.5, base_detail=17.0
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
    if not items:
        return [[]]

    # Layout-specific comfort budgets (max_items, max_visual_lines_per_slide, chars_per_line, max_details_per_item)
    budgets = {
        "cards": (4, 16, 34, 4),
        "numbered_steps": (6, 15, 48, 3),
        "comparison": (2, 16, 40, 5),
        "two_columns": (4, 14, 40, 5),
        "highlight": (2, 12, 42, 4),
        "bullets": (4, 11, 68, 5),
        "auto": (4, 12, 52, 5),
    }
    max_items, max_lines, cpl, max_dets = budgets.get(layout, (4, 12, 52, 5))

    normalized = _split_heavy_items(items, max_details_per_part=max_dets)

    # Special rule for cards: only allow 4 cards (2x2) when all items are concise (<= 4 lines & no heavy highlight)
    if layout == "cards" and len(normalized) >= 4:
        has_heavy_card = any(
            _estimate_item_visual_lines(it, chars_per_line=34) >= 6
            or (bool(it.highlight and it.highlight.strip()) and len(it.details or []) >= 2)
            for it in normalized
        )
        if has_heavy_card:
            max_items = 3

    # Special rule for numbered_steps: if steps have multi-line details, cap at 4 per slide
    if layout == "numbered_steps":
        avg_lines = sum(_estimate_item_visual_lines(it, chars_per_line=48) for it in normalized) / max(1, len(normalized))
        if avg_lines >= 3.2:
            max_items = 4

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
    s_cover = prs.slides.add_slide(blank_layout)
    _set_slide_background(s_cover, theme.id, "cover", ov_cover, style.custom_bg_image)

    cover_groups: List[List[int]] = []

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
    cover_groups.append([cover_badge.shape_id])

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
    pt.font.color.rgb = _pptx_rgb(theme.cover_text)
    pt.line_spacing = 1.15

    accent_rule = s_cover.shapes.add_shape(
        MSO_SHAPE.RECTANGLE, PptxInches(0.95), PptxInches(4.12), PptxInches(2.1), PptxInches(0.10)
    )
    accent_rule.fill.solid()
    accent_rule.fill.fore_color.rgb = _pptx_rgb(theme.accent)
    accent_rule.line.fill.background()
    cover_groups.append([title_box.shape_id, accent_rule.shape_id])

    if data.subtitle:
        sub_box = s_cover.shapes.add_textbox(
            PptxInches(0.95), PptxInches(4.42), PptxInches(10.6), PptxInches(0.85)
        )
        tfs = sub_box.text_frame
        _set_tf_margins(tfs, left=0, right=0, top=0, bottom=0)
        ps = tfs.paragraphs[0]
        ps.text = data.subtitle
        ps.font.name = "Segoe UI"
        ps.font.size = PptxPt(21)
        ps.font.color.rgb = _pptx_rgb(theme.cover_muted)
        cover_groups.append([sub_box.shape_id])

    meta_box = s_cover.shapes.add_textbox(
        PptxInches(0.95), PptxInches(5.60), PptxInches(11.0), PptxInches(1.15)
    )
    tfm = meta_box.text_frame
    _set_tf_margins(tfm, left=0, right=0, top=0, bottom=0)
    pm1 = tfm.paragraphs[0]
    pm1.text = f"Người trình bày:  {data.teacher_name or 'Giáo viên / Giảng viên'}"
    pm1.font.name = "Segoe UI"
    pm1.font.size = PptxPt(18.5)
    pm1.font.bold = True
    pm1.font.color.rgb = _pptx_rgb(theme.cover_text)

    pm2 = tfm.add_paragraph()
    pm2.space_before = PptxPt(7)
    sec_total = sum(len(c.sections) for c in chapters)
    pm2.text = f"{len(chapters)} Chương  •  {sec_total} Mục nội dung chính"
    pm2.font.name = "Segoe UI"
    pm2.font.size = PptxPt(15.5)
    pm2.font.color.rgb = _pptx_rgb(theme.cover_muted)
    cover_groups.append([meta_box.shape_id])

    _finalize_slide(s_cover, ov_cover, global_font, cover_groups, style.transition, style.animation, "auto")

    # ==========================================
    # 2. AGENDA / TABLE OF CONTENTS SLIDE
    # ==========================================
    if style.include_toc and chapters:
        slide_index += 1
        ov_toc, theme = resolve_slide_ctx("toc")
        s_toc = prs.slides.add_slide(blank_layout)
        _set_slide_background(s_toc, theme.id, "content", ov_toc, style.custom_bg_image)
        toc_groups: List[List[int]] = []

        hdr_ids = _add_content_header(
            s_toc,
            theme,
            chapter_badge="TỔNG QUAN",
            title_text="Mục Lục Nội Dung Bài Giảng",
            summary_text=None,
        )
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

        title_pt = (19.5 if cols == 3 else 22.0) if is_single_row else 16.5
        sec_pt = (15.0 if cols == 3 else 16.5) if is_single_row else 13.0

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

                for s_idx, sec in enumerate(ch.sections[:5]):
                    ps = tfs.paragraphs[0] if s_idx == 0 else tfs.add_paragraph()
                    ps.space_before = PptxPt(0 if s_idx == 0 else (11 if is_single_row else 5))
                    ps.space_after = PptxPt(2)
                    ps.line_spacing = 1.24

                    num_lbl = (sec.numbering or f"{s_idx + 1}").strip().rstrip(".")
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
            s_div = prs.slides.add_slide(blank_layout)
            _set_slide_background(s_div, theme.id, "divider", ov_div, style.custom_bg_image)
            div_groups: List[List[int]] = []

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
            div_groups.append([lbl_pill.shape_id])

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
            pc.font.color.rgb = _pptx_rgb(theme.cover_text)
            pc.line_spacing = 1.15
            div_groups.append([ch_title_box.shape_id])

            if ch.overview:
                ov_box = s_div.shapes.add_textbox(
                    PptxInches(0.95), PptxInches(3.75), PptxInches(10.8), PptxInches(0.95)
                )
                tfo = ov_box.text_frame
                _set_tf_margins(tfo, left=0, right=0, top=0, bottom=0)
                po = tfo.paragraphs[0]
                po.text = ch.overview
                po.font.name = "Segoe UI"
                po.font.size = PptxPt(19.5)
                po.font.color.rgb = _pptx_rgb(theme.cover_muted)
                po.line_spacing = 1.25
                div_groups.append([ov_box.shape_id])

            if ch.sections:
                sec_list_box = s_div.shapes.add_textbox(
                    PptxInches(0.95), PptxInches(4.92), PptxInches(11.2), PptxInches(1.95)
                )
                tfl = sec_list_box.text_frame
                _set_tf_margins(tfl, left=0, right=0, top=0, bottom=0)
                for s_idx, sec in enumerate(ch.sections[:5]):
                    ps = tfl.paragraphs[0] if s_idx == 0 else tfl.add_paragraph()
                    ps.space_before = PptxPt(10 if s_idx > 0 else 0)
                    r_arr = ps.add_run()
                    r_arr.text = "▸   "
                    r_arr.font.name = "Segoe UI"
                    r_arr.font.size = PptxPt(18)
                    r_arr.font.bold = True
                    r_arr.font.color.rgb = _pptx_rgb(theme.accent)
                    r_txt = ps.add_run()
                    r_txt.text = _format_section_title(sec)
                    r_txt.font.name = "Segoe UI"
                    r_txt.font.size = PptxPt(18)
                    r_txt.font.bold = True
                    r_txt.font.color.rgb = _pptx_rgb(theme.cover_text)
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
                s_sec = prs.slides.add_slide(blank_layout)
                _set_slide_background(s_sec, theme.id, "content", ov_sec, style.custom_bg_image)

                slide_title = (
                    f"{sec_title_base} ({chunk_idx + 1}/{len(chunks)})"
                    if len(chunks) > 1
                    else sec_title_base
                )
                header_ids = _add_content_header(
                    s_sec,
                    theme,
                    chapter_badge=f"{ch_label} • {_truncate_words(ch.title, 34)}",
                    title_text=slide_title,
                    summary_text=sec.summary if chunk_idx == 0 else None,
                )

                content_top = 2.02 if (sec.summary and chunk_idx == 0) else 1.60

                if resolved_layout == "cards":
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
                _finalize_slide(s_sec, ov_sec, global_font, all_groups, style.transition, style.animation, style.animation_trigger)

    # ==========================================
    # 4. CLOSING / THANK YOU SLIDE
    # ==========================================
    if style.include_closing:
        slide_index += 1
        ov_end, theme = resolve_slide_ctx("closing")
        s_end = prs.slides.add_slide(blank_layout)
        _set_slide_background(s_end, theme.id, "closing", ov_end, style.custom_bg_image)
        end_groups: List[List[int]] = []

        t_end = s_end.shapes.add_textbox(
            PptxInches(1.2), PptxInches(2.2), PptxInches(10.9), PptxInches(1.4)
        )
        tfe = t_end.text_frame
        _set_tf_margins(tfe, left=0, right=0, top=0, bottom=0)
        pe = tfe.paragraphs[0]
        pe.alignment = PP_ALIGN.CENTER
        pe.text = "CẢM ƠN ĐÃ LẮNG NGHE!"
        pe.font.name = "Segoe UI"
        pe.font.size = PptxPt(42)
        pe.font.bold = True
        pe.font.color.rgb = _pptx_rgb(theme.cover_text)
        end_groups.append([t_end.shape_id])

        line_end = s_end.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, PptxInches(5.66), PptxInches(3.7), PptxInches(2.0), PptxInches(0.08)
        )
        line_end.fill.solid()
        line_end.fill.fore_color.rgb = _pptx_rgb(theme.accent)
        line_end.line.fill.background()

        sub_end = s_end.shapes.add_textbox(
            PptxInches(1.5), PptxInches(4.05), PptxInches(10.3), PptxInches(1.4)
        )
        tfse = sub_end.text_frame
        _set_tf_margins(tfse, left=0, right=0, top=0, bottom=0)
        pse1 = tfse.paragraphs[0]
        pse1.alignment = PP_ALIGN.CENTER
        pse1.text = doc_title
        pse1.font.name = "Segoe UI"
        pse1.font.size = PptxPt(20)
        pse1.font.bold = True
        pse1.font.color.rgb = _pptx_rgb(theme.cover_muted)

        pse2 = tfse.add_paragraph()
        pse2.alignment = PP_ALIGN.CENTER
        pse2.space_before = PptxPt(10)
        pse2.text = "  •  ".join(
            filter(None, [data.teacher_name, data.subject, "Hỏi & Đáp (Q&A)"])
        )
        pse2.font.name = "Segoe UI"
        pse2.font.size = PptxPt(14)
        pse2.font.color.rgb = _pptx_rgb(theme.cover_muted)
        end_groups.append([line_end.shape_id, sub_end.shape_id])

        _finalize_slide(s_end, ov_end, global_font, end_groups, style.transition, style.animation, "auto")

    buffer = BytesIO()
    prs.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()
