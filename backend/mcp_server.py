"""
MCP Server for Handwritten Lesson Plan & Research Presentation AI Studio.

Exposes the project's document digitization, research-deck synthesis, layout optimization,
data-patching, and native PowerPoint (.pptx) / Word (.docx) export engines over the
Model Context Protocol (MCP).

Transports:
- Default (local clients like Antigravity, Cursor, Claude Desktop): stdio
    python backend/mcp_server.py
- Optional remote deployment (Streamable HTTP at /mcp):
    python backend/mcp_server.py --transport streamable-http --host 0.0.0.0 --port 8001
"""

import argparse
from io import BytesIO
import json
import logging
from pathlib import Path
import re
import sys
from typing import List, Literal, Optional

# Ensure backend/ is importable regardless of working directory
BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# IMPORTANT: For stdio MCP transport, all logging MUST go to stderr (never stdout).
logging.basicConfig(
    level=logging.INFO,
    stream=sys.stderr,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("document_scanning_mcp")

from mcp.server.mcpserver import MCPServer
from PIL import Image
from pptx import Presentation

from models.schemas import (
    AnimationType,
    ChartData,
    KpiMetric,
    LessonPlan,
    PresentationMode,
    TableData,
    TransitionType,
)
from services.ai_service import (
    get_sample_lesson_plan,
    get_sample_research_plan,
    load_rulebook,
    load_slide_generation_rules,
    optimize_lesson_plan_layout,
    parse_lesson_plan_inputs,
)
from services.conversion_rules import audit_lesson_plan, normalize_lesson_plan
from services.doc_service import generate_ppt, generate_word
from services.input_extractor import ALL_SUPPORTED_EXTS, extract_documents
from services.themes import list_themes as get_theme_catalog

mcp = MCPServer(
    "document-scanning",
    instructions=(
        "MCP server cho dự án DocumentScanning (Handwritten Lesson Plan & Research Deck AI Studio). "
        "Dùng để đọc ảnh giáo án viết tay hoặc nhiều trang sách nghiên cứu, chỉnh sửa dữ liệu "
        "biểu đồ/bảng/KPI, và xuất file PowerPoint (.pptx) có nền HD + hiệu ứng OOXML hoặc Word (.docx). "
        "Có thể tạo slide trực tiếp từ văn bản bằng cách dựng JSON theo resource schema://lesson-plan "
        "rồi gọi export_presentation."
    ),
)


def _natural_sort_key(path: Path):
    """Sorts filenames naturally (e.g. page2.jpg before page10.jpg)."""
    return [
        int(tok) if tok.isdigit() else tok.lower()
        for tok in re.split(r"(\d+)", path.name)
    ]


def _collect_input_files(input_paths: List[str]) -> List[Path]:
    """Expands a mix of Image/PDF/DOCX file paths and folder paths into an ordered file list."""
    resolved_files: List[Path] = []
    seen = set()

    for raw in input_paths:
        p = Path(raw).expanduser().resolve()
        if not p.exists():
            raise FileNotFoundError(f"Không tìm thấy đường dẫn: {raw}")
        if p.is_dir():
            children = sorted(
                (f for f in p.iterdir() if f.is_file() and f.suffix.lower() in ALL_SUPPORTED_EXTS),
                key=_natural_sort_key,
            )
            for child in children:
                if child not in seen:
                    seen.add(child)
                    resolved_files.append(child)
        elif p.is_file():
            if p.suffix.lower() not in ALL_SUPPORTED_EXTS:
                raise ValueError(f"Định dạng file không hỗ trợ: {p.name} (Hỗ trợ Ảnh, PDF, DOCX)")
            if p not in seen:
                seen.add(p)
                resolved_files.append(p)

    if not resolved_files:
        raise ValueError("Không tìm thấy file ảnh, PDF hoặc Word (.docx) hợp lệ nào.")
    return resolved_files


def _extract_from_paths(paths: List[Path], page_range: Optional[str] = None):
    raw_items = [(p.name, p.read_bytes()) for p in paths]
    return extract_documents(raw_items, page_range=page_range)


def _summarize_placeholders(plan: LessonPlan) -> List[dict]:
    """Lists slides that need real empirical data so an AI agent or user can fill them."""
    placeholders = []
    for ch_idx, ch in enumerate(plan.chapters or []):
        for sec_idx, sec in enumerate(ch.sections or []):
            if sec.is_data_placeholder or sec.research_suggestion:
                placeholders.append(
                    {
                        "chapter_index": ch_idx,
                        "section_index": sec_idx,
                        "section_title": f"{sec.numbering}. {sec.header}" if sec.numbering else sec.header,
                        "layout": sec.layout,
                        "is_data_placeholder": bool(sec.is_data_placeholder),
                        "research_suggestion": (
                            sec.research_suggestion.model_dump() if sec.research_suggestion else None
                        ),
                    }
                )
    return placeholders


# ============================================================
# TOOLS
# ============================================================


@mcp.tool()
def list_themes() -> str:
    """
    Liệt kê 8 mẫu nền HD, các chế độ quét, các bố cục slide (layout) và hiệu ứng PPTX được hỗ trợ.
    """
    payload = {
        "modes": ["lesson_plan", "research_deck"],
        "layouts": [
            "auto",
            "cards",
            "numbered_steps",
            "comparison",
            "two_columns",
            "highlight",
            "bullets",
            "stats_kpi",
            "chart",
            "table",
            "timeline",
        ],
        "design_styles": [
            "modern_bento",
            "editorial_minimal",
            "bold_swiss",
            "classic_card",
        ],
        "transitions": [
            "cover_slide",
            "reveal",
            "dissolve",
            "fade",
            "push",
            "wipe",
            "zoom",
            "split",
            "strips",
            "none",
        ],
        "animations": [
            "stagger_slide",
            "cascade_axis",
            "pop_spring",
            "blur_reveal",
            "fly_in",
            "fade_in",
            "wipe_in",
            "zoom_in",
            "none",
        ],
        "themes": get_theme_catalog(),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


@mcp.tool()
def get_sample_deck(mode: PresentationMode = "research_deck") -> str:
    """
    Lấy dữ liệu JSON mẫu hoàn chỉnh ('lesson_plan' hoặc 'research_deck') để tham khảo cấu trúc hoặc xuất thử.
    """
    plan = get_sample_research_plan() if mode == "research_deck" else get_sample_lesson_plan()
    return plan.model_dump_json(indent=2)


@mcp.tool()
def scan_documents(
    input_paths: List[str],
    mode: PresentationMode = "lesson_plan",
    expand_abbreviations: bool = True,
    page_range: Optional[str] = None,
) -> str:
    """
    Đọc một hoặc nhiều tài liệu: Ảnh (PNG/JPG/WEBP), PDF (.pdf), Word (.docx), hoặc thư mục chứa file.
    - mode='lesson_plan': Số hóa trung thực vở ghi / giáo án.
    - mode='research_deck': Tổng hợp sách/PDF/Word dài thành bài thuyết trình nghiên cứu trực quan
      (biểu đồ, bảng, KPI, timeline, speaker notes, và slide mẫu + gợi ý tìm số liệu còn thiếu).
    - page_range: Khoảng trang PDF tùy chọn (VD: '1-20' hoặc '3, 5-12').
    """
    file_paths = _collect_input_files(input_paths)
    extracted = _extract_from_paths(file_paths, page_range=page_range)
    plan = parse_lesson_plan_inputs(
        images=extracted.images,
        text_blocks=extracted.text_blocks,
        expand_abbreviations=expand_abbreviations,
        mode=mode,
    )
    result = {
        "scanned_files": [str(p) for p in file_paths],
        "source_summary": extracted.source_summary,
        "mode": plan.mode,
        "chapters_count": len(plan.chapters),
        "sections_count": sum(len(c.sections) for c in plan.chapters),
        "data_placeholders": _summarize_placeholders(plan),
        "plan": plan.model_dump(),
    }
    return json.dumps(result, ensure_ascii=False, indent=2)


@mcp.tool()
def optimize_deck_layout(plan_json: str) -> str:
    """
    Dùng AI tối ưu lại đánh số Chương–Mục, câu tóm tắt và phân bổ bố cục slide đa dạng cho LessonPlan JSON.
    """
    plan = LessonPlan.model_validate_json(plan_json)
    optimized = optimize_lesson_plan_layout(plan)
    return optimized.model_dump_json(indent=2)


@mcp.tool()
def patch_slide_data(
    plan_json: str,
    chapter_index: int,
    section_index: int,
    chart_data_json: Optional[str] = None,
    table_data_json: Optional[str] = None,
    kpi_metrics_json: Optional[str] = None,
    speaker_notes: Optional[str] = None,
    mark_data_verified: bool = True,
) -> str:
    """
    Cập nhật số liệu thật cho một slide cụ thể (thường dùng cho slide mẫu thiếu số liệu sau khi tra nguồn).
    - chapter_index, section_index: chỉ số 0-based của chương và mục.
    - chart_data_json: JSON đúng schema ChartData (tùy chọn).
    - table_data_json: JSON đúng schema TableData (tùy chọn).
    - kpi_metrics_json: JSON mảng KpiMetric (tùy chọn).
    - speaker_notes: cập nhật ghi chú thuyết trình (tùy chọn).
    - mark_data_verified: nếu True sẽ tắt cờ is_data_placeholder (đánh dấu đã điền số liệu thật).
    """
    plan = LessonPlan.model_validate_json(plan_json)
    if chapter_index < 0 or chapter_index >= len(plan.chapters):
        raise ValueError(f"chapter_index={chapter_index} nằm ngoài phạm vi (0..{len(plan.chapters) - 1}).")
    ch = plan.chapters[chapter_index]
    if section_index < 0 or section_index >= len(ch.sections):
        raise ValueError(f"section_index={section_index} nằm ngoài phạm vi (0..{len(ch.sections) - 1}).")

    sec = ch.sections[section_index]
    if chart_data_json is not None:
        sec.chart_data = ChartData.model_validate_json(chart_data_json)
        sec.layout = "chart"
    if table_data_json is not None:
        sec.table_data = TableData.model_validate_json(table_data_json)
        sec.layout = "table"
    if kpi_metrics_json is not None:
        raw_kpis = json.loads(kpi_metrics_json)
        sec.kpi_metrics = [KpiMetric.model_validate(item) for item in raw_kpis]
        sec.layout = "stats_kpi"
    if speaker_notes is not None:
        sec.speaker_notes = speaker_notes
    if mark_data_verified:
        sec.is_data_placeholder = False

    return plan.model_dump_json(indent=2)


@mcp.tool()
def export_presentation(
    plan_json: str,
    output_path: str,
    output_format: Literal["pptx", "docx"] = "pptx",
    theme_id: Optional[str] = None,
    transition: Optional[TransitionType] = None,
    animation: Optional[AnimationType] = None,
) -> str:
    """
    Xuất LessonPlan JSON thành file PowerPoint (.pptx) có nền HD + biểu đồ/bảng native + hiệu ứng OOXML,
    hoặc file Word (.docx) và lưu trực tiếp ra output_path trên máy.
    """
    plan = LessonPlan.model_validate_json(plan_json)
    if theme_id:
        plan.style.theme_id = theme_id
    if transition:
        plan.style.transition = transition
    if animation:
        plan.style.animation = animation

    out = Path(output_path).expanduser().resolve()
    expected_ext = f".{output_format}"
    if out.suffix.lower() != expected_ext:
        out = out.with_suffix(expected_ext)
    out.parent.mkdir(parents=True, exist_ok=True)

    if output_format == "docx":
        file_bytes = generate_word(plan)
        out.write_bytes(file_bytes)
        summary = {
            "status": "exported",
            "format": "docx",
            "output_path": str(out),
            "size_bytes": len(file_bytes),
            "theme_id": plan.style.theme_id,
            "chapters_count": len(plan.chapters),
            "remaining_placeholders": len(
                [p for p in _summarize_placeholders(plan) if p["is_data_placeholder"]]
            ),
        }
        return json.dumps(summary, ensure_ascii=False, indent=2)

    file_bytes = generate_ppt(plan)
    out.write_bytes(file_bytes)

    prs = Presentation(BytesIO(file_bytes))
    charts_count = sum(1 for s in prs.slides for sh in s.shapes if sh.has_chart)
    tables_count = sum(1 for s in prs.slides for sh in s.shapes if sh.has_table)
    summary = {
        "status": "exported",
        "format": "pptx",
        "output_path": str(out),
        "size_bytes": len(file_bytes),
        "slides_count": len(prs.slides),
        "native_charts_count": charts_count,
        "native_tables_count": tables_count,
        "theme_id": plan.style.theme_id,
        "transition": plan.style.transition,
        "animation": plan.style.animation,
        "remaining_placeholders": len(
            [p for p in _summarize_placeholders(plan) if p["is_data_placeholder"]]
        ),
    }
    return json.dumps(summary, ensure_ascii=False, indent=2)


@mcp.tool()
def convert_to_deck(
    input_paths: List[str],
    output_path: str,
    mode: PresentationMode = "research_deck",
    output_format: Literal["pptx", "docx"] = "pptx",
    theme_id: str = "academic_navy",
    expand_abbreviations: bool = True,
    page_range: Optional[str] = None,
) -> str:
    """
    Lệnh gộp 1 bước: đọc Ảnh / PDF / Word (.docx) từ input_paths và xuất thẳng ra .pptx hoặc .docx.
    """
    file_paths = _collect_input_files(input_paths)
    extracted = _extract_from_paths(file_paths, page_range=page_range)
    plan = parse_lesson_plan_inputs(
        images=extracted.images,
        text_blocks=extracted.text_blocks,
        expand_abbreviations=expand_abbreviations,
        mode=mode,
    )
    export_res = json.loads(
        export_presentation(
            plan_json=plan.model_dump_json(),
            output_path=output_path,
            output_format=output_format,
            theme_id=theme_id,
        )
    )
    export_res["scanned_files_count"] = len(file_paths)
    export_res["source_summary"] = extracted.source_summary
    export_res["data_placeholders"] = _summarize_placeholders(plan)
    return json.dumps(export_res, ensure_ascii=False, indent=2)


# ============================================================
# RESOURCES
# ============================================================


@mcp.tool()
def validate_deck_rules(plan_json: str) -> str:
    """
    Kiểm tra và chuẩn hóa LessonPlan JSON theo bộ quy tắc tổng quát DOCX & PPTX
    (số thứ tự đơn gọn, gạch đầu dòng dọc, bảng/biểu đồ đồng bộ, chống bịa chương).
    """
    plan = LessonPlan.model_validate_json(plan_json)
    before = audit_lesson_plan(plan)
    normalized = normalize_lesson_plan(plan)
    after = audit_lesson_plan(normalized)
    return json.dumps(
        {
            "audit_before": before,
            "audit_after": after,
            "normalized_plan": normalized.model_dump(),
        },
        ensure_ascii=False,
        indent=2,
    )


@mcp.resource("rules://universal")
def resource_universal_rules() -> str:
    """Bộ quy tắc tổng quát chuyển đổi đa định dạng sang Word (.docx) và PowerPoint (.pptx)."""
    return load_rulebook("universal")


@mcp.resource("rules://docx")
def resource_docx_rules() -> str:
    """Bộ quy tắc tổng quát xuất tài liệu Microsoft Word (.docx) chuẩn in ấn."""
    return load_rulebook("docx")


@mcp.resource("rules://lesson-plan")
def resource_lesson_plan_rules() -> str:
    """Bộ quy tắc số hóa giáo án / ghi chú viết tay thành slide."""
    return load_slide_generation_rules("lesson_plan")


@mcp.resource("rules://research-deck")
def resource_research_deck_rules() -> str:
    """Bộ quy tắc tổng hợp trang sách dài thành bài thuyết trình nghiên cứu trực quan."""
    return load_slide_generation_rules("research_deck")


@mcp.resource("schema://lesson-plan")
def resource_lesson_plan_schema() -> str:
    """JSON Schema chuẩn của LessonPlan (dùng khi tự dựng slide từ văn bản/PDF rồi xuất PPTX)."""
    return json.dumps(LessonPlan.model_json_schema(), ensure_ascii=False, indent=2)


@mcp.resource("themes://catalog")
def resource_themes_catalog() -> str:
    """Danh mục 8 bộ mẫu nền HD và mã màu của dự án."""
    return json.dumps(get_theme_catalog(), ensure_ascii=False, indent=2)


# ============================================================
# PROMPTS
# ============================================================


@mcp.prompt()
def book_to_research_deck(
    folder_path: str,
    output_path: str,
    theme_id: str = "academic_navy",
) -> str:
    """Quy trình tổng hợp ảnh trang sách thành bài thuyết trình nghiên cứu chuẩn chỉ."""
    return (
        f"Hãy thực hiện quy trình tạo Bài Thuyết Trình Nghiên Cứu từ thư mục ảnh `{folder_path}`:\n"
        f"1. Gọi tool `scan_documents` với `input_paths=['{folder_path}']`, `mode='research_deck'`.\n"
        f"2. Kiểm tra danh sách `data_placeholders` trả về: liệt kê rõ cho tôi các slide mẫu đang thiếu số liệu "
        f"kèm nguồn uy tín và từ khóa tìm kiếm gợi ý để tôi tự kiểm chứng (KHÔNG tự ý bịa hoặc tự tra số liệu chưa kiểm chứng).\n"
        f"3. Nếu tôi cung cấp số liệu thật đã kiểm chứng, hãy gọi `patch_slide_data` để điền vào slide và gỡ nhãn mẫu.\n"
        f"4. Gọi `export_presentation` với `theme_id='{theme_id}'`, `output_format='pptx'`, "
        f"`output_path='{output_path}'` và báo cáo kết quả."
    )


@mcp.prompt()
def handwritten_to_slides(
    folder_path: str,
    output_path: str,
    theme_id: str = "academic_navy",
) -> str:
    """Quy trình số hóa ảnh giáo án / vở viết tay thành PowerPoint chuẩn Chương–Mục."""
    return (
        f"Hãy số hóa ảnh ghi chú viết tay trong `{folder_path}`:\n"
        f"1. Gọi `scan_documents` với `input_paths=['{folder_path}']`, `mode='lesson_plan'`, `expand_abbreviations=True`.\n"
        f"2. Tóm tắt ngắn cấu trúc Chương – Mục đã quét được để tôi kiểm tra.\n"
        f"3. Gọi `export_presentation` với `theme_id='{theme_id}'`, `output_format='pptx'`, `output_path='{output_path}'`."
    )


def main():
    parser = argparse.ArgumentParser(description="DocumentScanning MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default="stdio",
        help="MCP transport protocol (default: stdio for local AI clients).",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host for streamable-http transport.")
    parser.add_argument("--port", type=int, default=8001, help="Port for streamable-http transport.")
    args = parser.parse_args()

    if args.transport == "streamable-http":
        logger.info(f"Starting DocumentScanning MCP over Streamable HTTP at http://{args.host}:{args.port}/mcp")
        mcp.run(transport="streamable-http", host=args.host, port=args.port)
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
