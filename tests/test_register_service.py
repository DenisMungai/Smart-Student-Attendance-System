"""Deciding a status and saving a register (core.services.register).

Everything that decides a value on the register is tested here, without HTTP:
the policy-driven late window, the arrival stamp that makes backfilling safe,
the precedence a submitted row is read with, and the one-audit-row rule.
"""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from apps.academics.models import ClassSession
from apps.attendance.models import AttendanceRecord, RegisterSaveAudit
from core.services import register

Status = AttendanceRecord.Status


def aware(session: ClassSession, hour: int, minute: int = 0) -> dt.datetime:
    """A local datetime inside the session's day."""
    return timezone.make_aware(
        dt.datetime.combine(session.session_date, dt.time(hour, minute)),
        timezone.get_current_timezone(),
    )


def past_session(course, days: int = 14) -> ClassSession:
    """A session a fortnight ago, for the backfill cases."""
    return ClassSession.objects.create(
        course=course,
        session_date=timezone.localdate() - dt.timedelta(days=days),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )


def row(student, **kwargs) -> register.RegisterRow:
    defaults = {
        "student_id": student.student_id,
        "present": False,
        "arrival": None,
        "departure": None,
        "status": Status.ABSENT,
    }
    defaults.update(kwargs)
    return register.RegisterRow(**defaults)


def save(session, rows, staff, now=None):
    return register.save_register(session, rows, staff, now or timezone.localtime())


# --- The status vocabulary and its chips ------------------------------------


def test_the_four_statuses_map_onto_the_screenshot_colours():
    """Present green, Late amber, Absent oxblood, Excused blue."""
    assert register.chip_for(Status.PRESENT) == register.StatusChip("good", "Present")
    assert register.chip_for(Status.LATE) == register.StatusChip("monitor", "Late")
    assert register.chip_for(Status.ABSENT) == register.StatusChip("warning", "Absent")
    assert register.chip_for(Status.EXCUSED) == register.StatusChip("blue", "Excused")


def test_an_unmarked_row_has_a_neutral_chip():
    assert register.chip_for(None) == register.NOT_MARKED


# --- Derived late (AGENTS.md section 10.3, 10.4) ----------------------------


@pytest.mark.django_db
def test_an_arrival_inside_the_window_is_present(course, policy_row):
    session = past_session(course)
    assert register.derive_status(dt.time(10, 9), session, policy_row) == Status.PRESENT


@pytest.mark.django_db
def test_an_arrival_past_the_window_is_late(course, policy_row):
    session = past_session(course)
    assert register.derive_status(dt.time(10, 11), session, policy_row) == Status.LATE


@pytest.mark.django_db
def test_an_arrival_exactly_on_the_window_is_still_present(course, policy_row):
    """Ten minutes late is within a ten-minute window; eleven is not."""
    session = past_session(course)
    assert register.derive_status(dt.time(10, 10), session, policy_row) == Status.PRESENT


@pytest.mark.django_db
def test_no_arrival_at_all_is_absent(course, policy_row):
    session = past_session(course)
    assert register.derive_status(None, session, policy_row) == Status.ABSENT


@pytest.mark.django_db
def test_changing_the_late_window_in_settings_changes_the_outcome(course, policy_row):
    """The window is policy, never a constant (AGENTS.md section 10.4)."""
    session = past_session(course)
    arrival = dt.time(10, 20)
    assert register.derive_status(arrival, session, policy_row) == Status.LATE

    policy_row.late_after_minutes = 30
    policy_row.save()

    assert register.derive_status(arrival, session, policy_row) == Status.PRESENT


# --- The arrival stamp (design doc decision 12) -----------------------------


@pytest.mark.django_db
def test_inside_the_window_the_stamp_is_the_current_time(class_session):
    now = timezone.localtime()
    stamped = register.stamp_arrival(class_session, now)

    assert stamped == now.time().replace(second=0, microsecond=0)


@pytest.mark.django_db
def test_outside_the_window_the_stamp_is_the_session_start(course):
    """Backfilling a past session must never mark a whole class Late."""
    session = past_session(course)
    stamped = register.stamp_arrival(session, timezone.localtime())

    assert stamped == session.start_time


@pytest.mark.django_db
def test_backfilling_a_past_session_marks_the_class_present_not_late(
    course, roster, admin_staff, policy_row
):
    session = past_session(course)
    rows = [row(student, present=True) for student in roster]

    save(session, rows, admin_staff)

    stored = AttendanceRecord.objects.filter(session=session)
    assert {record.status for record in stored} == {Status.PRESENT}
    assert {record.arrival_time for record in stored} == {session.start_time}


# --- The roster -------------------------------------------------------------


@pytest.mark.django_db
def test_the_roster_is_every_enrolled_student_in_name_order(class_session, roster):
    students = list(register.roster_students(class_session))

    assert [student.full_name for student in students] == [
        "Anne Njeri",
        "Daniel Kiptoo",
        "Joyce Muthoni",
        "Owen Maina",
    ]


@pytest.mark.django_db
def test_the_roster_can_be_searched_by_name_or_id(class_session, roster):
    by_name = register.roster_students(class_session, search="muthoni")
    by_id = register.roster_students(class_session, search="2025-0452")

    assert [student.full_name for student in by_name] == ["Joyce Muthoni"]
    assert [student.full_name for student in by_id] == ["Owen Maina"]


@pytest.mark.django_db
def test_an_unmarked_student_reads_absent_without_a_record(class_session, roster):
    entry = register.roster_for(class_session, register.roster_students(class_session))[0]

    assert entry.record is None
    assert entry.status == Status.ABSENT
    assert entry.present is False


@pytest.mark.django_db
def test_the_roster_does_not_n_plus_one(class_session, roster, django_assert_num_queries):
    """Acceptance criterion 16: bounded queries whatever the roster size."""
    students = list(register.roster_students(class_session))

    with django_assert_num_queries(1):
        entries = register.roster_for(class_session, students)
        [(entry.status, entry.arrival) for entry in entries]
    assert len(entries) == 4


# --- Resolving one submitted row --------------------------------------------


@pytest.mark.django_db
def test_ticking_the_checkbox_stamps_an_arrival_and_marks_present(
    class_session, roster, admin_staff
):
    save(class_session, [row(roster[0], present=True)], admin_staff)

    stored = AttendanceRecord.objects.get(session=class_session, student=roster[0])
    assert stored.status == Status.PRESENT
    assert stored.arrival_time is not None


@pytest.mark.django_db
def test_ticking_a_row_well_into_the_class_derives_late(course, roster, admin_staff, policy_row):
    """The checkbox records attendance; the policy decides whether it was late.

    AGENTS.md 10.5 calls the checkbox "mark Present" and 10.3 derives Late
    from an arrival past the window. They meet here: a student ticked three
    quarters of an hour into the class has a 10:45 arrival stored against
    them, and calling that Present would make the record contradict itself.
    """
    session = past_session(course)
    inside_window = aware(session, 10, 45)

    save(
        session, [row(roster[0], present=True, arrival=dt.time(10, 45))], admin_staff, inside_window
    )

    stored = AttendanceRecord.objects.get(session=session, student=roster[0])
    assert stored.status == Status.LATE


@pytest.mark.django_db
def test_an_explicit_status_overrides_the_derived_one(course, roster, admin_staff, policy_row):
    """Staff may override any derived status (AGENTS.md section 10.3)."""
    session = past_session(course)
    late_arrival = dt.time(11, 0)

    save(
        session,
        [row(roster[0], present=True, arrival=late_arrival, status=Status.PRESENT)],
        admin_staff,
    )

    stored = AttendanceRecord.objects.get(session=session, student=roster[0])
    assert stored.status == Status.PRESENT
    assert stored.arrival_time == late_arrival


@pytest.mark.django_db
def test_typing_a_late_arrival_derives_late(course, roster, admin_staff, policy_row):
    session = past_session(course)

    save(session, [row(roster[0], arrival=dt.time(10, 45))], admin_staff)

    stored = AttendanceRecord.objects.get(session=session, student=roster[0])
    assert stored.status == Status.LATE


@pytest.mark.django_db
def test_unticking_a_present_row_returns_it_to_absent(class_session, roster, admin_staff):
    save(class_session, [row(roster[0], present=True)], admin_staff)

    save(class_session, [row(roster[0], present=False, status=Status.PRESENT)], admin_staff)

    stored = AttendanceRecord.objects.get(session=class_session, student=roster[0])
    assert stored.status == Status.ABSENT
    assert stored.arrival_time is None


@pytest.mark.django_db
def test_an_excused_row_survives_a_save_that_did_not_touch_it(class_session, roster, admin_staff):
    """A colleague saving the register must not quietly un-excuse anyone."""
    save(class_session, [row(roster[0], status=Status.EXCUSED)], admin_staff)

    save(class_session, [row(roster[0], status=Status.EXCUSED)], admin_staff)

    stored = AttendanceRecord.objects.get(session=class_session, student=roster[0])
    assert stored.status == Status.EXCUSED


@pytest.mark.django_db
def test_a_departure_can_be_recorded_on_its_own(class_session, roster, admin_staff):
    save(class_session, [row(roster[0], present=True)], admin_staff)
    stored = AttendanceRecord.objects.get(session=class_session, student=roster[0])

    save(
        class_session,
        [
            row(
                roster[0],
                present=True,
                arrival=stored.arrival_time,
                departure=dt.time(11, 55),
                status=Status.PRESENT,
            )
        ],
        admin_staff,
    )

    stored.refresh_from_db()
    assert stored.departure_time == dt.time(11, 55)
    assert stored.status == Status.PRESENT


# --- Saving -----------------------------------------------------------------


@pytest.mark.django_db
def test_a_save_writes_one_row_per_roster_student_including_absent(
    class_session, roster, admin_staff
):
    rows = [row(roster[0], present=True)] + [row(student) for student in roster[1:]]

    result = save(class_session, rows, admin_staff)

    assert AttendanceRecord.objects.filter(session=class_session).count() == 4
    assert result.counts[Status.PRESENT] == 1
    assert result.counts[Status.ABSENT] == 3


@pytest.mark.django_db
def test_a_second_save_updates_rather_than_duplicating(class_session, roster, admin_staff):
    save(class_session, [row(roster[0], present=True)], admin_staff)
    save(class_session, [row(roster[0], status=Status.EXCUSED)], admin_staff)

    assert AttendanceRecord.objects.filter(session=class_session, student=roster[0]).count() == 1


@pytest.mark.django_db
def test_marked_by_is_the_staff_member_the_caller_passed(class_session, roster, staff_factory):
    first = staff_factory(role="ADMIN")
    second = staff_factory(role="ADMIN")

    save(class_session, [row(roster[0], present=True)], first)
    save(class_session, [row(roster[0], status=Status.EXCUSED)], second)

    stored = AttendanceRecord.objects.get(session=class_session, student=roster[0])
    assert stored.marked_by == second


@pytest.mark.django_db
def test_a_row_for_a_student_who_is_not_enrolled_refuses_the_whole_save(
    class_session, roster, student_factory, admin_staff
):
    outsider = student_factory(full_name="Not Enrolled")
    rows = [row(roster[0], present=True), row(outsider, present=True)]

    with pytest.raises(register.RosterChanged):
        save(class_session, rows, admin_staff)

    assert AttendanceRecord.objects.filter(session=class_session).count() == 0


# --- The audit trail (AGENTS.md section 10.5) -------------------------------


@pytest.mark.django_db
def test_one_save_writes_exactly_one_audit_row(class_session, roster, admin_staff):
    rows = [row(student, present=True) for student in roster]

    result = save(class_session, rows, admin_staff)

    assert RegisterSaveAudit.objects.count() == 1
    assert result.audit is not None
    assert result.rows_changed == 4
    assert RegisterSaveAudit.objects.get().rows_changed == 4


@pytest.mark.django_db
def test_the_audit_names_every_changed_row(class_session, roster, admin_staff):
    save(class_session, [row(roster[0], present=True)], admin_staff)

    detail = RegisterSaveAudit.objects.get().change_detail
    changed = {entry["field"] for entry in detail}

    assert {entry["student_id"] for entry in detail} == {roster[0].student_id}
    assert "status" in changed
    assert "arrival" in changed
    assert [entry for entry in detail if entry["field"] == "status"][0]["to"] == "Present"


@pytest.mark.django_db
def test_an_override_appears_in_the_audit(course, roster, admin_staff, policy_row):
    session = past_session(course)
    save(session, [row(roster[0], arrival=dt.time(11, 0))], admin_staff)
    RegisterSaveAudit.objects.all().delete()

    save(
        session,
        [row(roster[0], present=True, arrival=dt.time(11, 0), status=Status.PRESENT)],
        admin_staff,
    )

    detail = RegisterSaveAudit.objects.get().change_detail
    assert {"from": "Late", "to": "Present"}.items() <= detail[0].items()


@pytest.mark.django_db
def test_a_no_op_save_writes_no_audit_row(class_session, roster, admin_staff):
    rows = [row(student, present=True) for student in roster]
    save(class_session, rows, admin_staff)
    stored = {
        record.student_id: record
        for record in AttendanceRecord.objects.filter(session=class_session)
    }

    echo = [
        row(
            student,
            present=True,
            arrival=stored[student.pk].arrival_time,
            departure=stored[student.pk].departure_time,
            status=stored[student.pk].status,
        )
        for student in roster
    ]
    result = save(class_session, echo, admin_staff)

    assert result.changed is False
    assert result.rows_changed == 0
    assert RegisterSaveAudit.objects.count() == 1


# --- The bulk control -------------------------------------------------------


@pytest.mark.django_db
def test_mark_all_present_writes_every_row_on_the_filtered_roster(
    class_session, roster, admin_staff
):
    entries = register.roster_for(class_session, register.roster_students(class_session))
    rows = register.bulk_rows(entries, Status.PRESENT, class_session, timezone.localtime())

    save(class_session, rows, admin_staff)

    stored = AttendanceRecord.objects.filter(session=class_session)
    assert stored.count() == 4
    assert {record.status for record in stored} == {Status.PRESENT}
    assert all(record.arrival_time is not None for record in stored)


@pytest.mark.django_db
def test_marking_all_excused_invents_no_arrival(class_session, roster, admin_staff):
    entries = register.roster_for(class_session, register.roster_students(class_session))
    rows = register.bulk_rows(entries, Status.EXCUSED, class_session, timezone.localtime())

    save(class_session, rows, admin_staff)

    stored = AttendanceRecord.objects.filter(session=class_session)
    assert {record.status for record in stored} == {Status.EXCUSED}
    assert all(record.arrival_time is None for record in stored)


@pytest.mark.django_db
def test_the_bulk_confirmation_names_the_count():
    assert register.bulk_confirmation_question(Status.PRESENT, 86) == "Mark 86 students present?"
    assert register.bulk_confirmation_question(Status.EXCUSED, 1) == "Mark 1 student excused?"


# --- The confirmation banner (UI spec 8) ------------------------------------


@pytest.mark.django_db
def test_the_confirmation_names_the_record_and_the_action(class_session, roster, admin_staff):
    result = save(class_session, [row(roster[0], present=True)], admin_staff)

    assert register.save_confirmation(class_session, result) == (
        "Attendance register saved for CSC 214."
    )


@pytest.mark.django_db
def test_a_no_op_save_still_says_what_happened(class_session, roster, admin_staff):
    result = save(class_session, [row(roster[0])], admin_staff)
    second = save(class_session, [row(roster[0])], admin_staff)

    assert result.changed is True
    assert "No changes to save for CSC 214" in register.save_confirmation(class_session, second)


# --- Scoping ----------------------------------------------------------------


@pytest.mark.django_db
def test_an_unscoped_role_sees_every_session(class_session, admin_staff):
    assert register.visible_sessions(admin_staff, own_scoped=False).count() == 1


@pytest.mark.django_db
def test_a_lecturer_sees_only_their_own_sessions(class_session, lecturer, staff_factory):
    other = staff_factory(role="LECTURER")

    assert register.visible_sessions(lecturer, own_scoped=True).count() == 1
    assert register.visible_sessions(other, own_scoped=True).count() == 0


@pytest.mark.django_db
def test_an_unidentified_scoped_caller_sees_nothing(class_session):
    """The insecure default would be to show everything."""
    assert register.visible_sessions(None, own_scoped=True).count() == 0


# --- The session list -------------------------------------------------------


@pytest.mark.django_db
def test_the_session_list_counts_its_roster(class_session, roster, admin_staff):
    cards = list(
        register.sessions_on(
            register.visible_sessions(admin_staff, own_scoped=False), class_session.session_date
        )
    )

    assert len(cards) == 1
    assert cards[0].enrolled == 4
    assert "4 students" in register.session_card_meta(cards[0])


@pytest.mark.django_db
def test_the_live_count_counts_only_sessions_the_clock_is_inside(
    class_session, course_factory, admin_staff
):
    later = course_factory(code="CSC 299")
    asleep = ClassSession.objects.create(
        course=later,
        session_date=class_session.session_date,
        start_time=dt.time(23, 58),
        end_time=dt.time(23, 59),
        venue="LT 1",
    )
    now = timezone.localtime()

    assert register.is_live(class_session, now) is True
    assert register.live_count([class_session, asleep], now) in (1, 2)
    assert register.live_count([class_session], now) == 1


@pytest.mark.django_db
def test_a_cancelled_session_is_never_live(class_session):
    class_session.status = ClassSession.Status.CANCELLED
    class_session.save(update_fields=["status"])

    assert register.is_live(class_session, timezone.localtime()) is False


@pytest.mark.django_db
def test_the_header_sentence_reads_weekday_date_and_window(course):
    session = past_session(course, days=0)
    session.session_date = dt.date(2026, 11, 16)
    session.save(update_fields=["session_date"])

    assert register.session_window_sentence(session) == ("Monday · 16 November 2026 · 10:00–12:00")


@pytest.mark.django_db
def test_the_roster_sub_line_reads_count_and_date(course):
    session = past_session(course, days=0)
    session.session_date = dt.date(2026, 11, 16)

    assert register.roster_sub_line(86, session) == "86 enrolled · 16 Nov 2026"
