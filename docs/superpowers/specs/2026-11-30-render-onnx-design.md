# Direct Render ONNX inference

User requested removal of the Hugging Face integration after discussing the
smallest YOLO model for a Render demo. Use bundled YOLO11n ONNX, fixed FP32
320 px input, CPU ONNX Runtime and one inference worker. Keep Research/OpenAI,
OCR guardrails, counting JSON, class filtering and locally annotated images.
Keep the existing local PyTorch mode for development, but do not include
PyTorch, Ultralytics or export dependencies in the Render runtime.

Remove remote detector code, HF environment variables, Space deployment
packages and obsolete setup documents created earlier in this session.
The Render Blueprint selects ONNX, the bundled model path and confidence .25.
Preserve the Vercel CORS origin and use backend-only OpenAI secrets.
Validate decoding/NMS with a real small ONNX graph, the full existing suite,
and a real image API request in a fresh process without Torch imports.
Do not claim Render Free capacity or live deployment from local measurements.
