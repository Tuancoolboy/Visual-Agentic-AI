import asyncio
from contextlib import asynccontextmanager, suppress
import time
import os
import httpx
from openai import AsyncOpenAI
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import Settings
from app.observability import build_telemetry
from app.schemas import AppResources
from app.services.images import ImageStore
from app.services.runs import RunStore
from app.services.quota import DailyQuota
from app.api.runs import router
from app.workflow import build_workflow


class UploadLimitMiddleware:
    def __init__(self, app, max_bytes):
        """Nhiệm vụ: giới hạn body trước multipart parser. Input: ASGI app/byte cap. Output: middleware."""
        self.app, self.max_bytes = app, max_bytes

    async def __call__(self, scope, receive, send):
        """Nhiệm vụ: chặn upload quá lớn kể cả chunked.
        Input: ASGI request stream.
        Output: 413 sớm hoặc chuyển body có giới hạn cho FastAPI.
        """
        if scope['type'] != 'http' or scope.get('method') != 'POST' or scope.get('path') != '/api/runs':
            return await self.app(scope, receive, send)
        headers = dict(scope.get('headers', []))
        length = headers.get(b'content-length', b'')
        if length.isdigit() and int(length) > self.max_bytes:
            return await JSONResponse({'detail': 'Upload vượt giới hạn cho phép.'}, status_code=413)(scope, receive, send)
        chunks, size = [], 0
        while True:
            message = await receive()
            if message['type'] == 'http.disconnect':
                return
            size += len(message.get('body', b''))
            if size > self.max_bytes:
                return await JSONResponse({'detail': 'Upload vượt giới hạn cho phép.'}, status_code=413)(scope, receive, send)
            chunks.append(message.get('body', b''))
            if not message.get('more_body', False):
                break
        delivered = False

        async def limited_receive():
            """Nhiệm vụ: phát body đã giới hạn. Input: không. Output: một ASGI body hữu hạn."""
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {'type': 'http.request', 'body': b''.join(chunks), 'more_body': False}

        return await self.app(scope, limited_receive, send)


def create_app(settings: Settings | None = None, load_yolo: bool = True):
    """Nhiệm vụ: dựng ứng dụng backend.
    Input: Settings tùy chọn, cờ nạp YOLO dùng cho test.
    Output: FastAPI app với lifecycle quản lý tài nguyên.
    """
    config=settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        """Nhiệm vụ: mở/đóng clients và model. Input: FastAPI app. Output: tài nguyên trong app.state."""
        http=httpx.AsyncClient(timeout=config.tool_timeout_seconds,follow_redirects=False)
        openai=AsyncOpenAI(api_key=config.openai_api_key,timeout=config.tool_timeout_seconds,max_retries=config.max_retries) if config.openai_api_key else None
        images=ImageStore(config,safety_client=openai)
        images.cleanup_orphans()
        resources=AppResources(images=images,http=http,openai=openai,telemetry=build_telemetry(config))
        if load_yolo and config.yolo_model_path.is_file():
            try:
                if config.yolo_provider=='onnx':
                    from app.onnx_yolo import OnnxYolo
                    resources.yolo=await asyncio.to_thread(OnnxYolo,config.yolo_model_path)
                else:
                    os.environ.setdefault('YOLO_CONFIG_DIR', str(config.runtime_dir.resolve() / 'ultralytics'))
                    os.environ.setdefault('MPLCONFIGDIR', str(config.runtime_dir.resolve() / 'matplotlib'))
                    from ultralytics import YOLO
                    resources.yolo=await asyncio.to_thread(YOLO,str(config.yolo_model_path))
            except Exception:
                resources.yolo_error='Không nạp được YOLO; kiểm tra dependency và weight.'
        else:
            resources.yolo_error='Chưa có weight YOLO. Làm theo README để cài đặt.'
        app.state.quota=DailyQuota(config.runtime_dir/'daily-quota.sqlite3',config.daily_prompt_limit,config.quota_timezone)
        store=RunStore(config,images)
        store.resources=resources
        store.graph=build_workflow(config,resources)
        app.state.settings=config; app.state.images=images; app.state.runs=store; app.state.resources=resources

        async def cleanup_loop():
            """Nhiệm vụ: dọn TTL định kỳ. Input: store trong closure. Output: dọn mỗi 30 giây."""
            while True:
                await asyncio.sleep(30)
                store.cleanup_expired_runs(time.time())

        cleanup=asyncio.create_task(cleanup_loop())
        try:
            yield
        finally:
            cleanup.cancel()
            with suppress(asyncio.CancelledError): await cleanup
            for task in list(store.tasks): task.cancel()
            await asyncio.gather(*store.tasks,return_exceptions=True)
            if resources.inference_task:
                with suppress(Exception): await resources.inference_task
            await asyncio.to_thread(resources.telemetry.shutdown)
            await http.aclose()
            if openai: await openai.close()

    app=FastAPI(title='Lens Research & Visual',version='0.1.0',lifespan=lifespan)
    app.add_middleware(UploadLimitMiddleware, max_bytes=config.max_upload_bytes + 65536)
    app.add_middleware(CORSMiddleware,allow_origins=config.allowed_origins,allow_methods=['GET','POST'],allow_headers=['Content-Type'])
    app.include_router(router)

    @app.get('/api/health')
    async def health():
        """Nhiệm vụ: kiểm tra liveness. Input: không. Output: trạng thái tiến trình."""
        return {'status':'ok'}

    @app.get('/api/ready')
    async def ready():
        """Nhiệm vụ: kiểm tra cấu hình. Input: tài nguyên app. Output: readiness từng tính năng, không lộ key."""
        res=app.state.resources
        checks={'openai':res.openai is not None,'yolo':res.yolo is not None}
        ok=all(checks.values())
        return JSONResponse({'ready':ok,'checks':checks,'details':{'openai':None if checks['openai'] else 'Thêm OPENAI_API_KEY trong backend/.env.','yolo':res.yolo_error}},status_code=200 if ok else 503)

    return app


app=create_app()
