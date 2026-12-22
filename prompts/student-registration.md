# Students: directory, registration and profile

Build-order step 3 of 10 (design doc §12). Brief A. The first step with real
screens.

---

## Goal

Deliver the three student screens against their screenshots: the directory
(`students.png`), the registration form (`register.png`) and the profile
(`studentProfile.png`). Add the `Student` model, the reusable table and chip
components the next four steps depend on, and extend `seed_demo` with ~60
students.

This step builds the **first data table and the first real form** in the
project. Both become components that lecturers, courses, attendance and
reports all reuse, so getting their markup right matters more than this screen
alone.

---

## Documents read and screenshots viewed

- `AGENTS.md` §§6, 8, 9.1–9.7, 9.8, 11, 14, 15, 16, 17, 18
- Design doc §8 (`students`), §9 decisions 6, 7, 9, §12 build order,
  Appendix A brief A
- UI spec §6.3 (students directory), §6.4 (student registration),
  §6.5 (student profile)
- Screenshots: **`students.png`**, **`register.png`**, **`studentProfile.png`**

## Existing code inspected

| File | Why it matters |
|---|---|
| `core/views.py` | `StudentsView` placeholder is replaced by this step; the rest stay |
| `core/permissions.py` | `students.directory` (own-scoped for lecturers) and `students.manage` already exist — no matrix change |
| `core/mixins.py` | `RoleRequiredMixin` is the only place a role is checked |
| `templates/components/` | `page_header`, `panel`, `form_field`, `form_footer`, `empty_state` exist and are reused as-is |
| `apps/academics/models.py` | `Department` and `Programme` are the FKs the form selects |
| `apps/academics/.../seed_demo.py` | Extended here, not replaced |
| `config/settings.py` | `MEDIA_URL` / `MEDIA_ROOT` already set; media is not yet served in DEBUG |

## Environment

`Pillow` is pinned in `requirements.txt` but **not installed** — only the
step-1 block is. This step begins with:

```powershell
pip install "Pillow~=12.1.0"
```

---

## Decisions and assumptions

1. **Lecturers see no students until step 5.** The matrix scopes a lecturer to
   "courses the user is assigned to", and `Course` and `Enrollment` do not
   exist until step 5. Rather than defaulting an unimplemented scope to *show
   everything*, the lecturer's queryset is empty and the directory shows an
   empty state saying enrolment data arrives at step 5. Secure default; a test
   pins it. **Flag this — it is reversible if you would rather lecturers saw
   the full directory in the interim.**
2. **The attendance column shows an em-dash, not a number.** `AttendanceRecord`
   arrives at step 6. The rate formula divides by `total_sessions − excused`,
   which is zero now, so `attendance_rate()` returns `None` and the cell
   renders `—` with a neutral "Not yet recorded" standing chip. No invented
   percentages (design doc decision 9: the anti-goal is a fake database).
3. **The rate function is written now, in its final home.** `core/services/
   attendance_stats.py` gets `attendance_rate()` returning `float | None`,
   implementing `(present + late) / (total − excused)` exactly once
   (AGENTS.md §10.2). Step 6 feeds it real rows; it is unit tested now against
   hand-built counts, including the excused edge case and the empty case.
4. **`Import CSV` is removed; `Export` stays.** AGENTS.md §9.8 lists Import as
   a sanctioned removal. Export has a real implementation path (CSV of the
   filtered queryset) and is built.
5. **The row menu ships with the actions that exist.** View profile and Edit
   record work now. Issue warning is step 7 and Archive is in this step
   (decision 7: archive sets status, never deletes). "Issue warning" is omitted
   until step 7 rather than rendered dead (§9.8's principle).
6. **The profile's three tabs are all routable now.** Profile details is built.
   Attendance record and Face consent render the existing empty state naming
   step 6 and step 9. Hiding them would change the screenshot's layout.
7. **Photographs are re-encoded, never stored as uploaded.** Pillow opens,
   verifies, strips EXIF, resizes to a 512 px square and saves JPEG
   (AGENTS.md §17). Max 5 MB, JPG/PNG only, as `register.png` states.
   **Uploading a photograph is not face consent** — no `FaceConsent` row is
   created or implied (AGENTS.md §14).
8. **Student ID format follows the screenshots.** `students.png` shows
   `STU-2023-0148` and `register.png`'s placeholder shows `STU2025001`. The
   model does not enforce a mask — uniqueness only — but the seed uses the
   hyphenated form the directory displays.
9. **Pagination at 25 with search.** The register's 50 (AGENTS.md §10.5) is a
   roster rule, not a directory rule; `students.png`'s footer shows a page
   count, not a size. 25 keeps the first page close to the screenshot's
   density.

---

## Files likely to change

**New**

```text
apps/students/__init__.py  apps.py  models.py  admin.py  forms.py  views.py  urls.py
apps/students/migrations/0001_initial.py
core/services/student_directory.py        filtering, search, standing
core/services/attendance_stats.py         the one rate function (AGENTS.md 10.2)
core/services/images.py                   validate and re-encode a photograph
core/templatetags/ui_tags.py              status chip, initials, meter row
templates/components/data_table.html
templates/components/table_toolbar.html
templates/components/status_chip.html
templates/components/person_cell.html
templates/components/metric_card.html
templates/components/meter_row.html
templates/components/confirm_dialog.html
templates/students/directory.html  register.html  profile.html
templates/students/_detail_grid.html  _semester_summary.html
tests/test_students_models.py  test_student_directory.py
tests/test_student_forms.py  test_student_views.py
tests/test_attendance_stats.py  test_images.py
```

**Changed**

```text
config/settings.py        media served in DEBUG
config/urls.py            students URLs replace the placeholder; media in DEBUG
core/views.py             StudentsView placeholder removed
apps/academics/management/commands/seed_demo.py    ~60 students
static/css/app.css        table, toolbar, chip, tabs, profile card, meters
README.md                 build status, layout
```

---

## Implementation requirements

### Model — `apps/students/models.py`

`Student` exactly as design doc §8: `student_id` (unique), `registration_number`
(unique), `full_name`, `programme` FK, `department` FK, `year_of_study`,
`phone`, `email`, `photograph`, `status` (`ACTIVE` | `ARCHIVED`), `created_at`.
FKs `PROTECT`. `initials` property reusing the `StaffUser.initials` logic —
extract it to one helper rather than copying it.

### Directory — `templates/students/directory.html`

Against `students.png`:

- Eyebrow `REGISTRY`, serif title `Students`, supporting line counting **active**
  records, primary action `+ Register student` (admin only).
- Toolbar: search (name, ID or programme), department filter, year filter,
  `Export` right-aligned.
- Columns: Student (person cell: initials avatar + name), Student ID,
  Programme, Year, Attendance, Status, row menu.
- Status chips carry a **readable label**, never colour alone (AGENTS.md §16):
  Good standing / Monitor / Warning issued / Not yet recorded.
- Pagination summary in the screenshot's wording.
- Empty state when filters match nothing, with a reset action (§15).

### Registration — `templates/students/register.html`

Against `register.png`: instruction banner, then the two-column grid in the
UI spec §6.4 order — Student ID, Year of study, Registration number,
Telephone, Full name, Email address, Programme, Department, then the
photograph control (circular preview, `Upload photo`, `JPG or PNG · maximum
5 MB`). Footer: `Cancel` + `Register student`.

Django `ModelForm`, never hand-built fields (AGENTS.md §14). Asterisks on
required fields, errors **below** the field, first invalid field focused after
submission, server errors in a compact alert at the top of the panel.

### Profile — `templates/students/profile.html`

Against `studentProfile.png`: eyebrow `STUDENT RECORD`, title = full name,
supporting `STU-2023-0148 · active student record`, action `Edit profile`.
Left column: navy summary card (avatar, name, ID, programme · year, status
chip) then a Quick actions panel. Right column: tab strip, a six-cell detail
grid, then the Current semester summary panel with meter rows.

Until step 6 the summary panel shows the empty state, not zeroed meters.

### Services

- `attendance_stats.attendance_rate(present, late, excused, total) -> float | None`
  — the only rate implementation in the project. Returns `None` when the
  denominator is zero.
- `student_directory` — search, filters, ordering, and the standing label
  derived from the rate and `SystemPolicy.at_risk_threshold`. **Never a bare
  75** (AGENTS.md §10.4).
- `images.process_photograph(uploaded) -> ContentFile` — type and size check,
  re-encode, EXIF stripped.

Services take values and querysets, never `request` (AGENTS.md §6). Views stay
under ~40 lines; querysets use `select_related("programme", "department")` —
an N+1 on this table is a defect (§18).

### Seed

~60 students spread across the 5 programmes and 4 year groups, deterministic
(seeded `random.Random`), idempotent, with the four named records from
`students.png` exact: Joyce Muthoni `STU-2023-0148`, Daniel Kiptoo
`STU-2024-0286`, Anne Njeri `STU-2022-0031`, Owen Maina `STU-2025-0452`.
No photograph files are seeded — `media/` is git-ignored.

---

## Security and privacy requirements

- Uploads validated for type and size and re-encoded with Pillow before
  storage (AGENTS.md §17). A renamed `.exe` must be refused.
- `media/` stays git-ignored; no student photograph is ever committed.
- CSRF on every POST; no `@csrf_exempt`.
- ORM only — no SQL string building.
- Archive sets `status=ARCHIVED` and retains the record (decision 7). Nothing
  in this step deletes a student.
- `students.manage` gates register, edit and archive; `students.directory`
  gates the list and profile. Enforced by the mixin and the queryset, never in
  a template.
- Media is served by Django **only when `DEBUG`**.

## Accessibility requirements

- One `h1` per page.
- Table headers associated with cells via `scope`.
- Status conveyed by label as well as colour.
- Visible focus on every link, button, field and row menu.
- Row menu and tabs operable by keyboard.
- The photograph control has an accessible name; the preview is decorative.
- Archive confirmation names the student and the consequence, confirm action
  oxblood (§15).

---

## Acceptance criteria

1. The three screens render at 1440 px matching their screenshots — sidebar
   250 px, top bar 72 px, serif titles, tokens only.
2. Registering a student from `register.png`'s exact field set creates the
   record and lands on its profile with a confirmation naming it.
3. Validation: duplicate student ID, duplicate registration number, bad email,
   a 6 MB file and a non-image file each produce a field error below the
   field, not a 500.
4. An uploaded photograph is stored re-encoded, not byte-identical to the
   upload.
5. Search and both filters narrow the table; no match shows the empty state
   with a reset.
6. Archiving confirms first, sets `ARCHIVED`, keeps the row in the database,
   and removes it from the active count.
7. Permission matrix: admin reaches everything; faculty coordinator reads the
   directory and profile but gets 403 on register, edit and archive;
   timetable officer gets 403 on all three screens; lecturer reaches the
   directory and sees an empty, step-5 scoped list.
8. The attendance column shows `—` and "Not yet recorded" everywhere — no
   fabricated percentage.
9. `attendance_rate` is unit tested, including excused absences and the
   zero-denominator case.
10. `seed_demo` still idempotent, now with ~60 students including the four
    named ones.
11. `ruff check`, `ruff format --check`, `manage.py check`,
    `makemigrations --check` and `pytest` all clean; the 247 existing tests
    still pass.

---

## Checks to run

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

Report exact output.

---

## Manual test steps after implementation

```powershell
.\.venv\Scripts\Activate.ps1
pip install "Pillow~=12.1.0"
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

1. Sign in as `amina.mwangi@northbridge.ac.ke`.
2. **Directory** — <http://127.0.0.1:8000/students/>. Compare against
   `students.png`. Confirm ~60 rows, Joyce Muthoni first page, `—` in
   Attendance, no `Import CSV` button.
3. Search `Joyce`, filter by Computing & Informatics, filter Year 3. Clear
   them; try a search matching nothing and use the reset action.
4. **Registration** — `+ Register student`, compare against `register.png`.
   Submit empty: every required field errors below itself and the first gets
   focus. Submit with Joyce's student ID: a duplicate error. Upload a `.txt`
   renamed `.jpg`: refused. Register a valid student and land on the profile.
5. **Profile** — <http://127.0.0.1:8000/students/STU-2023-0148/>. Compare
   against `studentProfile.png`. Open the Attendance record and Face consent
   tabs; both name their build step.
6. Archive a student from the row menu: the dialog names them, and afterwards
   the active count drops while the record remains in the Django admin.
7. Sign out, sign in as `s.kamau@northbridge.ac.ke` (faculty coordinator):
   the directory opens, `+ Register student` is refused with an explained 403.
8. Sign in as `j.barasa@northbridge.ac.ke` (timetable officer): the Students
   link 403s with an explanation.
9. Sign in as `e.mwangi@northbridge.ac.ke` (lecturer): the directory opens
   empty, explaining that enrolment arrives at step 5.
10. Watch the `runserver` terminal — access refusals and archive actions log
    there.
