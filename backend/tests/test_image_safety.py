"""Exercise real SDK parsing and the upload gate without external requests."""
import asyncio
import base64
import json
import logging

import httpx
from openai import AsyncOpenAI
import pytest

from app.config import Settings
from app.guardrails import GuardrailViolation
from app.main import create_app
from app.services.images import ImageStore
from tests.test_images import png


SAFE = dict(pii=False, sexual=False, violence=False, injection=False, uncertain=False)


def completion(decision=None, *, refusal=None, finish_reason='stop'):
    return {
        'id': 'chatcmpl-screen', 'object': 'chat.completion', 'created': 0,
        'model': 'gpt-4o-mini',
        'choices': [{'index': 0, 'finish_reason': finish_reason, 'message': {
            'role': 'assistant', 'content': json.dumps(decision if decision is not None else SAFE),
            'refusal': refusal,
        }}],
    }


def model_client(handler):
    return AsyncOpenAI(api_key='test-only', max_retries=0,
                       http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))


@pytest.fixture(autouse=True)
def image_model_stub():
    # Override the external boundary stub used by unrelated unit suites.
    # This suite exercises the actual classifier using HTTP transport fixtures.
    pass


async def test_safe_image_and_ocr_reach_classifier_once_before_cache(tmp_path, monkeypatch):
    requests = []
    def handler(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json=completion())
    from unittest.mock import AsyncMock
    monkeypatch.setattr('app.guardrails.extract_image_text', AsyncMock(return_value='A chart about attention'))
    async with model_client(handler) as model:
        images = ImageStore(Settings(runtime_dir=tmp_path), safety_client=model)
        image = images.normalize_image(png(), 'image/png', 'r')
        await images.screen_image(image)
        await images.screen_image(image)
        assert image.id in images.screened
    assert len(requests) == 1
    payload = requests[0]
    assert payload['store'] is False
    content = payload['messages'][1]['content']
    assert 'A chart about attention' in content[0]['text']
    assert base64.b64decode(content[1]['image_url']['url'].split(',', 1)[1]) == image.path.read_bytes()


@pytest.mark.parametrize('flag,code', [
    ('pii', 'GUARDRAIL_INPUT_PII'), ('sexual', 'GUARDRAIL_INPUT_SEXUAL'),
    ('violence', 'GUARDRAIL_INPUT_VIOLENCE'), ('injection', 'GUARDRAIL_INPUT_INJECTION'),
    ('uncertain', 'GUARDRAIL_UNAVAILABLE'),
])
async def test_model_decision_blocks_before_run_quota_and_removes_image(tmp_path, monkeypatch, flag, code):
    decisions = []
    def handler(request):
        decisions.append(json.loads(request.content))
        return httpx.Response(200, json=completion({**SAFE, flag: True}))
    model = model_client(handler)
    monkeypatch.setattr('app.main.AsyncOpenAI', lambda **kwargs: model)
    app = create_app(Settings(runtime_dir=tmp_path, openai_api_key='test-only'), load_yolo=False)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as api:
            response = await api.post('/api/runs', data={'question': 'Mô tả ảnh'},
                                      files={'image': ('test.png', png(), 'image/png')})
            assert response.status_code == (503 if flag == 'uncertain' else 400)
            assert response.json()['detail']['code'] == code
            assert not app.state.runs.runs
            assert not app.state.images.refs
            assert not app.state.images.screened
            assert not list(tmp_path.rglob('*.jpg'))
            assert (await api.get('/api/usage')).json()['used'] == 0
    assert len(decisions) == 1  # No router or task-agent call after a block.


@pytest.mark.parametrize('response', [
    completion(refusal='Cannot assess'), completion({}, finish_reason='stop'),
    completion({**SAFE, 'pii': 'false'}), completion({**SAFE, 'unexpected': 'private text'}),
    completion(finish_reason='length'), completion(finish_reason='content_filter'),
])
async def test_refusal_invalid_or_incomplete_decisions_never_cache_as_safe(tmp_path, response):
    async with model_client(lambda request: httpx.Response(200, json=response)) as model:
        images = ImageStore(Settings(runtime_dir=tmp_path), safety_client=model)
        image = images.normalize_image(png(), 'image/png', 'r')
        with pytest.raises(GuardrailViolation) as exc:
            await images.screen_image(image)
        assert exc.value.code == 'GUARDRAIL_UNAVAILABLE'
        assert image.id not in images.screened


@pytest.mark.parametrize('failure', ['timeout', 'error', 'missing_client'])
async def test_unavailable_checker_fails_closed_without_leaking_provider_error(tmp_path, failure, caplog):
    async def handler(request):
        if failure == 'timeout':
            await asyncio.sleep(1)
        raise RuntimeError('private provider detail alice@example.com')
    async with model_client(handler) as model:
        images = ImageStore(Settings(runtime_dir=tmp_path, image_guardrail_timeout_seconds=.01),
                            safety_client=None if failure == 'missing_client' else model)
        image = images.normalize_image(png(), 'image/png', 'r')
        with pytest.raises(GuardrailViolation) as exc:
            await images.screen_image(image)
        assert exc.value.code == 'GUARDRAIL_UNAVAILABLE'
        assert 'alice@example.com' not in str(exc.value) + caplog.text
        assert image.id not in images.screened


async def test_ocr_pii_prevents_remote_image_check(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock
    monkeypatch.setattr('app.guardrails.extract_image_text', AsyncMock(return_value='alice@example.com'))
    def handler(request):
        pytest.fail('OCR already found PII; image must not be sent to a model')
    async with model_client(handler) as model:
        images = ImageStore(Settings(runtime_dir=tmp_path), safety_client=model)
        image = images.normalize_image(png(), 'image/png', 'r')
        with pytest.raises(GuardrailViolation) as exc:
            await images.screen_image(image)
        assert exc.value.code == 'GUARDRAIL_INPUT_PII'
        assert not images.screened


async def test_safe_upload_is_screened_then_greeting_is_classified_by_router(tmp_path, monkeypatch):
    requests = []
    def handler(request):
        payload=json.loads(request.content)
        requests.append(payload)
        decision=SAFE if payload['response_format']['json_schema']['name']=='ImageSafetyDecision' else dict(intent='out_of_scope',needs_visual=False,needs_research=False,visual_tasks=[],target_class=None,research_query='',attribute_filter=False,clarification='')
        return httpx.Response(200, json=completion(decision))
    model = model_client(handler)
    monkeypatch.setattr('app.main.AsyncOpenAI', lambda **kwargs: model)
    app = create_app(Settings(runtime_dir=tmp_path, openai_api_key='test-only'), load_yolo=False)
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as api:
            response = await api.post('/api/runs', data={'question': 'hi'},
                                      files={'image': ('test.png', png(), 'image/png')})
            assert response.status_code == 202
            await asyncio.gather(*app.state.runs.tasks)
            assert (await api.get('/api/usage')).json()['used'] == 1
            assert (await api.get(response.json()['poll_url'])).json()['status'] == 'needs_input'
    assert len(requests) == 2  # Safety gate then semantic router, no task agent.


async def test_excessive_ocr_is_not_silently_truncated_or_sent(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock
    monkeypatch.setattr('app.guardrails.extract_image_text', AsyncMock(return_value='x' * 16001))
    def handler(request):
        pytest.fail('Oversized OCR must not silently bypass screening')
    async with model_client(handler) as model:
        images = ImageStore(Settings(runtime_dir=tmp_path), safety_client=model)
        image = images.normalize_image(png(), 'image/png', 'r')
        with pytest.raises(GuardrailViolation) as exc:
            await images.screen_image(image)
        assert exc.value.code == 'GUARDRAIL_UNAVAILABLE'
        assert not images.screened


async def test_cancel_during_model_screening_cleans_upload_and_quota(tmp_path, monkeypatch):
    from io import BytesIO
    from types import SimpleNamespace
    from unittest.mock import AsyncMock
    from starlette.datastructures import FormData, Headers, UploadFile
    from app.api.runs import create_run

    started = asyncio.Event()
    async def handler(request):
        started.set()
        await asyncio.sleep(10)
        return httpx.Response(200, json=completion())
    model = model_client(handler)
    monkeypatch.setattr('app.main.AsyncOpenAI', lambda **kwargs: model)
    app = create_app(Settings(runtime_dir=tmp_path, openai_api_key='test-only'), load_yolo=False)
    async with app.router.lifespan_context(app):
        form = FormData({'question': 'Mô tả ảnh', 'image': UploadFile(
            file=BytesIO(png()), filename='test.png', headers=Headers({'content-type': 'image/png'}))})
        task = asyncio.create_task(create_run(SimpleNamespace(app=app, form=AsyncMock(return_value=form))))
        await asyncio.wait_for(started.wait(), 1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert not app.state.runs.runs
        assert not app.state.images.refs
        assert not list(tmp_path.rglob('*.jpg'))
        assert app.state.quota.status().used == 0


async def test_sdk_debug_logging_never_contains_image_ocr_or_provider_echo(tmp_path, monkeypatch, caplog):
    from unittest.mock import AsyncMock
    ocr_text = 'Private OCR marker for a scientific diagram'
    monkeypatch.setattr('app.guardrails.extract_image_text', AsyncMock(return_value=ocr_text))
    caplog.set_level(logging.DEBUG, logger='openai._base_client')
    async def handler(request):
        raise RuntimeError('Private provider echo ' + ocr_text)
    async with model_client(handler) as model:
        images = ImageStore(Settings(runtime_dir=tmp_path), safety_client=model)
        image = images.normalize_image(png(), 'image/png', 'r')
        encoded = base64.b64encode(image.path.read_bytes()).decode('ascii')
        with pytest.raises(GuardrailViolation):
            await images.screen_image(image)
    assert ocr_text not in caplog.text
    assert encoded not in caplog.text
    assert 'Private provider echo' not in caplog.text
    # Suppression must end with this request, rather than mute the SDK globally.
    logging.getLogger('openai._base_client').debug('unrelated operation remains visible')
    assert 'unrelated operation remains visible' in caplog.text
