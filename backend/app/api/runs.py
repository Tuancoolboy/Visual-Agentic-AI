from uuid import uuid4
from datetime import datetime, timezone
import math
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import ValidationError
from starlette.datastructures import UploadFile
from app.guardrails import GuardrailViolation, check_text
from app.schemas import AnalysisRequest, RunSnapshot, RunAccepted, DailyUsage
from app.services.quota import DailyLimitExceeded

router=APIRouter(prefix='/api')


@router.post('/runs',status_code=202,response_model=RunAccepted,responses={429:{'description':'Daily prompt limit reached, or another run is active. Daily quota response includes code, usage and Retry-After.'},400:{'description':'Input guardrail blocked personal data, prompt injection, sexual or violent image content; detail contains safe code and message.'},503:{'description':'OCR or vision-LLM safety screening unavailable or inconclusive; image rejected before task agents.'}},openapi_extra={
    'requestBody': {'required': True, 'content': {'multipart/form-data': {'schema': {
        'type': 'object', 'required': ['question'], 'additionalProperties': False,
        'properties': {
            'question': {'type': 'string', 'minLength': 1, 'maxLength': 4000},
            'image': {'type': 'string', 'format': 'binary', 'description': 'JPEG/PNG/WebP, max 10 MiB, 20 MP'},
            'language': {'type': 'string', 'enum': ['vi', 'en'], 'default': 'vi'},
            'sources': {'type': 'string', 'default': 'arxiv,wikipedia', 'description': 'Comma-separated: arxiv,wikipedia'}
        }
    }}}}
})
async def create_run(request: Request):
    """Nhiệm vụ: nhận câu hỏi/ảnh và lên lịch chạy.
    Input: multipart question, image?, language?, sources?.
    Output: run ID và poll URL; lỗi 4xx nếu dữ liệu sai.
    """
    store=request.app.state.runs
    store.assert_available()
    form=await request.form(max_files=1,max_fields=4,max_part_size=16384)
    image=None
    run_id=uuid4().hex
    handed_off=False
    reserved=False
    try:
        allowed={'question','image','language','sources'}
        if set(form.keys())-allowed: raise HTTPException(422,'Trường không hỗ trợ; chỉ nhận question, image, language và sources.')
        if any(len(form.getlist(k))!=1 for k in form.keys()): raise HTTPException(422,'Không hỗ trợ trường trùng lặp.')
        question=form.get('question','')
        language=form.get('language','vi')
        source_str=form.get('sources','arxiv,wikipedia')
        if not all(isinstance(x,str) for x in [question,language,source_str]): raise HTTPException(422,'Các trường văn bản không hợp lệ.')
        try:
            payload=AnalysisRequest(question=question,language=language,sources=list(dict.fromkeys(source_str.split(','))))
        except ValidationError:
            raise HTTPException(422,'Câu hỏi phải có 1–4.000 ký tự; ngôn ngữ vi/en; nguồn arxiv/wikipedia.') from None
        check_text(payload.question)
        available=request.app.state.quota.status()
        if available.remaining == 0:
            raise DailyLimitExceeded(available)
        upload=form.get('image')
        if upload is not None:
            if not isinstance(upload,UploadFile): raise HTTPException(422,'image phải là tệp upload.')
            raw=await upload.read(request.app.state.settings.max_upload_bytes+1)
            image=request.app.state.images.normalize_image(raw,upload.content_type or '',run_id)
            await request.app.state.images.screen_image(image)
        store.assert_available()
        usage=request.app.state.quota.consume(run_id)
        reserved=True
        snapshot=store.create_run(payload,image,run_id)
        store.schedule(snapshot.run_id)
        handed_off=True
        return {'run_id':snapshot.run_id,'status':snapshot.status,'poll_url':f'/api/runs/{snapshot.run_id}','usage':usage}
    except DailyLimitExceeded as exc:
        reset=datetime.fromisoformat(exc.usage.resets_at)
        retry=max(1,math.ceil((reset-datetime.now(timezone.utc)).total_seconds()))
        message=f'Dạ, bạn đã dùng hết {exc.usage.limit} câu hỏi hôm nay. Hạn mức sẽ đặt lại lúc 00:00 ({exc.usage.timezone}).' if language=='vi' else f'You have used all {exc.usage.limit} prompts for today. Your allowance resets at midnight ({exc.usage.timezone}).'
        raise HTTPException(429,detail={'code':'DAILY_PROMPT_LIMIT','message':message,'usage':exc.usage.model_dump()},headers={'Retry-After':str(retry)}) from None
    except GuardrailViolation as exc:
        raise HTTPException(503 if exc.code == 'GUARDRAIL_UNAVAILABLE' else 400, detail={'code': exc.code, 'message': exc.message(language if language in {'vi','en'} else 'vi')}) from None
    finally:
        try:
            if not handed_off:
                request.app.state.images.delete_run(run_id)
                if reserved:
                    request.app.state.quota.refund(run_id)
                    store.runs.pop(run_id,None)
                    store.inputs.pop(run_id,None)
        finally:
            await form.close()


@router.get('/usage',response_model=DailyUsage)
async def get_usage(request: Request):
    """Return the persistent allowance for the single local member; client IDs are not trusted."""
    return JSONResponse(request.app.state.quota.status().model_dump(),headers={'Cache-Control':'no-store'})


@router.get('/runs/{run_id}',response_model=RunSnapshot)
async def get_run(run_id: str,request: Request):
    """Nhiệm vụ: đọc tiến trình. Input: run ID. Output: RunSnapshot hoặc 404."""
    return request.app.state.runs.get_run(run_id)


@router.get('/runs/{run_id}/images/{image_id}')
async def get_run_image(run_id: str,image_id: str,request: Request):
    """Nhiệm vụ: trả ảnh thuộc run. Input: run/image IDs. Output: JPEG hoặc 404."""
    request.app.state.runs.get_run(run_id)
    ref=request.app.state.images.resolve(run_id,image_id)
    return FileResponse(ref.path,media_type=ref.mime,headers={'Cache-Control':'private, no-store','X-Content-Type-Options':'nosniff'})
