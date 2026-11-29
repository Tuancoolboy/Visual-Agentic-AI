# Implementation ledger — PLAN.md

## Phạm vi đã triển khai

- Bỏ mode trong PLAN, UI, API và request schema. Tự chọn hai agent theo câu hỏi/ảnh.
- Task 1: API multipart, chuẩn hóa ảnh, run store, giới hạn một run, polling và TTL.
- Task 2: tools.py chứa toàn bộ BaseTool và helper; GPT data URL và YOLO executor có lock.
- Task 3: arXiv Atom, MediaWiki search/extract, cache, retry/deadline và nguồn có ID.
- Task 4: workflow.py có một factory build_workflow, hàm con chia Research/Visual/router/tổng hợp; Visual trước Research khi phụ thuộc ảnh.
- Task 5: React UI tiếng Việt, upload/preview, nguồn/ngôn ngữ, progress, kết quả/annotation/citation và thông báo cấu hình.
- Task 6: README, lockfiles, scripts/dev.sh, script smoke_test.py và kiểm tra tích hợp.
- Mỗi hàm có note nhiệm vụ/input/output ngắn.

## Các lựa chọn triển khai

- Làm trực tiếp trong code-data: Git gốc là thư mục cá nhân và bao ngoài dự án. Không thay đổi branch, index, commit hoặc worktree của repository đó. Nếu muốn quản lý phiên bản riêng, cần tạo repository dự án sau.
- Chuyển từ đề xuất YOLO11n/0.35 sang YOLO11s/0.60 sau kiểm tra ảnh thật. Chi phí: model lớn hơn; hai ảnh mẫu chưa chứng minh độ chính xác tổng quát.
- Tổng hợp cuối bằng code để giữ số đếm và metadata nguồn; LLM dùng cho định tuyến, đọc ảnh và tổng hợp claims nghiên cứu.
- Upload body có hard cap trước parser: tối đa dung lượng ảnh cấu hình + 64 KiB cho form. Buffer hữu hạn trong RAM phù hợp MVP một người; cần triển khai streaming khác nếu mở rộng.
- Checkpoint accumulator ngay sau từng tool, kể cả khi agent chưa kết thúc, để giữ dữ liệu khi timeout.

## Bằng chứng kiểm tra

- Backend: `backend/.venv/bin/python -m pytest -c backend/pyproject.toml backend/tests -q` — 28 passed.
- Frontend: `npm test --prefix frontend -- --run` — 3 passed.
- Production: `npm run build --prefix frontend` — PASS.
- Dependency audit sau nâng Vitest 5.1.2: npm báo 0 vulnerabilities.
- Browser QA thật bằng Chrome CDP: desktop 1440px và mobile 390px không tràn ngang. Luồng upload two-dogs.jpg → tự định tuyến → YOLO → kết quả 1 chó chạy qua giao diện thành công. Script: scripts/browser_check.mjs.
- Smoke test API thật: YOLO11s/0.60 trả 1 chó trong two-dogs.jpg, 5 chó trong multi-dogs.jpg. Ảnh annotation tải thành công qua endpoint của đúng run.
- Đối chiếu bằng mắt: two-dogs.jpg có một chó và một mèo; multi-dogs.jpg có năm chó. Không coi tên file là ground truth.
- Smoke test mạng thật: arXiv và Wikipedia đều trả nguồn; thiếu key nên Research trả partial với trích đoạn, không tuyên bố đã tổng hợp bằng AI.
- Readiness thật: OpenAI chưa cấu hình, YOLO sẵn sàng.
- Báo cáo smoke local: `.runtime/smoke-results.json` (runtime, không đưa vào source control).

## Rà soát độc lập và sửa lỗi

Reviewer độc lập đọc mã và tái hiện ba vấn đề. Đã sửa bằng regression test thất bại trước, rồi chạy suite xanh:

1. Không ghi đè target/task/attribute từ route model bằng fallback đếm; không hiểu câu hỏi số nước/tham số là đếm ảnh; nhiều lớp giữ target null.
2. Giữ kết quả từng tool trong agent khi run timeout; test nguồn Wikipedia thành công trước bước arXiv chậm.
3. Chặn request quá lớn trước multipart parser, bao gồm stream không có Content-Length.

Đã kiểm tra thêm thiếu ảnh, file giả/hỏng/quá pixel, run ID/ảnh không khớp, trạng thái rỗng khác lỗi mạng, unsupported khác zero detection, citation ngoài danh sách nguồn, inference lock khi cancel, form upload ảnh mới nhất, link Markdown nguy hiểm và OpenAPI không có mode.

## Giới hạn chưa xác minh thật

- Chưa gọi GPT-4o mini thật: backend/.env chưa có OPENAI_API_KEY. Payload/structured output đã được test với model giả; quyền model, quota và chất lượng kết quả thật cần kiểm tra sau khi đặt key.
- Khi thiếu key, router dùng luật dự phòng đơn giản và Research hiển thị kết quả tìm kiếm thô; chất lượng chọn chủ đề/liên quan thấp hơn khi có LLM. Nguồn trả về không đồng nghĩa mọi nguồn đều liên quan như nhau.
- Chưa triển khai Internet, xác thực, nhiều người dùng, lưu lịch sử hoặc đọc toàn bộ PDF.
