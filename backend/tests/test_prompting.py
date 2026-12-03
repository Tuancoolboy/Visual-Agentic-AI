import json
import time
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import httpx
from app.config import Settings
from app.schemas import AppResources, AnalysisRequest, Claim, ImageDescription, ResearchDraft, RouteDecision
from app.services.images import ImageStore
from app.tools import build_tools, tool_context
from app.workflow import build_workflow
from tests.test_images import png


async def test_router_and_research_receive_three_few_shot_pairs_and_live_input(tmp_path):
    seen = {}
    async def parse(**kwargs):
        schema = kwargs['response_format']
        seen[schema] = kwargs['messages']
        value = RouteDecision(intent='research',research_query='live-topic') if schema is RouteDecision else ResearchDraft(claims=[Claim(text='Dạ, nghiên cứu này mô tả chủ đề đang tìm.', source_ids=['S1'])], limitations=[])
        return NS(choices=[NS(message=NS(parsed=value))])
    def handler(request):
        return httpx.Response(200, json={'query': {'pages': {'1': {'pageid': 1, 'title': 'Live source', 'extract': 'Live evidence.', 'fullurl': 'https://vi.wikipedia.org/wiki/Live'}}}})
    settings = Settings(runtime_dir=tmp_path)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resources = AppResources(images=ImageStore(settings), http=client, openai=NS(beta=NS(chat=NS(completions=NS(parse=parse)))))
        graph = build_workflow(settings, resources)
        state = await graph.ainvoke({'run_id': 'live', 'request': AnalysisRequest(question='Tìm bài báo live-topic', sources=['wikipedia']), 'image_ref': None, 'issues': [], 'started': time.monotonic()})
    for schema in (RouteDecision, ResearchDraft):
        messages = seen[schema]
        assert [message['role'] for message in messages] == ['system', 'user', 'assistant', 'user', 'assistant', 'user', 'assistant', 'user']
        for index in (2, 4, 6):
            schema.model_validate_json(messages[index]['content'])
        assert json.loads(messages[-1]['content'])['question'] == 'Tìm bài báo live-topic'
    live_sources = json.loads(seen[ResearchDraft][-1]['content'])['sources']
    assert [source['id'] for source in live_sources] == ['S1']
    for index in (1, 3, 5):
        example = json.loads(seen[ResearchDraft][index]['content'])
        answer = ResearchDraft.model_validate_json(seen[ResearchDraft][index + 1]['content'])
        assert answer.claims
        assert all(set(claim.source_ids) <= {source['id'] for source in example['sources']} for claim in answer.claims)
    assert 'Dạ,' in state['result'].answer
    assert '[S1]' in state['result'].answer
    assert 'EX_' not in state['result'].answer


async def test_vision_receives_three_real_image_demonstrations_before_current_image(tmp_path):
    settings = Settings(runtime_dir=tmp_path)
    images = ImageStore(settings)
    image = images.normalize_image(png(), 'image/png', 'live')
    parse = AsyncMock(return_value=NS(choices=[NS(message=NS(parsed=ImageDescription(description='Dạ, đây là ảnh hiện tại.')))]))
    resources = AppResources(images=images, http=None, openai=NS(beta=NS(chat=NS(completions=NS(parse=parse)))))
    with tool_context('live'):
        result = await build_tools(settings, resources)['visual'][0].ainvoke({'image_id': image.id, 'question': 'Mô tả màu sắc ảnh hiện tại', 'language': 'vi'})
    assert result.status == 'ok'
    messages = parse.call_args.kwargs['messages']
    assert [message['role'] for message in messages] == ['system', 'user', 'assistant', 'user', 'assistant', 'user', 'assistant', 'user']
    assert 'vi' in messages[0]['content']
    for index in (1, 3, 5):
        assert messages[index]['content'][1]['image_url']['url'].startswith('data:image/')
        ImageDescription.model_validate_json(messages[index + 1]['content'])
    assert messages[-1]['content'][0]['text'] == 'Mô tả màu sắc ảnh hiện tại'
    assert messages[-1]['content'][1]['image_url']['url'] != messages[1]['content'][1]['image_url']['url']
    assert 'base64' not in result.model_dump_json()


def test_example_messages_and_live_requests_do_not_leak_between_calls():
    from app.prompting import prompt_messages
    first = prompt_messages('visual', [{'type': 'text', 'text': 'private first question'}], language='en')
    original_example = first[2]['content']
    first[2]['content'] = 'mutated response'
    first[1]['content'][0]['text'] = 'mutated example'
    second = prompt_messages('visual', [{'type': 'text', 'text': 'second question'}], language='vi')
    assert second[2]['content'] == original_example
    assert second[1]['content'][0]['text'] != 'mutated example'
    assert 'private first question' not in json.dumps(second)
    assert 'For the final request, answer in vi.' in second[0]['content']
    assert 'For the final request, answer in en.' not in second[0]['content']
