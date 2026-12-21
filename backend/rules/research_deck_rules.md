# QUY TẮC CHUYỂN ĐỔI TRANG SÁCH / TÀI LIỆU DÀI THÀNH BÀI THUYẾT TRÌNH NGHIÊN CỨU CHUẨN CHỈ

Bộ quy tắc này áp dụng khi người dùng đưa vào **nhiều trang sách, tài liệu giáo trình, bài báo khoa học hoặc tài liệu chuyên ngành dài** để tạo thành một **bài thuyết trình nghiên cứu trực quan, cô đọng, giàu hình ảnh hóa dữ liệu** — KHÔNG sao chép nguyên văn thành bức tường chữ.

---

## 1. TƯ DUY BÀI THUYẾT TRÌNH NGHIÊN CỨU (RESEARCH PRESENTATION MINDSET)

1. **Tổng hợp sắc sảo — Không chép lại sách**:
   - Đọc xuyên suốt toàn bộ các trang tài liệu, nắm trục lập luận chính của chương/tài liệu.
   - Chắt lọc các ý cốt lõi để hiển thị **cô đọng, trực quan trên slide**; phần diễn giải sâu, bối cảnh chi tiết hoặc ví dụ dài từ sách đưa vào trường **`speaker_notes`** (lời thoại người thuyết trình) để vừa giữ đủ 100% kiến thức sách, vừa giúp mặt slide cực kỳ sạch đẹp.
2. **Mạch kể chuyện học thuật chuẩn chỉ**:
   - **Phần mở đầu**: Đặt vấn đề, bối cảnh, mục tiêu hoặc câu hỏi trọng tâm của chương sách.
   - **Phần phân tích cốt lõi**: Trình bày lý thuyết, phân loại, cơ chế, so sánh, lịch sử phát triển, bảng tổng hợp và phân tích đa chiều.
   - **Phần minh chứng số liệu & biểu đồ**: Chuyển mọi con số/tỷ lệ/bảng có trong sách thành `stats_kpi`, `chart` hoặc `table`.
   - **Phần tổng kết & hàm ý**: Rút ra kết luận chính, ứng dụng thực tiễn hoặc câu hỏi thảo luận.
3. **Trung thực tuyệt đối với dữ liệu thật**:
   - **KHÔNG BAO GIỜ bịa số liệu rồi giả vờ là số thật!**
   - Mọi số liệu có trong tài liệu gốc phải giữ chính xác 100% và ghi rõ nguồn/trang nếu có.

---

## 2. LUẬT TẠO SLIDE MẪU & GỢI Ý TÌM SỐ LIỆU (SMART DATA-GAP TEMPLATES)

Đây là điểm tạo nên đẳng cấp của một **bài nghiên cứu chuyên nghiệp**:

1. **Khi nào tạo Slide Mẫu Gợi ý Số liệu**:
   - Khi tài liệu đưa ra nhận định định tính quan trọng (ví dụ: *"tăng trưởng nhanh"*, *"ảnh hưởng sâu rộng"*, *"chênh lệch rõ rệt giữa các nhóm"*, *"xu hướng dịch chuyển mạnh"*) **nhưng trang sách thiếu số liệu thống kê thực tế hoặc thiếu số liệu cập nhật mới nhất**.
   - Hãy chủ động tạo **1 đến 2 slide mẫu trực quan** (`chart`, `stats_kpi` hoặc `table`) đặt ngay sau phần phân tích tương ứng, đánh dấu **`"is_data_placeholder": true`**.
2. **Cách trình bày Slide Mẫu Gợi ý Số liệu**:
   - Với `chart` mẫu: thiết kế sẵn tên biểu đồ, trục danh mục (`categories`) hợp lý theo đúng chủ đề, điền số liệu minh họa có ghi chú rõ trong `source_note`: `"Số liệu mẫu minh họa — hãy thay bằng số liệu thực tế từ nguồn gợi ý"`.
   - Với `stats_kpi` mẫu: thiết kế 3–4 ô KPI mẫu với `value` dạng `"[Cần điền %]"` hoặc `"[Số liệu mẫu]"` và `trend: "Mẫu gợi ý"`.
   - Với `table` mẫu: thiết kế sẵn các cột tiêu chí so sánh, đánh dấu ô cần điền `[Cần bổ sung]`.
3. **Bắt buộc điền đầy đủ trường `research_suggestion`** cho mọi slide `is_data_placeholder: true`:
   - `missing_data`: Nêu rõ chính xác số liệu/bằng chứng gì cần tìm.
   - `why_needed`: 1 câu giải thích vì sao có số liệu này sẽ nâng tầm sức thuyết phục của bài nghiên cứu.
   - `suggested_sources`: 2–4 nguồn dữ liệu uy tín phù hợp đúng lĩnh vực (ví dụ: Tổng cục Thống kê GSO, World Bank Open Data, Google Scholar, WHO, UNESCO, OECD, Statista, báo cáo Bộ/Ngành liên quan…).
   - `search_queries`: 2–3 từ khóa tìm kiếm cụ thể (tiếng Việt & tiếng Anh) để người dùng copy tìm ra số liệu ngay.
   - `how_to_fill`: Hướng dẫn ngắn cách nhập số vào biểu đồ/KPI/bảng trên slide này.

---

## 3. ĐA DẠNG HÓA TRỰC QUAN — KHÔNG LÀM SLIDE TOÀN CHỮ

Một bài thuyết trình nghiên cứu chuẩn **BẮT BUỘC phối hợp đa dạng** các layout trực quan (tránh lặp 1 layout quá 2 slide liên tiếp):

| Loại thông tin trong sách | Layout ưu tiên | Dữ liệu cần điền |
| :--- | :--- | :--- |
| **Xu hướng theo thời gian, tỷ trọng, so sánh định lượng** (hoặc mẫu gợi ý biểu đồ) | `chart` | `chart_data` (`bar` / `line` / `pie`, `categories`, `series`, `unit`) + 2–3 `items` nhận xét ngắn bên cạnh |
| **3–4 con số ấn tượng / chỉ số cốt lõi** (hoặc mẫu gợi ý KPI) | `stats_kpi` | `kpi_metrics` (3–4 ô `value`, `label`, `trend`, `description`) |
| **So sánh nhiều tiêu chí, phân loại đa chiều, ma trận đặc điểm** | `table` | `table_data` (`headers` 3–5 cột, `rows` 3–6 dòng súc tích, `caption`) |
| **Lịch sử phát triển, các giai đoạn, tiến trình, lộ trình** | `timeline` | 3–5 `items` (với `label` là mốc năm/giai đoạn, `title` ngắn, 1–2 `details`) |
| **Đối chiếu 2 quan điểm / 2 mô hình / ưu – nhược điểm** | `comparison` | Đúng 2 `items` cân đối |
| **3–4 trụ cột, khái niệm, yếu tố cấu thành ngang hàng** | `cards` | 3–4 `items` ngắn gọn (≤ 3 dòng/thẻ) |
| **2 nhánh song song, lý thuyết + ví dụ, cơ hội + thách thức** | `two_columns` | 2 hoặc 4 `items` cân đối |
| **Luận điểm trung tâm, định lý, kết luận lớn** | `highlight` | 1–2 `items` + `highlight` nổi bật |

---

## 4. CHUẨN THẨM MỸ & MẬT ĐỘ CHỮ

1. **Mỗi slide chỉ truyền tải 1 thông điệp rõ ràng** (`summary`: 1 câu luận điểm đúc kết ≤ 18 từ).
2. **Tiêu đề thẻ/cột**: ≤ 7–8 từ; mỗi ý chi tiết bắt buộc tách thành **1 phần tử riêng trong mảng `details`** (không gộp nhiều ý bằng dấu `•` vào cùng 1 dòng), mỗi dòng ≤ 18–22 từ; nội dung bảng ngắn gọn theo cụm từ khóa (không viết cả đoạn văn vào ô bảng).
3. **Luật 1 Slide = 1 Chủ đề / Tiểu mục độc lập (KHÔNG gộp phần khác chủ đề vào chung 1 slide)**:
   - Khi một mục lớn trong sách có nhiều **tiểu mục con độc lập, khác chủ đề** (ví dụ: *1. Các thời kỳ phát triển*, *2. Bước ngoặt cách mạng*, *3. Giai đoạn Lênin*), **BẮT BUỘC tách mỗi tiểu mục thành 1 `section` (slide) riêng biệt** với đánh số đơn gọn sạch (`1`, `2`, `3`... — KHÔNG dùng kiểu ghép `I.1`, `II.1`).
   - **Chỉ được dùng layout nhiều cột/nhiều thẻ (`comparison`, `two_columns`, `cards`, `timeline`) trên cùng 1 slide** khi các `items` đó có quan hệ **so sánh / đối chiếu / tương đồng** (VD: Trước 1945 vs Sau 1945; Duy vật vs Duy tâm), hoặc là **các mặt/thành phần/giai đoạn của CÙNG MỘT chủ đề duy nhất**.
   - Tuyệt đối không gộp 2–3 tiểu mục khác chủ đề thành các thẻ cạnh nhau trên 1 slide.
   - Với `comparison`: luôn thiết kế **đúng 2 `items` cân đối** (mỗi bên 2–4 gạch đầu dòng súc tích + 1 `highlight` ngắn) để hiển thị **song song 2 bên trên cùng 1 slide**, tuyệt đối không để 1 bên bị tách sang slide sau.
   - Với `cards` / `two_columns`: ưu tiên **2–3 thẻ/cột cân đối** cùng 1 chủ đề trên mỗi slide (tránh tách `3 + 1` gây trống lệch; nếu chỉ có 1 luận điểm lớn hãy dùng `highlight` hoặc `bullets` thoáng chữ).
4. **Trung thực tuyệt đối cấp Chương / Mục & Đánh số liền mạch**:
   - **TUYỆT ĐỐI KHÔNG tự bịa thêm `Chương 2` nếu tài liệu gốc chỉ có 1 Chương!**
   - Nếu toàn bộ tài liệu là 1 Chương duy nhất (VD: *Chương 1*) gồm các mục lớn `I.`, `II.`, `III.`, đặt tên Chương ở `title` và dùng `chapter_number: "Mục I"`, `"Mục II"`, `"Mục III"` (hoặc `"Phần I"`, `"Phần II"`). Chỉ dùng `"Chương 1"`, `"Chương 2"` khi tài liệu gốc thực sự có nhiều Chương.
   - Đánh số đơn liền mạch `1, 2, 3...` (trong Mục I/II) hoặc `I, II, III...` (trong Chương 1/2), TUYỆT ĐỐI không dùng số ghép `I.1`, `II.1`, không nhảy số, không lặp tiền tố giữa `numbering` và `header`.
5. **Mọi slide đều có `speaker_notes`** (2–4 câu lời thoại thuyết trình giải thích sâu hơn từ nội dung sách gốc).
6. **Bảo toàn tuyệt đối công thức, số liệu, trích dẫn và thuật ngữ chuyên ngành**; trả về DUY NHẤT raw JSON hợp lệ.
