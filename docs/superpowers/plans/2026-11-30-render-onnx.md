# Direct Render ONNX Implementation Plan

> Execute inline using superpowers:executing-plans.

**Goal:** Remove HF and run lightweight YOLO directly on Render.
**Architecture:** Existing FastAPI app with a native ONNX Runtime detector;
bundled YOLO11n model, single CPU thread, existing inference lock and image store.
**Tech Stack:** ONNX Runtime, NumPy, Pillow, Tesseract, FastAPI, Render Docker.
**Spec:** `docs/superpowers/specs/2026-11-30-render-onnx-design.md`

## Global Constraints

No external YOLO service. Preserve counting/JSON/OCR. No Torch in Render runtime.
Use the existing Vercel origin and keep credentials outside source/packages.

## Review Focus

Letterbox padding, class output layout, NMS at boundaries, optional dependency
imports, model presence in Docker context and truthful deployment/memory claims.

### Implementation and verification

- [x] Write failing ONNX decoding/empty result/metadata tests.
- [x] Add CPU adapter and startup integration; retain local .pt mode.
- [x] Export YOLO11n ONNX at 320 px and bundle it in Render build context.
- [x] Remove the former HF code, environment config and generated packages.
- [x] Export pinned runtime dependencies with only the ONNX extra.
- [x] Real image API smoke passed with JSON and annotation; no Torch imports.
- [x] Full suite passed before review (86 tests).
- [x] Independent review: no important issues. Boundary NMS parity improved
  with a failing regression, then moving clipping after NMS.
- [x] Final suite: 87 passed. Render Blueprint schema valid; deployment ZIP includes ONNX model.

The old .60 threshold produced no nano detections on the sample. The demo
uses .25; this is not an accuracy guarantee. Actual sample returned dog:1.
Measured fresh-process local peak RSS was about 178 MiB, not a Render result.
Docker daemon and Render access remain unavailable; no live deployment,
OpenAI paid request, provider secret transfer or Vercel URL change was made.
