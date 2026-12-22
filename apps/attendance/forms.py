"""The roster form, and the bulk control that writes a whole roster at once.

A plain `formset_factory`, deliberately not a `modelformset_factory`. The
roster is "every enrolled student", but an `AttendanceRecord` exists only for
a student who has already been marked. A model formset over existing records
would silently omit everyone unmarked, and materialising `ABSENT` rows on a
GET would both mutate the database on a read and record an absence before the
class had happened. So each roster line is one plain form carrying a hidden
student ID, and `core.services.register` decides create-versus-update on save.

Nothing here decides a status. The form validates and cleans; the service
reads the cleaned row against what is stored (AGENTS.md section 6).
"""

from __future__ import annotations

from typing import Any

from django import forms

from core.services.register import STATUS_CHIPS, STATUS_CHOICES, RegisterRow, RosterEntry


class StatusRadioSelect(forms.RadioSelect):
    """The four statuses, each carrying its chip key.

    The key travels on the option so that the progressive enhancement in
    `shell.js` can recolour the chip to match the chosen status without
    holding a second copy of the mapping. `core.services.register` stays the
    one place a status is paired with a colour (AGENTS.md section 9.1).
    """

    def create_option(self, name, value, *args: Any, **kwargs: Any) -> dict[str, Any]:
        option = super().create_option(name, value, *args, **kwargs)
        chip = STATUS_CHIPS.get(str(value))
        if chip is not None:
            option["attrs"]["data-chip-key"] = chip.key
        return option


class AttendanceRowForm(forms.Form):
    """One roster line: who, whether they are here, and when."""

    student_id = forms.CharField(max_length=32, widget=forms.HiddenInput)
    present = forms.BooleanField(
        required=False,
        widget=forms.CheckboxInput(attrs={"class": "roster-check__input"}),
    )
    arrival = forms.TimeField(
        required=False,
        widget=forms.TimeInput(
            format="%H:%M",
            attrs={"type": "time", "class": "roster-time"},
        ),
    )
    departure = forms.TimeField(
        required=False,
        widget=forms.TimeInput(
            format="%H:%M",
            attrs={"type": "time", "class": "roster-time"},
        ),
    )
    status = forms.ChoiceField(
        choices=STATUS_CHOICES,
        widget=StatusRadioSelect(attrs={"class": "status-menu__radio"}),
    )

    def as_row(self) -> RegisterRow:
        """The cleaned line, in the shape `register.save_register` reads."""
        data = self.cleaned_data
        return RegisterRow(
            student_id=data["student_id"],
            present=data["present"],
            arrival=data["arrival"],
            departure=data["departure"],
            status=data["status"],
        )


AttendanceFormSet = forms.formset_factory(AttendanceRowForm, extra=0)


def initial_for(entries: list[RosterEntry]) -> list[dict[str, Any]]:
    """The formset's initial data: one dict per roster line, in roster order.

    Every field renders what is stored, which is what lets the service read
    "the submitted status differs from the stored one" as "the user changed
    the status" without a hidden marker the browser could lose.
    """
    return [
        {
            "student_id": entry.student.student_id,
            "present": entry.present,
            "arrival": entry.arrival,
            "departure": entry.departure,
            "status": entry.status,
        }
        for entry in entries
    ]
