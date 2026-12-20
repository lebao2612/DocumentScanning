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

1. **Cấp 1 — Đơn vị lớn (`chapters`)**:
   - Tự động nhận diện cấp cao nhất có trong tài liệu: `Chương`, `Phần`, `Bài`, `Chủ đề`, `Chuyên đề`, `Unit`, `Module`…
   - Giữ đúng nhãn gốc của tài liệu (ví dụ tài liệu ghi `Bài 1`, `Bài 2` thì dùng `Bài 1`, `Bài 2`; ghi `Chương 2`, `Chương 3` thì giữ `Chương 2`, `Chương 3`).
   - Nếu tài liệu là ghi chú tự do không có tên Chương/Bài, gom thành 1 phần duy nhất (hoặc chia theo các cụm chủ đề lớn tự nhiên) với `chapter_number` phù hợp.
2. **Cấp 2 — Mục lớn (`sections`) — ĐÁNH SỐ LIỀN MẠCH**:
   - Đánh số liền mạch trong mỗi Chương/Bài bằng hệ số thống nhất (`I, II, III, IV...` hoặc `1, 2, 3...` tùy hệ đánh số chủ đạo của tài liệu).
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
   - **Mỗi gạch đầu dòng (`details[i]`)**: lý tưởng **≤ 20–24 từ**; câu quá dài nên tách ý.
   - **Điểm nhấn (`highlight`)**: gọn trong **≤ 22 từ** để hiển thị trọn vẹn trong hộp nhấn mà không bị quá cao.
3. **Luật CHỦ ĐỘNG TÁCH SLIDE khi nội dung dày**:
   - **Nguyên tắc vàng**: Luôn ưu tiên **chữ to, thoáng, dễ đọc**; thà tách thành 2 slide liên tiếp còn hơn nhồi hết vào 1 slide bí bách.
   - `cards`: chỉ xếp **4 thẻ (2×2)** khi mỗi thẻ thật gọn (≤ 3 gạch đầu dòng ngắn); nếu thẻ dày hoặc có hộp `highlight` dài thì chỉ đặt **2–3 thẻ/slide**, phần còn lại sang slide tiếp theo.
   - `two_columns` / `comparison`: tổng lượng chữ trên 1 slide không quá ~10–12 dòng và 2 cột cân đối nhau; nếu dài hơn thì tách thành 2 slide liên tiếp.
   - `numbered_steps`: tối đa **5–6 bước/slide** nếu mỗi bước ngắn (1–2 dòng), hoặc **3–4 bước/slide** nếu mỗi bước có mô tả chi tiết.
   - `bullets`: tối đa **9–10 dòng chi tiết/slide** (≤ 4 ý lớn).
   - Nếu một mục có **> 5 ý chính**, **> 10–12 dòng chi tiết**, hoặc **1 ý đơn lẻ có > 5 gạch đầu dòng dài**, chủ động tách thành các mục/slide liên tiếp có tiêu đề rõ ràng.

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
