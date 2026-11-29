"""Keep unit tests independent of system OCR; dedicated integration tests use the real extractor."""
from unittest.mock import AsyncMock
import pytest


@pytest.fixture(autouse=True)
def local_ocr_stub(monkeypatch):
    monkeypatch.setattr('app.guardrails.extract_image_text', AsyncMock(return_value=''))


@pytest.fixture(autouse=True)
def disable_external_telemetry(monkeypatch):
    from app.observability import DISABLED
    monkeypatch.setattr('app.main.build_telemetry', lambda _settings: DISABLED)
