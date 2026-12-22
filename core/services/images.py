"""Validating and re-encoding an uploaded photograph.

AGENTS.md section 17: an uploaded image is never stored as it arrived. It is
opened, verified, stripped of metadata, resized and written out again as a
fresh JPEG. Three things follow from that:

* A file that is not really an image -- a renamed `.exe` or `.txt` -- fails to
  decode and is refused with an explanation, not a 500.
* EXIF is discarded. A camera photograph carries GPS coordinates and a device
  serial; neither belongs in a student record. Pixels are copied into a new
  blank image, so nothing but the picture survives.
* The stored bytes are never the uploaded bytes, so a payload hidden in a
  container Pillow ignores does not reach disk.

Uploading a photograph is **not** consent to facial recognition (AGENTS.md
section 14); nothing here touches `FaceConsent`.
"""

from __future__ import annotations

import io

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

#: register.png states the constraint to the user: "JPG or PNG - maximum 5 MB".
MAX_UPLOAD_BYTES: int = 5 * 1024 * 1024
MAX_UPLOAD_LABEL: str = "5 MB"
ACCEPTED_FORMATS: frozenset[str] = frozenset({"JPEG", "PNG"})
ACCEPTED_LABEL: str = "JPG or PNG"

#: Square, because every avatar in the application is a circle of fixed size.
OUTPUT_SIZE: int = 512
OUTPUT_FORMAT: str = "JPEG"
OUTPUT_QUALITY: int = 88
OUTPUT_SUFFIX: str = ".jpg"


def process_photograph(uploaded, *, stem: str = "photograph") -> ContentFile:
    """Validate an upload and return the re-encoded file to store.

    Raises `ValidationError` with a message a member of registry staff can act
    on; the form renders it below the photograph control.
    """
    size = getattr(uploaded, "size", None)
    if size is not None and size > MAX_UPLOAD_BYTES:
        raise ValidationError(
            f"That photograph is larger than {MAX_UPLOAD_LABEL}. "
            "Choose a smaller file and upload it again."
        )

    data = _read(uploaded)
    if not data:
        raise ValidationError("That file is empty. Choose a photograph and upload it again.")

    _verify_decodable(data)
    image = _normalise(Image.open(io.BytesIO(data)))

    buffer = io.BytesIO()
    image.save(buffer, format=OUTPUT_FORMAT, quality=OUTPUT_QUALITY, optimize=True)
    return ContentFile(buffer.getvalue(), name=f"{stem}{OUTPUT_SUFFIX}")


def _read(uploaded) -> bytes:
    if hasattr(uploaded, "seek"):
        uploaded.seek(0)
    data = uploaded.read()
    if hasattr(uploaded, "seek"):
        uploaded.seek(0)
    return data


def _verify_decodable(data: bytes) -> None:
    """Refuse anything Pillow cannot decode, or decodes as the wrong format.

    `verify()` consumes the image, so the caller opens it a second time. That
    is Pillow's documented contract, not an oversight.
    """
    try:
        probe = Image.open(io.BytesIO(data))
        image_format = probe.format
        probe.verify()
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise ValidationError(
            "That file is not a readable image. Upload a JPG or PNG photograph."
        ) from exc

    if image_format not in ACCEPTED_FORMATS:
        raise ValidationError(
            f"Photographs must be {ACCEPTED_LABEL}. "
            f"That file is {image_format or 'an unsupported format'}."
        )


def _normalise(image: Image.Image) -> Image.Image:
    """Orient, square, resize, and copy the pixels into a metadata-free image."""
    image = ImageOps.exif_transpose(image)
    image = image.convert("RGB")
    image = ImageOps.fit(
        image,
        (OUTPUT_SIZE, OUTPUT_SIZE),
        method=Image.Resampling.LANCZOS,
        centering=(0.5, 0.5),
    )

    # A new image starts with an empty `info` dict, so EXIF, ICC profiles and
    # anything else carried by the upload cannot survive the paste.
    stripped = Image.new("RGB", image.size)
    stripped.paste(image)
    return stripped
