import io
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageOps, UnidentifiedImageError
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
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


def _trim_solid_black_bars(img):
    """Trim pure-black horizontal screenshot letterbox bars from top/bottom while keeping real scene edges."""
    import numpy as np

    arr = np.asarray(img.convert("RGB"))
    # Consider a row "black bar" only if >= 96% of its pixels are near-black (< 16 brightness)
    is_bar = (arr.max(axis=2) < 16).mean(axis=1) >= 0.96
    non_bar = np.where(~is_bar)[0]
    if len(non_bar) == 0:
        return img
    top = int(non_bar[0])
    bottom = int(non_bar[-1]) + 1
    if top > 0 or bottom < img.height:
        if bottom - top >= 100:
            return img.crop((0, top, img.width, bottom))
    return img


def optimize_image_to_webp(source, *, max_edge=1200, quality=82, output_stem=None, trim_black_bars=False):
    """
    EXIF-orient, resize proportionally (never upscaling), and compress an uploaded file or path
    to a web-friendly `.webp` ContentFile without modifying non-uploaded FieldFiles.
    """
    if isinstance(source, (str, Path)):
        src_path = Path(source)
        stem = output_stem or src_path.stem
        img_ctx = Image.open(src_path)
    elif isinstance(source, UploadedFile):
        source.seek(0)
        stem = output_stem or Path(source.name or "image").stem
        img_ctx = Image.open(source)
    else:
        return source

    with img_ctx as raw_img:
        img = ImageOps.exif_transpose(raw_img)
        if trim_black_bars:
            img = _trim_solid_black_bars(img)
        if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
            img = img.convert("RGBA")
        else:
            img = img.convert("RGB")

        width, height = img.size
        longest = max(width, height)
        if max_edge and longest > max_edge:
            ratio = max_edge / float(longest)
            new_size = (max(1, int(round(width * ratio))), max(1, int(round(height * ratio))))
            img = img.resize(new_size, Image.Resampling.LANCZOS)

        out = io.BytesIO()
        img.save(out, format="WEBP", quality=quality, method=4)
        out.seek(0)

    safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-") or "cms-image"
    return ContentFile(out.getvalue(), name=f"{safe_stem}.webp")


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
