import logging
import re
import time
from typing import List, Literal, Optional
import unicodedata
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware

from core.config import settings
from models.schemas import LessonPlan, OptimizeLayoutRequest, PresentationMode
from services.ai_service import (
    get_sample_lesson_plan,
    get_sample_research_plan,
    optimize_lesson_plan_layout,
    parse_lesson_plan_inputs,
)
from services.doc_service import generate_ppt, generate_word
from services.input_extractor import extract_documents
from services.themes import THEMES, list_themes, render_slide_background

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("lesson_plan_digitizer")

app = FastAPI(
    title="Handwritten Lesson Plan AI Digitizer API",
    description="Convert handwritten lesson plan photos into structured, animated PowerPoint (.pptx) and Word (.docx) presentations using Gemini AI.",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def to_ascii_filename(text: str) -> str:
    """Converts Vietnamese Unicode text into clean 100% ASCII string for HTTP headers."""
    if not text:
        return "so_hoa"
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    cleaned = re.sub(r"[^a-zA-Z0-9_\.-]", "_", normalized)
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned.strip("_") or "so_hoa"


def _build_download_response(file_bytes: bytes, title: str, ext: str, media_type: str) -> Response:
    raw_filename = f"Giao_an_{title or 'so_hoa'}.{ext}"
    ascii_title = to_ascii_filename(title)
    ascii_filename = f"Giao_an_{ascii_title}.{ext}"
    encoded_filename = quote(raw_filename)
    headers = {
        "Content-Disposition": f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'
    }
    return Response(content=file_bytes, media_type=media_type, headers=headers)


@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "version": "2.0.0",
        "gemini_api_key_configured": bool(settings.GEMINI_API_KEY),
        "themes_count": len(THEMES),
    }


@app.get("/api/themes")
def get_themes():
    """Returns all available sample background themes."""
    return {"themes": list_themes()}


@app.get("/api/themes/{theme_id}/preview/{variant}")
def get_theme_preview(
    theme_id: str,
    variant: Literal["cover", "divider", "content", "closing"] = "cover",
):
    """Returns the exact rendered PNG slide background used in PowerPoint exports."""
    if theme_id not in THEMES:
        raise HTTPException(status_code=404, detail=f"Không tìm thấy mẫu nền: {theme_id}")
    png_bytes = render_slide_background(theme_id, variant)
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/api/sample-plan", response_model=LessonPlan)
def get_sample_plan():
    """Returns a complete multi-chapter handwritten lesson plan sample."""
    return get_sample_lesson_plan()


@app.get("/api/sample-research-plan", response_model=LessonPlan)
def get_sample_research():
    """Returns a complete Research Presentation Deck sample with charts, tables, KPIs, timeline & data suggestions."""
    return get_sample_research_plan()


@app.post("/api/scan", response_model=LessonPlan)
async def scan_lesson_plan(
    files: List[UploadFile] = File(...),
    expand_abbreviations: bool = Form(True),
    mode: PresentationMode = Form("lesson_plan"),
    page_range: Optional[str] = Form(None),
):
    """
    Step 1: Scans uploaded document(s) — Images (PNG/JPG/WEBP), PDF (.pdf), or Word (.docx).
    - mode='lesson_plan': Faithful lesson plan / notes digitization.
    - mode='research_deck': Synthesizes long books/PDFs/Word docs into a research presentation with
      charts, tables, KPIs, timelines, speaker notes, and data-gap template slides.
    - page_range: Optional 1-indexed PDF page selector (e.g. '1-20', '3, 5-12').
    """
    if not files:
        raise HTTPException(status_code=400, detail="Vui lòng tải lên ít nhất 1 file (Ảnh, PDF hoặc Word .docx).")

    raw_items = []
    for file in files:
        contents = await file.read()
        raw_items.append((file.filename or "upload.png", contents))

    try:
        t0 = time.monotonic()
        extracted = extract_documents(raw_items, page_range=page_range)
        t_extract = time.monotonic() - t0
        logger.info(f"Extracted inputs for /api/scan [{mode}] in {t_extract:.2f}s: {extracted.source_summary}")
        lesson_plan: LessonPlan = parse_lesson_plan_inputs(
            images=extracted.images,
            text_blocks=extracted.text_blocks,
            expand_abbreviations=expand_abbreviations,
            mode=mode,
        )
        logger.info(f"Completed /api/scan [{mode}] total={time.monotonic() - t0:.2f}s")
        return lesson_plan
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Scanning error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Không thể đọc thông tin từ tài liệu: {str(e)}")


@app.post("/api/optimize-layout", response_model=LessonPlan)
async def optimize_layout(req: OptimizeLayoutRequest):
    """
    Uses AI to refine chapter/section numbering, polish summaries, and assign varied slide layouts.
    """
    try:
        return optimize_lesson_plan_layout(req.plan)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Layout optimization error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Không thể tối ưu bố cục bằng AI: {str(e)}")


@app.post("/api/export")
async def export_lesson_plan(
    plan: LessonPlan,
    output_format: str = Query("pptx", description="Export format: 'pptx' or 'docx'"),
):
    """
    Step 2: Takes the user-edited LessonPlan JSON (including theme, transitions & animations)
    and generates a downloadable PowerPoint (.pptx) or Word (.docx) file.
    """
    try:
        fmt = output_format.lower().strip()
        if fmt in ("docx", "word"):
            file_bytes = generate_word(plan)
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ext = "docx"
        elif fmt in ("pptx", "ppt", "powerpoint"):
            file_bytes = generate_ppt(plan)
            media_type = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            ext = "pptx"
        else:
            raise HTTPException(status_code=400, detail=f"Định dạng xuất không hỗ trợ: {output_format}")

        return _build_download_response(file_bytes, plan.title or "so_hoa", ext, media_type)
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Export error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Có lỗi khi tạo file tài liệu: {str(e)}")


@app.post("/api/convert")
async def convert_lesson_plan(
    files: List[UploadFile] = File(...),
    output_format: str = Form("pptx"),
    theme_id: str = Form("academic_navy"),
    expand_abbreviations: bool = Form(True),
    mode: PresentationMode = Form("lesson_plan"),
    page_range: Optional[str] = Form(None),
):
    """Direct conversion endpoint from Images, PDF, or Word (.docx) to formatted pptx/docx."""
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    raw_items = []
    for file in files:
        contents = await file.read()
        raw_items.append((file.filename or "upload.png", contents))

    try:
        extracted = extract_documents(raw_items, page_range=page_range)
        lesson_plan: LessonPlan = parse_lesson_plan_inputs(
            images=extracted.images,
            text_blocks=extracted.text_blocks,
            expand_abbreviations=expand_abbreviations,
            mode=mode,
        )
        lesson_plan.style.theme_id = theme_id
        fmt = output_format.lower().strip()
        if fmt in ("docx", "word"):
            file_bytes = generate_word(lesson_plan)
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ext = "docx"
        elif fmt in ("pptx", "ppt", "powerpoint"):
            file_bytes = generate_ppt(lesson_plan)
            media_type = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            ext = "pptx"
        else:
            raise HTTPException(status_code=400, detail=f"Unsupported output format: {output_format}")

        return _build_download_response(file_bytes, lesson_plan.title or "so_hoa", ext, media_type)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"An error occurred while processing: {str(e)}")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=settings.PORT, reload=True)
