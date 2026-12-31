---
description: Quy trình kỹ thuật tự động 5 bước cho AI Agent lập trình chuyên nghiệp trên dự án DocumentScanning (Discover -> Plan -> Implement -> Verify -> Report).
---

# Quy Trình Lập Trình Tự Động Chuẩn AI Agent (Engineering Workflow)

Khi thực hiện bất kỳ yêu cầu sửa lỗi, thêm tính năng hay tái cấu trúc code nào trong dự án này, luôn tuân thủ chuẩn 5 giai đoạn sau:

## 1. Discover (Khám phá có bằng chứng — không đoán mò)
- Luôn đọc trực tiếp các file liên quan trước khi đề xuất hoặc sửa code.
- Kiểm tra **Ma trận đồng bộ đa tầng** trong `AGENTS.md`: bất kỳ thay đổi nào về schema, layout, style, animation hoặc rule đều phải rà đủ cả Backend (`backend/`), Frontend (`frontend/src/`), MCP (`backend/mcp_server.py`) và Tests (`backend/tests/`).
- Không bao giờ đọc/in/ghi đè các file bí mật (`.env`, `mcp_config.json`, khóa riêng tư).

## 2. Plan (Kế hoạch tối giản, rõ tiêu chí hoàn thành)
- Với tác vụ chạm `>= 3` file hoặc thay đổi kiến trúc/UI lớn, xác định rõ danh sách file sẽ sửa, tác động đồng bộ FE ↔ BE và tiêu chí kiểm thử trước khi viết code.
- Ưu tiên thay đổi tập trung, sạch sẽ, không sửa ngoài phạm vi yêu cầu và không tạo code thừa hoặc file rác trong thư mục gốc.

## 3. Implement (Triển khai chuẩn hợp đồng & đồng bộ)
- **Backend Python**:
  - Giữ kiểu dữ liệu chặt với Pydantic v2 (`backend/models/schemas.py`).
  - Mọi sinh XML OOXML (`.pptx` / `.docx`) phải tuân thủ chuẩn ECMA-376 (đúng thứ tự thẻ con, ID duy nhất, không nhét `graphicFrame` vào `grpSp`).
  - Luôn dùng `backend\.venv\Scripts\python.exe` khi chạy lệnh Python.
- **Frontend TypeScript / React**:
  - Không để lỗi `tsc --noEmit` hoặc cảnh báo unused imports/variables.
  - Mọi hiệu ứng CSS mới phải tách lớp định vị (`transform: translate(...)`) khỏi lớp gắn class `.anim-*`.
- **An toàn Shell Windows**:
  - Trên Windows PowerShell 5.1, nối lệnh bằng `;` thay vì `&&`/`||`.
  - Khi chạy server local (`uvicorn`, `vite`) để người dùng mở trên trình duyệt Windows, chạy với chế độ ngoài sandbox (`BypassSandbox: true`, `IsDaemon: true`).

## 4. Verify (Cổng kiểm chứng bắt buộc & Tự sửa tối đa 3 vòng — Bounded 3-Loop Self-Healing)
- Sau mọi thay đổi code, BẮT BUỘC chạy cổng kiểm chứng thống nhất:
  `backend\.venv\Scripts\python.exe scripts\verify_all.py`
  (hoặc `--quick` trong vòng lặp sửa nhanh, và chạy bản đầy đủ trước khi bàn giao).
- **Cơ chế tự sửa giới hạn 3 vòng (Bounded 3-Loop)**:
  - Xanh ngay lần đầu → dừng ngay (không chạy lặp dư thừa).
  - Nếu fail → phân tích lỗi gốc, sửa triệt để và chạy lại `verify_all.py`, tối đa **3 vòng tự sửa** (`stop_verify_gate.py` tự động ngắt cầu chì sau vòng 3 để tránh lặp vô hạn hoặc đốt token).
  - Nếu sau vòng 3 vẫn đỏ → dừng lại, báo rõ nguyên nhân gốc và đề xuất hướng xử lý cho người dùng.
- Mọi lỗi mới sửa hoặc tính năng xuất file mới phải kèm test tự động trong `backend/tests/test_conversion_pipeline.py` để chống hồi quy (regression).
- Nếu thay đổi ảnh hưởng hiển thị trực quan (slide layout, biểu đồ PNG, DOCX), kiểm tra trực quan hoặc test hình học/OOXML thực tế trước khi kết luận.
- Không bao giờ báo "đã xong" khi bất kỳ bước nào trong `verify_all.py` đang fail.

## 5. Report (Báo cáo gọn, trung thực, dẫn link rõ ràng)
- Trình bày ngắn gọn những gì đã sửa, kết quả test/build thực tế đã chạy và dẫn clickable markdown links (`file:///...`) tới các file chính liên quan.
- Nêu rõ nếu còn rủi ro, giới hạn môi trường hoặc bước người dùng cần thao tác thêm (VD: F5 trình duyệt).
