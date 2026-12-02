# Image safety implementation plan

**Goal:** Screen uploaded images for PII, sexual content, violence and embedded
instructions using local OCR followed by a vision LLM, before task agents run.

**Architecture:** Keep the existing local regex screen first. ImageStore then
calls a separate, structured image-safety classifier with the normalized JPEG
and OCR text. Only successfully screened image IDs are cached. Main supplies
the existing AsyncOpenAI client. Missing client, timeout, refusal, incomplete
or malformed output must reject the image without consuming quota.

**Constraints:** Only research/image tasks remain available. A face alone is
not a reason to block: people-counting must work. Personal records, contact,
identity/payment data, explicit sexual imagery and visible physical violence
are blocked. Harmless diagrams and scholarly citations remain allowed. Never
log image bytes, OCR text, raw model output or provider error text. Existing
output guardrails remain in place. Default image guard model: gpt-4o-mini;
timeout: 20 seconds. No frontend or dependency changes.

**Approach:** Extend the upload gate rather than let task agents judge their
own inputs, ensuring YOLO and research calls cannot precede image screening.
Use required boolean fields, including uncertainty, rather than a free-text
reason which might repeat PII. Base64 is only the transport representation.

- [x] Add failing classifier and API tests for allowed images, PII/sexual/
  violent/injection decisions, uncertain/refused/malformed results, errors,
  timeout, OCR-first ordering, no quota/storage leaks and successful caching.
- [x] Implement classifier, prompt, config and ImageStore/main wiring.
- [x] Run tests, fix regressions and document Render setup and limitations.
- [x] Run full backend suite and diff checks; review final changes.

**Review focus:** Never cache a rejected image; cancellation cleans uploads;
OCR matches prevent remote calls; unknown model output never allows an image;
ordinary images containing people must remain eligible for YOLO counting.

**Verification:** 124 backend tests passed. Independent read-only review found
SDK DEBUG logs could leak raw OCR/image payloads. A regression test reproduced
the leak (RED); request-context SDK log filtering fixed it (GREEN). The filter
restores logging outside the private request. Updated API error documentation
to include remote screening. No findings remain deferred. Model detection
accuracy and Render runtime were not assessed by the mocked HTTP tests; no
paid calls were made. Ordinary-face handling is a prompt policy, not a proven
classification-accuracy result.
