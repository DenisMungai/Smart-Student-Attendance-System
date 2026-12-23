"""Detecting a face and matching it, behind an interface that may be absent.

This module is the only place OpenCV is imported, and nothing here touches
the database or a request. `core.services.faces` owns consent, templates and
attendance; this file owns pixels.

Five decisions live here.

* **OpenCV is optional at runtime, and the fallback is chosen by failure,
  not by a setting.** AGENTS.md 12.2 requires the application to run with
  OpenCV absent. `get_engine()` tries to build `OpenCVFaceEngine` and falls
  back to `NullFaceEngine`, logging once at WARNING. A setting would let a
  misconfiguration silently disable verification on an install where the
  camera works perfectly well.
* **The threshold is a constant here, not policy.** AGENTS.md 10.4's "policy,
  not constants" names the at-risk threshold, the late window and the warning
  stages, and `SystemPolicy` has no face field. A match threshold is a
  property of the recogniser, not of the institution's attendance rules, and
  putting it in Settings would oblige the Settings screen to render a control
  no screenshot shows.
* **Distance in, confidence out.** `LBPHFaceRecognizer.predict` returns a
  label and a *distance*, where lower is a better match. Everything above
  this module speaks confidence, 0-1, higher is better, because a column
  named "confidence" that counts downwards is a trap for the next reader.
* **A nearest neighbour that is close-ish is `LOW_CONFIDENCE`, not
  `NO_MATCH`.** The distinction is what lets the desk say "someone was found
  but not confidently" rather than flattening two different situations into
  one message the operator cannot act on differently.
* **The recogniser is rebuilt from the stored templates, never cached to
  disk.** A model file on disk would be a second copy of biometric data
  outside the encrypted column and outside revocation's reach.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol, runtime_checkable

from core.services.face_templates import PATCH_SIZE, normalise

if TYPE_CHECKING:  # pragma: no cover - import for type checkers only
    from numpy.typing import NDArray

logger = logging.getLogger(__name__)

#: How many samples the capture screen takes per student. Design doc section
#: 10 and AGENTS.md 12.10 both say five; LBPH wants several poses, and five
#: is as many as a person will stand still for.
ENROLLMENT_SAMPLES: int = 5

#: The LBPH distance at or below which a prediction is accepted as a match.
#: Calibrated against the 160x160 equalised patches this project stores: the
#: OpenCV default of DBL_MAX accepts everything, which is why it is never
#: used here.
FACE_MATCH_MAX_DISTANCE: float = 70.0

#: Between the two, the desk reports `LOW_CONFIDENCE`: a nearest neighbour
#: exists but is not close enough to put a name against a register.
LOW_CONFIDENCE_MAX_DISTANCE: float = 110.0

#: The distance at which confidence reaches zero. Twice the match threshold,
#: so an accepted match always reports at least 0.5 and the figure in the log
#: can be read as "how far inside the threshold this was".
CONFIDENCE_ZERO_DISTANCE: float = FACE_MATCH_MAX_DISTANCE * 2

#: Haar parameters. A face smaller than this in the frame is someone in the
#: background, not the student standing at the desk.
MIN_FACE_PIXELS: int = 80
DETECT_SCALE_FACTOR: float = 1.1
#: Five, not a stricter number: a cascade tuned to refuse false positives
#: refuses real faces too, and at this desk "no face found" costs an
#: operator a retry while a wrong box costs nothing -- the recogniser
#: rejects it a moment later anyway.
DETECT_MIN_NEIGHBOURS: int = 5


def confidence_for(distance: float) -> float:
    """Convert an LBPH distance into a 0-1 confidence, higher being better."""
    if distance is None or math.isinf(distance) or math.isnan(distance):
        return 0.0
    return max(0.0, min(1.0, 1.0 - distance / CONFIDENCE_ZERO_DISTANCE))


@dataclass(frozen=True)
class FaceMatch:
    """What the recogniser made of one patch.

    Both numbers are carried: `distance` exactly as OpenCV gave it, for
    anyone tuning the threshold, and `confidence` for everything that stores
    or displays a figure.
    """

    label: int | None
    distance: float
    confidence: float

    @property
    def matched(self) -> bool:
        return self.label is not None and self.distance <= FACE_MATCH_MAX_DISTANCE

    @property
    def near_miss(self) -> bool:
        """A nearest neighbour exists, but not close enough to accept."""
        return (
            self.label is not None
            and not self.matched
            and self.distance <= LOW_CONFIDENCE_MAX_DISTANCE
        )


#: What the recogniser returns when it holds no model at all.
NO_MATCH = FaceMatch(label=None, distance=math.inf, confidence=0.0)


@runtime_checkable
class FaceEngine(Protocol):
    """The interface AGENTS.md 12.2 requires the application to run against."""

    #: False on the fallback, so a screen can say the camera pipeline is
    #: unavailable instead of silently reporting "no match" forever.
    available: bool

    def detect(self, frame: NDArray) -> NDArray | None:
        """The largest face in the frame as a normalised patch, or None."""

    def enroll(self, samples: Sequence[tuple[int, NDArray]], *, replace: bool = False) -> None:
        """Add samples to the model, or rebuild it from them."""

    def verify(self, patch: NDArray) -> FaceMatch:
        """Match a normalised patch against the trained model."""


class NullFaceEngine:
    """The fallback used when OpenCV cannot be imported (AGENTS.md 12.2).

    Everything returns the honest empty answer: no face found, nothing
    trained, no match. The desk renders, the register works, and manual
    attendance is unaffected -- which is the whole point of the interface.
    """

    available = False

    def detect(self, frame: NDArray) -> NDArray | None:
        return None

    def enroll(self, samples: Sequence[tuple[int, NDArray]], *, replace: bool = False) -> None:
        return None

    def verify(self, patch: NDArray) -> FaceMatch:
        return NO_MATCH


class OpenCVFaceEngine:
    """Haar detection plus `cv2.face.LBPHFaceRecognizer` (design doc section 10).

    The recogniser is held in memory only. `enroll(replace=True)` rebuilds it
    from scratch, which is what revocation needs; `enroll()` on an existing
    model calls `update()`, so adding one student does not require decrypting
    everyone else's templates.
    """

    available = True

    def __init__(self) -> None:
        import cv2

        self._cv2 = cv2
        cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
        self._cascade = cv2.CascadeClassifier(cascade_path)
        if self._cascade.empty():
            raise RuntimeError(f"OpenCV's Haar cascade could not be loaded from {cascade_path}.")
        self._recogniser = None

    def detect(self, frame: NDArray) -> NDArray | None:
        cv2 = self._cv2
        gray = frame if getattr(frame, "ndim", 2) == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self._cascade.detectMultiScale(
            gray,
            scaleFactor=DETECT_SCALE_FACTOR,
            minNeighbors=DETECT_MIN_NEIGHBOURS,
            minSize=(MIN_FACE_PIXELS, MIN_FACE_PIXELS),
        )
        if len(faces) == 0:
            return None
        # The largest box: the person at the desk, not someone walking past
        # behind them.
        x, y, width, height = max(faces, key=lambda box: int(box[2]) * int(box[3]))
        return normalise(gray[y : y + height, x : x + width])

    def enroll(self, samples: Sequence[tuple[int, NDArray]], *, replace: bool = False) -> None:
        import numpy as np

        samples = list(samples)
        if replace:
            self._recogniser = None
        if not samples:
            return

        patches = [self._as_patch(patch) for _, patch in samples]
        labels = np.array([int(label) for label, _ in samples], dtype=np.int32)

        if self._recogniser is None:
            self._recogniser = self._cv2.face.LBPHFaceRecognizer_create()
            self._recogniser.train(patches, labels)
            return
        self._recogniser.update(patches, labels)

    def verify(self, patch: NDArray) -> FaceMatch:
        if self._recogniser is None:
            return NO_MATCH
        label, distance = self._recogniser.predict(self._as_patch(patch))
        if label is None or int(label) < 0:
            return NO_MATCH
        return FaceMatch(
            label=int(label),
            distance=float(distance),
            confidence=confidence_for(float(distance)),
        )

    def _as_patch(self, patch: NDArray) -> NDArray:
        """Guard the recogniser's contract: uint8, grayscale, 160x160."""
        import numpy as np

        array = np.asarray(patch, dtype=np.uint8)
        if array.shape != (PATCH_SIZE, PATCH_SIZE):
            array = normalise(array)
        return array


_engine: FaceEngine | None = None


def get_engine() -> FaceEngine:
    """The process's face engine, built once.

    The OpenCV engine is attempted and the Null one substituted on any import
    or load failure, logged once at WARNING so an operator reading the
    console can see which one is in use (D9).
    """
    global _engine
    if _engine is None:
        _engine = _build_engine()
    return _engine


def reset_engine() -> None:
    """Drop the cached engine, and with it the trained model.

    Called by revocation, and by any test that needs a clean recogniser. The
    model lives in memory only, so dropping the engine is the whole of
    "forget what was trained" (D8).
    """
    global _engine
    _engine = None


def _build_engine() -> FaceEngine:
    try:
        return OpenCVFaceEngine()
    except (ImportError, AttributeError, RuntimeError) as exc:
        logger.warning(
            "OpenCV face engine unavailable (%s). Falling back to NullFaceEngine: "
            "face verification will report no match, and manual attendance is "
            "unaffected.",
            exc,
        )
        return NullFaceEngine()
