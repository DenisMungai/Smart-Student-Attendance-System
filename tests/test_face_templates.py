"""Encryption, normalisation and frame decoding.

No database and no HTTP: these are the three pure functions that decide what
is stored about a face, so they are asserted by calling them.
"""

from __future__ import annotations

import io

import numpy as np
import pytest
from cryptography.fernet import Fernet
from PIL import Image

from core.services import face_templates

KEY = Fernet.generate_key().decode()


@pytest.fixture(autouse=True)
def encryption_key(settings):
    """A real Fernet key, generated per run and never committed."""
    settings.FACE_ENCRYPTION_KEY = KEY
    return KEY


def a_patch(fill: int = 120) -> np.ndarray:
    size = face_templates.PATCH_SIZE
    return np.full((size, size), fill, dtype=np.uint8)


def png_bytes(width: int = 320, height: int = 240) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), (90, 110, 130)).save(buffer, format="PNG")
    return buffer.getvalue()


def test_encrypt_then_decrypt_returns_the_same_patch():
    patch = a_patch()
    recovered = face_templates.decrypt(face_templates.encrypt(patch))
    assert np.array_equal(recovered, patch)


def test_the_stored_payload_is_not_the_patch_and_carries_no_image_header():
    """Acceptance criterion 4: no row's payload contains a readable image header."""
    payload = face_templates.encrypt(a_patch())

    assert payload != a_patch().tobytes()
    for signature in (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"BM"):
        assert not payload.startswith(signature)


def test_two_encryptions_of_one_patch_differ():
    """Fernet carries a random IV, so a repeated patch is not a repeated row."""
    patch = a_patch()
    assert face_templates.encrypt(patch) != face_templates.encrypt(patch)


def test_a_missing_key_raises_and_names_the_variable_and_the_command(settings):
    settings.FACE_ENCRYPTION_KEY = ""
    with pytest.raises(face_templates.TemplateKeyMissing) as exc:
        face_templates.encrypt(a_patch())

    message = str(exc.value)
    assert "FACE_ENCRYPTION_KEY" in message
    assert "Fernet.generate_key" in message


def test_a_malformed_key_raises_rather_than_storing_plaintext(settings):
    settings.FACE_ENCRYPTION_KEY = "not-a-fernet-key"
    with pytest.raises(face_templates.TemplateKeyMissing):
        face_templates.encrypt(a_patch())


def test_a_payload_written_under_another_key_is_refused(settings):
    payload = face_templates.encrypt(a_patch())
    settings.FACE_ENCRYPTION_KEY = Fernet.generate_key().decode()

    with pytest.raises(face_templates.TemplateUnreadable):
        face_templates.decrypt(payload)


def test_a_payload_of_the_wrong_length_is_refused():
    """A patch from a different normalisation must not reach the recogniser."""
    short = face_templates._cipher().encrypt(b"too short")
    with pytest.raises(face_templates.TemplateUnreadable):
        face_templates.decrypt(short)


def test_encrypting_something_that_is_not_a_patch_is_refused():
    with pytest.raises(ValueError):
        face_templates.encrypt(np.zeros((10, 10), dtype=np.uint8))


def test_normalise_produces_a_160_square_grayscale_patch():
    colour_region = np.random.randint(0, 255, (73, 91, 3), dtype=np.uint8)
    patch = face_templates.normalise(colour_region)

    assert patch.shape == (face_templates.PATCH_SIZE, face_templates.PATCH_SIZE)
    assert patch.dtype == np.uint8


def test_decode_frame_returns_grayscale_pixels():
    frame = face_templates.decode_frame(png_bytes())

    assert frame.ndim == 2
    assert frame.shape == (240, 320)
    assert frame.dtype == np.uint8


def test_decode_frame_refuses_something_that_is_not_an_image():
    with pytest.raises(face_templates.FrameUnreadable):
        face_templates.decode_frame(b"This is a text file, not a camera frame.")


def test_decode_frame_refuses_an_empty_frame():
    with pytest.raises(face_templates.FrameUnreadable):
        face_templates.decode_frame(b"")


def test_decode_frame_refuses_an_oversized_frame():
    with pytest.raises(face_templates.FrameUnreadable):
        face_templates.decode_frame(b"\x89PNG" + b"0" * face_templates.MAX_FRAME_BYTES)
