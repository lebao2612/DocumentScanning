import json
import logging
from pathlib import Path
import re
from typing import List
from PIL import Image
import google.generativeai as genai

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

logger = logging.getLogger(__name__)

_RULES_DIR = Path(__file__).resolve().parent.parent / "rules"
_LESSON_RULES_PATH = _RULES_DIR / "slide_generation_rules.md"
_RESEARCH_RULES_PATH = _RULES_DIR / "research_deck_rules.md"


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


def _prepare_image_for_vision(img: Image.Image, max_side: int = 1600) -> Image.Image:
    """Resizes very large smartphone photos gently so multi-page book uploads stay fast and crisp."""
    w, h = img.size
    longest = max(w, h)
    if longest <= max_side:
        return img.convert("RGB") if img.mode not in ("RGB", "L") else img
    scale = max_side / float(longest)
    resized = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
    return resized.convert("RGB") if resized.mode not in ("RGB", "L") else resized


def get_preferred_vision_models() -> List[str]:
    """Returns prioritized Gemini models compatible with current Google Generative AI API."""
    genai.configure(api_key=settings.GEMINI_API_KEY)

    preferred_order = [
        "models/gemini-2.5-flash",
        "models/gemini-2.0-flash",
        "models/gemini-flash-latest",
        "models/gemini-2.5-pro",
        "models/gemini-1.5-flash",
    ]

    try:
        discovered = [
            m.name
            for m in genai.list_models()
            if "generateContent" in m.supported_generation_methods
        ]
        ordered_list = [pref for pref in preferred_order if pref in discovered]
        for d in discovered:
            if d not in ordered_list and not any(
                x in d.lower()
                for x in [
                    "tts",
                    "clip",
                    "robotics",
                    "audio",
                    "deep-research",
                    "embedding",
                    "imagen",
                    "veo",
                    "aqa",
                ]
            ):
                ordered_list.append(d)
        return ordered_list if ordered_list else preferred_order
    except Exception as e:
        logger.warning(f"Could not list models dynamically: {e}")
        return preferred_order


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
    except json.JSONDecodeError as jde:
        logger.error(f"Failed to parse JSON response. Raw text was:\n{text[:1500]}")
        raise ValueError(f"Gemini API trả về JSON không hợp lệ: {jde}")


def _call_gemini_json(contents: list, temperature: float = 0.2) -> dict:
    if not settings.GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY chưa được cấu hình trong file backend/.env.")

    genai.configure(api_key=settings.GEMINI_API_KEY)
    model_candidates = get_preferred_vision_models()

    response = None
    last_exception = None

    for model_name in model_candidates[:6]:
        try:
            logger.info(f"Attempting Gemini generation with model: {model_name}")
            model = genai.GenerativeModel(model_name)
            try:
                response = model.generate_content(
                    contents,
                    generation_config={
                        "temperature": temperature,
                        "response_mime_type": "application/json",
                    },
                )
            except Exception:
                response = model.generate_content(
                    contents,
                    generation_config={"temperature": temperature},
                )

            if response and response.text:
                logger.info(f"Successfully generated response with model: {model_name}")
                break
        except Exception as e:
            logger.warning(f"Model {model_name} failed: {e}")
            last_exception = e

    if not response or not response.text:
        raise RuntimeError(f"Không thể nhận phản hồi từ Gemini API: {last_exception}")

    return _extract_json_from_text(response.text)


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
      "chapter_number": "Phần 1 (hoặc Chương X theo sách)",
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
    """Stage 1 of Map-Reduce for long book chapters (> 7 pages): faithful structured extraction per batch."""
    page_end = page_start + len(batch_images) - 1
    prompt = (
        f"Bạn đang đọc Đợt {batch_idx} (Trang {page_start} đến Trang {page_end}) của một cuốn sách / tài liệu dài.\n"
        "Hãy trích xuất đầy đủ, trung thực mọi thông tin học thuật quan trọng từ các trang này dưới dạng JSON:\n"
        "- Giữ nguyên tên Chương/Mục, khái niệm, luận điểm chính, công thức, mốc thời gian, bảng biểu, số liệu thật có trong trang.\n"
        "- Ghi chú rõ các luận điểm lớn đang thiếu số liệu chứng minh (data_gaps) để bước tổng hợp tạo slide mẫu gợi ý số liệu.\n"
        "Trả về DUY NHẤT raw JSON:\n"
        "{\n"
        '  "page_range": "1-6",\n'
        '  "detected_subject": "Lĩnh vực/Môn học",\n'
        '  "chapter_headings": ["..."],\n'
        '  "key_topics": [\n'
        '    {"topic": "Tên chủ đề/mục", "facts": ["..."], "numbers_or_tables": ["..."], "quotes_or_formulas": ["..."]}\n'
        "  ],\n"
        '  "data_gaps": ["Luận điểm trong sách thiếu số liệu thống kê cụ thể..."]\n'
        "}"
    )
    return _call_gemini_json([prompt] + batch_images, temperature=0.1)


def parse_lesson_plan_images(
    images: List[Image.Image],
    expand_abbreviations: bool = True,
    mode: PresentationMode = "lesson_plan",
) -> LessonPlan:
    """
    Calls Google Gemini Vision API to digitize images in two specialized modes:
    - 'lesson_plan': Faithful handwritten notes / lesson plan digitization.
    - 'research_deck': Synthesizes dense book/textbook pages (supports large multi-page batches)
      into a research-grade visual presentation with charts, tables, KPIs, timelines,
      speaker notes, and proactive data-gap template slides with research suggestions.
    """
    prepared = [_prepare_image_for_vision(img) for img in images]

    if mode == "research_deck":
        return _parse_research_deck_images(prepared)

    rulebook = load_slide_generation_rules("lesson_plan")
    abbreviation_mode = (
        "CHẾ ĐỘ VIẾT TẮT: BẬT — Áp dụng giải mã chữ viết tắt tiếng Việt theo đúng ngữ cảnh môn học, tuyệt đối bảo toàn công thức/ký hiệu khoa học."
        if expand_abbreviations
        else "CHẾ ĐỘ VIẾT TẮT: TẮT — Giữ nguyên cách viết và ký hiệu viết tắt như trong ảnh gốc."
    )

    prompt = (
        "Bạn là chuyên gia OCR học thuật tiếng Việt và Kiến trúc sư Thiết kế Slide Thuyết trình.\n"
        "Bạn nhận được 1 hoặc nhiều ảnh chụp vở ghi / giáo án viết tay theo đúng thứ tự trang.\n"
        "Hãy đọc đầy đủ toàn bộ các trang và tuân thủ NGHIÊM NGẶT bộ quy tắc dưới đây:\n\n"
        f"{rulebook}\n\n"
        f"{abbreviation_mode}\n\n"
        "ĐỊNH DẠNG ĐẦU RA BẮT BUỘC — CHỈ TRẢ VỀ JSON HỢP LỆ THEO ĐÚNG SCHEMA SAU:\n"
        "{\n"
        '  "mode": "lesson_plan",\n'
        '  "title": "Tên tổng quát của cả tài liệu / bài giảng",\n'
        '  "subtitle": "Phụ đề ngắn gọn hoặc null",\n'
        '  "teacher_name": "Tên giáo viên / tác giả nếu có trong ảnh hoặc null",\n'
        '  "subject": "Tên môn học / chủ đề nếu nhận diện được hoặc null",\n'
        '  "chapters": [\n'
        "    {\n"
        '      "chapter_number": "Chương 1 (hoặc Bài 1 / Phần 1 đúng theo tài liệu)",\n'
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

    data = _call_gemini_json([prompt] + prepared, temperature=0.15)
    data["mode"] = "lesson_plan"
    return LessonPlan(**data)


def _parse_research_deck_images(prepared_images: List[Image.Image]) -> LessonPlan:
    """
    Turns 1..30+ textbook/book chapter pages into a polished Research Presentation Deck.
    Uses 2-stage Map-Reduce automatically when more than 7 pages are uploaded so nothing gets lost.
    """
    rulebook = load_slide_generation_rules("research_deck")

    if len(prepared_images) > 7:
        logger.info(f"Running 2-stage Map-Reduce research extraction for {len(prepared_images)} pages")
        batch_size = 6
        extracted_batches = []
        for idx, start in enumerate(range(0, len(prepared_images), batch_size), 1):
            batch = prepared_images[start : start + batch_size]
            batch_data = _extract_book_batch_notes(batch, idx, start + 1)
            extracted_batches.append(batch_data)

        synth_prompt = (
            "Bạn là Giám đốc Nghiên cứu Học thuật & Chuyên gia Thiết kế Thuyết trình (chuẩn McKinsey / Hội thảo Khoa học).\n"
            f"Dưới đây là toàn bộ nội dung đã được trích xuất đầy đủ từ {len(prepared_images)} trang sách liên tiếp.\n"
            "Hãy tổng hợp thành một BÀI THUYẾT TRÌNH NGHIÊN CỨU CHUẨN CHỈ, trực quan, đa dạng hình thức "
            "(biểu đồ `chart`, bảng ma trận `table`, chỉ số `stats_kpi`, dòng thời gian `timeline`, thẻ `cards`, so sánh `comparison`), "
            "đồng thời chủ động tạo 1–2 **Slide Mẫu Gợi ý Số liệu** (`is_data_placeholder: true` + `research_suggestion`) "
            "cho những luận điểm cần bổ sung số liệu thực chứng!\n\n"
            f"{rulebook}\n\n"
            f"{_RESEARCH_SCHEMA_SNIPPET}\n\n"
            f"DỮ LIỆU TRÍCH XUẤT TỪ CÁC TRANG SÁCH:\n{json.dumps(extracted_batches, ensure_ascii=False)}"
        )
        data = _call_gemini_json([synth_prompt], temperature=0.25)
    else:
        prompt = (
            "Bạn là Giám đốc Nghiên cứu Học thuật & Chuyên gia Thiết kế Thuyết trình (chuẩn McKinsey / Hội thảo Khoa học).\n"
            f"Bạn nhận được {len(prepared_images)} trang sách / tài liệu chuyên ngành.\n"
            "Hãy đọc sâu toàn bộ các trang và xây dựng một BÀI THUYẾT TRÌNH NGHIÊN CỨU CHUẨN CHỈ "
            "vừa đầy đủ thông tin cốt lõi, vừa trình bày trực quan bằng biểu đồ (`chart`), bảng ma trận (`table`), "
            "chỉ số (`stats_kpi`), dòng thời gian (`timeline`), thẻ (`cards`), so sánh (`comparison`) — "
            "và chủ động tạo 1–2 **Slide Mẫu Gợi ý Số liệu** (`is_data_placeholder: true` + `research_suggestion`) "
            "ở những chỗ bài nghiên cứu cần bổ sung thêm số liệu thống kê thực tế!\n\n"
            f"{rulebook}\n\n"
            f"{_RESEARCH_SCHEMA_SNIPPET}"
        )
        data = _call_gemini_json([prompt] + prepared_images, temperature=0.22)

    data["mode"] = "research_deck"
    plan = LessonPlan(**data)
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
        "- Đánh số liền mạch I, II, III... trong từng Chương; không lặp layout quá 2 slide liên tiếp.\n"
        "- Giữ nguyên cấu trúc chart_data / table_data / kpi_metrics / research_suggestion nếu đã có.\n"
        "- Trả về DUY NHẤT raw JSON hợp lệ theo đúng schema đầu vào.\n\n"
        f"INPUT JSON:\n{json.dumps(current_json, ensure_ascii=False)}"
    )

    optimized_data = _call_gemini_json([prompt], temperature=0.25)
    optimized = LessonPlan(**optimized_data)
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
                                    "Phụ âm: 23 âm vị • Nguyên âm: 16 âm vị",
                                    "Bán âm: 2 • Thanh điệu: 6 thanh",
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
