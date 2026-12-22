"""The timetable `seed_demo` loads.

Kept beside the command for the same reason as the student intake: the command
stays readable as it grows.

The six course units are the five named across the screenshots and AGENTS.md
section 8, plus one more so each lecturer carries a believable load. Their
codes, titles, lecturers, venues and times are transcribed from
`UI_Design/courses.png` where that screenshot shows them.

Enrolment is deterministic: one seeded `random.Random` picks the same roster
on every machine, so a failing test or a screenshot comparison is
reproducible. Nothing is faked — the directory's "Enrolled" column counts
these rows, and the figures are demo-sized (design doc decision 9).
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import time

#: Seeded once, so the demo roster is identical on every machine.
ENROLMENT_SEED = 20265


@dataclass(frozen=True)
class SeedCourse:
    """One course unit to create, in the shape `seed_demo` writes."""

    code: str
    title: str
    lecturer_staff_id: str
    venue: str
    weekday: int
    start_time: time
    end_time: time
    expected_enrollment: int
    #: How many of the sixty demo students to enrol on it.
    roster_size: int


#: CSC 214, EDU 306 and BIT 220 are transcribed from courses.png exactly --
#: lecturer, venue and `Mon · 10:00–12:00` schedule included. The other three
#: are the course codes AGENTS.md section 8 names, plus ACC 210 so Prof.
#: Achieng is not a single-course lecturer.
COURSES: tuple[SeedCourse, ...] = (
    SeedCourse(
        code="CSC 214",
        title="Data Structures",
        lecturer_staff_id="LEC-0086",
        venue="LT 3",
        weekday=0,
        start_time=time(10, 0),
        end_time=time(12, 0),
        expected_enrollment=92,
        roster_size=34,
    ),
    SeedCourse(
        code="EDU 306",
        title="Curriculum Studies",
        lecturer_staff_id="LEC-0112",
        venue="B14",
        weekday=0,
        start_time=time(14, 0),
        end_time=time(16, 0),
        expected_enrollment=80,
        roster_size=28,
    ),
    SeedCourse(
        code="BIT 220",
        title="Systems Analysis",
        lecturer_staff_id="LEC-0086",
        venue="Lab 2",
        weekday=1,
        start_time=time(8, 0),
        end_time=time(10, 0),
        expected_enrollment=64,
        roster_size=22,
    ),
    SeedCourse(
        code="ACC 102",
        title="Financial Accounting",
        lecturer_staff_id="LEC-0034",
        venue="LT 1",
        weekday=2,
        start_time=time(9, 0),
        end_time=time(11, 0),
        expected_enrollment=110,
        roster_size=31,
    ),
    SeedCourse(
        code="LAW 201",
        title="Constitutional Law",
        lecturer_staff_id="LEC-0145",
        venue="LT 2",
        weekday=3,
        start_time=time(11, 0),
        end_time=time(13, 0),
        expected_enrollment=75,
        roster_size=19,
    ),
    SeedCourse(
        code="ACC 210",
        title="Management Accounting",
        lecturer_staff_id="LEC-0034",
        venue="LT 1",
        weekday=4,
        start_time=time(13, 0),
        end_time=time(15, 0),
        expected_enrollment=68,
        roster_size=24,
    ),
)


def roster_for(course: SeedCourse, student_ids: list[str]) -> list[str]:
    """The student IDs enrolled on one course, the same on every machine."""
    chooser = random.Random(f"{ENROLMENT_SEED}-{course.code}")
    size = min(course.roster_size, len(student_ids))
    return sorted(chooser.sample(sorted(student_ids), size))
