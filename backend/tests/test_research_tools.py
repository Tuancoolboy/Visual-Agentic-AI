import httpx
from app.config import Settings
from app.schemas import AppResources
from app.tools import build_tools

ATOM='''<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/1234.5678v1</id><title>Test Paper</title><summary>Abstract here</summary><published>2025-01-01T00:00:00Z</published><updated>2025-02-01T00:00:00Z</updated><author><name>Alice</name></author><link title="pdf" href="http://arxiv.org/pdf/1234.5678v1"/></entry></feed>'''


async def test_arxiv_atom_and_safe_query(tmp_path):
    seen=[]
    def handler(req):
        seen.append(req)
        return httpx.Response(200,text=ATOM)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        tool=build_tools(Settings(runtime_dir=tmp_path),AppResources(images=None,http=client))['research'][0]
        result=await tool.ainvoke({'query':'rope & vision','limit':3})
    assert result.status=='ok'
    assert result.data[0].authors==['Alice']
    assert result.data[0].url=='https://arxiv.org/abs/1234.5678v1'
    assert seen[0].url.params['search_query']=='all:rope & vision'


async def test_wikipedia_extracts_and_empty(tmp_path):
    def handler(req):
        if req.url.params.get('gsrsearch')=='missing':
            return httpx.Response(200,json={'query':{'pages':{}}})
        return httpx.Response(200,json={'query':{'pages':{'1':{'pageid':1,'title':'Dog','extract':'Visible facts','fullurl':'https://en.wikipedia.org/wiki/Dog'}}}})
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        tool=build_tools(Settings(runtime_dir=tmp_path),AppResources(images=None,http=client))['research'][1]
        ok=await tool.ainvoke({'query':'dog','language':'en'})
        empty=await tool.ainvoke({'query':'missing','language':'en'})
    assert ok.data[0].page_id==1
    assert empty.status=='empty' and empty.data==[]


async def test_timeout_not_empty(tmp_path):
    def handler(req): raise httpx.ReadTimeout('private provider details')
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        tool=build_tools(Settings(runtime_dir=tmp_path,max_retries=0),AppResources(images=None,http=client))['research'][1]
        result=await tool.ainvoke({'query':'dog'})
    assert result.status=='error'
    assert result.error.retryable
    assert 'private' not in result.error.message
