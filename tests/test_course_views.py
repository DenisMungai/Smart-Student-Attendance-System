"""The course screens: every matrix cell, and the flows the screens drive."""

from __future__ import annotations

import datetime as dt

import pytest
from django.urls import reverse

from apps.academics.models import Course, Enrollment
from core.services import session_planner
from tests.test_course_forms import payload

#: The two screens `courses.view` reaches.
VIEW_ROUTES = ("courses", "course_detail")

#: The three `courses.manage` screens that render a page...
MANAGE_SCREENS = ("course_add", "course_edit", "course_deactivate")

#: ...and the two that only accept a POST. A role that may not reach them is
#: refused by the mixin before the method is considered, so a GET is still the
#: honest way to test the matrix cell.
MANAGE_ACTIONS = ("course_session_add", "course_enrolment")

MANAGE_ROUTES = MANAGE_SCREENS + MANAGE_ACTIONS


def url_for(name: str, course) -> str:
    if name in ("courses", "course_add"):
        return reverse(name)
    return reverse(name, args=[course.slug])


# --- The permission matrix, cell by cell ------------------------------------


@pytest.mark.parametrize("role", ["ADMIN", "TIMETABLE_OFFICER"])
@pytest.mark.django_db
def test_managing_roles_reach_all_seven_routes(client, staff_factory, course, role):
    client.force_login(staff_factory(role=role))

    for name in VIEW_ROUTES + MANAGE_SCREENS:
        assert client.get(url_for(name, course)).status_code == 200, name

    # The two POST-only routes answer a GET with 405, never with 403: the
    # matrix let the role in, the method did not.
    for name in MANAGE_ACTIONS:
        assert client.get(url_for(name, course)).status_code == 405, name

    inside = course.semester.start_date.isoformat()
    assert (
        client.post(url_for("course_session_add", course), {"session_date": inside}).status_code
        == 302
    )
    assert client.post(url_for("course_enrolment", course), {}).status_code == 302


@pytest.mark.django_db
def test_a_faculty_coordinator_reads_but_cannot_manage(client, staff_factory, course):
    client.force_login(staff_factory(role="FACULTY_COORDINATOR"))

    for name in VIEW_ROUTES:
        assert client.get(url_for(name, course)).status_code == 200, name
    for name in MANAGE_ROUTES:
        assert client.get(url_for(name, course)).status_code == 403, name


@pytest.mark.django_db
def test_a_lecturer_reads_their_own_courses_and_cannot_manage(client, course, lecturer):
    client.force_login(lecturer)

    for name in VIEW_ROUTES:
        assert client.get(url_for(name, course)).status_code == 200, name
    for name in MANAGE_ROUTES:
        assert client.get(url_for(name, course)).status_code == 403, name


@pytest.mark.django_db
def test_a_lecturer_cannot_open_another_lecturers_course(
    client, course_factory, lecturer, staff_factory
):
    other = staff_factory(role="LECTURER", department=lecturer.department)
    theirs = course_factory(lecturer=other)
    client.force_login(lecturer)

    # A 404 from the scoped queryset, not a leak and not a bare 403.
    assert client.get(url_for("course_detail", theirs)).status_code == 404


@pytest.mark.django_db
def test_a_lecturers_directory_lists_only_their_own_courses(
    client, course_factory, lecturer, staff_factory
):
    mine = course_factory(code="CSC 214", lecturer=lecturer)
    other = staff_factory(role="LECTURER", department=lecturer.department)
    theirs = course_factory(code="LAW 201", lecturer=other)
    client.force_login(lecturer)

    content = client.get(reverse("courses")).content.decode()
    assert mine.code in content
    assert theirs.code not in content


@pytest.mark.django_db
def test_an_anonymous_visitor_is_sent_to_the_login_screen(client, course):
    response = client.get(reverse("courses"))
    assert response.status_code == 302
    assert reverse("login") in response.headers["Location"]


# --- The directory ----------------------------------------------------------


@pytest.mark.django_db
def test_the_directory_renders_the_screenshots_columns(client, admin_staff, course):
    session_planner.generate_sessions(course)
    client.force_login(admin_staff)

    content = client.get(reverse("courses")).content.decode()
    for heading in ("Course", "Title", "Lecturer", "Venue", "Schedule", "Enrolled", "Status"):
        assert f">{heading}</th>" in content
    assert "CSC 214" in content
    assert "Mon · 10:00–12:00" in content
    assert "Courses &amp; class sessions" in content
    assert "ACADEMIC TIMETABLE" in content


@pytest.mark.django_db
def test_the_directory_offers_no_import_and_no_export(client, admin_staff, course):
    """AGENTS.md section 9.8 removes Import timetable; nothing replaces it."""
    client.force_login(admin_staff)
    content = client.get(reverse("courses")).content.decode()
    assert "Import timetable" not in content
    assert "Export" not in content


@pytest.mark.django_db
def test_the_create_action_is_offered_only_to_managing_roles(
    client, staff_factory, admin_staff, course
):
    client.force_login(admin_staff)
    assert "+ Create class" in client.get(reverse("courses")).content.decode()

    client.force_login(staff_factory(role="FACULTY_COORDINATOR"))
    assert "+ Create class" not in client.get(reverse("courses")).content.decode()


@pytest.mark.django_db
def test_search_and_filter_narrow_the_directory(client, admin_staff, course_factory):
    course_factory(code="CSC 214", title="Data Structures")
    course_factory(code="LAW 201", title="Constitutional Law")
    client.force_login(admin_staff)

    content = client.get(reverse("courses"), {"q": "Structures"}).content.decode()
    assert "CSC 214" in content
    assert "LAW 201" not in content


@pytest.mark.django_db
def test_an_empty_result_offers_a_reset(client, admin_staff, course):
    client.force_login(admin_staff)
    content = client.get(reverse("courses"), {"q": "nothing matches this"}).content.decode()
    assert "No courses match these filters" in content
    assert "Reset filters" in content


# --- Creating ---------------------------------------------------------------


@pytest.mark.django_db
def test_creating_a_course_generates_its_sessions_and_says_how_many(
    client, admin_staff, teaching_period, lecturer
):
    client.force_login(admin_staff)
    response = client.post(reverse("course_add"), payload(teaching_period, lecturer), follow=True)

    course = Course.objects.get(code="CSC 214")
    expected = course.sessions.count()
    assert expected > 0
    content = response.content.decode()
    assert f"was created with {expected} class sessions." in content


@pytest.mark.django_db
def test_an_invalid_submission_renders_errors_and_focuses_the_first(
    client, admin_staff, teaching_period
):
    client.force_login(admin_staff)
    response = client.post(reverse("course_add"), {})

    assert response.status_code == 200
    assert Course.objects.count() == 0
    assert "This course was not saved." in response.content.decode()
    assert response.context["form"].fields["code"].widget.attrs.get("autofocus") is True


@pytest.mark.django_db
def test_the_create_form_shows_the_screenshots_notice(client, admin_staff, teaching_period):
    client.force_login(admin_staff)
    content = client.get(reverse("course_add")).content.decode()
    assert "The class session will appear in the attendance register" in content
    assert "Create course" in content
    assert "Reset" in content


@pytest.mark.django_db
def test_editing_a_course_keeps_its_url(client, admin_staff, course, teaching_period, lecturer):
    client.force_login(admin_staff)
    client.post(
        url_for("course_edit", course),
        payload(teaching_period, lecturer, code=course.code, title="Data Structures II"),
    )
    course.refresh_from_db()
    assert course.title == "Data Structures II"
    assert course.slug == "csc-214"


# --- The detail page --------------------------------------------------------


@pytest.mark.django_db
def test_the_detail_page_shows_the_six_cells_and_both_panels(client, admin_staff, course):
    session_planner.generate_sessions(course)
    client.force_login(admin_staff)

    content = client.get(url_for("course_detail", course)).content.decode()
    for label in ("Course code", "Title", "Lecturer", "Venue", "Schedule", "Semester"):
        assert label in content
    assert "Class sessions" in content
    assert "Manage enrolment" in content
    assert "0 enrolled" in content


@pytest.mark.django_db
def test_create_class_extends_the_series_without_duplicating_it(client, admin_staff, course):
    session_planner.generate_sessions(course)
    before = list(course.sessions.values_list("session_date", flat=True))
    client.force_login(admin_staff)

    response = client.post(
        url_for("course_session_add", course),
        {"session_date": before[0].isoformat()},
        follow=True,
    )

    assert list(course.sessions.values_list("session_date", flat=True)) == before
    assert "Nothing was duplicated." in response.content.decode()


@pytest.mark.django_db
def test_create_class_refuses_a_date_outside_the_semester(client, admin_staff, course):
    client.force_login(admin_staff)
    outside = (course.semester.end_date + dt.timedelta(days=30)).isoformat()

    response = client.post(
        url_for("course_session_add", course), {"session_date": outside}, follow=True
    )

    assert course.sessions.count() == 0
    assert course.semester.label in response.content.decode()


# --- Enrolment --------------------------------------------------------------


@pytest.mark.django_db
def test_adding_and_removing_enrolment_moves_the_directory_count(
    client, admin_staff, course, student_factory
):
    first, second = student_factory(), student_factory()
    client.force_login(admin_staff)

    client.post(
        url_for("course_enrolment", course), {"students": [first.pk, second.pk]}, follow=True
    )
    assert course.enrollments.count() == 2
    assert ">2</td>" in client.get(reverse("courses")).content.decode()

    client.post(url_for("course_enrolment", course), {"remove": first.student_id}, follow=True)
    assert course.enrollments.count() == 1
    assert ">1</td>" in client.get(reverse("courses")).content.decode()


@pytest.mark.django_db
def test_a_remove_control_names_the_student_and_the_course(client, admin_staff, course, student):
    Enrollment.objects.create(course=course, student=student)
    client.force_login(admin_staff)

    content = client.get(url_for("course_detail", course)).content.decode()
    assert f'Remove<span class="visually-hidden"> {student.full_name} from {course.code}' in (
        content
    )


# --- Deactivation -----------------------------------------------------------


@pytest.mark.django_db
def test_deactivating_keeps_every_session_and_enrolment(client, admin_staff, course, student):
    session_planner.generate_sessions(course)
    Enrollment.objects.create(course=course, student=student)
    sessions = course.sessions.count()
    client.force_login(admin_staff)

    client.post(url_for("course_deactivate", course), follow=True)

    course.refresh_from_db()
    assert course.is_active is False
    assert course.sessions.count() == sessions
    assert course.enrollments.count() == 1


@pytest.mark.django_db
def test_the_deactivation_dialog_names_the_course_and_the_consequence(client, admin_staff, course):
    session_planner.generate_sessions(course)
    client.force_login(admin_staff)

    content = client.get(url_for("course_deactivate", course)).content.decode()
    assert f"Deactivate {course.code} {course.title}?" in content
    assert "are kept" in content
    assert "Nothing is deleted." in content


@pytest.mark.django_db
def test_a_deactivated_course_leaves_the_directory_but_keeps_its_page(client, admin_staff, course):
    course.is_active = False
    course.save(update_fields=["is_active"])
    client.force_login(admin_staff)

    assert course.code not in client.get(reverse("courses")).content.decode()
    assert client.get(url_for("course_detail", course)).status_code == 200


# --- The sidebar and the retired placeholder --------------------------------


@pytest.mark.django_db
def test_courses_is_the_active_sidebar_item_on_all_three_screens(
    client, admin_staff, course, teaching_period
):
    client.force_login(admin_staff)
    for name in ("courses", "course_add", "course_detail"):
        content = client.get(url_for(name, course)).content.decode()
        assert 'class="nav-item nav-item--active"' in content
        assert "Courses &amp; classes" in content


@pytest.mark.django_db
def test_the_placeholder_is_gone(client, admin_staff, course):
    client.force_login(admin_staff)
    assert "step 5" not in client.get(reverse("courses")).content.decode()
    assert not hasattr(__import__("core.views", fromlist=["x"]), "CoursesView")


# --- Lecturer own-scoping, end to end ---------------------------------------


@pytest.mark.django_db
def test_a_lecturer_now_sees_the_students_enrolled_on_their_courses(
    client, course, lecturer, student_factory
):
    """Criterion 9: the step-5 obligation student_directory recorded."""
    enrolled = student_factory(full_name="Joyce Muthoni")
    elsewhere = student_factory(full_name="Owen Maina")
    Enrollment.objects.create(course=course, student=enrolled)
    client.force_login(lecturer)

    content = client.get(reverse("students")).content.decode()
    assert enrolled.full_name in content
    assert elsewhere.full_name not in content
