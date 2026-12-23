"""The engine: detection, matching, the distance-to-confidence conversion,
and the fallback that must exist when OpenCV does not.

Acceptance criterion 11 is the last test here: with `cv2` unimportable, the
engine must still be usable and must report no match.
"""

from __future__ import annotations

import builtins
import math

import numpy as np
import pytest

from core.services import face_engine


@pytest.fixture(autouse=True)
def fresh_engine():
    """Each test gets its own untrained engine; none leaks into the next."""
    face_engine.reset_engine()
    yield
    face_engine.reset_engine()


def a_patch(seed: int) -> np.ndarray:
    """A deterministic 160x160 patch standing in for one person's face.

    Blocks rather than per-pixel noise, and the difference matters: LBPH
    compares histograms of *local* binary patterns, and two uniformly noisy
    images have near-identical ones however different they look to a human
    eye. Upscaled 8x8 blocks give each seed its own local texture, which is
    the property a real face has and pixel noise does not.
    """
    import cv2

    rng = np.random.default_rng(seed)
    blocks = rng.integers(0, 255, (8, 8), dtype=np.uint8)
    return cv2.resize(
        blocks,
        (face_engine.PATCH_SIZE, face_engine.PATCH_SIZE),
        interpolation=cv2.INTER_NEAREST,
    )


# --- The distance-to-confidence conversion (D3) ------------------------------


def test_zero_distance_is_full_confidence():
    assert face_engine.confidence_for(0.0) == 1.0


def test_confidence_falls_as_distance_rises():
    near = face_engine.confidence_for(10.0)
    far = face_engine.confidence_for(60.0)
    assert near > far > 0


def test_an_accepted_match_always_reports_at_least_half_confidence():
    """The threshold is half of the zero point, so the figure reads sensibly."""
    assert face_engine.confidence_for(face_engine.FACE_MATCH_MAX_DISTANCE) == pytest.approx(0.5)


def test_confidence_is_clamped_to_zero_rather_than_going_negative():
    assert face_engine.confidence_for(10_000.0) == 0.0
    assert face_engine.confidence_for(math.inf) == 0.0


def test_the_threshold_is_a_named_constant_not_a_bare_number():
    assert isinstance(face_engine.FACE_MATCH_MAX_DISTANCE, float)
    assert face_engine.FACE_MATCH_MAX_DISTANCE < face_engine.LOW_CONFIDENCE_MAX_DISTANCE
    assert face_engine.ENROLLMENT_SAMPLES == 5


# --- FaceMatch's three states -----------------------------------------------


def test_a_close_match_is_a_match():
    match = face_engine.FaceMatch(label=7, distance=20.0, confidence=0.85)
    assert match.matched is True
    assert match.near_miss is False


def test_a_middling_distance_is_a_near_miss_not_a_match():
    """LOW_CONFIDENCE and NO_MATCH are different answers to the operator."""
    distance = (face_engine.FACE_MATCH_MAX_DISTANCE + face_engine.LOW_CONFIDENCE_MAX_DISTANCE) / 2
    match = face_engine.FaceMatch(
        label=7, distance=distance, confidence=face_engine.confidence_for(distance)
    )
    assert match.matched is False
    assert match.near_miss is True


def test_a_distant_neighbour_is_neither():
    match = face_engine.FaceMatch(label=7, distance=400.0, confidence=0.0)
    assert match.matched is False
    assert match.near_miss is False


def test_no_match_is_neither():
    assert face_engine.NO_MATCH.matched is False
    assert face_engine.NO_MATCH.near_miss is False


# --- NullFaceEngine (AGENTS.md 12.2) ----------------------------------------


def test_the_null_engine_detects_nothing_trains_nothing_and_matches_nothing():
    engine = face_engine.NullFaceEngine()

    assert engine.available is False
    assert engine.detect(a_patch(1)) is None
    assert engine.enroll([(1, a_patch(1))]) is None
    assert engine.verify(a_patch(1)) is face_engine.NO_MATCH


def test_the_null_engine_satisfies_the_protocol():
    assert isinstance(face_engine.NullFaceEngine(), face_engine.FaceEngine)


# --- OpenCVFaceEngine --------------------------------------------------------


def test_the_opencv_engine_is_the_one_in_use_on_this_install():
    """Guards the rest of this file: a silent fallback would void it."""
    pytest.importorskip("cv2")
    assert isinstance(face_engine.get_engine(), face_engine.OpenCVFaceEngine)


def test_an_untrained_recogniser_reports_no_match():
    pytest.importorskip("cv2")
    assert face_engine.get_engine().verify(a_patch(1)) is face_engine.NO_MATCH


def test_an_enrolled_patch_matches_itself_and_a_stranger_does_not():
    pytest.importorskip("cv2")
    engine = face_engine.get_engine()
    engine.enroll([(11, a_patch(1)), (11, a_patch(2))], replace=True)

    mine = engine.verify(a_patch(1))
    assert mine.label == 11
    assert mine.matched is True
    assert mine.confidence > 0.5

    stranger = engine.verify(a_patch(99))
    assert stranger.matched is False


def test_enrolling_again_extends_the_model_rather_than_replacing_it():
    """Incremental enrollment: adding one student keeps the others matchable."""
    pytest.importorskip("cv2")
    engine = face_engine.get_engine()
    engine.enroll([(11, a_patch(1))], replace=True)
    engine.enroll([(22, a_patch(5))])

    assert engine.verify(a_patch(1)).label == 11
    assert engine.verify(a_patch(5)).label == 22


def test_replace_discards_the_previous_model():
    """What revocation relies on: a rebuilt model forgets the deleted student."""
    pytest.importorskip("cv2")
    engine = face_engine.get_engine()
    engine.enroll([(11, a_patch(1))], replace=True)
    engine.enroll([(22, a_patch(5))], replace=True)

    assert engine.verify(a_patch(5)).label == 22
    assert engine.verify(a_patch(1)).label != 11


def test_replacing_with_nothing_leaves_a_recogniser_that_matches_nothing():
    pytest.importorskip("cv2")
    engine = face_engine.get_engine()
    engine.enroll([(11, a_patch(1))], replace=True)
    engine.enroll([], replace=True)

    assert engine.verify(a_patch(1)) is face_engine.NO_MATCH


def test_detection_finds_no_face_in_a_blank_frame():
    pytest.importorskip("cv2")
    blank = np.zeros((240, 320), dtype=np.uint8)
    assert face_engine.get_engine().detect(blank) is None


# --- The fallback is chosen by failure, not by a setting (D9) ----------------


def _refuse_cv2():
    """An `__import__` that fails for cv2 and passes everything else through."""
    real_import = builtins.__import__

    def patched(name, *args, **kwargs):
        if name == "cv2" or name.startswith("cv2."):
            raise ImportError("No module named 'cv2'")
        return real_import(name, *args, **kwargs)

    return patched


def test_with_cv2_unimportable_the_engine_is_the_null_one(monkeypatch):
    """Acceptance criterion 11, proved by patching the import itself."""
    # Built before cv2 is taken away: the fixture is scenery, the engine is
    # what is under test.
    patch = a_patch(1)

    monkeypatch.setattr(builtins, "__import__", _refuse_cv2())
    face_engine.reset_engine()

    engine = face_engine.get_engine()
    assert isinstance(engine, face_engine.NullFaceEngine)
    assert engine.available is False
    assert engine.verify(patch) is face_engine.NO_MATCH
    assert engine.detect(patch) is None


def test_the_fallback_is_logged_so_an_operator_can_see_which_engine_runs(monkeypatch, caplog):
    monkeypatch.setattr(builtins, "__import__", _refuse_cv2())
    face_engine.reset_engine()

    with caplog.at_level("WARNING", logger="core.services.face_engine"):
        face_engine.get_engine()

    assert "NullFaceEngine" in caplog.text
