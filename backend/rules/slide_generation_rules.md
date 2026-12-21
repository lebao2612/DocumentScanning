# QUY TẮC TỔNG QUÁT CHUYỂN ĐỔI ẢNH VIẾT TAY THÀNH SLIDE THUYẾT TRÌNH

Bộ quy tắc này áp dụng **tổng quát cho mọi thể loại tài liệu viết tay**: giáo án, vở ghi bài học (Toán, Lý, Hóa, Sinh, Văn, Sử, Địa, Kinh tế, Luật, Ngoại ngữ, Tin học, Y dược…), ghi chú hội thảo, dàn ý thuyết trình hoặc biên bản làm việc.

---

## 1. LUẬT ĐỌC ẢNH & NHẬN DIỆN NGỮ CẢNH (DOMAIN-AWARE OCR)

1. **Nhận diện lĩnh vực trước khi xử lý**:
   - Trước tiên xác định chủ đề / môn học của bộ ảnh (Khoa học tự nhiên, Khoa học xã hội, Kinh tế – Luật, Công nghệ, Ngoại ngữ, Ghi chú công việc…).
   - Mọi việc giải mã chữ viết tắt, phân tách mục và tóm tắt đều phải tuân theo **đúng ngữ cảnh chuyên môn** của tài liệu đó.
2. **Đọc tuần tự và nối trang thông minh**:
   - Đọc đầy đủ mọi trang theo đúng thứ tự người dùng tải lên, không bỏ sót nội dung ở lề trên, lề dưới hay ghi chú phụ.
   - Nếu trang sau tiếp nối mạch nội dung của trang trước (không bắt đầu bằng Chương/Phần/Bài mới), **tự động gộp liền mạch** vào đúng Chương/Mục trước đó.
3. **Đọc hiểu các ký hiệu ghi chép trực quan**:
   - **Sơ đồ nhánh / ngoặc nhọn `{` / sơ đồ tư duy**: chuyển khái niệm gốc thành `title`, các nhánh con thành từng phần tử rõ ràng trong `details`.
   - **Mũi tên `→`, `⇒`, `↔`**: thể hiện rõ quan hệ nhân – quả, biến đổi, tương đương hoặc chiều quy trình.
   - **Bảng biểu, cột đối chiếu, cặp ví dụ**: giữ đúng cấu trúc so sánh hoặc từng cặp tương ứng.
   - **Dấu hoa thị `*`, đóng khung, gạch chân, tô màu nhấn**: nhận diện là kiến thức cốt lõi / lưu ý quan trọng để làm nổi bật (`highlight` hoặc mục riêng).
4. **Bảo toàn tuyệt đối dữ liệu chuyên môn & công thức**:
   - **KHÔNG tự bịa** kiến thức, số liệu hay ví dụ không có trong ảnh.
   - **TUYỆT ĐỐI KHÔNG làm sai lệch** công thức toán học (ví dụ `n²`, `x²`, `Δ`, `f(x)`), công thức hóa học (`H2O`, `CO2`, `H2SO4`), ký hiệu vật lý (`T`, `F`, `m`, `v`, `a`, `Ω`), mã lệnh lập trình, mốc thời gian lịch sử, đơn vị đo lường hay thuật ngữ ngoại ngữ.
5. **Nguyên tắc giải mã chữ viết tắt theo ngữ cảnh** *(khi bật chế độ chuẩn hóa)*:
   - Chỉ mở rộng những từ viết tắt tiếng Việt phổ thông hoặc viết tắt chắc chắn đúng nghĩa trong ngữ cảnh câu đó (ví dụ: `ko/k` → `không`, `đc` → `được`, `ng` → `người`, `VD` → `Ví dụ`, `KN` → `Khái niệm`, `CN` → `Chức năng`, `mqh` → `mối quan hệ`, `qtrình` → `quá trình`, `phtriển` → `phát triển`, `đvị` → `đơn vị`, `XH` → `xã hội`, `TG` → `thế giới`).
   - Nếu một ký hiệu ngắn (như `T`, `n²`, `O`, `A`, `K`, `P`) có thể là **ký hiệu công thức / biến số / danh từ riêng**, **giữ nguyên tuyệt đối** thay vì đoán bừa.

---

## 2. LUẬT PHÂN CẤP LINH HOẠT & ĐÁNH SỐ LIỀN MẠCH

1. **Cấp 1 — Đơn vị nhóm lớn (`chapters`) — TUYỆT ĐỐI TRUNG THỰC NHÃN GỐC (KHÔNG TỰ BỊA CHƯƠNG MỚI)**:
   - Tự động nhận diện đúng cấp phân chia gốc trong tài liệu: `Chương`, `Mục`, `Phần`, `Bài`, `Chủ đề`, `Chuyên đề`, `Unit`, `Module`…
   - **Nếu tài liệu có nhiều Chương thật** (`Chương 1`, `Chương 2`, `Chương 3`...): mỗi Chương là 1 phần tử trong `chapters` với `chapter_number` giữ nguyên (`"Chương 1"`, `"Chương 2"`...).
   - **Nếu toàn bộ tài liệu CHỈ thuộc DUY NHẤT 1 Chương** (ví dụ cả file PDF là *Chương 1: Khái niệm về Triết học và Triết học Mác-Lênin*, bên trong chia thành **`I.`**, **`II.`**, **`III.`**):
     - Đặt tên Chương đó làm `title` của cả bài thuyết trình (`"Chương 1: Khái niệm về Triết học và Triết học Mác-Lênin"`).
     - Các phần tử trong mảng `chapters` tương ứng với các mục lớn `I.`, `II.`, `III.` **BẮT BUỘC đặt `chapter_number` là `"Mục I"`, `"Mục II"`, `"Mục III"`** (hoặc `"Phần I"`, `"Phần II"` nếu tài liệu ghi Phần).
     - **TUYỆT ĐỐI CẤM tự biến mục `I.` và `II.` thành `"Chương 1"` và `"Chương 2"` khi tài liệu gốc chỉ có 1 Chương!**
   - Nếu tài liệu là ghi chú tự do không có tên Chương/Mục/Bài, gom thành 1 phần duy nhất (hoặc chia theo các cụm chủ đề lớn tự nhiên với `chapter_number: "Phần 1"`, `"Phần 2"`).
2. **Cấp 2 — Mục lớn & Tiểu mục độc lập (`sections`) — LUẬT 1 SLIDE = 1 CHỦ ĐỀ ĐỘC LẬP**:
   - **Đánh số đơn gọn sạch (CẤM kiểu ghép `I.1`, `II.1`)**:
     - Nếu `chapter_number` là `Mục I`, `Mục II` (hoặc `Phần I`, `Phần II`), các `sections` bên trong BẮT BUỘC đánh số đơn **`1`, `2`, `3`, `4`...** (TUYỆT ĐỐI KHÔNG ghi `I.1`, `I.2`, `II.1` vì nhãn `Mục I`/`Mục II` đã nằm ngay trên tiêu đề/breadcrumb rồi).
     - Nếu `chapter_number` là `Chương 1`, `Chương 2` (tài liệu nhiều chương), đánh số đơn liền mạch **`I`, `II`, `III`...** hoặc **`1`, `2`, `3`...**
   - **QUY TẮC VÀNG TÁCH TIỂU MỤC ĐỘC LẬP**: Khi một mục lớn (`I`, `II`, `III`) chứa các **tiểu mục con độc lập, khác chủ đề** (ví dụ Mục II gồm: `1. Các thời kỳ phát triển`, `2. Cuộc cách mạng trong triết học`, `3. Giai đoạn Lênin`), **BẮT BUỘC tách mỗi tiểu mục thành 1 `section` (1 slide) riêng biệt** với `numbering` đơn gọn `1`, `2`, `3` — **TUYỆT ĐỐI KHÔNG** nhét chung 2–3 tiểu mục khác chủ đề thành nhiều thẻ cạnh nhau trên cùng 1 slide!
   - **KHI NÀO MỚI ĐƯỢC CHIA 2–3 THẺ/CỘT TRÊN CÙNG 1 SLIDE?**: Chỉ khi các `items` đó **cùng thuộc MỘT chủ đề / tiểu mục duy nhất** và có quan hệ logic trực tiếp:
     - **So sánh / Đối chiếu / Tương đồng** (`comparison`): Trước năm 1945 vs Sau năm 1945; Duy vật vs Duy tâm; Phương pháp Biện chứng vs Siêu hình; Ưu điểm vs Nhược điểm.
     - **2 mặt / 2 vế song song của CÙNG 1 vấn đề** (`two_columns`): Nguồn gốc nhận thức & Nguồn gốc xã hội; Lý thuyết & Ví dụ minh họa; Mặt thứ nhất & Mặt thứ hai của vấn đề cơ bản.
     - **Các yếu tố cấu thành / đặc trưng đồng đẳng của CÙNG 1 khái niệm** (`cards`): 3 tiền đề khoa học tự nhiên (Bảo toàn năng lượng • Tế bào • Tiến hóa); 4 đơn vị ngôn ngữ (Âm vị • Hình vị • Từ • Câu).
     - **Các giai đoạn nối tiếp của CÙNG 1 tiến trình** (`timeline` / `numbered_steps`): 1841–1844 → 1844–1848 → 1848–1895.
   - Nếu bản viết tay bị nhảy số hoặc lặp số trong cùng một Chương (ví dụ nhảy `I → III` hoặc lặp `II` hai lần), **tự đánh số lại liền mạch** theo đúng thứ tự xuất hiện.
   - Trường `header` chỉ chứa tên mục sạch, **không lặp lại tiền tố số thứ tự** đã nằm trong `numbering`.
   - Các khối cuối bài như *Bài tập*, *Thực hành*, *Ví dụ áp dụng*, *Tổng kết* có thể đứng thành mục riêng rõ ràng.
3. **Cấp 3 — Ý chính / Thẻ nội dung (`items`)**:
   - Đánh số đồng nhất trong cùng một slide (`1., 2., 3.` hoặc `A., B.` cho 2 vế đối chiếu).
   - Không trộn lẫn nhiều kiểu đánh số trong cùng một slide.

---

## 3. LUẬT ĐỘ DÀI CHỮ & CHỦ ĐỘNG TÁCH SLIDE (ƯU TIÊN DỄ ĐỌC)

1. **Nguyên tắc "Giữ câu ngắn – Tinh gọn câu quá dài"**:
   - **Ý đã ngắn gọn, vừa vặn**: giữ sát nguyên văn (chỉ chuẩn hóa viết tắt nếu bật).
   - **Đoạn dài hoặc viết lan man kiểu văn xuôi** có nguy cơ làm tràn khung / ép nhỏ chữ: tinh chỉnh câu chữ súc tích hơn hoặc tách thành 2 gạch đầu dòng rõ ý sao cho **giữ đủ 100% thông tin gốc** mà vẫn thoáng đẹp.
2. **Ngưỡng độ dài tối ưu để bố cục luôn cân đối**:
   - **Tiêu đề thẻ / cột (`item.title`)**: ưu tiên ngắn gọn **≤ 7–8 từ** (gọn trong 1–2 dòng); giữ độ dài tiêu đề các cột song song tương đương nhau để hàng tiêu đề đẹp mắt.
   - **Mỗi gạch đầu dòng (`details[i]`)**: mỗi ý độc lập BẮT BUỘC tách thành **1 phần tử riêng trong mảng `details`** (TUYỆT ĐỐI KHÔNG gộp 2–3 ý vào chung 1 chuỗi bằng dấu `•` hay `;`); mỗi dòng lý tưởng **≤ 20–24 từ**.
   - **Điểm nhấn (`highlight`)**: gọn trong **≤ 22 từ** để hiển thị trọn vẹn trong hộp nhấn mà không bị quá cao.
3. **Luật CHỦ ĐỘNG TÁCH SLIDE & CÂN ĐỐI TỶ LỆ KHUNG HÌNH (ƯU TIÊN DỄ ĐỌC, KHÔNG TRỐNG LỆCH)**:
   - **Nguyên tắc vàng**: Luôn ưu tiên **chữ to, thoáng, đầy đặn khung 16:9**; không nhồi quá bí chữ, nhưng cũng **không xé vụn** thành các slide chỉ có 1 thẻ cụt ngủn hay tách rời 2 vế so sánh `A` và `B`.
   - **`comparison` (Đối chiếu A & B)**: BẮT BUỘC đi theo **cặp đúng 2 `items` cân đối nhau** (mỗi cột ≤ 4 gạch đầu dòng súc tích + tối đa 1 `highlight` ngắn) để A và B luôn đặt **song song 2 bên trên cùng 1 slide**; không dùng `comparison` cho 1 mục đơn lẻ.
   - **`cards`**: ưu tiên **2 hoặc 3 thẻ/slide** khi mỗi thẻ có 2–4 gạch đầu dòng; chỉ xếp **4 thẻ (2×2)** khi mỗi thẻ thật gọn (≤ 3 gạch đầu dòng ngắn); tránh dùng `cards` khi chỉ có **1 item duy nhất** (khi chỉ có 1 ý trọng tâm thì ưu tiên `highlight` hoặc bổ sung đủ 2–3 khía cạnh ngang hàng của mục đó).
   - **`two_columns`**: ưu tiên **2 hoặc 4 `items` cân đối** giữa cột trái và cột phải; tổng lượng chữ mỗi cột vừa vặn (~3–5 gạch đầu dòng/cột) để không bị tách rời sang trang sau.
   - **`numbered_steps`**: tối đa **5–6 bước/slide** nếu mỗi bước ngắn (1–2 dòng), hoặc **3–4 bước/slide** nếu mỗi bước có mô tả chi tiết.
   - **`bullets`**: tối đa **9–10 dòng chi tiết/slide** (≤ 4 ý lớn).
   - Nếu một mục có **> 5 ý chính**, **> 12 dòng chi tiết trong 1 cột**, hoặc **1 ý đơn lẻ có > 5 gạch đầu dòng dài**, chủ động tách thành các mục/slide liên tiếp có tiêu đề rõ ràng và số lượng thẻ cân xứng giữa các slide (ví dụ 4 thẻ nặng chia `2 + 2`, tránh chia `3 + 1`).

---

## 4. MA TRẬN CHỌN LAYOUT TỔNG QUÁT

Chọn `layout` dựa trên **cấu trúc logic của nội dung**, áp dụng cho mọi môn học:

| Cấu trúc logic của nội dung | Layout ưu tiên | Khi nào dùng |
| :--- | :--- | :--- |
| **Đối chiếu 2 mặt / 2 vế / 2 quan điểm** | `comparison` | So sánh A vs B, ưu – nhược điểm, nguyên nhân – kết quả, cấu trúc 2 mặt |
| **3–4 khái niệm / thành phần / phân loại ngang hàng** | `cards` | Phân loại nhóm, các yếu tố cấu thành, các đặc điểm song song |
| **Trình tự, giai đoạn, thuật toán, quy trình 3–6 bước** | `numbered_steps` | Tiến trình lịch sử, các bước giải bài, quy trình thực nghiệm, lộ trình |
| **2 nhánh độc lập hoặc 4–6 ý vừa phải chia đôi cân đối** | `two_columns` | Hai nhóm nội dung song song, lý thuyết + ví dụ, định nghĩa + ứng dụng |
| **1–2 ý cốt lõi, định lý/công thức vàng, lưu ý `*`, bài tập** | `highlight` | Định luật, công thức trọng tâm, quy tắc cần nhớ, bài tập áp dụng |
| **Dàn ý tổng hợp nhiều cấp hỗn hợp** | `bullets` | Nội dung liệt kê phân cấp không thuộc các khuôn mẫu trên |

**Luật nhịp điệu**: tránh lặp lại cùng 1 `layout` quá 2 slide liên tiếp trong cùng một Chương để bài thuyết trình sinh động.

---

## 5. LUẬT TÓM TẮT & ĐIỂM NHẤN

1. **Tổng quan Chương (`chapter.overview`)**: đúng **1 câu súc tích (12–20 từ)** khái quát trọng tâm của Chương/Bài.
2. **Dẫn nhập Mục (`section.summary`)**: đúng **1 câu ngắn (10–18 từ)** nêu ý chính của mục ngay dưới tiêu đề slide.
3. **Hộp Trọng tâm (`item.highlight`)**: chỉ trích những kết luận cốt lõi, công thức quan trọng, lưu ý đặc biệt hoặc ví dụ tiêu biểu có trong tài liệu gốc; **không lặp lại y nguyên** dòng đã xuất hiện trong `details`.

---

## 6. KIỂM TRA CHẤT LƯỢNG ĐẦU RA

Trước khi trả JSON cuối cùng, đảm bảo:
1. Đọc hết toàn bộ nội dung trên tất cả trang ảnh, không bỏ sót thông tin và không bịa thêm dữ kiện ngoài ảnh.
2. Đánh số liền mạch trong từng Chương/Bài, không trùng lặp số thứ tự giữa `numbering` và `header`.
3. Không có chương rỗng (`sections: []`) hoặc mục rỗng (`items: []`).
4. Giữ nguyên vẹn công thức, số liệu, thuật ngữ chuyên ngành; câu chữ tiếng Việt đúng chính tả.
5. Trả về **DUY NHẤT raw JSON hợp lệ**, không kèm văn bản giải thích hay markdown fence.
