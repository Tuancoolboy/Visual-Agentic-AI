from io import BytesIO
from pathlib import Path
import shutil
import warnings
from uuid import uuid4
from PIL import Image, ImageOps, UnidentifiedImageError
from fastapi import HTTPException
from app.guardrails import check_text
from app.config import Settings
from app.schemas import ImageRef


class ImageStore:
    """Nhiệm vụ: quản lý ảnh theo run. Input: Settings. Output: kho ảnh local có kiểm tra quyền run."""
    def __init__(self, settings: Settings, *, safety_client=None):
        """Nhiệm vụ: mở kho. Input: settings. Output: instance với index rỗng."""
        self.settings = settings
        self.safety_client = safety_client
        self.root = settings.runtime_dir / 'images'
        self.root.mkdir(parents=True, exist_ok=True)
        self.refs: dict[str, ImageRef] = {}
        self.screened: set[str] = set()

    def normalize_image(self, raw: bytes, declared_mime: str, run_id: str) -> ImageRef:
        """Nhiệm vụ: kiểm tra và chuẩn hóa ảnh.
        Input: bytes, MIME khai báo và run ID.
        Output: ImageRef; lỗi HTTP nếu file không hợp lệ.
        """
        if len(raw) > self.settings.max_upload_bytes:
            raise HTTPException(413, 'Ảnh vượt giới hạn 10 MiB.')
        if declared_mime not in {'image/png', 'image/jpeg', 'image/webp'}:
            raise HTTPException(415, 'Chỉ hỗ trợ JPEG, PNG hoặc WebP.')
        try:
            with warnings.catch_warnings():
                warnings.simplefilter('error', Image.DecompressionBombWarning)
                with Image.open(BytesIO(raw)) as probe:
                    if probe.format not in {'PNG', 'JPEG', 'WEBP'}:
                        raise ValueError('format')
                    if probe.width * probe.height > self.settings.max_image_pixels:
                        raise ValueError('pixels')
                    probe.verify()
                with Image.open(BytesIO(raw)) as source:
                    image = ImageOps.exif_transpose(source).convert('RGB')
                    image.thumbnail((self.settings.image_max_side, self.settings.image_max_side))
                    return self.save_image(run_id, image)
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise HTTPException(422, 'Ảnh hỏng, không hỗ trợ hoặc vượt giới hạn pixel.') from None

    def save_image(self, run_id: str, image: Image.Image) -> ImageRef:
        """Nhiệm vụ: lưu ảnh sạch metadata. Input: run ID, PIL image. Output: ImageRef."""
        image_id = uuid4().hex
        directory = self.root / run_id
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / f'{image_id}.jpg'
        clean = Image.new('RGB', image.size)
        clean.paste(image.convert('RGB'))
        clean.save(path, 'JPEG', quality=90)
        ref = ImageRef(id=image_id, run_id=run_id, path=path, width=image.width, height=image.height)
        self.refs[image_id] = ref
        return ref

    async def screen_image(self, image: ImageRef):
        """Screen OCR locally, then classify image/OCR before task agents; cache only success."""
        if image.id not in self.screened:
            # Resolve through the module so test OCR and deployment availability share one boundary.
            from app import guardrails
            from app.image_safety import check_image_content
            text = await guardrails.extract_image_text(image.path)
            check_text(text)
            await check_image_content(image.path, text, client=self.safety_client,
                                      model=self.settings.image_guardrail_model,
                                      timeout=self.settings.image_guardrail_timeout_seconds)
            self.screened.add(image.id)

    def resolve(self, run_id: str, image_id: str) -> ImageRef:
        """Nhiệm vụ: kiểm tra ảnh thuộc run. Input: hai ID. Output: ImageRef hoặc 404."""
        ref = self.refs.get(image_id)
        if not ref or ref.run_id != run_id or not ref.path.is_file():
            raise HTTPException(404, 'IMAGE_NOT_FOUND')
        return ref

    def delete_run(self, run_id: str):
        """Nhiệm vụ: xóa ảnh của run. Input: run ID nội bộ. Output: cập nhật index và đĩa."""
        for key in [key for key, value in self.refs.items() if value.run_id == run_id]:
            self.refs.pop(key)
            self.screened.discard(key)
        shutil.rmtree(self.root / run_id, ignore_errors=True)

    def cleanup_orphans(self):
        """Nhiệm vụ: dọn dữ liệu phiên trước. Input: kho runtime riêng. Output: xóa ảnh không còn run."""
        for directory in self.root.iterdir():
            if directory.is_dir() and len(directory.name) == 32 and all(c in '0123456789abcdef' for c in directory.name):
                shutil.rmtree(directory)
