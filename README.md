# Handwritten Lesson Plan AI Studio

Ứng dụng web ứng dụng **Google Gemini Vision AI** để chuyển đổi ảnh chụp giáo án, vở ghi chép viết tay (mọi môn học & thể loại tài liệu) thành bài thuyết trình **PowerPoint (`.pptx`)** chuẩn chỉ có hiệu ứng đầy đủ và tài liệu **Word (`.docx`)** chuyên nghiệp, kèm trình chỉnh sửa trực tiếp trên trình duyệt theo phong cách PowerPoint/Canva.

---

## Tính năng nổi bật

### 1. Quét ảnh viết tay thông minh & Đa lĩnh vực (Domain-Aware OCR)
- Hỗ trợ kéo/thả nhiều trang ảnh liên tiếp (`PNG`, `JPG`, `JPEG`, `WEBP`) và **sắp xếp lại thứ tự trang** trước khi gửi AI.
- Tự nhận diện ngữ cảnh môn học (Toán, Lý, Hóa, Sinh, Văn, Sử, Địa, Kinh tế, Luật, Tin học, Ngoại ngữ, Ghi chú công việc…), **bảo toàn tuyệt đối công thức, số liệu, ký hiệu khoa học** (`n²`, `H2O`, `T`, `f(x)`…) và tùy chọn **chuẩn hóa chữ viết tắt tiếng Việt**.
- Đọc hiểu cấu trúc ghi chép trực quan: sơ đồ ngoặc nhọn `{`, mũi tên `→`, dấu nhấn `*`, bảng đối chiếu, bài tập thực hành.
- Tự động gộp nội dung liên trang, **phân cấp theo Chương / Bài → Mục lớn → Ý chi tiết**, và **đánh số liền mạch** (`I, II, III...`) ngay cả khi vở gốc bị nhảy/lặp số.
- Bộ quy tắc chuyển đổi được tách riêng ra file Markdown tiếng Việt dễ chỉnh sửa tại [`backend/rules/slide_generation_rules.md`](backend/rules/slide_generation_rules.md).

### 2. Bố cục tự cân đối & Tự động tách trang chống bí chữ
- AI tự chọn layout phù hợp nhất cho từng mục trong 6 kiểu bố cục: **Thẻ lưới (`cards`)**, **2 Cột cân đối (`two_columns`)**, **So sánh 2 vế (`comparison`)**, **Quy trình đánh số (`numbered_steps`)**, **Điểm nhấn trọng tâm (`highlight`)**, và **Danh sách phân cấp (`bullets`)**.
- **Khóa trục ngang tuyệt đối (0px lệch)**: Mọi thẻ/cột trong cùng một hàng đều căn thẳng hàng tiêu đề, đường kẻ phân cách, dòng nội dung đầu tiên và hộp `★ Trọng tâm` (dùng CSS `subgrid` trên Web và tính dòng thực tế trên PPTX).
- **Tự động tách trang thông minh (Content-Aware Auto-Pagination)**: Khóa sàn cỡ chữ dễ đọc (`≥ 14pt` nội dung, `≥ 16.5pt` tiêu đề); nếu mục có quá nhiều ý hoặc dòng dài, hệ thống tự động tách sang slide `(1/2)`, `(2/2)` cho thoáng đẹp thay vì ép nhỏ chữ.
- Hỗ trợ nút **AI chia bố cục** (`POST /api/optimize-layout`) để AI sắp xếp lại bố cục bất cứ lúc nào sau khi chỉnh sửa thủ công.

### 3. Hybrid PowerPoint Studio — Chỉnh sửa trực tiếp trên Web
- **Giao diện 3 cột chuẩn PowerPoint**:
  - **Cột trái**: Quản lý danh sách slide (thêm slide mới, nhân bản, đổi thứ tự lên/xuống, xóa slide).
  - **Ở giữa**: Mặt slide 16:9 tương tác trực tiếp — **nhấp thẳng vào bất kỳ chữ nào để sửa**, thêm dòng nội dung, và thanh **Ghi chú người thuyết trình (Speaker Notes)** ngay bên dưới.
  - **Thanh Ribbon trên & Cột phải (Inspector)**: Đổi **Font chữ**, phóng to/thu nhỏ tỷ lệ cỡ chữ (`A- / A+`), **B / I / U**, căn lề, màu chữ, đổi **Layout**, **Undo / Redo** (`Ctrl+Z` / `Ctrl+Y`).
- **Chèn & kéo-thả tự do đối tượng trên slide**: Chèn thêm **Textbox**, **Ảnh minh họa từ máy**, **Hình chữ nhật**, **Hình tròn**, **Mũi tên**, **Hộp chú thích** — kéo thả vị trí, kéo góc phóng to/thu nhỏ, chỉnh màu/viền/chữ và xuất ra đúng tọa độ đó trong `.pptx`.
- **Trình chiếu thử & Điều khiển bàn phím**: Hỗ trợ phím `←` / `→` / `PageUp` / `PageDown` chuyển slide ngay trong Studio và chế độ **Trình chiếu toàn màn hình** (`Space` / `Enter` / `ESC`).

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
| **AI / OCR** | Google Gemini Vision API (`google-generativeai`) |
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
