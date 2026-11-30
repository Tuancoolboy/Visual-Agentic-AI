"""Toàn bộ tool calling: Research (arXiv/Wikipedia), Visual (GPT/YOLO)."""
import asyncio
import base64
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
import time
from typing import Any, Literal, Type
import xml.etree.ElementTree as ET
from urllib.parse import urlparse
import httpx
from langchain_core.tools import BaseTool
from pydantic import BaseModel, Field
from PIL import Image, ImageDraw
from app.guardrails import GuardrailViolation, check_data, check_text
from app.observability import DISABLED
from app.prompting import prompt_messages
from app.schemas import ToolResult, ToolError, SourceDocument, ImageDescription, DetectionResult, Detection

_run_id: ContextVar[str] = ContextVar('tool_run_id', default='')
ALIASES = {'chó':'dog','dogs':'dog','con chó':'dog','mèo':'cat','cats':'cat','người':'person','people':'person','ô tô':'car','cars':'car','xe đạp':'bicycle','chim':'bird','birds':'bird','ghế':'chair','chairs':'chair','chai':'bottle','bottles':'bottle','cây':'tree'}


@contextmanager
def tool_context(run_id: str):
    """Nhiệm vụ: giới hạn quyền ảnh. Input: run ID backend. Output: context tự reset."""
    token = _run_id.set(run_id)
    try:
        yield
    finally:
        _run_id.reset(token)


class ArxivInput(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    limit: int = Field(default=3, ge=1, le=10)
    sort: Literal['relevance', 'submitted_date'] = 'relevance'


class WikipediaInput(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    language: Literal['vi','en'] = 'vi'
    limit: int = Field(default=2, ge=1, le=10)


class DescribeInput(BaseModel):
    image_id: str
    question: str
    language: Literal['vi','en'] = 'vi'


class CountInput(BaseModel):
    image_id: str
    target_class: str | None = None
    confidence: float = Field(default=.60, ge=0, le=1)
    iou: float = Field(default=.45, ge=0, le=1)


class RegisteredTool(BaseTool):
    handler: Any = Field(exclude=True)
    args_schema: Type[BaseModel]
    telemetry: Any = Field(default=None,exclude=True)

    def _run(self, **kwargs):
        """Nhiệm vụ: adapter sync. Input: args schema. Output: ToolResult."""
        return asyncio.run(self._arun(**kwargs))

    async def _arun(self, **kwargs):
        telemetry=self.telemetry or DISABLED
        with telemetry.observation(self.name.replace('_','-'),as_type='tool') as observation:
            result=await self._call_guarded(**kwargs)
            # Retrieved source text is untrusted until the Research Agent screens it.
            observation.update(metadata={'status':result.status})
            return result

    async def _call_guarded(self, **kwargs):
        """Nhiệm vụ: gọi handler. Input: args schema. Output: ToolResult hoặc lỗi an toàn."""
        try:
            return await self.handler(**kwargs)
        except asyncio.CancelledError:
            raise
        except GuardrailViolation as exc:
            return ToolResult(status='error',error=ToolError(code=exc.code,component='guardrails',message=exc.message(kwargs.get('language','vi')),retryable=False))
        except Exception:
            return ToolResult(status='error', error=ToolError(code='TOOL_FAILED',component=self.name,message='Tool không thể xử lý yêu cầu này.',retryable=True))


def build_tools(settings, resources) -> dict[str, list[BaseTool]]:
    """Nhiệm vụ: khởi tạo tất cả tools.
    Input: settings và tài nguyên HTTP/OpenAI/YOLO/ảnh.
    Output: hai nhóm research/visual chứa bốn BaseTool.
    """
    telemetry=resources.telemetry or DISABLED
    # SHARED HELPERS
    def fail(component, code, message, retryable=False):
        """Nhiệm vụ: chuẩn hóa lỗi. Input: mã và thông báo. Output: ToolResult lỗi."""
        return ToolResult(status='error', error=ToolError(code=code,component=component,message=message,retryable=retryable))

    async def request_cached(provider, url, params):
        """Nhiệm vụ: HTTP cache/retry/deadline. Input: provider, URL, params. Output: Response."""
        key = (url,tuple(sorted((k,str(v)) for k,v in params.items())))
        cached = resources.cache.get(key)
        if cached and time.monotonic()-cached[0] < 3600: return cached[1]
        async with asyncio.timeout(settings.tool_timeout_seconds):
            for attempt in range(settings.max_retries+1):
                try:
                    if provider == 'arxiv':
                        async with resources.arxiv_lock:
                            delay=max(0,3-(time.monotonic()-resources.arxiv_last))
                            if delay: await asyncio.sleep(delay)
                            resources.arxiv_last=time.monotonic()
                            response=await resources.http.get(url,params=params,headers={'User-Agent':settings.wikimedia_user_agent})
                    else:
                        response=await resources.http.get(url,params=params,headers={'User-Agent':settings.wikimedia_user_agent})
                    response.raise_for_status()
                    if len(resources.cache)>=128: resources.cache.pop(next(iter(resources.cache)))
                    resources.cache[key]=(time.monotonic(),response)
                    return response
                except (httpx.TimeoutException,httpx.TransportError,httpx.HTTPStatusError) as exc:
                    retryable=not isinstance(exc,httpx.HTTPStatusError) or exc.response.status_code in {429,500,502,503,504}
                    if not retryable or attempt>=settings.max_retries: raise
                    delay=exc.response.headers.get('Retry-After','') if isinstance(exc,httpx.HTTPStatusError) else ''
                    await asyncio.sleep(float(delay) if delay.isdigit() else 2**attempt)

    def encode_image(image):
        """Nhiệm vụ: encode ảnh. Input: ImageRef đã kiểm tra. Output: data URL base64 tạm thời."""
        return f'data:{image.mime};base64,{base64.b64encode(image.path.read_bytes()).decode("ascii")}'

    # RESEARCH TOOLS
    async def search_arxiv(query, limit=3, sort='relevance'):
        """Nhiệm vụ: tìm arXiv. Input: query/limit/sort. Output: ToolResult nguồn và abstract."""
        check_text(query)
        try:
            response=await request_cached('arxiv','https://export.arxiv.org/api/query',{'search_query':f'all:{query}','max_results':limit,'sortBy':'submittedDate' if sort=='submitted_date' else 'relevance','sortOrder':'descending'})
            root=ET.fromstring(response.text)
            ns={'a':'http://www.w3.org/2005/Atom'}
            sources,seen=[],set()
            for entry in root.findall('a:entry',ns):
                url=entry.findtext('a:id','',ns).replace('http://','https://')
                if urlparse(url).netloc!='arxiv.org' or '/abs/' not in url or url in seen: continue
                seen.add(url)
                sources.append(SourceDocument(provider='arxiv',title=' '.join(entry.findtext('a:title','',ns).split()),url=url,excerpt=' '.join(entry.findtext('a:summary','',ns).split())[:5000],retrieved_at=datetime.now(timezone.utc).isoformat(),authors=[a.findtext('a:name','',ns) for a in entry.findall('a:author',ns)],published_at=entry.findtext('a:published',None,ns),updated_at=entry.findtext('a:updated',None,ns),pdf_url=url.replace('/abs/','/pdf/'),language='en'))
            return ToolResult(status='ok' if sources else 'empty',data=sources)
        except Exception:
            return fail('arxiv','SOURCE_UNAVAILABLE','Không truy cập được arXiv lúc này.',True)

    async def search_wikipedia(query, language='vi', limit=2):
        """Nhiệm vụ: tìm Wikipedia. Input: query/language/limit. Output: ToolResult nguồn có page ID."""
        check_text(query)
        try:
            response=await request_cached('wikipedia',f'https://{language}.wikipedia.org/w/api.php',{'action':'query','format':'json','generator':'search','gsrsearch':query,'gsrlimit':limit,'prop':'extracts|info','exintro':1,'explaintext':1,'inprop':'url','redirects':1})
            payload=response.json()
            if 'error' in payload: raise ValueError('API error')
            pages=payload.get('query',{}).get('pages',{})
            sources=[]
            for page in sorted(pages.values(),key=lambda p:p.get('index',0)):
                url=page.get('fullurl','')
                if page.get('pageid',-1)<0 or urlparse(url).netloc!=f'{language}.wikipedia.org': continue
                sources.append(SourceDocument(provider='wikipedia',title=page['title'],url=url,excerpt=page.get('extract','')[:5000],retrieved_at=datetime.now(timezone.utc).isoformat(),page_id=page['pageid'],language=language))
            return ToolResult(status='ok' if sources else 'empty',data=sources)
        except Exception:
            return fail('wikipedia','SOURCE_UNAVAILABLE','Không truy cập được Wikipedia lúc này.',True)

    # VISUAL TOOLS
    async def describe_image(image_id, question, language='vi'):
        """Nhiệm vụ: đọc ảnh qua GPT. Input: image ID/câu hỏi/ngôn ngữ. Output: ImageDescription, không base64."""
        try: image=resources.images.resolve(_run_id.get(),image_id)
        except GuardrailViolation:
            raise
        except Exception: return fail('vision','IMAGE_NOT_FOUND','Không tìm thấy ảnh thuộc yêu cầu này.')
        check_text(question)
        await resources.images.screen_image(image)
        if resources.openai is None: return fail('vision','OPENAI_NOT_CONFIGURED','Chưa cấu hình OPENAI_API_KEY trong backend/.env.')
        try:
            with telemetry.observation('describe-image',as_type='generation',model=settings.vision_model,input={'question':question,'has_image':True},metadata={'few_shot_examples':3}) as observation:
                async with asyncio.timeout(settings.tool_timeout_seconds):
                    output=await resources.openai.beta.chat.completions.parse(model=settings.vision_model,response_format=ImageDescription,messages=prompt_messages('visual',[{'type':'text','text':question},{'type':'image_url','image_url':{'url':encode_image(image),'detail':'auto'}}],language=language))
                observation.generation(None,output)
                parsed=output.choices[0].message.parsed
                if parsed is None: raise ValueError('refused')
                check_data(parsed)
                observation.output(parsed)
                return ToolResult(status='ok',data=parsed)
        except GuardrailViolation:
            raise
        except Exception: return fail('vision','VISION_UNAVAILABLE','Không đọc được ảnh qua OpenAI. Kiểm tra key, quota hoặc thử lại.',True)

    async def count_objects(image_id, target_class=None, confidence=.60, iou=.45):
        """Nhiệm vụ: detect và đếm YOLO. Input: image ID/lớp/ngưỡng. Output: DetectionResult kèm ảnh bounding box."""
        try: image=resources.images.resolve(_run_id.get(),image_id)
        except Exception: return fail('yolo','IMAGE_NOT_FOUND','Không tìm thấy ảnh thuộc yêu cầu này.')
        await resources.images.screen_image(image)
        if target_class: check_text(target_class)
        detector=resources.yolo
        if detector is None: return fail('yolo','YOLO_NOT_READY','YOLO chưa sẵn sàng. Kiểm tra cấu hình provider theo README.')
        target=ALIASES.get(target_class.lower().strip(),target_class.lower().strip()) if target_class else None
        names=detector.names
        supported=set(names.values() if isinstance(names,dict) else names)
        if target and target not in supported: return fail('yolo','UNSUPPORTED_CLASS',f'YOLO không hỗ trợ lớp “{target}”; không thể đưa ra số đếm.')

        def annotate(detections, model):
            """Draw validated detections locally and preserve run-scoped image storage."""
            counting,filtered={},[]
            with Image.open(image.path) as original: annotated=original.convert('RGB')
            draw=ImageDraw.Draw(annotated)
            for detection in detections:
                label,score,coords=detection.class_name,detection.confidence,detection.bbox_xyxy
                if score<confidence or (target and label!=target): continue
                filtered.append(detection)
                counting[label]=counting.get(label,0)+1
                draw.rectangle(coords,outline='#2978ff',width=3)
                draw.text((coords[0]+3,coords[1]+3),f'{label} {score:.2f}',fill='white',stroke_width=2,stroke_fill='#153260')
            ref=resources.images.save_image(image.run_id,annotated)
            return DetectionResult(counting=counting,target_class=target,target_count=counting.get(target,0) if target else None,detections=filtered,annotated_image_id=ref.id,model=model,confidence_threshold=confidence,iou_threshold=iou)

        def detect_sync():
            """Keep existing local inference outside the event loop."""
            if settings.yolo_provider=='onnx':
                detections=resources.yolo.predict_detections(image.path,conf=confidence,iou=iou)
                return annotate(detections,settings.yolo_model_path.name)
            outputs=resources.yolo.predict(source=str(image.path),conf=confidence,iou=iou,verbose=False)
            detections=[]
            for result in outputs:
                for box in result.boxes:
                    label=names[int(box.cls[0])]; score=float(box.conf[0])
                    coords=[float(v) for v in box.xyxy[0]]
                    detections.append(Detection(class_name=label,confidence=score,bbox_xyxy=coords))
            return annotate(detections,settings.yolo_model_path.name)

        async def protected_inference():
            """Nhiệm vụ: giữ khóa đến thread xong. Input: closure inference. Output: detection."""
            async with resources.inference_lock:
                return await asyncio.to_thread(detect_sync)

        resources.inference_task=asyncio.create_task(protected_inference())
        try:
            async with asyncio.timeout(settings.tool_timeout_seconds): return ToolResult(status='ok',data=await asyncio.shield(resources.inference_task))
        except TimeoutError: return fail('yolo','YOLO_TIMEOUT','YOLO xử lý quá lâu; hãy thử ảnh nhỏ hơn.',True)

    return {'research':[
        RegisteredTool(name='search_arxiv',description='Search arXiv metadata and abstracts.',args_schema=ArxivInput,handler=search_arxiv,telemetry=telemetry),
        RegisteredTool(name='search_wikipedia',description='Find Wikipedia pages and introductory extracts.',args_schema=WikipediaInput,handler=search_wikipedia,telemetry=telemetry)
    ],'visual':[
        RegisteredTool(name='describe_image',description='Describe image content using GPT-4o mini; not exact counting.',args_schema=DescribeInput,handler=describe_image,telemetry=telemetry),
        RegisteredTool(name='count_objects',description='Count supported object classes using YOLO and return boxes.',args_schema=CountInput,handler=count_objects,telemetry=telemetry)
    ]}
