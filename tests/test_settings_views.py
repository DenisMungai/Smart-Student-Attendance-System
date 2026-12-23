"""The Settings screen: its three tabs, its three saves, and who may do what.

Build-order step 10 (UI_Design/settings.png). The acceptance criterion the
design doc names for this step -- "threshold change in Settings visibly
changes the at-risk count and the warnings list" -- is asserted here against
the analysis and warnings screens themselves, not against the form.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.academics.models import ClassSession
from apps.attendance.models import AttendanceRecord
from apps.policy.models import SystemPolicy
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db

Status = AttendanceRecord.Status

SETTINGS = "/settings/"
NON_ADMIN_ROLES = ("FACULTY_COORDINATOR", "TIMETABLE_OFFICER", "LECTURER")


def body_of(response) -> str:
    return response.content.decode()


@pytest.fixture
def amina(staff_factory):
    """The administrator settings.png shows, with her screenshot values."""
    return staff_factory(
        role="ADMIN",
        full_name="Amina Mwangi",
        staff_id="ADM-0012",
        email="amina.mwangi@northbridge.ac.ke",
        phone="+254 700 123 456",
    )


@pytest.fixture
def signed_in(client, amina):
    client.force_login(amina)
    return amina


def policy_payload(**overrides) -> dict[str, object]:
    """A complete, valid System tab post."""
    policy = SystemPolicy.load()
    thresholds = {entry["stage"]: entry["threshold"] for entry in policy.warning_stages}
    payload = {
        "at_risk_threshold": policy.at_risk_threshold,
        "late_after_minutes": policy.late_after_minutes,
        "warning_stage_first": thresholds["FIRST"],
        "warning_stage_second": thresholds["SECOND"],
        "warning_stage_final": thresholds["FINAL"],
        "institution_name": policy.institution_name,
        "registry_label": policy.registry_label,
    }
    payload.update(overrides)
    return payload


# --- The screen (acceptance criteria 1-2) -----------------------------------


def test_the_screen_matches_the_screenshot(client, signed_in):
    response = client.get(reverse("settings"))
    body = body_of(response)

    assert response.status_code == 200
    assert "ADMINISTRATION" in body
    assert '<h1 class="page-header__title">Settings</h1>' in body
    assert "Manage your profile, security and notification preferences" in body
    assert "Save changes" in body
    assert "Amina Mwangi" in body
    assert "Registry Administrator" in body
    assert "Staff ID &middot; ADM-0012" in body
    assert "Active account" in body
    assert "Notification preferences" in body
    assert "Attendance warnings" in body
    assert "Enabled" in body
    assert "Security note" in body
    assert (
        "Your account uses university single sign-on. Password and recovery "
        "settings are managed by ICT Services." in body
    )


def test_the_placeholder_is_gone(client, signed_in):
    body = body_of(client.get(reverse("settings")))

    assert "is not built yet" not in body
    assert "step 10" not in body


def test_the_sidebar_highlights_settings_not_overview(client, signed_in):
    """The screenshot highlights Overview; every other screenshot does not."""
    body = body_of(client.get(reverse("settings")))
    active = body[body.index("nav-item--active") :][:1200]

    assert 'href="/settings/"' in active
    assert "Settings" in active


def test_the_development_note_sits_beside_the_retained_copy(client, signed_in):
    body = body_of(client.get(reverse("settings")))

    assert "In this build there is no single sign-on" in body
    assert "the Security tab changes your own" in body


def test_every_tab_is_a_url_that_works_without_javascript(client, signed_in):
    for tab, heading in (
        ("profile", "Notification preferences"),
        ("security", "Change your password"),
        ("system", "Attendance policy"),
    ):
        response = client.get(f"{SETTINGS}?tab={tab}")
        body = body_of(response)

        assert response.status_code == 200, tab
        assert heading in body, tab
        assert f'href="?tab={tab}"\n             aria-current="page"' in body, tab


def test_an_unknown_tab_falls_back_to_profile(client, signed_in):
    body = body_of(client.get(f"{SETTINGS}?tab=notifications"))

    assert "Notification preferences" in body
    assert "Change your password" not in body


def test_there_is_no_notifications_tab(client, signed_in):
    """AGENTS.md section 9.8: the tab itself is removed, not just its controls."""
    body = body_of(client.get(reverse("settings")))
    strip = body[body.index('aria-label="Settings sections"') :]
    strip = strip[: strip.index("</nav>")]

    assert "Profile" in strip
    assert "Security" in strip
    assert "System" in strip
    assert "Notifications" not in strip


def test_the_header_action_submits_the_open_tab(client, signed_in):
    for tab, form_id in (
        ("profile", "settings-profile-form"),
        ("security", "settings-security-form"),
        ("system", "settings-system-form"),
    ):
        body = body_of(client.get(f"{SETTINGS}?tab={tab}"))
        assert f'form="{form_id}"' in body, tab


# --- Profile (acceptance criteria 3-4, 10) ----------------------------------


def test_saving_the_profile_changes_name_email_and_telephone(client, signed_in):
    response = client.post(
        reverse("settings_profile"),
        {
            "full_name": "Amina W. Mwangi",
            "email": "a.mwangi@northbridge.ac.ke",
            "phone": "+254 711 000 111",
        },
        follow=True,
    )
    signed_in.refresh_from_db()

    assert signed_in.full_name == "Amina W. Mwangi"
    assert signed_in.email == "a.mwangi@northbridge.ac.ke"
    assert signed_in.phone == "+254 711 000 111"
    # UI spec section 8: the confirmation names the record and the action.
    assert "Your profile was saved for Amina W. Mwangi (ADM-0012)." in body_of(response)


def test_the_saved_name_reaches_the_top_bar_on_the_next_page(client, signed_in):
    client.post(
        reverse("settings_profile"),
        {
            "full_name": "Amina W. Mwangi",
            "email": signed_in.email,
            "phone": signed_in.phone,
        },
    )
    body = body_of(client.get(reverse("overview")))

    assert "Amina W. Mwangi" in body


def test_posting_a_role_or_a_staff_id_changes_neither(client, signed_in, staff_factory):
    lecturer = staff_factory(role="LECTURER", staff_id="LEC-0099")
    client.force_login(lecturer)

    client.post(
        reverse("settings_profile"),
        {
            "full_name": lecturer.full_name,
            "email": lecturer.email,
            "phone": "+254 700 000 001",
            "role": "ADMIN",
            "staff_id": "ADM-0001",
        },
    )
    lecturer.refresh_from_db()

    assert lecturer.role == "LECTURER"
    assert lecturer.staff_id == "LEC-0099"
    assert lecturer.phone == "+254 700 000 001"


def test_a_colliding_email_is_refused_against_the_field(client, signed_in, staff_factory):
    staff_factory(role="LECTURER", email="taken@northbridge.ac.ke")

    response = client.post(
        reverse("settings_profile"),
        {
            "full_name": signed_in.full_name,
            "email": "taken@northbridge.ac.ke",
            "phone": signed_in.phone,
        },
    )
    signed_in.refresh_from_db()
    body = body_of(response)

    assert response.status_code == 200
    assert signed_in.email == "amina.mwangi@northbridge.ac.ke"
    assert "field--invalid" in body
    assert "already exists" in body


def test_the_notification_row_prints_the_live_threshold_not_seventy_five(
    client, signed_in, policy_row
):
    """D4: the screenshot's 75 is policy, and policy is never typed out."""
    policy_row.at_risk_threshold = 70
    policy_row.save()

    body = body_of(client.get(reverse("settings")))

    assert "fall below the 70% threshold" in body
    assert "75% threshold" not in body


# --- Security (acceptance criterion 5) --------------------------------------


def test_changing_your_password_requires_the_current_one(client, signed_in):
    response = client.post(
        reverse("settings_security"),
        {
            "old_password": "not-the-password",
            "new_password1": "Fresh-Pass-9182",
            "new_password2": "Fresh-Pass-9182",
        },
    )
    signed_in.refresh_from_db()

    assert response.status_code == 200
    assert signed_in.check_password(PASSWORD)
    assert "old password was entered incorrectly" in body_of(response)


def test_a_correct_change_keeps_you_signed_in_and_clears_the_flag(client, signed_in):
    signed_in.must_change_password = True
    signed_in.save(update_fields=["must_change_password"])

    response = client.post(
        reverse("settings_security"),
        {
            "old_password": PASSWORD,
            "new_password1": "Fresh-Pass-9182",
            "new_password2": "Fresh-Pass-9182",
        },
        follow=True,
    )
    signed_in.refresh_from_db()

    assert signed_in.check_password("Fresh-Pass-9182")
    assert signed_in.must_change_password is False
    # Still signed in: the next page renders rather than redirecting to login.
    assert client.get(reverse("overview")).status_code == 200
    assert "Your password was changed for Amina Mwangi (ADM-0012)." in body_of(response)


def test_a_mismatched_confirmation_is_refused(client, signed_in):
    response = client.post(
        reverse("settings_security"),
        {
            "old_password": PASSWORD,
            "new_password1": "Fresh-Pass-9182",
            "new_password2": "Fresh-Pass-0000",
        },
    )
    signed_in.refresh_from_db()

    assert response.status_code == 200
    assert signed_in.check_password(PASSWORD)


def test_no_password_is_ever_written_to_the_log(client, signed_in, caplog):
    with caplog.at_level("INFO"):
        client.post(
            reverse("settings_security"),
            {
                "old_password": PASSWORD,
                "new_password1": "Fresh-Pass-9182",
                "new_password2": "Fresh-Pass-9182",
            },
        )

    logged = caplog.text
    assert "Password changed by its owner" in logged
    assert "Fresh-Pass-9182" not in logged
    assert PASSWORD not in logged
    assert signed_in.password not in logged


# --- System (acceptance criteria 6-9) ---------------------------------------


def test_the_system_tab_is_absent_for_every_other_role(client, staff_factory):
    for role in NON_ADMIN_ROLES:
        client.force_login(staff_factory(role=role))
        body = body_of(client.get(reverse("settings")))
        strip = body[body.index('aria-label="Settings sections"') :]
        strip = strip[: strip.index("</nav>")]

        assert "Profile" in strip, role
        assert "Security" in strip, role
        assert "System" not in strip, role


def test_the_system_tab_url_is_refused_with_an_explanation(client, staff_factory):
    for role in NON_ADMIN_ROLES:
        client.force_login(staff_factory(role=role))
        response = client.get(f"{SETTINGS}?tab=system")

        assert response.status_code == 403, role
        assert "Settings: system policy" in body_of(response), role


def test_a_policy_post_from_every_other_role_is_403_and_changes_nothing(
    client, staff_factory, policy_row
):
    for role in NON_ADMIN_ROLES:
        client.force_login(staff_factory(role=role))
        response = client.post(reverse("settings_system"), policy_payload(at_risk_threshold=99))
        policy_row.refresh_from_db()

        assert response.status_code == 403, role
        assert policy_row.at_risk_threshold == 75, role


def test_saving_the_policy_names_what_changed(client, signed_in, policy_row):
    response = client.post(
        reverse("settings_system"), policy_payload(at_risk_threshold=85), follow=True
    )
    policy_row.refresh_from_db()

    assert policy_row.at_risk_threshold == 85
    assert "System policy saved: At-risk threshold was changed." in body_of(response)


def test_a_stage_above_the_one_before_it_is_refused_against_that_field(
    client, signed_in, policy_row
):
    response = client.post(reverse("settings_system"), policy_payload(warning_stage_second=80))
    policy_row.refresh_from_db()
    body = body_of(response)

    assert response.status_code == 200
    # Nothing saved: the ladder the database holds is untouched.
    assert policy_row.warning_stages[1]["threshold"] == 65
    assert "SECOND threshold must be lower than the stage before it." in body
    # The message is attached to the SECOND box, not to the form as a whole.
    second = body[body.index("id_warning_stage_second") :][:1200]
    assert "must be lower than the stage before it" in second


def test_changing_the_institution_name_changes_the_sidebar_wordmark(client, signed_in, policy_row):
    client.post(reverse("settings_system"), policy_payload(institution_name="Eastvale University"))
    body = body_of(client.get(reverse("overview")))

    assert 'class="sidebar__wordmark">Eastvale<' in body


def test_the_numeric_fields_carry_the_models_own_limits(client, signed_in):
    body = body_of(client.get(f"{SETTINGS}?tab=system"))

    assert 'name="at_risk_threshold"' in body
    assert 'min="0" max="100"' in body
    assert 'min="0" max="120"' in body
    assert body.count('type="number"') == 5


def test_an_out_of_range_threshold_is_refused(client, signed_in, policy_row):
    response = client.post(reverse("settings_system"), policy_payload(at_risk_threshold=140))
    policy_row.refresh_from_db()

    assert response.status_code == 200
    assert policy_row.at_risk_threshold == 75


# --- The acceptance criterion the design doc names (criterion 7) ------------


@pytest.fixture
def thin_attendance(course, roster, admin_staff):
    """Four students, four different rates, so a moving threshold moves counts.

    Each student attends a different number of the four sessions, giving
    100%, 75%, 50% and 25%. Raising the at-risk threshold from 75 to 85 has
    to pull the 75% student into the at-risk group.
    """
    today = timezone.localdate()
    sessions = [
        ClassSession.objects.create(
            course=course,
            session_date=today - dt.timedelta(days=offset + 1),
            start_time=dt.time(10, 0),
            end_time=dt.time(12, 0),
            venue=course.venue,
        )
        for offset in range(4)
    ]
    for index, student in enumerate(roster):
        present = 4 - index
        for position, session in enumerate(sessions):
            AttendanceRecord.objects.create(
                session=session,
                student=student,
                status=Status.PRESENT if position < present else Status.ABSENT,
                marked_by=admin_staff,
            )
    return sessions


def test_raising_the_threshold_raises_the_at_risk_count_and_the_warning_list(
    client, signed_in, policy_row, thin_attendance
):
    before_analysis = body_of(client.get(reverse("analysis")))
    before_warnings = body_of(client.get(reverse("warnings")))

    client.post(reverse("settings_system"), policy_payload(at_risk_threshold=85))
    policy_row.refresh_from_db()

    after_analysis = body_of(client.get(reverse("analysis")))
    after_warnings = body_of(client.get(reverse("warnings")))

    assert policy_row.at_risk_threshold == 85
    # The student sitting at exactly 75% is below 85% and above 75%, so they
    # appear on both screens only after the change.
    assert before_analysis != after_analysis
    assert _student_rows(before_warnings) < _student_rows(after_warnings)


def _student_rows(body: str) -> int:
    """How many students the warnings table lists."""
    return body.count('class="person__name"')
