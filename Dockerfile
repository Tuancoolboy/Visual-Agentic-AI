FROM ghcr.io/astral-sh/uv:0.9.13 AS uv
FROM python:3.12-slim-bookworm

COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY deploy/render/requirements.txt ./requirements.txt
RUN uv pip install --system --no-cache -r requirements.txt
RUN useradd --create-home --uid 1000 appuser
COPY --chown=appuser:appuser backend/app ./app
COPY --chown=appuser:appuser deploy/render/yolo11n.onnx ./models/yolo11n.onnx

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    YOLO_PROVIDER=onnx \
    YOLO_MODEL_PATH=/app/models/yolo11n.onnx \
    OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 \
    RUNTIME_DIR=/tmp/lens-runtime

USER appuser
EXPOSE 10000
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-10000}\" --workers 1"]
