"""Settings -> Staff: creating and managing the three non-lecturer roles.

Added after build-order step 10. The screenshots have no screen for creating
a faculty coordinator, a timetable officer or a second administrator, and
before this the only route to one was `createsuperuser` -- while an account
created at `/lecturers/add/` with any role but LECTURER then appeared on no
screen at all, because the Lecturers directory filters on that role.

These prove the new tab does the job, that it is the administrator's alone,
and that the lecturer screens the screenshots *do* specify are untouched.
"""

from __future__ import annotations

import pytest
from django.urls import reverse
from django.utils.html import escape

from apps.accounts.forms import LecturerForm, StaffAccountForm
from apps.accounts.models import StaffUser
from core.services import lecturer_directory
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db

SETTINGS = "/settings/"
STAFF_TAB = f"{SETTINGS}?tab=staff"
NON_ADMIN_ROLES = ("FACULTY_COORDINATOR", "TIMETABLE_OFFICER", "LECTURER")
NEW_PASSWORD = "Fresh-Staff-Pass-7781"


def body_of(response) -> str:
    return response.content.decode()


@pytest.fixture
def signed_in_admin(client, admin_staff, teaching_period):
    client.force_login(admin_staff)
    return admin_staff


def staff_payload(**overrides) -> dict[str, object]:
    payload = {
        "staff_id": "FAC-0021",
        "full_name": "Grace Wanjiru",
        "email": "g.wanjiru@northbridge.ac.ke",
        "phone": "+254 711 443 229",
        "role": "FACULTY_COORDINATOR",
        "department": "",
        "assigned_courses": [],
    }
    payload.update(overrides)
    return payload


# --- The tab itself ---------------------------------------------------------


def test_the_staff_tab_is_offered_to_the_administrator(client, signed_in_admin):
    body = body_of(client.get(STAFF_TAB))
    strip = body[body.index('aria-label="Settings sections"') :]
    strip = strip[: strip.index("</nav>")]

    assert "Staff" in strip
    assert "Add a staff member" in body
    assert 'href="?tab=staff"' in body


def test_the_tab_strip_is_four_wide_again(client, signed_in_admin):
    """settings.png draws four tabs; step 10 left three."""
    body = body_of(client.get(SETTINGS))
    strip = body[body.index('aria-label="Settings sections"') :]
    strip = strip[: strip.index("</nav>")]

    assert strip.count('<a class="tabs__tab') == 4
    assert "Notifications" not in strip


def test_the_table_lists_every_role_not_only_lecturers(client, signed_in_admin, staff_factory):
    coordinator = staff_factory(role="FACULTY_COORDINATOR", full_name="Sam Kamau")
    officer = staff_factory(role="TIMETABLE_OFFICER", full_name="Joan Barasa")
    body = body_of(client.get(STAFF_TAB))

    for member in (coordinator, officer, signed_in_admin):
        assert member.staff_id in body, member.role


def test_the_table_can_be_filtered_by_role(client, signed_in_admin, staff_factory):
    coordinator = staff_factory(role="FACULTY_COORDINATOR")
    officer = staff_factory(role="TIMETABLE_OFFICER")

    body = body_of(client.get(f"{STAFF_TAB}&role=FACULTY_COORDINATOR"))

    assert coordinator.staff_id in body
    assert officer.staff_id not in body


def test_the_table_can_be_searched(client, signed_in_admin, staff_factory):
    wanted = staff_factory(role="TIMETABLE_OFFICER", full_name="Joan Barasa")
    other = staff_factory(role="FACULTY_COORDINATOR", full_name="Sam Kamau")

    body = body_of(client.get(f"{STAFF_TAB}&q=Barasa"))

    assert wanted.staff_id in body
    assert other.staff_id not in body


# --- Creating an account (acceptance criteria 1-3) --------------------------


@pytest.mark.parametrize(
    "role,staff_id",
    [
        ("FACULTY_COORDINATOR", "FAC-0021"),
        ("TIMETABLE_OFFICER", "TTO-0009"),
        ("ADMIN", "ADM-0030"),
        ("LECTURER", "LEC-0300"),
    ],
)
def test_an_administrator_creates_an_account_of_any_role(
    client, signed_in_admin, reference_data, role, staff_id
):
    department = reference_data["department"].pk if role == "LECTURER" else ""
    response = client.post(
        reverse("settings_staff"),
        staff_payload(
            role=role,
            staff_id=staff_id,
            email=f"{staff_id.lower()}@northbridge.ac.ke",
            department=department,
        ),
        follow=True,
    )
    created = StaffUser.objects.get(staff_id=staff_id)

    assert created.role == role
    assert created.full_name == "Grace Wanjiru"
    assert f"account created for Grace Wanjiru ({staff_id})" in body_of(response)


def test_an_administrator_can_be_created_without_a_department(client, signed_in_admin):
    """`StaffUser.department` is nullable for exactly this reason."""
    client.post(
        reverse("settings_staff"),
        staff_payload(role="ADMIN", staff_id="ADM-0030", department=""),
    )
    created = StaffUser.objects.get(staff_id="ADM-0030")

    assert created.department is None


def test_a_lecturer_still_needs_a_department(client, signed_in_admin):
    response = client.post(
        reverse("settings_staff"),
        staff_payload(role="LECTURER", staff_id="LEC-0300", department=""),
    )

    assert response.status_code == 200
    assert not StaffUser.objects.filter(staff_id="LEC-0300").exists()
    assert "A lecturer must belong to a department" in body_of(response)


def test_a_non_lecturer_is_saved_holding_no_courses(client, signed_in_admin, course):
    """Posted or not, `Course.lecturer` only ever points at a lecturer."""
    client.post(
        reverse("settings_staff"),
        staff_payload(role="FACULTY_COORDINATOR", assigned_courses=[course.pk]),
    )
    created = StaffUser.objects.get(staff_id="FAC-0021")
    course.refresh_from_db()

    assert created.courses.count() == 0
    assert course.lecturer != created


def test_a_new_account_cannot_be_signed_into_until_a_password_is_set(client, signed_in_admin):
    client.post(reverse("settings_staff"), staff_payload())
    created = StaffUser.objects.get(staff_id="FAC-0021")

    assert created.has_usable_password() is False
    assert created.must_change_password is True
    assert created.account_state.label == "Pending reset"


def test_the_invitation_reaches_the_console_and_carries_no_password(
    client, signed_in_admin, caplog
):
    with caplog.at_level("INFO"):
        client.post(reverse("settings_staff"), staff_payload())

    logged = caplog.text
    created = StaffUser.objects.get(staff_id="FAC-0021")

    # The invitation names the role it is actually for, and the screen that
    # issues the first password -- Settings -> Staff, not the lecturer
    # profile, which does not list a coordinator at all.
    assert "Faculty Coordinator account invitation" in logged
    assert "Settings -> Staff" in logged
    assert "lecturer profile" not in logged
    assert "g.wanjiru@northbridge.ac.ke" in logged
    assert created.password not in logged


def test_a_duplicate_email_or_staff_id_is_refused(client, signed_in_admin, staff_factory):
    existing = staff_factory(role="LECTURER")

    for field, value in (("email", existing.email), ("staff_id", existing.staff_id)):
        response = client.post(reverse("settings_staff"), staff_payload(**{field: value}))

        assert response.status_code == 200, field
        assert "already exists" in body_of(response), field


# --- Managing an account (acceptance criterion 6) ---------------------------


def test_a_coordinators_password_can_be_set_and_they_can_then_sign_in(
    client, signed_in_admin, staff_factory
):
    coordinator = staff_factory(role="FACULTY_COORDINATOR")
    coordinator.set_unusable_password()
    coordinator.save(update_fields=["password"])

    client.post(
        reverse("settings_staff_password", args=[coordinator.staff_id]),
        {"new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
    )
    coordinator.refresh_from_db()

    assert coordinator.check_password(NEW_PASSWORD)
    client.logout()
    assert client.login(username=coordinator.email, password=NEW_PASSWORD)


def test_setting_a_password_never_logs_it(client, signed_in_admin, staff_factory, caplog):
    coordinator = staff_factory(role="FACULTY_COORDINATOR")

    with caplog.at_level("INFO"):
        client.post(
            reverse("settings_staff_password", args=[coordinator.staff_id]),
            {"new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
        )

    coordinator.refresh_from_db()
    assert "RESET:" in caplog.text
    assert NEW_PASSWORD not in caplog.text
    assert coordinator.password not in caplog.text


def test_a_mismatched_password_is_refused_and_nothing_changes(
    client, signed_in_admin, staff_factory
):
    coordinator = staff_factory(role="FACULTY_COORDINATOR")

    client.post(
        reverse("settings_staff_password", args=[coordinator.staff_id]),
        {"new_password": NEW_PASSWORD, "confirm_password": "something-else"},
    )
    coordinator.refresh_from_db()

    assert coordinator.check_password(PASSWORD)


def test_a_coordinator_can_be_deactivated(client, signed_in_admin, staff_factory):
    coordinator = staff_factory(role="FACULTY_COORDINATOR")

    client.post(reverse("settings_staff_deactivate", args=[coordinator.staff_id]))
    coordinator.refresh_from_db()

    assert coordinator.is_active is False
    assert coordinator.account_state.label == "Inactive"


# --- The administrator cannot lock the registry out of itself (criterion 8) -


def test_an_administrator_cannot_deactivate_their_own_account(client, signed_in_admin):
    response = client.post(
        reverse("settings_staff_deactivate", args=[signed_in_admin.staff_id]),
        follow=True,
    )
    signed_in_admin.refresh_from_db()

    assert signed_in_admin.is_active is True
    assert "cannot deactivate your own account" in body_of(response)


def test_the_table_offers_the_administrator_no_control_over_themselves(client, signed_in_admin):
    body = body_of(client.get(STAFF_TAB))
    row = body[body.index(signed_in_admin.staff_id) :]
    row = row[: row.index("</tr>")]

    assert "Your account" in row
    assert "settings_staff_deactivate" not in row


def test_nobody_can_change_their_own_role_from_settings(client, staff_factory):
    """Step 10's rule, restated here because this screen is about roles."""
    lecturer = staff_factory(role="LECTURER")
    client.force_login(lecturer)

    client.post(
        reverse("settings_profile"),
        {
            "full_name": lecturer.full_name,
            "email": lecturer.email,
            "phone": "+254 700 000 002",
            "role": "ADMIN",
        },
    )
    lecturer.refresh_from_db()

    assert lecturer.role == "LECTURER"


# --- Who may reach it (acceptance criterion 7) ------------------------------


def test_the_staff_tab_is_absent_for_every_other_role(client, staff_factory):
    for role in NON_ADMIN_ROLES:
        client.force_login(staff_factory(role=role))
        body = body_of(client.get(SETTINGS))
        strip = body[body.index('aria-label="Settings sections"') :]
        strip = strip[: strip.index("</nav>")]

        assert "Staff" not in strip, role
        assert "Profile" in strip, role


def test_the_staff_tab_url_is_refused_with_an_explanation(client, staff_factory):
    for role in NON_ADMIN_ROLES:
        client.force_login(staff_factory(role=role))
        response = client.get(STAFF_TAB)

        assert response.status_code == 403, role
        assert "Lecturers: create and deactivate" in body_of(response), role


def test_every_staff_route_is_403_for_every_other_role(client, staff_factory):
    victim = staff_factory(role="LECTURER", staff_id="LEC-0777")

    for role in NON_ADMIN_ROLES:
        client.force_login(staff_factory(role=role))
        routes = (
            (reverse("settings_staff"), staff_payload()),
            (
                reverse("settings_staff_password", args=[victim.staff_id]),
                {"new_password": NEW_PASSWORD, "confirm_password": NEW_PASSWORD},
            ),
            (reverse("settings_staff_deactivate", args=[victim.staff_id]), {}),
        )
        for url, payload in routes:
            assert client.post(url, payload).status_code == 403, f"{role} {url}"

    victim.refresh_from_db()
    assert victim.is_active is True
    assert victim.check_password(PASSWORD)
    assert not StaffUser.objects.filter(staff_id="FAC-0021").exists()


def test_no_staff_route_answers_a_signed_out_request(client, staff_factory):
    victim = staff_factory(role="LECTURER", staff_id="LEC-0777")
    client.logout()

    for url in (
        STAFF_TAB,
        reverse("settings_staff"),
        reverse("settings_staff_password", args=[victim.staff_id]),
        reverse("settings_staff_deactivate", args=[victim.staff_id]),
    ):
        response = client.post(url) if "?" not in url else client.get(url)

        assert response.status_code == 302, url
        assert reverse("login") in response.headers["Location"], url

    victim.refresh_from_db()
    assert victim.check_password(PASSWORD)


def test_there_is_no_public_sign_up_route(client):
    """The user chose admin-only over a public page; nothing opened one."""
    for path in ("/signup/", "/register/", "/accounts/signup/", "/staff/add/"):
        assert client.get(path).status_code == 404, path


# --- The lecturer screens are untouched (criteria 4-5) ----------------------


def test_the_add_lecturer_screen_still_matches_its_screenshot(client, signed_in_admin):
    body = body_of(client.get(reverse("lecturer_add")))

    assert "ACADEMIC STAFF" in body
    assert "Add lecturer" in body
    assert "Create a lecturer account and assign department access" in body
    assert "Lecturer ID" in body
    assert "Lecturer name" in body
    assert "Account role" in body
    assert "Assigned courses" in body
    assert "Create lecturer account" in body
    # Django escapes the apostrophe, so the assertion has to as well.
    assert escape("An account invitation will be sent to the lecturer's") in body


def test_the_two_forms_differ_only_in_their_wording():
    staff, lecturer = StaffAccountForm(), LecturerForm()

    assert list(staff.fields) == list(lecturer.fields)
    assert staff.fields["staff_id"].label == "Staff ID"
    assert lecturer.fields["staff_id"].label == "Lecturer ID"
    assert isinstance(lecturer, StaffAccountForm)


def test_a_lecturer_created_from_the_staff_tab_reaches_the_lecturer_directory(
    client, signed_in_admin, reference_data
):
    client.post(
        reverse("settings_staff"),
        staff_payload(
            role="LECTURER",
            staff_id="LEC-0300",
            email="lec0300@northbridge.ac.ke",
            department=reference_data["department"].pk,
        ),
    )

    assert body_of(client.get(reverse("lecturers"))).count("LEC-0300") >= 1


def test_a_coordinator_never_reaches_the_lecturer_directory(client, signed_in_admin):
    # `follow` renders the confirmation, which consumes it. Without this the
    # staff ID is found in the banner rather than in the directory table.
    client.post(reverse("settings_staff"), staff_payload(), follow=True)

    assert "FAC-0021" not in body_of(client.get(reverse("lecturers")))
    assert lecturer_directory.visible_lecturers().filter(staff_id="FAC-0021").count() == 0
    assert lecturer_directory.visible_staff().filter(staff_id="FAC-0021").count() == 1


def test_the_sidebar_still_renders_exactly_nine_items(client, signed_in_admin):
    """Criterion 9: no tenth nav entry was added to reach this screen."""
    from core.navigation import NAV_GROUPS

    body = body_of(client.get(STAFF_TAB))
    sidebar = body[body.index('class="sidebar__nav"') : body.index('class="sidebar__footer"')]
    items = [item for group in NAV_GROUPS for item in group.items]

    assert len(items) == 9
    assert sidebar.count('<a class="nav-item') == 9
