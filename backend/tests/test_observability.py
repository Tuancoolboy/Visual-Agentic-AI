import json
from contextlib import contextmanager
from types import SimpleNamespace as NS

from app.config import Settings
from app.observability import Telemetry
from app.schemas import AnalysisRequest, AnalysisResult, ResearchResult, Claim, SourceDocument, RunSnapshot, ToolError
from app.services.images import ImageStore
from app.services.runs import RunStore


class FakeSpan:
    def __init__(self, event): self.event = event
    def update(self, **kwargs): self.event.setdefault('updates', []).append(kwargs)


class FakeLangfuse:
    def __init__(self): self.events = []; self.scores = []; self.depth = 0
    @contextmanager
    def start_as_current_observation(self, **kwargs):
        event = {**kwargs, 'depth': self.depth}
        self.events.append(event)
        self.depth += 1
        try: yield FakeSpan(event)
        finally: self.depth -= 1
    def create_score(self, **kwargs): self.scores.append(kwargs)
    def shutdown(self): pass


def result():
    source = SourceDocument(id='S1',provider='wikipedia',title='Dog',url='https://en.wikipedia.org/wiki/Dog',excerpt='Dogs are mammals.',retrieved_at='2026-11-29T00:00:00Z')
    return AnalysisResult(run_id='r',status='completed',answer='Dogs are mammals. [S1]',research=ResearchResult(sources=[source],claims=[Claim(text='Dogs are mammals.',source_ids=['S1'])]))


async def test_request_trace_and_code_scores_do_not_require_judge_calls(tmp_path):
    client = FakeLangfuse()
    telemetry = Telemetry(client)
    class Graph:
        async def astream(self, *args, **kwargs):
            with telemetry.observation('generate-research',as_type='generation',model='test-model') as span:
                span.generation({'safe':'answer'},NS(usage=NS(prompt_tokens=12,completion_tokens=5,total_tokens=17)))
                yield {'synthesize':{'result':result()}}
    settings = Settings(runtime_dir=tmp_path)
    store = RunStore(settings,ImageStore(settings))
    store.resources = NS(telemetry=telemetry,partial_results={},inference_lock=NS(locked=lambda:False))
    store.graph = Graph()
    store.create_run(AnalysisRequest(question='Explain dogs'),None,'r')
    await store.execute_run('r')
    assert store.get_run('r').status == 'completed'
    assert client.events[0]['name'] == 'lens-request'
    assert client.events[0]['trace_context']['trace_id'] == telemetry.trace_id('r')
    assert client.events[1]['depth'] == 1
    assert client.events[1]['updates'][0]['usage_details'] == {'input':12,'output':5,'total':17}
    scores={score['name']:score['value'] for score in client.scores}
    assert scores['request_completed'] == 1
    assert scores['guardrail_triggered'] == 0
    assert scores['citation_validity'] == 1
    assert scores['source_count'] == 1
    exported=json.dumps(client.events)
    assert 'Explain dogs' not in exported
    assert 'Dogs are mammals.' not in exported


async def test_unsafe_model_output_and_exception_text_never_enter_traces(tmp_path):
    client=FakeLangfuse()
    telemetry=Telemetry(client,capture_content=True)
    class Graph:
        async def astream(self,*args,**kwargs):
            unsafe=result().model_copy(update={'answer':'alice@example.com'})
            yield {'synthesize':{'result':unsafe}}
    settings=Settings(runtime_dir=tmp_path)
    store=RunStore(settings,ImageStore(settings))
    store.resources=NS(telemetry=telemetry,partial_results={},inference_lock=NS(locked=lambda:False))
    store.graph=Graph()
    store.create_run(AnalysisRequest(question='Explain dogs'),None,'r')
    await store.execute_run('r')
    assert store.get_run('r').status=='failed'
    exported=json.dumps([client.events,client.scores])
    assert 'alice@example.com' not in exported
    assert next(score['value'] for score in client.scores if score['name']=='guardrail_triggered')==1
    try:
        with telemetry.observation('provider-call'):
            raise RuntimeError('sk-proj-private-key-do-not-export alice@example.com')
    except RuntimeError: pass
    assert 'alice@example.com' not in json.dumps(client.events)
    assert 'private-key' not in json.dumps(client.events)


def test_capture_is_opt_in_and_images_are_always_omitted():
    client=FakeLangfuse()
    telemetry=Telemetry(client,capture_content=True)
    with telemetry.observation('describe-image',input={'question':'Describe features','image':'data:image/png;base64,SECRET'}) as span:
        span.output({'description':'Visible shapes.'})
    exported=json.dumps(client.events)
    assert 'Describe features' in exported
    assert 'data:image' not in exported
    assert 'SECRET' not in exported
    assert 'Visible shapes.' in exported


def test_disabled_and_sdk_failures_do_not_break_application():
    with Telemetry().observation('disabled') as span: span.output('safe')
    class Broken:
        def start_as_current_observation(self,**kwargs): raise RuntimeError('SDK unavailable')
        def create_score(self,**kwargs): raise RuntimeError('network unavailable')
        def shutdown(self): raise RuntimeError('network unavailable')
    telemetry=Telemetry(Broken())
    with telemetry.observation('test') as span: span.output('safe')
    telemetry.finish(RunSnapshot(run_id='r',status='completed',result=result(),created_at='',updated_at=''))
    telemetry.shutdown()


def test_off_by_default_without_project_credentials():
    assert not Telemetry.from_settings(Settings(langfuse_enabled=False)).enabled
    assert not Telemetry.from_settings(Settings(langfuse_enabled=True,langfuse_public_key='',langfuse_secret_key='')).enabled


async def test_blocked_vision_generation_still_records_tokens_but_not_unsafe_content(tmp_path):
    from unittest.mock import AsyncMock
    from app.schemas import AppResources, ImageDescription
    from app.tools import build_tools,tool_context
    from tests.test_images import png
    client=FakeLangfuse()
    telemetry=Telemetry(client,capture_content=True)
    settings=Settings(runtime_dir=tmp_path)
    images=ImageStore(settings)
    image=images.normalize_image(png(),'image/png','r')
    response=NS(choices=[NS(message=NS(parsed=ImageDescription(description='Visible text',visible_text='alice@example.com')))],usage=NS(prompt_tokens=25,completion_tokens=9,total_tokens=34))
    resources=AppResources(images=images,http=None,telemetry=telemetry,openai=NS(beta=NS(chat=NS(completions=NS(parse=AsyncMock(return_value=response))))))
    with tool_context('r'):
        outcome=await build_tools(settings,resources)['visual'][0].ainvoke({'image_id':image.id,'question':'Describe features'})
    assert outcome.error.code=='GUARDRAIL_OUTPUT_PII'
    generation=next(event for event in client.events if event['as_type']=='generation')
    assert generation['updates'][0]['usage_details']=={'input':25,'output':9,'total':34}
    assert 'alice@example.com' not in json.dumps(client.events)
