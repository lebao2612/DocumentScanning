from concurrent.futures import ThreadPoolExecutor
import json
import logging
from pathlib import Path
import re
import time
from typing import List, Literal, Optional, Tuple
from PIL import Image
from google import genai
from google.genai import types

from core.config import settings
from models.schemas import (
    ChapterItem,
    ChartData,
    ChartSeries,
    KpiMetric,
    LessonPlan,
    PresentationMode,
    ResearchSuggestion,
    SectionItem,
    SubItem,
    TableData,
)

from services.conversion_rules import normalize_lesson_plan

logger = logging.getLogger(__name__)

_RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
_LESSON_RULES_PATH = _RULES_DIR / "slide_generation_rules.md"
_RESEARCH_RULES_PATH = _RULES_DIR / "research_deck_rules.md"
_UNIVERSAL_RULES_PATH = _RULES_DIR / "universal_conversion_rules.md"
_DOCX_RULES_PATH = _RULES_DIR / "docx_generation_rules.md"


def load_slide_generation_rules(mode: PresentationMode = "lesson_plan") -> str:
    """
    Loads the editable Markdown rulebook for either:
    - 'lesson_plan': backend/rules/slide_generation_rules.md
    - 'research_deck': backend/rules/research_deck_rules.md
    Reads fresh on every request so rule edits take effect immediately.
    """
    path = _RESEARCH_RULES_PATH if mode == "research_deck" else _LESSON_RULES_PATH
    try:
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
    except Exception as e:
        logger.warning(f"Could not read rules file {path}: {e}")
    return ""


def load_rulebook(kind: Literal["universal", "lesson_plan", "research_deck", "docx"] = "universal") -> str:
    """Loads any editable Markdown rulebook from backend/rules/ on demand."""
    mapping = {
        "universal": _UNIVERSAL_RULES_PATH,
        "lesson_plan": _LESSON_RULES_PATH,
        "research_deck": _RESEARCH_RULES_PATH,
        "docx": _DOCX_RULES_PATH,
    }
    path = mapping.get(kind, _UNIVERSAL_RULES_PATH)
    try:
        if path.exists():
            return path.read_text(encoding="utf-8").strip()
    except Exception as e:
        logger.warning(f"Could not read rulebook {path}: {e}")
    return ""


def _prepare_image_for_vision(img: Image.Image, max_side: int = 1280) -> Image.Image:
    """Resizes large smartphone photos gently so multi-page uploads stay crisp while saving ~40% RAM."""
    w, h = img.size
    longest = max(w, h)
    if longest <= max_side:
        return img.convert("RGB") if img.mode not in ("RGB", "L") else img
    scale = max_side / float(longest)
    resized = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
    return resized.convert("RGB") if resized.mode not in ("RGB", "L") else resized


_MODEL_CACHE: Tuple[float, List[str]] = (0.0, [])
_MODEL_CACHE_TTL_SEC = 300.0
_CLIENT_CACHE: Tuple[str, Optional[genai.Client]] = ("", None)


def _get_genai_client() -> genai.Client:
    """Returns a cached google-genai Client for connection pooling across requests."""
    global _CLIENT_CACHE
    api_key = settings.GEMINI_API_KEY or ""
    if not api_key:
        raise ValueError("GEMINI_API_KEY chưa được cấu hình trong file backend/.env.")
    cached_key, cached_client = _CLIENT_CACHE
    if cached_client is not None and cached_key == api_key:
        return cached_client
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(timeout=45_000),
    )
    _CLIENT_CACHE = (api_key, client)
    return client

_EXCLUDED_MODEL_TOKENS = (
    "tts",
    "clip",
    "robotics",
    "audio",
    "deep-research",
    "embedding",
    "imagen",
    "image",
    "veo",
    "aqa",
    "transcribe",
    "lyria",
    "nano-banana",
    "computer-use",
    "antigravity",
    "omni",
    "live",
    "decision",
    "genie",
    "neon",
    "carbon",
    "argon",
    "gemini-2.0-flash",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-3.1-pro",
    "gemini-pro-latest",
    "gemma",
)


def _discover_available_models() -> List[str]:
    """Caches client.models.list() for 5 minutes to avoid redundant network overhead."""
    global _MODEL_CACHE
    now = time.monotonic()
    ts, cached = _MODEL_CACHE
    if cached and (now - ts) < _MODEL_CACHE_TTL_SEC:
        return cached

    try:
        client = _get_genai_client()
        discovered = []
        for m in client.models.list():
            actions = m.supported_actions or []
            if "generateContent" in actions and m.name:
                discovered.append(m.name)
        _MODEL_CACHE = (now, discovered)
        return discovered
    except Exception as e:
        logger.warning(f"Could not list models dynamically: {e}")
        return []


def get_preferred_vision_models(tier: Literal["quality", "fast_batch"] = "quality") -> List[str]:
    """
    Quota-aware model routing calibrated for Gemini Free & Paid tiers:
    - 'fast_batch': Prioritizes high-RPD Flash Lite models (15 RPM / 500 RPD each) for multi-page
      Map extraction & fast layout optimization, preserving flagship RPD quota.
    - 'quality': Prioritizes flagship Flash models (3.8 / 3.6 / 3 / 4-hydrogen / helium — 20 RPD each)
      for final synthesis & handwritten digitization, then gracefully falls back to 500-RPD Flash Lite.
    """
    if tier == "fast_batch":
        preferred_order = [
            "models/gemini-3.5-flash-lite",
            "models/gemini-3.1-flash-lite",
            "models/gemini-flash-lite-latest",
            "models/gemini-2.5-flash-lite",
            "models/gemini-3.8-flash",
            "models/gemini-3.6-flash",
            "models/gemini-3-flash-preview",
            "models/gemini-4-hydrogen",
            "models/gemini-helium",
        ]
    else:
        preferred_order = [
            "models/gemini-3.8-flash",
            "models/gemini-3.6-flash",
            "models/gemini-3-flash-preview",
            "models/gemini-4-hydrogen",
            "models/gemini-helium",
            "models/gemini-flash-latest",
            "models/gemini-3.5-flash-lite",
            "models/gemini-3.1-flash-lite",
            "models/gemini-2.5-flash-lite",
        ]

    discovered = _discover_available_models()
    if not discovered:
        return preferred_order

    ordered_list = [pref for pref in preferred_order if pref in discovered]
    for d in discovered:
        dl = d.lower()
        if dl == "models/gemini-2.5-flash":
            continue
        if d not in ordered_list and not any(tok in dl for tok in _EXCLUDED_MODEL_TOKENS):
            ordered_list.append(d)
    return ordered_list if ordered_list else preferred_order


def _is_rate_limit_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "429" in msg or "resourceexhausted" in msg or "quota" in msg or "rate limit" in msg


def _extract_json_from_text(raw_text: str) -> dict:
    text = raw_text.strip()
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    text = text.strip()

    json_match = re.search(r"\{.*\}", text, re.DOTALL)
    if json_match:
        text = json_match.group(0)

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Repair common LLM JSON slips such as trailing commas before } or ]
        repaired = re.sub(r",(\s*[}\]])", r"\1", text)
        try:
            return json.loads(repaired)
        except json.JSONDecodeError as jde:
            logger.error(f"Failed to parse JSON response. Raw text was:\n{text[:1500]}")
            raise ValueError(f"Gemini API trả về JSON không hợp lệ: {jde}")


def _build_thinking_config(
    model_name: str,
    tier: Literal["quality", "fast_batch"],
) -> Optional[types.ThinkingConfig]:
    """
    Caps internal reasoning tokens so structured JSON slide generation runs 5-10x faster
    instead of spending minutes on unconstrained hidden chain-of-thought.
    """
    ml = model_name.lower()
    if any(tok in ml for tok in ("gemini-3", "gemini-4", "gemini-helium")):
        level = types.ThinkingLevel.MINIMAL if tier == "fast_batch" else types.ThinkingLevel.LOW
        return types.ThinkingConfig(thinking_level=level)
    if "gemini-2.5" in ml:
        budget = 0 if tier == "fast_batch" else 1024
        return types.ThinkingConfig(thinking_budget=budget)
    return None


def _call_gemini_json(
    contents: list,
    temperature: float = 0.2,
    tier: Literal["quality", "fast_batch"] = "quality",
) -> dict:
    client = _get_genai_client()
    model_candidates = get_preferred_vision_models(tier=tier)

    response = None
    last_exception = None

    for model_name in model_candidates[:10]:
        try:
            t0 = time.monotonic()
            thinking_cfg = _build_thinking_config(model_name, tier)
            think_desc = (
                thinking_cfg.thinking_level.value
                if thinking_cfg and thinking_cfg.thinking_level
                else (
                    f"budget={thinking_cfg.thinking_budget}"
                    if thinking_cfg and thinking_cfg.thinking_budget is not None
                    else "default"
                )
            )
            logger.info(
                f"Attempting Gemini generation [{tier} | think={think_desc}] with model: {model_name}"
            )

            primary_cfg = types.GenerateContentConfig(
                temperature=temperature,
                response_mime_type="application/json",
                thinking_config=thinking_cfg,
            )
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=primary_cfg,
                )
            except Exception as inner_err:
                # Never burn a second request on the same model if it hit 429/quota or a network error
                err_lower = str(inner_err).lower()
                is_config_rejection = any(
                    tok in err_lower for tok in ("thinking", "invalid", "unsupported", "400", "mime")
                )
                if _is_rate_limit_error(inner_err) or not is_config_rejection:
                    raise inner_err
                # Retry gracefully without thinking_config (some preview models reject thinking params)
                logger.warning(
                    f"Model {model_name} rejected primary config ({inner_err}); retrying without thinking_config"
                )
                try:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(
                            temperature=temperature,
                            response_mime_type="application/json",
                        ),
                    )
                except Exception as inner_err2:
                    if _is_rate_limit_error(inner_err2):
                        raise inner_err2
                    response = client.models.generate_content(
                        model=model_name,
                        contents=contents,
                        config=types.GenerateContentConfig(temperature=temperature),
                    )

            if response and response.text:
                parsed = _extract_json_from_text(response.text)
                elapsed = time.monotonic() - t0
                usage = getattr(response, "usage_metadata", None)
                usage_str = ""
                if usage:
                    usage_str = (
                        f" (tokens: in={usage.prompt_token_count or 0}, "
                        f"thoughts={usage.thoughts_token_count or 0}, "
                        f"out={usage.candidates_token_count or 0})"
                    )
                logger.info(
                    f"Successfully generated response with {model_name} in {elapsed:.2f}s{usage_str}"
                )
                return parsed
        except Exception as e:
            last_exception = e
            if _is_rate_limit_error(e):
                logger.warning(f"Model {model_name} hit rate/quota limit (429) — rotating to next model...")
                time.sleep(0.8)
            else:
                logger.warning(f"Model {model_name} failed: {e}")

    raise RuntimeError(f"Không thể nhận phản hồi từ Gemini API: {last_exception}")


_RESEARCH_SCHEMA_SNIPPET = """
ĐỊNH DẠNG ĐẦU RA BẮT BUỘC — CHỈ TRẢ VỀ RAW JSON HỢP LỆ THEO SCHEMA SAU:
{
  "mode": "research_deck",
  "title": "Tiêu đề học thuật/nghiên cứu tổng quát của bài thuyết trình",
  "subtitle": "Phụ đề tóm lược phạm vi nghiên cứu",
  "teacher_name": "Tác giả / Nhóm thuyết trình (hoặc null)",
  "subject": "Lĩnh vực / Học phần / Môn học",
  "chapters": [
    {
      "chapter_number": "Đúng nhãn gốc: 'Chương 1', 'Chương 2' CHỈ KHI tài liệu có nhiều Chương; nếu cả file chỉ có 1 Chương gồm các mục I, II thì dùng 'Mục I', 'Mục II' (CẤM tự bịa Chương 2)",
      "title": "Tên chương / phần nghiên cứu",
      "overview": "1 câu khái quát trọng tâm chương (12-20 từ)",
      "sections": [
        {
          "numbering": "I",
          "header": "Tên mục sạch không lặp số thứ tự",
          "layout": "cards | two_columns | comparison | numbered_steps | timeline | stats_kpi | chart | table | highlight | bullets",
          "summary": "1 câu luận điểm cốt lõi của slide (10-18 từ)",
          "speaker_notes": "2-4 câu lời thoại thuyết trình diễn giải sâu hơn từ nội dung sách gốc",
          "is_data_placeholder": false,
          "research_suggestion": null,
          "items": [
            {
              "label": "1.",
              "title": "Tiêu đề ý gọn (<= 8 từ)",
              "details": ["Ý phân tích ngắn gọn 1", "Ý phân tích 2"],
              "highlight": "Kết luận / Ví dụ đắt giá (<= 22 từ) hoặc null"
            }
          ],
          "kpi_metrics": [
            {
              "value": "74.2% (chỉ điền khi layout='stats_kpi', còn lại để [])",
              "label": "Tên chỉ số",
              "trend": "+12% YoY hoặc 'Mẫu gợi ý'",
              "description": "1 dòng giải thích ý nghĩa"
            }
          ],
          "chart_data": {
            "chart_type": "bar | line | pie (chỉ điền khi layout='chart', còn lại để null)",
            "title": "Tên biểu đồ",
            "unit": "%",
            "categories": ["Nhóm A", "Nhóm B", "Nhóm C"],
            "series": [{"name": "Chỉ số 1", "values": [25, 45, 70]}],
            "source_note": "Nguồn số liệu hoặc ghi chú 'Số liệu mẫu minh họa'"
          },
          "table_data": {
            "headers": ["Tiêu chí", "Mô hình A", "Mô hình B"],
            "rows": [["Đặc điểm", "Ý ngắn A", "Ý ngắn B"]],
            "caption": "Ghi chú bảng (chỉ điền khi layout='table', còn lại để null)"
          }
        }
      ]
    }
  ]
}
Khi slide có "is_data_placeholder": true, BẮT BUỘC điền "research_suggestion":
{
  "missing_data": "Mô tả chính xác số liệu/bằng chứng cần tìm thêm",
  "why_needed": "Vì sao số liệu này giúp bài nghiên cứu thuyết phục hơn",
  "suggested_sources": ["Nguồn uy tín 1", "Nguồn uy tín 2", "Nguồn uy tín 3"],
  "search_queries": ["từ khóa tìm kiếm 1", "search query 2"],
  "how_to_fill": "Hướng dẫn nhanh cách nhập số liệu vào biểu đồ/bảng/KPI này"
}
Chỉ trả về raw JSON hợp lệ, KHÔNG kèm markdown ```json.
"""


def _extract_book_batch_notes(batch_images: List[Image.Image], batch_idx: int, page_start: int) -> dict:
    """Stage 1 of Map-Reduce for long book chapters (> 8 pages): high-RPD Flash Lite extraction per batch."""
    page_end = page_start + len(batch_images) - 1
    prompt = (
        f"Bạn đang đọc Đợt {batch_idx} (Trang {page_start} đến Trang {page_end}) của một cuốn sách / tài liệu dài.\n"
        "Hãy trích xuất đầy đủ, trung thực mọi thông tin học thuật quan trọng từ các trang này dưới dạng JSON:\n"
        "- Giữ nguyên tên Chương/Mục, khái niệm, luận điểm chính, công thức, mốc thời gian, bảng biểu, số liệu thật có trong trang.\n"
        "- Ghi chú rõ các luận điểm lớn đang thiếu số liệu chứng minh (data_gaps) để bước tổng hợp tạo slide mẫu gợi ý số liệu.\n"
        "Trả về DUY NHẤT raw JSON:\n"
        "{\n"
        f'  "page_range": "{page_start}-{page_end}",\n'
        '  "detected_subject": "Lĩnh vực/Môn học",\n'
        '  "chapter_headings": ["..."],\n'
        '  "key_topics": [\n'
        '    {"topic": "Tên chủ đề/mục", "facts": ["..."], "numbers_or_tables": ["..."], "quotes_or_formulas": ["..."]}\n'
        "  ],\n"
        '  "data_gaps": ["Luận điểm trong sách thiếu số liệu thống kê cụ thể..."]\n'
        "}"
    )
    # Uses 'fast_batch' tier (Flash Lite 15 RPM / 500 RPD) to protect flagship RPD quota!
    return _call_gemini_json([prompt] + batch_images, temperature=0.1, tier="fast_batch")


def _split_text_chunks(text: str, max_chars: int = 16000) -> List[str]:
    """Splits long digital PDF/DOCX text on paragraph boundaries for Map-Reduce synthesis."""
    cleaned = (text or "").strip()
    if not cleaned:
        return []
    if len(cleaned) <= max_chars:
        return [cleaned]

    chunks: List[str] = []
    cur: List[str] = []
    cur_len = 0
    for para in cleaned.split("\n\n"):
        p_len = len(para) + 2
        if cur and (cur_len + p_len > max_chars):
            chunks.append("\n\n".join(cur))
            cur = [para]
            cur_len = p_len
        else:
            cur.append(para)
            cur_len += p_len
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def _extract_text_chunk_notes(chunk_text: str, chunk_idx: int, total_chunks: int) -> dict:
    """Stage 1 of Map-Reduce for long digital PDF / Word documents using high-RPD Flash Lite."""
    prompt = (
        f"Bạn đang đọc Phần {chunk_idx}/{total_chunks} của một tài liệu PDF / Word dài.\n"
        "Hãy trích xuất đầy đủ, trung thực mọi thông tin học thuật quan trọng dưới dạng JSON:\n"
        "- Giữ nguyên cấu trúc Chương/Mục, khái niệm, luận điểm, bảng số liệu thật, công thức, mốc thời gian.\n"
        "- Ghi nhận rõ các luận điểm lớn còn thiếu số liệu chứng minh (data_gaps) để bước tổng hợp tạo slide mẫu gợi ý số liệu.\n"
        "Trả về DUY NHẤT raw JSON:\n"
        "{\n"
        f'  "chunk": "{chunk_idx}/{total_chunks}",\n'
        '  "detected_subject": "Lĩnh vực/Môn học",\n'
        '  "chapter_headings": ["..."],\n'
        '  "key_topics": [\n'
        '    {"topic": "Tên chủ đề/mục", "facts": ["..."], "numbers_or_tables": ["..."], "quotes_or_formulas": ["..."]}\n'
        "  ],\n"
        '  "data_gaps": ["Luận điểm trong tài liệu thiếu số liệu thống kê cụ thể..."]\n'
        "}\n\n"
        f"NỘI DUNG PHẦN {chunk_idx}/{total_chunks}:\n{chunk_text}"
    )
    return _call_gemini_json([prompt], temperature=0.1, tier="fast_batch")


def parse_lesson_plan_inputs(
    images: Optional[List[Image.Image]] = None,
    text_blocks: Optional[List[str]] = None,
    expand_abbreviations: bool = True,
    mode: PresentationMode = "lesson_plan",
) -> LessonPlan:
    """
    Unified AI digitization & research synthesis supporting Images, PDF (text & scanned),
    Word (.docx), and mixed uploads.
    """
    prepared = [_prepare_image_for_vision(img) for img in (images or [])]
    combined_text = "\n\n".join(t.strip() for t in (text_blocks or []) if t and t.strip()).strip()

    if not prepared and not combined_text:
        raise ValueError("Không có nội dung ảnh hoặc văn bản nào để xử lý.")

    if mode == "research_deck":
        return _parse_research_deck_inputs(prepared, combined_text)

    rulebook = load_slide_generation_rules("lesson_plan")
    abbreviation_mode = (
        "CHẾ ĐỘ VIẾT TẮT: BẬT — Áp dụng giải mã chữ viết tắt tiếng Việt theo đúng ngữ cảnh môn học, tuyệt đối bảo toàn công thức/ký hiệu khoa học."
        if expand_abbreviations
        else "CHẾ ĐỘ VIẾT TẮT: TẮT — Giữ nguyên cách viết và ký hiệu viết tắt như trong tài liệu gốc."
    )

    lesson_schema = (
        "ĐỊNH DẠNG ĐẦU RA BẮT BUỘC — CHỈ TRẢ VỀ JSON HỢP LỆ THEO ĐÚNG SCHEMA SAU:\n"
        "{\n"
        '  "mode": "lesson_plan",\n'
        '  "title": "Tên tổng quát của cả tài liệu / bài giảng",\n'
        '  "subtitle": "Phụ đề ngắn gọn hoặc null",\n'
        '  "teacher_name": "Tên giáo viên / tác giả nếu có hoặc null",\n'
        '  "subject": "Tên môn học / chủ đề nếu nhận diện được hoặc null",\n'
        '  "chapters": [\n'
        "    {\n"
        '      "chapter_number": "Đúng nhãn gốc: dùng \'Chương 1\', \'Chương 2\' CHỈ KHI tài liệu thực sự có nhiều Chương; nếu cả tài liệu chỉ là 1 Chương gồm các mục lớn I, II thì đặt tên Chương ở title và dùng \'Mục I\', \'Mục II\' (TUYỆT ĐỐI KHÔNG tự bịa Chương 2)",\n'
        '      "title": "Tên chương / chủ đề lớn",\n'
        '      "overview": "1 câu tóm tắt phạm vi chương (12-20 từ) cho trang chuyển Chương.",\n'
        '      "sections": [\n'
        "        {\n"
        '          "numbering": "I",\n'
        '          "header": "Tên mục lớn (không lặp số thứ tự)",\n'
        '          "layout": "cards | two_columns | comparison | numbered_steps | timeline | stats_kpi | table | highlight | bullets",\n'
        '          "summary": "1 câu dẫn nhập ngắn gọn (10-18 từ) dưới tiêu đề slide.",\n'
        '          "items": [\n'
        "            {\n"
        '              "label": "1.",\n'
        '              "title": "Tiêu đề ý chính gọn (<= 8 từ)",\n'
        '              "details": ["Ý chi tiết 1", "Ý chi tiết 2"],\n'
        '              "highlight": "Điểm nhấn / Công thức / Ví dụ tiêu biểu (<= 22 từ) hoặc null"\n'
        "            }\n"
        "          ]\n"
        "        }\n"
        "      ]\n"
        "    }\n"
        "  ]\n"
        "}\n"
        "Chỉ trả về raw JSON hợp lệ, KHÔNG kèm markdown ```json."
    )

    # Clean digital text (PDF/DOCX with zero scanned images) doesn't need heavy vision OCR:
    # route to high-speed, 500-RPD Flash Lite (fast_batch) for 5-10x faster turnaround.
    # Handwritten photos / scanned PDF pages keep flagship Vision ('quality' with capped thinking).
    active_tier: Literal["quality", "fast_batch"] = "quality" if prepared else "fast_batch"

    # For very long DOCX/PDF lesson plans (> 32k chars), Map-Reduce in parallel first so nothing gets truncated
    if len(combined_text) > 32000:
        chunks = _split_text_chunks(combined_text, max_chars=16000)

        def _run_chunk(args: Tuple[int, str]) -> dict:
            idx, ch_txt = args
            if idx > 1:
                time.sleep(0.25 * (idx - 1))
            return _extract_text_chunk_notes(ch_txt, idx, len(chunks))

        with ThreadPoolExecutor(max_workers=min(3, len(chunks))) as pool:
            extracted = list(pool.map(_run_chunk, enumerate(chunks, 1)))

        prompt = (
            "Bạn là chuyên gia số hóa giáo án và Kiến trúc sư Thiết kế Slide Thuyết trình.\n"
            "Dưới đây là toàn bộ nội dung đã được trích xuất từ tài liệu Word/PDF dài.\n"
            "Hãy chuyển hóa thành bài giảng PowerPoint chuẩn Chương–Mục tuân thủ NGHIÊM NGẶT bộ quy tắc:\n\n"
            f"{rulebook}\n\n{abbreviation_mode}\n\n{lesson_schema}\n\n"
            f"DỮ LIỆU TRÍCH XUẤT:\n{json.dumps(extracted, ensure_ascii=False)}"
        )
        data = _call_gemini_json([prompt] + prepared, temperature=0.15, tier=active_tier)
    else:
        source_note = (
            "Bạn nhận được nội dung văn bản trích xuất từ tài liệu Word (.docx) / PDF (.pdf)"
            + (" kèm theo ảnh chụp trang tài liệu" if prepared else "")
            + "."
            if combined_text
            else "Bạn nhận được 1 hoặc nhiều ảnh chụp vở ghi / giáo án viết tay theo đúng thứ tự trang."
        )
        text_section = f"\n\nNỘI DUNG TÀI LIỆU GỐC:\n{combined_text}" if combined_text else ""
        detail_hint = (
            "\nLƯU Ý PHÂN CẤP CHƯƠNG/MỤC & TÁCH SLIDE:\n"
            "- TRUNG THỰC CẤP CHƯƠNG/MỤC: Nếu toàn bộ tài liệu chỉ có 1 Chương duy nhất (VD: Chương 1) và bên trong chia thành mục I., II., III., "
            "đặt tên Chương đó làm `title`, còn `chapter_number` trong `chapters` BẮT BUỘC ghi đúng `'Mục I'`, `'Mục II'`, `'Mục III'` — TUYỆT ĐỐI KHÔNG bịa thành `'Chương 1'`, `'Chương 2'`!\n"
            "- TÁCH TIỂU MỤC ĐỘC LẬP: Khi mục lớn (I, II) có các tiểu mục con độc lập khác chủ đề (1., 2., 3.), "
            "BẮT BUỘC tách mỗi tiểu mục thành 1 section (slide) riêng biệt và đánh số đơn gọn sạch `numbering`: `'1'`, `'2'`, `'3'`... (TUYỆT ĐỐI KHÔNG ghi kiểu ghép `'I.1'`, `'II.1'` vì tên `Mục I`/`Mục II` đã nằm trên thanh tiêu đề rồi).\n"
            "- CHỈ đặt 2–3 thẻ/cột cạnh nhau trên cùng 1 slide khi đó là so sánh/đối chiếu/tương đồng (VD: trước 1945 vs sau 1945, "
            "Duy vật vs Duy tâm) hoặc các thành phần/giai đoạn của CÙNG 1 chủ đề duy nhất; KHÔNG gộp 2 tiểu mục khác chủ đề vào chung 1 slide.\n"
            if len(combined_text) > 6000
            else "\nLƯU Ý PHÂN CẤP: Tuyệt đối không bịa thêm 'Chương 2' nếu tài liệu chỉ có 1 Chương (dùng 'Mục I', 'Mục II'). Khi một mục lớn có nhiều tiểu mục độc lập khác chủ đề, tách mỗi tiểu mục thành 1 slide riêng; chỉ đặt 2–3 thẻ/cột chung 1 slide khi so sánh/đối chiếu hoặc cùng 1 chủ đề.\n"
        )
        prompt = (
            "Bạn là chuyên gia OCR học thuật tiếng Việt và Kiến trúc sư Thiết kế Slide Thuyết trình.\n"
            f"{source_note}\n"
            "Hãy đọc đầy đủ toàn bộ tài liệu và tuân thủ NGHIÊM NGẶT bộ quy tắc dưới đây:\n\n"
            f"{rulebook}\n\n{abbreviation_mode}{detail_hint}\n\n{lesson_schema}{text_section}"
        )
        data = _call_gemini_json([prompt] + prepared, temperature=0.15, tier=active_tier)

    data["mode"] = "lesson_plan"
    return normalize_lesson_plan(LessonPlan(**data))


def parse_lesson_plan_images(
    images: List[Image.Image],
    expand_abbreviations: bool = True,
    mode: PresentationMode = "lesson_plan",
) -> LessonPlan:
    """Backward-compatible wrapper for image-only callers."""
    return parse_lesson_plan_inputs(
        images=images,
        text_blocks=None,
        expand_abbreviations=expand_abbreviations,
        mode=mode,
    )


def _parse_research_deck_inputs(
    prepared_images: List[Image.Image],
    combined_text: str = "",
) -> LessonPlan:
    """
    Turns Images, digital PDFs, scanned PDFs, or Word (.docx) documents into a Research Presentation Deck.
    Automatically runs 2-stage Map-Reduce on high-quota Flash Lite (15 RPM / 500 RPD) when content is large,
    followed by 1 flagship Flash synthesis call.
    """
    rulebook = load_slide_generation_rules("research_deck")
    needs_map_reduce = (
        len(prepared_images) > 8
        or len(combined_text) > 28000
        or (bool(prepared_images) and len(combined_text) > 12000)
    )

    # Digital text-only PDF/DOCX runs on fast 500-RPD Flash Lite (10-15s vs 60-220s on overloaded flagship);
    # Scanned/photographed book pages keep flagship Vision ('quality' with LOW thinking).
    synth_tier: Literal["quality", "fast_batch"] = "quality" if prepared_images else "fast_batch"

    if needs_map_reduce:
        logger.info(
            f"Running parallel 2-stage Map-Reduce research extraction: {len(prepared_images)} images, {len(combined_text)} text chars"
        )
        extracted_batches: List[dict] = []

        # Map Stage A: Digital text chunks in parallel (up to 3 workers on 15-RPM Flash Lite)
        if combined_text:
            text_chunks = _split_text_chunks(combined_text, max_chars=16000)

            def _run_text_chunk(args: Tuple[int, str]) -> dict:
                idx, ch_txt = args
                if idx > 1:
                    time.sleep(0.25 * (idx - 1))
                return _extract_text_chunk_notes(ch_txt, idx, len(text_chunks))

            with ThreadPoolExecutor(max_workers=min(3, len(text_chunks))) as pool:
                extracted_batches.extend(pool.map(_run_text_chunk, enumerate(text_chunks, 1)))

        # Map Stage B: Image batches in parallel (up to 3 workers on 15-RPM Flash Lite)
        if prepared_images:
            batch_size = 8
            image_jobs = [
                (idx, start, prepared_images[start : start + batch_size])
                for idx, start in enumerate(range(0, len(prepared_images), batch_size), 1)
            ]

            def _run_img_batch(args: Tuple[int, int, List[Image.Image]]) -> dict:
                idx, start, batch = args
                if idx > 1:
                    time.sleep(0.35 * (idx - 1))
                return _extract_book_batch_notes(batch, idx, start + 1)

            with ThreadPoolExecutor(max_workers=min(3, len(image_jobs))) as pool:
                extracted_batches.extend(pool.map(_run_img_batch, image_jobs))

        synth_prompt = (
            "Bạn là Giám đốc Nghiên cứu Học thuật & Chuyên gia Thiết kế Thuyết trình (chuẩn McKinsey / Hội thảo Khoa học).\n"
            "Dưới đây là toàn bộ nội dung đã được trích xuất đầy đủ từ tài liệu gốc (PDF / Word / Ảnh trang sách).\n"
            "Hãy tổng hợp thành một BÀI THUYẾT TRÌNH NGHIÊN CỨU CHUẨN CHỈ, trực quan, đa dạng hình thức "
            "(biểu đồ `chart`, bảng ma trận `table`, chỉ số `stats_kpi`, dòng thời gian `timeline`, thẻ `cards`, so sánh `comparison`), "
            "đồng thời chủ động tạo 1–2 **Slide Mẫu Gợi ý Số liệu** (`is_data_placeholder: true` + `research_suggestion`) "
            "cho những luận điểm cần bổ sung số liệu thực chứng!\n\n"
            f"{rulebook}\n\n"
            f"{_RESEARCH_SCHEMA_SNIPPET}\n\n"
            f"DỮ LIỆU TRÍCH XUẤT TỪ TÀI LIỆU GỐC:\n{json.dumps(extracted_batches, ensure_ascii=False)}"
        )
        data = _call_gemini_json([synth_prompt], temperature=0.25, tier=synth_tier)
    else:
        text_section = f"\n\nNỘI DUNG VĂN BẢN TỪ TÀI LIỆU (PDF / WORD):\n{combined_text}" if combined_text else ""
        src_desc = (
            f"{len(prepared_images)} trang ảnh"
            if prepared_images and not combined_text
            else (
                "tài liệu văn bản PDF / Word"
                if combined_text and not prepared_images
                else f"tài liệu PDF/Word kèm {len(prepared_images)} trang ảnh"
            )
        )
        prompt = (
            "Bạn là Giám đốc Nghiên cứu Học thuật & Chuyên gia Thiết kế Thuyết trình (chuẩn McKinsey / Hội thảo Khoa học).\n"
            f"Bạn nhận được {src_desc} chuyên ngành.\n"
            "Hãy đọc sâu toàn bộ nội dung và xây dựng một BÀI THUYẾT TRÌNH NGHIÊN CỨU CHUẨN CHỈ "
            "vừa đầy đủ thông tin cốt lõi, vừa trình bày trực quan bằng biểu đồ (`chart`), bảng ma trận (`table`), "
            "chỉ số (`stats_kpi`), dòng thời gian (`timeline`), thẻ (`cards`), so sánh (`comparison`) — "
            "và chủ động tạo 1–2 **Slide Mẫu Gợi ý Số liệu** (`is_data_placeholder: true` + `research_suggestion`) "
            "ở những chỗ bài nghiên cứu cần bổ sung thêm số liệu thống kê thực tế!\n\n"
            f"{rulebook}\n\n"
            f"{_RESEARCH_SCHEMA_SNIPPET}{text_section}"
        )
        data = _call_gemini_json([prompt] + prepared_images, temperature=0.22, tier=synth_tier)

    data["mode"] = "research_deck"
    plan = normalize_lesson_plan(LessonPlan(**data))
    return plan


def optimize_lesson_plan_layout(plan: LessonPlan) -> LessonPlan:
    """
    Uses Gemini + the active mode's rulebook to refine sequential numbering,
    balance card/column density, add visual diversity (charts/tables/KPIs/timelines in research mode),
    and polish summaries.
    """
    current_json = plan.model_dump(exclude={"style", "sections", "slide_overrides"})
    rulebook = load_slide_generation_rules(plan.mode)

    prompt = (
        "Bạn là chuyên gia thiết kế bài thuyết trình PowerPoint chuẩn học thuật & điều hành.\n"
        "Hãy tối ưu dữ liệu JSON dưới đây theo NGHIÊM NGẶT bộ quy tắc sau:\n\n"
        f"{rulebook}\n\n"
        "YÊU CẦU BỔ SUNG:\n"
        "- Giữ nguyên 100% kiến thức, số liệu và ví dụ thực tế của người dùng, KHÔNG tự bịa hay xóa mất ý.\n"
        "- Nếu một slide đang gộp 2–3 tiểu mục độc lập khác chủ đề (ví dụ '1. Các thời kỳ phát triển' và '2. Cách mạng trong triết học') vào chung 1 slide, BẮT BUỘC tách thành các section/slide riêng với số đơn gọn sạch `'1'`, `'2'`, `'3'`... (KHÔNG dùng kiểu ghép `'I.1'`, `'II.1'`). Chỉ giữ chung 2–3 cột/thẻ trên 1 slide khi là so sánh/đối chiếu/tương đồng hoặc các thành phần/giai đoạn của CÙNG 1 chủ đề.\n"
        "- Đánh số đơn liền mạch `1, 2, 3...` (bên trong Mục I/II) hoặc `I, II, III...` (bên trong Chương 1/2); không lặp layout quá 2 slide liên tiếp.\n"
        "- Giữ nguyên cấu trúc chart_data / table_data / kpi_metrics / research_suggestion nếu đã có.\n"
        "- Trả về DUY NHẤT raw JSON hợp lệ theo đúng schema đầu vào.\n\n"
        f"INPUT JSON:\n{json.dumps(current_json, ensure_ascii=False)}"
    )

    optimized_data = _call_gemini_json([prompt], temperature=0.25, tier="fast_batch")
    optimized = normalize_lesson_plan(LessonPlan(**optimized_data))
    optimized.mode = plan.mode
    optimized.style = plan.style
    optimized.slide_overrides = plan.slide_overrides
    return optimized


def get_sample_lesson_plan() -> LessonPlan:
    """
    Returns a realistic multi-chapter Vietnamese lesson plan modeled after sampledata/ptby1..4.jpg.
    """
    return LessonPlan(
        mode="lesson_plan",
        title="Dẫn Luận Ngôn Ngữ Học",
        subtitle="Nguồn gốc, hệ thống tín hiệu và loại hình ngôn ngữ",
        teacher_name="Giảng viên Ngôn ngữ học",
        subject="Ngôn ngữ học đại cương",
        chapters=[
            ChapterItem(
                chapter_number="Chương 2",
                title="Nguồn gốc và quá trình phát triển ngôn ngữ",
                overview="Tìm hiểu các giả thuyết kinh điển về nguồn gốc ngôn ngữ và quy luật vận động phát triển của hệ thống ngôn ngữ.",
                sections=[
                    SectionItem(
                        numbering="I",
                        header="Nguồn gốc ngôn ngữ",
                        layout="two_columns",
                        summary="Đối chiếu các giả thuyết truyền thống với quan điểm khoa học về vai trò của lao động.",
                        items=[
                            SubItem(
                                label="1.",
                                title="Các giả thuyết về nguồn gốc ngôn ngữ",
                                details=[
                                    "Thuyết tượng thanh: mô phỏng âm thanh tự nhiên",
                                    "Thuyết tiếng kêu trong lao động",
                                    "Thuyết khế ước xã hội",
                                    "Thuyết ngôn ngữ cử chỉ",
                                ],
                            ),
                            SubItem(
                                label="2.",
                                title="Quan điểm duy vật khoa học",
                                details=[
                                    "Ngôn ngữ bắt nguồn trực tiếp từ lao động tập thể",
                                    "Nhu cầu giao tiếp, phối hợp hành động thúc đẩy tư duy và phát âm",
                                ],
                                highlight="Lao động là điều kiện quyết định sự ra đời của ngôn ngữ loài người",
                            ),
                        ],
                    ),
                    SectionItem(
                        numbering="II",
                        header="Quá trình phát triển của ngôn ngữ",
                        layout="timeline",
                        summary="Ngôn ngữ phát triển qua 5 giai đoạn lịch sử gắn liền với sự phát triển cộng đồng người.",
                        items=[
                            SubItem(label="GĐ 1", title="Ngôn ngữ bộ lạc", details=["Gắn với cộng đồng thị tộc sơ khai"]),
                            SubItem(label="GĐ 2", title="Ngôn ngữ khu vực", details=["Hình thành khi giao lưu theo vùng lãnh thổ"]),
                            SubItem(label="GĐ 3", title="Ngôn ngữ dân tộc", details=["Thống nhất tương đối trên phạm vi quốc gia"]),
                            SubItem(label="GĐ 4", title="Ngôn ngữ văn hóa", details=["Chuẩn hóa trong giáo dục, hành chính, văn học"]),
                            SubItem(label="GĐ 5", title="Cộng đồng tương lai", details=["Xu hướng hội nhập và giao lưu quốc tế"]),
                        ],
                    ),
                    SectionItem(
                        numbering="III",
                        header="Quy luật phát triển của ngôn ngữ",
                        layout="cards",
                        summary="Ngôn ngữ biến đổi từ từ, liên tục và không đồng đều giữa các bình diện.",
                        items=[
                            SubItem(
                                label="01",
                                title="Quy luật phát triển chung",
                                details=[
                                    "Diễn ra từ từ, không nhảy vọt",
                                    "Tạo yếu tố mới, loại dần yếu tố cũ",
                                    "Phát triển không đồng đều giữa các bộ phận",
                                ],
                            ),
                            SubItem(
                                label="02",
                                title="Âm vị (Ngữ âm)",
                                details=[
                                    "Phụ âm: 23 âm vị",
                                    "Nguyên âm: 16 âm vị",
                                    "Bán âm: 2 âm vị",
                                    "Thanh điệu: 6 thanh",
                                ],
                                highlight="Biến đổi chậm nhất — thay đổi là thay đổi toàn hệ thống",
                            ),
                            SubItem(
                                label="03",
                                title="Từ vựng",
                                details=[
                                    "Nhạy bén nhất với biến đổi đời sống & xã hội",
                                    "Liên tục bổ sung từ mới và chuyển nghĩa",
                                ],
                                highlight="Bộ phận phát triển nhanh nhất trong ngôn ngữ",
                            ),
                        ],
                    ),
                ],
            ),
            ChapterItem(
                chapter_number="Chương 3",
                title="Ngôn ngữ là một hệ thống tín hiệu",
                overview="Phân tích kết cấu nội tại, các đơn vị ngôn ngữ, mối quan hệ hệ thống và bản chất tín hiệu đặc biệt.",
                sections=[
                    SectionItem(
                        numbering="I",
                        header="Hệ thống và kết cấu trong ngôn ngữ",
                        layout="cards",
                        summary="Hệ thống gồm nhiều yếu tố có mối liên hệ chặt chẽ, tổ chức thành 4 cấp độ đơn vị cơ bản.",
                        items=[
                            SubItem(
                                label="1.",
                                title="Âm vị",
                                details=[
                                    "Đơn vị nhỏ nhất, không có nghĩa",
                                    "Chức năng: phân biệt nghĩa và nhận diện từ",
                                ],
                            ),
                            SubItem(
                                label="2.",
                                title="Hình vị (Tiếng)",
                                details=[
                                    "Đơn vị nhỏ nhất có nghĩa",
                                    "Gồm nghĩa thực, ngữ pháp, biểu thái",
                                ],
                            ),
                            SubItem(
                                label="3.",
                                title="Từ",
                                details=[
                                    "Đơn vị cơ bản của ngôn ngữ, có nghĩa độc lập",
                                    "Chức năng chính: định danh và tạo câu",
                                ],
                            ),
                            SubItem(
                                label="4.",
                                title="Câu",
                                details=[
                                    "Kết hợp của một hay nhiều từ theo trật tự",
                                    "Chức năng trực tiếp: thông báo trong giao tiếp",
                                ],
                            ),
                        ],
                    ),
                    SectionItem(
                        numbering="II",
                        header="Các mối quan hệ trong ngôn ngữ",
                        layout="two_columns",
                        summary="Bốn trục quan hệ cơ bản liên kết mọi đơn vị ngôn ngữ thành chỉnh thể thống nhất.",
                        items=[
                            SubItem(
                                label="1.",
                                title="Quan hệ tuyến tính (Ngữ đoạn)",
                                details=[
                                    "Nối tiếp các đơn vị thành chuỗi lời nói theo trục ngang",
                                    "Âm vị + âm vị → hình vị; hình vị + hình vị → từ",
                                ],
                                highlight="VD: 'Tôi đi học' — không nhất thiết đứng sát nhau",
                            ),
                            SubItem(
                                label="2.",
                                title="Quan hệ hệ hình (Liên tưởng)",
                                details=[
                                    "Các yếu tố cùng loại thay thế nhau tại cùng vị trí theo trục dọc",
                                ],
                            ),
                            SubItem(
                                label="3.",
                                title="Quan hệ cấp độ",
                                details=[
                                    "Thành tố: đơn vị cấp thấp tạo nên cấp cao",
                                    "Bao hàm: đơn vị cấp cao chứa đơn vị cấp thấp",
                                ],
                            ),
                            SubItem(
                                label="4.",
                                title="Quan hệ đồng nhất và đối lập",
                                details=[
                                    "Đồng nhất: giống nhau ở phương diện đặc trưng",
                                    "Đối lập: khác nhau tạo giá trị khu biệt",
                                ],
                            ),
                        ],
                    ),
                    SectionItem(
                        numbering="III",
                        header="Bản chất tín hiệu của ngôn ngữ",
                        layout="comparison",
                        summary="Tín hiệu ngôn ngữ là sự thống nhất hai mặt với tính võ đoán và tính tuyến tính đặc trưng.",
                        items=[
                            SubItem(
                                label="A.",
                                title="Cấu trúc hai mặt của tín hiệu",
                                details=[
                                    "Cái biểu hiện (mặt vật chất – hình thức âm thanh)",
                                    "Cái được biểu hiện (mặt nội dung – khái niệm ý nghĩa)",
                                ],
                                highlight="Hai mặt gắn bó không tách rời như hai mặt tờ giấy",
                            ),
                            SubItem(
                                label="B.",
                                title="Đặc trưng cơ bản của tín hiệu",
                                details=[
                                    "Tính võ đoán: không có mối liên hệ tự nhiên tất yếu giữa âm và nghĩa",
                                    "Tính tuyến tính: diễn ra theo trục thời gian, không phát âm đồng thời",
                                ],
                            ),
                        ],
                    ),
                ],
            ),
            ChapterItem(
                chapter_number="Chương 4",
                title="Các ngôn ngữ trên thế giới & Ngôn ngữ đơn lập",
                overview="Khái quát đặc điểm hệ thống tín hiệu đặc biệt và các đặc trưng tiêu biểu của loại hình ngôn ngữ đơn lập.",
                sections=[
                    SectionItem(
                        numbering="I",
                        header="Ngôn ngữ là hệ thống tín hiệu đặc biệt",
                        layout="highlight",
                        summary="Phức tạp, đa trị, nhiều cấp độ và vận động trên cả trục đồng đại lẫn lịch đại.",
                        items=[
                            SubItem(
                                label="1.",
                                title="Hệ thống phức tạp & không đồng loại",
                                details=[
                                    "Số lượng đơn vị lớn, không xác định tuyệt đối",
                                    "Gồm nhiều hệ thống con: Ngữ âm, Từ vựng, Ngữ pháp, Phong cách",
                                ],
                            ),
                            SubItem(
                                label="2.",
                                title="Đa trị, nhiều cấp độ & độc lập tương đối",
                                details=[
                                    "Một vỏ âm thanh có thể đa nghĩa hoặc đồng âm",
                                    "Tồn tại song song trục đồng đại (hiện tại) và lịch đại (lịch sử)",
                                ],
                            ),
                        ],
                    ),
                    SectionItem(
                        numbering="II",
                        header="Đặc trưng của ngôn ngữ đơn lập",
                        layout="two_columns",
                        summary="Tiếng Việt thuộc loại hình ngôn ngữ đơn lập (phi hình thái, không biến hình).",
                        items=[
                            SubItem(
                                label="1.",
                                title="Hai cách hiểu về tính đơn lập",
                                details=[
                                    "Về ngữ âm: tương đồng tính đơn tiết của từ và hình vị",
                                    "Về ngữ pháp: từ tồn tại độc lập, không chia căn tố – phụ tố",
                                ],
                            ),
                            SubItem(
                                label="2.",
                                title="Đặc điểm ngữ pháp tiêu biểu",
                                details=[
                                    "Từ không biến đổi hình thái (không chia thì, ngôi, giống, số)",
                                    "Biểu thị quan hệ ngữ pháp chủ yếu bằng hư từ và trật tự từ",
                                ],
                                highlight="VD: 'Tôi là nông dân' ≠ 'Nông dân là tôi'",
                            ),
                        ],
                    ),
                ],
            ),
        ],
    )


def get_sample_research_plan() -> LessonPlan:
    """
    Returns a complete Research Presentation Deck sample showcasing ALL visual research layouts:
    stats_kpi, native chart (bar & line), comparison table, horizontal timeline,
    speaker notes, and proactive Data-Gap Template slides with actionable research suggestions.
    """
    return LessonPlan(
        mode="research_deck",
        title="Chuyển Đổi Số Trong Giáo Dục Đại Học",
        subtitle="Phân tích khung lý thuyết, thực trạng chuyển dịch và khuyến nghị chiến lược giai đoạn 2020–2030",
        teacher_name="Nhóm Nghiên Cứu Khoa Học",
        subject="Báo cáo Nghiên cứu Chuyên đề",
        chapters=[
            ChapterItem(
                chapter_number="Phần 1",
                title="Đặt Vấn Đề & Khung Lý Thuyết Nghiên Cứu",
                overview="Xác định bối cảnh chuyển dịch mô hình đào tạo, các trụ cột công nghệ và tiêu chí đánh giá mức độ trưởng thành số.",
                sections=[
                    SectionItem(
                        numbering="I",
                        header="Bối cảnh & Các chỉ số động lực chuyển đổi",
                        layout="stats_kpi",
                        summary="Bốn động lực định lượng cốt lõi thúc đẩy đại học tái cấu trúc mô hình giảng dạy số.",
                        speaker_notes="Mở đầu bài thuyết trình bằng 4 con số nền tảng giúp hội đồng hình dung quy mô chuyển dịch toàn cầu trước khi đi sâu vào khung phân tích của chương sách.",
                        kpi_metrics=[
                            KpiMetric(
                                value="78%",
                                label="Trường ĐH áp dụng Blended Learning",
                                trend="Xu hướng toàn cầu",
                                description="Kết hợp linh hoạt giảng đường trực tiếp và học liệu số",
                            ),
                            KpiMetric(
                                value="3.2x",
                                label="Tốc độ tăng trưởng học liệu mở",
                                trend="2020 – 2025",
                                description="MOOCs và bài giảng tương tác tăng mạnh sau đại dịch",
                            ),
                            KpiMetric(
                                value="64%",
                                label="Sinh viên ưu tiên học tập cá nhân hóa",
                                trend="Khảo sát người học",
                                description="Nhu cầu phản hồi tức thời và lộ trình theo năng lực",
                            ),
                            KpiMetric(
                                value="4 Trụ cột",
                                label="Khung trưởng thành số đại học",
                                trend="Mô hình chuẩn",
                                description="Hạ tầng • Học liệu • Năng lực giảng viên • Quản trị dữ liệu",
                            ),
                        ],
                    ),
                    SectionItem(
                        numbering="II",
                        header="So sánh mô hình đào tạo Truyền thống & Đại học Số",
                        layout="table",
                        summary="Bảng đối chiếu 5 tiêu chí cốt lõi chỉ ra sự dịch chuyển từ truyền thụ một chiều sang lấy dữ liệu người học làm trung tâm.",
                        speaker_notes="Bảng ma trận này tóm lược toàn bộ 6 trang lý thuyết đối chiếu trong sách thành 5 tiêu chí dễ quan sát. Nhấn mạnh cột thứ 3 về vai trò của phân tích học tập (Learning Analytics).",
                        table_data=TableData(
                            headers=["Tiêu chí đánh giá", "Mô hình Truyền thống", "Mô hình Đại học Số"],
                            rows=[
                                ["Phương thức giảng dạy", "Thuyết giảng đồng loạt trên lớp", "Cá nhân hóa, học tập kết hợp (Blended)"],
                                ["Học liệu & Tri thức", "Giáo trình in cố định, cập nhật chậm", "Học liệu số đa phương tiện, cập nhật liên tục"],
                                ["Đánh giá người học", "Thi cuối kỳ tập trung theo mốc cứng", "Đánh giá quá trình liên tục bằng dữ liệu"],
                                ["Vai trò giảng viên", "Người truyền đạt kiến thức chính", "Người thiết kế trải nghiệm & cố vấn học tập"],
                                ["Ra quyết định quản trị", "Dựa trên báo cáo định kỳ thủ công", "Dựa trên dữ liệu thời gian thực (Analytics)"],
                            ],
                            caption="Tổng hợp khung so sánh lý thuyết từ tài liệu nghiên cứu",
                        ),
                    ),
                ],
            ),
            ChapterItem(
                chapter_number="Phần 2",
                title="Phân Tích Thực Trạng & Dữ Liệu Minh Chứng",
                overview="Đánh giá lộ trình triển khai, biểu đồ mức độ ứng dụng công nghệ và đề xuất bổ sung số liệu thực chứng tại Việt Nam.",
                sections=[
                    SectionItem(
                        numbering="I",
                        header="Lộ trình 4 giai đoạn trưởng thành số trong đại học",
                        layout="timeline",
                        summary="Chuyển đổi số diễn ra theo tiến trình tích lũy từ số hóa tài liệu đến hệ sinh thái học tập thông minh.",
                        speaker_notes="Trình bày theo trục thời gian từ trái sang phải, chỉ rõ phần lớn các cơ sở giáo dục hiện đang chuyển giao giữa Giai đoạn 2 và Giai đoạn 3.",
                        items=[
                            SubItem(label="GĐ 1", title="Số hóa tài liệu", details=["Chuyển giáo trình giấy sang PDF, slide & LMS cơ bản"]),
                            SubItem(label="GĐ 2", title="Số hóa quy trình", details=["Quản lý đào tạo, đăng ký tín chỉ & thi trực tuyến"]),
                            SubItem(label="GĐ 3", title="Giảng dạy tương tác", details=["Blended Learning, phòng lab ảo & kho học liệu mở"]),
                            SubItem(label="GĐ 4", title="Đại học thông minh", details=["Cá nhân hóa bằng AI & quản trị dựa trên dữ liệu lớn"]),
                        ],
                    ),
                    SectionItem(
                        numbering="II",
                        header="Mức độ ứng dụng công nghệ theo nhóm hoạt động (Slide mẫu)",
                        layout="chart",
                        summary="Biểu đồ cột đối chiếu tỷ lệ ứng dụng công nghệ giữa các nhóm hoạt động — cần cập nhật số liệu khảo sát thực tế mới nhất.",
                        is_data_placeholder=True,
                        speaker_notes="Lưu ý cho người thuyết trình: Đây là slide biểu đồ mẫu được AI dựng sẵn vì chương sách chỉ phân tích định tính rằng hoạt động quản trị số đi nhanh hơn giảng dạy AI. Bạn hãy tra cứu số liệu thực tế theo gợi ý bên phải và nhập trực tiếp vào biểu đồ trước buổi báo cáo.",
                        chart_data=ChartData(
                            chart_type="bar",
                            title="Tỷ lệ triển khai chuyển đổi số theo nhóm hoạt động (%)",
                            unit="%",
                            categories=["Quản trị LMS", "Học liệu số", "Kiểm tra trực tuyến", "AI hỗ trợ giảng dạy"],
                            series=[
                                ChartSeries(name="Năm 2022 (Mẫu)", values=[62, 48, 41, 14]),
                                ChartSeries(name="Năm 2025 (Mẫu)", values=[86, 74, 68, 39]),
                            ],
                            source_note="Số liệu mẫu minh họa — vui lòng thay bằng số liệu thực tế từ nguồn gợi ý",
                        ),
                        items=[
                            SubItem(
                                label="01",
                                title="Khoảng cách ứng dụng không đồng đều",
                                details=["Hạ tầng LMS đạt độ phủ cao nhưng ứng dụng AI chuyên sâu còn khiêm tốn"],
                            ),
                            SubItem(
                                label="02",
                                title="Điểm nghẽn cần chứng minh",
                                details=["Cần số liệu thực tế về ngân sách đầu tư & tỷ lệ giảng viên được tập huấn"],
                                highlight="Bấm vào bảng bên phải để nhập số liệu thật trực tiếp lên biểu đồ!",
                            ),
                        ],
                        research_suggestion=ResearchSuggestion(
                            missing_data="Tỷ lệ phần trăm cơ sở giáo dục đại học tại Việt Nam đã triển khai LMS, kho học liệu số, khảo thí trực tuyến và AI trong giảng dạy (giai đoạn 2022–2025).",
                            why_needed="Chương sách chỉ nêu nhận định định tính; bổ sung biểu đồ tỷ lệ thực tế sẽ biến luận điểm thành bằng chứng khoa học thuyết phục trước hội đồng.",
                            suggested_sources=[
                                "Báo cáo Chuyển đổi số Giáo dục – Bộ Giáo dục & Đào tạo (MOET)",
                                "UNESCO Global Education Monitoring Report (GEM)",
                                "Google Scholar / Tạp chí Khoa học Giáo dục Việt Nam",
                                "World Bank EdTech Readiness Index",
                            ],
                            search_queries=[
                                "báo cáo chuyển đổi số giáo dục đại học Việt Nam 2024 2025 tỷ lệ LMS",
                                "higher education digital transformation adoption rate statistics UNESCO 2024",
                                "khảo sát ứng dụng AI trong giảng dạy đại học Việt Nam số liệu",
                            ],
                            how_to_fill="Mở phần 'Chỉnh sửa dữ liệu Biểu đồ' ở cột Inspector bên phải, thay các con số mẫu bằng số liệu bạn vừa tra cứu rồi bấm 'Đánh dấu đã có số liệu thật'.",
                        ),
                    ),
                    SectionItem(
                        numbering="III",
                        header="Chỉ số tác động tới hiệu quả học tập (Mẫu cần bổ sung)",
                        layout="stats_kpi",
                        summary="Khung 3 chỉ số đo lường hiệu quả thực tế của chuyển đổi số đối với sinh viên và chi phí vận hành.",
                        is_data_placeholder=True,
                        speaker_notes="Slide KPI mẫu này gợi ý 3 thước đo hiệu quả (điểm số/tỷ lệ hoàn thành, tiết kiệm thời gian soạn giảng, mức độ hài lòng) để người thuyết trình điền kết quả khảo sát của trường/khoa mình.",
                        kpi_metrics=[
                            KpiMetric(
                                value="[Cần điền %]",
                                label="Tăng tỷ lệ hoàn thành học phần",
                                trend="Mẫu gợi ý",
                                description="So sánh nhóm học Blended Learning với lớp truyền thống",
                            ),
                            KpiMetric(
                                value="[Cần điền giờ]",
                                label="Tiết kiệm thời gian chấm & soạn bài",
                                trend="Mẫu gợi ý",
                                description="Số giờ/tuần giảng viên giảm tải nhờ công cụ số",
                            ),
                            KpiMetric(
                                value="[Cần điền /5]",
                                label="Mức độ hài lòng của sinh viên",
                                trend="Mẫu gợi ý",
                                description="Điểm đánh giá trải nghiệm học tập trên hệ thống số",
                            ),
                        ],
                        research_suggestion=ResearchSuggestion(
                            missing_data="Số liệu thực nghiệm đo hiệu quả học tập (tỷ lệ qua môn, điểm trung bình, mức độ hài lòng sinh viên) trước và sau khi áp dụng mô hình số.",
                            why_needed="Hội đồng chấm nghiên cứu luôn đặt câu hỏi: 'Chuyển đổi số mang lại hiệu quả thực sự bao nhiêu?'",
                            suggested_sources=[
                                "Khảo sát nội bộ sinh viên / giảng viên tại trường hoặc khoa",
                                "EDUCAUSE Horizon Report (Higher Education Edition)",
                                "Nghiên cứu định lượng trên ScienceDirect / IEEE Xplore",
                            ],
                            search_queries=[
                                "hiệu quả mô hình blended learning tỷ lệ hoàn thành môn học đại học",
                                "impact of digital learning on student outcomes meta-analysis percentage",
                            ],
                            how_to_fill="Nhấp trực tiếp vào từng ô [Cần điền ...] ngay trên slide để gõ con số thực tế bạn tìm được.",
                        ),
                    ),
                ],
            ),
            ChapterItem(
                chapter_number="Phần 3",
                title="Thách Thức, Giải Pháp & Kết Luận Nghiên Cứu",
                overview="Tổng hợp các rào cản trọng yếu và đề xuất nhóm giải pháp đồng bộ nhằm đảm bảo chuyển đổi số bền vững.",
                sections=[
                    SectionItem(
                        numbering="I",
                        header="Cơ hội chiến lược & Rào cản triển khai",
                        layout="comparison",
                        summary="Cân bằng giữa tiềm năng mở rộng tiếp cận tri thức và các thách thức về năng lực số, an toàn dữ liệu.",
                        speaker_notes="So sánh song song hai vế giúp người nghe thấy góc nhìn nghiên cứu khách quan, không tô hồng một chiều.",
                        items=[
                            SubItem(
                                label="A.",
                                title="Cơ hội & Giá trị tạo ra",
                                details=[
                                    "Mở rộng cơ hội học tập suốt đời, xóa nhòa khoảng cách địa lý",
                                    "Tối ưu hóa trải nghiệm học tập theo năng lực từng sinh viên",
                                    "Minh bạch hóa chất lượng đào tạo qua dữ liệu định lượng",
                                ],
                                highlight="Tạo lợi thế cạnh tranh học thuật dài hạn cho nhà trường",
                            ),
                            SubItem(
                                label="B.",
                                title="Rào cản & Thách thức chính",
                                details=[
                                    "Chênh lệch hạ tầng thiết bị và băng thông giữa các vùng miền",
                                    "Áp lực đào tạo lại kỹ năng thiết kế bài giảng số cho giảng viên",
                                    "Rủi ro bảo mật dữ liệu người học & liêm chính học thuật thời AI",
                                ],
                                highlight="Con người và văn hóa tổ chức là rào cản lớn hơn công nghệ",
                            ),
                        ],
                    ),
                    SectionItem(
                        numbering="II",
                        header="Khuyến nghị giải pháp trọng tâm",
                        layout="cards",
                        summary="Ba trụ cột hành động ưu tiên giúp chuyển đổi số đi vào thực chất và đo lường được.",
                        speaker_notes="Kết lại bằng 3 nhóm khuyến nghị rõ ràng theo cấp độ: Nhà trường, Giảng viên và Hệ thống quản trị chất lượng.",
                        items=[
                            SubItem(
                                label="01",
                                title="Chuẩn hóa năng lực số",
                                details=[
                                    "Xây khung năng lực số cho giảng viên & sinh viên",
                                    "Tổ chức tập huấn thiết kế học liệu tương tác định kỳ",
                                ],
                            ),
                            SubItem(
                                label="02",
                                title="Đầu tư hạ tầng mở",
                                details=[
                                    "Tích hợp liên thông LMS, thư viện số & kho dữ liệu",
                                    "Đảm bảo an toàn thông tin và tiêu chuẩn dữ liệu chung",
                                ],
                            ),
                            SubItem(
                                label="03",
                                title="Đo lường bằng dữ liệu",
                                details=[
                                    "Thiết lập bộ KPI đánh giá hiệu quả học tập theo học kỳ",
                                    "Cải tiến liên tục dựa trên phản hồi người học",
                                ],
                            ),
                        ],
                    ),
                ],
            ),
        ],
    )
