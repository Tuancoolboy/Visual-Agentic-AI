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


def model_for_route(route):
    """External model fixture: the test explicitly supplies its semantic decision."""
    async def parse(**kwargs):
        if kwargs['response_format'] is RouteDecision: value=route
        elif kwargs['response_format'] is ImageDescription: value=ImageDescription(description='Nội dung nhìn thấy trong ảnh.')
        else: raise AssertionError('Unexpected model task')
        return NS(choices=[NS(message=NS(parsed=value))])
    return NS(beta=NS(chat=NS(completions=NS(parse=parse))))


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
    state=await run_graph(tmp_path,question,openai=model_for_route(RouteDecision(intent='describe',needs_visual=True,needs_research=False,visual_tasks=['describe'])))
    assert state['result'].status=='needs_input'


async def test_how_many_parameters_is_research(tmp_path):
    state=await run_graph(tmp_path,'How many parameters does BERT have?',openai=model_for_route(RouteDecision(intent='research')))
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
    state=await run_graph(tmp_path,'Có bao nhiêu con chó màu đen trong ảnh?',True,model_for_route(RouteDecision(intent='count',needs_visual=True,needs_research=False,visual_tasks=['count'],target_class='dog',attribute_filter=True)))
    assert state['route'].attribute_filter
    assert state['result'].visual.detection is None
    assert any('thuộc tính' in item for item in state['result'].warnings)


async def test_invalid_citations_filtered(tmp_path):
    settings=Settings(runtime_dir=tmp_path)
    images=ImageStore(settings)
    def handler(req): return httpx.Response(200,json={'query':{'pages':{'1':{'pageid':1,'title':'Dog','extract':'Dogs are mammals.','fullurl':'https://en.wikipedia.org/wiki/Dog'}}}})
    async def parse(**kwargs):
        parsed=RouteDecision(intent='research',research_query='dog') if kwargs['response_format'] is RouteDecision else ResearchDraft(claims=[Claim(text='invented [S999]',source_ids=['S999']),Claim(text='Example leak',source_ids=['EX_ATTENTION']),Claim(text='Dogs are mammals.',source_ids=['S1'])],limitations=[])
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
        return NS(choices=[NS(message=NS(parsed=RouteDecision(intent='research',research_query='European Union member states')))])
    state=await run_graph(tmp_path,'How many countries are in the EU?',False,NS(beta=NS(chat=NS(completions=NS(parse=parse)))))
    assert state['route'].needs_visual is False
    assert state['result'].status!='needs_input'


async def test_unknown_requested_object_does_not_count_all_classes(tmp_path):
    state=await run_graph(tmp_path,'How many dragons are in this image?',True,model_for_route(RouteDecision(intent='count',needs_visual=True,needs_research=False,visual_tasks=['count'],target_class='dragon')))
    assert state['route'].target_class=='dragon'


async def test_counting_multiple_classes_keeps_null_target(tmp_path):
    async def parse(**kwargs):
        return NS(choices=[NS(message=NS(parsed=RouteDecision(intent='count',needs_visual=True,needs_research=False,visual_tasks=['count'],target_class=None)))])
    state=await run_graph(tmp_path,'Count dogs and cats in this image',True,NS(beta=NS(chat=NS(completions=NS(parse=parse)))))
    assert state['route'].target_class is None


async def test_model_attribute_count_flag_is_respected(tmp_path):
    state=await run_graph(tmp_path,'How many small dogs are in this image?',True,model_for_route(RouteDecision(intent='count',needs_visual=True,needs_research=False,visual_tasks=['count'],target_class='dog',attribute_filter=True)))
    assert state['route'].attribute_filter


@pytest.mark.parametrize('question,language,prefix', [
    ('hi','vi','Dạ, tôi là chatbot AI'),('Hi!!!','vi','Dạ, tôi là chatbot AI'),
    ('xin chào','vi','Dạ, tôi là chatbot AI'),('chào bạn','vi','Dạ, tôi là chatbot AI'),
    ('hello','en','Hello! I am an AI chatbot')])
async def test_greeting_uses_router_without_search_or_task_agents(tmp_path,question,language,prefix):
    settings=Settings(runtime_dir=tmp_path)
    images=ImageStore(settings)
    external_calls=[]
    def no_search(request):
        external_calls.append('search')
        raise AssertionError('Greeting must not search external sources')
    async def greeting_router(**kwargs):
        assert kwargs['response_format'] is RouteDecision
        external_calls.append('router')
        return NS(choices=[NS(message=NS(parsed=RouteDecision(intent='out_of_scope',needs_research=False)))])
    async with httpx.AsyncClient(transport=httpx.MockTransport(no_search)) as client:
        resources=AppResources(images=images,http=client,openai=NS(beta=NS(chat=NS(completions=NS(parse=greeting_router)))))
        graph=build_workflow(settings,resources)
        state=await graph.ainvoke({'run_id':'greeting','request':AnalysisRequest(question=question,language=language),
            'image_ref':None,'issues':[],'started':time.monotonic()})
    result=state['result']
    assert result.status=='needs_input'
    assert result.answer.startswith(prefix)
    assert result.errors==[] and result.warnings==[]
    assert result.research is None and result.visual is None
    assert result.meta.agents_used==[]
    assert external_calls==['router']


async def test_greeting_prefix_does_not_hide_a_real_question(tmp_path):
    state=await run_graph(tmp_path,'Hi, explain attention in Transformers',openai=model_for_route(RouteDecision(intent='research')))
    assert state['result'].meta.agents_used==['research_agent']


@pytest.mark.parametrize('question', ['Kể một câu chuyện cười','Thời tiết hôm nay ra sao?',
    'Viết code website bán hàng','1 + 1 bằng mấy?'])
async def test_unrelated_requests_receive_scope_notice_without_search(tmp_path,question):
    state=await run_graph(tmp_path,question,openai=model_for_route(RouteDecision(intent='out_of_scope',needs_research=False)))
    assert state['result'].status=='needs_input'
    assert state['result'].answer.startswith('Dạ, tôi là chatbot AI')
    assert state['result'].meta.agents_used==[]
    assert state['result'].research is None


async def test_model_out_of_scope_route_cannot_be_forced_into_research(tmp_path):
    async def parse(**kwargs):
        assert kwargs['response_format'] is RouteDecision
        # An inconsistent model result must still stop before either agent.
        return NS(choices=[NS(message=NS(parsed=RouteDecision(intent='out_of_scope',needs_research=True,needs_visual=True,visual_tasks=['count'])))])
    state=await run_graph(tmp_path,'Cho mình một lời khuyên về cuối tuần',False,
        NS(beta=NS(chat=NS(completions=NS(parse=parse)))))
    assert state['result'].status=='needs_input'
    assert state['result'].meta.agents_used==[]
    assert not state['route'].needs_research and not state['route'].needs_visual


async def test_paper_topic_with_unrelated_keywords_stays_in_scope(tmp_path):
    state=await run_graph(tmp_path,'Tìm paper về dự báo thời tiết bằng Transformer',openai=model_for_route(RouteDecision(intent='research')))
    assert state['route'].intent=='research'
    assert state['result'].meta.agents_used==['research_agent']


async def test_weather_visible_in_an_image_is_an_image_analysis_request(tmp_path):
    state=await run_graph(tmp_path,'Thời tiết trong ảnh này như thế nào?',True,model_for_route(RouteDecision(intent='describe',needs_visual=True,needs_research=False,visual_tasks=['describe'])))
    assert state['route'].needs_visual
    assert state['route'].intent!='out_of_scope'


async def test_unrelated_question_is_not_allowed_just_because_an_image_exists(tmp_path):
    state=await run_graph(tmp_path,'Kể một câu chuyện cười',True,model_for_route(RouteDecision(intent='out_of_scope',needs_research=False)))
    assert state['result'].status=='needs_input'
    assert state['result'].visual is None
    assert state['result'].meta.agents_used==[]


async def test_vietnamese_hunger_is_not_treated_as_a_doi_research_request(tmp_path):
    state=await run_graph(tmp_path,'Tôi đói, nên ăn gì?',openai=model_for_route(RouteDecision(intent='out_of_scope',needs_research=False)))
    assert state['result'].status=='needs_input'
    assert state['result'].research is None
    assert state['result'].meta.agents_used==[]


@pytest.mark.parametrize('question',['Công thức nấu ăn trong ảnh này ghi gì?',
    'Viết code trong ảnh này thành văn bản'])
async def test_visible_image_text_is_not_rejected_as_general_cooking_or_coding(tmp_path,question):
    async def parse(**kwargs):
        if kwargs['response_format'] is RouteDecision:
            value=RouteDecision(intent='describe',needs_visual=True,needs_research=False,visual_tasks=['describe'])
        else:
            value=ImageDescription(description='Đây là nội dung nhìn thấy trong ảnh.',visible_text='Nội dung minh họa')
        return NS(choices=[NS(message=NS(parsed=value))])
    state=await run_graph(tmp_path,question,True,NS(beta=NS(chat=NS(completions=NS(parse=parse)))))
    assert state['result'].status=='completed'
    assert state['result'].meta.agents_used==['visual_agent']
    assert state['result'].visual.description.visible_text=='Nội dung minh họa'
