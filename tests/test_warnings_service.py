"""Candidate rows, filters and the write that issues a warning."""

from __future__ import annotations

import datetime as dt

import pytest
from django.utils import timezone

from apps.academics.models import ClassSession
from apps.attendance.models import AttendanceRecord, AttendanceWarning
from apps.policy.models import SystemPolicy
from core.services import warnings

Status = AttendanceRecord.Status
Stage = AttendanceWarning.Stage


@pytest.fixture
def policy(db) -> SystemPolicy:
    return SystemPolicy.load()


def session_on(course, days_ago: int) -> ClassSession:
    return ClassSession.objects.create(
        course=course,
        session_date=timezone.localdate() - dt.timedelta(days=days_ago),
        start_time=dt.time(10, 0),
        end_time=dt.time(12, 0),
        venue=course.venue,
    )


def record(session, student, status, marked_by) -> AttendanceRecord:
    return AttendanceRecord.objects.create(
        session=session, student=student, status=status, marked_by=marked_by
    )


@pytest.fixture
def attended(course, roster, admin_staff):
    """Four sessions: the first student misses every one, the rest miss one.

    That puts one student at 0% and three at exactly 75% — on the default
    threshold rather than below it, which is the boundary worth testing.
    """
    sessions = [session_on(course, days) for days in (28, 21, 14, 7)]
    for position, session in enumerate(sessions):
        for index, student in enumerate(roster):
            missed = index == 0 or position == 0
            record(
                session,
                student,
                Status.ABSENT if missed else Status.PRESENT,
                admin_staff,
            )
    return sessions


# --- Candidate rows ---------------------------------------------------------


@pytest.mark.django_db
def test_only_students_below_the_threshold_are_listed(policy, roster, attended):
    rows = warnings.candidate_rows(roster, policy)

    assert [row.student.full_name for row in rows] == [roster[0].full_name]
    assert rows[0].percentage == pytest.approx(0.0)


@pytest.mark.django_db
def test_a_wholly_excused_student_is_not_a_candidate(policy, course, roster, admin_staff):
    """Excused absences leave no rate, so there is nothing to warn about."""
    session = session_on(course, 7)
    for student in roster:
        record(session, student, Status.EXCUSED, admin_staff)

    assert warnings.candidate_rows(roster, policy) == []


@pytest.mark.django_db
def test_a_recovered_student_stays_listed_while_a_warning_is_open(
    policy, roster, attended, admin_staff
):
    """Somebody still has to close the warning, so the row cannot vanish."""
    healthy = roster[1]
    AttendanceWarning.objects.create(
        student=healthy,
        stage=Stage.FIRST,
        attendance_rate_at_issue=60.0,
        issued_by=admin_staff,
    )

    rows = warnings.candidate_rows(roster, policy)
    listed = {row.student.pk: row for row in rows}

    assert healthy.pk in listed
    assert listed[healthy.pk].stage == Stage.FIRST
    assert listed[healthy.pk].is_monitor is False


@pytest.mark.django_db
def test_a_row_shows_the_issued_stage_not_the_eligible_one(policy, roster, attended, admin_staff):
    """Decision D2: the column reads the open warning, never a derived ladder."""
    at_risk = roster[0]
    AttendanceWarning.objects.create(
        student=at_risk,
        stage=Stage.FIRST,
        attendance_rate_at_issue=70.0,
        issued_by=admin_staff,
    )

    row = next(row for row in warnings.candidate_rows(roster, policy) if row.student == at_risk)

    # The student is at 0%, which derives FINAL — the column still reads what
    # was actually issued.
    assert row.stage == Stage.FIRST
    assert row.stage_label == "First warning"
    assert row.stage_chip == "warning"


@pytest.mark.django_db
def test_a_monitored_student_reads_monitor_and_is_offered_the_issue_action(
    policy, roster, attended
):
    row = warnings.candidate_rows(roster, policy)[0]

    assert row.stage == warnings.MONITOR
    assert row.stage_label == "Monitor"
    assert row.stage_chip == "monitor"
    assert row.action_label == "Issue warning"
    assert row.student.student_id in row.action_url


@pytest.mark.django_db
def test_last_present_is_the_most_recent_session_actually_attended(
    policy, course, roster, admin_staff
):
    old, recent = session_on(course, 21), session_on(course, 3)
    student = roster[0]
    record(old, student, Status.PRESENT, admin_staff)
    record(recent, student, Status.ABSENT, admin_staff)
    for other in roster[1:]:
        record(old, other, Status.PRESENT, admin_staff)
        record(recent, other, Status.PRESENT, admin_staff)

    row = next(row for row in warnings.candidate_rows(roster, policy) if row.student == student)

    assert row.last_present == old.session_date


@pytest.mark.django_db
def test_moving_the_threshold_moves_the_list(policy, roster, attended):
    assert len(warnings.candidate_rows(roster, policy)) == 1

    policy.at_risk_threshold = 80
    policy.save()

    assert len(warnings.candidate_rows(roster, policy)) == len(roster)


@pytest.mark.django_db
def test_the_attendance_chip_reads_the_stage_ladder(policy):
    assert warnings.attendance_chip(90.0, policy) == "good"
    assert warnings.attendance_chip(70.0, policy) == "monitor"
    assert warnings.attendance_chip(60.0, policy) == "warning"
    assert warnings.attendance_chip(None, policy) == "neutral"


# --- Filters ----------------------------------------------------------------


@pytest.mark.django_db
def test_search_matches_name_and_student_id(policy, roster, attended):
    policy.at_risk_threshold = 80
    policy.save()
    rows = warnings.candidate_rows(roster, policy)

    by_name = warnings.apply_filters(rows, search=roster[0].full_name.split()[0])
    by_id = warnings.apply_filters(rows, search=roster[1].student_id)

    assert [row.student for row in by_name] == [roster[0]]
    assert [row.student for row in by_id] == [roster[1]]


@pytest.mark.django_db
def test_the_stage_filter_separates_monitor_from_issued(policy, roster, attended, admin_staff):
    policy.at_risk_threshold = 80
    policy.save()
    AttendanceWarning.objects.create(
        student=roster[1],
        stage=Stage.SECOND,
        attendance_rate_at_issue=60.0,
        issued_by=admin_staff,
    )
    rows = warnings.candidate_rows(roster, policy)

    monitored = warnings.apply_filters(rows, stage=warnings.MONITOR)
    second = warnings.apply_filters(rows, stage=Stage.SECOND)

    assert roster[1] not in [row.student for row in monitored]
    assert [row.student for row in second] == [roster[1]]


@pytest.mark.django_db
def test_the_department_filter_narrows_to_one_department(policy, roster, attended):
    rows = warnings.candidate_rows(roster, policy)
    department_id = roster[0].department_id

    assert warnings.apply_filters(rows, department=str(department_id)) == rows
    assert warnings.apply_filters(rows, department=str(department_id + 99)) == []


# --- Issuing ----------------------------------------------------------------


@pytest.mark.django_db
def test_issuing_writes_one_warning_with_a_snapshot_rate(policy, roster, attended, admin_staff):
    warning = warnings.issue_warning(roster[0], admin_staff, policy)

    assert AttendanceWarning.objects.count() == 1
    assert warning.stage == Stage.FINAL
    assert warning.attendance_rate_at_issue == pytest.approx(0.0)
    assert warning.issued_by == admin_staff
    assert warning.status == AttendanceWarning.Status.OPEN
    assert warning.next_action


@pytest.mark.django_db
def test_the_snapshot_is_not_recomputed_when_attendance_changes(
    policy, course, roster, attended, admin_staff
):
    warning = warnings.issue_warning(roster[0], admin_staff, policy)
    captured = warning.attendance_rate_at_issue

    later = session_on(course, 1)
    record(later, roster[0], Status.PRESENT, admin_staff)

    warning.refresh_from_db()
    assert warning.attendance_rate_at_issue == captured


@pytest.mark.django_db
def test_a_student_meeting_the_policy_cannot_be_warned(policy, roster, attended, admin_staff):
    with pytest.raises(warnings.WarningNotWarranted):
        warnings.issue_warning(roster[1], admin_staff, policy)

    assert AttendanceWarning.objects.count() == 0


@pytest.mark.django_db
def test_bulk_issue_writes_one_warning_per_student_and_skips_the_rest(
    policy, roster, attended, admin_staff
):
    issued = warnings.bulk_issue(roster, admin_staff, policy)

    assert len(issued) == 1
    assert issued[0].student == roster[0]
    assert AttendanceWarning.objects.count() == 1


@pytest.mark.django_db
def test_the_confirmation_names_the_record_and_the_action(policy, roster, attended, admin_staff):
    warning = warnings.issue_warning(roster[0], admin_staff, policy)

    sentence = warnings.issue_confirmation(warning)

    assert roster[0].full_name in sentence
    assert "Final warning" in sentence


# --- Cards and export -------------------------------------------------------


@pytest.mark.django_db
def test_the_cards_count_the_rows_and_the_stored_warnings(policy, roster, attended, admin_staff):
    warnings.issue_warning(roster[0], admin_staff, policy)
    rows = warnings.candidate_rows(roster, policy)

    cards = warnings.warning_cards(rows, AttendanceWarning.objects.all(), policy)

    assert cards[0].label == "Students below 75%"
    assert cards[0].value == "1"
    assert cards[1].value == "1"
    assert cards[1].meta == "1 still open"


@pytest.mark.django_db
def test_the_export_opens_with_the_provenance_block(policy, roster, attended, admin_staff):
    rows = warnings.candidate_rows(roster, policy)
    now = timezone.localtime()

    lines = list(warnings.csv_rows(rows, admin_staff, own_scoped=False, generated_at=now))

    labels = [line[0] for line in lines if line]
    assert "Report" in labels
    assert "Period" in labels
    assert "Scope" in labels
    assert "Generated by" in labels
    assert "Generated at" in labels
    # Dates are ISO-8601 in exports (AGENTS.md section 10.7).
    generated = next(line for line in lines if line and line[0] == "Generated at")
    assert generated[1].startswith(now.date().isoformat())
    assert warnings.CSV_HEADER in lines


@pytest.mark.django_db
def test_a_student_between_the_threshold_and_the_first_stage_is_watched_not_warned(
    policy, roster, attended
):
    """The two policy numbers are separate, so the gap between them is real.

    At a threshold of 80 with the stage ladder still at 75/65/50, a student on
    75% is at risk but below no stage. The row appears, reads Monitor, and
    offers Review rather than a control that would refuse itself.
    """
    policy.at_risk_threshold = 80
    policy.save()

    rows = {row.student.pk: row for row in warnings.candidate_rows(roster, policy)}
    watched = rows[roster[1].pk]

    assert watched.percentage == pytest.approx(75.0)
    assert watched.is_monitor is True
    assert watched.can_issue is False
    assert watched.action_label == "Review"
    assert watched not in warnings.monitor_rows(rows.values())


@pytest.mark.django_db
def test_bulk_targets_are_only_the_rows_that_will_change(policy, roster, attended):
    policy.at_risk_threshold = 80
    policy.save()
    rows = warnings.candidate_rows(roster, policy)

    targets = warnings.monitor_rows(rows)

    assert [row.student for row in targets] == [roster[0]]
