"""The consent checkbox, and the desk's session selector.

Both are real Django forms rather than hand-built `<input>` tags
(AGENTS.md section 14), so the required checkbox produces a field error
below the control instead of a disabled button that mimes a reason without
stating one (D4).
"""

from __future__ import annotations

from django import forms

from apps.academics.models import ClassSession

#: The label `UI_Design/faceConsent.png` prints beside the green checkbox.
EXPLAINED_LABEL = "Student consent form has been explained and signed"


class FaceConsentForm(forms.Form):
    """One required checkbox. Nothing is recorded while it is clear."""

    explained_confirmed = forms.BooleanField(
        label=EXPLAINED_LABEL,
        required=True,
        error_messages={
            "required": (
                "Confirm that the consent form was explained and signed before "
                "recording consent. No face data is stored without it."
            )
        },
        widget=forms.CheckboxInput(attrs={"class": "field__checkbox"}),
    )


class SessionSelectForm(forms.Form):
    """Which class session a scan marks attendance against.

    Required, never inferred: `AttendanceRecord` is unique per (session,
    student) and cannot exist without one, and concurrent live sessions are
    normal, so "the live session" is not a thing the desk may guess
    (AGENTS.md 12.9).
    """

    session = forms.ModelChoiceField(
        queryset=ClassSession.objects.none(),
        required=True,
        label="Class session",
        empty_label="Choose a class session",
        error_messages={"required": "Choose the class session this scan marks attendance for."},
        widget=forms.Select(attrs={"class": "field__select"}),
    )

    def __init__(self, *args: object, sessions=None, **kwargs: object) -> None:
        super().__init__(*args, **kwargs)
        if sessions is not None:
            self.fields["session"].queryset = sessions
        self.fields["session"].label_from_instance = _session_label


def _session_label(session: ClassSession) -> str:
    """`CSC 214 - 16 Nov 2026, 10:00-12:00 - LT 3`, in the option list."""
    day = session.session_date
    return (
        f"{session.course.code} \u00b7 {day.day:02d} {day.strftime('%b')} {day.year}, "
        f"{session.time_display} \u00b7 {session.venue}"
    )
