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
   - **Luật tự động tách trang chống bí chữ (Content-Aware Auto-Pagination)**:
     - Luôn giữ ngưỡng cỡ chữ dễ đọc tối thiểu (`body >= 14pt`, `title >= 16.5pt`); tuyệt đối không ép nhỏ chữ để cố nhét vào 1 slide.
     - `_chunk_items_for_layout()` (BE) và `chunkItems()` (FE) phải tính **trọng số dòng/ký tự thực tế** (không chỉ đếm số item): tự động tách sang slide `(1/2)`, `(2/2)` khi nội dung vượt ngưỡng thoáng của từng layout, và tự tách cả các `SubItem` đơn lẻ quá dày (> 5 gạch đầu dòng).
   - Trong slide Mục lục (`toc`), mỗi mục lớn của Chương (`I.`, `II.`, `III.`) luôn nằm trên **1 dòng riêng**, không gộp chung 1 dòng bằng dấu `•`.
   - Chuẩn hóa đánh số badge đồng nhất trong 1 slide (`01`, `02`, `03` hoặc `A`, `B`).

4. **Chuẩn OOXML PowerPoint & Điều khiển bàn phím**:
   - Giữ đúng thứ tự thẻ con trong `<p:sld>`: `p:cSld → p:clrMapOvr → p:transition → p:timing → p:extLst`.
   - Mọi `spid` trong `<p:timing>` phải khớp shape tồn tại trên slide và mọi `cTn id` phải duy nhất.
   - `SlidePreview.tsx` hỗ trợ phím `←` / `→` / `PageUp` / `PageDown` ngay ở chế độ xem trước thường (bỏ qua khi đang focus `input`/`textarea`/`select`).
