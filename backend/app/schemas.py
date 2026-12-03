from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Generic, Literal, TypeVar, TypedDict
import asyncio
from pydantic import BaseModel, ConfigDict, Field, field_validator

T = TypeVar('T')
Status = Literal['queued', 'running', 'completed', 'partial', 'needs_input', 'failed']


class AnalysisRequest(BaseModel):
    """Nhiệm vụ: xác thực câu hỏi. Input: dữ liệu form. Output: request không mode."""
    model_config = ConfigDict(extra='forbid')
    question: str = Field(min_length=1, max_length=4000)
    language: Literal['vi', 'en'] = 'vi'
    sources: list[Literal['arxiv', 'wikipedia']] = Field(default_factory=lambda: ['arxiv', 'wikipedia'], min_length=1)

    @field_validator('question', mode='before')
    @classmethod
    def trim_question(cls, value):
        """Nhiệm vụ: bỏ khoảng trắng. Input: câu hỏi. Output: câu hỏi đã trim."""
        return value.strip() if isinstance(value, str) else value


class ToolError(BaseModel):
    code: str
    component: str
    message: str
    retryable: bool = False


class ToolResult(BaseModel, Generic[T]):
    status: Literal['ok', 'empty', 'error']
    data: T | None = None
    error: ToolError | None = None


class ImageRef(BaseModel):
    id: str
    run_id: str
    path: Path
    mime: str = 'image/jpeg'
    width: int
    height: int


class SourceDocument(BaseModel):
    id: str = ''
    provider: Literal['arxiv', 'wikipedia']
    title: str
    url: str
    excerpt: str
    retrieved_at: str
    authors: list[str] | None = None
    published_at: str | None = None
    updated_at: str | None = None
    pdf_url: str | None = None
    page_id: int | None = None
    language: str | None = None


class ImageDescription(BaseModel):
    description: str
    visible_text: str = ''
    topics: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)


class Detection(BaseModel):
    class_name: str
    confidence: float
    bbox_xyxy: list[float] = Field(min_length=4, max_length=4)


class DetectionResult(BaseModel):
    counting: dict[str, int] = Field(default_factory=dict)
    target_class: str | None = None
    target_count: int | None = None
    detections: list[Detection] = Field(default_factory=list)
    annotated_image_id: str | None = None
    model: str
    confidence_threshold: float
    iou_threshold: float


class VisualResult(BaseModel):
    status: Literal['ok', 'partial', 'unsupported', 'error'] = 'ok'
    description: ImageDescription | None = None
    detection: DetectionResult | None = None
    image_width: int
    image_height: int
    tools_used: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class Claim(BaseModel):
    text: str
    source_ids: list[str]


class ResearchDraft(BaseModel):
    claims: list[Claim]
    limitations: list[str]


class ResearchResult(BaseModel):
    status: Literal['ok', 'partial', 'empty', 'error'] = 'ok'
    summary: str = ''
    sources: list[SourceDocument] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    queries: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)


class RouteDecision(BaseModel):
    intent: Literal['research', 'describe', 'count', 'combined', 'out_of_scope', 'clarify']
    needs_visual: bool = False
    needs_research: bool = True
    visual_tasks: list[Literal['describe', 'count']] = Field(default_factory=list)
    target_class: str | None = None
    research_query: str = ''
    attribute_filter: bool = False
    clarification: str = ''


class VisualInput(BaseModel):
    question: str
    image_ref: ImageRef
    tasks: list[Literal['describe', 'count']]
    target_class: str | None = None
    attribute_filter: bool = False
    language: Literal['vi', 'en'] = 'vi'


class ResearchInput(BaseModel):
    question: str
    query: str
    visual_context: VisualResult | None = None
    sources: list[Literal['arxiv', 'wikipedia']]
    language: Literal['vi', 'en'] = 'vi'


class ResultMeta(BaseModel):
    duration_ms: int = 0
    agents_used: list[str] = Field(default_factory=list)


class AnalysisResult(BaseModel):
    run_id: str
    status: Status
    answer: str
    visual: VisualResult | None = None
    research: ResearchResult | None = None
    warnings: list[str] = Field(default_factory=list)
    errors: list[ToolError] = Field(default_factory=list)
    meta: ResultMeta = Field(default_factory=ResultMeta)


class ProgressEvent(BaseModel):
    stage: str
    message: str
    at: str


class RunSnapshot(BaseModel):
    run_id: str
    status: Status = 'queued'
    progress: list[ProgressEvent] = Field(default_factory=list)
    result: AnalysisResult | None = None
    error: ToolError | None = None
    created_at: str
    updated_at: str


class DailyUsage(BaseModel):
    limit: int
    used: int
    remaining: int
    resets_at: str
    timezone: str


class RunAccepted(BaseModel):
    run_id: str
    status: Literal['queued'] = 'queued'
    poll_url: str
    usage: DailyUsage | None = None


class GraphState(TypedDict, total=False):
    run_id: str
    request: AnalysisRequest
    image_ref: ImageRef | None
    route: RouteDecision
    visual_result: VisualResult | None
    research_result: ResearchResult | None
    issues: list[ToolError]
    result: AnalysisResult
    started: float


@dataclass
class AppResources:
    """Nhiệm vụ: chia sẻ client/model. Input: tài nguyên startup. Output: dependencies cho tools/graph."""
    images: Any
    http: Any
    telemetry: Any = None
    openai: Any = None
    yolo: Any = None
    yolo_error: str | None = None
    inference_task: Any = None
    inference_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    arxiv_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    arxiv_last: float = 0
    cache: dict = field(default_factory=dict)
    partial_results: dict = field(default_factory=dict)
