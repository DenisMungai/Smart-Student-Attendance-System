"""The login form, the lecturer screens' forms, and the Settings screen's own.

`LecturerForm` is a `ModelForm` over `StaffUser`, because a lecturer *is* a
staff account with `role=LECTURER` (design doc section 8) rather than a record
in a parallel table.

Build-order step 10 adds the two forms the Settings screen posts for the
signed-in staff member: `StaffProfileForm` (their own identity and contact
details) and `OwnPasswordChangeForm` (their own password). They sit here, not
in a settings app, because both write `StaffUser`. The System tab's policy
form lives in `apps/policy/forms.py`, beside the model it writes.
"""

from __future__ import annotations

import logging
from typing import Any

from django import forms
from django.contrib.auth.forms import AuthenticationForm, PasswordChangeForm
from django.contrib.auth.password_validation import validate_password
from django.urls import reverse

from apps.academics.models import Course, Department
from apps.accounts.models import StaffUser
from core.services.academic_calendar import current_semester

logger = logging.getLogger(__name__)


class StaffAuthenticationForm(AuthenticationForm):
    """AuthenticationForm relabelled for university-email sign-in."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "That email and password do not match a staff account.",
        "inactive": "That staff account is no longer active. Contact the registry administrator.",
    }

    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields["username"].label = "University email"
        self.fields["username"].widget = forms.EmailInput(
            attrs={
                "autocomplete": "username",
                "autofocus": True,
                "class": "field__input",
                "placeholder": "name@northbridge.ac.ke",
            }
        )
        self.fields["password"].label = "Password"
        self.fields["password"].widget = forms.PasswordInput(
            attrs={"autocomplete": "current-password", "class": "field__input"}
        )


#: Placeholders transcribed verbatim from UI_Design/lecturerRegister.png.
LECTURER_PLACEHOLDERS: dict[str, str] = {
    "staff_id": "LEC-0142",
    "full_name": "Dr. Miriam Wambui",
    "phone": "+254 711 443 229",
    "email": "m.wambui@northbridge.ac.ke",
    "assigned_courses": "Search and select courses",
}

#: The gold notice under the form grid, retained from the screenshot per
#: design doc decision 16. The development note beside it is the template's.
LECTURER_FORM_NOTICE = (
    "An account invitation will be sent to the lecturer's university email "
    "after the record is saved."
)


def _style_lecturer_form(form: forms.Form) -> None:
    """Assign the widget classes, exactly as `StudentForm` and `CourseForm` do."""
    for name, field in form.fields.items():
        if isinstance(field.widget, forms.SelectMultiple):
            field.widget.attrs["class"] = "field__multiselect"
        elif isinstance(field.widget, forms.Select):
            field.widget.attrs["class"] = "field__select"
        else:
            field.widget.attrs["class"] = "field__input"
        if name in LECTURER_PLACEHOLDERS:
            field.widget.attrs["placeholder"] = LECTURER_PLACEHOLDERS[name]


class LecturerForm(forms.ModelForm):
    """Create or edit a lecturer account. Field order follows lecturerRegister.png.

    Two things are decided here rather than in a view:

    * **Assigned courses is not a model field.** `Course.lecturer` is the FK,
      so the control is a `ModelMultipleChoiceField` whose `save()` writes the
      reverse side: courses chosen here get this lecturer, and courses dropped
      here lose one.
    * **A new account gets an unusable password.** No email is sent (design
      doc decision 16), so the account cannot be signed into until an
      administrator sets a password from the profile. `must_change_password`
      records that state and drives the directory's amber chip.
    """

    assigned_courses = forms.ModelMultipleChoiceField(
        label="Assigned courses",
        # Assigned in __init__: a queryset evaluated at import time would pin
        # the course list to whatever the first request saw.
        queryset=None,
        required=False,
        widget=forms.SelectMultiple(attrs={"size": 6, "data-course-chips": ""}),
        help_text=(
            "Hold Ctrl (Cmd on macOS) to select more than one. Choosing a course "
            "another lecturer currently holds transfers it to this one. A course "
            "must always have a lecturer, so it cannot be removed here."
        ),
    )

    class Meta:
        model = StaffUser
        fields = ["staff_id", "full_name", "department", "phone", "email", "role"]
        labels = {
            "staff_id": "Lecturer ID",
            "full_name": "Lecturer name",
            "department": "Department",
            "phone": "Telephone number",
            "email": "Email address",
            "role": "Account role",
        }

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)

        self.fields["assigned_courses"].queryset = assignable_courses()
        self.fields["assigned_courses"].label_from_instance = _course_label
        self.fields["department"].queryset = Department.objects.all()
        self.fields["department"].empty_label = "Select a department"
        self.fields["department"].required = True
        # The screenshot marks Telephone number with an asterisk even though
        # the model allows it blank.
        self.fields["phone"].required = True
        self.fields["role"].initial = StaffUser.Role.LECTURER

        if self.instance.pk:
            self.fields["assigned_courses"].initial = self.instance.courses.values_list(
                "pk", flat=True
            )

        _style_lecturer_form(self)

    def clean_staff_id(self) -> str:
        return self.cleaned_data["staff_id"].strip()

    def clean_full_name(self) -> str:
        return " ".join(self.cleaned_data["full_name"].split())

    def clean_email(self) -> str:
        return self.cleaned_data["email"].strip().lower()

    def clean_assigned_courses(self):
        """Refuse to leave a course with no lecturer.

        `Course.lecturer` is not nullable: every screen that lists a course
        names who holds it, so "unassigned" is not a state this form may
        create. Releasing a course is therefore reassignment, which belongs on
        the course's own record -- and the error says so rather than dropping
        the change in silence.
        """
        chosen = self.cleaned_data.get("assigned_courses")
        if chosen is None or not self.instance.pk:
            return chosen

        chosen_ids = {course.pk for course in chosen}
        released = self.instance.courses.exclude(pk__in=chosen_ids).order_by("code")
        if released.exists():
            codes = ", ".join(released.values_list("code", flat=True))
            raise forms.ValidationError(
                f"{codes} would be left with no lecturer. A course must always name "
                "one, so reassign it from the course record before removing it here."
            )
        return chosen

    def save(self, commit: bool = True) -> StaffUser:
        """Save the account, then write the reverse side of the course FK."""
        lecturer = super().save(commit=False)
        creating = lecturer.pk is None
        if creating:
            # Never a usable password, and never one this code chose: an
            # administrator sets the first password from the profile.
            lecturer.set_unusable_password()
            lecturer.must_change_password = True

        if not commit:
            return lecturer

        lecturer.save()
        self._sync_courses(lecturer)
        if creating:
            log_invitation(lecturer)
        return lecturer

    def _sync_courses(self, lecturer: StaffUser) -> None:
        """Move the newly chosen courses onto this lecturer.

        `save()` rather than a queryset `update()`: `Course.save()` re-derives
        the course's department from its lecturer, and a transferred course
        whose department still named the previous holder would put it in the
        wrong row of the course directory's department filter.

        Nothing is released here -- `clean_assigned_courses` has already
        refused any removal, because the FK is not nullable.
        """
        chosen = self.cleaned_data.get("assigned_courses")
        if chosen is None:
            return
        chosen_ids = {course.pk for course in chosen}
        held_ids = set(lecturer.courses.values_list("pk", flat=True))

        for course in Course.objects.filter(pk__in=chosen_ids - held_ids):
            course.lecturer = lecturer
            course.save()


class LecturerPasswordResetForm(forms.Form):
    """An administrator sets a lecturer's password (design doc decision 16).

    No email is sent and no token is issued: the administrator types the
    password, reads it to the lecturer, and the account is flagged
    `must_change_password` until the lecturer chooses their own.
    """

    new_password = forms.CharField(
        label="New password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        strip=False,
    )
    confirm_password = forms.CharField(
        label="Confirm new password",
        widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
        strip=False,
    )

    def __init__(self, *args: Any, lecturer: StaffUser, **kwargs: Any) -> None:
        self.lecturer = lecturer
        super().__init__(*args, **kwargs)
        _style_lecturer_form(self)

    def clean_new_password(self) -> str:
        password = self.cleaned_data["new_password"]
        # The project's AUTH_PASSWORD_VALIDATORS decide what is strong enough;
        # this form never states a rule of its own.
        validate_password(password, self.lecturer)
        return password

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        new, confirm = cleaned.get("new_password"), cleaned.get("confirm_password")
        if new and confirm and new != confirm:
            self.add_error("confirm_password", "The two passwords do not match.")
        return cleaned

    def save(self) -> StaffUser:
        """Apply the password with `set_password`; the raw value is never stored."""
        lecturer = self.lecturer
        lecturer.set_password(self.cleaned_data["new_password"])
        lecturer.must_change_password = True
        lecturer.save(update_fields=["password", "must_change_password"])
        log_password_reset(lecturer)
        return lecturer


def assignable_courses():
    """Active course units in the current semester, for the multi-select.

    Falling back to every active course when no semester is marked current
    keeps the form usable on a database that has not been seeded, rather than
    offering an empty list with no explanation.
    """
    courses = Course.objects.filter(is_active=True).select_related("semester")
    semester = current_semester()
    if semester is not None:
        courses = courses.filter(semester=semester)
    return courses.order_by("code")


def _course_label(course: Course) -> str:
    """`EDU 306 · Curriculum Studies`, so the chip can read the code alone."""
    return f"{course.code} · {course.title}"


def log_invitation(lecturer: StaffUser) -> None:
    """Write the account invitation to the server console.

    Delivery is an explicit non-goal (design doc decision 16), so the
    invitation is logged rather than sent. The password is never part of it --
    there is none yet, and a logged password would be a password on disk.
    """
    logger.info(
        "Lecturer account invitation: %s (%s) <%s> may sign in at %s once an "
        "administrator sets an initial password from the lecturer profile. "
        "No email was sent and no password is recorded here.",
        lecturer.full_name,
        lecturer.staff_id,
        lecturer.email,
        reverse("login"),
    )


def log_password_reset(lecturer: StaffUser) -> None:
    """Record that a password was set, never what it was."""
    logger.info(
        "RESET: an initial password was set for %s (%s). The password itself "
        "is not logged; the account is flagged as pending a change.",
        lecturer.full_name,
        lecturer.staff_id,
    )


#: Placeholders for the Settings profile tab, transcribed from
#: UI_Design/settings.png.
PROFILE_PLACEHOLDERS: dict[str, str] = {
    "full_name": "Amina Mwangi",
    "email": "amina.mwangi@northbridge.ac.ke",
    "phone": "+254 700 123 456",
}


class StaffProfileForm(forms.ModelForm):
    """The signed-in staff member edits their own identity and contact details.

    Three fields are editable. `role` is rendered because the screenshot shows
    it in the 2x2 grid, but it is read-only and is not a field of this form:
    a staff member who could promote themselves to ADMIN would make the whole
    permission matrix decorative. `staff_id` is printed on the summary card
    and posted by nothing.

    The read-only control is `readonly` with `aria-disabled`, not `disabled`.
    A disabled control is skipped by some screen readers, which would hide a
    user's own role from them (UI spec section 9); the enforcement is this
    form's field list, never an HTML attribute.
    """

    role = forms.CharField(
        label="Role",
        required=False,
        widget=forms.TextInput(
            attrs={
                "readonly": True,
                "aria-disabled": "true",
                "tabindex": "-1",
            }
        ),
        help_text="Your role is set by the registry and cannot be changed here.",
    )

    class Meta:
        model = StaffUser
        fields = ["full_name", "email", "phone"]
        labels = {
            "full_name": "Full name",
            "email": "University email",
            "phone": "Telephone",
        }

    field_order = ["full_name", "email", "phone", "role"]

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["role"].initial = self.instance.role_label
        self.fields["phone"].required = True
        self.fields["email"].help_text = "You sign in with this address."
        for name, field in self.fields.items():
            field.widget.attrs["class"] = "field__input"
            if name in PROFILE_PLACEHOLDERS:
                field.widget.attrs["placeholder"] = PROFILE_PLACEHOLDERS[name]

    def clean_full_name(self) -> str:
        return " ".join(self.cleaned_data["full_name"].split())

    def clean_email(self) -> str:
        """Lower-cased, and unique by the model's own constraint.

        Login is by email (AGENTS.md section 11), so a collision would lock
        someone out of their account. `StaffUser.email` is `unique=True` and
        `ModelForm.validate_unique` enforces it against every other row.
        """
        return self.cleaned_data["email"].strip().lower()

    def clean(self) -> dict[str, Any]:
        cleaned = super().clean()
        # Posted or not, the role never reaches `cleaned_data` and so can
        # never reach the instance.
        cleaned.pop("role", None)
        return cleaned


class OwnPasswordChangeForm(PasswordChangeForm):
    """A staff member changes their own password.

    The self-service sibling of `LecturerPasswordResetForm`. Django's
    `PasswordChangeForm` already requires the current password and runs the
    project's `AUTH_PASSWORD_VALIDATORS`; this subclass states no rule of its
    own, relabels the three fields to the screen's wording, and clears
    `must_change_password`, because choosing your own password is exactly the
    event that flag is waiting for.
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["old_password"].label = "Current password"
        self.fields["new_password1"].label = "New password"
        self.fields["new_password2"].label = "Confirm new password"
        for field in self.fields.values():
            field.widget.attrs["class"] = "field__input"
            field.widget.attrs.pop("autofocus", None)

    def save(self, commit: bool = True) -> StaffUser:
        """Set the password and clear the pending-change flag."""
        user = super().save(commit=False)
        user.must_change_password = False
        if commit:
            user.save()
        log_own_password_change(user)
        return user


def log_own_password_change(user: StaffUser) -> None:
    """Record that a password changed, never the value and never a hash."""
    logger.info(
        "Password changed by its owner: %s (%s). The password itself is not logged.",
        user.full_name,
        user.staff_id,
    )
