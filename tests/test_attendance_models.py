"""`AttendanceRecord` and `RegisterSaveAudit`: the constraints that keep history honest."""

from __future__ import annotations

import datetime as dt

import pytest
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError

from apps.attendance.models import AttendanceRecord, RegisterSaveAudit

Status = AttendanceRecord.Status


def record(session, student, staff, **kwargs):
    return AttendanceRecord.objects.create(
        session=session, student=student, marked_by=staff, **kwargs
    )


# --- The status vocabulary --------------------------------------------------


def test_there_are_exactly_four_statuses():
    """A fifth status, or a synonym, is a defect (AGENTS.md section 10.1)."""
    assert [status.value for status in Status] == ["PRESENT", "LATE", "ABSENT", "EXCUSED"]
    assert [status.label for status in Status] == ["Present", "Late", "Absent", "Excused"]


def test_the_two_capture_methods_are_manual_and_face():
    assert [method.value for method in AttendanceRecord.Method] == ["MANUAL", "FACE"]


@pytest.mark.django_db
def test_a_new_record_defaults_to_absent_and_manual(class_session, roster, admin_staff):
    row = record(class_session, roster[0], admin_staff)

    assert row.status == Status.ABSENT
    assert row.method == AttendanceRecord.Method.MANUAL
    assert row.arrival_time is None
    assert row.departure_time is None


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("status", "attended"),
    [
        (Status.PRESENT, True),
        (Status.LATE, True),
        (Status.ABSENT, False),
        (Status.EXCUSED, False),
    ],
)
def test_attended_covers_present_and_late_only(
    class_session, roster, admin_staff, status, attended
):
    """The rate's numerator is present + late (AGENTS.md section 10.2)."""
    assert record(class_session, roster[0], admin_staff, status=status).attended is attended


# --- Constraints ------------------------------------------------------------


@pytest.mark.django_db
def test_a_student_has_one_record_per_session(class_session, roster, admin_staff):
    record(class_session, roster[0], admin_staff)

    with pytest.raises(IntegrityError), transaction.atomic():
        record(class_session, roster[0], admin_staff)


@pytest.mark.django_db
def test_two_students_may_share_a_session(class_session, roster, admin_staff):
    record(class_session, roster[0], admin_staff)
    record(class_session, roster[1], admin_staff)

    assert AttendanceRecord.objects.filter(session=class_session).count() == 2


@pytest.mark.django_db
def test_a_student_with_attendance_cannot_be_deleted(class_session, roster, admin_staff):
    """Attendance history is never deleted (AGENTS.md section 8)."""
    record(class_session, roster[0], admin_staff)

    with pytest.raises(ProtectedError):
        roster[0].delete()


@pytest.mark.django_db
def test_a_session_with_attendance_cannot_be_deleted(class_session, roster, admin_staff):
    record(class_session, roster[0], admin_staff)

    with pytest.raises(ProtectedError):
        class_session.delete()


@pytest.mark.django_db
def test_the_staff_member_who_marked_a_record_cannot_be_deleted(class_session, roster, admin_staff):
    record(class_session, roster[0], admin_staff)

    with pytest.raises(ProtectedError):
        admin_staff.delete()


# --- The audit row ----------------------------------------------------------


@pytest.mark.django_db
def test_an_audit_row_names_the_session_the_staff_member_and_the_rows(class_session, admin_staff):
    audit = RegisterSaveAudit.objects.create(
        session=class_session,
        saved_by=admin_staff,
        rows_changed=2,
        change_detail=[
            {"student_id": "STU-2023-0148", "field": "status", "from": None, "to": "Present"},
            {"student_id": "STU-2023-0148", "field": "arrival", "from": None, "to": "09:53"},
            {"student_id": "STU-2022-0031", "field": "status", "from": None, "to": "Late"},
        ],
    )

    assert audit.rows_changed == 2
    # Three changed values, two students: the detail is per value, the count
    # is per row, and the audit screen reads both.
    assert audit.students_changed == 2
    assert isinstance(audit.saved_at, dt.datetime)


@pytest.mark.django_db
def test_audit_rows_list_newest_first(class_session, admin_staff):
    first = RegisterSaveAudit.objects.create(
        session=class_session, saved_by=admin_staff, rows_changed=1
    )
    second = RegisterSaveAudit.objects.create(
        session=class_session, saved_by=admin_staff, rows_changed=1
    )

    assert list(RegisterSaveAudit.objects.all()) == [second, first]
