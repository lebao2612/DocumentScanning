"""
Universal Conversion Rule Engine & Deterministic Post-Processor.

Enforces the generalized rules documented in:
- backend/rules/universal_conversion_rules.md
- backend/rules/slide_generation_rules.md
- backend/rules/research_deck_rules.md
- backend/rules/docx_generation_rules.md

Runs after AI scanning/optimization and before PPTX/DOCX export so every LessonPlan
satisfies clean hierarchy, numbering, vertical-bullet hygiene, table/chart integrity,
and layout consistency regardless of input source (images, PDF, DOCX, MCP, manual edits).
"""

import re
from typing import Dict, List, Optional, Tuple

from models.schemas import (
    ChapterItem,
    ChartData,
    LessonPlan,
    SectionItem,
    SubItem,
    TableData,
)

_ROMAN_NUMERALS = ["I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII"]
_INLINE_BULLET_SPLIT_RE = re.compile(r"\s+[•▪●]\s+")
_SINGLE_CHAPTER_TITLE_RE = re.compile(r"^\s*(chương|chuong|chapter)\s+(\d+|[ivxlcdm]+)\b", re.IGNORECASE)
_CHAPTER_LABEL_RE = re.compile(r"^\s*(chương|chuong|chapter)\s+(\d+|[ivxlcdm]+)\s*$", re.IGNORECASE)


def clean_section_numbering(raw_num: Optional[str], fallback_idx: Optional[int] = None) -> str:
    """Strips redundant Roman compound prefixes like 'I.1', 'II.3' -> '1', '3'."""
    cleaned = (raw_num or "").strip().rstrip(".").strip()
    if not cleaned:
        return f"{fallback_idx + 1}" if fallback_idx is not None else ""
    m = re.match(r"^[IVXLCDM]+\.\s*(\d+)$", cleaned, re.IGNORECASE)
    if m:
        return m.group(1)
    return cleaned


def strip_duplicate_numbering_from_header(numbering: Optional[str], header: str) -> str:
    """Removes leading numbering prefix duplicated inside section.header."""
    h = (header or "").strip()
    if not h or not numbering:
        return h
    num = re.escape(numbering.strip().rstrip("."))
    # Matches e.g. "I. Nguồn gốc", "I: Nguồn gốc", "1) Nguồn gốc", "I.1. Nguồn gốc"
    cleaned = re.sub(rf"^(?:[IVXLCDM]+\.)?{num}\s*[\.\):\-–]\s*", "", h, flags=re.IGNORECASE).strip()
    return cleaned or h


def split_inline_bullets(details: List[str]) -> List[str]:
    """
    Enforces the Strict Vertical Bullets rule:
    Splits accidental multi-bullet lines packed with ' • ' into individual clean lines,
    while stripping leading bullet glyphs so renderers add uniform bullets.
    """
    out: List[str] = []
    for raw in details or []:
        text = (raw or "").strip()
        if not text:
            continue
        # Remove leading bullet marker before checking internal bullet separators
        text = re.sub(r"^[•▪●\-\*\u2022]+\s*", "", text).strip()
        if not text:
            continue
        if _INLINE_BULLET_SPLIT_RE.search(text):
            parts = [p.strip() for p in _INLINE_BULLET_SPLIT_RE.split(text) if p and p.strip()]
            out.extend(parts)
        else:
            out.append(text)
    return out


def _normalize_table_data(td: Optional[TableData]) -> Optional[TableData]:
    if not td:
        return None
    headers = [str(h or "").strip() for h in (td.headers or []) if str(h or "").strip()]
    if not headers:
        return None
    n_cols = len(headers)
    norm_rows: List[List[str]] = []
    for row in td.rows or []:
        cells = [str(c or "").strip() for c in (row or [])]
        if not any(cells):
            continue
        if len(cells) < n_cols:
            cells.extend([""] * (n_cols - len(cells)))
        elif len(cells) > n_cols:
            cells = cells[:n_cols]
        norm_rows.append(cells)
    return TableData(headers=headers, rows=norm_rows, caption=(td.caption or "").strip() or None)


def _normalize_chart_data(cd: Optional[ChartData]) -> Optional[ChartData]:
    if not cd:
        return None
    cats = [str(c or "").strip() for c in (cd.categories or []) if str(c or "").strip()]
    if not cats or not cd.series:
        return None
    norm_series = []
    for idx, ser in enumerate(cd.series):
        vals: List[float] = []
        for raw_v in (ser.values or [])[: len(cats)]:
            try:
                vals.append(float(raw_v))
            except (TypeError, ValueError):
                vals.append(0.0)
        while len(vals) < len(cats):
            vals.append(0.0)
        norm_series.append(
            ser.model_copy(update={"name": (ser.name or f"Chuỗi {idx + 1}").strip(), "values": vals})
        )
    return cd.model_copy(
        update={
            "categories": cats,
            "series": norm_series,
            "title": (cd.title or "").strip() or None,
            "unit": (cd.unit or "").strip() or None,
            "source_note": (cd.source_note or "").strip() or None,
        }
    )


def _fix_single_chapter_faithfulness(plan: LessonPlan) -> None:
    """
    Prevents AI from hallucinating 'Chương 1', 'Chương 2' when the overall document title
    already states a single chapter (e.g. 'Chương 1: Khái niệm Triết học...') and chapters
    represent major parts I, II, III inside that single chapter.
    """
    if not plan.title or len(plan.chapters) < 2:
        return
    if not _SINGLE_CHAPTER_TITLE_RE.match(plan.title.strip()):
        return
    all_fake_chapters = all(
        bool(ch.chapter_number and _CHAPTER_LABEL_RE.match(ch.chapter_number.strip()))
        for ch in plan.chapters
    )
    if not all_fake_chapters:
        return
    for idx, ch in enumerate(plan.chapters):
        roman = _ROMAN_NUMERALS[idx] if idx < len(_ROMAN_NUMERALS) else str(idx + 1)
        ch.chapter_number = f"Mục {roman}"


def _normalize_section(sec: SectionItem, ch_is_muc: bool, sec_idx: int) -> SectionItem:
    cleaned_num = clean_section_numbering(sec.numbering)
    if not cleaned_num:
        cleaned_num = (
            str(sec_idx + 1)
            if ch_is_muc
            else (_ROMAN_NUMERALS[sec_idx] if sec_idx < len(_ROMAN_NUMERALS) else str(sec_idx + 1))
        )
    cleaned_header = strip_duplicate_numbering_from_header(cleaned_num, sec.header or "") or "Nội dung chính"

    norm_items: List[SubItem] = []
    for item in sec.items or []:
        title = (item.title or "").strip()
        dets = split_inline_bullets(item.details or [])
        hl = (item.highlight or "").strip() or None
        if not title and not dets and not hl:
            continue
        if not title and dets:
            title = dets.pop(0)
        norm_items.append(
            SubItem(
                label=(item.label or "").strip() or None,
                title=title,
                details=dets,
                highlight=hl,
            )
        )

    norm_table = _normalize_table_data(sec.table_data)
    norm_chart = _normalize_chart_data(sec.chart_data)
    norm_kpis = [
        k.model_copy(
            update={
                "value": (k.value or "--").strip(),
                "label": (k.label or "").strip(),
                "trend": (k.trend or "").strip() or None,
                "description": (k.description or "").strip() or None,
            }
        )
        for k in (sec.kpi_metrics or [])
        if (k.value or k.label)
    ]

    layout = sec.layout or "auto"
    if layout == "chart" and not norm_chart:
        layout = "cards" if len(norm_items) >= 2 else "bullets"
    elif layout == "table" and not norm_table:
        layout = "two_columns" if len(norm_items) >= 2 else "bullets"
    elif layout == "stats_kpi" and not norm_kpis:
        layout = "cards" if len(norm_items) >= 2 else "bullets"

    return sec.model_copy(
        update={
            "numbering": cleaned_num,
            "header": cleaned_header,
            "layout": layout,
            "summary": (sec.summary or "").strip() or None,
            "items": norm_items,
            "chart_data": norm_chart,
            "table_data": norm_table,
            "kpi_metrics": norm_kpis,
            "speaker_notes": (sec.speaker_notes or "").strip() or None,
        }
    )


def normalize_lesson_plan(plan: LessonPlan, fix_numbering: bool = True) -> LessonPlan:
    """
    Returns a deterministically cleaned copy of a LessonPlan that adheres to all
    universal DOCX & PPTX conversion rules without mutating the caller's object.
    """
    copy = plan.model_copy(deep=True)
    if fix_numbering:
        _fix_single_chapter_faithfulness(copy)

    cleaned_chapters: List[ChapterItem] = []
    for ch_idx, ch in enumerate(copy.chapters or []):
        ch_num = (ch.chapter_number or "").strip() or f"Phần {ch_idx + 1}"
        ch_is_muc = ch_num.lower().startswith(("mục", "muc", "phần", "phan"))
        norm_secs: List[SectionItem] = []
        for s_idx, sec in enumerate(ch.sections or []):
            ns = _normalize_section(sec, ch_is_muc=ch_is_muc, sec_idx=s_idx)
            # Keep sections that have at least one content payload
            if ns.items or ns.chart_data or ns.table_data or ns.kpi_metrics or ns.header:
                norm_secs.append(ns)
        cleaned_chapters.append(
            ch.model_copy(
                update={
                    "chapter_number": ch_num,
                    "title": (ch.title or "").strip() or f"Nội dung {ch_idx + 1}",
                    "overview": (ch.overview or "").strip() or None,
                    "sections": norm_secs,
                }
            )
        )

    copy.chapters = cleaned_chapters
    return copy


def audit_lesson_plan(plan: LessonPlan) -> Dict:
    """
    Audits a LessonPlan against universal DOCX & PPTX conversion rules and returns
    structured diagnostics (slide count estimate, layout diversity, placeholders, warnings).
    """
    warnings: List[str] = []
    layout_counts: Dict[str, int] = {}
    placeholder_count = 0
    total_sections = 0
    total_items = 0
    inline_bullet_violations = 0
    compound_numbering_violations = 0

    for ch_idx, ch in enumerate(plan.chapters or []):
        if not ch.sections:
            warnings.append(f"Chương {ch_idx + 1} ('{ch.title}') đang không có mục nội dung nào.")
        for s_idx, sec in enumerate(ch.sections or []):
            total_sections += 1
            layout = sec.layout or "auto"
            layout_counts[layout] = layout_counts.get(layout, 0) + 1

            if sec.is_data_placeholder:
                placeholder_count += 1
                if not sec.research_suggestion:
                    warnings.append(
                        f"Mục '{sec.header}' đánh dấu Slide mẫu nhưng thiếu research_suggestion."
                    )

            if sec.numbering and re.match(r"^[IVXLCDM]+\.\s*\d+$", sec.numbering.strip(), re.IGNORECASE):
                compound_numbering_violations += 1

            if sec.layout == "comparison" and len(sec.items or []) != 2:
                warnings.append(
                    f"Mục '{sec.header}' dùng layout comparison nhưng có {len(sec.items or [])} mục (khuyên dùng đúng 2 mục song song)."
                )

            for it in sec.items or []:
                total_items += 1
                for d in it.details or []:
                    if _INLINE_BULLET_SPLIT_RE.search(d or ""):
                        inline_bullet_violations += 1

    if inline_bullet_violations > 0:
        warnings.append(
            f"Phát hiện {inline_bullet_violations} dòng gộp nhiều ý bằng dấu '•' (sẽ tự động tách thành từng dòng dọc khi chuẩn hóa)."
        )
    if compound_numbering_violations > 0:
        warnings.append(
            f"Phát hiện {compound_numbering_violations} mục dùng số ghép kiểu 'I.1' (sẽ tự động rút gọn thành số đơn)."
        )

    return {
        "valid": len(warnings) == 0,
        "chapters_count": len(plan.chapters or []),
        "sections_count": total_sections,
        "items_count": total_items,
        "placeholders_count": placeholder_count,
        "layout_distribution": layout_counts,
        "warnings": warnings,
    }
