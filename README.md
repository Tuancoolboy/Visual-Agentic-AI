# Visual-Agentic-AI

Lens — Research & Visual Assistant

Website nhập câu hỏi kèm ảnh, tự chọn Research Agent và Visual Agent bằng LangGraph. Không có trường `mode`.

Phạm vi hỗ trợ: paper/tài liệu nghiên cứu và phân tích nội dung ảnh (mô tả,
đếm vật thể, tìm thông tin liên quan đến ảnh). Câu chào hoặc yêu cầu ngoài
phạm vi nhận thông báo hướng dẫn gửi câu hỏi phù hợp, không tự động tìm kiếm
Wikipedia/arXiv. Sau guardrails, LLM Router đọc câu hỏi cùng ảnh thực tế đã
được kiểm tra (nếu có) để quyết định mô tả, đếm bằng YOLO, nghiên cứu hoặc kết
hợp. Không dùng keyword matching để chọn tác vụ, thêm tác vụ đếm hoặc đoán
route dự phòng. Không rõ ý thì model chọn `clarify` để hỏi lại; chỉ yêu cầu
rõ ràng ngoài hai nhóm nhiệm vụ mới chọn `out_of_scope`.

- Research: tìm metadata/abstract arXiv và trích đoạn Wikipedia, tổng hợp có ID nguồn.
- Visual: đọc ảnh qua base64 → GPT-4o mini; câu hỏi đếm vật thể dùng YOLO local.
- Khi cần nghiên cứu khái niệm trong ảnh: Visual chạy trước rồi Research nhận ngữ cảnh.
- Một người dùng, một yêu cầu đang xử lý; dữ liệu và ảnh tạm được dọn sau 60 phút. Không có lịch sử hội thoại hoặc đăng nhập.

## Chạy local

Nếu dependencies đã được cài trong phiên triển khai này, từ thư mục dự án chỉ cần chạy `bash scripts/dev.sh` để mở cả backend và frontend; Ctrl+C sẽ dừng cả hai.

Cần Python 3.12, [uv](https://docs.astral.sh/uv/) và Node.js 22.12+ (Node 24 phù hợp).

**Backend** — từ thư mục dự án:

```sh
cd backend
uv sync --extra yolo --locked
cp .env.example .env
```

Nếu `.env` đã tồn tại, sửa file đó, không ghi đè. Thêm key riêng vào `OPENAI_API_KEY=`. Không đưa key lên frontend hay commit `.env`.

Tải weight YOLO11s chính thức (một lần; file không nằm trong mã nguồn):

```sh
mkdir -p models
curl -fL https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11s.pt -o models/yolo11s.pt
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Frontend** — mở terminal thứ hai từ thư mục dự án:

```sh
cd frontend
npm ci
npm run dev
```

Mở **http://127.0.0.1:5173**. Frontend proxy `/api` tới backend cổng 8000. Tài liệu API ở **http://127.0.0.1:8000/docs**. `GET /api/ready` báo riêng trạng thái cấu hình OpenAI và model YOLO; trạng thái key chỉ kiểm tra đã cấu hình, không xác minh quota/quyền truy cập.

`OPENAI_API_KEY` cần cho Router ở mọi yêu cầu, kể cả lời chào và yêu cầu chỉ đếm
bằng YOLO. `ROUTER_MODEL` phải hỗ trợ ảnh khi nhận upload. Nếu model thiếu key,
lỗi, từ chối hoặc trả quyết định không hợp lệ, run trả `ROUTER_UNAVAILABLE` và
`failed`, không chạy task agent và không giả thành thông báo ngoài phạm vi.
Một request đã được chấp nhận vẫn tính quota dù Router lỗi. Lời chào do model
phân loại có thêm một lần gọi model; ảnh được kiểm duyệt, gửi cho Router rồi
mới đến model mô tả hoặc YOLO. Kết quả phân loại ngữ nghĩa vẫn có thể sai;
cần đánh giá trên các cách diễn đạt và ảnh đại diện, không coi unit test dùng
model giả là đo độ chính xác của Router thật.

Không chạy nhiều backend workers vì run store nằm trong bộ nhớ. Khởi động lại backend làm mất run cũ và dọn ảnh của phiên trước. Bind localhost mặc định; cần thêm xác thực và HTTPS trước khi phục vụ người khác trên Internet.

## Sử dụng

1. Nhập câu hỏi tiếng Việt hoặc tiếng Anh.
2. Thêm tối đa một ảnh JPEG/PNG/WebP, tối đa 10 MiB và 20 megapixel nếu câu hỏi liên quan đến ảnh.
3. Chọn nguồn và ngôn ngữ trả lời, bấm **Gửi**.
4. Xem câu trả lời, số đếm/ảnh bounding box, nguồn và các giới hạn nếu có.

Chat và **Pipeline Agents** là hai màn hình độc lập trên thanh điều hướng (trên mobile, dùng nút Pipeline/Chat ở đầu trang). Pipeline mô tả tuyến GPT Router → Visual Agent hoặc Research Agent → kết quả, có ảnh ví dụ và logo các dịch vụ. Chuyển màn hình giữ nguyên bản nháp, ảnh đính kèm, kết quả và yêu cầu đang chạy của chat.

Trong màn hình Pipeline, nhấn từng node hoặc nút bước để xem mô tả; tải SVG để nhập vào Figma hoặc PNG 2480 × 1100 để chia sẻ. File có sẵn tại `frontend/public/assets/pipeline/agents-pipeline.svg` và `agents-pipeline.png`. SVG nhúng toàn bộ hình ảnh, không cần tải ảnh bên ngoài. Nguồn logo nằm trong `frontend/public/assets/pipeline/SOURCES.txt`; dựng lại SVG bằng `python3 scripts/build_pipeline_art.py`, rồi xuất PNG và kiểm tra bố cục bằng `node scripts/browser_check.mjs --pipeline` khi frontend đang chạy. Sơ đồ minh họa kiến trúc; tiến trình của từng câu hỏi vẫn hiển thị riêng trong chat.

Ví dụ:

| Câu hỏi | Ảnh | Xử lý |
|---|---|---|
| Giải thích Rotary Positional Embeddings và tìm bài báo liên quan | Không cần | Research |
| Mô tả nội dung ảnh này | `github_logo.png` | Visual → GPT-4o mini |
| Có bao nhiêu con chó trong ảnh? | `two-dogs.jpg` | Visual → YOLO |
| Khái niệm trong hình là gì? Tìm bài báo liên quan | `rope.png` | Visual → Research |
| How many parameters does BERT have? | Không cần | Research, không gọi YOLO |

YOLO chỉ đếm các nhãn model hỗ trợ. Không hỗ trợ lớp vật thể khác không có nghĩa là số lượng bằng 0. Với lớp được hỗ trợ nhưng không có detection đạt ngưỡng, kết quả 0 chỉ có nghĩa là không phát hiện ở ngưỡng đó. Cấu hình mặc định sau thử ảnh mẫu: YOLO11s, confidence 0.60, IoU 0.45; có thể sửa trong `.env`. Hai ảnh mẫu chưa đủ để đánh giá độ chính xác tổng quát. MVP chưa đếm theo thuộc tính/màu sắc/vị trí. Không cam kết số đếm đúng khi vật thể nhỏ hoặc bị che khuất.

## Langfuse: dashboard trên website Langfuse

Backend tích hợp Langfuse Python SDK 5; xem trace và evaluation tại **Langfuse Cloud**, không thêm dashboard hoặc API key vào frontend. Tạo project trên https://cloud.langfuse.com (EU) hoặc https://us.cloud.langfuse.com (US), rồi cấu hình `backend/.env`:

```dotenv
LANGFUSE_ENABLED=true
LANGFUSE_PUBLIC_KEY=your-project-public-key
LANGFUSE_SECRET_KEY=your-project-secret-key
LANGFUSE_BASE_URL=https://cloud.langfuse.com
LANGFUSE_ENVIRONMENT=development
LANGFUSE_CAPTURE_CONTENT=false
```

Khởi động lại backend. Mỗi prompt được chấp nhận có một trace `lens-request`, gắn `metadata.run_id`; các agent, tool và lần gọi GPT là observation con. Generation ghi model và số token khi OpenAI trả usage, để Langfuse tính chi phí theo model nếu có bảng giá phù hợp. Không gọi thêm LLM để chấm điểm.

Các score tự động gồm `request_completed` (hoàn tất đầy đủ), `guardrail_triggered` (có guardrail kích hoạt), `source_count`, và `citation_validity` khi có claim (tỷ lệ claim tham chiếu ID nguồn có trong kết quả). Đây là kiểm tra định dạng/trạng thái và liên kết trích dẫn, **không phải điểm đúng-sai, groundedness hay chất lượng ngữ nghĩa**. Trong Langfuse: Tracing → chọn trace → xem observations/scores; dùng Scores Analytics hoặc custom dashboard để theo dõi tổng hợp. Có thể chấm điểm thủ công trên Langfuse. LLM-as-a-judge cần cấu hình LLM connection riêng và có thể phát sinh phí provider.

Mặc định chỉ xuất metadata, trạng thái, usage và score. Để review câu hỏi/câu trả lời, đặt `LANGFUSE_CAPTURE_CONTENT=true`: chỉ xuất nội dung đã được guardrail kiểm tra, bao gồm câu hỏi, output model và trích đoạn/metadata nguồn Research đã sàng lọc; không xuất ảnh/base64, system prompt/few-shot prompt đầy đủ, raw tool response hoặc thông báo lỗi provider. Guardrail vẫn có thể bỏ sót PII; giữ capture tắt với dữ liệu nhạy cảm. Không dùng OpenAI auto-wrapper hoặc LangChain callback tự ghi raw input/output. Langfuse tắt hoặc gặp lỗi không làm prompt thất bại. SDK flush khi shutdown; backend cần tắt đúng cách để xuất hết dữ liệu còn trong hàng đợi.

Kiểm tra kết nối sau khi thêm key: `cd backend && .venv/bin/python ../scripts/check_langfuse.py`. Chưa có key thì tích hợp ở trạng thái tắt; không coi test dùng client giả là bằng chứng trace đã xuất lên Cloud. Hướng dẫn API hiện dùng: https://langfuse.com/docs/observability/sdk/overview và https://langfuse.com/docs/evaluation/evaluation-methods/scores-via-sdk.

## Đưa frontend lên Vercel

Backend chạy trực tiếp trên **Render** bằng **YOLO11n ONNX CPU (320 px)**,
không cần dịch vụ inference bên ngoài. Xem
[`deploy/render/README.md`](deploy/render/README.md). Model được đóng gói
trong Docker image, giữ chức năng đếm, JSON và ảnh bounding box.

1. Import repository GitHub vào Vercel, chọn **Root Directory: `frontend`**, framework Vite, build `npm run build`, output `dist` (có `frontend/vercel.json`).
2. Đặt biến môi trường frontend **`VITE_API_BASE_URL=https://your-public-backend`** trước khi build. Đây là URL public, không phải secret. App gửi API và tải ảnh kết quả trực tiếp từ backend, giữ backend Python/YOLO/Tesseract ngoài Vercel Functions.
3. Trên backend, cấu hình `ALLOWED_ORIGINS=["https://your-project.vercel.app"]` và chạy đúng một worker. Nếu dùng Preview Deployment, thêm từng origin preview cần dùng; không dùng wildcard với dữ liệu thật. Khởi động lại backend sau khi đổi cấu hình.
4. **Chỉ cấu hình Langfuse/OpenAI secret key ở backend**. Không đặt chúng trong biến `VITE_*`, source frontend hoặc GitHub.

Để xem frontend trên localhost nhưng dùng backend Render, tạo `frontend/.env.local`
với `VITE_API_BASE_URL=` (để trống) và
`VITE_API_PROXY_TARGET=https://visual-agentic-ai.onrender.com`, rồi khởi động lại
`npm run dev`. Vite chuyển `/api` tới Render; trình duyệt không gọi chéo origin.
Nếu không đặt proxy target, Vite mặc định gọi backend local cổng 8000 và backend
đó phải đang chạy. `VITE_API_PROXY_TARGET` chỉ dùng cho dev server; bản build
Vercel vẫn cần `VITE_API_BASE_URL` như bước 2. File `.env.local` không commit.

Phương án demo không thêm phí hosting backend: giữ backend trên máy hiện tại, dùng Cloudflare Quick Tunnel (`cloudflared tunnel --url http://localhost:8000`), dùng URL HTTPS `trycloudflare.com` làm `VITE_API_BASE_URL`, rồi redeploy frontend. Máy và tunnel phải đang chạy; URL có thể đổi khi khởi động lại tunnel. Quick Tunnel dành cho thử nghiệm/demo, không phải hosting production. Chưa tự mở tunnel hoặc deploy chỉ bằng cấu hình này.

Vercel Hobby dành cho dự án cá nhân phi thương mại. Langfuse Hobby có hạn mức miễn phí theo [trang giá](https://langfuse.com/pricing); model OpenAI và judge không mặc nhiên miễn phí. Để chạy backend hoàn toàn trên cloud, dùng VM/container đủ RAM và disk bền vững; SQLite quota và run store trong bộ nhớ hiện tại không phù hợp với nhiều instance/serverless. Không triển khai backend này lên Vercel nguyên trạng.

## Hạn mức 10 câu hỏi mỗi ngày

Thành viên local hiện tại có **10 prompt/ngày**, đặt lại lúc **00:00 theo Asia/Ho_Chi_Minh (giờ Việt Nam)**. Đây là một thành viên dùng chung của bản local: mọi tab, trình duyệt và người truy cập bản triển khai này dùng cùng hạn mức; cookie/IP hoặc header ID tự gửi không tạo thêm hạn mức. Không thêm đăng nhập hay theo dõi thành viên riêng.

- Backend lưu lượt trong SQLite `backend/.runtime/daily-quota.sqlite3` (hoặc `RUNTIME_DIR` cấu hình), nên refresh trang và khởi động lại backend không đặt lại số lượt. Để giữ hạn mức qua việc triển khai lại, giữ volume chứa file SQLite.
- Một request `/api/runs` được chấp nhận HTTP 202 tính là một prompt, dù bên trong chạy nhiều agent/tool hoặc xử lý sau đó thất bại. Request sai dữ liệu, bị guardrail chặn, ảnh không hợp lệ hoặc không thể khởi chạy không tính lượt.
- Request thứ 11 trả HTTP 429 với `detail.code=DAILY_PROMPT_LIMIT`, số lượt còn lại, thời điểm đặt lại và header `Retry-After`. Backend dùng transaction SQLite để các request đồng thời không vượt giới hạn.
- `GET /api/usage` trả `limit`, `used`, `remaining`, `resets_at`, `timezone`. Chat hiển thị số lượt còn lại và khóa nút Gửi khi hết lượt; tự kiểm tra lại lúc đổi ngày và khi quay về tab, có retry khi mạng lỗi.

Giá trị mặc định trong `backend/.env.example`: `DAILY_PROMPT_LIMIT=10`, `QUOTA_TIMEZONE=Asia/Ho_Chi_Minh`. Không xóa file quota để dọn lịch sử run; run tạm và hạn mức ngày có vòng đời riêng.

## Input và output guardrails

`backend/app/guardrails.py` sàng lọc cục bộ trước khi gọi GPT/tìm kiếm và trước khi công bố kết quả. Yêu cầu chứa mẫu chèn lệnh hoặc dữ liệu nhạy cảm bị trả HTTP 400 với mã `GUARDRAIL_INPUT_INJECTION` / `GUARDRAIL_INPUT_PII`; thông báo không nhắc lại nội dung bị chặn. Frontend hiển thị hướng dẫn sửa và không lặp lại câu hỏi bị chặn trong bong bóng chat. Bản nháp vẫn còn trong ô nhập để người dùng tự sửa.

- Phát hiện một số chỉ dẫn ghi đè/tiết lộ system prompt bằng tiếng Việt/Anh, role token giả, ảnh Markdown từ xa, HTML script/iframe/img; chuẩn hóa Unicode, ký tự ẩn, HTML/URL encoding và kiểm tra một số token Base64/hex có giới hạn.
- Mẫu PII gồm email, điện thoại Việt Nam/quốc tế và định dạng Mỹ phổ biến, SSN, dãy ID 12 chữ số/CCCD, số hộ chiếu có nhãn, thẻ thanh toán hợp lệ theo Luhn và mẫu khóa `sk-`. Không tự coi tên tác giả công khai, ngày tháng, DOI hoặc arXiv ID thông thường là PII.
- Ảnh upload được OCR **cục bộ bằng Tesseract (`eng`)** trước khi gửi tới GPT hoặc dùng cho YOLO. Cài binary bằng `brew install tesseract` trên macOS hoặc trình quản lý gói của hệ điều hành. Nếu OCR không sẵn sàng, lỗi hoặc quá 15 giây, từ chối ảnh với HTTP 503 / `GUARDRAIL_UNAVAILABLE`; không tự bỏ qua kiểm tra. Ảnh bị từ chối được xóa.
- Sau OCR/regex, LLM kiểm tra **cả ảnh và chữ OCR** trước khi chạy agent: PII trong giấy tờ/hồ sơ cá nhân, nội dung tình dục rõ ràng, bạo lực và chỉ dẫn chèn trong ảnh. Model trả các cờ boolean, không chép lại nội dung nhạy cảm. Mặc định `IMAGE_GUARDRAIL_MODEL=gpt-4o-mini`, `IMAGE_GUARDRAIL_TIMEOUT_SECONDS=20`, dùng `OPENAI_API_KEY` backend hiện có. Ảnh người bình thường không bị chặn chỉ vì có khuôn mặt; tên tác giả/trích dẫn nghiên cứu công khai không tự coi là PII.
- PII/chèn lệnh trả mã `GUARDRAIL_INPUT_PII` / `GUARDRAIL_INPUT_INJECTION`; tình dục/bạo lực trả `GUARDRAIL_INPUT_SEXUAL` / `GUARDRAIL_INPUT_VIOLENCE` (HTTP 400). Model từ chối, kết quả không hợp lệ/không chắc chắn, OCR dài quá 16.000 ký tự, thiếu key hoặc quá hạn trả HTTP 503 / `GUARDRAIL_UNAVAILABLE`. Không chạy agent hoặc trừ quota khi chặn; ảnh tạm bị xóa. Kiểm duyệt vẫn có thể phát sinh phí provider. Mỗi ảnh chỉ được cache sau khi kiểm tra thành công.
- Ảnh và chữ OCR vượt qua kiểm tra cục bộ được gửi đến OpenAI để kiểm duyệt (kể cả yêu cầu chỉ dùng YOLO); không phải quy trình ẩn danh hóa trước khi gửi. Không ghi ảnh/base64, OCR hay phản hồi thô của bộ kiểm duyệt vào Langfuse hoặc log ứng dụng. Vì bước này chạy trước khi tạo run, upload bị chặn không tạo trace `lens-request` hay score của run.
- Nguồn Wikipedia/arXiv chứa PII hoặc chỉ dẫn nghi ngờ bị loại trước khi đưa vào prompt Research. Query do router/model tạo cũng được kiểm tra trước khi gửi tới nhà cung cấp tìm kiếm.
- Kiểm tra output đệ quy bao gồm câu trả lời, OCR text, topic, claim, trích đoạn/tên/URL nguồn, cảnh báo và lỗi; áp dụng cả nhánh fallback và timeout. Output bị chặn trở thành run `failed`, mã `GUARDRAIL_OUTPUT_PII` / `GUARDRAIL_OUTPUT_INJECTION`; không trả kết quả một phần hoặc ảnh của run đó.

Guardrail kết hợp quy tắc cục bộ và LLM, không bảo đảm phát hiện mọi PII, ảnh nhạy cảm hay prompt injection. Có thể có false positive/false negative, đặc biệt với chữ nhỏ, ảnh mờ, chữ viết tay hoặc OCR đọc sai. Không nhận diện danh tính người qua khuôn mặt. Không dùng lớp này như một bảo đảm ẩn danh hóa dữ liệu hay thay cho kiểm soát quyền truy cập. Ba ảnh few-shot đóng gói là dữ liệu minh họa tin cậy, không phải ảnh upload của người dùng.

Kiểm tra riêng: `cd backend && .venv/bin/python -m pytest tests/test_guardrails.py tests/test_image_safety.py -v`. Các test LLM kiểm duyệt dùng SDK thật với HTTP transport giả, không gọi GPT trả phí; một test tích hợp OCR cục bộ chạy khi có Tesseract.

## Tổ chức mã

| File | Trách nhiệm |
|---|---|
| `backend/app/tools.py` | Tất cả tool calling, BaseTool, schema tool, encode ảnh, HTTP/retry/cache, YOLO |
| `backend/app/workflow.py` | Một hàm `build_workflow()` dựng tools → hai agent → node → graph → compile; hàm con tách theo nhiệm vụ |
| `backend/app/guardrails.py` | Quy tắc input/output, mã lỗi an toàn và OCR cục bộ |
| `backend/app/schemas.py` | Request, output, shared state và resource types |
| `backend/app/config.py` | Cấu hình `.env` |
| `backend/app/services/images.py` | Kiểm tra, chuẩn hóa, lưu và truy cập ảnh theo run |
| `backend/app/services/runs.py` | Run store, task nền, polling, timeout/partial và TTL |
| `backend/app/api/runs.py` | API nhận input và trả output |
| `frontend/src/components/InputForm.tsx` | Nhập câu hỏi, ảnh, nguồn và ngôn ngữ |
| `frontend/src/components/ResultPanel.tsx` | Trả lời, số đếm, annotation và nguồn |
| `PLAN.md` | Kiến trúc và hợp đồng input/output chi tiết |

Các lời gọi GPT dùng **few-shot prompting với 3 cặp ví dụ input/output cho mỗi prompt Router, Research và Vision**. Các file `backend/app/prompts/{route,research,visual}.examples.json` chứa ví dụ; `backend/app/prompting.py` ghép system → 3 cặp user/assistant → yêu cầu hiện tại. Ví dụ bao gồm tìm bài báo, mô tả đặc điểm ảnh và kết hợp ảnh với nghiên cứu; câu trả lời dùng giọng lịch sự tiếng Việt/Anh. Router vẫn chỉ trả dữ liệu định tuyến, không thêm lời chào.

Vision có 3 ảnh minh họa đóng gói tại `backend/app/prompts/examples/`, gửi với `detail: low`; mỗi lần đọc ảnh có thêm chi phí token ảnh so với trước. Research dùng trích đoạn minh họa với mã nguồn `EX_`, chỉ để hướng dẫn; câu trả lời thực tế vẫn phải trích dẫn nguồn của yêu cầu hiện tại. Đây là hướng dẫn về hành vi model, không phải kết quả được hardcode. Không yêu cầu hoặc xuất chuỗi suy nghĩ nội bộ.

Mỗi hàm có note nhiệm vụ/input/output. Các prompt định tuyến và nghiên cứu có thể sửa tại `backend/app/prompts/`. Tổng hợp cuối được làm bằng code để giữ nguyên số đếm và danh sách nguồn; `synthesize.md` ghi quy tắc này. Tool mô tả đặt chỉ dẫn multimodal ngay trong `tools.py`.

## API input/output

```sh
curl -X POST http://127.0.0.1:8000/api/runs \
  -F 'question=Có bao nhiêu con chó trong ảnh?' \
  -F 'language=vi' \
  -F 'sources=wikipedia,arxiv' \
  -F 'image=@two-dogs.jpg'
```

Lệnh ví dụ chạy từ thư mục dự án, không phải từ `backend/`.

HTTP 202 trả `{ "run_id": "...", "status": "queued", "poll_url": "/api/runs/..." }`.

Poll `GET /api/runs/{run_id}` đến khi `status` là `completed`, `partial`, `needs_input` hoặc `failed`. `result` chứa `answer`, `visual`, `research`, `warnings`, `errors`, `meta`; phần agent không chạy có giá trị null. `research.sources` là danh sách nguồn mà citation `[S1]` tham chiếu. Đọc ảnh kết quả bằng `GET /api/runs/{run_id}/images/{image_id}`.

## Kiểm tra

```sh
cd backend
uv run pytest -q
```

```sh
cd frontend
npm test -- --run
npm run build
```

Kiểm tra trình duyệt thật trên macOS có Chrome: khi hai server đang chạy, dùng `node scripts/browser_check.mjs`. Script kiểm tra desktop/mobile và upload ảnh đếm chó qua UI.

Test tự động dùng dữ liệu nguồn/model giả để không gọi API trả phí và không phụ thuộc mạng. Kiểm tra thật YOLO, nguồn mạng và OpenAI được ghi riêng trong `IMPLEMENTATION.md`; không coi mock test là bằng chứng model/API thật hoạt động.
