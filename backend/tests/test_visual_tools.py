import asyncio
from types import SimpleNamespace as NS
from unittest.mock import AsyncMock
import pytest
from app.config import Settings
from app.schemas import AppResources, ImageDescription
from app.services.images import ImageStore
from app.tools import build_tools, tool_context
from tests.test_images import png


def resources(tmp_path):
    settings = Settings(runtime_dir=tmp_path, openai_api_key='test')
    images = ImageStore(settings)
    image = images.normalize_image(png(), 'image/png', 'r')
    return settings, image, AppResources(images=images, http=None)


async def test_vision_payload_and_scope(tmp_path):
    settings, image, res = resources(tmp_path)
    parse = AsyncMock(return_value=NS(choices=[NS(message=NS(parsed=ImageDescription(description='two dogs')))]))
    res.openai = NS(beta=NS(chat=NS(completions=NS(parse=parse))))
    tools = build_tools(settings, res)
    assert set(tools) == {'visual', 'research'}
    with tool_context('r'):
        result = await tools['visual'][0].ainvoke({'image_id': image.id, 'question': 'What color?', 'language': 'en'})
    assert result.status == 'ok'
    content = parse.call_args.kwargs['messages'][-1]['content']
    assert content[0]['text'] == 'What color?'
    assert content[1]['image_url']['url'].startswith('data:image/jpeg;base64,')
    assert 'base64' not in result.model_dump_json()
    with tool_context('wrong-run'):
        bad = await tools['visual'][0].ainvoke({'image_id': image.id, 'question': 'x'})
    assert bad.status == 'error'


async def test_count_filtered_and_unsupported(tmp_path):
    settings, image, res = resources(tmp_path)
    boxes = [NS(cls=[0],conf=[.91],xyxy=[[1,2,20,30]]), NS(cls=[0],conf=[.88],xyxy=[[21,2,40,30]]), NS(cls=[1],conf=[.9],xyxy=[[41,2,60,30]]), NS(cls=[0],conf=[.1],xyxy=[[61,2,80,30]])]
    res.yolo = NS(names={0:'dog',1:'cat'},predict=lambda **kwargs:[NS(boxes=boxes)])
    tool = build_tools(settings,res)['visual'][1]
    with tool_context('r'):
        found = await tool.ainvoke({'image_id':image.id,'target_class':'chó'})
        unsupported = await tool.ainvoke({'image_id':image.id,'target_class':'dragon'})
    assert found.data.target_count == 2
    assert found.data.counting == {'dog':2}
    assert found.data.annotated_image_id
    assert unsupported.error.code == 'UNSUPPORTED_CLASS'
    res.yolo = NS(names={0:'dog'},predict=lambda **kwargs:[NS(boxes=[])])
    with tool_context('r'):
        empty = await tool.ainvoke({'image_id':image.id,'target_class':'dog'})
    assert empty.data.target_count == 0


async def test_inference_lock_survives_cancel(tmp_path):
    import threading
    settings,image,res = resources(tmp_path)
    started, release = threading.Event(), threading.Event()
    def predict(**kwargs):
        started.set()
        release.wait(3)
        return [NS(boxes=[])]
    res.yolo = NS(names={0:'dog'},predict=predict)
    tool = build_tools(settings,res)['visual'][1]
    with tool_context('r'):
        task = asyncio.create_task(tool.ainvoke({'image_id':image.id,'target_class':'dog'}))
    for _ in range(100):
        if started.is_set(): break
        await asyncio.sleep(.01)
    task.cancel()
    with pytest.raises(asyncio.CancelledError): await task
    assert res.inference_lock.locked()
    release.set()
    await res.inference_task
    assert not res.inference_lock.locked()
