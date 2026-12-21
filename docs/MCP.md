# Hướng dẫn cấu hình MCP cho DocumentScanning

Dự án cung cấp **MCP Server riêng** tại [`backend/mcp_server.py`](../backend/mcp_server.py) và file cấu hình mẫu [`mcp_config.example.json`](../mcp_config.example.json) gồm 3 MCP gọn nhẹ cho môi trường phát triển & làm việc với AI Agent (Antigravity, Cursor, Claude Desktop):

1. **`document-scanning`** *(tự viết trong dự án)*: Quét ảnh vở viết tay / trang sách, tạo slide mẫu + gợi ý nguồn & từ khóa tìm số liệu (đồng nhất 100% với bản Web deploy), sửa dữ liệu biểu đồ/bảng/KPI khi người dùng cung cấp số liệu thật, và xuất `.pptx` / `.docx`. Tự đọc `GEMINI_API_KEY` từ `backend/.env`.
2. **`context7`**: Tra cứu tài liệu thư viện phiên bản mới nhất (`python-pptx`, `FastAPI`, `React`, `google-genai`) khi lập trình (**không cần API key**).
3. **`playwright`**: Điều khiển trình duyệt tự động để kiểm thử giao diện tại `http://localhost:3000` (**không cần API key**).

---

## 1. Cài đặt nhanh (Local - Stdio)

### Bước 1: Cài thư viện MCP vào môi trường ảo Backend
```powershell
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
```

### Bước 2: Copy cấu hình mẫu vào AI Client của bạn
- **Antigravity:** copy nội dung từ `mcp_config.example.json` vào `C:\Users\<TenBan>\.gemini\config\mcp_config.json` (gộp vào khóa `"mcpServers"` nếu file đã tồn tại).
- **Cursor:** copy vào `.cursor/mcp.json`.
- **Claude Desktop:** copy vào `%APPDATA%\Claude\claude_desktop_config.json`.

Sau đó chỉ cần kiểm tra lại:
- Đường dẫn tới `backend/.venv/Scripts/python.exe` và `backend/mcp_server.py` khớp vị trí dự án trên máy bạn.
- Cả 3 MCP đều **không cần điền thêm API key nào vào `mcp_config.json`** (`document-scanning` tự đọc `GEMINI_API_KEY` từ `backend/.env`).

> **Bảo mật Git:** `.gitignore` đã chặn sẵn `mcp_config.json` và `.cursor/mcp.json`. Tuyệt đối không ghi API key thật vào `mcp_config.example.json`.

---

## 2. Danh sách Tools, Resources & Prompts của `document-scanning`

### Tools
- `list_themes()` — Liệt kê 8 mẫu nền HD, 10 loại layout và các hiệu ứng hỗ trợ.
- `get_sample_deck(mode)` — Lấy JSON mẫu (`lesson_plan` hoặc `research_deck`).
- `scan_documents(input_paths, mode, expand_abbreviations)` — Quét ảnh hoặc cả thư mục ảnh bằng Gemini Vision (tự Map-Reduce nếu > 7 trang sách).
- `optimize_deck_layout(plan_json)` — Tối ưu bố cục slide & đánh số bằng AI.
- `patch_slide_data(plan_json, chapter_index, section_index, ...)` — Cập nhật số liệu thật (`chart_data` / `table_data` / `kpi_metrics`) và gỡ nhãn `is_data_placeholder`.
- `export_presentation(plan_json, output_path, output_format, theme_id, ...)` — Xuất `.pptx` hoặc `.docx` trực tiếp ra ổ đĩa.
- `convert_to_deck(input_paths, output_path, mode, output_format, theme_id)` — Gộp quét + xuất trong 1 bước.

### Resources
- `rules://lesson-plan` — Quy tắc số hóa vở ghi tay.
- `rules://research-deck` — Quy tắc tổng hợp bài thuyết trình nghiên cứu.
- `schema://lesson-plan` — JSON Schema chuẩn để AI dựng slide từ văn bản/PDF mà không cần ảnh.
- `themes://catalog` — Danh mục 8 mẫu nền HD.

### Prompts
- `book_to_research_deck` — Quy trình tổng hợp thư mục trang sách thành deck nghiên cứu.
- `handwritten_to_slides` — Quy trình số hóa vở ghi tay thành PowerPoint.

---

## 3. Tùy chọn chạy dạng HTTP (Deploy Remote MCP)

Nếu sau này bạn muốn triển khai MCP Server `document-scanning` lên máy chủ để kết nối từ xa qua Streamable HTTP:

```powershell
backend\.venv\Scripts\python.exe backend\mcp_server.py --transport streamable-http --host 0.0.0.0 --port 8001
```

Endpoint mặc định: `http://<host>:8001/mcp` (tương thích khóa `"url"` trong `mcp_config.json`).

> **Lưu ý khi deploy Web App:** `context7` và `playwright` trong `mcp_config.json` chỉ chạy trên máy local phục vụ lập trình/test UI, không ảnh hưởng tới Web App (React + FastAPI) khi deploy production.
