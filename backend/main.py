import gc
import logging
import re
import time
from typing import List, Literal, Optional
import unicodedata
from urllib.parse import quote

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from core.config import settings
from core.guards import ai_concurrency_semaphore, ai_rate_limiter, read_and_validate_uploads
from models.schemas import LessonPlan, OptimizeLayoutRequest, PresentationMode
from services.ai_service import (
    get_sample_lesson_plan,
    get_sample_research_plan,
    load_rulebook,
    optimize_lesson_plan_layout,
    parse_lesson_plan_inputs,
)
from services.conversion_rules import audit_lesson_plan, normalize_lesson_plan
from services.doc_service import generate_ppt, generate_word
from services.input_extractor import extract_documents
from services.themes import THEMES, list_themes, render_slide_background

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("lesson_plan_digitizer")

app = FastAPI(
    title="Handwritten Lesson Plan AI Digitizer API",
    description="Convert handwritten lesson plan photos, PDFs, and Word docs into structured, animated PowerPoint (.pptx) and Word (.docx) presentations using Gemini AI.",
    version="2.2.0",
)

_allow_all_origins = "*" in settings.ALLOWED_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if _allow_all_origins else settings.ALLOWED_ORIGINS,
    allow_credentials=not _allow_all_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


def to_ascii_filename(text: str) -> str:
    """Converts Vietnamese Unicode text (including đ/Đ) into clean 100% ASCII string for HTTP headers."""
    if not text:
        return "so_hoa"
    replaced = text.replace("đ", "d").replace("Đ", "D")
    normalized = unicodedata.normalize("NFKD", replaced).encode("ascii", "ignore").decode("ascii")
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


def _release_extracted_images(extracted) -> None:
    """Explicitly closes PIL images and triggers GC to keep Render Free 512 MB RAM low."""
    if not extracted:
        return
    for img in getattr(extracted, "images", []) or []:
        try:
            img.close()
        except Exception:
            pass
    extracted.images.clear()
    gc.collect()


@app.get("/")
@app.get("/health")
@app.get("/api/health")
def health_check():
    return {
        "status": "healthy",
        "version": "2.2.0",
        "gemini_api_key_configured": bool(settings.GEMINI_API_KEY),
        "themes_count": len(THEMES),
        "limits": {
            "rate_limit_per_minute": settings.RATE_LIMIT_PER_MINUTE,
            "rate_limit_per_day": settings.RATE_LIMIT_PER_DAY,
            "max_total_upload_mb": settings.MAX_TOTAL_UPLOAD_MB,
            "max_doc_file_mb": settings.MAX_DOC_FILE_MB,
            "max_image_file_mb": settings.MAX_IMAGE_FILE_MB,
            "max_image_files": settings.MAX_IMAGE_FILES,
        },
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


@app.get("/api/rules")
def get_conversion_rules(
    kind: Literal["universal", "lesson_plan", "research_deck", "docx"] = Query(
        "universal",
        description="Rulebook kind: 'universal', 'lesson_plan', 'research_deck', or 'docx'",
    )
):
    """Returns the active generalized Markdown conversion rulebook."""
    return {
        "kind": kind,
        "content": load_rulebook(kind),
    }


@app.post("/api/validate-plan")
def validate_and_normalize_plan(plan: LessonPlan):
    """Audits a LessonPlan against universal DOCX/PPTX rules and returns diagnostics + normalized plan."""
    audit_before = audit_lesson_plan(plan)
    normalized = normalize_lesson_plan(plan)
    audit_after = audit_lesson_plan(normalized)
    return {
        "audit_before": audit_before,
        "audit_after": audit_after,
        "normalized_plan": normalized.model_dump(),
    }


@app.post("/api/scan", response_model=LessonPlan)
async def scan_lesson_plan(
    request: Request,
    files: List[UploadFile] = File(...),
    expand_abbreviations: bool = Form(True),
    mode: PresentationMode = Form("lesson_plan"),
    page_range: Optional[str] = Form(None),
):
    """
    Step 1: Scans uploaded document(s) — Images (PNG/JPG/WEBP), PDF (.pdf), or Word (.docx).
    Protected by per-IP rate limiting, upload size guards, and concurrency semaphore for Render 512 MB RAM.
    """
    client_ip = ai_rate_limiter.check(request)
    raw_items = await read_and_validate_uploads(files)

    extracted = None
    try:
        async with ai_concurrency_semaphore:
            t0 = time.monotonic()
            extracted = await run_in_threadpool(extract_documents, raw_items, page_range)
            raw_items.clear()
            t_extract = time.monotonic() - t0
            logger.info(
                f"Extracted inputs for /api/scan [{mode} | ip={client_ip}] in {t_extract:.2f}s: {extracted.source_summary}"
            )
            lesson_plan: LessonPlan = await run_in_threadpool(
                parse_lesson_plan_inputs,
                extracted.images,
                extracted.text_blocks,
                expand_abbreviations,
                mode,
            )
            logger.info(f"Completed /api/scan [{mode} | ip={client_ip}] total={time.monotonic() - t0:.2f}s")
            return lesson_plan
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        logger.error(f"Scanning error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Không thể đọc thông tin từ tài liệu: {str(e)}")
    finally:
        raw_items.clear()
        _release_extracted_images(extracted)


@app.post("/api/optimize-layout", response_model=LessonPlan)
async def optimize_layout(request: Request, req: OptimizeLayoutRequest):
    """
    Uses AI to refine chapter/section numbering, polish summaries, and assign varied slide layouts.
    """
    ai_rate_limiter.check(request)
    try:
        async with ai_concurrency_semaphore:
            return await run_in_threadpool(optimize_lesson_plan_layout, req.plan)
    except HTTPException:
        raise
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
    (Not rate-limited so users can edit and export freely.)
    """
    try:
        fmt = output_format.lower().strip()
        if fmt in ("docx", "word"):
            file_bytes = await run_in_threadpool(generate_word, plan)
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ext = "docx"
        elif fmt in ("pptx", "ppt", "powerpoint"):
            file_bytes = await run_in_threadpool(generate_ppt, plan)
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
    request: Request,
    files: List[UploadFile] = File(...),
    output_format: str = Form("pptx"),
    theme_id: str = Form("academic_navy"),
    expand_abbreviations: bool = Form(True),
    mode: PresentationMode = Form("lesson_plan"),
    page_range: Optional[str] = Form(None),
):
    """Direct conversion endpoint from Images, PDF, or Word (.docx) to formatted pptx/docx."""
    ai_rate_limiter.check(request)
    raw_items = await read_and_validate_uploads(files)

    extracted = None
    try:
        async with ai_concurrency_semaphore:
            extracted = await run_in_threadpool(extract_documents, raw_items, page_range)
            raw_items.clear()
            lesson_plan: LessonPlan = await run_in_threadpool(
                parse_lesson_plan_inputs,
                extracted.images,
                extracted.text_blocks,
                expand_abbreviations,
                mode,
            )
            lesson_plan.style.theme_id = theme_id
            fmt = output_format.lower().strip()
            if fmt in ("docx", "word"):
                file_bytes = await run_in_threadpool(generate_word, lesson_plan)
                media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                ext = "docx"
            elif fmt in ("pptx", "ppt", "powerpoint"):
                file_bytes = await run_in_threadpool(generate_ppt, lesson_plan)
                media_type = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
                ext = "pptx"
            else:
                raise HTTPException(status_code=400, detail=f"Unsupported output format: {output_format}")

            return _build_download_response(file_bytes, lesson_plan.title or "so_hoa", ext, media_type)
    except HTTPException:
        raise
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"An error occurred while processing: {str(e)}")
    finally:
        raw_items.clear()
        _release_extracted_images(extracted)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=settings.PORT, reload=True)
