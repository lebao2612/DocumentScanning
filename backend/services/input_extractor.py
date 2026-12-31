"""
Unified multi-format document input extractor supporting:
- Images (.png, .jpg, .jpeg, .webp, .bmp, .tif, .tiff)
- PDF documents (.pdf): hybrid digital-text extraction + scanned-page rendering via PyMuPDF
- Word documents (.docx): ordered extraction of headings, paragraphs, bullets, and tables
- Plain text / Markdown (.txt, .md)
"""

from dataclasses import dataclass, field
from io import BytesIO
import logging
from pathlib import Path
import re
from typing import List, Optional, Set, Tuple

from docx import Document as DocxDocument
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table as DocxTable
from docx.text.paragraph import Paragraph as DocxParagraph
import pymupdf
from PIL import Image

logger = logging.getLogger(__name__)

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
DOC_EXTS = {".pdf", ".docx", ".txt", ".md"}
ALL_SUPPORTED_EXTS = IMAGE_EXTS | DOC_EXTS

MAX_RENDERED_PDF_PAGES = 20
MAX_TEXT_PDF_PAGES = 80
MIN_DIGITAL_TEXT_CHARS = 80


@dataclass
class ExtractedInput:
    text_blocks: List[str] = field(default_factory=list)
    images: List[Image.Image] = field(default_factory=list)
    source_summary: List[str] = field(default_factory=list)

    @property
    def has_content(self) -> bool:
        return bool(self.text_blocks or self.images)


def parse_page_range(page_range: Optional[str], total_pages: int) -> List[int]:
    """
    Parses a 1-indexed page range string such as '1-20', '3, 5-12, 18' into sorted 0-indexed page numbers.
    Returns all pages [0..total_pages-1] if page_range is empty or None.
    """
    if total_pages <= 0:
        return []
    if not page_range or not page_range.strip():
        return list(range(total_pages))

    selected: Set[int] = set()
    cleaned = page_range.strip().replace(";", ",")
    for part in cleaned.split(","):
        token = part.strip()
        if not token:
            continue
        if "-" in token:
            bounds = token.split("-", 1)
            try:
                start = int(bounds[0].strip()) if bounds[0].strip() else 1
                end = int(bounds[1].strip()) if bounds[1].strip() else total_pages
            except ValueError:
                raise ValueError(
                    f"Khoảng trang không hợp lệ: '{token}'. Ví dụ đúng: '1-20' hoặc '3, 5-12'."
                )
            if start > end:
                start, end = end, start
            for p in range(max(1, start), min(total_pages, end) + 1):
                selected.add(p - 1)
        else:
            try:
                p = int(token)
            except ValueError:
                raise ValueError(
                    f"Số trang không hợp lệ: '{token}'. Ví dụ đúng: '1-20' hoặc '3, 5-12'."
                )
            if 1 <= p <= total_pages:
                selected.add(p - 1)

    if not selected:
        raise ValueError(
            f"Khoảng trang '{page_range}' không khớp trang nào (tài liệu PDF có {total_pages} trang)."
        )
    return sorted(selected)


_STRAY_DIACRITIC_LINE_RE = re.compile(r"^[`^~´¨¸,.;:'\"|_\\/\-–—•·\s]+$")
_BOILERPLATE_LINE_RE = re.compile(
    r"(?i)^(downloaded\s+by\b.*|lOMoARcPSD\|.*|studocu\s+is\s+not\s+sponsored.*|"
    r"this\s+document\s+is\s+available\s+free\s+of\s+charge.*|scan\s+to\s+open\s+on\s+studocu.*)$"
)


def _clean_extracted_page_text(raw_text: str) -> str:
    """
    Removes PDF vector diacritic noise lines (e.g. lone '`', '^', ',,', '.') and
    common document-sharing watermarks while preserving real content & formulas.
    """
    cleaned_lines: List[str] = []
    for line in (raw_text or "").splitlines():
        stripped = line.strip()
        if not stripped:
            if cleaned_lines and cleaned_lines[-1] != "":
                cleaned_lines.append("")
            continue
        if _BOILERPLATE_LINE_RE.match(stripped):
            continue
        if _STRAY_DIACRITIC_LINE_RE.match(stripped):
            continue
        cleaned_lines.append(stripped)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(cleaned_lines)).strip()


def _extract_pdf_page_visual_text(page) -> str:
    """
    Extracts text in true visual top-to-bottom, left-to-right reading order using
    PyMuPDF text blocks sorted by (y0, x0), avoiding PDF drawing-stream misordering.
    """
    blocks = page.get_text("blocks") or []
    text_blocks = [b for b in blocks if len(b) >= 7 and b[6] == 0 and (b[4] or "").strip()]
    if not text_blocks:
        return _clean_extracted_page_text(page.get_text("text") or "")

    # Cluster nearby lines by Y (4pt tolerance) then sort left-to-right by X
    text_blocks.sort(key=lambda b: (round(float(b[1]) / 4.0), float(b[0])))
    parts = [str(b[4]).strip() for b in text_blocks]
    return _clean_extracted_page_text("\n".join(parts))


def _extract_docx_text(raw_bytes: bytes, filename: str) -> str:
    """Extracts paragraphs (preserving heading hierarchy) and tables in exact document order."""
    doc = DocxDocument(BytesIO(raw_bytes))
    lines: List[str] = [f"=== TÀI LIỆU WORD: {filename} ==="]

    body = doc.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            para = DocxParagraph(child, doc)
            text = para.text.strip()
            if not text:
                continue
            style_name = (para.style.name if para.style and para.style.name else "").lower()
            if "heading 1" in style_name or style_name == "title":
                lines.append(f"\n# {text}")
            elif "heading 2" in style_name:
                lines.append(f"\n## {text}")
            elif "heading 3" in style_name:
                lines.append(f"\n### {text}")
            elif "list" in style_name or "bullet" in style_name:
                lines.append(f"- {text}")
            else:
                lines.append(text)
        elif isinstance(child, CT_Tbl):
            tbl = DocxTable(child, doc)
            rows_md: List[str] = []
            for r_idx, row in enumerate(tbl.rows):
                # Deduplicate horizontally merged cells referencing the same underlying <w:tc>
                seen_tcs = set()
                cells: List[str] = []
                for c in row.cells:
                    tc_id = id(c._tc)
                    if tc_id in seen_tcs:
                        continue
                    seen_tcs.add(tc_id)
                    cells.append(re.sub(r"\s+", " ", c.text.strip()).replace("|", "/"))
                if not any(cells):
                    continue
                rows_md.append("| " + " | ".join(cells) + " |")
                if r_idx == 0:
                    rows_md.append("| " + " | ".join(["---"] * len(cells)) + " |")
            if rows_md:
                lines.append("\n[BẢNG DỮ LIỆU]\n" + "\n".join(rows_md) + "\n")

    return "\n".join(lines).strip()


def _extract_pdf_hybrid(
    raw_bytes: bytes,
    filename: str,
    page_range: Optional[str] = None,
) -> Tuple[List[str], List[Image.Image], str]:
    """
    Hybrid PDF reader using PyMuPDF:
    - Pages with >= 80 chars of selectable text are extracted as clean digital text (fast & low tokens).
    - Scanned / image-only pages (< 80 chars) are rendered to crisp RGB PIL images for Gemini Vision.
    """
    doc = pymupdf.open(stream=raw_bytes, filetype="pdf")
    try:
        total_pages = len(doc)
        if total_pages == 0:
            raise ValueError(f"File PDF '{filename}' không có trang nào.")

        page_indices = parse_page_range(page_range, total_pages)
        if len(page_indices) > MAX_TEXT_PDF_PAGES:
            raise ValueError(
                f"File PDF '{filename}' có {len(page_indices)} trang được chọn (vượt giới hạn {MAX_TEXT_PDF_PAGES} trang/lần). "
                "Vui lòng nhập 'Khoảng trang PDF' (ví dụ: 1-40) để xử lý từng chương cho chất lượng tốt nhất."
            )

        text_pages: List[str] = []
        rendered_images: List[Image.Image] = []

        for p_idx in page_indices:
            page = doc[p_idx]
            clean_text = _extract_pdf_page_visual_text(page)

            if len(clean_text) >= MIN_DIGITAL_TEXT_CHARS:
                text_pages.append(f"--- [{filename} • Trang {p_idx + 1}] ---\n{clean_text}")
            else:
                if len(rendered_images) >= MAX_RENDERED_PDF_PAGES:
                    logger.warning(
                        f"Reached max rendered scanned PDF pages ({MAX_RENDERED_PDF_PAGES}) for {filename}"
                    )
                    continue
                rect = page.rect
                longest = max(rect.width, rect.height, 1.0)
                zoom = min(2.0, 1500.0 / longest)
                pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
                img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
                rendered_images.append(img)

        text_blocks: List[str] = []
        if text_pages:
            text_blocks.append("\n\n".join(text_pages))

        summary = (
            f"{filename} ({len(page_indices)}/{total_pages} trang: "
            f"{len(text_pages)} trang chữ, {len(rendered_images)} trang ảnh scan)"
        )
        return text_blocks, rendered_images, summary
    finally:
        doc.close()


def extract_documents(
    items: List[Tuple[str, bytes]],
    page_range: Optional[str] = None,
) -> ExtractedInput:
    """
    Processes a list of (filename, raw_bytes) covering Images, PDF, DOCX, and TXT/MD.
    """
    result = ExtractedInput()

    for filename, raw_bytes in items:
        ext = Path(filename or "").suffix.lower()

        if ext == ".pdf":
            t_blocks, imgs, summary = _extract_pdf_hybrid(raw_bytes, filename, page_range=page_range)
            result.text_blocks.extend(t_blocks)
            result.images.extend(imgs)
            result.source_summary.append(summary)
        elif ext == ".docx":
            try:
                docx_txt = _extract_docx_text(raw_bytes, filename)
            except Exception as e:
                raise ValueError(f"Không thể đọc file Word '{filename}': {e}")
            if docx_txt and len(docx_txt) > 25:
                result.text_blocks.append(docx_txt)
                result.source_summary.append(f"{filename} (Word • {len(docx_txt)} ký tự)")
            else:
                raise ValueError(f"File Word '{filename}' không có nội dung văn bản nào.")
        elif ext in (".txt", ".md"):
            txt = raw_bytes.decode("utf-8", errors="replace").strip()
            if txt:
                result.text_blocks.append(f"=== TÀI LIỆU: {filename} ===\n{txt}")
                result.source_summary.append(f"{filename} (Text • {len(txt)} ký tự)")
        elif ext in IMAGE_EXTS or not ext:
            try:
                img = Image.open(BytesIO(raw_bytes))
                img.load()
                result.images.append(img)
                result.source_summary.append(f"{filename} (Ảnh {img.size[0]}×{img.size[1]})")
            except Exception as e:
                raise ValueError(f"File '{filename}' không phải ảnh/PDF/DOCX hợp lệ: {e}")
        else:
            raise ValueError(
                f"Định dạng '{ext}' chưa hỗ trợ ({filename}). Hỗ trợ: Ảnh (PNG/JPG/WEBP), PDF (.pdf), Word (.docx)."
            )

    if not result.has_content:
        raise ValueError("Không trích xuất được nội dung nào từ các file đã tải lên.")

    return result
