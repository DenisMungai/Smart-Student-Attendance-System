"""The three attendance routes: every matrix cell, and the flows they drive."""

from __future__ import annotations

import datetime as dt

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.academics.models import ClassSession
from apps.attendance.models import AttendanceRecord, RegisterSaveAudit
from core.services import register

Status = AttendanceRecord.Status

#: The three routes `attendance.register` reaches.
ROUTES = ("attendance", "register_save", "register_audit")


def url_for(name: str, session=None, staff=None) -> str:
    if name == "attendance":
        return reverse(name)
    if name == "register_save":
        return reverse(name, args=[session.pk])
    return reverse(name, args=[staff.staff_id])


def past_session(course, days: int = 14) -> ClassSession:
    return ClassSession.objects.create(
        course=course,
        session_date=timezone.localdate() - dt.timedelta(days=days),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )


def post_data(response, **overrides) -> dict[str, str]:
    """The roster form, posted back exactly as the page rendered it."""
    formset = response.context["formset"]
    data = {
        "form-TOTAL_FORMS": str(formset.total_form_count()),
        "form-INITIAL_FORMS": str(formset.initial_form_count()),
        "form-MIN_NUM_FORMS": "0",
        "form-MAX_NUM_FORMS": "1000",
    }
    for index, form in enumerate(formset.forms):
        initial = form.initial
        data[f"form-{index}-student_id"] = initial["student_id"]
        data[f"form-{index}-status"] = initial["status"]
        if initial["present"]:
            data[f"form-{index}-present"] = "on"
        for field in ("arrival", "departure"):
            value = initial[field]
            data[f"form-{index}-{field}"] = value.strftime("%H:%M") if value else ""
    data.update(overrides)
    return data


# --- The permission matrix, cell by cell ------------------------------------


@pytest.mark.parametrize("role", ["ADMIN", "FACULTY_COORDINATOR"])
@pytest.mark.django_db
def test_the_two_unscoped_roles_reach_all_three_routes(
    client, staff_factory, class_session, roster, lecturer, role
):
    client.force_login(staff_factory(role=role))

    assert client.get(url_for("attendance")).status_code == 200
    assert client.get(url_for("register_audit", staff=lecturer)).status_code == 200
    # Save is POST only: the matrix let the role in, the method did not.
    assert client.get(url_for("register_save", session=class_session)).status_code == 405


@pytest.mark.django_db
def test_a_timetable_officer_is_refused_on_all_three_routes(
    client, staff_factory, class_session, lecturer
):
    client.force_login(staff_factory(role="TIMETABLE_OFFICER"))

    assert client.get(url_for("attendance")).status_code == 403
    assert client.get(url_for("register_save", session=class_session)).status_code == 403
    assert client.get(url_for("register_audit", staff=lecturer)).status_code == 403


@pytest.mark.django_db
def test_the_refusal_explains_itself_and_keeps_the_sidebar(client, staff_factory):
    client.force_login(staff_factory(role="TIMETABLE_OFFICER"))
    body = client.get(url_for("attendance")).content.decode()

    # The refusal names the screen, the roles that may open it and the role
    # the account actually holds. The 403 is the standalone message page
    # build-order step 1 established, not the shell.
    assert "Attendance register" in body
    assert "Registry Administrator" in body
    assert "Timetable Officer" in body
    assert "Back to Overview" in body


@pytest.mark.django_db
def test_a_lecturer_reaches_their_own_session(client, class_session, roster, lecturer):
    client.force_login(lecturer)

    response = client.get(url_for("attendance"), {"session": class_session.pk})

    assert response.status_code == 200
    assert "CSC 214 roster" in response.content.decode()


@pytest.mark.django_db
def test_another_lecturers_session_is_a_404_not_a_leak(
    client, class_session, roster, staff_factory, reference_data
):
    stranger = staff_factory(role="LECTURER", department=reference_data["department"])
    client.force_login(stranger)

    assert client.get(url_for("attendance"), {"session": class_session.pk}).status_code == 404
    assert client.post(url_for("register_save", session=class_session), {}).status_code == 404


@pytest.mark.django_db
def test_a_lecturer_sees_only_their_own_sessions_listed(
    client, class_session, course_factory, staff_factory, reference_data
):
    stranger = staff_factory(role="LECTURER", department=reference_data["department"])
    theirs = course_factory(code="CSC 401", lecturer=stranger)
    ClassSession.objects.create(
        course=theirs,
        session_date=class_session.session_date,
        start_time=dt.time(14, 0),
        end_time=dt.time(16, 0),
        venue="LT 1",
    )
    client.force_login(stranger)

    body = client.get(url_for("attendance")).content.decode()

    assert "CSC 401" in body
    assert "CSC 214" not in body


@pytest.mark.django_db
def test_a_lecturer_cannot_read_another_staff_members_audit(
    client, lecturer, admin_staff, class_session
):
    client.force_login(lecturer)

    assert client.get(url_for("register_audit", staff=lecturer)).status_code == 200
    assert client.get(url_for("register_audit", staff=admin_staff)).status_code == 404


@pytest.mark.django_db
def test_signing_in_is_required(client, class_session, lecturer):
    for name in ROUTES:
        response = client.get(url_for(name, session=class_session, staff=lecturer))
        assert response.status_code == 302, name
        assert reverse("login") in response.url, name


# --- The screen (UI_Design/attendance.png) ----------------------------------


@pytest.mark.django_db
def test_the_register_matches_the_screenshots_furniture(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()

    assert "LIVE REGISTER" in body
    assert "Record attendance" in body
    assert "Today&#x27;s sessions" in body or "Today's sessions" in body
    assert "CSC 214 roster" in body
    assert "4 enrolled" in body
    assert "Mark all present" in body
    assert "Save register" in body
    assert (
        "Manual changes are logged with your staff ID. Students may be marked "
        "excused after the register is saved." in body
    )
    for column in ("Student", "Arrival", "Departure", "Status"):
        assert f">{column}</th>" in body, column


@pytest.mark.django_db
def test_the_attendance_nav_item_is_active_and_the_placeholder_is_gone(
    client, admin_staff, class_session
):
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()

    assert "nav-item--active" in body
    assert "is not built yet" not in body
    assert "build-order step 6" not in body


def test_the_placeholder_view_no_longer_exists():
    from core import views as core_views

    assert not hasattr(core_views, "AttendanceView")


@pytest.mark.django_db
def test_the_selected_card_carries_the_oxblood_edge_and_aria_current(
    client, admin_staff, class_session, roster
):
    client.force_login(admin_staff)
    body = client.get(url_for("attendance"), {"session": class_session.pk}).content.decode()

    assert "session-card--selected" in body
    assert 'aria-current="true"' in body


@pytest.mark.django_db
def test_every_roster_control_names_its_student(client, admin_staff, class_session, roster):
    """Never a bare checkbox, a bare time field or a bare chip (section 16)."""
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()

    assert "Mark Joyce Muthoni present" in body
    assert "Arrival time for Joyce Muthoni" in body
    assert "Departure time for Joyce Muthoni" in body
    assert "Status for Joyce Muthoni: Absent. Change status." in body


@pytest.mark.django_db
def test_the_status_control_offers_all_four_statuses(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()

    for label in ("Present", "Late", "Absent", "Excused"):
        assert f"<span>{label}</span>" in body, label


@pytest.mark.django_db
def test_the_live_chip_counts_real_sessions(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()

    assert "1 live" in body


@pytest.mark.django_db
def test_a_day_with_no_sessions_offers_the_timetable(client, admin_staff, class_session):
    client.force_login(admin_staff)
    empty_day = (timezone.localdate() + dt.timedelta(days=200)).isoformat()

    body = client.get(url_for("attendance"), {"date": empty_day}).content.decode()

    assert "No classes scheduled today" in body
    assert reverse("courses") in body


@pytest.mark.django_db
def test_a_date_reaches_a_past_session_for_backfilling(client, admin_staff, course, roster):
    session = past_session(course)
    client.force_login(admin_staff)

    body = client.get(
        url_for("attendance"), {"date": session.session_date.isoformat()}
    ).content.decode()

    assert "CSC 214 roster" in body
    assert "Sessions on" in body


@pytest.mark.django_db
def test_an_unreadable_date_falls_back_to_today(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)

    body = client.get(url_for("attendance"), {"date": "not-a-date"}).content.decode()

    assert "CSC 214 roster" in body


@pytest.mark.django_db
def test_the_roster_can_be_searched(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)

    body = client.get(
        url_for("attendance"), {"session": class_session.pk, "q": "Muthoni"}
    ).content.decode()

    assert "Joyce Muthoni" in body
    assert "Owen Maina" not in body


@pytest.mark.django_db
def test_the_roster_paginates_at_fifty(client, admin_staff, class_session, student_factory):
    from apps.academics.models import Enrollment

    for _ in range(55):
        Enrollment.objects.create(course=class_session.course, student=student_factory())
    client.force_login(admin_staff)

    response = client.get(url_for("attendance"), {"session": class_session.pk})

    assert response.context["page_obj"].paginator.per_page == 50
    assert len(response.context["roster_rows"]) == 50
    assert response.context["page_obj"].paginator.num_pages == 2


@pytest.mark.django_db
def test_the_register_does_not_n_plus_one(
    client, admin_staff, class_session, student_factory, django_assert_max_num_queries
):
    """Acceptance criterion 16: bounded queries whatever the roster size."""
    from apps.academics.models import Enrollment

    for _ in range(40):
        Enrollment.objects.create(course=class_session.course, student=student_factory())
    client.force_login(admin_staff)

    with django_assert_max_num_queries(16):
        client.get(url_for("attendance"), {"session": class_session.pk})


# --- Saving -----------------------------------------------------------------


@pytest.mark.django_db
def test_saving_the_register_confirms_by_name(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)
    page = client.get(url_for("attendance"), {"session": class_session.pk})
    data = post_data(page, **{"form-0-present": "on"})

    response = client.post(url_for("register_save", session=class_session), data, follow=True)

    assert "Attendance register saved for CSC 214." in response.content.decode()


@pytest.mark.django_db
def test_one_save_writes_one_audit_row_and_a_no_op_writes_none(
    client, admin_staff, class_session, roster
):
    client.force_login(admin_staff)
    page = client.get(url_for("attendance"), {"session": class_session.pk})
    client.post(
        url_for("register_save", session=class_session), post_data(page, **{"form-0-present": "on"})
    )

    assert RegisterSaveAudit.objects.count() == 1

    page = client.get(url_for("attendance"), {"session": class_session.pk})
    response = client.post(
        url_for("register_save", session=class_session), post_data(page), follow=True
    )

    assert RegisterSaveAudit.objects.count() == 1
    assert "No changes to save for CSC 214" in response.content.decode()


@pytest.mark.django_db
def test_the_saved_by_identity_comes_from_the_session_not_the_form(
    client, admin_staff, staff_factory, class_session, roster
):
    """A posted staff id is ignored (AGENTS.md section 17)."""
    impostor = staff_factory(role="ADMIN")
    client.force_login(admin_staff)
    page = client.get(url_for("attendance"), {"session": class_session.pk})
    data = post_data(page, **{"form-0-present": "on", "saved_by": str(impostor.pk)})

    client.post(url_for("register_save", session=class_session), data)

    assert RegisterSaveAudit.objects.get().saved_by == admin_staff
    assert AttendanceRecord.objects.first().marked_by == admin_staff


@pytest.mark.django_db
def test_a_rejected_time_leaves_the_register_unsaved(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)
    page = client.get(url_for("attendance"), {"session": class_session.pk})
    data = post_data(page, **{"form-0-arrival": "half past ten"})

    response = client.post(url_for("register_save", session=class_session), data, follow=True)

    assert AttendanceRecord.objects.count() == 0
    assert "The register was not saved" in response.content.decode()


@pytest.mark.django_db
def test_the_save_returns_to_the_session_it_saved(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)
    page = client.get(url_for("attendance"), {"session": class_session.pk})

    response = client.post(url_for("register_save", session=class_session), post_data(page))

    assert response.status_code == 302
    assert f"session={class_session.pk}" in response.url


# --- Mark all present -------------------------------------------------------


@pytest.mark.django_db
def test_the_bulk_control_confirms_and_names_the_count(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)

    body = client.get(
        url_for("attendance"), {"session": class_session.pk, "bulk": "PRESENT"}
    ).content.decode()

    assert "Mark 4 students present?" in body
    assert AttendanceRecord.objects.count() == 0


@pytest.mark.django_db
def test_confirming_the_bulk_control_marks_the_whole_roster(
    client, admin_staff, class_session, roster
):
    client.force_login(admin_staff)

    client.post(url_for("register_save", session=class_session), {"bulk": "PRESENT", "q": ""})

    stored = AttendanceRecord.objects.filter(session=class_session)
    assert stored.count() == 4
    assert {record.status for record in stored} == {Status.PRESENT}
    assert RegisterSaveAudit.objects.count() == 1


@pytest.mark.django_db
def test_the_bulk_control_applies_to_the_filtered_roster_only(
    client, admin_staff, class_session, roster
):
    """AGENTS.md section 10.5: the filtered roster, not the whole class."""
    client.force_login(admin_staff)

    client.post(
        url_for("register_save", session=class_session), {"bulk": "PRESENT", "q": "Muthoni"}
    )

    assert AttendanceRecord.objects.count() == 1
    assert AttendanceRecord.objects.get().student.full_name == "Joyce Muthoni"


@pytest.mark.django_db
def test_an_invented_bulk_status_is_refused(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)

    response = client.post(
        url_for("register_save", session=class_session),
        {"bulk": "TRUANT", "q": ""},
        follow=True,
    )

    assert AttendanceRecord.objects.count() == 0
    assert "not an attendance status" in response.content.decode()


# --- The audit screen -------------------------------------------------------


@pytest.mark.django_db
def test_the_audit_screen_lists_that_staff_members_saves(
    client, admin_staff, class_session, roster
):
    client.force_login(admin_staff)
    page = client.get(url_for("attendance"), {"session": class_session.pk})
    client.post(
        url_for("register_save", session=class_session),
        post_data(page, **{"form-0-present": "on"}),
    )

    body = client.get(url_for("register_audit", staff=admin_staff)).content.decode()

    assert "CSC 214" in body
    assert "Register saves" in body
    assert "1 save" in body
    assert "Anne Njeri" in body


@pytest.mark.django_db
def test_an_account_with_no_saves_says_so(client, admin_staff, lecturer):
    client.force_login(admin_staff)

    body = client.get(url_for("register_audit", staff=lecturer)).content.decode()

    assert "No register saves yet" in body


@pytest.mark.django_db
def test_the_lecturer_profile_links_to_the_audit_screen(client, admin_staff, lecturer):
    client.force_login(admin_staff)

    body = client.get(reverse("lecturer_profile", args=[lecturer.staff_id])).content.decode()

    assert "View audit history" in body
    assert reverse("register_audit", args=[lecturer.staff_id]) in body


# --- The student profile's attendance tab -----------------------------------


@pytest.mark.django_db
def test_the_attendance_tab_shows_real_rows_and_real_meters(
    client, admin_staff, course, roster, teaching_period
):
    session = past_session(course)
    AttendanceRecord.objects.create(
        session=session,
        student=roster[2],
        status=Status.PRESENT,
        arrival_time=dt.time(9, 53),
        departure_time=dt.time(11, 58),
        marked_by=admin_staff,
    )
    client.force_login(admin_staff)

    body = client.get(
        reverse("student_profile", args=[roster[2].student_id]), {"tab": "attendance"}
    ).content.decode()

    assert "Attendance record" in body
    assert "CSC 214" in body
    assert "09:53" in body
    assert "11:58" in body
    assert "100% attendance" in body
    # The semester meters now have rows behind them.
    assert "Current semester summary" in body
    assert "meter__fill--green" in body


@pytest.mark.django_db
def test_the_attendance_tab_is_honest_when_there_is_nothing(
    client, admin_staff, student, teaching_period
):
    client.force_login(admin_staff)

    body = client.get(
        reverse("student_profile", args=[student.student_id]), {"tab": "attendance"}
    ).content.decode()

    assert "No attendance recorded yet" in body
    assert "No rate yet" in body


@pytest.mark.django_db
def test_the_directory_percentage_comes_from_real_rows(
    client, admin_staff, course, roster, teaching_period
):
    """Acceptance criterion 15: no second rate implementation anywhere."""
    first, second = past_session(course, 14), past_session(course, 7)
    AttendanceRecord.objects.create(
        session=first, student=roster[2], status=Status.PRESENT, marked_by=admin_staff
    )
    AttendanceRecord.objects.create(
        session=second, student=roster[2], status=Status.ABSENT, marked_by=admin_staff
    )
    client.force_login(admin_staff)

    body = client.get(reverse("students")).content.decode()

    assert "50%" in body


# --- The chip vocabulary on screen ------------------------------------------


@pytest.mark.django_db
def test_a_stored_status_renders_its_own_chip(client, admin_staff, class_session, roster):
    AttendanceRecord.objects.create(
        session=class_session,
        student=roster[0],
        status=Status.LATE,
        arrival_time=dt.time(10, 30),
        marked_by=admin_staff,
    )
    client.force_login(admin_staff)

    body = client.get(url_for("attendance"), {"session": class_session.pk}).content.decode()

    assert f"chip--{register.chip_for(Status.LATE).key}" in body
    assert "Status for Anne Njeri: Late. Change status." in body


# --- Markup contracts the screen depends on ---------------------------------


@pytest.mark.django_db
def test_the_header_action_submits_the_roster_form(client, admin_staff, class_session, roster):
    """The screenshot's header button is the form's own submit, not a second action."""
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()

    assert 'form="register-form"' in body
    assert 'id="register-form"' in body


@pytest.mark.django_db
def test_the_roster_search_keeps_the_selected_session(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)
    body = client.get(url_for("attendance"), {"session": class_session.pk}).content.decode()

    assert f'<input type="hidden" name="session" value="{class_session.pk}">' in body


@pytest.mark.django_db
def test_each_status_option_carries_its_chip_key(client, admin_staff, class_session, roster):
    """shell.js recolours the chip from this, rather than holding a second mapping."""
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()

    for status in register.STATUS_ORDER:
        assert f'data-chip-key="{register.chip_for(status).key}"' in body, status


@pytest.mark.django_db
def test_the_notice_is_the_gold_one(client, admin_staff, class_session, roster):
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()

    assert 'class="notice register__notice"' in body


@pytest.mark.django_db
def test_the_table_is_captioned_and_every_header_is_scoped(
    client, admin_staff, class_session, roster
):
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()
    head = body.split("<thead>")[1].split("</thead>")[0]

    assert '<caption class="visually-hidden">' in body
    assert head.count("<th") == head.count('scope="col"')


@pytest.mark.django_db
def test_the_bulk_control_is_a_details_dropdown_offering_four_statuses(
    client, admin_staff, class_session, roster
):
    """No JavaScript required: `<details>`, as `.row-menu` already uses."""
    client.force_login(admin_staff)
    body = client.get(url_for("attendance")).content.decode()

    assert '<details class="bulk-menu">' in body
    for status in register.STATUS_ORDER:
        assert f"bulk={status}" in body, status
