"""Turning a camera frame into a storable patch, and encrypting it.

Three jobs, kept apart from the recogniser on purpose: this module decides
*what is stored*, `face_engine` decides *what matches*. Only this module
touches the encryption key, and only this module decides the shape of a
patch, so "what exactly is held about a student's face" has one answer in
one file.

* **A frame is validated and re-encoded before OpenCV sees it.** AGENTS.md
  section 17 requires it of every uploaded image, and `core.services.images`
  already does it for photographs. A browser posts whatever it likes; the
  bytes that reach the recogniser are bytes Pillow produced.
* **Only the derived patch is kept.** 160x160, grayscale, histogram
  equalised. Not a portrait, not a JPEG of a face, and never a file under
  `media/` (AGENTS.md 12.3). The payload is raw pixel bytes, so there is no
  image header in the column for a reader to recognise.
* **A missing key is an error, never a plaintext fallback.** An install with
  no `FACE_ENCRYPTION_KEY` must refuse to store biometric data rather than
  quietly store it in the clear, so the first use raises and names both the
  variable and the command that generates one.

NumPy is imported inside the functions that need it rather than at module
scope. It arrives with OpenCV, and AGENTS.md 12.2 requires the application to
run with OpenCV absent -- importing it at the top would make this module, and
so every page that imports it, fail on exactly the install the rule exists to
protect.
"""

from __future__ import annotations

import io
from functools import lru_cache
from typing import TYPE_CHECKING

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from PIL import Image, ImageOps, UnidentifiedImageError

if TYPE_CHECKING:  # pragma: no cover - import for type checkers only
    from numpy.typing import NDArray

#: The patch every template holds. 160x160 is what design doc section 10
#: specifies and what LBPH was trained against; changing it invalidates every
#: stored row, which is why `ALGORITHM_VERSION` below moves with it.
PATCH_SIZE: int = 160
PATCH_BYTES: int = PATCH_SIZE * PATCH_SIZE
ALGORITHM_VERSION: str = "lbph-160-gray-v1"

#: A camera frame is a still photograph, not a file upload: 8 MB is far more
#: than a 1080p still needs and far less than a denial-of-service payload.
MAX_FRAME_BYTES: int = 8 * 1024 * 1024

GENERATE_KEY_COMMAND: str = (
    'python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"'
)


class TemplateKeyMissing(ImproperlyConfigured):
    """`FACE_ENCRYPTION_KEY` is absent or malformed."""


class FrameUnreadable(ValueError):
    """The posted frame is not a decodable image."""


class TemplateUnreadable(ValueError):
    """A stored payload could not be decrypted with the configured key."""


@lru_cache(maxsize=4)
def _cipher_for(key: str) -> Fernet:
    """The Fernet cipher for one key value.

    Cached on the key rather than built once at import, so that overriding
    `FACE_ENCRYPTION_KEY` in a test takes effect and a process never holds a
    cipher for a key the settings no longer name.
    """
    try:
        return Fernet(key.encode())
    except (ValueError, TypeError) as exc:
        raise TemplateKeyMissing(
            "FACE_ENCRYPTION_KEY is not a valid Fernet key. Generate one with:\n"
            f"  {GENERATE_KEY_COMMAND}\n"
            "and set it in .env. Face templates are never stored unencrypted."
        ) from exc


def _cipher() -> Fernet:
    key = getattr(settings, "FACE_ENCRYPTION_KEY", "") or ""
    if not key:
        raise TemplateKeyMissing(
            "FACE_ENCRYPTION_KEY is not set, so no face template can be stored "
            "or read. Generate one with:\n"
            f"  {GENERATE_KEY_COMMAND}\n"
            "and set it in .env."
        )
    return _cipher_for(key)


def encrypt(patch: NDArray) -> bytes:
    """Encrypt a normalised patch for `FaceTemplate.payload`.

    The patch goes in as raw bytes, not as an encoded image: an image header
    inside the column would be a readable signature of what the bytes are,
    and the recogniser wants the pixels back, not a file.
    """
    data = _patch_bytes(patch)
    return _cipher().encrypt(data)


def decrypt(payload: bytes) -> NDArray:
    """Recover the patch a template holds, as a 160x160 grayscale array."""
    import numpy as np

    try:
        data = _cipher().decrypt(bytes(payload))
    except InvalidToken as exc:
        raise TemplateUnreadable(
            "A stored face template could not be decrypted with the configured "
            "FACE_ENCRYPTION_KEY. The key has changed since the template was "
            "written; re-enrol the student or restore the original key."
        ) from exc

    if len(data) != PATCH_BYTES:
        raise TemplateUnreadable(
            f"A stored face template is {len(data)} bytes, not the expected "
            f"{PATCH_BYTES}. It was written by a different normalisation."
        )
    return np.frombuffer(data, dtype=np.uint8).reshape(PATCH_SIZE, PATCH_SIZE)


def normalise(region: NDArray) -> NDArray:
    """The stored form of a detected face: 160x160, grayscale, equalised.

    Equalisation is what makes LBPH tolerant of the lecture-theatre lighting
    the desk actually runs under; without it a template captured by a window
    matches poorly against the same face under strip lights.
    """
    import cv2
    import numpy as np

    patch = np.asarray(region)
    if patch.ndim == 3:
        patch = cv2.cvtColor(patch, cv2.COLOR_BGR2GRAY)
    if patch.dtype != np.uint8:
        patch = patch.astype(np.uint8)
    patch = cv2.resize(patch, (PATCH_SIZE, PATCH_SIZE), interpolation=cv2.INTER_AREA)
    return cv2.equalizeHist(patch)


def decode_frame(data: bytes) -> NDArray:
    """Validate posted frame bytes with Pillow and hand back grayscale pixels.

    The bytes are decoded, re-encoded and decoded again, exactly as
    `core.services.images` does for a photograph: nothing a browser posted
    reaches OpenCV, and a payload hidden in a container Pillow ignores does
    not survive the round trip. Nothing is written to disk at any point
    (AGENTS.md 12.8).
    """
    import numpy as np

    if not data:
        raise FrameUnreadable("The camera sent an empty frame. Try the scan again.")
    if len(data) > MAX_FRAME_BYTES:
        raise FrameUnreadable("That camera frame is too large to process.")

    try:
        probe = Image.open(io.BytesIO(data))
        probe.verify()
        image = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("L")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError) as exc:
        raise FrameUnreadable(
            "That camera frame is not a readable image. Try the scan again."
        ) from exc

    # Re-encoded, then re-opened: the array below comes from bytes Pillow
    # wrote, never from the bytes the browser posted.
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return np.asarray(Image.open(io.BytesIO(buffer.getvalue())).convert("L"), dtype=np.uint8)


def _patch_bytes(patch: NDArray) -> bytes:
    """A normalised patch as the exact `PATCH_BYTES` the column expects."""
    data = bytes(memoryview(patch).tobytes()) if hasattr(patch, "tobytes") else bytes(patch)
    if len(data) != PATCH_BYTES:
        raise ValueError(
            f"A face patch must be {PATCH_SIZE}x{PATCH_SIZE} grayscale "
            f"({PATCH_BYTES} bytes); this one is {len(data)}."
        )
    return data
