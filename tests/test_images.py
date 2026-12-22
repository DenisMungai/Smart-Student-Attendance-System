"""Photograph validation and re-encoding (AGENTS.md section 17)."""

from __future__ import annotations

import io

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from core.services.images import MAX_UPLOAD_BYTES, OUTPUT_SIZE, process_photograph


def make_image(
    size: tuple[int, int] = (900, 1200),
    image_format: str = "JPEG",
    exif: bytes | None = None,
) -> bytes:
    image = Image.new("RGB", size, color=(40, 80, 160))
    buffer = io.BytesIO()
    if exif is not None:
        image.save(buffer, format=image_format, exif=exif)
    else:
        image.save(buffer, format=image_format)
    return buffer.getvalue()


def upload(data: bytes, name: str = "photo.jpg", content_type: str = "image/jpeg"):
    return SimpleUploadedFile(name, data, content_type=content_type)


def test_a_jpeg_is_re_encoded_to_a_square():
    processed = process_photograph(upload(make_image()))
    image = Image.open(io.BytesIO(processed.read()))
    assert image.size == (OUTPUT_SIZE, OUTPUT_SIZE)
    assert image.format == "JPEG"


def test_a_png_is_accepted_and_converted_to_jpeg():
    processed = process_photograph(upload(make_image(image_format="PNG"), name="photo.png"))
    assert Image.open(io.BytesIO(processed.read())).format == "JPEG"


def test_stored_bytes_are_never_the_uploaded_bytes():
    """Acceptance criterion 4: the upload is re-encoded, not passed through."""
    original = make_image(size=(OUTPUT_SIZE, OUTPUT_SIZE))
    processed = process_photograph(upload(original))
    assert processed.read() != original


def test_exif_is_stripped():
    # A minimal EXIF block carrying a camera make; it must not survive.
    exif = Image.Exif()
    exif[0x010F] = "Test Camera"
    with_exif = make_image(exif=exif.tobytes())
    assert Image.open(io.BytesIO(with_exif)).getexif()

    processed = process_photograph(upload(with_exif))
    assert not Image.open(io.BytesIO(processed.read())).getexif()


def test_a_renamed_text_file_is_refused():
    """A `.txt` renamed `.jpg` must produce a field error, never a 500."""
    disguised = upload(b"this is not an image at all", name="payload.jpg")
    with pytest.raises(ValidationError) as error:
        process_photograph(disguised)
    assert "readable image" in str(error.value)


def test_an_oversized_file_is_refused_by_size_not_by_decoding():
    too_big = SimpleUploadedFile("big.jpg", b"x" * (MAX_UPLOAD_BYTES + 1), "image/jpeg")
    with pytest.raises(ValidationError) as error:
        process_photograph(too_big)
    assert "5 MB" in str(error.value)


def test_an_empty_file_is_refused():
    with pytest.raises(ValidationError):
        process_photograph(upload(b""))


def test_an_unsupported_image_format_is_refused():
    """GIF decodes cleanly but is not one of the two formats register.png states."""
    gif = make_image(size=(120, 120), image_format="GIF")
    with pytest.raises(ValidationError) as error:
        process_photograph(upload(gif, name="animation.gif", content_type="image/gif"))
    assert "JPG or PNG" in str(error.value)


def test_a_portrait_photograph_is_centre_cropped_not_squashed():
    """A tall image becomes a square by cropping, so faces are not distorted."""
    tall = Image.new("RGB", (400, 800))
    tall.paste(Image.new("RGB", (400, 400), (255, 0, 0)), (0, 200))
    buffer = io.BytesIO()
    tall.save(buffer, format="JPEG")

    processed = process_photograph(upload(buffer.getvalue()))
    result = Image.open(io.BytesIO(processed.read()))
    centre = result.getpixel((OUTPUT_SIZE // 2, OUTPUT_SIZE // 2))
    assert centre[0] > centre[1] and centre[0] > centre[2]
