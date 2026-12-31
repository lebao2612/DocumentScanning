# Tài Liệu Kiến Trúc & Kỹ Thuật (Architecture Guide)

Tài liệu này mô tả chi tiết kiến trúc, mô hình dữ liệu, cơ chế đồng bộ Web ↔ PowerPoint và cách mở rộng dự án **Handwritten Lesson Plan AI Studio**.

---

## 1. Tổng quan Kiến trúc

Hệ thống được thiết kế theo kiến trúc tách biệt **Frontend SPA** và **Stateless REST Backend**:

```mermaid
flowchart TB
    subgraph FE["Frontend (React 18 + TypeScript + Vite)"]
        UP["FileUploader<br/>Tải & sắp xếp thứ tự ảnh"]
        ED["LessonEditor<br/>Quản lý state + Undo/Redo (40 bước)"]
        ST["SlidePreview (Hybrid Studio)<br/>CSS subgrid + cqw + Inline Edit + Overlays"]
        TP["ThemePicker & SlideInspector<br/>8 nền mẫu, hiệu ứng, thuộc tính từng slide"]
        WP["WordPreview<br/>Xem trước bố cục Word 1:1"]
        UP --> ED
        ED --> ST
        ED --> TP
        ED --> WP
    end

    subgraph BE["Backend (FastAPI + Python)"]
        API["main.py<br/>REST Endpoints"]
        RULES["rules/slide_generation_rules.md<br/>Rulebook tổng quát đa ngành"]
        AI["services/ai_service.py<br/>Gemini Vision OCR & Layout Optimizer"]
        TH["services/themes.py<br/>8 ThemeSpec + Pillow 1600×900 Renderer"]
        ANIM["services/pptx_animations.py<br/>OOXML p:transition & p:timing"]
        DOC["services/doc_service.py<br/>PPTX & DOCX Generator"]

        API --> AI
        RULES --> AI
        API --> TH
        API --> DOC
        TH --> DOC
        ANIM --> DOC
    end

    FE <-->|"HTTP / JSON / Multipart / Blob"| API
```

---

## 2. Mô hình Dữ liệu (`LessonPlan`)

Schema trung tâm được định nghĩa đồng bộ ở [`backend/models/schemas.py`](../backend/models/schemas.py) và [`frontend/src/types/index.ts`](../frontend/src/types/index.ts):

```text
LessonPlan
├── title, subtitle, teacher_name, subject
├── chapters: ChapterItem[]
│   ├── chapter_number ("Chương 2", "Bài 1", "Phần 1"...)
│   ├── title, overview
│   └── sections: SectionItem[]
│       ├── numbering ("I", "II", "III"...)
│       ├── header, summary
│       ├── layout ("auto" | "cards" | "two_columns" | "comparison" | "numbered_steps" | "highlight" | "bullets")
│       └── items: SubItem[]
│           ├── label ("1.", "2.", "A."...)
│           ├── title
│           ├── details: string[]
│           └── highlight (Hộp ★ Trọng tâm)
├── style: PresentationStyle
│   ├── theme_id, font_family, custom_bg_image
│   ├── transition, animation, animation_trigger ("auto" | "on_click")
│   └── include_toc, include_chapter_dividers, include_closing
└── slide_overrides: Record<slideId, SlideOverride>
    ├── font_family, font_scale, text_color, text_align, bold, italic, underline
    ├── theme_id, custom_bg_color, custom_bg_image
    ├── transition, animation
    ├── speaker_notes
    └── elements: OverlayElement[] (text | image | rect | circle | arrow | callout theo tọa độ % x, y, w, h)
```

> **Tương thích ngược**: Validator `migrate_legacy_sections` và `sync_items_from_legacy_content` tự động chuyển đổi dữ liệu phẳng kiểu cũ (`sections: [{ header, content: string[] }]`) sang cấu trúc `chapters -> sections -> items`.

---

## 3. Cơ chế Đồng bộ 1:1 Web Preview ↔ PowerPoint

### 3.1. Tỷ lệ chữ chuẩn xác theo khung 16:9 (`cqw` ↔ `pt`)
- Một slide PowerPoint 16:9 có chiều rộng chuẩn `13.333 inches = 960 pt`.
- Trên Frontend, khung slide đặt `container-type: inline-size` và quy đổi mọi cỡ chữ/khoảng cách bằng công thức:
  `1 pt = (1 / 960) × 100 cqw ≈ 0.1042 cqw`
- Nhờ đó, dù xem trên màn hình nhỏ, laptop hay máy chiếu toàn màn hình, tỷ lệ chữ và khoảng trống luôn khớp với file `.pptx` thật.

### 3.2. Khóa trục ngang tuyệt đối (0px lệch) cho layout lưới/cột
- **Web (`SlidePreview.tsx`)**: Các layout nhiều cột/thẻ (`cards`, `two_columns`, `comparison`, `toc`, `highlight`) sử dụng **CSS Grid `subgrid`** (`grid-template-rows: auto 1fr` hoặc `auto 1fr auto`). Trình duyệt tự đo chiều cao thực tế của tiêu đề dài nhất trong hàng và khóa toàn bộ Header, đường kẻ ngang, tọa độ bắt đầu Body và hộp Footer Highlight thẳng hàng tuyệt đối.
- **PowerPoint (`doc_service.py`)**: Hàm `_estimate_header_height()` tính số dòng xuống hàng thực tế theo bề rộng khung chữ & cỡ font `Segoe UI`, áp cùng 1 chiều cao vùng Header cho tất cả cột/thẻ trên cùng một hàng; vùng Body luôn đặt `MSO_ANCHOR.TOP`.

### 3.3. Tự động tách trang theo trọng số nội dung (Content-Aware Auto-Pagination)
- Cả `_chunk_items_for_layout()` (Backend) và `chunkItems()` (Frontend) dùng chung thuật toán:
  1. **Sàn cỡ chữ dễ đọc**: thân chữ tối thiểu `14pt`, tiêu đề tối thiểu `16.5pt`.
  2. **Tách ý đơn lẻ quá dài**: bất kỳ `SubItem` nào có nhiều hơn `max_details` gạch đầu dòng (4–5 dòng tùy layout) đều tự tách thành thẻ nối tiếp `(tiếp)`.
  3. **Ngân sách dòng theo layout**: ước lượng số dòng thị giác thực tế của từng item (`_estimate_item_visual_lines`). Khi tổng dòng hoặc số thẻ vượt ngưỡng thoáng (ví dụ `cards` có thẻ dày hoặc có hộp `highlight` → giảm từ 4 thẻ xuống 2–3 thẻ/slide), phần dư tự động tách sang slide `(2/2)`.
  4. **Không thanh cuộn trong slide**: mọi vùng nội dung bên trong mặt slide dùng `overflow-hidden`.

---

## 4. Cơ chế Xuất PowerPoint chuẩn OOXML

### 4.1. Nền Slide thật (`<p:bg>`)
- Thay vì chèn ảnh nền thành một đối tượng Picture dễ bị click nhầm khi chỉnh sửa, `_set_slide_background()` đăng ký ảnh vào quan hệ của slide (`slide.part.get_or_add_image_part`) và chèn thẻ `<p:bg>` vào vị trí đầu tiên của `<p:cSld>` (trước `<p:spTree>`).
- Hỗ trợ 3 chế độ theo thứ tự ưu tiên:
  1. Màu nền đơn sắc riêng của slide (`custom_bg_color` → `<a:solidFill>`)
  2. Ảnh nền tải lên riêng của slide hoặc toàn bài (`custom_bg_image` → `<a:blipFill>`)
  3. Ảnh nền HD 1600×900 được Pillow render & cache bằng `@lru_cache` từ `services/themes.py`

### 4.2. Hiệu ứng chuyển Slide & Xuất hiện nội dung (`pptx_animations.py`)
- Tuân thủ nghiêm ngặt thứ tự thẻ con ECMA-376 trong `<p:sld>`:
  `p:cSld` → `p:clrMapOvr` → `p:transition` → `p:timing` → `p:extLst`
- Mỗi `<p:cTn>` được cấp `id` nguyên dương duy nhất trên từng slide; mọi `<p:spTgt spid="...">` đều tham chiếu chính xác `shape.shape_id` tồn tại trên slide.
- Hỗ trợ 2 chế độ kích hoạt:
  - `auto`: các nhóm phần tử tự động xuất hiện nối tiếp nhau theo độ trễ (`withEffect` + delay bậc thang).
  - `on_click`: tiêu đề xuất hiện tự động khi mở slide, từng thẻ/cột tiếp theo hiện lần lượt khi người thuyết trình bấm chuột (`clickEffect`).

### 4.3. Đối tượng Kéo-thả tự do (Freeform Overlays) & Speaker Notes
- Tọa độ phần trăm `(x%, y%, w%, h%)` trên Web Studio được ánh xạ trực tiếp sang kích thước PowerPoint:
  `left = (x / 100) × 13.333"`, `top = (y / 100) × 7.5"`.
- Ảnh chèn dạng Base64 Data URL được giải mã và chuẩn hóa lại qua `Pillow` sang PNG sạch trước khi nhúng vào slide.
- `speaker_notes` được ghi trực tiếp vào `slide.notes_slide.notes_text_frame.text`.

---

## 5. Hướng dẫn Mở rộng Dự án

### Thêm Mẫu Background mới
1. Thêm `ThemeSpec` mới vào dictionary `THEMES` trong [`backend/services/themes.py`](../backend/services/themes.py) (chọn `pattern` có sẵn hoặc bổ sung nhánh vẽ Pillow mới trong `render_slide_background`).
2. Thêm bản mô tả màu tương ứng vào `SAMPLE_THEMES` trong [`frontend/src/data/themes.ts`](../frontend/src/data/themes.ts).

### Chỉnh sửa Luật chuyển đổi AI
- Mở [`backend/rules/slide_generation_rules.md`](../backend/rules/slide_generation_rules.md) và chỉnh sửa trực tiếp bằng tiếng Việt (thêm quy tắc riêng, điều chỉnh ngưỡng độ dài hoặc ưu tiên layout). Không cần khởi động lại server vì `load_slide_generation_rules()` đọc mới ở mỗi lần gọi.

### SDK `google-genai` & Bộ quy tắc tổng quát DOCX/PPTX
- Dự án sử dụng SDK mới `google-genai>=1.0.0` (kết hợp định tuyến quota thông minh Flash / Flash Lite + Map-Reduce song song cho tài liệu dài).
- Toàn bộ quy chuẩn chuyển đổi tổng quát cho cả **DOCX & PPTX** được tách tại `backend/rules/universal_conversion_rules.md`, `backend/rules/docx_generation_rules.md`, `backend/rules/slide_generation_rules.md`, `backend/rules/research_deck_rules.md` và được thực thi tất định qua `backend/services/conversion_rules.py`.
- Trên PowerPoint (`.pptx`), các thành phần tổ hợp được gom thành nhóm Native `<p:grpSp>` kéo-thả mượt mà còn Biểu đồ/Bảng giữ dạng `<p:graphicFrame>` Native; trên Word (`.docx`), biểu đồ được vẽ PNG độ phân giải cao bằng `backend/services/chart_renderer.py` kèm bảng số liệu và Heading Outline chuẩn A4.
