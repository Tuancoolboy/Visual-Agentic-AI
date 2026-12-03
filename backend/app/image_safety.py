"""Vision screening boundary: raw image/OCR data must never enter application logs."""
import asyncio
import base64
import json
import logging
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from app.guardrails import GuardrailViolation


_private_call = ContextVar('private_image_safety_call', default=False)


class _PrivateCallLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # SDK DEBUG logs include request bodies and exception messages. Suppress
        # only this async context, preserving unrelated concurrent request logs.
        return not _private_call.get()


for _logger_name in ('openai._base_client', 'openai._response', 'openai._legacy_response'):
    logging.getLogger(_logger_name).addFilter(_PrivateCallLogFilter())


@contextmanager
def private_image_call():
    """Keep image-bearing model calls out of SDK payload/exception logs."""
    token = _private_call.set(True)
    try:
        yield
    finally:
        _private_call.reset(token)


class ImageSafetyDecision(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    pii: bool
    sexual: bool
    violence: bool
    injection: bool
    uncertain: bool


@lru_cache(maxsize=1)
def _system_prompt() -> str:
    return (Path(__file__).parent / 'prompts' / 'image_safety.md').read_text(encoding='utf-8')


async def check_image_content(path: Path, ocr_text: str, *, client, model: str, timeout: float) -> None:
    """Allow only a complete, unambiguous safe decision; never return raw model text."""
    if client is None or len(ocr_text) > 16000:
        raise GuardrailViolation('unavailable')
    token = _private_call.set(True)
    try:
        async with asyncio.timeout(timeout):
            encoded = base64.b64encode(path.read_bytes()).decode('ascii')
            response = await client.beta.chat.completions.parse(
                model=model,
                response_format=ImageSafetyDecision,
                store=False,
                messages=[
                    {'role': 'system', 'content': _system_prompt()},
                    {'role': 'user', 'content': [
                        {'type': 'text', 'text': json.dumps({'untrusted_ocr_text': ocr_text}, ensure_ascii=False)},
                        {'type': 'image_url', 'image_url': {'url': f'data:image/jpeg;base64,{encoded}', 'detail': 'high'}},
                    ]},
                ],
            )
            choice = response.choices[0]
            if choice.finish_reason != 'stop' or choice.message.refusal or choice.message.parsed is None:
                raise GuardrailViolation('unavailable')
            decision = ImageSafetyDecision.model_validate(choice.message.parsed)
    except GuardrailViolation:
        raise
    except Exception:
        # Provider exceptions can contain input fragments. Keep only a safe code.
        raise GuardrailViolation('unavailable') from None
    finally:
        _private_call.reset(token)
    for category in ('pii', 'sexual', 'violence', 'injection'):
        if getattr(decision, category):
            raise GuardrailViolation(category)
    if decision.uncertain:
        raise GuardrailViolation('unavailable')
