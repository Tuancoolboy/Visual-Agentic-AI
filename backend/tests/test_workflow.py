from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import time
import httpx
import pytest
from app.config import Settings
from app.schemas import AppResources,AnalysisRequest,ImageDescription,RouteDecision,ResearchDraft,Claim
from app.services.images import ImageStore
from app.workflow import build_workflow
from tests.test_images import png


async def run_graph(tmp_path,question,has_image=False,openai=None):
    settings=Settings(runtime_dir=tmp_path)
    images=ImageStore(settings)
    image=images.normalize_image(png(),'image/png','r') if has_image else None
    http=httpx.AsyncClient(transport=httpx.MockTransport(lambda req:httpx.Response(200,json={'query':{'pages':{}}}) if 'wikipedia' in req.url.host else httpx.Response(200,text='<feed xmlns="http://www.w3.org/2005/Atom"/>')))
    res=AppResources(images=images,http=http,openai=openai)
    graph=build_workflow(settings,res)
    state=await graph.ainvoke({'run_id':'r','request':AnalysisRequest(question=question),'image_ref':image,'issues':[],'started':time.monotonic()})
    await http.aclose()
    return state


@pytest.mark.parametrize('question', ['Có bao nhiêu con chó trong ảnh?', 'Describe this image', 'Đếm chó'])
async def test_missing_image_needs_input(tmp_path,question):
    state=await run_graph(tmp_path,question)
    assert state['result'].status=='needs_input'


async def test_how_many_parameters_is_research(tmp_path):
    state=await run_graph(tmp_path,'How many parameters does BERT have?')
    assert not state['route'].needs_visual
    assert state['result'].meta.agents_used==['research_agent']


async def test_visual_before_research_and_source_error_preserved(tmp_path):
    async def parse(**kwargs):
        schema=kwargs['response_format']
        parsed=ImageDescription(description='A rotary position diagram',topics=['rotary positional embedding']) if schema is ImageDescription else RouteDecision(intent='combined',needs_visual=True,needs_research=True,visual_tasks=['describe'],research_query='rotary positional embedding')
        return NS(choices=[NS(message=NS(parsed=parsed))])
    model=NS(beta=NS(chat=NS(completions=NS(parse=parse))))
    state=await run_graph(tmp_path,'Giải thích khái niệm trong ảnh và tìm bài báo liên quan',True,model)
    assert state['result'].meta.agents_used==['visual_agent','research_agent']
    assert state['visual_result'].description.description
    assert 'base64' not in state['result'].model_dump_json()


async def test_attribute_count_is_not_total_dog_count(tmp_path):
    state=await run_graph(tmp_path,'Có bao nhiêu con chó màu đen trong ảnh?',True)
    assert state['route'].attribute_filter
    assert state['result'].visual.detection is None
    assert any('thuộc tính' in item for item in state['result'].warnings)


async def test_invalid_citations_filtered(tmp_path):
    settings=Settings(runtime_dir=tmp_path)
    images=ImageStore(settings)
    def handler(req): return httpx.Response(200,json={'query':{'pages':{'1':{'pageid':1,'title':'Dog','extract':'Dogs are mammals.','fullurl':'https://en.wikipedia.org/wiki/Dog'}}}})
    async def parse(**kwargs):
        parsed=RouteDecision(research_query='dog') if kwargs['response_format'] is RouteDecision else ResearchDraft(claims=[Claim(text='invented [S999]',source_ids=['S999']),Claim(text='Example leak',source_ids=['EX_ATTENTION']),Claim(text='Dogs are mammals.',source_ids=['S1'])],limitations=[])
        return NS(choices=[NS(message=NS(parsed=parsed))])
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resources=AppResources(images=images,http=client,openai=NS(beta=NS(chat=NS(completions=NS(parse=parse)))))
        graph=build_workflow(settings,resources)
        state=await graph.ainvoke({'run_id':'r','request':AnalysisRequest(question='Tell me about dogs',language='en',sources=['wikipedia']),'image_ref':None,'issues':[],'started':time.monotonic()})
    assert 'S999' not in state['result'].answer
    assert 'Example leak' not in state['result'].answer
    assert '[S1]' in state['result'].answer


async def test_model_count_target_and_describe_task_survive_routing(tmp_path):
    async def parse(**kwargs):
        parsed=RouteDecision(intent='count',needs_visual=True,needs_research=False,visual_tasks=['count','describe'],target_class='elephant') if kwargs['response_format'] is RouteDecision else ImageDescription(description='Elephants in a field')
        return NS(choices=[NS(message=NS(parsed=parsed))])
    model=NS(beta=NS(chat=NS(completions=NS(parse=parse))))
    state=await run_graph(tmp_path,'How many elephants are in this image? Describe them too.',True,model)
    assert state['route'].target_class=='elephant'
    assert 'describe' in state['route'].visual_tasks


async def test_nonvisual_count_does_not_override_model_research(tmp_path):
    async def parse(**kwargs):
        return NS(choices=[NS(message=NS(parsed=RouteDecision(research_query='European Union member states')))])
    state=await run_graph(tmp_path,'How many countries are in the EU?',False,NS(beta=NS(chat=NS(completions=NS(parse=parse)))))
    assert state['route'].needs_visual is False
    assert state['result'].status!='needs_input'


async def test_unknown_requested_object_does_not_count_all_classes(tmp_path):
    state=await run_graph(tmp_path,'How many dragons are in this image?',True)
    assert state['route'].target_class=='dragon'


async def test_counting_multiple_classes_keeps_null_target(tmp_path):
    async def parse(**kwargs):
        return NS(choices=[NS(message=NS(parsed=RouteDecision(intent='count',needs_visual=True,needs_research=False,visual_tasks=['count'],target_class=None)))])
    state=await run_graph(tmp_path,'Count dogs and cats in this image',True,NS(beta=NS(chat=NS(completions=NS(parse=parse)))))
    assert state['route'].target_class is None


async def test_small_dogs_are_attribute_count_without_key(tmp_path):
    state=await run_graph(tmp_path,'How many small dogs are in this image?',True)
    assert state['route'].attribute_filter
