# Handwritten Lesson Plan AI Studio

Ứng dụng web ứng dụng **Google Gemini Vision AI** để chuyển đổi ảnh chụp giáo án, vở ghi chép viết tay (mọi môn học & thể loại tài liệu) thành bài thuyết trình **PowerPoint (`.pptx`)** chuẩn chỉ có hiệu ứng đầy đủ và tài liệu **Word (`.docx`)** chuyên nghiệp, kèm trình chỉnh sửa trực tiếp trên trình duyệt theo phong cách PowerPoint/Canva.

---

## Tính năng nổi bật

### 1. Quét tài liệu đa định dạng & Đa lĩnh vực (Domain-Aware AI)
- Hỗ trợ kéo/thả nhiều trang ảnh liên tiếp (`PNG`, `JPG`, `JPEG`, `WEBP`, `BMP`, `TIFF`), **PDF (`.pdf`)** (đọc theo đúng thứ tự thị giác `(y0, x0)`, lọc rác dấu/watermark tự động & render trang scan bằng PyMuPDF), **Word (`.docx`)** (giữ cấp Heading & chống lặp ô gộp bảng), và **Text/Markdown (`.txt`, `.md`)**.
- Hỗ trợ 2 chế độ: **Số hóa Giáo án / Vở ghi viết tay (`lesson_plan`)** và **Tổng hợp Bài Thuyết Trình Nghiên Cứu (`research_deck`)** có Biểu đồ native, Bảng, KPI, Timeline, Speaker Notes và Slide mẫu gợi ý nguồn số liệu.
- Tự nhận diện ngữ cảnh môn học, **bảo toàn tuyệt đối công thức, số liệu, ký hiệu khoa học** (`n²`, `H2O`, `T`, `f(x)`…) và tùy chọn **chuẩn hóa chữ viết tắt tiếng Việt**.
- Bộ quy tắc chuyển đổi tổng quát cho cả **DOCX & PPTX** được tách riêng dễ chỉnh sửa tại [`backend/rules/universal_conversion_rules.md`](backend/rules/universal_conversion_rules.md), [`backend/rules/docx_generation_rules.md`](backend/rules/docx_generation_rules.md), [`backend/rules/slide_generation_rules.md`](backend/rules/slide_generation_rules.md), và [`backend/rules/research_deck_rules.md`](backend/rules/research_deck_rules.md) kèm bộ thực thi chuẩn hóa tự động [`backend/services/conversion_rules.py`](backend/services/conversion_rules.py).

### 2. 10 Kiểu Bố cục tự cân đối & Tự động phân trang không cắt xén dữ liệu
- Hỗ trợ đầy đủ 10 kiểu bố cục: **Thẻ lưới (`cards`)**, **2 Cột cân đối (`two_columns`)**, **So sánh 2 vế (`comparison`)**, **Quy trình đánh số (`numbered_steps`)**, **Dòng thời gian (`timeline`)**, **Chỉ số KPI (`stats_kpi`)**, **Biểu đồ Native (`chart` — Cột/Đường/Tròn)**, **Bảng ma trận (`table`)**, **Điểm nhấn trọng tâm (`highlight`)**, và **Danh sách phân cấp (`bullets`)**.
- **Khóa trục ngang tuyệt đối (0px lệch)**: Mọi thẻ/cột trong cùng một hàng đều căn thẳng hàng tiêu đề, đường kẻ phân cách, dòng nội dung đầu tiên và hộp `★ Trọng tâm` (CSS `subgrid` trên Web và tính dòng thực tế trên PPTX).
- **Không cắt bỏ âm thầm dữ liệu (Zero Silent Truncation)**: Tự động phân trang cân đối cho bảng dài `> 7` hàng (giữ nguyên hàng tiêu đề), `> 4` thẻ KPI, `> 6` chương Mục lục, và mọi nội dung dày chữ; chống thẻ lẻ `[3, 1]` → `[2, 2]`.
- Hỗ trợ nút **AI chia bố cục** (`POST /api/optimize-layout`) và **Kiểm tra chuẩn quy tắc** (`POST /api/validate-plan`).

### 3. Hybrid PowerPoint Studio — Tương tác Kéo-Thả & Thiết kế chuẩn cho MỌI Component
- **Mọi thành phần trên PPT đều tương tác trực tiếp**: Kéo-thả, thay đổi kích thước (resize), bắt dính căn lề thông minh (**Smart Snap Guides**), đẩy nhẹ bằng phím mũi tên, khóa vị trí, chỉnh lớp Z-order, và tùy chỉnh màu nền/viền/nhấn/chữ/cỡ chữ riêng cho **từng khối gốc** (Thẻ, Cột, Bước, KPI, Biểu đồ, Bảng, Timeline, Banner, Tiêu đề, Mục lục…) lẫn **8 loại đối tượng tự do** (`Chữ`, `Ảnh`, `Hình chữ nhật`, `Hình tròn`, `Mũi tên`, `Chú thích`, `Đường kẻ`, `Huy hiệu`) — ánh xạ **1:1** ra file `.pptx`.
- **Tương tác Native trong Microsoft PowerPoint**: Các thành phần tổng hợp (Card, KPI, Step, Comparison, Column, Timeline, TOC card) được xuất dưới dạng **PowerPoint Group (`<p:grpSp>`)** chuẩn OOXML kéo cả khối mượt mà nhưng vẫn nhấp đúp sửa từng chữ; Biểu đồ và Bảng luôn giữ dạng **Native editable** để chỉnh số liệu Excel & từng ô trực tiếp.
- **Xuất Word (`.docx`) chuẩn xuất bản**: Khổ A4/Letter, đồng bộ Font tiếng Việt, Header chạy trang + số trang `Trang X / Y`, Heading Outline hỗ trợ Navigation Pane, tự động lặp tiêu đề bảng qua trang (`w:tblHeader`), chống tách dòng (`w:cantSplit`), nhúng **ảnh biểu đồ PNG độ phân giải cao** + bảng số liệu, bố cục riêng cho So sánh / Quy trình / Timeline, kèm Speaker Notes & ảnh chèn từ Studio.

### 4. 8 Mẫu Background HD & Hiệu ứng PowerPoint chuẩn OOXML
- **8 bộ mẫu nền HD (1600×900)** thiết kế riêng cho từng loại slide (*Trang bìa*, *Chuyển Chương*, *Nội dung*, *Kết thúc*):
  1. *Học Thuật Navy* (`academic_navy`)
  2. *Bảng Xanh Giáo Dục* (`chalkboard_edu`)
  3. *Aurora Hiện Đại* (`aurora_violet`)
  4. *Midnight Dark Pro* (`midnight_tech`)
  5. *Giấy Cổ Điển* (`warm_editorial`)
  6. *Thiên Nhiên Xanh Ngọc* (`emerald_nature`)
  7. *Hoàng Hôn Sáng Tạo* (`sunset_creative`)
  8. *Tối Giản Thụy Sĩ* (`minimal_swiss`)
- Cho phép chọn **mẫu nền / màu đơn sắc / ảnh nền tự tải lên** riêng cho từng slide hoặc áp dụng toàn bài.
- Xuất nền vào đúng thẻ **`<p:bg>` chuẩn PowerPoint** (không bao giờ bị click nhầm nền khi mở sửa trên Microsoft PowerPoint).
- Đầy đủ hiệu ứng chuẩn OOXML:
  - **Chuyển slide (`p:transition`)**: `Fade`, `Push`, `Wipe`, `Zoom`, `Split`, hoặc `None`.
  - **Xuất hiện nội dung (`p:timing`)**: `Float Up`, `Fade In`, `Wipe Up`, `Zoom In` với 2 chế độ kích hoạt (**Tự động mượt mà** / **Khi bấm chuột**).
- Tự động sinh **Trang bìa**, **Slide Mục lục (Agenda)**, **Slide chuyển Chương**, **Thanh tiến độ + Số trang**, **Slide Kết thúc / Q&A**, và **Speaker Notes**.

---

## Luồng xử lý hệ thống

```mermaid
flowchart LR
    A["Ảnh viết tay<br/>(1 hoặc nhiều trang)"] --> B["Frontend Studio<br/>(React + TypeScript)"]
    B -->|"POST /api/scan"| C["FastAPI Backend"]
    R["Rulebook AI<br/>slide_generation_rules.md"] --> D["Gemini Vision API"]
    C --> D
    D -->|"JSON LessonPlan<br/>(Chapters → Sections → Items)"| B
    B -->|"Sửa trực tiếp, chọn nền,<br/>hiệu ứng, kéo-thả overlay"| B
    B -->|"POST /api/export?output_format=pptx|docx"| C
    C --> E["Pillow HD Backgrounds<br/>+ python-pptx (OOXML)<br/>+ python-docx"]
    E --> F["File .pptx / .docx<br/>chuẩn thuyết trình"]
```

---

## Cấu trúc thư mục dự án

```text
DocumentScanning/
├── backend/
│   ├── core/
│   │   └── config.py                  # Đọc cấu hình môi trường (.env)
│   ├── models/
│   │   └── schemas.py                 # Pydantic schemas (LessonPlan, Chapter, SlideOverride, OverlayElement...)
│   ├── rules/
│   │   └── slide_generation_rules.md  # Bộ quy tắc tổng quát cho AI chuyển ảnh → slide
│   ├── services/
│   │   ├── ai_service.py              # Tích hợp Gemini Vision OCR, tối ưu bố cục & dữ liệu mẫu
│   │   ├── doc_service.py             # Engine xuất PowerPoint (.pptx) & Word (.docx)
│   │   ├── pptx_animations.py         # Generator hiệu ứng OOXML (p:transition & p:timing)
│   │   └── themes.py                  # 8 bộ theme & Pillow renderer tạo ảnh nền 16:9 HD
│   ├── .env.example                   # Mẫu biến môi trường
│   ├── Dockerfile
│   ├── main.py                        # FastAPI app & REST API endpoints
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/
│   │   │   ├── FileUploader.tsx       # Kéo-thả ảnh & sắp xếp thứ tự trang
│   │   │   ├── Header.tsx             # Thanh tiêu đề ứng dụng
│   │   │   ├── InlineEditableText.tsx # Sửa chữ trực tiếp trên mặt slide
│   │   │   ├── LessonEditor.tsx       # Không gian làm việc 3 tab + Undo/Redo stack
│   │   │   ├── OverlayCanvasLayer.tsx # Lớp kéo-thả & resize đối tượng tự do
│   │   │   ├── SlideInspector.tsx     # Bảng thuộc tính Slide & đối tượng bên phải
│   │   │   ├── SlidePreview.tsx       # Hybrid PowerPoint Studio 3 cột + Trình chiếu
│   │   │   ├── ThemePicker.tsx        # Thư viện 8 mẫu nền, hiệu ứng & cấu trúc deck
│   │   │   └── WordPreview.tsx        # Xem trước văn bản Word đồng bộ theme
│   │   ├── data/
│   │   │   └── themes.ts              # Định nghĩa 8 theme, font, layout, hiệu ứng
│   │   ├── services/
│   │   │   └── api.ts                 # Axios client gọi Backend API
│   │   ├── types/
│   │   │   └── index.ts               # TypeScript interfaces đồng bộ Backend
│   │   ├── App.tsx
│   │   ├── index.css                  # Tailwind + Keyframes hiệu ứng chuyển slide/nội dung
│   │   └── main.tsx
│   ├── Dockerfile
│   ├── package.json
│   └── vite.config.ts
├── docs/
│   ├── ARCHITECTURE.md                # Tài liệu kiến trúc & kỹ thuật chi tiết
│   └── API.md                         # Tài liệu đầy đủ các REST API endpoints
├── sampledata/                        # Bộ ảnh viết tay mẫu dùng để kiểm thử
├── docker-compose.yml
├── pyrightconfig.json
└── README.md
```

---

## Công nghệ sử dụng

| Tầng | Công nghệ |
| :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, Axios, React Dropzone, Lucide React, Sonner |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 |
| **AI / OCR** | Google Gemini Vision API (`google-genai`), PyMuPDF (`pymupdf`) |
| **Tạo tài liệu & Đồ họa** | `python-pptx`, `python-docx`, `lxml` (OOXML), `Pillow` (HD background rendering) |
| **Triển khai** | Docker & Docker Compose |

---

## Hướng dẫn cài đặt & khởi chạy

### Yêu cầu trước khi chạy
- Lấy Google Gemini API Key tại [Google AI Studio](https://aistudio.google.com/).
- Sao chép file cấu hình mẫu và điền API key vào `backend/.env`:
  ```bash
  cp backend/.env.example backend/.env
  ```
  Nội dung `backend/.env`:
  ```env
  GEMINI_API_KEY=your_actual_gemini_api_key
  PORT=8000
  ```

### Cách 1: Chạy bằng Docker Compose (Khuyên dùng khi deploy)
```bash
docker-compose up --build
```
- **Web Studio (Frontend)**: http://localhost:3000
- **API Documentation (Swagger UI)**: http://localhost:8000/docs

### Cách 2: Chạy trực tiếp trên máy (Local Development)

1. **Khởi chạy Backend (Python 3.11+)**:
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   ```
   *(Trên macOS/Linux thay `.\.venv\Scripts\python.exe` bằng `./.venv/bin/python`.)*

2. **Khởi chạy Frontend (Node.js 18+)**:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

3. Truy cập http://localhost:3000 — bạn có thể tải ảnh viết tay lên hoặc bấm **"Xem thử với giáo án mẫu"** để trải nghiệm ngay toàn bộ tính năng Studio, mẫu nền, hiệu ứng và xuất file.

---

## Tùy biến quy tắc AI (`slide_generation_rules.md`)

Toàn bộ luật OCR, đánh số liền mạch, giới hạn mật độ chữ, tiêu chí tự tách slide và ma trận chọn layout được đặt tại [`backend/rules/slide_generation_rules.md`](backend/rules/slide_generation_rules.md).
- Backend đọc trực tiếp file này ở mỗi lần quét ảnh hoặc tối ưu bố cục → **chỉ cần chỉnh sửa và lưu file `.md`, thay đổi có hiệu lực ngay lập tức** mà không cần build lại Frontend hay sửa code Python.

---

## Tài liệu chi tiết

- **Kiến trúc hệ thống & Thiết kế kỹ thuật**: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md)
- **Tài liệu REST API**: [`docs/API.md`](docs/API.md)
- **Tích hợp MCP Server (Antigravity / Cursor / Claude Desktop)**: [`docs/MCP.md`](docs/MCP.md)
