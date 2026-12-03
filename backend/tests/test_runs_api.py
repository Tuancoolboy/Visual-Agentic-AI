import asyncio
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app
from tests.test_images import png


def test_api_contract_no_mode_and_run_scoped_images(tmp_path):
    with TestClient(create_app(Settings(runtime_dir=tmp_path), load_yolo=False)) as client:
        assert client.get('/api/health').status_code == 200
        assert client.post('/api/runs', data={'question': '   '}).status_code == 422
        assert client.post('/api/runs', data={'question': 'hello', 'mode': 'both'}).status_code == 422
        assert client.post('/api/runs', data={'question': 'hello', 'sources': 'evil'}).status_code == 422
        response = client.post('/api/runs', data={'question': 'Mô tả ảnh này'}, files={'image': ('x.png', png(), 'image/png')})
        assert response.status_code == 202
        rid = response.json()['run_id']
        snapshot = client.get(f'/api/runs/{rid}').json()
        assert snapshot['run_id'] == rid
        assert snapshot['status'] in ['queued', 'running', 'failed', 'completed', 'partial', 'needs_input']
        assert client.get('/api/runs/not-found').status_code == 404
        assert client.get(f'/api/runs/{rid}/images/../../etc/passwd').status_code == 404


def test_active_run_returns_429_and_ttl_skips_active(tmp_path):
    from app.services.runs import RunStore
    from app.services.images import ImageStore
    from app.schemas import AnalysisRequest
    from fastapi import HTTPException
    import pytest
    settings = Settings(runtime_dir=tmp_path)
    store = RunStore(settings, ImageStore(settings))
    first = store.create_run(AnalysisRequest(question='one'), None)
    with pytest.raises(HTTPException) as exc:
        store.create_run(AnalysisRequest(question='two'), None)
    assert exc.value.status_code == 429
    assert store.cleanup_expired_runs(10**12) == 0
    assert store.get_run(first.run_id).status == 'queued'


async def test_timeout_keeps_completed_visual_results(tmp_path):
    from app.services.runs import RunStore
    from app.services.images import ImageStore
    from app.schemas import AnalysisRequest, VisualResult, DetectionResult
    class SlowGraph:
        async def astream(self, state, **kwargs):
            yield {'visual_agent': {'visual_result':VisualResult(image_width=100,image_height=60,detection=DetectionResult(counting={'dog':2},target_class='dog',target_count=2,model='fake',confidence_threshold=.35,iou_threshold=.45))}}
            await asyncio.sleep(1)
    settings=Settings(runtime_dir=tmp_path,run_timeout_seconds=.02)
    store=RunStore(settings,ImageStore(settings))
    store.graph=SlowGraph()
    run=store.create_run(AnalysisRequest(question='Đếm chó và tìm tài liệu'),None)
    await store.execute_run(run.run_id)
    assert store.get_run(run.run_id).status=='partial'
    assert store.get_run(run.run_id).result.visual.detection.target_count==2
    assert store.get_run(run.run_id).result.errors[0].code=='RUN_TIMEOUT'


async def test_timeout_keeps_sources_inside_unfinished_research(tmp_path):
    import httpx
    from types import SimpleNamespace as NS
    from unittest.mock import AsyncMock
    from app.schemas import AppResources,AnalysisRequest,RouteDecision
    from app.services.runs import RunStore
    from app.services.images import ImageStore
    from app.workflow import build_workflow
    async def handler(req):
        if 'arxiv' in req.url.host:
            await asyncio.sleep(1)
            return httpx.Response(200,text='<feed/>')
        return httpx.Response(200,json={'query':{'pages':{'1':{'pageid':1,'title':'Dog','extract':'Dogs are mammals.','fullurl':'https://en.wikipedia.org/wiki/Dog'}}}})
    settings=Settings(runtime_dir=tmp_path,run_timeout_seconds=.05)
    images=ImageStore(settings)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        response=NS(choices=[NS(message=NS(parsed=RouteDecision(intent='research')))])
        completions=NS(parse=AsyncMock(return_value=response))
        model=NS(beta=NS(chat=NS(completions=completions)))
        resources=AppResources(images=images,http=http,openai=model)
        store=RunStore(settings,images);store.resources=resources
        store.graph=build_workflow(settings,resources)
        run=store.create_run(AnalysisRequest(question='Find research papers about dogs',language='en',sources=['wikipedia','arxiv']),None)
        await store.execute_run(run.run_id)
    assert run.status=='partial'
    assert run.result.research.sources[0].title=='Dog'
    assert run.result.research.sources[0].id=='S1'


async def test_chunked_upload_stops_receiving_before_full_body(tmp_path):
    from app.main import create_app
    import json
    settings=Settings(runtime_dir=tmp_path,max_upload_bytes=128)
    app=create_app(settings,load_yolo=False)
    consumed=0;sent=[]
    async def receive():
        nonlocal consumed
        consumed+=1
        prefix=b'--test\r\nContent-Disposition: form-data; name="image"; filename="x.jpg"\r\nContent-Type: image/jpeg\r\n\r\n' if consumed==1 else b''
        return {'type':'http.request','body':prefix+b'x'*8192,'more_body':consumed<100}
    async def send(message): sent.append(message)
    async with app.router.lifespan_context(app):
        scope={'type':'http','http_version':'1.1','method':'POST','path':'/api/runs','raw_path':b'/api/runs','query_string':b'','scheme':'http','server':('test',80),'client':('127.0.0.1',1),'headers':[(b'content-type',b'multipart/form-data; boundary=test')]}
        await app(scope,receive,send)
    # Invalid multipart may reject earlier, but a proper byte limiter must cap any stream.
    assert any(m.get('status')==413 for m in sent)
    assert consumed<20


def test_openapi_documents_form_without_mode(tmp_path):
    with TestClient(create_app(Settings(runtime_dir=tmp_path),load_yolo=False)) as client:
        operation=client.get('/openapi.json').json()['paths']['/api/runs']['post']
        fields=operation['requestBody']['content']['multipart/form-data']['schema']['properties']
        assert set(fields)=={'question','image','language','sources'}
        assert operation['responses']['202']['content']['application/json']['schema']['$ref'].endswith('/RunAccepted')
