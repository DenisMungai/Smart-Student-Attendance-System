"""Form behaviour shared by every screen that posts one.

UI spec section 8 requires the first invalid field to receive focus after a
failed submission. That is a property of the form, not of any one screen, so
it lives here rather than being written again in each view.
"""

from __future__ import annotations

from django.forms import Form


def focus_first_error(form: Form) -> None:
    """Move `autofocus` onto the first field that failed validation.

    Falls back to the first field when only non-field errors are present, so
    the keyboard never lands nowhere after a rejected submission.
    """
    for field in form.fields.values():
        field.widget.attrs.pop("autofocus", None)

    for name, field in form.fields.items():
        if form.errors.get(name):
            field.widget.attrs["autofocus"] = True
            return

    if form.fields:
        first = next(iter(form.fields.values()))
        first.widget.attrs["autofocus"] = True
