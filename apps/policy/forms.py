"""The first editing surface the policy app has had.

`SystemPolicy` has been editable only through the Django admin since
build-order step 2. The System tab of Settings is its real editor, and this is
the form behind it.

Two decisions are made here rather than in the view or the template:

* **The three warning stages are three integer fields, not a JSON textarea.**
  The stored shape is a list of ``{"stage": ..., "threshold": ...}`` objects,
  which is a sensible way to persist a fixed ladder and an unusable way to ask
  a registrar for three numbers. The form takes the numbers and reassembles
  the shape.
* **The descending-order rule is not restated.** `validate_warning_stages` on
  the model is the authority; this form calls it and re-raises whatever it
  says against the field the message is about, so there is exactly one place
  that knows a FINAL threshold must sit below a SECOND one.
"""

from __future__ import annotations

from typing import Any

from django import forms
from django.core.exceptions import ValidationError

from apps.policy.models import (
    WARNING_STAGE_NAMES,
    SystemPolicy,
    validate_warning_stages,
)

#: Stage name -> the form field that carries its threshold. The order of
#: `WARNING_STAGE_NAMES` is the ladder's order and is not configurable, so the
#: mapping is written out rather than generated from a loop variable.
STAGE_FIELDS: dict[str, str] = {
    "FIRST": "warning_stage_first",
    "SECOND": "warning_stage_second",
    "FINAL": "warning_stage_final",
}


def _threshold_field(label: str, help_text: str) -> forms.IntegerField:
    """A 0-100 percentage box whose browser limits match the model's."""
    return forms.IntegerField(
        label=label,
        min_value=0,
        max_value=100,
        help_text=help_text,
        widget=forms.NumberInput(attrs={"min": 0, "max": 100, "step": 1}),
    )


class SystemPolicyForm(forms.ModelForm):
    """Edit the singleton policy row (UI_Design/settings.png, System tab)."""

    warning_stage_first = _threshold_field(
        "First warning below",
        "percent \u2014 the mildest stage, and the highest threshold.",
    )
    warning_stage_second = _threshold_field(
        "Second warning below",
        "percent \u2014 must be lower than the first stage.",
    )
    warning_stage_final = _threshold_field(
        "Final warning below",
        "percent \u2014 the most serious stage, and the lowest threshold.",
    )

    class Meta:
        model = SystemPolicy
        fields = [
            "at_risk_threshold",
            "late_after_minutes",
            "institution_name",
            "registry_label",
        ]
        labels = {
            "at_risk_threshold": "At-risk threshold",
            "late_after_minutes": "Late after",
            "institution_name": "Institution name",
            "registry_label": "Registry label",
        }
        help_texts = {
            "at_risk_threshold": (
                "percent \u2014 a student below this attendance rate is at risk."
            ),
            "late_after_minutes": (
                "minutes \u2014 an arrival later than this past the start time is Late."
            ),
            "institution_name": "Printed on every report and shown in the sidebar wordmark.",
            "registry_label": "The second line of the sidebar wordmark.",
        }
        widgets = {
            "at_risk_threshold": forms.NumberInput(attrs={"min": 0, "max": 100, "step": 1}),
            "late_after_minutes": forms.NumberInput(attrs={"min": 0, "max": 120, "step": 1}),
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._apply_stage_initials()
        for field in self.fields.values():
            field.widget.attrs["class"] = "field__input"

    def _apply_stage_initials(self) -> None:
        """Unpack the stored ladder into the three visible boxes."""
        stored = {
            entry.get("stage"): entry.get("threshold")
            for entry in self.instance.warning_stages or []
            if isinstance(entry, dict)
        }
        for stage, field_name in STAGE_FIELDS.items():
            self.fields[field_name].initial = stored.get(stage)

    def clean(self) -> dict[str, Any]:
        """Reassemble the ladder and let the model's validator judge it."""
        cleaned = super().clean()
        thresholds = [cleaned.get(STAGE_FIELDS[stage]) for stage in WARNING_STAGE_NAMES]
        if any(threshold is None for threshold in thresholds):
            # A stage box was empty or out of range; its own error is already
            # on the field, and a ladder with a hole in it cannot be judged.
            return cleaned

        stages = [
            {"stage": stage, "threshold": threshold}
            for stage, threshold in zip(WARNING_STAGE_NAMES, thresholds, strict=True)
        ]
        try:
            validate_warning_stages(stages)
        except ValidationError as exc:
            self._report_stage_error(exc)
            return cleaned

        self.instance.warning_stages = stages
        return cleaned

    def _report_stage_error(self, exc: ValidationError) -> None:
        """Attach the model's own message to the stage box it is about."""
        for message in exc.messages:
            field = next(
                (STAGE_FIELDS[stage] for stage in WARNING_STAGE_NAMES if message.startswith(stage)),
                None,
            )
            self.add_error(field, message)

    def changed_labels(self) -> list[str]:
        """Human labels for the fields this submission actually altered.

        "Settings saved" does not tell a registrar that the at-risk threshold
        moved (UI spec section 8), so the view's confirmation names what
        changed. The form owns this because only the form knows both the
        changed field names and their labels.
        """
        return [str(self.fields[name].label) for name in self.changed_data if name in self.fields]
