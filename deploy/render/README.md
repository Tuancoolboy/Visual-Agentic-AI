# Render: Research/OpenAI + YOLO11n ONNX

The Vercel frontend calls one FastAPI service on Render. YOLO11n runs locally
in that service using ONNX Runtime CPU at 320×320. There is no external YOLO
API or token. Counting, structured JSON and annotated images are preserved.

## Deploy

1. Make this revision available in the GitHub repository connected to Render.
   Include `deploy/render/yolo11n.onnx` (about 10 MB) in that revision.
2. Use `render.yaml` as a Blueprint, or create a Docker Web Service with
   the default root `Dockerfile`, build context `.`, and health path
   `/api/health`. Leave Root Directory blank. A Dockerfile Path field is not
   required: the root file supports Render's default discovery. The existing
   `deploy/render/Dockerfile` path also remains supported. Use one worker and
   one instance.
3. Set backend environment variables:

```dotenv
OPENAI_API_KEY=your-private-key
IMAGE_GUARDRAIL_MODEL=gpt-4o-mini
IMAGE_GUARDRAIL_TIMEOUT_SECONDS=20
YOLO_PROVIDER=onnx
YOLO_MODEL_PATH=/app/models/yolo11n.onnx
YOLO_CONFIDENCE=0.25
ALLOWED_ORIGINS=["https://visual-agentic-ai.vercel.app"]
TOOL_TIMEOUT_SECONDS=60
RUN_TIMEOUT_SECONDS=180
LANGFUSE_ENABLED=false
```

Remove old `YOLO_HF_*` and `YOLO_REMOTE_TIMEOUT_SECONDS` values from an existing
service. They are no longer used. The active provider must be `onnx`.
Keep `OPENAI_API_KEY` only on Render, never in frontend `VITE_*` variables.

Every uploaded image passes local Tesseract OCR/regex, then a vision-LLM gate
before any task agent or YOLO inference. This gate uses `OPENAI_API_KEY` and
the default settings above, so even YOLO-only requests now require a working
OpenAI connection and incur an image-screening call. It rejects PII, explicit
sexual imagery, violence and embedded instruction attacks. A missing client,
refusal, malformed/uncertain verdict or timeout returns `GUARDRAIL_UNAVAILABLE`.
Rejected uploads are deleted and do not consume daily prompt quota; provider
screening charges can still apply. Only successfully screened image IDs are
cached during the request. Images/OCR are not written to Langfuse. The image
and OCR text are transmitted to OpenAI after local checks; they are not
anonymized before that call. No Vercel configuration changes are required.

4. Build and verify `/api/health`, `/api/ready`, an uploaded counting request
   and an OpenAI research request. YOLO readiness now means the actual ONNX
   model loaded successfully. OpenAI readiness only checks a configured key.
5. Set Vercel `VITE_API_BASE_URL` to the actual Render service URL and redeploy
   the frontend after the backend checks pass.

## Runtime and limits

The image contains NumPy, ONNX Runtime, Pillow and Tesseract, plus existing
backend/agent libraries. It excludes PyTorch, Ultralytics, CUDA and OpenCV.
The ONNX session uses one CPU thread and no CPU memory arena. It applies
letterboxing, confidence filtering, per-class NMS and conversion back to
original image coordinates. The existing inference lock serializes requests;
OCR screening and run-scoped image access remain in place.

This is a demo configuration. Actual memory and latency must be measured on
Render; a successful local test does not guarantee fitting the free instance.
Using 320 px and a nano model can miss small objects. The demo uses confidence
0.25; lower confidence can also admit false positives. Free services can sleep,
and temporary images and SQLite daily quota state can reset on restart.
Use durable storage for quota guarantees and a larger service if memory exceeds
its limit. No paid compute upgrade has been requested automatically.

Optional Langfuse remains supported: set backend secrets and enable it when
needed. Content capture remains disabled by default.

## Refresh dependencies and model

Runtime lock, excluding the optional PyTorch/export dependencies:

```sh
uv export --project backend --frozen --extra onnx --no-dev --no-emit-project \
  --no-hashes --output-file deploy/render/requirements.txt
```

Export locally (do not install export dependencies in the Render runtime):

```sh
uv sync --project backend --extra yolo --extra onnx --extra yolo-export
backend/.venv/bin/python -c 'from ultralytics import YOLO; import shutil; p=YOLO("backend/models/yolo11n.pt").export(format="onnx",imgsz=320,batch=1,dynamic=False,simplify=False,opset=17); shutil.copy2(p,"deploy/render/yolo11n.onnx")'
```

The exported model includes the standard 80-class COCO names in ONNX metadata.
Its fixed input is FP32 `[1,3,320,320]`; raw detection output is `[1,84,2100]`.
Source weights are the YOLO11n weights already present in this project.
Ultralytics models retain their original licensing terms.

No live Render deployment is claimed until service access and the deployment
have been verified. The local Docker daemon was unavailable during preparation.
