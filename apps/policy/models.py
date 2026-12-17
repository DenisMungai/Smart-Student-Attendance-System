"""The attendance policy, editable in Settings rather than compiled in.

AGENTS.md section 10.4: the at-risk threshold, late window and warning stages
are policy, not constants. A bare `75` in attendance logic is a defect, so this
row is the only place those numbers exist.

There is deliberately no `time_format` field. Design doc decision 3 fixes
24-hour time system-wide; a user-editable setting would contradict it.

The model is a singleton. Callers use `SystemPolicy.load()` and never handle a
missing row, which is what lets services treat the policy as always present.
"""

from __future__ import annotations

from typing import Any, ClassVar

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

#: Stage names, worst last. The order is fixed; only the thresholds are policy.
WARNING_STAGE_NAMES: tuple[str, ...] = ("FIRST", "SECOND", "FINAL")

DEFAULT_WARNING_STAGES: list[dict[str, Any]] = [
    {"stage": "FIRST", "threshold": 75},
    {"stage": "SECOND", "threshold": 65},
    {"stage": "FINAL", "threshold": 50},
]


def default_warning_stages() -> list[dict[str, Any]]:
    """A fresh copy, so no two rows share one mutable default."""
    return [dict(stage) for stage in DEFAULT_WARNING_STAGES]


def validate_warning_stages(value: Any) -> None:
    """Reject a stage ladder that would make the warnings screen incoherent.

    Thresholds must descend strictly: a student who falls below the FINAL
    threshold has, by definition, already fallen below the first two, and the
    step-7 logic picks the lowest stage the rate clears.
    """
    if not isinstance(value, list):
        raise ValidationError("Warning stages must be a list.")
    if len(value) != len(WARNING_STAGE_NAMES):
        raise ValidationError(
            f"Expected exactly {len(WARNING_STAGE_NAMES)} warning stages, got {len(value)}."
        )

    previous: int | None = None
    for index, entry in enumerate(value):
        if not isinstance(entry, dict):
            raise ValidationError("Each warning stage must be an object.")

        expected_name = WARNING_STAGE_NAMES[index]
        if entry.get("stage") != expected_name:
            raise ValidationError(f"Warning stage {index + 1} must be named {expected_name}.")

        threshold = entry.get("threshold")
        if not isinstance(threshold, int) or isinstance(threshold, bool):
            raise ValidationError(f"{expected_name} threshold must be a whole number.")
        if not 0 <= threshold <= 100:
            raise ValidationError(f"{expected_name} threshold must be between 0 and 100.")
        if previous is not None and threshold >= previous:
            raise ValidationError(
                f"{expected_name} threshold must be lower than the stage before it."
            )
        previous = threshold


class SystemPolicy(models.Model):
    """Singleton. One row, pk=1, created on first read."""

    SINGLETON_PK: ClassVar[int] = 1

    at_risk_threshold = models.PositiveSmallIntegerField(
        default=75,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Attendance percentage below which a student is at risk.",
    )
    late_after_minutes = models.PositiveSmallIntegerField(
        default=10,
        validators=[MaxValueValidator(120)],
        help_text="Minutes after a session starts before an arrival counts as late.",
    )
    warning_stages = models.JSONField(
        default=default_warning_stages,
        validators=[validate_warning_stages],
    )
    institution_name = models.CharField(max_length=120, default="Northbridge University")
    registry_label = models.CharField(max_length=120, default="University Registry")

    class Meta:
        verbose_name = "system policy"
        verbose_name_plural = "system policy"

    def __str__(self) -> str:
        return f"{self.institution_name} attendance policy"

    def save(self, *args: Any, **kwargs: Any) -> None:
        """Force the singleton pk and refuse a second row.

        Refusing is deliberate. Quietly folding a second `create()` into an
        update of the existing row would discard whatever the registry had
        configured, without anyone noticing; an explained error does not.
        """
        if self._state.adding and type(self).objects.filter(pk=self.SINGLETON_PK).exists():
            raise ValidationError(
                "There is already a system policy. Edit the existing one rather "
                "than creating a second."
            )
        self.pk = self.SINGLETON_PK
        validate_warning_stages(self.warning_stages)
        super().save(*args, **kwargs)

    def delete(self, *args: Any, **kwargs: Any) -> None:
        raise ValidationError(
            "The system policy cannot be deleted. Edit its values in Settings instead."
        )

    def clean(self) -> None:
        super().clean()
        validate_warning_stages(self.warning_stages)

    @classmethod
    def load(cls) -> SystemPolicy:
        """The policy row, created with defaults if this is a fresh database."""
        policy, _ = cls.objects.get_or_create(pk=cls.SINGLETON_PK)
        return policy

    @property
    def short_name(self) -> str:
        """The wordmark's first line: NORTHBRIDGE, from Northbridge University."""
        return self.institution_name.split()[0] if self.institution_name else ""
