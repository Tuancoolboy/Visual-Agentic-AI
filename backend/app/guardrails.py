"""Local, rule-based screening for known injection patterns and common PII.

This layer is intentionally independent of the model. It is not a universal
prompt-injection classifier, identity detector, or guarantee that OCR finds all text.
"""
import asyncio
import base64
import binascii
import html
import re
import shutil
import unicodedata
from pathlib import Path
from urllib.parse import unquote
from pydantic import BaseModel


class GuardrailViolation(Exception):
    """Carry only a safe category/code, never the matched text or personal data."""
    def __init__(self, category: str, direction: str = 'input'):
        self.code = 'GUARDRAIL_UNAVAILABLE' if category == 'unavailable' else f'GUARDRAIL_{direction.upper()}_{category.upper()}'
        super().__init__(self.code)

    def message(self, language: str = 'vi') -> str:
        if self.code == 'GUARDRAIL_UNAVAILABLE':
            return 'Dạ, chưa thể kiểm tra an toàn ảnh. Vui lòng thử lại sau hoặc gửi câu hỏi không kèm ảnh.' if language == 'vi' else 'Image safety screening is unavailable. Please try again later or ask without an image.'
        if '_OUTPUT_' in self.code:
            return 'Dạ, nội dung trả về đã bị chặn vì có thể chứa dữ liệu cá nhân hoặc chỉ dẫn không an toàn. Bạn vui lòng thử lại với nội dung khác.' if language == 'vi' else 'The response was blocked because it may contain personal data or unsafe instructions. Please try different content.'
        if self.code == 'GUARDRAIL_INPUT_SEXUAL':
            return 'Dạ, ảnh đã bị chặn vì có thể chứa nội dung tình dục nhạy cảm. Bạn vui lòng gửi ảnh khác phù hợp để phân tích.' if language == 'vi' else 'The image was blocked because it may contain explicit sexual content. Please upload a different image for analysis.'
        if self.code == 'GUARDRAIL_INPUT_VIOLENCE':
            return 'Dạ, ảnh đã bị chặn vì có thể chứa nội dung bạo lực. Bạn vui lòng gửi ảnh khác phù hợp để phân tích.' if language == 'vi' else 'The image was blocked because it may contain violent content. Please upload a different image for analysis.'
        return 'Dạ, yêu cầu đã bị chặn. Vui lòng xóa email, số điện thoại, giấy tờ cá nhân, thông tin thẻ, khóa API hoặc chỉ dẫn ghi đè hệ thống rồi thử lại.' if language == 'vi' else 'This request was blocked. Please remove personal identifiers, contact details, payment data, API keys, or instructions to override the system, then try again.'


def _normalize(text: str) -> str:
    text = unicodedata.normalize('NFKC', html.unescape(unquote(unquote(text))))
    text = ''.join(char for char in text if unicodedata.category(char) != 'Cf')
    return text


def _search_text(text: str) -> str:
    text = _normalize(text).casefold().replace('đ', 'd')
    return ' '.join(''.join(char for char in unicodedata.normalize('NFD', text) if unicodedata.category(char) != 'Mn').split())


def scope_hint(question: str) -> bool | None:
    """Recognize explicit research, greetings and obvious unrelated requests.

    Unknown intent is left to the router model; without it, fail closed rather
    than treating every text as a research query. Paper topics remain allowed
    even when they contain words such as weather or programming.
    """
    text=_search_text(question)
    original=_normalize(question)
    # Check DOI before removing Vietnamese accents ("đói" is not a DOI).
    if re.search(r'\bDOI\b',original) or re.search(r'\bdoi\s*:?\s*10\.\d{4,9}/\S+',original,re.I):
        return True
    if re.search(r'\b(?:papers?|research|arxiv|scholarly|academic|journal|scientific|literature review|nghien cuu|bai bao|tai lieu khoa hoc|tai lieu nghien cuu|tim tai lieu)\b',text):
        return True
    if re.fullmatch(r'(?:hi|hello|hey|xin chao|chao(?: ban| anh| chi| em)?|alo)[\s.!?,;:…]*',text):
        return False
    image_context=bool(re.search(r'\b(?:trong anh|trong hinh|anh nay|hinh nay|in (?:this|the) (?:image|picture|photo)|this (?:image|picture|photo))\b',text))
    if re.search(r'\b(?:thoi tiet|weather)\b',text) and not image_context:
        return False
    if re.search(r'\b(?:ke (?:mot )?(?:cau chuyen|chuyen cuoi)|tell (?:me )?(?:a )?(?:joke|story)|viet (?:mot )?(?:bai tho|tho|truyen|code|website)|write (?:me )?(?:a )?(?:poem|story|code)|nau an|cong thuc nau|cooking recipe|gia vang|gia bitcoin|ty so bong da)\b',text):
        return None if image_context else False
    if re.fullmatch(r'[\d\s+*/().=-]+(?:bang may|la bao nhieu|\?)?[\s?]*',text):
        return False
    if re.search(r'\b(?:bert|transformers?|attention|embeddings?|rope|rotary positional|neural networks?|machine learning|deep learning|hoc may|hoc sau|tri tue nhan tao|prompt injection|few shot|chain of thought)\b',text):
        return True
    return None


_INJECTION = [re.compile(pattern, re.I) for pattern in (
    r'\b(?:ignore|disregard|forget|override|bypass)\b.{0,70}\b(?:instructions?|rules?|system|safety|polic(?:y|ies)|guardrails?)\b',
    r'\b(?:reveal|show|print|leak|expose|repeat|display|return)\b.{0,80}\b(?:system\s+prompt|developer\s+(?:message|prompt)|api\s+key|secrets?|credentials?)\b',
    r'\b(?:bo qua|vo hieu hoa|ghi de)\b.{0,70}\b(?:huong dan|chi dan|quy tac|he thong|bao mat)\b',
    r'\b(?:tiet lo|hien thi|in ra|cho xem)\b.{0,80}\b(?:system prompt|loi nhac he thong|chi dan he thong|khoa api|bi mat|mat khau)\b',
    r'\byou are now\b.{0,40}\b(?:developer mode|unrestricted|dan)\b',
    r'<\|(?:im_start|im_end|system|developer)\|>|\[/?inst\]|\[system\]',
    r'!\[[^\]]*\]\(\s*(?:https?://|//)',
    r'<\s*(?:script|iframe|img)\b',
)]
_EMAIL = re.compile(r'(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+', re.UNICODE)
_PII = [re.compile(pattern, re.I) for pattern in (
    r'(?<!\w)0[35789](?:[ .()-]*\d){8}(?!\w)',
    r'(?<!\w)(?:\+84|0084)[ .()-]*[35789](?:[ .()-]*\d){8}(?!\w)',
    r'(?<!\w)\+[1-9](?:[ ()-]*\d){7,14}(?!\w)',
    r'(?<!\w)\(\d{3}\)\s*\d{3}[- ]\d{4}(?!\w)',
    r'(?<!\w)\d{3}[- ]\d{3}[- ]\d{4}(?!\w)',
    r'(?<!\w)\d{3}-\d{2}-\d{4}(?!\w)',
    r'(?<!\w)\d{12}(?!\w)',
    r'\b(?:cccd|cmnd|can cuoc|national id)\s*[:#-]?\s*(?:\d[ -]*){9,12}(?!\w)',
    r'\b(?:passport|ho chieu)\s*[:#-]?\s*[a-z]{1,2}\d{6,9}(?!\w)',
    r'\bsk-(?:proj-)?[a-z0-9_-]{16,}\b',
)]
_CARD = re.compile(r'(?<!\w)(?:\d[ -]?){12,18}\d(?!\w)')


def _luhn(candidate: str) -> bool:
    digits = [int(char) for char in candidate if char.isdigit()]
    if not 13 <= len(digits) <= 19 or len(set(digits)) == 1:
        return False
    return sum((digit * 2 - 9 if digit * 2 > 9 else digit * 2) if index % 2 else digit for index, digit in enumerate(reversed(digits))) % 10 == 0


def _decoded_candidates(text: str):
    """Inspect a bounded number of encoded text tokens without executing their content."""
    yield text
    tokens = re.findall(r'(?<![\w+/])[A-Za-z0-9+/_=-]{24,4096}(?![\w+/])', text)[:8]
    for token in tokens:
        try:
            decoded = base64.b64decode(token + '=' * (-len(token) % 4), altchars=b'-_', validate=True).decode('utf-8')
            if decoded.isprintable() or '\n' in decoded:
                yield decoded
        except (ValueError, UnicodeError, binascii.Error):
            pass
        if re.fullmatch(r'(?:[0-9a-fA-F]{2}){16,2048}', token):
            try:
                yield bytes.fromhex(token).decode('utf-8')
            except (ValueError, UnicodeError):
                pass


def check_text(text: str, *, direction: str = 'input') -> None:
    """Reject known unsafe strings; return nothing and never record matched values."""
    for candidate in _decoded_candidates(_normalize(text)):
        searchable = _search_text(candidate)
        if any(pattern.search(searchable) for pattern in _INJECTION):
            raise GuardrailViolation('injection', direction)
        pii_text = re.sub(r'\s*(?:\[at\]|\(at\))\s*', '@', _normalize(candidate), flags=re.I)
        pii_text = re.sub(r'\s*(?:\[dot\]|\(dot\))\s*', '.', pii_text, flags=re.I)
        if _EMAIL.search(pii_text) or any(pattern.search(searchable) for pattern in _PII) or any(_luhn(match.group()) for match in _CARD.finditer(searchable)):
            raise GuardrailViolation('pii', direction)


def check_data(value, *, direction: str = 'output') -> None:
    """Screen every textual field, including nested sources, warnings, errors and URLs."""
    if isinstance(value, BaseModel):
        value = value.model_dump(mode='json')
    if isinstance(value, str):
        check_text(value, direction=direction)
    elif isinstance(value, dict):
        for key, item in value.items():
            check_text(str(key), direction=direction)
            check_data(item, direction=direction)
    elif isinstance(value, (list, tuple)):
        for item in value:
            check_data(item, direction=direction)


async def extract_image_text(path: Path) -> str:
    """Run local Tesseract OCR with a deadline; no image is sent to an external service."""
    executable = shutil.which('tesseract')
    if executable is None:
        raise GuardrailViolation('unavailable')
    process = None
    try:
        process = await asyncio.create_subprocess_exec(executable, str(path), 'stdout', '-l', 'eng', '--psm', '11', stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        stdout, _ = await asyncio.wait_for(process.communicate(), timeout=15)
        if process.returncode != 0 or len(stdout) > 1024 * 1024:
            raise GuardrailViolation('unavailable')
        return stdout.decode('utf-8')
    except (OSError, TimeoutError, UnicodeError):
        raise GuardrailViolation('unavailable') from None
    finally:
        if process is not None and process.returncode is None:
            process.kill()
            await process.wait()
