---
description: Quy chuẩn thiết kế và đồng bộ 1:1 giữa Web Preview (SlidePreview.tsx) và file PowerPoint xuất ra (doc_service.py) cho dự án DocumentScanning.
---

# Quy Chuẩn Thiết Kế Slide (Web Preview ↔ PowerPoint)

Khi chỉnh sửa giao diện slide, thêm layout mới hoặc cập nhật trình xuất `.pptx`, luôn tuân thủ các chuẩn sau:

1. **Đồng bộ 1:1 giữa Web và PPTX**:
   - Mọi thay đổi bố cục, cỡ chữ, cấu trúc mục lục hay thẻ trên `frontend/src/components/SlidePreview.tsx` phải được đồng bộ tương ứng trong `backend/services/doc_service.py`.
   - Quy đổi cỡ chữ chuẩn trên khung 16:9 (`960pt` ngang): `1pt = 0.1042cqw` (`container-type: inline-size`) để Web Preview và PowerPoint hiển thị đúng tỷ lệ trên mọi màn hình.

2. **Khóa trục ngang tuyệt đối (0px lệch) cho mọi layout lưới/cột**:
   - Với `cards`, `two_columns`, `comparison`, `toc`, `highlight`:
     - **Web**: bắt buộc dùng **CSS Grid `subgrid`** (`grid-template-rows: auto 1fr` hoặc `auto 1fr auto`) cho từng hàng để trình duyệt tự đồng bộ chiều cao vùng Header, đường kẻ ngang, tọa độ bắt đầu Body và chiều cao hộp Footer Highlight giữa mọi cột/thẻ.
     - **PPTX**: bắt buộc dùng `_estimate_header_height()` tính chiều cao vùng Header chung theo số dòng thực tế của tiêu đề dài nhất trong hàng; luôn căn trên (`MSO_ANCHOR.TOP`) cho vùng Body để dòng bullet đầu tiên thẳng hàng ngang tuyệt đối.
   - Các cột song song trong cùng 1 slide phải dùng **chung 1 bộ cỡ chữ** (tính mật độ **theo từng thẻ/cột**, không cộng dồn cả slide gây thu nhỏ chữ bất hợp lý).

3. **Slide sạch sẽ, dễ đọc, không chi tiết thừa**:
   - Không hiển thị chữ kỹ thuật (như `LAYOUT: ...`) hoặc dòng đếm mục thừa (như `3 mục nội dung / 01`) bên trong mặt slide.
   - Không cắt ngang giữa từ trên breadcrumb pill (luôn dùng `truncateWords` / `_truncate_words`).
   - Không dùng `truncate` cắt cụt nội dung hộp `★ Trọng tâm`; cho xuống dòng đầy đủ trong khung callout.
   - Tuyệt đối **không dùng `overflow-y-auto` / thanh cuộn** bên trong mặt slide thuyết trình (luôn dùng `overflow-hidden` và cân chỉnh cỡ chữ/padding vừa khít khung 16:9).
   - **Luật tự động tách trang chống bí chữ & cân đối cột song song (Content-Aware Auto-Pagination)**:
     - Luôn giữ ngưỡng cỡ chữ dễ đọc tối thiểu (`body >= 14pt`, `title >= 16.5pt`); tuyệt đối không ép nhỏ chữ để cố nhét vào 1 slide.
     - `_chunk_items_for_layout()` (BE) và `chunkItems()` (FE) phải tính **trọng số dòng/ký tự thực tế theo đúng hình học ngang/dọc của layout**:
       - Với layout **cột song song** (`comparison`: 2 cột, `two_columns`: 2 cột, `cards` 1 hàng: 2–3 thẻ), mỗi cột có trọn chiều cao slide riêng (`max_lines = 24` cho `comparison` / `cards`, `22` cho `two_columns`), tránh tách đôi cặp so sánh `A` & `B` vừa vặn thành 2 slide riêng.
       - Với layout **quy trình / giai đoạn (`numbered_steps`)**: với `2–3` bước/giai đoạn, hiển thị dạng **tiến trình ngang hiện đại** (`01 → 02 → 03`) gồm thanh tròn nối mũi tên phía trên + `2–3` thẻ cột **bằng chiều cao nhau tuyệt đối** (`subgrid`) bên dưới (có thanh nhấn viền trên, không dùng viền trái bị cong móc ở góc bo tròn), giúp tận dụng 100% bề rộng khung 16:9, không bị trống nửa phải và không bao giờ cắt chữ; với `4–6` bước dùng lưới thẻ đều `2×2` / `3×2`.
       - **Luật chống thẻ lẻ (Anti-Orphan Rebalancing)**: khi `cards` hoặc `two_columns` phải tách 4 mục ra 2 trang, tự động cân lại thành `[2, 2]` thay vì để `[3, 1]` sinh ra 1 slide lẻ đơn độc.
   - **Luật Trung Thực Nhãn Chương / Mục (Strict Chapter Faithfulness)**:
     - Tuyệt đối không bịa thêm `"Chương 2"` khi tài liệu gốc chỉ có 1 Chương gồm các mục lớn `I.`, `II.` — dùng đúng nhãn `"Mục I"`, `"Mục II"` (hoặc `"Phần I"`, `"Phần II"`).
     - Trang bìa phải hiển thị đúng đơn vị tương ứng theo `chapter_number` (`Mục lớn` / `Phần` / `Bài` / `Chương`), không gắn cứng chữ `"Chương"`.
   - **Luật 1 Slide = 1 Chủ đề / Tiểu mục Độc Lập & Đánh Số Đơn Gọn Sạch**:
     - Khi một mục lớn có các tiểu mục nhỏ độc lập khác chủ đề (`1.`, `2.`, `3.`), mỗi tiểu mục phải đứng thành **1 slide riêng** với số đơn **`1`, `2`, `3`...** (tự động lược bỏ tiền tố La Mã thừa kiểu `I.1`, `II.1` ở cả Web Preview và PPTX vì nhãn `Mục I`/`Mục II` đã nằm trên breadcrumb/header rồi).
     - Chỉ đặt 2–3 thẻ/cột cạnh nhau trên cùng 1 slide khi chúng có quan hệ **so sánh / đối chiếu / tương đồng** (VD: Trước 1945 vs Sau 1945) hoặc là **các mặt/thành phần/giai đoạn của cùng 1 chủ đề duy nhất**.
   - **Luật Mỗi Ý Một Dòng — CẤM gộp nhiều ý bằng dấu `•` trên cùng 1 dòng (Strict Vertical Bullets)**:
     - Ở **TẤT CẢ mọi layout** (`cards`, `numbered_steps`, `comparison`, `two_columns`, `timeline`, `highlight`, `bullets`, `toc`), mỗi phần tử trong `item.details` (và mỗi mục trong Mục lục) **BẮT BUỘC xuống dòng riêng** với ký hiệu đầu dòng chấm tròn (`•`).
     - **TUYỆT ĐỐI CẤM** dùng `.join(' • ')` để dán nhiều ý `details` thành 1 đoạn văn dài trên 1 dòng.
     - Mọi layout hiển thị `SubItem` đều phải hiển thị đầy đủ cả `item.highlight` (nếu có) với khung nhấn rõ ràng.
   - **Luật Phủ Toàn Chiều Ngang & Tự Phóng To Chữ cho Slide 1 Mục (Full-Width Hero Single-Item Rule)**:
     - **Tuyệt đối không để 1 thẻ/cột bị cụt nửa màn hình**: bất kỳ layout nào (`comparison`, `two_columns`, `cards`, `highlight`) khi trên slide chỉ còn **1 item duy nhất** đều BẮT BUỘC mở rộng chiếm **100% bề rộng vùng nội dung** (`grid-cols-1` / `cols = 1` ở cả FE và PPTX) — không bao giờ khóa cứng `grid-cols-2` hay chia đôi chiều rộng.
     - **Tự động phóng to cỡ chữ & căn giữa khoáng đạt khi slide ít chữ**: khi 1 slide chỉ có 1 thẻ đơn (`n === 1`), tự nâng cỡ chữ lên mức trình chiếu lớn (`title = 24–25pt`, `body = 20.5–21.5pt`, `highlight = 17.5–18pt`, tăng padding và khoảng cách dòng, căn giữa dọc khi `<= 4` gạch đầu dòng) để mặt slide đầy đặn, đọc rõ từ xa, không bị dư khoảng trắng trống rỗng. Khi `cards` có 2 thẻ song song, nâng lên `title = 21.5pt`, `body = 18.5pt`.
   - Trong slide Mục lục (`toc`), mỗi mục lớn của Chương (`I.`, `II.`, `III.`) luôn nằm trên **1 dòng riêng**, không gộp chung 1 dòng bằng dấu `•`.
   - Chuẩn hóa đánh số badge đồng nhất trong 1 slide (`01`, `02`, `03` hoặc `A`, `B`) và luôn có khoảng trắng thoáng hai bên dấu `•` trên thanh tiêu đề cột so sánh (`A • Tiêu đề`).

4. **Chuẩn OOXML PowerPoint & Điều khiển bàn phím**:
   - Giữ đúng thứ tự thẻ con trong `<p:sld>`: `p:cSld → p:clrMapOvr → p:transition → p:timing → p:extLst`.
   - Mọi `spid` trong `<p:timing>` phải khớp shape tồn tại trên slide và mọi `cTn id` phải duy nhất.
   - `SlidePreview.tsx` hỗ trợ phím `↑` / `↓` / `←` / `→` / `PageUp` / `PageDown` ngay ở chế độ xem trước thường (bỏ qua khi đang focus `input`/`textarea`/`select`).
