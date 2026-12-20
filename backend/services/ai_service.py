import json
import logging
from pathlib import Path
import re
from typing import List
from PIL import Image
import google.generativeai as genai

from core.config import settings
from models.schemas import ChapterItem, LessonPlan, SectionItem, SubItem

logger = logging.getLogger(__name__)

_RULES_PATH = Path(__file__).resolve().parent.parent / "rules" / "slide_generation_rules.md"


def load_slide_generation_rules() -> str:
    """
    Loads the editable Markdown rulebook (backend/rules/slide_generation_rules.md)
    used to instruct Gemini when converting handwritten photos into polished slides.
    Reads fresh on every request so rule updates apply immediately without server restart.
    """
    try:
        if _RULES_PATH.exists():
            return _RULES_PATH.read_text(encoding="utf-8").strip()
    except Exception as e:
        logger.warning(f"Could not read slide rules file {_RULES_PATH}: {e}")
    return ""


def get_preferred_vision_models() -> List[str]:
    """
    Returns prioritized Gemini models compatible with current Google Generative AI API.
    """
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
        logger.info(f"Discovered available models: {len(discovered)}")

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
        raise ValueError(
            "GEMINI_API_KEY chưa được cấu hình trong file backend/.env."
        )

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
        raise RuntimeError(
            f"Không thể nhận phản hồi từ Gemini API: {last_exception}"
        )

    return _extract_json_from_text(response.text)


def parse_lesson_plan_images(
    images: List[Image.Image],
    expand_abbreviations: bool = True,
) -> LessonPlan:
    """
    Calls Google Gemini Vision API with the rules in backend/rules/slide_generation_rules.md
    to read handwritten lesson plan / lecture notes and organize them into
    Chapters -> Sequentially Numbered Sections -> Balanced SubItems & Slide Layouts.
    """
    rulebook = load_slide_generation_rules()

    abbreviation_mode = (
        "CHẾ ĐỘ VIẾT TẮT: BẬT — Bắt buộc áp dụng bảng từ điển chuẩn hóa viết tắt trong bộ quy tắc."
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
        '          "layout": "cards | two_columns | comparison | numbered_steps | highlight | bullets",\n'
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

    data = _call_gemini_json([prompt] + images, temperature=0.15)
    return LessonPlan(**data)


def optimize_lesson_plan_layout(plan: LessonPlan) -> LessonPlan:
    """
    Uses Gemini + backend/rules/slide_generation_rules.md to refine sequential numbering,
    balance card/column density, polish summaries, and assign optimal varied slide layouts.
    """
    current_json = plan.model_dump(exclude={"style", "sections"})
    rulebook = load_slide_generation_rules()

    prompt = (
        "Bạn là chuyên gia thiết kế bài thuyết trình PowerPoint chuẩn Keynote/Canva.\n"
        "Hãy tối ưu dữ liệu JSON giáo án dưới đây theo NGHIÊM NGẶT các quy tắc phân cấp, "
        "đánh số liền mạch, mật độ chữ, cân bằng cột và chọn layout trong bộ quy tắc sau:\n\n"
        f"{rulebook}\n\n"
        "YÊU CẦU BỔ SUNG:\n"
        "- Giữ nguyên 100% kiến thức, số liệu và ví dụ thực tế của người dùng, KHÔNG tự bịa hay xóa mất ý.\n"
        "- Đánh số liền mạch I, II, III... trong từng Chương; không lặp layout quá 2 slide liên tiếp.\n"
        "- Giữ nguyên câu đã ngắn gọn; chỉ tinh chỉnh các đoạn quá dài có nguy cơ tràn khung để vừa đầy đủ ý vừa đẹp mắt.\n"
        "- Trả về DUY NHẤT raw JSON hợp lệ theo đúng schema đầu vào.\n\n"
        f"INPUT JSON:\n{json.dumps(current_json, ensure_ascii=False)}"
    )

    optimized_data = _call_gemini_json([prompt], temperature=0.25)
    optimized = LessonPlan(**optimized_data)
    # Preserve the user's selected theme & animation style
    optimized.style = plan.style
    return optimized


def get_sample_lesson_plan() -> LessonPlan:
    """
    Returns a rich, realistic multi-chapter Vietnamese lesson plan modeled directly
    after the repository's sample handwritten pages (sampledata/ptby1..4.jpg)
    so users can immediately explore layouts, themes, transitions, and exports.
    """
    return LessonPlan(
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
                        layout="numbered_steps",
                        summary="Ngôn ngữ phát triển qua 5 giai đoạn lịch sử gắn liền với sự phát triển cộng đồng người.",
                        items=[
                            SubItem(label="1.", title="Ngôn ngữ bộ lạc và các biến thể", details=["Gắn với cộng đồng thị tộc, bộ lạc sơ khai"]),
                            SubItem(label="2.", title="Ngôn ngữ khu vực", details=["Hình thành khi các bộ lạc giao lưu trên một vùng lãnh thổ"]),
                            SubItem(label="3.", title="Ngôn ngữ dân tộc và biến thể", details=["Thống nhất tương đối trên phạm vi quốc gia – dân tộc"]),
                            SubItem(label="4.", title="Ngôn ngữ văn hóa", details=["Được chuẩn hóa trong hành chính, giáo dục và văn học"]),
                            SubItem(label="5.", title="Ngôn ngữ cộng đồng tương lai", details=["Xu hướng hội nhập và giao lưu ngôn ngữ quốc tế"]),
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
                                    "Không phá hủy cái cũ mà tạo yếu tố mới, loại dần yếu tố cũ",
                                    "Sự phát triển không đồng đều giữa các bộ phận",
                                ],
                            ),
                            SubItem(
                                label="02",
                                title="Âm vị (Ngữ âm)",
                                details=[
                                    "Phụ âm: 23 âm vị • Nguyên âm: 16 âm vị",
                                    "Bán âm: 2 • Thanh điệu: 6 thanh",
                                ],
                                highlight="Biến đổi chậm nhất — nếu thay đổi sẽ kéo theo thay đổi toàn hệ thống",
                            ),
                            SubItem(
                                label="03",
                                title="Từ vựng",
                                details=[
                                    "Nhạy bén nhất với biến đổi đời sống, khoa học và xã hội",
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
                                    "Gồm nguyên âm (a, ă, i, ê, e), phụ âm (m, n, b, d), bán âm (/u/, /i/)",
                                ],
                            ),
                            SubItem(
                                label="2.",
                                title="Hình vị (Tiếng)",
                                details=[
                                    "Đơn vị nhỏ nhất có nghĩa",
                                    "Nghĩa hình vị: thực, ngữ pháp, tiềm tàng, phân biệt – bổ sung, biểu thái",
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
                                    "Sự kết hợp của một hay nhiều từ theo trật tự nhất định",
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
                                title="Quan hệ tuyến tính (Ngữ đoạn – Ngang)",
                                details=[
                                    "Nối tiếp các đơn vị ngôn ngữ thành chuỗi lời nói",
                                    "Âm vị + âm vị → hình vị; hình vị + hình vị → từ",
                                ],
                                highlight="VD: 'Tôi đi học' — không nhất thiết đứng sát nhau mới có quan hệ ngữ đoạn",
                            ),
                            SubItem(
                                label="2.",
                                title="Quan hệ hệ hình (Liên tưởng – Dọc)",
                                details=[
                                    "Các yếu tố cùng loại có thể thay thế cho nhau tại cùng một vị trí trong chuỗi lời nói",
                                ],
                            ),
                            SubItem(
                                label="3.",
                                title="Quan hệ cấp độ",
                                details=[
                                    "Quan hệ thành tố: đơn vị cấp thấp tạo nên cấp cao",
                                    "Quan hệ bao hàm: đơn vị cấp cao chứa đơn vị cấp thấp",
                                ],
                            ),
                            SubItem(
                                label="4.",
                                title="Quan hệ đồng nhất và đối lập",
                                details=[
                                    "Đồng nhất: các đơn vị giống nhau ở phương diện đặc trưng",
                                    "Đối lập: các đơn vị khác nhau tạo giá trị khu biệt",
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
                                highlight="Hai mặt gắn bó không tách rời như hai mặt của tờ giấy",
                            ),
                            SubItem(
                                label="B.",
                                title="Đặc trưng cơ bản của tín hiệu ngôn ngữ",
                                details=[
                                    "Tính võ đoán: giữa ngữ âm và khái niệm không có mối liên hệ tự nhiên tất yếu",
                                    "Tính tuyến tính: tín hiệu diễn ra theo trục thời gian, không thể phát âm đồng thời",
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
                                title="Tính đa trị, nhiều cấp độ & tính độc lập tương đối",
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
                                    "Đơn lập về ngữ âm: tương đồng tính đơn tiết của từ và hình vị",
                                    "Đơn lập về ngữ pháp: từ tồn tại độc lập trong câu, không chia căn tố – phụ tố",
                                ],
                            ),
                            SubItem(
                                label="2.",
                                title="Đặc điểm ngữ pháp tiêu biểu",
                                details=[
                                    "Từ không biến đổi hình thái (không chia thì, ngôi, giống, số)",
                                    "Quan hệ ngữ pháp biểu thị chủ yếu bằng hư từ (từ công cụ) và trật tự từ",
                                ],
                                highlight="VD: 'Tôi là nông dân' ≠ 'Nông dân là tôi' • 'người nhà' → 'những người nhà'",
                            ),
                        ],
                    ),
                ],
            ),
        ],
    )
