from io import BytesIO
import pytest
from PIL import Image
from fastapi import HTTPException
from app.config import Settings
from app.services.images import ImageStore


def png():
    buf = BytesIO()
    Image.new('RGB', (100, 60), 'white').save(buf, 'PNG')
    return buf.getvalue()


def test_normalize_checks_content_and_dimensions(tmp_path):
    store = ImageStore(Settings(runtime_dir=tmp_path))
    image = store.normalize_image(png(), 'image/png', 'run1')
    assert image.width == 100 and image.height == 60
    assert store.resolve('run1', image.id).path.exists()
    with pytest.raises(HTTPException) as exc:
        store.resolve('another-run', image.id)
    assert exc.value.status_code == 404


@pytest.mark.parametrize('raw,mime,status', [(b'fake', 'image/png', 422), (b'fake', 'text/plain', 415)])
def test_invalid_image_rejected(tmp_path, raw, mime, status):
    store = ImageStore(Settings(runtime_dir=tmp_path))
    with pytest.raises(HTTPException) as exc:
        store.normalize_image(raw, mime, 'r')
    assert exc.value.status_code == status
    assert not list(tmp_path.rglob('*.jpg'))


def test_limits_before_storage(tmp_path):
    store = ImageStore(Settings(runtime_dir=tmp_path, max_upload_bytes=8))
    with pytest.raises(HTTPException) as exc:
        store.normalize_image(png(), 'image/png', 'r')
    assert exc.value.status_code == 413
    store = ImageStore(Settings(runtime_dir=tmp_path, max_image_pixels=100))
    with pytest.raises(HTTPException) as exc:
        store.normalize_image(png(), 'image/png', 'r')
    assert exc.value.status_code == 422
