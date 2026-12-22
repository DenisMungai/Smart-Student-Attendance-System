"""The lecturer screens: every matrix cell, and the flows the screens drive."""

from __future__ import annotations

import re

import pytest
from django.urls import reverse

from apps.academics.models import Course, Enrollment
from apps.accounts.models import StaffUser
from tests.test_lecturer_forms import payload

#: The three screens `lecturers.directory` reaches.
VIEW_ROUTES = ("lecturers", "lecturer_export", "lecturer_profile")

#: The three `lecturers.manage` screens that render a page...
MANAGE_SCREENS = ("lecturer_add", "lecturer_edit", "lecturer_deactivate")

#: ...and the one that only accepts a POST. A role the matrix bars is refused
#: before the method is considered, so a GET still tests the cell honestly.
MANAGE_ACTIONS = ("lecturer_password",)

MANAGE_ROUTES = MANAGE_SCREENS + MANAGE_ACTIONS
ALL_ROUTES = VIEW_ROUTES + MANAGE_ROUTES


def active_nav_label(body: str) -> str:
    """The label of the one sidebar row marked active."""
    anchors = re.findall(r'<a class="nav-item nav-item--active".*?</a>', body, re.S)
    assert len(anchors) == 1, f"expected one active nav row, found {len(anchors)}"
    return re.search(r"<span>(.*?)</span>", anchors[0], re.S).group(1).strip()


def url_for(name: str, lecturer) -> str:
    if name in ("lecturers", "lecturer_add", "lecturer_export"):
        return reverse(name)
    return reverse(name, args=[lecturer.staff_id])


# --- The permission matrix, cell by cell ------------------------------------


@pytest.mark.django_db
def test_an_administrator_reaches_all_seven_routes(client, admin_staff, lecturer):
    client.force_login(admin_staff)

    for name in VIEW_ROUTES + MANAGE_SCREENS:
        assert client.get(url_for(name, lecturer)).status_code == 200, name

    # The POST-only route answers a GET with 405, never 403: the matrix let
    # the role in, the method did not.
    assert client.get(url_for("lecturer_password", lecturer)).status_code == 405
    assert client.post(url_for("lecturer_password", lecturer), {}).status_code == 302


@pytest.mark.django_db
def test_a_faculty_coordinator_reads_but_cannot_manage(client, staff_factory, lecturer):
    client.force_login(staff_factory(role="FACULTY_COORDINATOR"))

    for name in VIEW_ROUTES:
        assert client.get(url_for(name, lecturer)).status_code == 200, name

    for name in MANAGE_ROUTES:
        assert client.get(url_for(name, lecturer)).status_code == 403, name
    assert client.post(url_for("lecturer_password", lecturer), {}).status_code == 403
    assert client.post(url_for("lecturer_deactivate", lecturer), {}).status_code == 403


@pytest.mark.parametrize("role", ["TIMETABLE_OFFICER", "LECTURER"])
@pytest.mark.django_db
def test_a_barred_role_is_refused_everywhere(client, staff_factory, lecturer, role):
    client.force_login(staff_factory(role=role))

    for name in ALL_ROUTES:
        assert client.get(url_for(name, lecturer)).status_code == 403, name


@pytest.mark.django_db
def test_a_lecturer_cannot_reach_even_their_own_record(client, lecturer):
    """There is no own-scoped cell here: the whole area is barred to them."""
    client.force_login(lecturer)
    assert client.get(url_for("lecturer_profile", lecturer)).status_code == 403


@pytest.mark.django_db
def test_the_403_explains_who_may_reach_the_screen(client, staff_factory, lecturer):
    client.force_login(staff_factory(role="TIMETABLE_OFFICER"))
    body = client.get(reverse("lecturers")).content.decode()
    assert "Registry Administrator" in body
    assert "Faculty Coordinator" in body


@pytest.mark.django_db
def test_signing_in_is_required(client, lecturer):
    response = client.get(reverse("lecturers"))
    assert response.status_code == 302
    assert reverse("login") in response["Location"]


# --- The directory ----------------------------------------------------------


@pytest.mark.django_db
def test_the_directory_lists_lecturers_with_their_course_count(
    client, admin_staff, lecturer, course
):
    client.force_login(admin_staff)
    body = client.get(reverse("lecturers")).content.decode()

    assert "Dr. Elias Mwangi" in body
    assert lecturer.staff_id in body
    assert "1 course" in body
    assert lecturer.email in body


@pytest.mark.django_db
def test_the_directory_header_counts_the_real_queryset(client, admin_staff, lecturer):
    client.force_login(admin_staff)
    body = client.get(reverse("lecturers")).content.decode()
    assert "1 lecturer account · 1 department" in body


@pytest.mark.django_db
def test_the_add_action_is_offered_only_to_a_managing_role(
    client, admin_staff, staff_factory, lecturer
):
    client.force_login(admin_staff)
    assert "+ Add lecturer" in client.get(reverse("lecturers")).content.decode()

    client.force_login(staff_factory(role="FACULTY_COORDINATOR"))
    assert "+ Add lecturer" not in client.get(reverse("lecturers")).content.decode()


@pytest.mark.django_db
def test_search_and_department_compose_on_the_screen(client, admin_staff, lecturer, staff_factory):
    from apps.academics.models import Department

    education = Department.objects.create(name="Education", code="EDU")
    staff_factory(role="LECTURER", full_name="Wanjiku Njoroge", department=education)

    client.force_login(admin_staff)
    body = client.get(reverse("lecturers"), {"q": "wanjiku"}).content.decode()
    assert "Wanjiku Njoroge" in body and "Elias Mwangi" not in body

    body = client.get(
        reverse("lecturers"), {"q": "wanjiku", "department": str(lecturer.department_id)}
    ).content.decode()
    assert "No lecturers match these filters" in body


@pytest.mark.django_db
def test_the_directory_costs_the_same_however_many_lecturers_it_lists(
    client, admin_staff, staff_factory, course_factory, reference_data
):
    """No N+1 (AGENTS.md section 18).

    Asserting a fixed number would pin the shell's own queries too; what
    matters is that twelve lecturers cost exactly what one costs.
    """
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    client.force_login(admin_staff)

    def directory_queries() -> int:
        # Warm the page first: the policy singleton is created on first read,
        # and that INSERT would otherwise be counted as a per-row cost.
        client.get(reverse("lecturers"))
        with CaptureQueriesContext(connection) as captured:
            assert client.get(reverse("lecturers")).status_code == 200
        return len(captured)

    course_factory(lecturer=staff_factory(role="LECTURER", department=reference_data["department"]))
    with_one = directory_queries()

    for _ in range(11):
        person = staff_factory(role="LECTURER", department=reference_data["department"])
        course_factory(lecturer=person)
    with_twelve = directory_queries()

    assert with_twelve == with_one


# --- The export -------------------------------------------------------------


@pytest.mark.django_db
def test_the_export_returns_csv_honouring_the_filters(client, admin_staff, lecturer, staff_factory):
    from apps.academics.models import Department

    education = Department.objects.create(name="Education", code="EDU")
    staff_factory(role="LECTURER", full_name="Wanjiku Njoroge", department=education)

    client.force_login(admin_staff)
    response = client.get(reverse("lecturer_export"), {"department": str(education.pk)})

    assert response.status_code == 200
    assert response["Content-Type"] == "text/csv"
    assert "lecturers.csv" in response["Content-Disposition"]

    body = response.content.decode()
    assert "Wanjiku Njoroge" in body
    assert "Elias Mwangi" not in body


# --- Creating ---------------------------------------------------------------


@pytest.mark.django_db
def test_creating_a_lecturer_lands_on_the_profile_and_names_them(
    client, admin_staff, reference_data, teaching_period
):
    client.force_login(admin_staff)
    response = client.post(
        reverse("lecturer_add"), payload(reference_data["department"]), follow=True
    )

    assert response.status_code == 200
    created = StaffUser.objects.get(staff_id="LEC-0142")
    assert response.redirect_chain[-1][0] == reverse("lecturer_profile", args=["LEC-0142"])

    banner = [str(message) for message in response.context["messages"]]
    assert any("Miriam Wambui" in line for line in banner)
    assert any("no email was sent" in line for line in banner)
    assert created.has_usable_password() is False


@pytest.mark.django_db
def test_an_empty_submission_focuses_the_first_invalid_field(client, admin_staff, teaching_period):
    client.force_login(admin_staff)
    response = client.post(reverse("lecturer_add"), {})

    form = response.context["form"]
    assert set(form.errors) == {"staff_id", "full_name", "department", "phone", "email", "role"}
    assert form.fields["staff_id"].widget.attrs.get("autofocus") is True


@pytest.mark.django_db
def test_the_form_carries_the_screenshots_notice_and_a_development_note(
    client, admin_staff, teaching_period
):
    client.force_login(admin_staff)
    body = client.get(reverse("lecturer_add")).content.decode()

    assert "An account invitation will be sent to the lecturer" in body
    assert "Development note" in body
    assert "written to the server console" in body
    assert 'form="lecturer-form"' in body
    assert "Create lecturer account" in body


# --- The profile ------------------------------------------------------------


@pytest.mark.django_db
def test_the_profile_shows_the_summary_card_and_detail_grid(client, admin_staff, lecturer):
    client.force_login(admin_staff)
    body = client.get(url_for("lecturer_profile", lecturer)).content.decode()

    assert "ACADEMIC STAFF RECORD" in body
    assert "Dr. Elias Mwangi" in body
    assert f"{lecturer.staff_id} · Computing &amp; Informatics · active lecturer account" in body
    for label in (
        "Lecturer name",
        "Lecturer ID",
        "Department",
        "Telephone",
        "Email address",
        "Account status",
    ):
        assert label in body, label
    # The account status cell is toned, and still carries its word.
    assert "metric-card__value--good" in body
    assert "Account actions" in body


@pytest.mark.django_db
def test_the_profile_offers_the_audit_history(client, admin_staff, lecturer):
    """Held over until RegisterSaveAudit existed; step 6 delivered it."""
    client.force_login(admin_staff)
    body = client.get(url_for("lecturer_profile", lecturer)).content.decode()

    assert "View audit history" in body
    assert reverse("register_audit", args=[lecturer.staff_id]) in body


@pytest.mark.django_db
def test_every_tab_is_a_real_url(client, admin_staff, lecturer, course):
    client.force_login(admin_staff)
    url = url_for("lecturer_profile", lecturer)

    for tab in ("details", "courses", "account"):
        response = client.get(url, {"tab": tab})
        assert response.status_code == 200, tab
        assert response.context["active_tab"] == tab
        assert 'aria-current="page"' in response.content.decode()

    # An unknown tab falls back rather than 404ing.
    assert client.get(url, {"tab": "nonsense"}).context["active_tab"] == "details"


@pytest.mark.django_db
def test_the_assigned_courses_table_shows_schedule_students_and_status(
    client, admin_staff, lecturer, course, student_factory
):
    Enrollment.objects.create(course=course, student=student_factory())
    client.force_login(admin_staff)

    body = client.get(url_for("lecturer_profile", lecturer), {"tab": "courses"}).content.decode()
    assert "CSC 214" in body
    assert "Data Structures" in body
    assert "Mon · 10:00–12:00" in body  # 24-hour, AGENTS.md section 10.7
    assert "1 course" in body


@pytest.mark.django_db
def test_a_coordinator_sees_no_write_controls_on_the_profile(client, staff_factory, lecturer):
    client.force_login(staff_factory(role="FACULTY_COORDINATOR"))
    body = client.get(url_for("lecturer_profile", lecturer)).content.decode()

    assert "Edit profile" not in body
    assert "Account actions" not in body
    assert "Reset password" not in body


# --- Password reset ---------------------------------------------------------


@pytest.mark.django_db
def test_resetting_the_password_flips_the_chip_to_pending(client, admin_staff, lecturer):
    client.force_login(admin_staff)
    response = client.post(
        url_for("lecturer_password", lecturer),
        {"new_password": "Reg1stry-Str0ng-Pass", "confirm_password": "Reg1stry-Str0ng-Pass"},
        follow=True,
    )

    lecturer.refresh_from_db()
    assert lecturer.check_password("Reg1stry-Str0ng-Pass")
    assert lecturer.must_change_password is True
    assert any("Pending reset" in str(message) for message in response.context["messages"])

    body = client.get(reverse("lecturers")).content.decode()
    assert "chip--monitor" in body
    assert "Pending reset" in body


@pytest.mark.django_db
def test_a_rejected_password_says_why(client, admin_staff, lecturer):
    client.force_login(admin_staff)
    response = client.post(
        url_for("lecturer_password", lecturer),
        {"new_password": "abc", "confirm_password": "abc"},
        follow=True,
    )

    lecturer.refresh_from_db()
    assert lecturer.check_password("abc") is False
    assert any("password" in str(message).lower() for message in response.context["messages"])


# --- Deactivation -----------------------------------------------------------


@pytest.mark.django_db
def test_deactivation_confirms_first(client, admin_staff, lecturer):
    client.force_login(admin_staff)
    body = client.get(url_for("lecturer_deactivate", lecturer)).content.decode()

    assert "Deactivate Elias Mwangi?" in body
    assert "retained in full" in body
    assert "btn--danger" in body

    lecturer.refresh_from_db()
    assert lecturer.is_active is True


@pytest.mark.django_db
def test_deactivation_keeps_every_course_and_enrolment(
    client, admin_staff, lecturer, course, student_factory
):
    Enrollment.objects.create(course=course, student=student_factory())
    client.force_login(admin_staff)

    client.post(url_for("lecturer_deactivate", lecturer), {}, follow=True)

    lecturer.refresh_from_db()
    assert lecturer.is_active is False
    assert lecturer.account_state.label == "Inactive"
    assert Course.objects.filter(lecturer=lecturer).count() == 1
    assert Enrollment.objects.filter(course=course).count() == 1


@pytest.mark.django_db
def test_a_deactivated_lecturer_reads_inactive_in_the_directory(client, admin_staff, lecturer):
    lecturer.is_active = False
    lecturer.save(update_fields=["is_active"])

    client.force_login(admin_staff)
    body = client.get(reverse("lecturers")).content.decode()
    assert "Inactive" in body
    assert "chip--warning" in body


# --- The shell --------------------------------------------------------------


@pytest.mark.django_db
def test_lecturers_is_the_active_nav_item_on_all_three_screens(
    client, admin_staff, lecturer, teaching_period
):
    screens = (
        (reverse("lecturers"), "Lecturers"),
        (reverse("lecturer_add"), "Add lecturer"),
        (url_for("lecturer_profile", lecturer), "Lecturer profile"),
    )
    client.force_login(admin_staff)

    for url, breadcrumb in screens:
        body = client.get(url).content.decode()
        # The sidebar marks Lecturers active, and only Lecturers.
        assert active_nav_label(body) == "Lecturers", url
        assert f'breadcrumb__current" aria-current="page">{breadcrumb}<' in body, url


@pytest.mark.django_db
def test_the_placeholder_view_is_gone():
    import core.views

    assert not hasattr(core.views, "LecturersView")
