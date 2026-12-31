# Tài Liệu REST API

**Base URL (Local / Docker):** `http://localhost:8000`  
**Swagger UI tương tác:** `http://localhost:8000/docs`

---

## 1. Kiểm tra trạng thái hệ thống

### `GET /api/health`
Kiểm tra máy chủ backend, phiên bản API, số lượng theme và trạng thái cấu hình `GEMINI_API_KEY`.

**Response `200 OK`:**
```json
{
  "status": "healthy",
  "version": "2.2.0",
  "gemini_api_key_configured": true,
  "themes_count": 8,
  "limits": {
    "rate_limit_per_minute": 5,
    "rate_limit_per_day": 25,
    "max_total_upload_mb": 35,
    "max_doc_file_mb": 30,
    "max_image_file_mb": 8,
    "max_image_files": 15
  }
}
```

---

## 2. Quản lý Mẫu nền (Sample Backgrounds)

### `GET /api/themes`
Trả về danh sách toàn bộ 8 bộ mẫu nền thuyết trình và bảng màu đi kèm.

**Response `200 OK`:**
```json
{
  "themes": [
    {
      "id": "academic_navy",
      "name": "Học Thuật Navy",
      "subtitle": "Trang trọng, rõ nét — chuẩn bài giảng đại học & hội thảo",
      "category": "Học thuật",
      "is_dark": false,
      "cover_start": "#0F2557",
      "cover_end": "#1E40AF",
      "primary": "#1E3A8A",
      "secondary": "#2563EB",
      "accent": "#F59E0B",
      "content_bg": "#F8FAFC",
      "content_bg_end": "#EFF6FF",
      "card_bg": "#FFFFFF",
      "card_border": "#DBEAFE",
      "text_primary": "#0F172A",
      "text_secondary": "#475569",
      "cover_text": "#FFFFFF",
      "cover_muted": "#CBD5E1",
      "badge_bg": "#DBEAFE",
      "badge_text": "#1E40AF",
      "pattern": "geometric"
    }
  ]
}
```

### `GET /api/themes/{theme_id}/preview/{variant}`
Trả về đúng ảnh nền PNG 1600×900 được dùng khi xuất PowerPoint (có HTTP header `Cache-Control: public, max-age=86400`).

- `theme_id`: `academic_navy` | `chalkboard_edu` | `aurora_violet` | `midnight_tech` | `warm_editorial` | `emerald_nature` | `sunset_creative` | `minimal_swiss`
- `variant`: `cover` | `divider` | `content` | `closing`
- **Response `200 OK`**: `image/png`
- **Response `404 Not Found`**: nếu `theme_id` không tồn tại.

---

## 3. Dữ liệu Mẫu để Trải nghiệm nhanh

### `GET /api/sample-plan` & `GET /api/sample-research-plan`
Trả về một đối tượng `LessonPlan` mẫu hoàn chỉnh (giáo án nhiều chương hoặc bài thuyết trình nghiên cứu đầy đủ biểu đồ/bảng/KPI/timeline & gợi ý số liệu) để kiểm thử ngay lập tức mà không cần gọi Gemini API.

### `GET /api/rules?kind=universal|lesson_plan|research_deck|docx`
Trả về nội dung bộ quy tắc chuyển đổi tổng quát Markdown đang áp dụng trên hệ thống.

### `POST /api/validate-plan`
Kiểm tra & chuẩn hóa một đối tượng `LessonPlan` theo bộ quy tắc tổng quát DOCX & PPTX (`audit_before`, `audit_after`, `normalized_plan`).

---

## 4. Quét ảnh viết tay bằng AI

### `POST /api/scan`
Nhận 1 hoặc nhiều tài liệu (Ảnh `jpg/jpeg/png/webp/bmp/tiff`, PDF `.pdf`, Word `.docx`, Text/Markdown `.txt/.md`) theo thứ tự, trích xuất theo đúng thứ tự đọc thị giác và gửi Gemini Vision/Text API để sinh `LessonPlan` đã qua chuẩn hóa tự động.

- **Content-Type**: `multipart/form-data`
- **Form Fields**:
  - `files` *(bắt buộc, nhiều file)*: ảnh, PDF, DOCX, TXT/MD.
  - `expand_abbreviations` *(boolean, mặc định `true`)*: bật/tắt chuẩn hóa chữ viết tắt tiếng Việt theo ngữ cảnh.
  - `mode` *(mặc định `"lesson_plan"`)*: `"lesson_plan"` hoặc `"research_deck"`.
  - `page_range` *(tùy chọn)*: khoảng trang PDF, ví dụ `"1-20"` hoặc `"3, 5-12"`.

**Response `200 OK`**: JSON `LessonPlan` đầy đủ `chapters`, `sections`, `items`, `layout`, `summary`, `style`.

**Mã lỗi thường gặp**:
- `400 Bad Request`: không có file ảnh, file ảnh hỏng, hoặc thiếu `GEMINI_API_KEY`.
- `500 Internal Server Error`: lỗi gọi Gemini API hoặc phản hồi JSON không hợp lệ.

---

## 5. Tối ưu bố cục slide bằng AI

### `POST /api/optimize-layout`
Gửi `LessonPlan` hiện tại (sau khi người dùng tự sửa nội dung) để Gemini rà soát lại đánh số liền mạch, cân bằng mật độ, tóm tắt `overview`/`summary` và chọn lại các `layout` đa dạng hơn. Giữ nguyên `style` của người dùng.

- **Content-Type**: `application/json`
- **Body**:
```json
{
  "plan": { "...LessonPlan JSON..." }
}
```
- **Response `200 OK`**: JSON `LessonPlan` đã tối ưu.

---

## 6. Xuất & Tải tài liệu PowerPoint / Word

### `POST /api/export?output_format=pptx`
Sinh file `.pptx` hoặc `.docx` từ `LessonPlan` (bao gồm toàn bộ `style`, `slide_overrides`, nền `<p:bg>`, hiệu ứng chuyển slide/nội dung, đối tượng kéo-thả tự do và Speaker Notes).

- **Query Parameter**:
  - `output_format`: `pptx` *(mặc định)* hoặc `docx`
- **Content-Type**: `application/json`
- **Body**: JSON `LessonPlan`
- **Response `200 OK`**:
  - Binary file stream kèm header `Content-Disposition: attachment; filename="Giao_an_<ascii>.<ext>"; filename*=UTF-8''...`
  - MIME Type:
    - `.pptx`: `application/vnd.openxmlformats-officedocument.presentationml.presentation`
    - `.docx`: `application/vnd.openxmlformats-officedocument.wordprocessingml.document`

---

## 7. Chuyển đổi trực tiếp (Direct Convert)

### `POST /api/convert`
Endpoint gộp 1 bước: nhận ảnh đầu vào, quét bằng Gemini và trả thẳng file `.pptx` hoặc `.docx` mà không qua bước chỉnh sửa web.

- **Content-Type**: `multipart/form-data`
- **Form Fields**:
  - `files` *(bắt buộc)*: danh sách file ảnh
  - `output_format` *(mặc định `"pptx"`)*: `pptx` hoặc `docx`
  - `theme_id` *(mặc định `"academic_navy"`)*: mã mẫu nền
  - `expand_abbreviations` *(mặc định `true`)*

---

## Lưu ý khi triển khai Production

1. **Giới hạn CORS**: Trong [`backend/main.py`](../backend/main.py), `allow_origins=["*"]` đang mở cho môi trường phát triển. Khi deploy production, nên thu hẹp về domain thực tế của Frontend.
2. **Giới hạn dung lượng Request**: Khi người dùng tải nhiều ảnh lớn hoặc chèn nhiều ảnh Base64 vào slide, cần cấu hình `client_max_body_size` (ví dụ `25M` – `50M`) ở Nginx / Reverse Proxy.
3. **Bảo mật API Key**: Luôn cấu hình `GEMINI_API_KEY` qua biến môi trường của hệ thống deploy (Docker Secrets / Render / Railway / Fly.io), tuyệt đối không commit `backend/.env` lên Git.
