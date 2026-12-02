from pathlib import Path
from typing import Literal
from pydantic import Field, field_validator
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Nhiệm vụ: đọc cấu hình backend.
    Input: biến môi trường hoặc .env.
    Output: settings đã kiểm tra kiểu và giới hạn.
    """
    model_config = SettingsConfigDict(env_file=Path(__file__).resolve().parents[1] / '.env', extra='ignore')
    openai_api_key: str = ''
    router_model: str = 'gpt-4o-mini'
    research_model: str = 'gpt-4o-mini'
    vision_model: str = 'gpt-4o-mini'
    image_guardrail_model: str = 'gpt-4o-mini'
    image_guardrail_timeout_seconds: float = Field(default=20, gt=0)
    yolo_provider: Literal['local','onnx'] = 'local'
    yolo_model_path: Path = Path('models/yolo11s.pt')
    yolo_confidence: float = Field(default=.60, ge=0, le=1)
    yolo_iou: float = Field(default=.45, ge=0, le=1)
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, gt=0)
    max_image_pixels: int = Field(default=20_000_000, gt=0)
    image_max_side: int = Field(default=1600, gt=0)
    arxiv_top_k: int = Field(default=3, ge=1, le=10)
    wikipedia_top_k: int = Field(default=2, ge=1, le=10)
    tool_timeout_seconds: float = Field(default=20, gt=0)
    run_timeout_seconds: float = Field(default=120, gt=0)
    max_retries: int = Field(default=1, ge=0, le=2)
    image_ttl_minutes: float = Field(default=60, gt=0)
    runtime_dir: Path = Path('.runtime')
    daily_prompt_limit: int = Field(default=10, ge=1)
    quota_timezone: str = 'Asia/Ho_Chi_Minh'
    langfuse_enabled: bool = False
    langfuse_public_key: str = ''
    langfuse_secret_key: str = ''
    langfuse_base_url: str = 'https://cloud.langfuse.com'
    langfuse_environment: str = 'development'
    langfuse_capture_content: bool = False

    @field_validator('quota_timezone')
    @classmethod
    def valid_quota_timezone(cls, value):
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError('Use a valid IANA timezone for quota reset') from None
        return value

    wikimedia_user_agent: str = 'LensResearch/0.1 (local personal research app)'
    allowed_origins: list[str] = ['http://localhost:5173', 'http://127.0.0.1:5173']
