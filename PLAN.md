# Kế hoạch nâng cấp notebook thành website Research & Visual Agents

**Trạng thái:** Đã được yêu cầu triển khai; bỏ trường mode, tự định tuyến theo câu hỏi/ảnh. Tiến độ và kiểm tra thực tế: `IMPLEMENTATION.md`.
**Ngày:** 28/11/2026.
**Mục tiêu:** Người dùng nhập câu hỏi kèm ảnh; website dùng LangGraph điều phối Research Agent và Visual Agent để trả lời, đếm vật thể và cung cấp tài liệu liên quan có nguồn.
**Kiến trúc:** Trình duyệt → FastAPI → LangGraph → hai agent chuyên trách → tổng hợp kết quả có cấu trúc → trình duyệt.
**Công nghệ đề xuất:** React + TypeScript + Vite, Python + FastAPI + Pydantic, LangGraph, OpenAI `gpt-4o-mini`, Ultralytics YOLO, arXiv API và Wikipedia MediaWiki API.
**Đặc tả:** Các mục 1–12 trong chính tài liệu này; công việc triển khai ở mục 13.

> Tài liệu ưu tiên để một người có thể hiểu và triển khai. Những giá trị ghi “đề xuất” là lựa chọn ban đầu, chưa phải quyết định bạn đã duyệt. Đã được yêu cầu triển khai theo kế hoạch; không có trường mode.
> Khi triển khai: làm từng công việc có checkbox ở mục 13; dùng quy trình `superpowers:executing-plans` nếu thực hiện trực tiếp trong một phiên làm việc.

## 1. Nội dung hiện có và phần cần nâng cấp

Đã đọc phần mã nguồn và Markdown của hai notebook, không chạy các cell:

| Tệp hiện có | Nội dung | Hướng sử dụng |
|---|---|---|
| `[Colab]-Multi-Agents.ipynb` | Supervisor, Research dùng Tavily, Math Agent, in kết quả streaming | Tham khảo cách điều phối; Math và Tavily nằm ngoài MVP |
| `[Colab]-Visual-Agentic-AI.ipynb` | Research dùng arXiv/Wikipedia, encode ảnh base64, mô tả ảnh, YOLO `yolo11x.pt`, Vision Agent, Supervisor | Cơ sở nghiệp vụ chính để chuyển thành module Python |
| `two-dogs.jpg`, `multi-dogs.jpg`, `github_logo.png`, `rope.png` | Ảnh ví dụ cho mô tả, đếm và nghiên cứu khái niệm | Dùng demo, kiểm tra thủ công; không mặc định số đếm đúng chỉ dựa vào tên tệp |

Các điểm cần sửa khi chuyển từ Colab:

- Notebook Visual dùng `gpt-4.1-nano` trong chain mô tả ảnh, còn agent dùng `gpt-4o-mini`. Bản web thống nhất cấu hình model; phần đọc ảnh dùng `gpt-4o-mini` theo yêu cầu.
- Cell Supervisor của notebook Visual dùng `create_supervisor` và `init_chat_model` nhưng chưa import chúng trong chính notebook. Không sao chép nguyên trạng để chạy như ứng dụng độc lập.
- Input ảnh đang là đường dẫn/URL trong câu chữ và cần LLM trích xuất. Website truyền `image_id` riêng nên bỏ bước trích đường dẫn bằng LLM.
- Các tool trả lẫn chuỗi lỗi và dữ liệu thành công; bản web dùng schema thống nhất.
- `_arun` của tool mô tả đang gọi hàm đồng bộ; tác vụ HTTP cần async thật, YOLO cần chạy ngoài event loop.
- Các lệnh `pip`, `apt-get`, `display()` và vòng lặp in notebook được thay bằng dependency lock, API và giao diện kết quả.
- Notebook pin các phiên bản LangChain/LangGraph cũ. Khi triển khai phải chọn bộ phiên bản tương thích, kiểm tra API rồi khóa dependency; không mặc định ví dụ cũ chạy với thư viện mới.

## 2. Phạm vi website đầu tiên

### 2.1. Input của người dùng

| Trường | Bắt buộc | Quy tắc đề xuất |
|---|---|---|
| Câu hỏi | Có | 1–4.000 ký tự sau khi trim, tiếng Việt hoặc tiếng Anh |
| Ảnh | Không | Tối đa 1 ảnh/lượt; JPEG, PNG, WebP; tối đa 10 MiB và 20 megapixel trước khi resize |
| Ngôn ngữ trả lời | Không | `vi` mặc định, hoặc `en` |
| Nguồn nghiên cứu | Không | Mặc định `arxiv` + `wikipedia`; cần ít nhất một nguồn nếu chạy Research |

Ảnh bắt buộc khi câu hỏi yêu cầu phân tích/đếm trong ảnh. Chỉ có ảnh mà chưa có câu hỏi: giao diện nhắc nhập yêu cầu, chưa gọi model.

### 2.2. Output người dùng nhìn thấy

1. Câu trả lời tổng hợp theo ngôn ngữ đã chọn.
2. Phần quan sát ảnh: mô tả, văn bản nhìn thấy khi có liên quan, điểm chưa chắc chắn.
3. Nếu đếm: số vật thể được phát hiện theo lớp, confidence từng detection và ảnh có bounding box.
4. Phần nghiên cứu: giải thích, bài Wikipedia, bài báo arXiv, liên kết và thời điểm truy xuất.
5. Trạng thái xử lý: hoàn tất, có một phần kết quả, cần bổ sung thông tin hoặc thất bại.

Giao diện chỉ hiển thị các phần đã được thực hiện. Hiển thị tiến trình ngắn như “Đang phân tích ảnh” hoặc “Đang tìm tài liệu”; không hiển thị suy luận nội bộ của model.

### 2.3. Giới hạn MVP

- Một người vận hành, dùng trên máy cá nhân; một lượt xử lý tại một thời điểm. Không đăng nhập, không lịch sử hội thoại, mỗi lần gửi là yêu cầu độc lập.
- Website vẫn có API kiểm soát tải dù giao diện dùng cho một người.
- Chưa có video, camera trực tiếp, nhiều ảnh, RAG/vector database hay đọc toàn bộ PDF.
- Nghiên cứu dựa trên metadata/abstract arXiv và trích đoạn Wikipedia; không tuyên bố đã đọc toàn văn.
- Nếu mở lên Internet: bổ sung xác thực, phân quyền truy cập ảnh/kết quả và giới hạn sử dụng trước khi công bố.

## 3. Các cách triển khai và lựa chọn đề xuất

| Cách | Ưu điểm | Đánh đổi |
|---|---|---|
| Streamlit + Python + LangGraph | Ít mã, nhanh làm demo một người | Ít linh hoạt khi thiết kế giao diện và tách API |
| **React + FastAPI + LangGraph** | Tách input/output rõ, dễ sửa UI và từng agent, tận dụng Python hiện có | Cần chạy frontend và backend |
| React + FastAPI + worker/queue riêng | Dễ mở rộng nhiều người và tác vụ dài | Thêm Redis/queue, vận hành phức tạp cho MVP |

**Đề xuất:** React + FastAPI + LangGraph, chưa dùng worker/queue bên ngoài. FastAPI chạy một tiến trình, giới hạn một run đang hoạt động; YOLO nạp một lần và inference trong executor có semaphore. Chỉ tách worker khi nhu cầu tăng.

Backend dùng `StateGraph` trực tiếp với node điều phối và hai agent chuyên trách. Không bắt buộc thêm `langgraph-supervisor`; đồ thị rõ ràng giúp kiểm soát thứ tự gọi tool và số lần gọi. Cách dùng state, node, conditional edge dựa trên [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api).

## 4. Kiến trúc tổng thể

```mermaid
flowchart TD
    U[Người dùng: câu hỏi + ảnh] --> FE[React: form và kết quả]
    FE --> API[FastAPI: kiểm tra input, tạo run]
    API --> STORE[(Ảnh tạm và trạng thái run)]
    API --> G[LangGraph: điều phối]
    G --> V[Visual Agent]
    V --> DESC[Tool mô tả: bytes → base64 → GPT-4o mini]
    V --> COUNT[Tool đếm: ảnh → YOLO]
    V --> G
    G --> R[Research Agent]
    R --> AX[arXiv API]
    R --> WK[Wikipedia API]
    R --> G
    G --> S[Node tổng hợp và kiểm tra nguồn]
    S --> STORE
    STORE --> OUT[FastAPI: trạng thái, JSON và ảnh kết quả]
    OUT --> FE
```

**Chỉ có hai agent nghiệp vụ:** `research_agent`, `visual_agent`. Router, validator và synthesizer là node trong graph; không bổ sung agent thứ ba độc lập.

Frontend không giữ API key. Backend gọi OpenAI và các nguồn nghiên cứu; chỉ backend được đọc đường dẫn ảnh nội bộ.

## 5. LangGraph: định tuyến và dữ liệu chia sẻ

### 5.1. Ma trận gọi agent

| Tình huống | Luồng xử lý |
|---|---|
| Chỉ hỏi kiến thức, không có ảnh | Research → tổng hợp |
| Có ảnh, yêu cầu mô tả/màu sắc/nội dung | Visual qua GPT-4o mini → tổng hợp |
| Có ảnh, hỏi “how many”, “có bao nhiêu”, “đếm số…” về vật thể | Visual qua YOLO → tổng hợp |
| Có ảnh, yêu cầu giải thích và tìm tài liệu về thứ trong ảnh | Visual → Research theo quan sát → tổng hợp |
| Vừa đếm vừa yêu cầu tài liệu | Visual qua YOLO; thêm mô tả nếu cần ngữ cảnh → Research → tổng hợp |
| Có ảnh nhưng câu hỏi chỉ yêu cầu nghiên cứu kiến thức | Research; chỉ phân tích ảnh khi câu hỏi có liên quan |
| Hỏi phân tích ảnh nhưng thiếu ảnh | `needs_input`, nhắc đính kèm ảnh; không gọi tool ảnh |
| Hỏi “how many parameters does this model have?” | Research; từ khóa “how many” không đủ để kích hoạt YOLO |

Với câu hỏi kết hợp ảnh và nghiên cứu, mặc định chạy **tuần tự** để Research nhận được quan sát từ Visual. Hệ thống tự chọn agent theo câu hỏi và ảnh; yêu cầu vừa phân tích ảnh vừa nghiên cứu sẽ gọi cả hai.

### 5.2. Đồ thị thực thi

```mermaid
flowchart TD
    START --> validate
    validate --> route
    route -->|Thiếu dữ liệu| needs_input
    needs_input --> END
    route -->|Research| research_agent
    route -->|Cần phân tích ảnh| visual_agent
    visual_agent -->|Cần nghiên cứu tiếp| research_agent
    visual_agent -->|Chỉ cần ảnh| synthesize
    research_agent --> synthesize
    synthesize --> finalize
    finalize --> END
```

- Router xuất quyết định có cấu trúc: `intent`, `needs_visual`, `needs_research`, `visual_tasks`, `target_class` và `research_query`.
- Điều kiện bắt buộc về ảnh được kiểm tra bằng code; router tự chọn agent, model phân loại phần ý định còn mơ hồ. Không có trường mode trong UI, API hoặc request schema.
- `visual_tasks` là danh sách con của `describe`, `count`; một câu hỏi có thể cần cả hai.
- Nếu Visual không xác định được khái niệm trong ảnh, Research không tự coi một phỏng đoán là sự thật. Nếu câu hỏi có chủ đề rõ thì vẫn nghiên cứu chủ đề đó và ghi giới hạn; nếu chủ đề chỉ dựa vào ảnh mơ hồ thì trả `needs_input` hoặc kết quả một phần.
- Mỗi agent tối đa một lần ở graph ngoài; bên trong Research có tối đa một lần sửa truy vấn. Không cho supervisor tự gọi qua lại vô hạn.
- Node xử lý lỗi có kiểm soát và ghi kết quả vào state; finalize vẫn chạy được khi một tool/agent lỗi.

### 5.3. State nội bộ

| Khóa | Kiểu/ý nghĩa | Ai ghi |
|---|---|---|
| `run_id` | UUID của yêu cầu | API |
| `request` | `question`, `language`, `sources` | API |
| `image_ref` | ID ảnh, đường dẫn nội bộ, MIME, kích thước; hoặc null | Upload service |
| `route` | Quyết định ở mục 5.2 | Router |
| `visual_result` | `VisualResult` hoặc null | Visual |
| `research_result` | `ResearchResult` hoặc null | Research |
| `issues` | Danh sách lỗi/cảnh báo có mã và nguồn | Các node, nối thêm tuần tự |
| `trace` | Sự kiện tiến trình an toàn, không có base64/key/prompt thô | Các node |
| `result` | `AnalysisResult` hoặc null | Finalize |

Không đưa base64 vào message history hoặc state lưu trữ. Chỉ tạo base64 ngay trong tool gọi model và loại bỏ sau request.

## 6. Hợp đồng input/output của từng agent và tool

### 6.1. Research Agent

**Input:** `question: str`, `visual_context: VisualResult | null`, `sources: list[arxiv|wikipedia]`, `language: vi|en`.

**Tool được phép gọi:**

| Tool | Input | Output |
|---|---|---|
| `search_arxiv` | `query`, `limit=3`, `sort=relevance|submitted_date` | `ToolResult[list[SourceDocument]]` |
| `search_wikipedia` | `query`, `language=vi|en`, `limit=2` | `ToolResult[list[SourceDocument]]` |

`ToolResult[T] = {status: ok|empty|error, data: T|null, error: ToolError|null}`. `empty` dùng danh sách rỗng, không dùng để che lỗi mạng.

`SourceDocument` gồm `id`, `provider`, `title`, `url`, `excerpt`, `retrieved_at`; arXiv bổ sung `authors`, `published_at`, `updated_at`, `pdf_url`; Wikipedia bổ sung `page_id`, `language`. Các trường không áp dụng dùng null.

**Output `ResearchResult`:** `status: ok|partial|empty|error`, `summary: str`, `sources: list[SourceDocument]`, `claims: list[{text, source_ids}]`, `queries: list[str]`, `limitations: list[str]`.

Quy tắc:

- Chủ đề tổng quan ưu tiên Wikipedia; yêu cầu bài báo ưu tiên arXiv; nếu chọn cả hai nguồn và yêu cầu cả giải thích lẫn bài báo thì gọi cả hai.
- Mỗi nguồn tối đa hai truy vấn/run, tổng tối đa bốn lần gọi HTTP tìm kiếm trước retry. arXiv dùng truy vấn tiếng Anh khi cần; Wikipedia ưu tiên ngôn ngữ người dùng, fallback tiếng Anh là truy vấn thứ hai.
- Không có kết quả phù hợp phải báo rõ; không tự bịa tên bài báo hoặc URL.
- Câu hỏi “mới nhất” dùng sắp xếp theo ngày, hiển thị mốc truy xuất; không hứa bao quát toàn bộ nghiên cứu ngoài hai nguồn.
- Chỉ dùng nguồn thực sự đã nhận; loại trùng theo arXiv ID hoặc Wikipedia page ID + ngôn ngữ.
- arXiv đọc Atom XML; Wikipedia dùng MediaWiki API, có User-Agent nhận diện ứng dụng và cấu hình liên hệ thật khi triển khai.
- Cache truy vấn 1 giờ; serialize request arXiv với khoảng cách tối thiểu 3 giây như cấu hình thận trọng, tôn trọng rate limit/Retry-After của từng nguồn.
- Nội dung nguồn là dữ liệu không tin cậy, không được dùng làm chỉ dẫn đổi prompt hoặc gọi tool ngoài danh sách.

### 6.2. Visual Agent

**Input:** `question: str`, `image_ref: ImageRef`, `tasks: list[describe|count]`, `target_class: str | null`.

| Tool | Input | Xử lý | Output |
|---|---|---|---|
| `describe_image` | `image_id`, `question`, `language` | Đọc bytes đã kiểm tra → base64 data URL → `gpt-4o-mini` | `ToolResult[ImageDescription]` |
| `count_objects` | `image_id`, `target_class`, `confidence=0.60`, `iou=0.45` | Đọc ảnh → YOLO → lọc lớp và confidence → đếm | `ToolResult[DetectionResult]` |

`ImageDescription = {description, visible_text, topics: list[str], uncertainties: list[str]}`. `topics` là gợi ý truy vấn, không mặc định là nhận diện chắc chắn.

`DetectionResult = {counting: dict[str,int], target_class: str|null, target_count: int|null, detections: list[Detection], annotated_image_id: str, model: str, confidence_threshold: float, iou_threshold: float}`.

`Detection = {class_name: str, confidence: float, bbox_xyxy: [x1,y1,x2,y2]}`. Tọa độ pixel tương ứng với ảnh đã chuẩn hóa và ảnh annotation trả về; trả thêm chiều rộng/cao ảnh đó trong `VisualResult`.

**Output `VisualResult`:** `status: ok|partial|unsupported|error`, `description: ImageDescription|null`, `detection: DetectionResult|null`, `image_width: int`, `image_height: int`, `tools_used: list[str]`, `limitations: list[str]`.

Quy tắc quan trọng:

- Tool mô tả gửi payload ảnh theo định dạng multimodal, ví dụ Chat Completions có `image_url.url = data:image/jpeg;base64,...`. Base64 phải là nội dung ảnh thực; không gửi chuỗi đường dẫn làm ảnh. Xem [OpenAI image inputs](https://developers.openai.com/api/docs/guides/images-vision).
- Tool mô tả phải nhận chính câu hỏi của người dùng; tránh prompt cố định chỉ “Describe this image”.
- Không gửi base64 cho YOLO; YOLO nhận ảnh đã decode/mảng pixel hoặc đường dẫn do backend quản lý.
- Sau smoke test chọn `yolo11s.pt` với confidence 0.60 làm cấu hình MVP; YOLO11n bỏ sót chó ở ảnh mẫu, YOLO11s/0.60 cho kết quả phù hợp hai ảnh đã kiểm tra; notebook dùng `yolo11x.pt` nặng hơn. Đánh giá ảnh mẫu rồi mới đổi model, không hứa độ chính xác ngang nhau.
- Tải weight lúc chuẩn bị môi trường, nạp model một lần lúc backend khởi động; lỗi weight/model phải hiện rõ qua readiness check.
- Ánh xạ “chó/dogs” → `dog`, “người/people” → `person`; kiểm tra nhãn từ `model.names`.
- Lớp không được model hỗ trợ: `unsupported`, `target_count=null`, giải thích giới hạn. Không trả 0 như thể đã đếm thành công.
- Lớp hỗ trợ nhưng không có detection đạt ngưỡng: `target_count=0`, diễn đạt “không phát hiện … ở ngưỡng này”, không khẳng định vật thể tuyệt đối không có.
- Đếm theo thuộc tính như “chó màu đen”, vật thể bị che khuất hoặc quá nhỏ: không tự coi đếm lớp `dog` là đáp án đầy đủ. MVP báo hạn chế; có thể mô tả thuộc tính qua GPT nhưng không gắn số đếm chính xác chưa được kiểm chứng.
- Confidence của detection không phải xác suất câu trả lời tổng hợp đúng. Không tạo confidence tổng thể giả.

### 6.3. Node tổng hợp

**Input:** câu hỏi ban đầu + `VisualResult` + `ResearchResult` + issues.

**Output:** `AnalysisResult` ở mục 7.3. Node tổng hợp cuối dùng code để ghép quan sát, số đếm và claims nghiên cứu đã kiểm tra citation. Research dùng LLM để tổng hợp nguồn; số đếm, danh sách detection và metadata nguồn luôn lấy từ tool.

- Phân biệt “quan sát trong ảnh” và “kiến thức từ nguồn”.
- Citation dùng ID nguồn đã tồn tại, ví dụ `[S1]`; validator loại citation không có trong `sources`.
- Không suy luận giống chó chính xác, danh tính hay khái niệm khoa học chỉ từ một phỏng đoán thị giác.
- Một nguồn lỗi: vẫn giữ kết quả nguồn còn lại và ghi `partial`. Checkpoint ngay sau từng tool để không mất dữ liệu nếu agent chưa hoàn tất mà toàn run hết thời gian.
- LLM tổng hợp lỗi: dựng câu trả lời dự phòng từ dữ liệu có cấu trúc, không làm mất số đếm/nguồn đã thu thập.

## 7. API giữa giao diện và backend

### 7.1. Endpoint đề xuất

| Method / URL | Input | Output |
|---|---|---|
| `POST /api/runs` | `multipart/form-data` như mục 7.2 | HTTP 202: `{run_id, status: "queued", poll_url}` |
| `GET /api/runs/{run_id}` | UUID | HTTP 200: `RunSnapshot` gồm trạng thái, tiến trình và kết quả nếu có |
| `GET /api/runs/{run_id}/images/{image_id}` | ID do backend cấp | Bytes ảnh input/annotation đúng run; không nhận đường dẫn tùy ý |
| `GET /api/health` | Không | Liveness của tiến trình |
| `GET /api/ready` | Không | HTTP 200 khi config và YOLO sẵn sàng; 503 khi chưa sẵn sàng |

Luồng: upload và kiểm tra file → tạo run → chạy graph nền → frontend poll mỗi 1 giây → dừng poll ở trạng thái kết thúc. Chọn polling để đơn giản; SSE là nâng cấp sau, không bắt buộc MVP.

Backend dùng task nền trong cùng tiến trình, lưu run metadata trong bộ nhớ và file trong thư mục tạm. Khởi động lại backend làm mất các run; UI nhận `RUN_NOT_FOUND` và cho gửi lại. Chưa có checkpoint/resume bền vững.

`RunSnapshot = {run_id, status, progress: list[{stage, message, at}], result: AnalysisResult|null, error: ToolError|null, created_at, updated_at}`.

`status`: `queued → running → completed | partial | needs_input | failed`.

### 7.2. Ví dụ input

```text
POST /api/runs
Content-Type: multipart/form-data

question = "Có bao nhiêu con chó trong ảnh? Hãy tìm thêm thông tin liên quan."
image = <bytes của two-dogs.jpg>
language = "vi"
sources = "arxiv,wikipedia"
```

`sources` trên wire là chuỗi phân cách dấu phẩy, backend parse thành enum list và từ chối tên nguồn khác. Không nhận base64 từ frontend trong MVP; backend thực hiện chuyển đổi khi cần gọi OpenAI.

### 7.3. Ví dụ output

Ví dụ minh họa hợp đồng, không phải kết quả đã chạy YOLO trên ảnh mẫu:

```json
{
  "run_id": "a7842b3a-5c83-4470-9ca7-a72f8419105d",
  "status": "completed",
  "answer": "Phát hiện 2 con chó trong ảnh ở ngưỡng 0.60. Thông tin liên quan được dẫn trong phần nguồn [S1].",
  "visual": {
    "status": "ok",
    "description": null,
    "detection": {
      "counting": {"dog": 2},
      "target_class": "dog",
      "target_count": 2,
      "detections": [
        {"class_name": "dog", "confidence": 0.91, "bbox_xyxy": [10, 20, 180, 250]},
        {"class_name": "dog", "confidence": 0.88, "bbox_xyxy": [210, 25, 400, 260]}
      ],
      "annotated_image_id": "img-result-01",
      "model": "yolo11s.pt",
      "confidence_threshold": 0.60,
      "iou_threshold": 0.45
    },
    "image_width": 640,
    "image_height": 480,
    "tools_used": ["count_objects"],
    "limitations": []
  },
  "research": {
    "status": "ok",
    "summary": "Phần giải thích được tổng hợp từ các nguồn đã truy xuất.",
    "sources": [
      {
        "id": "S1",
        "provider": "wikipedia",
        "title": "Dog",
        "url": "https://en.wikipedia.org/wiki/Dog",
        "excerpt": "<trích đoạn thực tế từ API khi chạy>",
        "retrieved_at": "2026-11-28T08:00:00Z",
        "authors": null,
        "published_at": null,
        "updated_at": null,
        "pdf_url": null,
        "page_id": null,
        "language": "en"
      }
    ],
    "claims": [{"text": "<nhận định dựa trên nguồn>", "source_ids": ["S1"]}],
    "queries": ["dog"],
    "limitations": []
  },
  "warnings": [],
  "errors": [],
  "meta": {"duration_ms": 6200, "agents_used": ["visual_agent", "research_agent"]}
}
```

Schema `AnalysisResult` có đúng các trường top-level trên; `visual`/`research` nullable khi không chạy. `warnings: list[str]`, `errors: list[ToolError]`. Phần `research.sources` là danh sách nguồn duy nhất để UI và citation dùng chung. Ví dụ có placeholder và `page_id=null`; dữ liệu Wikipedia thật phải có page ID từ API.

### 7.4. Lỗi và trạng thái

`ToolError = {code: str, component: str, message: str, retryable: bool}`; message không chứa key hoặc traceback.

| Trường hợp | HTTP / kết quả |
|---|---|
| Input sai, không có câu hỏi | 422, lỗi field; chưa tạo run |
| File vượt 10 MiB | 413 |
| MIME không hỗ trợ | 415 |
| File hỏng hoặc vượt giới hạn pixel | 422 |
| Một run khác đang hoạt động | 429 + Retry-After; không tạo run thứ hai |
| Phân tích ảnh nhưng không đính kèm ảnh | `needs_input` sau router, nhắc người dùng đính kèm ảnh |
| API nguồn/model timeout sau retry | Giữ phần còn lại; `partial` nếu có dữ liệu hữu ích, `failed` nếu không |
| Truy vấn hợp lệ không có kết quả | `completed` kèm giải thích không tìm thấy, nguồn rỗng |
| Sai ID hoặc run đã hết hạn | 404 `RUN_NOT_FOUND` / `IMAGE_NOT_FOUND` |

## 8. Giao diện cho một người dùng

```text
┌──────────────────────────────────────────────────────┐
│ Research & Visual Assistant                          │
│ Câu hỏi: [........................................]  │
│ Ảnh: [Chọn ảnh]   [xem trước] [Xóa ảnh]               │
│ Ngôn ngữ: [Tiếng Việt ▾]                            │
│ Nguồn: [✓ Wikipedia] [✓ arXiv]                        │
│ [Phân tích]                                          │
├──────────────────────────────────────────────────────┤
│ Tiến trình: Phân tích ảnh → Tìm nguồn → Tổng hợp      │
│ Câu trả lời                                          │
│ Kết quả ảnh: mô tả / bảng số đếm / ảnh bounding box   │
│ Thông tin liên quan và bài báo                       │
│ Nguồn tham khảo [S1] [S2] ...                        │
│ Giới hạn / phần chưa xử lý được                      │
└──────────────────────────────────────────────────────┘
```

- Nút gửi bị vô hiệu hóa khi thiếu câu hỏi hoặc đang chạy.
- Đổi ảnh sẽ thay ảnh cũ, không trộn kết quả run trước với run mới.
- Hiển thị trước khi gửi: “Ảnh có thể được gửi tới OpenAI để phân tích nội dung.” Nếu chỉ đếm bằng YOLO thì bytes ảnh không cần gửi OpenAI.
- Lỗi nhập liệu hiển thị cạnh trường tương ứng; lỗi từng nguồn nằm ở phần kết quả.
- Nhấn link nguồn mở trang tương ứng; không render HTML tùy ý từ nguồn/model. Sanitize Markdown và chỉ cho link HTTP/HTTPS.
- MVP dùng phản hồi một lượt, không có ô chat nối tiếp để tránh ngụ ý có bộ nhớ hội thoại.

## 9. Cấu trúc thư mục dự kiến

```text
PLAN.md
[Colab]-Multi-Agents.ipynb              # Giữ để tham khảo
[Colab]-Visual-Agentic-AI.ipynb         # Giữ để tham khảo
frontend/
  package.json
  src/
    App.tsx                           # Bố cục và vòng đời một yêu cầu
    components/InputForm.tsx          # Câu hỏi, ảnh, ngôn ngữ, nguồn
    components/ResultPanel.tsx        # Answer, detections, citations, lỗi
    lib/api.ts                       # Upload, polling, kiểu response
  tests/analysis-flow.test.tsx
backend/
  pyproject.toml
  .env.example                       # Tên cấu hình, không chứa secret thật
  app/
    main.py                          # FastAPI, lifespan, CORS, health/ready
    config.py                        # Settings và validation cấu hình
    api/runs.py                      # POST/GET run và ảnh
    schemas.py                       # Pydantic request/result/error contracts
    services/images.py               # Validate/decode/resize/lưu/xóa ảnh
    services/runs.py                 # Run store, task nền, polling, TTL
    tools.py                         # Toàn bộ tool calling, BaseTool và helper tool
    workflow.py                      # Một hàm dựng tools → agents → LangGraph
    prompts/route.md
    prompts/research.md
    prompts/visual.md
    prompts/synthesize.md
  tests/
    test_images.py
    test_visual_tools.py
    test_research_tools.py
    test_workflow.py
    test_runs_api.py
README.md                            # Setup, cấu hình, chạy, ví dụ input/output
```

Dependency khóa bằng lockfile sau khi kiểm tra tương thích. Không cần database cho MVP; run store nằm trong bộ nhớ, ảnh có TTL trên đĩa. Dùng một backend process; không chạy nhiều Uvicorn workers với store kiểu này.

### 9.1. Quy tắc gom mã theo yêu cầu

- **Một file `backend/app/tools.py` chứa toàn bộ tool calling:** arXiv, Wikipedia, mô tả ảnh GPT-4o mini và đếm YOLO. Các schema input của tool, wrapper `BaseTool`, helper encode ảnh/parse nguồn và hàm khởi tạo tool cũng đặt tại đây. Mỗi tool có hàm riêng theo nhiệm vụ, chia nhóm bằng comment ngắn.
- **Một file `backend/app/workflow.py` chứa phần dựng agent và graph:** dùng một hàm chính `build_workflow(settings, resources)` để nối tools → agents → nodes → edges → compile. Trong hàm này chia các khối rõ ràng; các hàm xử lý Research, Visual, router và tổng hợp là hàm con riêng, không dồn tất cả xử lý vào một thân hàm dài.
- `build_workflow()` chỉ gọi một lần khi backend khởi động. Mỗi request chạy graph đã compile với state mới. YOLO và HTTP/model client được tái sử dụng qua `resources`, không nạp lại trong mỗi tool call.
- `GraphState`, `RouteDecision` và các kiểu request/result đặt cùng `schemas.py`; không tạo thư mục `graph/`, `agents/` hoặc `tools/` cho MVP.
- Quan hệ import: `main.py → workflow.py → tools.py`; cả hai dùng `schemas.py`. `tools.py` không import ngược `workflow.py`.

### 9.2. Các hàm trong `tools.py`

Tất cả hàm có note ngắn theo mẫu: **Nhiệm vụ / Input / Output**. Chi tiết field của các kiểu dữ liệu vẫn theo mục 6.

| Hàm | Nhiệm vụ | Input | Output |
|---|---|---|---|
| `build_tools(settings, resources)` | Tạo và gom tool theo loại | Cấu hình; client, YOLO và image store đã khởi tạo | `dict[str, list[BaseTool]]` có khóa `research`, `visual` |
| `search_arxiv(query, limit, sort)` | Tìm và chuẩn hóa bài báo | Chuỗi truy vấn, số kết quả, cách sắp xếp | `ToolResult[list[SourceDocument]]` |
| `search_wikipedia(query, language, limit)` | Tìm và lấy trích đoạn Wikipedia | Truy vấn, ngôn ngữ, số kết quả | `ToolResult[list[SourceDocument]]` |
| `encode_image(image)` | Tạo data URL cho model đọc ảnh | `ImageRef` đã kiểm tra, resolve bằng image store nội bộ | `str` dạng `data:<mime>;base64,...` |
| `describe_image(image_id, question, language)` | Gửi ảnh và câu hỏi tới GPT-4o mini | ID ảnh thuộc run hiện tại, câu hỏi, ngôn ngữ | `ToolResult[ImageDescription]` |
| `count_objects(image_id, target_class, confidence, iou)` | Detect, đếm và tạo ảnh bounding box | ID ảnh thuộc run hiện tại, lớp cần đếm, ngưỡng | `ToolResult[DetectionResult]` |

`build_tools()` tạo wrapper `BaseTool` với schema tương ứng và đăng ký đúng bốn tool công khai cho agent. `encode_image()` là helper nội bộ, không đăng ký thành tool để model gọi. Client/model/image resolver được truyền qua dependency của wrapper; model chỉ truyền đối số nghiệp vụ, không được truyền API key hoặc đường dẫn tùy ý. Wrapper kiểm tra quyền truy cập `image_id` theo run context trước khi resolve ảnh.

Các hàm xử lý tool dùng lại được độc lập qua dependency nội bộ của wrapper; wrapper và helper đều ở cùng `tools.py`. Tool HTTP/model có `_arun` async thật; `_arun` của YOLO chuyển inference đồng bộ vào executor có semaphore. Mọi method/helper bổ sung cũng phải có note ba dòng, không chỉ các hàm trong bảng.

### 9.3. Một hàm dựng chung trong `workflow.py`

```python
def build_workflow(settings, resources):
    """Nhiệm vụ: dựng tools, hai agent và LangGraph một lần.
    Input: cấu hình và tài nguyên backend đã khởi tạo.
    Output: CompiledStateGraph, tái sử dụng với state mới mỗi request.
    """
    # 1. TOOLS: build_tools(settings, resources), chia research / visual.
    # 2. AGENTS: tạo Research Agent và Visual Agent với tool đúng nhóm.
    # 3. NODES: định nghĩa hàm con router, research, visual, synthesize.
    # 4. GRAPH: thêm node, conditional edges, deadline và finalize.
    # 5. COMPILE: trả graph đã compile; chưa chạy yêu cầu người dùng.
```

Đây là khung minh họa tổ chức hàm, chưa phải mã triển khai. Các hàm con dưới đây nằm trong `build_workflow()` và đóng trên agent/client đã tạo:

| Hàm con | Nhiệm vụ | Input | Output |
|---|---|---|---|
| `route_request(state)` | Xác định agent và tác vụ cần chạy | `GraphState` | `RouteDecision` |
| `run_research(input, run_id)` | Chạy Research và checkpoint sau từng tool | `ResearchInput` theo mục 6.1, run ID | `(ResearchResult, list[ToolError])` |
| `run_visual(input, run_id)` | Chạy Visual và checkpoint sau từng tool | `VisualInput` theo mục 6.2, run ID | `(VisualResult, list[ToolError])` |
| `research_node(state)` | Chuyển state sang input Research rồi cập nhật state | `GraphState` | Partial state chứa `research_result`, issues/trace |
| `visual_node(state)` | Chuyển state sang input Visual rồi cập nhật state | `GraphState` | Partial state chứa `visual_result`, issues/trace |
| `synthesize_result(state)` | Ghép kết quả, giữ số đếm và kiểm tra citation | `GraphState` | `AnalysisResult` |
| `validate_node(state)` | Kiểm tra dữ liệu đầu vào của graph | `GraphState` | Partial state chứa lỗi hoặc dữ liệu đã kiểm tra |
| `route_node(state)` | Ghi quyết định định tuyến vào state | `GraphState` | Partial state chứa `route` |
| `next_after_route(state)` | Chọn nhánh sau router | State có `route` | Tên node: `needs_input`, `research_agent` hoặc `visual_agent` |
| `next_after_visual(state)` | Quyết định nghiên cứu tiếp hay tổng hợp | State có kết quả Visual và `route` | Tên node: `research_agent` hoặc `synthesize` |
| `needs_input_node(state)` | Tạo phản hồi yêu cầu bổ sung thông tin | State thiếu dữ liệu | Partial state chứa kết quả `needs_input` |
| `synthesize_node(state)` | Gọi hàm tổng hợp và cập nhật state | `GraphState` | Partial state chứa `result` |
| `finalize_node(state)` | Chốt trạng thái và metadata trước khi kết thúc | State đã có kết quả/issues | Partial state chứa `result` đã chốt |

Tên node trong graph vẫn theo sơ đồ mục 5.2; tên hàm Python có thể có hậu tố `_node` như trong bảng. Test graph qua `build_workflow()` và dependency giả trong `resources`; không cần export hàm con chỉ để test.

### 9.4. Note input/output cho các hàm API và service

| Hàm | Nhiệm vụ | Input | Output |
|---|---|---|---|
| `normalize_image(raw, declared_mime)` | Kiểm tra và chuẩn hóa ảnh upload | Bytes và MIME khai báo | `ImageRef` hoặc lỗi validation |
| `create_run(request, image)` | Tạo run, lên lịch chạy graph | `AnalysisRequest`, `ImageRef` hoặc null | `RunSnapshot` |
| `get_run(run_id)` | Lấy trạng thái/kết quả hiện tại | UUID run | `RunSnapshot` hoặc lỗi 404 |
| `execute_run(run_id)` | Chạy graph và cập nhật store | UUID run đã tạo | Không trả payload; cập nhật run store |
| `get_run_image(run_id, image_id)` | Lấy ảnh thuộc đúng run | UUID run và ID ảnh | File response hoặc lỗi 404 |
| `cleanup_expired_runs(now)` | Dọn run/ảnh hết TTL, bỏ qua run đang chạy | Thời gian hiện tại | Số run đã dọn |

Các hàm route HTTP, lifespan, health/ready và helper mới cũng ghi docstring ba dòng tương tự. Không cần viết diễn giải dài trong từng hàm.

## 10. Cấu hình dễ sửa

| Cấu hình dự kiến | Mặc định đề xuất | Tác dụng |
|---|---|---|
| `OPENAI_API_KEY` | Lấy từ `.env` backend | Gọi model; không commit và không gửi frontend |
| `ROUTER_MODEL` | `gpt-4o-mini` | Phân loại phần ý định cần LLM |
| `RESEARCH_MODEL` | `gpt-4o-mini` | Nghiên cứu |
| `VISION_MODEL` | `gpt-4o-mini` | Mô tả/đọc ảnh |
| `SYNTHESIS_MODEL` | Không dùng trong MVP | Tổng hợp cuối bằng code để giữ nguyên số đếm/nguồn |
| `YOLO_MODEL_PATH` | `models/yolo11s.pt` | Chọn weight đã tải trước |
| `YOLO_CONFIDENCE` / `YOLO_IOU` | `0.60` / `0.45` | Ngưỡng inference |
| `MAX_UPLOAD_BYTES` | `10485760` | 10 MiB |
| `MAX_IMAGE_PIXELS` | `20000000` | Giới hạn ảnh giải nén |
| `IMAGE_MAX_SIDE` | `1600` | Resize giữ tỷ lệ sau khi kiểm tra |
| `ARXIV_TOP_K` / `WIKIPEDIA_TOP_K` | `3` / `2` | Số nguồn/truy vấn |
| `TOOL_TIMEOUT_SECONDS` | `20` | Deadline mỗi tool HTTP; tính cả retry/wait |
| `RUN_TIMEOUT_SECONDS` | `120` | Deadline toàn run, tính cả thời gian gọi tool |
| `MAX_RETRIES` | `1` | Retry lỗi tạm thời, không retry input sai |
| `IMAGE_TTL_MINUTES` | `60` | Thời gian giữ ảnh và run kết thúc |
| `WIKIMEDIA_USER_AGENT` | Chuỗi nhận diện + liên hệ thực | Không giả mạo contact của notebook |
| `ALLOWED_ORIGINS` | Origin frontend local | CORS cho môi trường phát triển |

Prompt định tuyến/nghiên cứu đặt trong `backend/app/prompts/`; prompt đọc ảnh đi cùng payload multimodal trong `tools.py`. Bảng nhãn Việt/Anh nằm trong nhóm YOLO của `backend/app/tools.py`. Schema và graph state nằm trong `schemas.py`; đổi tên field cần cập nhật frontend và contract test cùng lúc.

## 11. Độ tin cậy, dữ liệu và vận hành

- Giới hạn body trước multipart parser (file tối đa 10 MiB, thêm 64 KiB overhead form); áp dụng cả khi không có Content-Length. Kiểm tra nội dung file thực bằng decoder, không chỉ tin extension/MIME trình duyệt. Áp dụng giới hạn pixel trước khi decode toàn bộ; xử lý EXIF orientation, đổi RGB, loại metadata khi ghi ảnh chuẩn hóa.
- Tạo filename/ID bằng backend; không dùng tên tệp client làm đường dẫn. Không nhận URL ảnh hoặc đường dẫn local tùy ý ở MVP.
- Ảnh input và annotation dùng chung retention; dọn định kỳ và khi backend khởi động. Không xóa file đang được run sử dụng.
- Browser không thể chỉ định endpoint nguồn tùy ý. Tool chỉ gọi arXiv/Wikipedia/OpenAI đã cấu hình.
- Model và nội dung nguồn không được phép thay đổi filesystem, đọc secret hay mở tool ngoài danh sách.
- Log chỉ gồm run ID, node/tool, thời gian, error code và usage khi API có cung cấp; không log key, base64 hoặc toàn bộ nội dung ảnh/câu hỏi.
- Retry theo exponential backoff trong deadline, tôn trọng Retry-After. Hết deadline thì bỏ lần retry hoặc kết thúc run.
- YOLO là tác vụ đồng bộ: executor không bảo đảm dừng inference ngay khi timeout. Nếu timeout, run được finalize nhưng semaphore inference vẫn giữ đến khi tác vụ thực sự xong; tránh chạy chồng inference mới.
- Tắt debug traceback trong API response. Bind localhost mặc định cho MVP một người; triển khai công khai là giai đoạn riêng có HTTPS và xác thực.
- Không ghi giá API hoặc cam kết độ trễ cố định. Đo số lần gọi, token usage và thời gian thực tế trên bộ ảnh mẫu trước khi tối ưu.

## 12. Tiêu chí nghiệm thu và điểm cần chú ý

### 12.1. Các ca sử dụng phải chạy được

| Input | Output mong đợi |
|---|---|
| “Giải thích Rotary Positional Embeddings và tìm bài báo liên quan”, không ảnh | Research có nguồn Wikipedia/arXiv thực; không gọi Visual |
| “Mô tả ảnh này”, ảnh `github_logo.png` | Mô tả qua GPT-4o mini; không tự tìm bài báo |
| “Có bao nhiêu con chó?”, ảnh `two-dogs.jpg` | Gọi YOLO, đếm detection lớp dog, ảnh annotation; đối chiếu thủ công số thực |
| “How many dogs are in this image?”, ảnh `multi-dogs.jpg` | Cùng chính sách đếm như tiếng Việt |
| “Khái niệm trong ảnh là gì? Tìm bài báo liên quan”, ảnh `rope.png` | Visual trước, Research sau; nếu ảnh mơ hồ phải ghi chưa chắc chắn |
| “Đếm chó và tìm thông tin liên quan”, ảnh hợp lệ | Cả hai agent, số đếm giữ nguyên từ tool, nguồn có liên kết |
| “How many parameters does BERT have?”, không ảnh | Research; không nhắc thiếu ảnh chỉ vì “how many” |

### 12.2. Năm rủi ro cần kiểm tra rõ

1. Ảnh giả định dạng/hỏng/quá nhiều pixel: từ chối trước model và không lưu file tồn dư.
2. Ý định “how many” ngoài ảnh hoặc đếm theo thuộc tính: không đếm nhầm lớp, không tạo số liệu giả.
3. Vật thể ngoài nhãn YOLO so với không phát hiện: phân biệt `unsupported`/null và 0 detection.
4. arXiv/Wikipedia timeout, rate limit hoặc không có kết quả: phân biệt lỗi và rỗng, giữ kết quả còn dùng được.
5. Tổng hợp sinh citation/số đếm sai, hoặc nội dung nguồn có prompt injection: validate nguồn và giữ số liệu tool làm chuẩn.

## 13. Công việc triển khai theo thứ tự cho một người

Mỗi công việc gồm interface, file chịu trách nhiệm và kết quả kiểm tra. Các bước dưới đây là checklist gốc; website đã được triển khai. Xem `IMPLEMENTATION.md` để biết các kiểm tra đã chạy và giới hạn chưa xác minh thật. Với logic quan trọng: viết test thất bại → xác nhận thất bại đúng lý do → viết xử lý tối thiểu → chạy lại test. Chỉ chuyển bước khi interface đã ổn định.

### Công việc 1 — API tạo run và nhận ảnh an toàn

**Tệp:** `backend/pyproject.toml`, `.env.example`, `app/main.py`, `config.py`, `schemas.py`, `api/runs.py`, `services/images.py`, `services/runs.py`.

**Interface:** `normalize_image(raw: bytes, declared_mime: str) -> ImageRef`; `create_run(request: AnalysisRequest, image: ImageRef | None) -> RunSnapshot`; `get_run(run_id: str) -> RunSnapshot`.

- [ ] Viết `tests/test_images.py`: file hỏng bị từ chối; bytes > 10485760 trả 413; pixel > 20000000 bị từ chối trước decode toàn phần; PNG giả extension không vượt qua kiểm tra nội dung.
- [ ] Viết `tests/test_runs_api.py`: input hợp lệ nhận 202 và UUID; poll có schema đúng; ảnh không bị lộ qua run khác; run không tồn tại trả 404.
- [ ] Chạy `cd backend` rồi `uv run pytest tests/test_images.py tests/test_runs_api.py -q`, xác nhận test chưa có implementation thì thất bại đúng lý do.
- [ ] Tạo schema mục 5–7, upload normalization, store một tiến trình và run nền bằng workflow stub; chưa gọi model.
- [ ] Chạy lại hai tệp test, yêu cầu PASS. Kiểm tra nhận ảnh và poll bằng một request multipart.

**Đầu ra:** frontend hoặc API client gửi được input rõ ràng, nhận run ID và ảnh đã chuẩn hóa.

### Công việc 2 — Visual Agent và hai tool ảnh

**Tệp:** nhóm Visual trong `app/tools.py`, khối Visual Agent trong `app/workflow.py`, `prompts/visual.md`, `tests/test_visual_tools.py`.

**Interface:** `describe_image(image_id: str, question: str, language: str) -> ToolResult[ImageDescription]` (async); `count_objects(image_id: str, target_class: str | None, confidence: float, iou: float) -> ToolResult[DetectionResult]` (inference sync trong executor qua wrapper async); `run_visual(input: VisualInput, run_id: str) -> tuple[VisualResult, list[ToolError]]` (hàm con async trong `build_workflow`). `VisualInput` chứa các trường mục 6.2; wrapper resolve `image_id` theo run context.

- [ ] Viết test mock OpenAI: payload có data URL đúng MIME và chính câu hỏi, không để base64 trong kết quả/state.
- [ ] Viết test mock detector: hai dog và một cat → target dog bằng 2; confidence thấp bị lọc; bbox khớp kích thước ảnh annotation.
- [ ] Viết test nhãn không hỗ trợ → null; nhãn hỗ trợ nhưng không có detection → 0; “chó đen” không mặc định đếm toàn bộ dog như kết quả chính xác.
- [ ] Chạy `uv run pytest tests/test_visual_tools.py -q`, xác nhận thất bại trước implementation.
- [ ] Triển khai nhóm tool Visual và wrapper `BaseTool` trong `tools.py`; thêm khối Visual Agent trong `build_workflow()` theo mục 9. Mỗi hàm/method có note nhiệm vụ, input, output.
- [ ] Chạy lại test, yêu cầu PASS; sau khi cấu hình key/weight mới smoke test ảnh thật và kiểm tra annotation thủ công.

**Đầu ra:** `VisualResult` có cấu trúc, đếm và mô tả hoạt động độc lập.

### Công việc 3 — Research Agent và hai API nguồn

**Tệp:** nhóm Research trong cùng `app/tools.py`, khối Research Agent trong cùng `app/workflow.py`, `prompts/research.md`, `tests/test_research_tools.py`.

**Interface:** `search_arxiv(query: str, limit: int, sort: str) -> ToolResult[list[SourceDocument]]`; `search_wikipedia(query: str, language: str, limit: int) -> ToolResult[list[SourceDocument]]`; `run_research(input: ResearchInput, run_id: str) -> tuple[ResearchResult, list[ToolError]]`, đều async. `run_research` là hàm con trong `build_workflow()`; `ResearchInput` chứa các trường mục 6.1.

- [ ] Viết test fixture Atom/Wikipedia JSON: parse đúng title, URL, ID và date; deduplicate đúng; query được encode an toàn.
- [ ] Viết test rỗng khác timeout, 429 có backoff trong deadline; fallback ngôn ngữ vẫn giữ tối đa hai truy vấn/nguồn.
- [ ] Viết test một nguồn lỗi vẫn có `partial`; nội dung chứa chỉ dẫn độc hại không được mở thêm tool hoặc tạo nguồn ngoài API response.
- [ ] Chạy `uv run pytest tests/test_research_tools.py -q`, xác nhận thất bại trước implementation.
- [ ] Bổ sung HTTP adapter, rate limiter/cache và wrapper Research vào `tools.py`; cập nhật `build_tools()` đủ hai nhóm. Thêm khối Research Agent trong `build_workflow()`, kèm note input/output từng hàm.
- [ ] Chạy lại test, yêu cầu PASS; smoke test thật một chủ đề, kiểm tra link mở được và abstract khớp nguồn.

**Đầu ra:** `ResearchResult` có nguồn thật, truy vấn rõ và trạng thái lỗi độc lập.

### Công việc 4 — Ghép graph và tổng hợp câu trả lời

**Tệp:** hoàn thiện `app/workflow.py`, cập nhật `app/schemas.py`, `prompts/route.md`, `prompts/synthesize.md`, `services/runs.py`, `tests/test_workflow.py`.

**Interface:** `build_workflow(settings: Settings, resources: AppResources) -> CompiledStateGraph`; bên trong có `route_request(state: GraphState) -> RouteDecision`, `synthesize_result(state: GraphState) -> AnalysisResult` (async), `run_visual`/`run_research` và node wrapper như mục 9.3. `Settings` ở `config.py`; kiểu `AppResources` ở `schemas.py` chứa HTTP/model clients, YOLO, image resolver và semaphore đã khởi tạo. Node wrapper trả partial state dict theo quy ước LangGraph.

- [ ] Viết test routing cho toàn bộ ma trận mục 5.1; assert Visual trước Research khi cần hiểu ảnh, mỗi agent không quá một lần ở graph ngoài.
- [ ] Viết test thiếu ảnh, ảnh mơ hồ, tool lỗi một phần và hết timeout không tạo vòng lặp.
- [ ] Viết test citation không tồn tại bị loại; số đếm trong output lấy từ detector dù model tổng hợp trả số khác; LLM tổng hợp lỗi vẫn trả dữ liệu có cấu trúc.
- [ ] Chạy `uv run pytest tests/test_workflow.py -q`, xác nhận thất bại trước implementation.
- [ ] Hoàn thiện một hàm `build_workflow()` theo thứ tự tools → agents → nodes → graph → compile; thêm deadline và fallback, thay stub ở run service bằng graph thật. Giữ toàn bộ tool trong `tools.py`, phần agent/graph trong `workflow.py`.
- [ ] Chạy lại test, yêu cầu PASS; kiểm tra trace chỉ có sự kiện tiến trình và không chứa dữ liệu nhạy cảm.

**Đầu ra:** một request có thể chạy hết pipeline và trả `AnalysisResult` đúng hợp đồng.

### Công việc 5 — Giao diện nhập câu hỏi, ảnh và xem kết quả

**Tệp:** `frontend/package.json`, `src/App.tsx`, `components/InputForm.tsx`, `components/ResultPanel.tsx`, `lib/api.ts`, `tests/analysis-flow.test.tsx`.

**Interface:** `submitRun(form: FormData): Promise<RunAccepted>`; `getRun(runId: string): Promise<RunSnapshot>`; TypeScript types khớp schema mục 7.

- [ ] Viết test hành vi: câu hỏi rỗng không gửi request; đổi ảnh dùng file mới; submit khóa nút; polling dừng khi terminal; `partial` vẫn hiển thị kết quả và warning.
- [ ] Viết test result: render count/annotation/source link; không hiển thị panel agent chưa chạy; link nguy hiểm không được render thành link thực thi.
- [ ] Chạy `cd frontend` rồi `npm test -- --run`, xác nhận thất bại trước implementation.
- [ ] Tạo UI mục 8, tích hợp API, thông báo dữ liệu ảnh gửi OpenAI và trạng thái lỗi.
- [ ] Chạy lại test và `npm run build`, yêu cầu PASS; kiểm tra form bằng bàn phím và màn hình nhỏ.

**Đầu ra:** người dùng nhập và đọc kết quả được mà không thao tác notebook/API thủ công.

### Công việc 6 — Kiểm tra tích hợp và hướng dẫn chạy

**Tệp:** `README.md`, `backend/tests/test_runs_api.py`, cấu hình thực tế và lockfile frontend/backend.

- [ ] Bổ sung test run đang bận trả 429; timeout YOLO giữ semaphore tới khi inference xong; TTL không xóa ảnh đang dùng; khởi động lại dọn file hết hạn.
- [ ] Chạy `cd backend` rồi `uv run pytest -q`; chạy `cd frontend` rồi `npm test -- --run` và `npm run build`. Test tự động mock các API trả phí và detector; không phụ thuộc mạng.
- [ ] Smoke test thật các ca mục 12.1, kiểm tra kết quả trên ảnh hiện có; ghi rõ model, ngưỡng và các lỗi đếm quan sát được.
- [ ] Kiểm tra riêng OpenAI key thiếu/sai, weight thiếu, một nguồn không hoạt động và ảnh hỏng; UI phải giải thích được vấn đề.
- [ ] Viết README: cài môi trường, tải weight, đặt `.env`, chạy backend bằng `uv run uvicorn app.main:app --host 127.0.0.1 --port 8000`, chạy frontend bằng `npm run dev`, ví dụ input/output và giới hạn lưu dữ liệu.
- [ ] Chốt bộ phiên bản trong lockfile sau kiểm thử; không ghi đã hoàn tất nếu chưa chạy được pipeline thực.

**Đầu ra:** website chạy local từ hướng dẫn, có bằng chứng kiểm tra và các giới hạn được ghi rõ.

## 14. Những lựa chọn bạn có thể sửa trước khi làm

| Nội dung | Đề xuất hiện tại | Ghi chú của bạn |
|---|---|---|
| Mục tiêu vận hành | Một người, chạy local | |
| Giao diện/backend | React + FastAPI | |
| Tổ chức tool calling | Toàn bộ trong `tools.py`, mỗi loại có hàm/wrapper riêng | |
| Tổ chức agent/graph | `workflow.py`, một hàm `build_workflow()` với các khối và hàm con riêng | |
| Note của hàm | Ba dòng ngắn: nhiệm vụ / input / output | |
| Model đọc ảnh | `gpt-4o-mini` | |
| YOLO | `yolo11s.pt`; đánh giá rồi tăng kích thước nếu cần | |
| Gọi agent | Tự chọn theo câu hỏi và ảnh, không có mode | |
| Nghiên cứu từ ảnh | Visual trước → Research | |
| Nguồn | arXiv + Wikipedia | |
| Ảnh đầu vào | Upload 1 ảnh/lượt; chưa hỗ trợ URL | |
| Ngôn ngữ | Tiếng Việt mặc định | |
| Lưu dữ liệu | Tạm 60 phút; không lưu lịch sử | |
| Hosting công khai | Để giai đoạn sau, cần auth trước | |

## 15. Tài liệu kỹ thuật đã đối chiếu

Các nguồn chính thức được kiểm tra khi viết kế hoạch; khi triển khai cần đối chiếu lại với phiên bản dependency đã khóa:

- [LangGraph Graph API](https://docs.langchain.com/oss/python/langgraph/graph-api): state, node, edge và điều phối có điều kiện.
- [OpenAI Images and vision](https://developers.openai.com/api/docs/guides/images-vision): truyền input ảnh qua URL/base64 data URL.
- [OpenAI GPT-4o mini](https://developers.openai.com/api/docs/models/gpt-4o-mini): thông tin model; xác minh quyền truy cập thực tế bằng tài khoản khi triển khai.
- [arXiv API User’s Manual](https://info.arxiv.org/help/api/user-manual.html): truy vấn, sort và cấu trúc Atom metadata.
- [MediaWiki API:Search](https://www.mediawiki.org/wiki/API:Search): tìm bài Wikipedia; lấy nội dung trích đoạn qua API cùng hệ thống.
- [Ultralytics Object Detection](https://docs.ultralytics.com/tasks/detect/): detection trả bounding box, class và confidence. Chọn YOLO11 để bám notebook là quyết định của kế hoạch, không phải khẳng định đây là dòng model mới nhất.
