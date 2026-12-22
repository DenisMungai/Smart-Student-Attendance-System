"""The registration and edit form.

A Django `ModelForm`, never hand-built fields in the template (AGENTS.md
section 14): uniqueness, the email format and the year choices are all
declared once on the model and enforced here for free.

The photograph is the one field with behaviour of its own. `clean_photograph`
hands the upload to `core.services.images`, which refuses anything that is not
a decodable JPG or PNG and returns the re-encoded bytes that will be stored.
The error lands on the photograph field, so it renders below the control
rather than as a 500.
"""

from __future__ import annotations

from typing import Any

from django import forms

from apps.academics.models import Department, Programme
from apps.students.models import YEAR_CHOICES, Student
from core.services.images import ACCEPTED_LABEL, MAX_UPLOAD_LABEL, process_photograph

#: Placeholders transcribed from UI_Design/register.png.
PLACEHOLDERS: dict[str, str] = {
    "student_id": "STU2025001",
    "registration_number": "REG/2025/1045",
    "full_name": "John Mwangi Kamau",
    "email": "john.mwangi@students.ac.ke",
    "phone": "0712 345 678",
}

PHOTO_CONSTRAINT = f"{ACCEPTED_LABEL} · maximum {MAX_UPLOAD_LABEL}"


class StudentForm(forms.ModelForm):
    """Create or edit a student record. Field order follows UI spec 6.4."""

    # A plain FileField, not the ImageField the model declares. The form
    # field's own decoding would run first and answer every bad upload --
    # including a 6 MB one -- with "not an image or a corrupted image".
    # `core.services.images` has to see the file to say which rule it broke,
    # and the user needs to be told whether to resize or to pick another file.
    # FileInput, not the default ClearableFileInput: the "Currently: ... Clear"
    # markup it adds once a record has a photograph would appear unstyled
    # beside the circular preview, and nothing in register.png offers it.
    photograph = forms.FileField(
        required=False,
        label="Student photograph",
        widget=forms.FileInput,
    )

    class Meta:
        model = Student
        fields = [
            "student_id",
            "year_of_study",
            "registration_number",
            "phone",
            "full_name",
            "email",
            "programme",
            "department",
            "photograph",
        ]
        labels = {
            "student_id": "Student ID",
            "year_of_study": "Year of study",
            "registration_number": "Registration no.",
            "phone": "Telephone",
            "full_name": "Full name",
            "email": "Email address",
            "programme": "Programme",
            "department": "Department",
            "photograph": "Student photograph",
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        for name, placeholder in PLACEHOLDERS.items():
            self.fields[name].widget.attrs["placeholder"] = placeholder

        for name, field in self.fields.items():
            if name == "photograph":
                field.widget.attrs["accept"] = "image/jpeg,image/png"
                field.widget.attrs["class"] = "photo-upload__input"
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "field__select"
            else:
                field.widget.attrs["class"] = "field__input"

        # The screenshot's selects read as names, and both lists are short
        # reference tables; ordering comes from the models' Meta.
        self.fields["programme"].queryset = Programme.objects.select_related("department")
        self.fields["department"].queryset = Department.objects.all()
        self.fields["programme"].empty_label = "Select a programme"
        self.fields["department"].empty_label = "Select a department"
        # Django's bare "---------" is not a label; register.png's selects read
        # as words.
        self.fields["year_of_study"].choices = [
            ("", "Select a year"),
            *YEAR_CHOICES,
        ]

        # Telephone and email carry asterisks in register.png.
        self.fields["phone"].required = True
        self.fields["email"].required = True
        self.fields["photograph"].required = False

    def clean_student_id(self) -> str:
        return self.cleaned_data["student_id"].strip()

    def clean_registration_number(self) -> str:
        return self.cleaned_data["registration_number"].strip()

    def clean_full_name(self) -> str:
        return " ".join(self.cleaned_data["full_name"].split())

    def clean_photograph(self):
        """Re-encode the upload, or keep whatever is already stored."""
        uploaded = self.cleaned_data.get("photograph")
        if not uploaded or not hasattr(uploaded, "read"):
            # Unchanged on an edit, or simply not supplied.
            return uploaded
        return process_photograph(uploaded, stem=self._photo_stem())

    def _photo_stem(self) -> str:
        student_id = (self.data.get("student_id") or "student").strip()
        return "".join(char if char.isalnum() else "-" for char in student_id).lower()
