"""The student intake `seed_demo` loads.

Kept beside the command rather than inside it so the command stays readable as
it grows: step 5 adds courses, step 6 adds sessions and attendance.

Two properties matter more than the data itself:

* **Deterministic.** One seeded `random.Random` produces the same sixty
  students on every machine, so a screenshot comparison or a failing test is
  reproducible.
* **Idempotent.** Every row goes through `get_or_create` on `student_id`, so a
  second run creates nothing and changes nothing.

The four students named in `students.png` are declared exactly, including the
registration date `studentProfile.png` shows. The rest are generated. No
photograph is seeded: `media/` is git-ignored and a student's likeness is not
demo data.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date

#: Intake year -> year of study, for the 2026/27 session.
YEAR_OF_INTAKE: dict[int, int] = {2025: 1, 2024: 2, 2023: 3, 2022: 4}

#: Programme code -> the short form used in a registration number.
PROGRAMME_ABBREVIATION: dict[str, str] = {
    "BSC-CS": "CSC",
    "BSC-IT": "BIT",
    "BA-EDU": "EDU",
    "BCOM-ACC": "ACC",
    "LLB": "LAW",
}

EMAIL_DOMAIN = "northbridge.ac.ke"


@dataclass(frozen=True)
class SeedStudent:
    """One student to create, in the shape `seed_demo` writes."""

    student_id: str
    registration_number: str
    full_name: str
    programme_code: str
    year_of_study: int
    phone: str
    email: str
    registered_on: date | None = None


#: Transcribed from students.png and studentProfile.png. These four must match
#: the screenshots exactly; everything else is generated around them.
NAMED_STUDENTS: tuple[SeedStudent, ...] = (
    SeedStudent(
        student_id="STU-2023-0148",
        registration_number="REG/CSC/23/0148",
        full_name="Joyce Muthoni",
        programme_code="BSC-CS",
        year_of_study=3,
        phone="+254 712 884 219",
        email="j.muthoni@northbridge.ac.ke",
        registered_on=date(2023, 9, 11),
    ),
    SeedStudent(
        student_id="STU-2024-0286",
        registration_number="REG/EDU/24/0286",
        full_name="Daniel Kiptoo",
        programme_code="BA-EDU",
        year_of_study=2,
        phone="+254 721 455 108",
        email="d.kiptoo@northbridge.ac.ke",
        registered_on=date(2024, 9, 9),
    ),
    SeedStudent(
        student_id="STU-2022-0031",
        registration_number="REG/BIT/22/0031",
        full_name="Anne Njeri",
        programme_code="BSC-IT",
        year_of_study=4,
        phone="+254 733 902 644",
        email="a.njeri@northbridge.ac.ke",
        registered_on=date(2022, 9, 12),
    ),
    SeedStudent(
        student_id="STU-2025-0452",
        registration_number="REG/ACC/25/0452",
        full_name="Owen Maina",
        programme_code="BCOM-ACC",
        year_of_study=1,
        phone="+254 745 318 077",
        email="o.maina@northbridge.ac.ke",
        registered_on=date(2025, 9, 8),
    ),
)

FIRST_NAMES: tuple[str, ...] = (
    "Aisha",
    "Brian",
    "Cynthia",
    "David",
    "Esther",
    "Faith",
    "George",
    "Hannah",
    "Ian",
    "Janet",
    "Kelvin",
    "Lydia",
    "Martin",
    "Naomi",
    "Oscar",
    "Patience",
    "Quinter",
    "Robert",
    "Sharon",
    "Timothy",
    "Ursula",
    "Victor",
    "Winnie",
    "Xavier",
    "Yvonne",
    "Zakayo",
    "Caroline",
    "Dennis",
    "Eunice",
    "Felix",
)

LAST_NAMES: tuple[str, ...] = (
    "Achieng",
    "Barasa",
    "Chepkoech",
    "Dieno",
    "Ekiru",
    "Gitonga",
    "Hassan",
    "Irungu",
    "Juma",
    "Kariuki",
    "Lagat",
    "Mutiso",
    "Ndungu",
    "Ochieng",
    "Phillips",
    "Rotich",
    "Simiyu",
    "Tanui",
    "Wekesa",
    "Yegon",
    "Kimani",
    "Omondi",
    "Wanjala",
    "Mwende",
    "Chirchir",
    "Nyambura",
)

PHONE_PREFIXES: tuple[str, ...] = ("+254 70", "+254 71", "+254 72", "+254 73", "+254 74")

#: Four named plus fifty-six generated: demo-sized, per design doc decision 9.
GENERATED_COUNT = 56
RANDOM_SEED = 20262027


def student_intake() -> list[SeedStudent]:
    """The full intake, named students first, in a fixed order."""
    return [*NAMED_STUDENTS, *_generated_students()]


def _generated_students() -> list[SeedStudent]:
    rng = random.Random(RANDOM_SEED)
    programme_codes = list(PROGRAMME_ABBREVIATION)
    intake_years = list(YEAR_OF_INTAKE)
    taken_emails = {student.email for student in NAMED_STUDENTS}

    students: list[SeedStudent] = []
    for index in range(GENERATED_COUNT):
        # Cycling the programme and the year spreads the intake evenly across
        # the five programmes and the four year groups.
        programme_code = programme_codes[index % len(programme_codes)]
        intake_year = intake_years[index % len(intake_years)]
        abbreviation = PROGRAMME_ABBREVIATION[programme_code]

        full_name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
        # Serials are spaced seven apart with an offset below seven, so no two
        # generated students can collide and none can hit the four named ones,
        # whose serials are all below 500.
        serial = 1000 + index * 7 + rng.randrange(1, 7)

        email = _unique_email(full_name, taken_emails)
        taken_emails.add(email)

        students.append(
            SeedStudent(
                student_id=f"STU-{intake_year}-{serial:04d}",
                registration_number=f"REG/{abbreviation}/{str(intake_year)[-2:]}/{serial:04d}",
                full_name=full_name,
                programme_code=programme_code,
                year_of_study=YEAR_OF_INTAKE[intake_year],
                phone=_phone(rng),
                email=email,
                registered_on=date(intake_year, 9, rng.randrange(5, 16)),
            )
        )
    return students


def _phone(rng: random.Random) -> str:
    return (
        f"{rng.choice(PHONE_PREFIXES)}{rng.randrange(10, 100)} "
        f"{rng.randrange(100, 1000)} {rng.randrange(100, 1000)}"
    )


def _unique_email(full_name: str, taken: set[str]) -> str:
    first, last = full_name.split()
    base = f"{first[0].lower()}.{last.lower()}"
    candidate = f"{base}@{EMAIL_DOMAIN}"
    suffix = 2
    while candidate in taken:
        candidate = f"{base}{suffix}@{EMAIL_DOMAIN}"
        suffix += 1
    return candidate
