import asyncio
import time
from datetime import datetime, timezone
from uuid import uuid4
from fastapi import HTTPException
from app.observability import DISABLED
from app.guardrails import GuardrailViolation, check_data, check_text
from app.schemas import AnalysisRequest, ImageRef, RunSnapshot, ProgressEvent, ToolError, AnalysisResult


def utc_now() -> str:
    """Nhiệm vụ: ghi thời điểm UTC. Input: không. Output: ISO timestamp."""
    return datetime.now(timezone.utc).isoformat()


class RunStore:
    def __init__(self, settings, images):
        """Nhiệm vụ: tạo run store. Input: settings, ImageStore. Output: store một process."""
        self.settings, self.images = settings, images
        self.runs = {}
        self.inputs = {}
        self.finished = {}
        self.tasks = set()
        self.graph = None
        self.resources = None

    def assert_available(self):
        """Nhiệm vụ: giới hạn một run/inference. Input: trạng thái store. Output: None hoặc 429."""
        if any(r.status in {'queued', 'running'} for r in self.runs.values()) or (self.resources and self.resources.inference_lock.locked()):
            raise HTTPException(429, 'Đang xử lý yêu cầu khác, vui lòng thử lại.', headers={'Retry-After': '2'})

    def create_run(self, request: AnalysisRequest, image: ImageRef | None, run_id: str | None = None) -> RunSnapshot:
        """Nhiệm vụ: tạo run. Input: request, ảnh, ID tùy chọn. Output: RunSnapshot queued."""
        check_text(request.question)
        self.assert_available()
        rid = run_id or uuid4().hex
        snapshot = RunSnapshot(run_id=rid, created_at=utc_now(), updated_at=utc_now())
        self.runs[rid] = snapshot
        self.inputs[rid] = (request, image)
        return snapshot

    def get_run(self, run_id: str) -> RunSnapshot:
        """Nhiệm vụ: đọc run. Input: ID. Output: snapshot hoặc 404."""
        self.cleanup_expired_runs(time.time())
        if run_id not in self.runs:
            raise HTTPException(404, 'RUN_NOT_FOUND')
        return self.runs[run_id]

    def schedule(self, run_id: str):
        """Nhiệm vụ: chạy nền. Input: run ID. Output: task được giữ reference đến khi xong."""
        task = asyncio.create_task(self.execute_run(run_id))
        self.tasks.add(task)
        task.add_done_callback(self.tasks.discard)

    async def execute_run(self, run_id: str):
        """Trace one accepted prompt; observability is optional and never controls run success."""
        telemetry=getattr(self.resources,'telemetry',None) or DISABLED
        request,image=self.inputs[run_id]
        with telemetry.observation('lens-request',run_id=run_id,input={'question':request.question,'has_image':image is not None},metadata={'run_id':run_id,'language':request.language,'member':'local-member'}) as observation:
            try:
                await self._execute_run(run_id)
            finally:
                telemetry.finish(self.runs[run_id],observation)

    async def _execute_run(self, run_id: str):
        """Nhiệm vụ: chạy graph và lưu tiến trình.
        Input: run ID có request đã xác thực.
        Output: cập nhật snapshot, lỗi an toàn và TTL.
        """
        snapshot = self.runs[run_id]
        request, image = self.inputs[run_id]
        snapshot.status = 'running'
        completed_nodes = {}
        labels = {'route': 'Đang xác định yêu cầu', 'visual_agent': 'Đã phân tích ảnh', 'research_agent': 'Đã tìm tài liệu', 'synthesize': 'Đã tổng hợp kết quả', 'needs_input': 'Cần bổ sung thông tin', 'scope_notice': 'Câu hỏi cần liên quan đến paper hoặc nội dung ảnh'}
        try:
            async with asyncio.timeout(self.settings.run_timeout_seconds):
                async for update in self.graph.astream({'run_id': run_id, 'request': request, 'image_ref': image, 'issues': [], 'started': time.monotonic()}, stream_mode='updates'):
                    for stage, data in update.items():
                        completed_nodes.update(data)
                        if stage in labels:
                            snapshot.progress.append(ProgressEvent(stage=stage, message=labels[stage], at=utc_now()))
                        if 'result' in data:
                            check_data(data['result'])
                            snapshot.result = data['result']
                        snapshot.updated_at = utc_now()
            if snapshot.result:
                snapshot.status = snapshot.result.status
            else:
                raise RuntimeError('missing result')
        except asyncio.CancelledError:
            raise
        except GuardrailViolation as exc:
            self.block_result(snapshot, exc, request.language)
        except Exception as exc:
            if self.resources:
                completed_nodes.update(self.resources.partial_results.get(run_id,{}))
            timeout = isinstance(exc, TimeoutError)
            error = ToolError(code='RUN_TIMEOUT' if timeout else 'RUN_FAILED', component='workflow', message='Quá thời gian xử lý, hãy thử câu hỏi ngắn hơn.' if timeout else 'Không thể hoàn tất yêu cầu. Kiểm tra cấu hình backend.', retryable=True)
            snapshot.error = error
            if not snapshot.result and (completed_nodes.get('visual_result') or completed_nodes.get('research_result')):
                visual = completed_nodes.get('visual_result')
                research = completed_nodes.get('research_result')
                parts = []
                if visual and visual.detection:
                    parts.append('Kết quả phát hiện: ' + ', '.join(f'{key}: {value}' for key, value in visual.detection.counting.items()))
                if visual and visual.description:
                    parts.append(visual.description.description)
                if research:
                    parts.append(research.summary or '\n\n'.join(f'{source.title}: {source.excerpt[:500]} [{source.id}]' for source in research.sources))
                if parts or (research and research.sources):
                    snapshot.result = AnalysisResult(run_id=run_id, status='partial', answer='\n\n'.join(parts), visual=visual, research=research, warnings=[error.message], errors=[])
                    snapshot.result.meta.agents_used = (['visual_agent'] if visual else []) + (['research_agent'] if research else [])
            if snapshot.result:
                snapshot.status = snapshot.result.status = 'partial'
                snapshot.result.errors.append(error)
            else:
                snapshot.status = 'failed'
        finally:
            if not (snapshot.error and snapshot.error.code.startswith('GUARDRAIL_')):
                try:
                    if snapshot.result:
                        for issue in snapshot.result.errors:
                            if issue.code.startswith('GUARDRAIL_') and issue.code != 'GUARDRAIL_SOURCE_BLOCKED':
                                if issue.code == 'GUARDRAIL_UNAVAILABLE':
                                    raise GuardrailViolation('unavailable')
                                raise GuardrailViolation(issue.code.rsplit('_', 1)[-1].lower(), 'output' if '_OUTPUT_' in issue.code else 'input')
                    check_data(snapshot)
                except GuardrailViolation as exc:
                    self.block_result(snapshot, exc, request.language)
            if self.resources:
                self.resources.partial_results.pop(run_id,None)
            snapshot.updated_at = utc_now()
            self.finished[run_id] = time.time()

    def block_result(self, snapshot, violation, language):
        """Replace an unsafe response without exposing partial answers, source text or images."""
        snapshot.status = 'failed'
        snapshot.result = None
        snapshot.error = ToolError(code=violation.code, component='guardrails', message=violation.message(language), retryable=False)
        self.images.delete_run(snapshot.run_id)
        self.inputs.pop(snapshot.run_id, None)

    def cleanup_expired_runs(self, now: float) -> int:
        """Nhiệm vụ: dọn run hết hạn. Input: Unix time. Output: số run bị dọn; bỏ qua run đang chạy."""
        expired = [rid for rid, end in self.finished.items() if now-end > self.settings.image_ttl_minutes*60 and self.runs[rid].status not in {'queued', 'running'}]
        for rid in expired:
            if self.resources and self.resources.inference_lock.locked():
                continue
            self.images.delete_run(rid)
            self.runs.pop(rid, None)
            self.inputs.pop(rid, None)
            self.finished.pop(rid, None)
        return len(expired)
