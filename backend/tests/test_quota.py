from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from fastapi.testclient import TestClient
import pytest

from app.config import Settings
from app.main import create_app
from app.schemas import AnalysisResult
from app.services.quota import DailyQuota, DailyLimitExceeded


NOW = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)


def test_ten_prompts_and_persistent_limit(tmp_path):
    path = tmp_path / 'quota.sqlite3'
    quota = DailyQuota(path)
    assert quota.status(now=NOW).remaining == 10
    for number in range(10):
        usage = quota.consume(f'r{number}', now=NOW)
        assert usage.used == number + 1
        assert usage.remaining == 9 - number
    restarted = DailyQuota(path)
    with pytest.raises(DailyLimitExceeded) as error:
        restarted.consume('eleventh', now=NOW)
    assert error.value.usage.used == 10
    assert error.value.usage.remaining == 0


def test_resets_at_vietnam_midnight(tmp_path):
    quota = DailyQuota(tmp_path / 'quota.sqlite3')
    before = datetime(2026, 11, 29, 16, 59, 59, tzinfo=timezone.utc)
    after = datetime(2026, 11, 29, 17, 0, tzinfo=timezone.utc)
    for index in range(10):
        quota.consume(str(index), now=before)
    assert quota.status(now=before).resets_at == '2026-11-30T00:00:00+07:00'
    assert quota.status(now=after).remaining == 10
    assert quota.consume('next-day', now=after).used == 1


def test_atomic_limit_shared_across_instances_and_threads(tmp_path):
    path = tmp_path / 'quota.sqlite3'
    quotas = [DailyQuota(path) for _ in range(4)]
    def attempt(index):
        try:
            quotas[index % 4].consume(str(index), now=NOW)
            return True
        except DailyLimitExceeded:
            return False
    with ThreadPoolExecutor(max_workers=8) as workers:
        accepted = list(workers.map(attempt, range(24)))
    assert sum(accepted) == 10
    assert DailyQuota(path).status(now=NOW).used == 10


def test_refund_only_releases_specific_unaccepted_prompt(tmp_path):
    quota = DailyQuota(tmp_path / 'quota.sqlite3')
    quota.consume('accepted', now=NOW)
    quota.consume('failed-to-start', now=NOW)
    quota.refund('failed-to-start')
    quota.refund('failed-to-start')
    assert quota.status(now=NOW).used == 1


class EmptyGraph:
    def __init__(self):
        self.calls = 0
    async def astream(self, state, **kwargs):
        self.calls += 1
        yield {'synthesize': {'result': AnalysisResult(run_id=state['run_id'], status='completed', answer='A safe response.')}}


def finish(client, run_id):
    import time
    for _ in range(100):
        snapshot = client.get(f'/api/runs/{run_id}').json()
        if snapshot['status'] not in {'queued', 'running'}:
            return snapshot
        time.sleep(.01)
    pytest.fail('Test run did not finish')


def test_api_rejects_eleventh_request_without_model_work_and_survives_restart(tmp_path):
    settings = Settings(runtime_dir=tmp_path, openai_api_key='')
    with TestClient(create_app(settings, load_yolo=False)) as client:
        graph = EmptyGraph()
        client.app.state.runs.graph = graph
        assert client.get('/api/usage').json()['remaining'] == 10
        for number in range(10):
            response = client.post('/api/runs', data={'question': 'Explain attention', 'language': 'en'})
            assert response.status_code == 202
            assert response.json()['usage']['used'] == number + 1
            finish(client, response.json()['run_id'])
        rejected = client.post('/api/runs', data={'question': 'Explain attention', 'language': 'en'})
        assert rejected.status_code == 429
        assert rejected.json()['detail']['code'] == 'DAILY_PROMPT_LIMIT'
        assert rejected.json()['detail']['usage']['remaining'] == 0
        assert int(rejected.headers['retry-after']) > 0
        assert graph.calls == 10
    with TestClient(create_app(settings, load_yolo=False)) as second:
        assert second.get('/api/usage').json()['used'] == 10
        # Browser/client identity cannot reset the single local-member allowance.
        response = second.post('/api/runs', data={'question': 'Explain attention'}, headers={'X-Member-ID': 'new-user'})
        assert response.status_code == 429


def test_invalid_or_guardrail_blocked_input_does_not_consume_quota(tmp_path):
    with TestClient(create_app(Settings(runtime_dir=tmp_path, openai_api_key=''), load_yolo=False)) as client:
        assert client.post('/api/runs', data={'question': ' '}).status_code == 422
        assert client.post('/api/runs', data={'question': 'alice@example.com'}).status_code == 400
        assert client.get('/api/usage').json()['used'] == 0


def test_scheduling_failure_refunds_reservation(tmp_path, monkeypatch):
    with TestClient(create_app(Settings(runtime_dir=tmp_path, openai_api_key=''), load_yolo=False), raise_server_exceptions=False) as client:
        def fail(_):
            raise RuntimeError('cannot start')
        monkeypatch.setattr(client.app.state.runs, 'schedule', fail)
        assert client.post('/api/runs', data={'question': 'Explain attention'}).status_code == 500
        assert client.get('/api/usage').json()['used'] == 0
        assert not client.app.state.runs.runs


def test_accepted_prompt_counts_even_if_processing_fails(tmp_path):
    class FailedGraph:
        async def astream(self, state, **kwargs):
            yield {'synthesize': {'result': AnalysisResult(run_id=state['run_id'], status='failed', answer='Unable to complete this request.')}}
    with TestClient(create_app(Settings(runtime_dir=tmp_path, openai_api_key=''), load_yolo=False)) as client:
        client.app.state.runs.graph = FailedGraph()
        response = client.post('/api/runs', data={'question': 'Explain attention'})
        assert response.status_code == 202
        assert finish(client, response.json()['run_id'])['status'] == 'failed'
        assert client.get('/api/usage').json()['used'] == 1


def test_guardrail_blocked_image_does_not_consume_quota(tmp_path, monkeypatch):
    from unittest.mock import AsyncMock
    from tests.test_images import png
    monkeypatch.setattr('app.guardrails.extract_image_text', AsyncMock(return_value='alice@example.com'))
    with TestClient(create_app(Settings(runtime_dir=tmp_path, openai_api_key=''), load_yolo=False)) as client:
        response = client.post('/api/runs', data={'question': 'Describe this image'}, files={'image': ('image.png', png(), 'image/png')})
        assert response.status_code == 400
        assert client.get('/api/usage').json()['used'] == 0
