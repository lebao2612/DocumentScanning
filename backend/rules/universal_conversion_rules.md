# BỘ QUY TẮC TỔNG QUÁT CHUYỂN ĐỔI TÀI LIỆU → WORD (.DOCX) & POWERPOINT (.PPTX)

Bộ quy tắc chuẩn này định nghĩa kiến trúc chuyển đổi **tổng quát, đa lĩnh vực, đa định dạng đầu vào** cho toàn bộ hệ thống **SlideScan AI Studio (DocumentScanning)**: từ mọi nguồn tài liệu (ảnh viết tay, ảnh trang sách, PDF chữ, PDF scan/hỗn hợp, Word `.docx`, văn bản `.txt`/`.md`) sang mô hình dữ liệu chuẩn (`LessonPlan` AST), sau đó xuất đồng bộ sang **PowerPoint (`.pptx`) tương tác hoàn toàn** hoặc **Word (`.docx`) chuẩn xuất bản**.

---

## PHẦN 1. QUY TẮC CHUẨN HÓA ĐẦU VÀO (UNIVERSAL INPUT EXTRACTION)

1. **Thứ tự đọc thị giác chuẩn (Visual Reading Order)**:
   - PDF chữ bắt buộc sắp xếp khối văn bản theo tọa độ hình học `(y0, x0)` từ trên xuống dưới, trái sang phải — không phụ thuộc thứ tự vẽ stream nội bộ của file PDF.
   - PDF scan / trang ít chữ (`< 80` ký tự sạch) tự động render sang ảnh RGB sắc nét gửi Vision AI.
   - File `.docx` đọc xen kẽ đoạn văn (giữ nguyên cấp Heading 1/2/3, bullet) và bảng theo đúng thứ tự DOM, tự loại bỏ trùng lặp ô gộp (`merged cells`).
2. **Lọc nhiễu tài liệu tự động (Boilerplate & Noise Filtering)**:
   - Tự loại bỏ dòng dấu rời do lỗi font/vector PDF (`` ` ``, `^`, `,,`, `.`), watermark tải về (`Studocu is not sponsored...`, `Downloaded by ...`, `lOMoARcPSD|...`) và dòng trắng thừa.
3. **Bảo toàn tuyệt đối kiến thức chuyên môn**:
   - Không bịa kiến thức, số liệu, công thức, trích dẫn hay tên Chương không có trong nguồn.
   - Bảo toàn nguyên vẹn ký hiệu khoa học (`n²`, `H2O`, `Δ`, `f(x)`, `→`, `↔`), đơn vị đo, mốc lịch sử, thuật ngữ chuyên ngành và mã nguồn.

---

## PHẦN 2. QUY TẮC CẤU TRÚC & PHÂN CẤP DỮ LIỆU CHUẨN (CANONICAL AST)

1. **Trung thực cấp Chương / Mục (Strict Chapter Faithfulness)**:
   - Tài liệu có nhiều Chương thật (`Chương 1`, `Chương 2`...) → giữ đúng `chapter_number: "Chương 1"`, `"Chương 2"`.
   - Tài liệu chỉ thuộc **1 Chương duy nhất** (VD: tiêu đề là *Chương 1: ...*, bên trong chia `I.`, `II.`, `III.`) → đặt tên Chương ở `title`, dùng `chapter_number: "Mục I"`, `"Mục II"`, `"Mục III"` (hoặc `"Phần I"`, `"Phần II"`). Tuyệt đối không tự bịa `"Chương 2"`.
2. **Đánh số đơn liền mạch, không lặp tiền tố**:
   - Lược bỏ tiền tố La Mã ghép thừa (`I.1` → `1`, `II.3` → `3`) trong `section.numbering`.
   - Lược bỏ số thứ tự trùng lặp ở đầu `section.header` (nếu `numbering = "I"` và `header = "I. Khái niệm"` → chuẩn hóa `header = "Khái niệm"`).
3. **Luật 1 Ý = 1 Dòng Độc Lập (Strict Vertical Bullets)**:
   - Mỗi ý trong `item.details` là **1 phần tử mảng riêng**, hiển thị trên 1 dòng riêng với dấu chấm tròn `•`.
   - Tự động tách các chuỗi bị gộp nhiều ý bằng ` • ` hoặc ` | ` thành từng phần tử `details` riêng biệt.
4. **Chuẩn hóa dữ liệu bảng & biểu đồ**:
   - `table_data`: mọi hàng đều khớp chính xác số cột của `headers`, loại bỏ hàng rỗng hoàn toàn.
   - `chart_data`: mọi `series[i].values` khớp chính xác độ dài `categories`, ép kiểu số an toàn.
   - Slide mẫu gợi ý số liệu (`is_data_placeholder: true`): luôn gắn `research_suggestion` với nguồn uy tín và từ khóa tìm kiếm, không giả mạo số liệu mẫu thành số thật.

---

## PHẦN 3. QUY TẮC CHUYỂN ĐỔI SANG POWERPOINT (.PPTX) CHUẨN & TƯƠNG TÁC 100%

### 3.1. Hệ lưới & Cỡ chữ chuẩn 16:9 (`13.333" × 7.5"` = `960pt × 540pt`)
- **Lề an toàn (Safe Margins)**: Trái/Phải `0.65"`, Trên `0.30"`, Đáy vùng nội dung `6.82"` (trên vùng chân trang `7.00"` và thanh tiến độ `7.42"`).
- **Đồng bộ tỷ lệ Web ↔ PPTX**: `1pt = 0.1042cqw` (`container-type: inline-size`).
- **Sàn cỡ chữ đọc xa**: Nội dung `≥ 14pt`, tiêu đề thẻ `≥ 16.5pt`, tiêu đề slide `24–28pt`, tiêu đề bìa `38–46pt`.
- **Khóa trục ngang tuyệt đối (0px lệch)**:
  - Trên Web: CSS Grid `subgrid` đồng bộ Header, đường kẻ ngang, Body và hộp `★ Trọng tâm`.
  - Trên PPTX: `_estimate_header_height()` tính chiều cao tiêu đề đồng nhất cả hàng; Body căn trên (`MSO_ANCHOR.TOP`).

### 3.2. Ma trận chọn Layout & Phân trang không mất dữ liệu (Zero Silent Truncation)
| Dạng nội dung | Layout | Quy tắc phân trang tự động |
| :--- | :--- | :--- |
| Biểu đồ định lượng | `chart` | Biểu đồ native bên trái (~61.5%) + Nhận định bên phải (~38.5%) |
| Ma trận so sánh nhiều tiêu chí | `table` | Tối đa 7 hàng/slide; nếu `> 7` hàng tự tách `(1/2)`, `(2/2)` **giữ nguyên hàng tiêu đề** |
| 2–6 con số nổi bật | `stats_kpi` | Tối đa 4 thẻ/slide; nếu `> 4` thẻ tự tách cân đối (`[3, 2]`, `[3, 3]`) |
| Đối chiếu 2 vế A vs B | `comparison` | Đúng 2 cột song song; nếu còn 1 mục tự mở rộng 100% full-width hero |
| 2–4 khái niệm ngang hàng | `cards` | 1 hàng 2–3 thẻ (hoặc 2×2 khi gọn); chống thẻ lẻ `[3, 1]` → `[2, 2]` |
| Quy trình / giai đoạn | `numbered_steps` | 2–3 bước dạng thanh tiến trình ngang `01 → 02 → 03`; 4–6 bước lưới đều |
| Tiến trình lịch sử | `timeline` | 4–5 mốc dùng **Zig-Zag Trục Trung Tâm** (nút tròn tối giản trên trục, nhãn `GĐ` căn giữa đầu mỗi thẻ); 1–3 mốc dùng hàng ngang cân chiều cao; `> 5` mốc tự tách trang |
| 2 nhánh song song | `two_columns` | Cân đối 2 cột chung 1 cỡ chữ; 1 mục tự mở rộng 100% |
| Luận điểm / công thức vàng | `highlight` | Banner `★ TRỌNG TÂM` + 1–2 thẻ con có Header + đường kẻ đồng bộ |
| Dàn ý phân cấp | `bullets` | Khung toàn chiều rộng, tự tách khi vượt ngưỡng dòng |
| Mục lục (`toc`) | `toc` | Tối đa 6 chương/slide; nếu `> 6` chương tự tách `Mục Lục (1/2)`, `(2/2)` |

### 3.3. Chuẩn Tương tác, Kéo-Thả & Thiết kế cho MỌI Component PPT
1. **Mọi thành phần trên Web Studio đều tương tác được**:
   - MỌI khối gốc trên slide (Trang bìa, Mục lục, Chuyển chương, Nhãn/Tiêu đề/Tóm tắt, từng Thẻ `cards`, từng Bước `numbered_steps`, từng Cột `comparison`/`two_columns`, từng Mốc `timeline`, từng Thẻ `stats_kpi`, khung `chart` & bảng nhận định, khung `table` & chú thích, banner & thẻ `highlight`, khung `bullets`, thanh gợi ý số liệu) và MỌI đối tượng chèn tự do (`text`, `image`, `rect`, `circle`, `arrow`, `callout`, `line`, `badge`) đều hỗ trợ:
     - **Kéo-thả tự do** với đường căn lề thông minh (Smart Snap Guides: tâm dọc/ngang, lề an toàn).
     - **Thay đổi kích thước (Resize)** trực tiếp bằng tay nắm trên canvas.
     - **Chọn & chỉnh thiết kế chi tiết** trong Inspector (tọa độ, kích thước, màu nền/viền/nhấn/chữ, tỷ lệ chữ, thứ tự lớp Z-order, khóa/mở khóa, đặt lại vị trí gốc, ẩn/xóa).
     - **Di chuyển tinh chỉnh bằng phím mũi tên** khi đang chọn đối tượng.
2. **Đồng bộ 1:1 ra file `.pptx` & Tương tác Native trong Microsoft PowerPoint**:
   - **Nền slide thật (`<p:bg>`)**: không bao giờ chèn nền thành hình ảnh foreground gây click nhầm.
   - **Nhóm đối tượng Native (`<p:grpSp>`)**: mọi thẻ/khối tổng hợp (Card, KPI, Step, Comparison, Column, Timeline, TOC card, Highlight card) được gom thành 1 PowerPoint Group hợp lệ có tên rõ ràng trong Selection Pane → mở trên PowerPoint kéo **1 lần đi trọn cả khối**, đồng thời nhấp đúp sửa trực tiếp từng dòng chữ bên trong hoặc Ungroup tự do.
   - **Biểu đồ & Bảng Native (`<p:graphicFrame>`)**: giữ nguyên dạng Chart/Table gốc của PowerPoint (không biến thành ảnh phẳng, không nhét sai quy cách vào `grpSp`) để chỉnh số liệu Excel & sửa từng ô trực tiếp.
   - **Tương phản tự động (WCAG Auto-Contrast)**: tự điều chỉnh màu chữ sáng/tối khi người dùng đổi màu nền đơn sắc trên mọi loại slide (Bìa, Mục lục, Chương, Nội dung, Kết thúc).
   - **Hệ 4 Phong cách Thiết kế (`design_style`) & Thẩm mỹ hiện đại**: hỗ trợ chuyển đổi 1:1 giữa `modern_bento` (Bento bóng đổ `<a:outerShdw>`, thanh nhấn viên thuốc inset), `editorial_minimal` (Keynote tối giản không hộp), `bold_swiss` (hình khối góc vuông đậm), `classic_card` (thẻ học thuật sạch); cấm dùng viền dày `border-top` trực tiếp lên góc bo tròn gây cong móc, tách lớp định vị khỏi CSS animation `transform`.
   - **Hiệu ứng OOXML chuẩn ECMA-376 bám luồng đọc**: hỗ trợ 10 transition (`cover_slide`, `reveal`, `dissolve`, `strips`, `fade`, `push`, `wipe`, `zoom`, `split`, `none`) và 9 animation (`stagger_slide`, `cascade_axis` vẽ trục `wipe(right)` trước rồi nở mốc, `pop_spring`, `blur_reveal`, `fly_in`, `fade_in`, `wipe_in`, `zoom_in`, `none`) đúng thứ tự `p:cSld → p:clrMapOvr → p:transition → p:timing → p:extLst`, không gây cảnh báo sửa lỗi file khi mở trên PowerPoint.

---

## PHẦN 4. QUY TẮC CHUYỂN ĐỔI SANG WORD (.DOCX) CHUẨN XUẤT BẢN

Xem chi tiết đầy đủ tại [`backend/rules/docx_generation_rules.md`](docx_generation_rules.md). Tóm lược các nguyên tắc cốt lõi:
1. **Khổ trang chuẩn A4** (hỗ trợ tùy chọn Letter), lề in ấn cân đối (`0.8"–0.9"`), có **Header chạy trang** (tên tài liệu, ẩn trang đầu) và **Footer đánh số trang tự động** (`Trang X / Y` bằng XML field `PAGE` / `NUMPAGES`).
2. **Đồng bộ Font & Màu sắc theo Theme**: áp dụng `style.font_family` thống nhất trên toàn bộ tài liệu (kể cả ký tự tiếng Việt `ascii`/`hAnsi`/`cs`/`eastAsia`), không cứng nhắc `Arial`.
3. **Cấu trúc Heading Native & Chống rớt tiêu đề**: dùng đúng `Heading 1` (Chương), `Heading 2` (Mục), `Heading 3` (Ý chính) để Word tự dựng **Navigation Pane** và mục lục động; bật `keep_with_next = True` trên mọi tiêu đề & chú thích bảng/biểu đồ để không bao giờ bị mồ côi cuối trang.
4. **Chuyển đổi trực quan theo đúng loại Layout**:
   - `chart` → nhúng **ảnh biểu đồ độ phân giải cao (PNG)** vẽ theo đúng bảng màu theme + bảng số liệu đối chiếu + ghi chú nguồn.
   - `table` → bảng Word chuẩn với **lặp dòng tiêu đề khi qua trang (`w:tblHeader`)**, **không xé ngang dòng (`w:cantSplit`)**, độ rộng cột tỷ lệ nội dung và tô xen kẽ dòng.
   - `comparison` → bảng đối chiếu 2 cột song song có thanh tiêu đề màu phân biệt rõ 2 vế.
   - `stats_kpi` → lưới KPI nhiều hàng (hỗ trợ không giới hạn số KPI, không cắt bỏ sau 4 thẻ).
   - `timeline` / `numbered_steps` → bảng tiến trình đánh số mốc rõ ràng.
   - `highlight` → khung `★ TRỌNG TÂM` có thanh nhấn bên trái.
   - `speaker_notes` & `research_suggestion` → hộp ghi chú chuyên biệt (bật/tắt linh hoạt theo tùy chọn xuất Word).
   - Ảnh minh họa người dùng tự chèn trong Studio → giữ lại dưới dạng hình minh họa có chú thích trong phần tương ứng.
