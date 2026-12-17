# Reference data and seed command

Build-order step 2 of 10 (design doc §12). The last step before any screen
shows real data.

---

## Goal

Create the reference-data spine every later step depends on: the `academics`
app (`Department`, `Programme`, `AcademicYear`, `Semester`), the `policy` app
(`SystemPolicy` singleton), the `StaffUser.department` FK the foundation left
pending, and `python manage.py seed_demo`.

This step delivers **no new screen**. Its visible result is that the sidebar
footer and the wordmark stop being hard-coded constants and start reading the
database.

Explicitly out of scope: `Course`, `ClassSession` and `Enrollment` (step 5),
`Student` (step 3), the Settings → System tab that edits the policy (step 10).

---

## Documents read and screenshots viewed

- `AGENTS.md` §§6, 7, 8, 9.1, 9.2, 10.4, 17, 18, 19
- Design doc §8 (`academics`, `policy` model definitions), §9 decisions 1, 3,
  6, 9, §11 project structure, §12 build order
- `Smart Student Attendance System.md` §4.1, §4.3 (tokens — unchanged here)
- Screenshots: `dashboard.png`, `settings.png`, `lecturers.png`, `courses.png`,
  `students.png` — read for the sidebar footer, wordmark, staff ID formats,
  department names, programme names and the Settings tab row

## Library documentation consulted

- Context7 `/django/django` 5.1, model constraints. **`CheckConstraint` takes
  `condition=`, not `check=`** — `check` is deprecated as of Django 5.1 and
  must not be used. `UniqueConstraint(fields=[...], condition=Q(...))` is the
  partial-unique form, supported on SQLite.
- Installed version confirmed: Django 5.1.15.

## Existing code inspected

| File | Why it matters |
|---|---|
| `apps/accounts/models.py` | Its docstring already promises `department` FK "by migration in build-order step 2" |
| `core/context_processors.py` | Holds the four placeholder constants this step replaces; written so templates need not change |
| `templates/base/_sidebar.html` | Footer renders `academic_year_label` / `semester_label` |
| `config/settings.py` | `INSTALLED_APPS` currently ends at `apps.accounts` |
| `tests/conftest.py` | `staff_factory` fixture, `PASSWORD` constant — new fixtures follow its shape |

---

## Decisions and assumptions

1. **Two new apps, not one.** `apps/academics/` and `apps/policy/`, matching
   design doc §11 exactly. `SystemPolicy` is not folded into `academics`.
2. **`SystemPolicy` is a true singleton.** `pk=1` forced in `save()`, a
   `load()` classmethod that gets-or-creates, and `delete()` refused. Reads go
   through `SystemPolicy.load()` so no caller ever handles a missing row.
3. **`warning_stages` shape.** `JSONField` holding a list of three objects,
   default
   `[{"stage": "FIRST", "threshold": 75}, {"stage": "SECOND", "threshold": 65}, {"stage": "FINAL", "threshold": 50}]`.
   Validated on save: exactly three entries, stages `FIRST`/`SECOND`/`FINAL` in
   order, thresholds integers 0–100 and strictly descending. Step 7 consumes
   it. *Assumption — the design doc names the field but not its shape.*
4. **One current year, one current semester,** enforced in the database with
   `UniqueConstraint(condition=Q(is_current=True))`, not by convention.
   Switching the current semester is a service function, not raw field edits.
5. **Four departments, not the doc's "roughly 3".** `LAW 201` and `ACC 102`
   (design doc decision 9) need homes: Computing & Informatics, Education,
   Business Studies, Law. The doc says "roughly", so this is within it.
6. **Staff IDs follow the screenshots, not the README's suggestion.**
   `lecturers.png` shows `LEC-0086`; `settings.png` shows `ADM-0012`. The seed
   uses those exact values. The README's `NU-STAFF-0001` example is updated to
   match.
7. **`StaffUser.department` is nullable.** An administrator belongs to the
   registry, not a teaching department.
8. **The context processor degrades safely.** On a migrated but unseeded
   database there is no `AcademicYear` row. The shell must still render — the
   footer falls back to the policy's institution name and an em-dash, never a
   500. A test covers the empty-database case.
9. **`seed_demo` is idempotent and grows.** `get_or_create` throughout, safe to
   run twice, and it prints a summary of what it created versus found. Steps 3
   and 5 extend the same command rather than adding new ones.

---

## Files likely to change

**New**

```text
apps/academics/__init__.py  apps.py  models.py  admin.py  migrations/0001_initial.py
apps/policy/__init__.py     apps.py  models.py  admin.py  migrations/0001_initial.py
core/services/academic_calendar.py      current year/semester reads, switching
core/management/commands/seed_demo.py   (or apps/academics/management/...)
tests/test_academics_models.py
tests/test_policy.py
tests/test_seed_demo.py
```

**Changed**

```text
config/settings.py              INSTALLED_APPS += academics, policy
apps/accounts/models.py         department FK
apps/accounts/migrations/0002_staffuser_department.py
core/context_processors.py      constants -> database reads
README.md                       seed_demo step, corrected staff IDs
docs/.../design.md §8           if any field shape lands differently
```

---

## Implementation requirements

### `academics` models

- **`Department`** — `name` (unique), `code` (unique, short). `__str__` → name.
- **`Programme`** — `name`, `code` (unique), `department` FK
  (`on_delete=PROTECT`). Unique together (`department`, `name`).
- **`AcademicYear`** — `label` (unique, `2026/27`), `start_date`, `end_date`,
  `is_current`. `CheckConstraint(condition=Q(end_date__gt=F("start_date")))`.
- **`Semester`** — `academic_year` FK (`PROTECT`), `label` (`Semester I`),
  `start_date`, `end_date`, `is_current`. Unique together
  (`academic_year`, `label`), same date check.
- Both `is_current` flags get a partial `UniqueConstraint`.
- `PROTECT` everywhere, never `CASCADE`: AGENTS.md §8 forbids losing history.

### `policy`

- **`SystemPolicy`** — `at_risk_threshold` (default 75),
  `late_after_minutes` (default 10), `warning_stages` (JSON, above),
  `institution_name` (default `Northbridge University`),
  `registry_label` (default `University Registry`). Singleton per decision 2.
- **No `time_format` field** — AGENTS.md §8 and design doc decision 3.
- Validators: threshold 0–100, late window 0–120.

### `core/services/academic_calendar.py`

Typed, HTTP-free, unit tested:

```python
def current_academic_year() -> AcademicYear | None
def current_semester() -> Semester | None
def set_current_semester(semester: Semester) -> None   # clears the old flag atomically
def academic_context() -> AcademicContext   # the dataclass the shell renders
```

Nothing here imports `django.http` (AGENTS.md §6).

### Context processor

Replace the four constants with one `academic_context()` call. Template names
(`institution_name`, `campus_name`, `academic_year_label`, `semester_label`)
stay identical so no template is touched. Labels must still render exactly
`Academic Year 2026/27` and `Semester I · Registrar's Office` on seeded data,
matching `dashboard.png`.

### `seed_demo`

Idempotent. At this step it creates:

- 4 departments; 5 programmes (BSc Computer Science, BSc Information
  Technology, BA Education, BCom Accounting, LLB) — names from `students.png`
- `AcademicYear` 2026/27 current; `Semester I` current
- `SystemPolicy` with defaults
- 7 staff: Amina Mwangi `ADM-0012` ADMIN; Dr. Elias Mwangi `LEC-0086`;
  Wanjiku Njoroge `LEC-0112`; Prof. Peter Achieng `LEC-0034`; a fourth
  lecturer for Law; one FACULTY_COORDINATOR; one TIMETABLE_OFFICER.
  Emails in the screenshots' form (`e.mwangi@northbridge.ac.ke`).
- A development password, printed once to the console, never committed.

Logs through the `logging` module. No `print()` outside the command's own
`self.stdout.write` (AGENTS.md §18).

---

## Security and privacy requirements

- No secret, key or real password in code, migration or seed. The seed's
  development password comes from an env var with a documented default and is
  echoed to the console only.
- Seed data stays in the management command, never in a migration
  (AGENTS.md §8).
- No new secret enters `.env.example` at this step.
- Migrations generated with `makemigrations`, never hand-written.

## Accessibility requirements

No new UI. The existing footer markup is untouched, so its semantics and
contrast are unchanged — the test asserting it renders stays green.

---

## Acceptance criteria

1. `apps.academics` and `apps.policy` are installed; migrations apply to a
   fresh database with no warnings.
2. `StaffUser.department` exists, is nullable, and the accounts migration
   applies cleanly over the existing `0001_initial`.
3. `SystemPolicy.load()` returns the same row every time; a second instance
   cannot be created; `delete()` is refused.
4. A second `is_current=True` academic year or semester is refused by the
   database.
5. `warning_stages` rejects a wrong length, a wrong stage name, a
   non-descending series and an out-of-range threshold.
6. `seed_demo` run twice leaves identical row counts and reports the second run
   as finding, not creating.
7. The sidebar footer and wordmark read from the database; on an unseeded
   database the shell still renders 200.
8. `ruff check`, `ruff format --check` and `pytest` all clean; the existing 193
   tests still pass.
9. No raw hex or px value outside `tokens.css` — `tests/test_tokens.py` stays
   green.

---

## Checks to run

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

Report exact output. Never claim a check passed without running it.

---

## Manual test steps after implementation

```powershell
cd "path\to\Smart Sudent Attendant System"
.\.venv\Scripts\Activate.ps1

python manage.py migrate
python manage.py seed_demo
python manage.py seed_demo      # second run must create nothing
python manage.py runserver
```

1. Sign in at <http://127.0.0.1:8000/> as `amina.mwangi@northbridge.ac.ke`
   with the password the seed printed.
2. On any screen, confirm the sidebar footer reads **Academic Year 2026/27** /
   **Semester I · Registrar's Office**, and the wordmark **NORTHBRIDGE /
   UNIVERSITY REGISTRY** — compare against `dashboard.png`.
3. Open <http://127.0.0.1:8000/admin/>. Confirm Departments (4), Programmes
   (5), Academic years (1), Semesters (1), System policy (1) and Staff users
   (7, with departments set on the lecturers).
4. In admin, try adding a second system policy — it must be refused.
5. In admin, set a second semester `is_current=True` — it must be refused.
6. Watch the `runserver` terminal: seeding and refusals are logged there.
