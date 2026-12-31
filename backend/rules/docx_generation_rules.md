# QUY TẮC TỔNG QUÁT CHUYỂN ĐỔI TÀI LIỆU SANG WORD (.DOCX)

Bộ quy tắc này điều phối bộ máy xuất Word (`generate_word()` trong `backend/services/doc_service.py`) và bản xem trước (`WordPreview.tsx`), đảm bảo file `.docx` xuất ra đạt chuẩn **giáo án / báo cáo học thuật / tài liệu in ấn chuyên nghiệp**.

---

## 1. THIẾT LẬP TRANG & TYPOGRAPHY CHUẨN IN ẤN

1. **Khổ giấy mặc định A4 (`210mm × 297mm`)**:
   - Hỗ trợ tùy chọn `A4` (mặc định chuẩn Việt Nam & quốc tế) hoặc `Letter`.
   - Lề trang cân đối: Trên `0.8"`, Dưới `0.8"`, Trái `0.85"`, Phải `0.85"` (vùng nội dung hữu dụng `6.57"` trên A4).
2. **Header & Footer tự động**:
   - Bật `different_first_page_header_footer = True` để trang đầu (có hộp Bìa màu) sạch sẽ không bị lặp Header.
   - Trang 2 trở đi: Header căn phải hiển thị tên tài liệu & môn học (chữ nhỏ `8.5pt`, màu trung tính, có đường kẻ mảnh đáy).
   - Footer căn giữa hoặc phải hiển thị số trang tự động `Trang [PAGE] / [NUMPAGES]` bằng trường XML chuẩn Word (`w:fldChar`).
3. **Đồng bộ Font tiếng Việt 100%**:
   - Áp dụng đúng `plan.style.font_family` (mặc định `Segoe UI`, hỗ trợ `Times New Roman`, `Arial`, `Calibri`, `Georgia`, `Verdana`) cho cả `ascii`, `hAnsi`, `cs`, `eastAsia` để tiếng Việt có dấu không bao giờ nhảy font.
   - Bậc cỡ chữ chuẩn đọc & in:
     - Tiêu đề tài liệu: `19pt Bold`
     - Tên Chương (`Heading 1`): `13.5pt Bold UPPERCASE`
     - Tên Mục (`Heading 2`): `12.5pt Bold`
     - Tiêu đề Ý chính (`Heading 3`): `11pt Bold`
     - Thân văn bản & gạch đầu dòng: `10.5pt Regular`, giãn dòng `1.18–1.25`
     - Chú thích bảng/biểu đồ/nguồn: `9pt Italic`

---

## 2. PHÂN CẤP HEADING NATIVE & CHỐNG MỒ CÔI TRANG (PAGINATION HYGIENE)

1. **Ánh xạ đúng cấp Outline của Word**:
   - `ChapterItem` → gắn outline level 0 (`Heading 1` tương thích Navigation Pane của Word).
   - `SectionItem` → gắn outline level 1 (`Heading 2`), kèm `keep_with_next = True`.
   - `SubItem.title` → gắn `keep_with_next = True` khi có `details` bên dưới.
2. **Phân trang sạch cho bảng & hộp nhấn**:
   - Mọi bảng dữ liệu bắt buộc gắn `<w:tblHeader/>` trên hàng tiêu đề để Word tự động lặp lại dòng tiêu đề khi bảng dài qua trang mới.
   - Mọi hàng bảng gắn `<w:cantSplit/>` để không bị cắt đôi chữ giữa hai trang in.
   - Hỗ trợ tùy chọn `docx_chapter_page_breaks` (ngắt trang trước mỗi Chương mới từ Chương 2 trở đi) cho tài liệu/báo cáo nhiều chương.

---

## 3. QUY TẮC ÁNH XẠ TỪNG LAYOUT SANG CẤU TRÚC WORD

| Layout trong `LessonPlan` | Cách trình bày chuẩn trong file `.docx` |
| :--- | :--- |
| `comparison` | Bảng đối chiếu **2 cột song song** (hàng tiêu đề màu Primary & Secondary, mỗi cột chứa gạch đầu dòng + hộp `★ Trọng tâm` bên dưới) |
| `numbered_steps` / `timeline` | Bảng tiến trình **2 cột** (cột trái là nhãn mốc/bước tô màu nhấn gọn, cột phải là tiêu đề + gạch đầu dòng + điểm nhấn) |
| `stats_kpi` | Bảng lưới thẻ KPI (tối đa 4 cột/hàng; nếu `> 4` KPI tự động xếp thêm hàng tiếp theo, **không cắt bỏ**) |
| `table` | Bảng dữ liệu đầy đủ cột & hàng, độ rộng cột tính theo trọng số ký tự, lặp header khi sang trang, tô nền xen kẽ + dòng chú thích |
| `chart` | **Chèn ảnh biểu đồ PNG độ phân giải cao** vẽ đúng loại (`bar` / `line` / `pie`) theo màu theme + bảng số liệu gọn bên dưới + nguồn số liệu |
| `highlight` | Khung nhấn `★ TRỌNG TÂM` nổi bật ở đầu mục + các ý phân tích chi tiết bên dưới |
| `cards` / `two_columns` / `bullets` | Phân cấp rõ ràng Tiêu đề ý → Gạch đầu dòng dọc (`•`) → Hộp nhấn `★ Ghi chú / Trọng tâm` (viền trái màu Accent) |

---

## 4. BẢO TOÀN GHI CHÚ & TÀI NGUYÊN NGƯỜI DÙNG TỪ STUDIO

1. **Ghi chú giảng dạy / Speaker Notes**: nếu `docx_include_speaker_notes = True` và mục có lời thoại thuyết trình (từ AI hoặc người dùng sửa trong Studio), xuất thành hộp *"Ghi chú thuyết trình / Diễn giải mở rộng"* gọn nhẹ, nền xám nhạt viền trái xanh.
2. **Gợi ý tìm số liệu nghiên cứu (`research_suggestion`)**: nếu `docx_include_research_suggestions = True`, xuất hộp màu hổ phách gồm: *Số liệu cần bổ sung*, *Lý do*, *Nguồn uy tín*, *Từ khóa tìm kiếm*, *Cách điền*.
3. **Ảnh minh họa người dùng tự chèn (Overlay Images)**: nếu người dùng chèn thêm hình ảnh minh họa vào slide của mục nào trong Studio, ảnh đó cũng được tự động nhúng sạch đẹp vào cuối mục tương ứng trong file `.docx` (không bị mất công chỉnh sửa khi chuyển định dạng xuất).
