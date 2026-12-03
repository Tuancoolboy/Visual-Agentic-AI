"""Routing authority belongs to the model; code enforces safety and tool contracts."""
import base64
import json
import logging
import time
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock

import httpx
import pytest
from openai import AsyncOpenAI

from app.config import Settings
from app.schemas import AnalysisRequest, AppResources, ImageDescription, RouteDecision
from app.services.images import ImageStore
from app.services.runs import RunStore
from app.workflow import build_workflow
from tests.test_images import png


async def execute(tmp_path, question, route=None, *, has_image=False, parse=None, client=None):
    settings=Settings(runtime_dir=tmp_path)
    images=ImageStore(settings)
    image=images.normalize_image(png(),'image/png','r') if has_image else None
    seen=[]
    async def respond(**kwargs):
        seen.append(kwargs)
        value=route if kwargs['response_format'] is RouteDecision else ImageDescription(description='Một nhóm chó trên bãi cỏ.')
        return NS(choices=[NS(message=NS(parsed=value))])
    parser=parse or respond
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda req:pytest.fail('Unexpected search'))) as http:
        resources=AppResources(images=images,http=http,openai=client or NS(beta=NS(chat=NS(completions=NS(parse=parser)))))
        store=RunStore(settings,images)
        store.resources=resources
        store.graph=build_workflow(settings,resources)
        store.create_run(AnalysisRequest(question=question),image,'r')
        await store.execute_run('r')
        return store.get_run('r'),seen,image


async def test_router_actually_receives_image_not_only_has_image_flag(tmp_path):
    snapshot,seen,image=await execute(tmp_path,'Cho tôi thông tin',
        RouteDecision(intent='describe',needs_visual=True,needs_research=False,visual_tasks=['describe']),has_image=True)
    assert snapshot.status=='completed'
    assert seen[0]['response_format'] is RouteDecision
    content=seen[0]['messages'][-1]['content']
    assert isinstance(content,list)
    assert json.loads(content[0]['text'])['question']=='Cho tôi thông tin'
    assert base64.b64decode(content[1]['image_url']['url'].split(',',1)[1])==image.path.read_bytes()


async def test_code_does_not_add_count_tool_based_on_question_keywords(tmp_path):
    # The model's description-only decision must not be overridden by "đếm".
    snapshot,seen,_=await execute(tmp_path,'Đếm chó trong ảnh',
        RouteDecision(intent='describe',needs_visual=True,needs_research=False,visual_tasks=['describe']),has_image=True)
    assert snapshot.result.visual.tools_used==['describe_image']
    assert snapshot.result.visual.detection is None


async def test_greeting_goes_to_llm_instead_of_a_local_scope_match(tmp_path):
    snapshot,seen,_=await execute(tmp_path,'hi',RouteDecision(intent='out_of_scope',needs_research=False))
    assert snapshot.status=='needs_input'
    assert len(seen)==1 and seen[0]['response_format'] is RouteDecision


@pytest.mark.parametrize('question', ['Cho tôi thông tin','Đếm chó trong ảnh','Tìm paper về Transformer','hi'])
async def test_router_failure_is_not_reported_as_out_of_scope_or_guessed_task(tmp_path,question):
    parser=AsyncMock(side_effect=RuntimeError('private provider error'))
    snapshot,_,_=await execute(tmp_path,question,has_image=True,parse=parser)
    assert snapshot.status=='failed'
    assert snapshot.result.meta.agents_used==[]
    assert snapshot.result.errors[0].code=='ROUTER_UNAVAILABLE'
    assert 'private provider error' not in snapshot.model_dump_json()
    assert 'tôi là chatbot AI' not in snapshot.result.answer


async def test_uncertain_model_decision_asks_for_clarification_without_agents(tmp_path):
    route=RouteDecision(intent='clarify',needs_research=False,clarification='Bạn muốn tìm hiểu chủ đề nào?')
    snapshot,seen,_=await execute(tmp_path,'Cho tôi thông tin',route)
    assert snapshot.status=='needs_input'
    assert snapshot.result.answer=='Bạn muốn tìm hiểu chủ đề nào?'
    assert snapshot.result.meta.agents_used==[]


async def test_image_guardrail_runs_before_router_sees_image(tmp_path,monkeypatch):
    from app.guardrails import GuardrailViolation
    async def blocked(*args,**kwargs):raise GuardrailViolation('pii')
    monkeypatch.setattr('app.image_safety.check_image_content',blocked)
    parser=AsyncMock()
    snapshot,_,_=await execute(tmp_path,'Cho tôi thông tin',has_image=True,parse=parser)
    assert snapshot.status=='failed'
    assert snapshot.error.code=='GUARDRAIL_INPUT_PII'
    parser.assert_not_called()


@pytest.mark.parametrize('decision', [{}, {'intent':'invalid'}, {'intent':'combined','visual_tasks':[]},
    {'intent':'research','needs_visual':True,'needs_research':True,'visual_tasks':['describe']},
    {'intent':'count','needs_visual':True,'needs_research':False,'visual_tasks':[]}])
async def test_missing_or_inconsistent_model_decision_never_guesses_a_task(tmp_path,decision):
    snapshot,_,_=await execute(tmp_path,'Tìm paper về Transformer',decision)
    assert snapshot.status=='failed'
    assert snapshot.result.meta.agents_used==[]
    assert snapshot.result.errors[0].code=='ROUTER_UNAVAILABLE'


async def test_router_image_is_not_written_to_sdk_debug_logs(tmp_path,caplog):
    caplog.set_level(logging.DEBUG,logger='openai._base_client')
    def handler(request):
        payload=json.loads(request.content)
        assert isinstance(payload['messages'][-1]['content'],list)
        decision=RouteDecision(intent='clarify',needs_research=False,clarification='Bạn muốn phân tích điều gì trong ảnh?')
        return httpx.Response(200,json={
            'id':'chatcmpl-router','object':'chat.completion','created':0,'model':'gpt-4o-mini',
            'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant','content':decision.model_dump_json(),'refusal':None}}],
        })
    async with AsyncOpenAI(api_key='test-only',max_retries=0,
                           http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler))) as client:
        snapshot,_,image=await execute(tmp_path,'Cho tôi biết thêm',has_image=True,client=client)
    assert snapshot.status=='needs_input'
    assert 'data:image' not in caplog.text
    assert base64.b64encode(image.path.read_bytes()).decode() not in caplog.text
