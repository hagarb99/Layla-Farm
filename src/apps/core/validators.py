import os
import re
from urllib.parse import parse_qs, urlparse

from PIL import Image, UnidentifiedImageError
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import UploadedFile
from django.utils.translation import get_language

MAX_UPLOAD_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_PIL_IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}

_YOUTUBE_HOSTS = {
    "youtube.com",
    "www.youtube.com",
    "m.youtube.com",
    "youtube-nocookie.com",
    "www.youtube-nocookie.com",
    "youtu.be",
}
_VIMEO_HOSTS = {"vimeo.com", "www.vimeo.com", "player.vimeo.com"}
_YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
_VIMEO_ID_RE = re.compile(r"^\d{5,15}$")

PLACEHOLDER_MARKER_EN = "[Placeholder]"
PLACEHOLDER_MARKER_AR = "[محتوى مؤقت]"


def _is_arabic():
    return (get_language() or "en").startswith("ar")


def contains_placeholder_marker(value):
    """Return True if text contains `[Placeholder]` or `[محتوى مؤقت]`."""
    text = str(value or "")
    return PLACEHOLDER_MARKER_EN.lower() in text.lower() or PLACEHOLDER_MARKER_AR in text


def validate_uploaded_image(image):
    """Validate uploaded image size (<= 5 MB), extension, and actual decoded PIL format."""
    if not image or not isinstance(image, UploadedFile):
        return image

    is_ar = _is_arabic()
    if image.size > MAX_UPLOAD_IMAGE_BYTES:
        raise ValidationError(
            "حجم الصورة يتجاوز الحد الأقصى المسموح به (5 ميجابايت)."
            if is_ar
            else "Image file size must not exceed 5 MB."
        )

    ext = os.path.splitext(image.name or "")[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError(
            "صيغة الصورة غير مدعومة. الصيغ المسموحة: JPG، PNG، WEBP."
            if is_ar
            else "Unsupported image format. Allowed formats: JPG, PNG, WEBP."
        )

    try:
        image.seek(0)
        with Image.open(image) as img:
            fmt = (img.format or "").upper()
            img.verify()
        image.seek(0)
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
        raise ValidationError(
            "الملف المرفوع ليس صورة صالحة."
            if is_ar
            else "Uploaded file is not a valid image."
        )

    if fmt not in ALLOWED_PIL_IMAGE_FORMATS:
        raise ValidationError(
            "نوع الصورة غير مدعوم. الصيغ المسموحة: JPG، PNG، WEBP."
            if is_ar
            else "Unsupported image file type. Allowed types: JPG, PNG, WEBP."
        )

    return image


def parse_video_embed_url(raw_url):
    """
    Validate and convert a YouTube or Vimeo link into a canonical HTTPS embed URL.
    Returns "" for empty input, or raises ValidationError for non-YouTube/Vimeo links.
    """
    raw = (raw_url or "").strip()
    if not raw:
        return ""

    is_ar = _is_arabic()
    parsed = urlparse(raw)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValidationError(
            "يُسمح فقط بروابط YouTube أو Vimeo بصيغة HTTPS."
            if is_ar
            else "Only HTTPS YouTube or Vimeo links are allowed."
        )

    host = parsed.hostname.lower()
    path_parts = [part for part in parsed.path.split("/") if part]

    if host in _YOUTUBE_HOSTS:
        video_id = ""
        if host == "youtu.be":
            video_id = path_parts[0] if path_parts else ""
        elif parsed.path.startswith("/watch"):
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        elif len(path_parts) >= 2 and path_parts[0] in {"embed", "shorts", "live"}:
            video_id = path_parts[1]

        if not _YOUTUBE_ID_RE.match(video_id):
            raise ValidationError(
                "رابط فيديو YouTube غير صالح."
                if is_ar
                else "Invalid YouTube video URL."
            )
        return f"https://www.youtube-nocookie.com/embed/{video_id}?rel=0"

    if host in _VIMEO_HOSTS:
        video_id = ""
        if len(path_parts) >= 2 and path_parts[0] == "video":
            video_id = path_parts[1]
        elif path_parts:
            video_id = path_parts[-1]

        if not _VIMEO_ID_RE.match(video_id):
            raise ValidationError(
                "رابط فيديو Vimeo غير صالح."
                if is_ar
                else "Invalid Vimeo video URL."
            )
        return f"https://player.vimeo.com/video/{video_id}"

    raise ValidationError(
        "يُسمح فقط بروابط YouTube أو Vimeo."
        if is_ar
        else "Only YouTube or Vimeo video URLs are supported."
    )


def validate_video_embed_url(value):
    """Django validator enforcing HTTPS YouTube/Vimeo links."""
    parse_video_embed_url(value)


def validate_cms_url(value):
    """Allow safe relative paths (`/shop/`) or `https://`/`http://` URLs; block `javascript:` or `//`."""
    raw = (value or "").strip()
    if not raw:
        return
    if raw.startswith("//"):
        raise ValidationError("Invalid protocol-relative link.")
    if raw.startswith("/"):
        return
    parsed = urlparse(raw)
    if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
        return
    raise ValidationError("Enter a relative path (starting with /) or an http(s) URL.")
