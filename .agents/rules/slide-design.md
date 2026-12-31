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

4. **Mọi Component trên PPT đều Tương tác & Kéo-Thả 1:1 (Studio ↔ PowerPoint)**:
   - MỌI thành phần trên mặt slide (Trang bìa, Mục lục, Chuyển Chương, Nhãn/Tiêu đề/Tóm tắt, từng Thẻ `cards`, Bước `numbered_steps`, Cột `comparison`/`two_columns`, Mốc `timeline`, Thẻ `stats_kpi`, khung `chart` & bảng nhận định, khung `table` & chú thích, Banner & thẻ `highlight`, khung `bullets`, thanh gợi ý số liệu, và tất cả đối tượng tự do `OverlayElement`) đều hỗ trợ kéo-thả (`dx`, `dy`), thay đổi kích thước (`dw`, `dh`), đổi màu/tỷ lệ chữ/lớp Z-order trên Web Studio và ánh xạ 1:1 khi xuất `.pptx`.
   - Trong file `.pptx` xuất ra:
     - Các thành phần tổ hợp (Card, KPI, Step, Comparison, Column, Timeline, TOC card, Highlight card) được gom thành **Native PowerPoint Group (`<p:grpSp>`)** có tên rõ ràng để kéo cả khối mượt mà trên PowerPoint đồng thời vẫn sửa từng chữ bên trong.
     - Biểu đồ (`p:graphicFrame` Chart) và Bảng (`p:graphicFrame` Table) luôn giữ dạng Native cấp cao nhất (không nén ảnh phẳng, không nhét sai quy cách vào `grpSp`) để chỉnh số liệu Excel & sửa từng ô trực tiếp.
     - Không bao giờ cắt bỏ âm thầm dữ liệu (tự động phân trang cho bảng > 7 hàng giữ nguyên header, > 4 thẻ KPI, > 6 chương Mục lục).

5. **Chuẩn OOXML PowerPoint, Xuất Word (.docx) & Điều khiển bàn phím**:
   - Giữ đúng thứ tự thẻ con trong `<p:sld>`: `p:cSld → p:clrMapOvr → p:transition → p:timing → p:extLst`.
   - Mọi `spid` trong `<p:timing>` phải khớp shape tồn tại trên slide và mọi `cTn id` phải duy nhất; chỉ ghi `<p:bldP>` cho shape văn bản chuẩn `<p:sp>` (không ghi `bldP` cho `p:grpSp` hay `p:graphicFrame`).
   - Bộ quy tắc tổng quát cho cả DOCX và PPTX đặt tại `backend/rules/universal_conversion_rules.md` và `backend/rules/docx_generation_rules.md` cùng bộ thực thi tại `backend/services/conversion_rules.py`.
   - `SlidePreview.tsx` hỗ trợ phím `↑` / `↓` / `←` / `→` để tinh chỉnh vị trí đối tượng khi đang chọn khối/overlay, và chuyển slide (`↑`/`↓`/`←`/`→`/`PageUp`/`PageDown`) khi không chọn đối tượng nào (luôn bỏ qua khi đang focus `input`/`textarea`/`select`).

6. **Quy chuẩn Thẩm mỹ Hiện đại, Bố cục Timeline/Trục & Chống Lỗi CSS/OOXML**:
   - **Chống ép cột hẹp & khoảng trống chết (Timeline & Tiến trình nhiều mốc)**:
     - Khi `timeline` có **4–5 mốc**, BẮT BUỘC dùng bố cục **Zig-Zag Trục Trung Tâm** (mốc lẻ `1, 3, 5` hàng trên; mốc chẵn `2, 4` hàng dưới xoay quanh trục tiến trình ngang có mũi tên chỉ hướng) để mỗi thẻ rộng `31%–38%` bề ngang slide, chữ lớn rõ (`title >= 18pt`, `body >= 15pt`), không để khoảng trắng chết phía dưới.
     - Với `1–3` mốc có nội dung ngắn (`<= 2` ý), tự căn giữa và giới hạn chiều cao thẻ hợp lý — không kéo giãn thành khối trắng rỗng cao bất hợp lý.
   - **Quy tắc đặt Nhãn Mốc / Giai đoạn (`GĐ 1..5`, Năm, Bước) trên sơ đồ có đường nối**:
     - Trên trục tiến trình trung tâm chỉ hiển thị **nút chấm tròn viền sáng tối giản** nằm đúng tâm điểm giao giữa trục ngang và đường nối đứng — KHÔNG đặt viên thuốc chữ cồng kềnh đè lên trục mảnh.
     - Đặt nhãn mốc (`GĐ 1..5`) **căn giữa phía trên cùng bên trong từng khung nội dung** (thẳng trục đứng với đường nối, kèm tiêu đề căn giữa + đường gạch mảnh), gom chung trong cùng khối tương tác/kéo-thả (`EditableSlideBlock` và `<p:grpSp>` trong `.pptx`), và lược bỏ các chi tiết trang trí trùng lặp (số watermark `01..05` hoặc thanh nhấn góc phụ) để thẻ sạch thoáng.
   - **CẤM lỗi cong góc ("tai mèo") trên thẻ bo tròn**:
     - Tuyệt đối KHÔNG dùng `borderTopWidth` / `borderLeftWidth` dày (`>= 3px`) trực tiếp lên container có bo góc lớn (`rounded-xl` / `rounded-2xl`).
     - Luôn dựng thanh nhấn bằng phần tử độc lập (viên thuốc inset cho `modern_bento`, đường kẻ mảnh không đóng hộp cho `editorial_minimal`, dải đỉnh phẳng trên `rounded-lg` cho `bold_swiss`, dải inset bo đáy cho `classic_card`), kèm bóng đổ nhẹ (`box-shadow` trên Web ↔ DrawingML `<a:outerShdw>` trong `.pptx`).
   - **Luật Tách lớp DOM khi dùng CSS Animation `transform` (Cấm ghi đè `translate(-50%, -50%)`)**:
     - Không bao giờ gắn class hoạt ảnh `.anim-*` (có `animation-fill-mode: both` làm thay đổi `transform`) trực tiếp lên phần tử đang dùng `transform: translate(-50%, -50%)` / `translateY(-50%)` / `translateX(-50%)` để căn tâm.
     - Luôn tách thành 2 lớp: thẻ bọc ngoài giữ tọa độ + `translate(...)` tĩnh, thẻ con bên trong mới gắn class `.anim-*`.
   - **Đồng bộ 4 Phong cách Thiết kế (`design_style`) & Hiệu ứng Logic (Web ↔ OOXML ECMA-376)**:
     - Mọi layout thẻ/cột phải tôn trọng `style.design_style` (`modern_bento`, `editorial_minimal`, `bold_swiss`, `classic_card`) ở cả Web Studio và `doc_service.py`.
     - Mọi transition/animation mới đều phải dùng thẻ chuẩn ECMA-376 Part 1 (`<p:cover>`, `<p:pull>`, `<p:dissolve>`, `<p:strips>`, `<p:anim>`, `<p:animScale>`, `wipe(right)` cho trục `cascade_axis`) để mở trên mọi phiên bản PowerPoint không báo lỗi sửa file.
