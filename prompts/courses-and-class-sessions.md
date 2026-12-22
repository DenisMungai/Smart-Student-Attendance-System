# Courses and class sessions — directory, creation, course detail

Build-order step 5 (Brief C). **Execute this before Lecturer management
(step 4)** — see "Sequencing" below. This step delivers the three models the
rest of the application is blocked on.

---

## 1. Goal

Replace the `CoursesView` placeholder with the course screens, faithful to
their screenshots, and deliver `Course`, `ClassSession` and `Enrollment`.

| Screen | Screenshot | Route |
|---|---|---|
| Courses & class sessions | `UI_Design/courses.png` | `/courses/` |
| Create course & class | `UI_Design/courseCreate.png` | `/courses/add/` |
| Course detail | **none** — added surface, AGENTS.md section 9.8 | `/courses/<slug>/` |

Covers Brief C in full: course code, course title, assigned lecturer, class
venue, class date, starting time, ending time, semester, academic year.

This step also unblocks four later ones. `Course` is the FK that lecturer
assignment, the attendance register, analysis and reports all hang off, and
`Enrollment` is the only thing that can produce a roster or an enrolled count.

---

## 2. Sequencing — read this first

The design doc's section 12 build order puts Lecturers at 4 and Courses at 5.
**That order is deliberately swapped**, and this step goes first, because all
three lecturer screens read `Course`:

- the lecturer directory's **Assigned courses** column (`4 courses`),
- the lecturer profile's **Assigned courses** table (code, title, schedule,
  students, status),
- the add-lecturer form's **Assigned courses** multi-select and its chips.

`Course.lecturer` is an FK to `StaffUser`, which already exists and is seeded
with four lecturers, so courses need nothing from the lecturer screens. The
dependency runs one way only.

**Preconditions, all verified before this prompt was written:**

| Needed | State |
|---|---|
| `Department`, `Programme`, `AcademicYear`, `Semester` | Present in `apps/academics/models.py`, migration `0001_initial` |
| `Student` | Present, step 3 complete |
| `StaffUser` with four seeded `role=LECTURER` rows | Present in `seed_demo` (`LEC-0086`, `LEC-0112`, `LEC-0034`, `LEC-0145`) |
| `courses.view` / `courses.manage` in the permission matrix | Present in `core/permissions.py`; **do not add areas** |
| All twelve components | Present in `templates/components/` |

---

## 3. Documents read and screenshots viewed

- `AGENTS.md` — sections 2, 3, 4, 5, 6, 7, 8, 9 (all), 10.1, 10.4, 10.7, 11,
  14, 15, 16, 17, 18, 19, 20.
- `docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md` —
  section 8 (`academics`), decision 3 (24-hour time), decision 6 (permission
  matrix), decision 9 (seed magnitudes), decision 10 (session generation),
  decision 11 (enrolment surface), section 12 (build order).
- `Smart Student Attendance System.md` — section 6.7 (course and class
  management, component tree), section 10 line 709 (time convention),
  sections 4.1/4.3 (tokens), 5.2 (tables), 5.3 (forms), 9 (accessibility).
- **Screenshots viewed:** `UI_Design/courses.png`, `UI_Design/courseCreate.png`.
  Also `UI_Design/students.png` and `UI_Design/studentProfile.png`, because the
  directory and the detail page reuse their table and panel patterns.
- Django 5.1.15 docs via Context7 — `bulk_create(ignore_conflicts=True)`,
  `ForeignKey.limit_choices_to`, `ModelForm.Meta.widgets`.

---

## 4. Existing code inspected

| File | What it already provides |
|---|---|
| `apps/academics/models.py` | `Department`, `Programme`, `AcademicYear`, `Semester`. House rules: `on_delete=PROTECT` everywhere, "current" enforced by a partial unique index, not convention. |
| `apps/academics/management/commands/seed_demo.py` | Idempotent `get_or_create` throughout, a `SeedTally` that separates created from found, `_seed_*` methods per concern. Its docstring already reserves "courses and sessions at step 5". |
| `core/permissions.py` | **`courses.view`** (all four roles, lecturer own-scoped) and **`courses.manage`** (Admin, Timetable officer) already in `MATRIX`. |
| `core/mixins.py` | `RoleRequiredMixin` — `required_area`, `is_own_scoped()`, a 403 that names who may enter. |
| `core/services/student_directory.py` | The directory-service shape to copy: `visible_*`, `apply_filters`, `build_rows`, frozen dataclass rows, a `Standing` chip dataclass. **Its `visible_students(own_scoped=True)` returns `.none()` with a comment naming this step as the fix.** |
| `core/services/academic_calendar.py` | `current_semester()`, `set_current_semester()`. Services never import `django.http`. |
| `apps/students/views.py` | The screen-mixin pattern: `StudentScreenMixin` → directory / export / form / profile / confirm views, `_toolbar_context()` building the toolbar contract in the view. |
| `apps/students/urls.py` | Addressing a record by its human identifier, not a PK. |
| `apps/students/forms.py` | `ModelForm` with a `PLACEHOLDERS` dict transcribed from the screenshot, widget classes assigned in `__init__`, `empty_label` set so no select reads `---------`. |
| `templates/components/*.html` | All twelve. `data_table` takes `table_caption` + head/body templates; `table_toolbar` takes `toolbar_search` + `toolbar_filters` + optional export; `status_chip` keys are `good \| monitor \| warning \| neutral \| blue`. |
| `core/templatetags/format_tags.py` | `academic_date` (`DD Month YYYY`) and `clock` (24-hour). Reuse both; write no new date formatting. |
| `static/css/app.css` | `.panel`, `.data-table`, `.toolbar`, `.chip`, `.notice`, `.alert`, `.detail-grid`, `.form-grid`, `.field`, `.empty-state`, `.confirm`, `.metric-card`, `.table-summary`. |
| `tests/conftest.py` | `staff_factory`, `admin_staff`, `current_period`, `reference_data`, `student_factory`. |

---

## 5. Decisions and assumptions

Two were confirmed with the user before this prompt was written.

1. **`Expected enrollment` is backed by a new field.** Add
   `expected_enrollment = models.PositiveIntegerField(null=True, blank=True)`
   to `Course`. It is the planning figure the form collects and is **never**
   what the directory's `Enrolled` column shows — that column counts real
   `Enrollment` rows. Needs a design doc section 8 update.

2. **This step covers all of Brief C**, including the course detail page with
   its session list, `+ Create class` and `Manage enrolment` panel. Decisions
   10 and 11 land with the models they belong to rather than being deferred.

Assumptions, stated so they can be corrected:

3. **Time is 24-hour, against the screenshot's `08:00 AM`.** UI spec section 10
   states the screenshot set is internally inconsistent — 12-hour in course
   setup, 24-hour in rosters — and that an implementation must choose one.
   Design doc decision 3 and AGENTS.md section 10.7 choose 24-hour. So the time
   inputs are `<input type="time">`, which renders 24-hour, and the schedule
   string reads `Mon · 10:00–12:00` exactly as `courses.png` itself shows it in
   the table. Field position, label and asterisk still match the form
   screenshot exactly.

4. **`Course.department` is derived from the assigned lecturer**, not asked for.
   `courseCreate.png` has no Department field, yet the directory filters by
   department and the model needs one. The lecturer already carries a
   department, so `save()` sets `course.department = course.lecturer.department`.
   A lecturer with no department is refused by the form with the error on the
   lecturer field.

5. **`Class date` is the first class session, and the weekday comes from it.**
   The form collects one date; `Course.weekday` is `class_date.weekday()`, and
   generation lays down one session a week from that date to the semester end
   (decision 10). This is what reconciles the form's single date with the
   directory's `Mon · 10:00–12:00` recurrence string. No holiday calendar is
   modelled — every week in the semester gets a session.

6. **Session state is derived from the clock, not stored and swept.** `status`
   is stored, as design doc section 8 requires, because `CANCELLED` and a
   manual `COMPLETED` have to persist. But `Live now` is **computed** from the
   session window against `timezone.localtime()`, so no cron job or management
   command is needed to keep the directory honest. A stored `LIVE` that nothing
   ever clears would be a lie within the hour.

7. **Status chip colours follow AGENTS.md section 9.5, not the screenshot's
   hues.** `courses.png` renders `Live now` green; section 9.5 assigns blue to
   "Live now / Scheduled". AGENTS.md section 2 gives the markdown authority over
   tokens, so: `Live now` → `chip_key="blue"`, `Upcoming` → `"neutral"`,
   `Completed` → `"good"`, `Cancelled` → `"warning"`. Layout, size and placement
   still match the screenshot exactly. This is the same call the lecturer prompt
   makes, kept consistent on purpose.

8. **`Import timetable` is not built.** It is already on the AGENTS.md section
   9.8 removed-controls list. The toolbar's right-hand slot stays empty — no
   substitute export is invented, because `courses.png` shows no export and
   section 18 forbids unrequested features.

9. **A course is addressed by a `slug`**, auto-derived from the code
   (`CSC 214` → `csc-214`), because the code contains a space and a raw
   `%20` in every course URL is not what the house pattern means by "the
   identifier staff read aloud". `code` stays exactly as the screenshot shows
   it, and is what renders.

10. **`code` is unique across the database**, not per semester. It keeps the
    URL unambiguous and matches how `student_id` and `staff_id` are treated.
    A course unit repeating in a later semester is out of scope for this
    coursework and would need a decision of its own.

11. **The seeded semester window is anchored to today.** `seed_demo` currently
    hardcodes `Semester I` as 7 Sep – 18 Dec 2026, which has already elapsed,
    so every seeded session would read `Completed` and the screenshot's
    `Live now` and `Upcoming` chips would be unreachable on a fresh database.
    Compute the window from `timezone.localdate()` — start on the Monday ten
    weeks back, end on the Friday six weeks ahead — keeping the labels
    `Semester I` and `2026/27` that `tests/test_seed_demo.py` asserts and that
    the shell footer renders. Nothing is faked: the chips become reachable
    because the sessions genuinely are live, upcoming and past.

12. **Header counts** (`68 active course units`, `86` enrolled) are computed
    from the real queryset. Seeded magnitudes will read smaller — an accepted
    deviation per AGENTS.md section 9.8 and decision 9, not a bug to fake.

---

## 6. Files likely to change

**Changed**

- `apps/academics/models.py` — add `Course`, `ClassSession`, `Enrollment`.
- `apps/academics/migrations/0002_course_classsession_enrollment.py` — generated, never hand-written.
- `apps/academics/admin.py` — register the three models.
- `apps/academics/management/commands/seed_demo.py` — six courses, their session series, enrolments, and the anchored semester window (assumption 11).
- `config/urls.py` — point `courses/` at a new academics URL module; drop `core_views.CoursesView`.
- `core/views.py` — delete the `CoursesView` placeholder.
- `core/services/student_directory.py` — **implement lecturer own-scoping.** `visible_students` currently returns `.none()` for a scoped user with a comment naming this step. Change the signature to take the user and filter to students enrolled in that lecturer's courses.
- `apps/students/views.py` — pass the user into `visible_students`.
- `tests/test_student_directory.py` — the scoped case now asserts real rows, not emptiness.
- `docs/superpowers/specs/...-design.md` — section 8 gains `expected_enrollment` and `Course.slug`; section 12 records the build-order swap.

**Added**

- `apps/academics/forms.py` — `CourseForm`, `ClassSessionForm`, `EnrolmentForm`.
- `apps/academics/views.py` — the course screens.
- `apps/academics/urls.py` — the routes below.
- `core/services/course_directory.py` — search, filters, enrolled counts, schedule and state strings.
- `core/services/session_planner.py` — the recurrence generator.
- `templates/courses/directory.html`
- `templates/courses/_directory_head.html`
- `templates/courses/_directory_rows.html`
- `templates/courses/form.html`
- `templates/courses/detail.html`
- `templates/courses/_sessions.html`
- `templates/courses/_enrolment.html`
- `templates/courses/deactivate.html`
- `tests/test_course_models.py`
- `tests/test_session_planner.py`
- `tests/test_course_directory.py`
- `tests/test_course_forms.py`
- `tests/test_course_views.py`

---

## 7. Implementation requirements

### 7.1 Models

All three go in `apps/academics/models.py`, below `Semester`. Deletion is
`PROTECT` throughout, matching the module's existing rule — attendance history
must survive the removal of anything above it.

**`Course`**

```python
code          CharField(max_length=16, unique=True)        # "CSC 214"
slug          SlugField(max_length=24, unique=True)        # "csc-214", set in save()
title         CharField(max_length=160)
lecturer      FK(StaffUser, PROTECT, related_name="courses",
                 limit_choices_to={"role": StaffUser.Role.LECTURER})
department    FK(Department, PROTECT, related_name="courses")   # derived, assumption 4
semester      FK(Semester, PROTECT, related_name="courses")
venue         CharField(max_length=32, choices=VENUE_CHOICES)
weekday       IntegerField(choices=WEEKDAY_CHOICES)        # 0=Mon, matching date.weekday()
start_time    TimeField()
end_time      TimeField()
expected_enrollment  PositiveIntegerField(null=True, blank=True)
is_active     BooleanField(default=True)
```

- `Meta.ordering = ["code"]`.
- `CheckConstraint` — `end_time > start_time`, named `course_ends_after_it_starts`.
- `save()` derives `slug` from `code` and `department` from `lecturer.department`.
- `schedule_display` property → `"Mon · 10:00–12:00"`, built from
  `get_weekday_display()` and `format_tags.clock`. The directory, the course
  detail grid and the lecturer profile all read this one property so the string
  cannot drift between screens.
- `VENUE_CHOICES` and `WEEKDAY_CHOICES` are module constants (AGENTS.md
  section 18), transcribed from the screenshots: `LT 1`, `LT 2`, `LT 3`,
  `Lab 1`, `Lab 2`, `B14`.

**`ClassSession`**

```python
course        FK(Course, PROTECT, related_name="sessions")
session_date  DateField()
start_time    TimeField()
end_time      TimeField()
venue         CharField(max_length=32)      # defaults from the course
status        CharField(choices=Status)     # SCHEDULED | LIVE | COMPLETED | CANCELLED
```

- `Meta.ordering = ["session_date", "start_time"]`.
- `UniqueConstraint(fields=["course", "session_date"])`, named
  `one_session_per_course_per_day`. This is what makes regeneration idempotent
  — see 7.2.
- `CheckConstraint` — `end_time > start_time`.

**`Enrollment`**

```python
student      FK(Student, PROTECT, related_name="enrollments")
course       FK(Course, PROTECT, related_name="enrollments")
enrolled_on  DateField(default=timezone.localdate)
```

- `UniqueConstraint(fields=["student", "course"])`, named
  `one_enrollment_per_student_per_course`.

### 7.2 Session generation — `core/services/session_planner.py`

```python
def generate_sessions(course: Course, *, starting: date | None = None) -> int:
```

Lays down one `ClassSession` a week on `course.weekday`, from `starting` (or
the course's first session date) through `course.semester.end_date`, and
returns how many rows it created.

- Build the list in memory, then one `bulk_create(..., ignore_conflicts=True)`.
  The unique constraint on `(course, session_date)` makes a second run a no-op,
  which is exactly what `+ Create class` needs to *extend* a series rather than
  duplicate it. Confirmed against the Django 5.1 docs.
- Never walks the calendar in a loop of `get_or_create` — that is a query per
  week per course.
- Pure: takes a model instance and a date, touches no request, returns an int.
  Unit tested without HTTP (AGENTS.md section 6).

A second function states the chip, so the rule lives in one place:

```python
def session_state(session: ClassSession, now: datetime) -> SessionState:
```

Returns a frozen dataclass of `(key, label)` per assumption 6: `CANCELLED`
wins outright; otherwise inside the window → `("blue", "Live now")`; wholly
past → `("good", "Completed")`; otherwise → `("neutral", "Upcoming")`.
`now` is injected so the test does not sleep.

### 7.3 Routes — `apps/academics/urls.py`

```
/courses/                        courses               directory
/courses/add/                    course_add            create
/courses/<slug>/                 course_detail         detail
/courses/<slug>/edit/            course_edit           update
/courses/<slug>/sessions/add/    course_session_add    + Create class, POST
/courses/<slug>/enrolment/       course_enrolment      add/remove, POST
/courses/<slug>/deactivate/      course_deactivate     confirm + POST
```

`courses` keeps the name the sidebar already links to, so navigation needs no
change when the placeholder goes.

### 7.4 Views — `apps/academics/views.py`

One `CourseScreenMixin(RoleRequiredMixin)` holding `nav_key = "courses"`, the
breadcrumb, the scoped queryset and a `can_manage` flag from
`permissions.can_access(user, "courses.manage")`.

- Directory, detail → `required_area = "courses.view"`
- Add, edit, sessions, enrolment, deactivate → `required_area = "courses.manage"`

A **lecturer** reaches the directory and detail scoped to their own courses
(`Course.objects.filter(lecturer=user)`), read-only. A **faculty coordinator**
sees all courses, read-only. A **timetable officer** and an **administrator**
get the management actions. Scoping is applied in the queryset, never in the
template.

Keep every view under ~40 lines (AGENTS.md section 6). Counting, filtering and
string building belong in `core/services/course_directory.py`.

**No N+1.** The directory renders lecturer, department and enrolled count for
every row:

- `select_related("lecturer", "department", "semester__academic_year")`,
- `annotate(enrolled=Count("enrollments", distinct=True))`,
- a filtered `Prefetch` for the sessions the status column needs.

An N+1 on a directory table is a defect (AGENTS.md section 18) and is asserted
with `django_assert_num_queries`.

### 7.5 Forms — `apps/academics/forms.py`

`CourseForm(forms.ModelForm)` over `Course`, in the screenshot's field order,
plus a non-model `class_date`.

- `class_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))`
  — the first session (assumption 5). On save it sets `weekday`, then calls
  `session_planner.generate_sessions`.
- `start_time` / `end_time` use `forms.TimeInput(attrs={"type": "time"})`,
  which renders 24-hour (assumption 3).
- `lecturer` is a select over `role=LECTURER` only, via `limit_choices_to`,
  with `empty_label="Select a lecturer"`.
- `academic_year` is a non-model select shown because the screenshot shows it.
  `clean()` refuses a semester that does not belong to the chosen year, with
  the error on the semester field.
- `clean_class_date` refuses a date outside the chosen semester, naming the
  semester's dates in the message.
- `expected_enrollment` is **not** required — no asterisk in the screenshot.
- `PLACEHOLDERS` transcribed verbatim from `courseCreate.png`:
  `CSC 101`, `Introduction to Computer Science`, `92 students`.
- Widget classes assigned in `__init__` exactly as `StudentForm` does:
  `field__select` for selects, `field__input` otherwise.

`ClassSessionForm` — one date for `+ Create class` on the detail page; extends
the series from that date.

`EnrolmentForm` — a `ModelMultipleChoiceField` of active students not already
enrolled, for the Manage enrolment panel.

### 7.6 Screens

**Directory** (`courses.png`) — `page_header` (eyebrow `ACADEMIC TIMETABLE`,
title `Courses & class sessions`, supporting
`Semester I · 2026/27 · N active course units`, action `+ Create class` for
`courses.manage` holders only). One `panel` holding `table_toolbar` (search
`Find course or title`; two filters, `Semester I · 2026/27` and
`All departments`; **no export, no import** — assumption 8) above `data_table`
with seven columns:

| Column | Content |
|---|---|
| Course | `CSC 214`, weight 600 |
| Title | `Data Structures` |
| Lecturer | `Dr. Elias Mwangi` — title + full name |
| Venue | `LT 3` |
| Schedule | `Mon · 10:00–12:00` from `schedule_display` |
| Enrolled | `86`, the annotated count, right-aligned `data-table__num` |
| Status | `status_chip` from `session_state` of the next session |

Empty result → `empty_state` naming the filters and offering a reset.

**Create / edit** (`courseCreate.png`) — `page_header` with a header submit
wired by `form="course-form"`, exactly as `students/register.html` does. One
`panel` containing a two-column `form-grid` in screenshot order:

```
Course code *        Course title *
Assigned lecturer *  Class venue *
Class date *         Semester *
Starting time *      Ending time *
Academic year *      Expected enrollment
```

Then the gold `.notice`, transcribed verbatim: *"The class session will appear
in the attendance register on its scheduled date. You can add additional
sessions after creating the course."* Then `form_footer` with `Reset` /
`Create course` (`Save changes` when editing).

**Course detail** — no screenshot exists; decision 11 requires it introduce no
new visual language, so it is built from `page_header`, `panel`, `detail-grid`,
`metric_card` and `data_table` only.

- Header: eyebrow `ACADEMIC TIMETABLE`, title `CSC 214 · Data Structures`,
  supporting `Dr. Elias Mwangi · LT 3 · Mon · 10:00–12:00`, action
  `Edit course` for `courses.manage`.
- A `detail-grid` of six `metric_card`s: `COURSE CODE`, `TITLE`, `LECTURER`,
  `VENUE`, `SCHEDULE`, `SEMESTER`.
- Panel `Class sessions`, action `+ Create class` (manage only), over a
  `data_table`: `Date | Time | Venue | Status`. Dates render `DD Month YYYY`
  via `academic_date`, times 24-hour via `clock`.
- Panel `Manage enrolment`, action count chip `N enrolled`, over a `data_table`
  of enrolled students (`person_cell`, student ID, programme) with a Remove
  action per row and an add control above, both manage-only.
- `Deactivate course` for administrators, via `confirm_dialog.html`, setting
  `is_active=False`. It never deletes sessions or enrolments.

---

## 8. Visual specification

Measured against the two screenshots at 1440 px. Never write a raw hex or raw
px value outside `tokens.css` (AGENTS.md section 9.1).

**Shell** — sidebar 250 px `--navy-900` with `Courses & classes` as the active
full-width white inset row; top bar 72 px; breadcrumb
`Registry / Courses & classes`, `Registry / Create class`,
`Registry / Course detail`, current section bold. Page body `--canvas-100`,
31 px horizontal padding.

**Typography** — eyebrow 10–11 px, 600, uppercase, letterspaced,
`--oxblood-600`. Page title Libre Baskerville 28 px, `--ink-900`. Supporting
sentence 12–13 px, `--muted-600`. Table headers 11 px, 600, `--muted-600`.
Table body 12–13 px; the course code is 600, the title regular. Chips 10 px,
600. Buttons 12 px, 600 (700 primary). Serif appears **only** on page titles
and card headings — never on tables, controls or metadata.

**Surfaces** — panels: 1 px `--line-200` border, 6–7 px radius, `--paper-0`,
no shadow. Table rows separated by 1 px `--line-200`; no zebra striping.
Control height 39–43 px. Button radius 5 px.

**Colour** — `Live now` → blue; `Upcoming` → neutral; `Completed` → green;
`Cancelled` → oxblood (assumption 7). The `N enrolled` count chip is blue. The
form's notice is the gold `.notice` on a pale gold ground with a
`--gold-500` left rule.

**Spacing** — the 4 px scale only. 24 px between stacked panels, 16–20 px panel
padding, 12 px between form rows, 8 px between a label and its control. The
form's two columns are a 2-up grid with a 24 px gutter.

**Responsive** (AGENTS.md section 9.7)

- ≥1200 px: two-column form, all seven table columns, right-aligned title action.
- 768–1199 px: sidebar 220 px, 20 px page padding; the detail grid becomes 2×3.
- <768 px: sidebar becomes a drawer, form one column, the directory table
  becomes stacked record cards with the status chip always visible.

**Pixel fidelity** — at 1440 px each screen must match its screenshot in column
order, control placement, chip position and header layout. The only sanctioned
differences are the absent `Import timetable` button, 24-hour time inputs, the
chip hues in assumption 7, and seeded magnitudes.

---

## 9. Security and privacy requirements

- Enforce in two layers: `RoleRequiredMixin` on every view, and the queryset
  for what is visible. Hiding a nav link is never protection (AGENTS.md
  section 11).
- The sidebar renders identically for every role; a barred screen is a 403 with
  an explanation.
- A lecturer's queryset is narrowed to `lecturer=request.user`. A lecturer who
  types another course's URL gets a 404 from the scoped queryset, not a leak.
- Only `courses.manage` (administrator, timetable officer) may create, edit,
  add sessions, change enrolment or deactivate. A faculty coordinator or a
  lecturer reaching those URLs directly gets a 403.
- CSRF on every POST — create, edit, sessions, enrolment, deactivate. Never
  `@csrf_exempt`.
- ORM only; no string-built SQL. The search filter uses `Q` objects, never
  interpolation.
- Deactivating a course sets `is_active=False` and never deletes a
  `ClassSession` or an `Enrollment` (AGENTS.md section 8).
- No new secret, and nothing added to `.env`.

---

## 10. Accessibility requirements

- One `h1` per screen, from `page_header`. Panel headings are `h2`.
- Table headers carry `scope`; each table has a `visually-hidden` caption
  naming what it lists.
- Session status is never colour alone — every chip carries its text label.
- Visible focus states on every link, button, field, select and table action.
- Form: asterisks on required fields, errors rendered **below** the field in
  direct language, first invalid field focused after submit (`focus_first_error`),
  server errors in a compact alert at the top of the panel.
- The date and time inputs carry explicit labels; `type="date"` and
  `type="time"` keep them keyboard- and screen-reader-operable natively.
- Remove-from-enrolment controls have an accessible name naming the student
  (`Remove Amina Mwangi from CSC 214`), never a bare "Remove".
- Success confirmations name the record and the action — "CSC 214 Data
  Structures was created with 14 class sessions." — and do not auto-dismiss
  before they can be read.
- WCAG 2.2 AA contrast throughout.

---

## 11. Acceptance criteria

1. Both screenshot screens exist, are routable, and match their screenshots at
   1440 px, with only the deviations named in section 8. The course detail page
   exists and uses no component that is not already in `templates/components/`.
2. `Courses & classes` is the active sidebar item on all three; the placeholder
   `CoursesView` is gone from `core/views.py`.
3. The directory lists seeded courses with correct lecturer, venue, schedule
   string and enrolled count; is searchable by code and title; and filterable by
   semester and department. The controls compose.
4. Creating a course generates one `ClassSession` per week from the class date
   to the semester end, and the success banner names how many.
5. `+ Create class` on the course detail extends the series without duplicating
   a single existing session — assert that running it twice changes nothing.
6. The `Status` column shows `Live now` for a session happening now, `Upcoming`
   for a future one and `Completed` for a past one, driven by the clock, not by
   a stored flag.
7. Adding and removing enrolment changes the directory's `Enrolled` count and
   leaves `AttendanceRecord` untouched once step 6 exists.
8. Deactivating a course sets `is_active=False` and leaves every
   `ClassSession` and `Enrollment` intact.
9. **Lecturer own-scoping works end to end:** a lecturer sees only their own
   courses, and `core/services/student_directory.visible_students` now returns
   the students enrolled in those courses instead of `.none()`. The existing
   test asserting emptiness is updated to assert the real rows.
10. **Permission matrix, every cell tested:** administrator and timetable
    officer reach all seven routes; faculty coordinator reaches directory and
    detail but gets 403 on add, edit, sessions, enrolment and deactivate;
    lecturer reaches directory and detail scoped to their own courses and 403
    on the five management routes.
11. Duplicate `code` is refused with the error below the field. An `end_time`
    at or before `start_time` is refused. A class date outside the chosen
    semester is refused, naming the semester's dates.
12. No N+1: the directory issues a bounded number of queries regardless of
    course count — assert it with `django_assert_num_queries`.
13. `python manage.py makemigrations --check --dry-run` reports no changes.
14. `seed_demo` is still idempotent — a second run creates nothing and the
    summary says so.
15. Design doc section 8 lists `expected_enrollment` and `Course.slug`;
    section 12 records the build-order swap.

---

## 12. Checks to run

From the project root with `.venv` active, reporting exact output:

```
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

All five must pass. Never claim a check passed without running it.

---

## 13. Manual test steps

```
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Watch the `runserver` terminal — the 403 refusals and the creation lines are
logged there.

Sign in with the seeded **administrator** (`seed_demo` prints the credentials):

1. `/courses/` — matches `UI_Design/courses.png`. Confirm the seven columns,
   the schedule strings in 24-hour time, the enrolled counts, and that the
   status column shows a mix of `Live now`, `Upcoming` and `Completed`.
2. Type `data` in the search box, then pick a department. Both narrow, and both
   stay applied. Clear them with the empty state's reset.
3. `+ Create class` — matches `UI_Design/courseCreate.png`. Submit it empty:
   errors render below each required field and focus lands on the first.
4. Fill it in with a class date inside the semester and an end time **before**
   the start time. Confirm it is refused with the error below the field.
5. Correct it and submit. The success banner names the course and the number of
   sessions generated; the new row is in the directory.
6. Open that course. Confirm the six detail cells, and that the session list
   shows one row per week with `DD Month YYYY` dates and 24-hour times.
7. `+ Create class` on the detail page, with the same date as an existing
   session. Confirm nothing is duplicated and the page says so.
8. Add two students through `Manage enrolment`, then remove one. The directory's
   `Enrolled` count follows both changes.
9. `Deactivate course` — the dialog names the course and says sessions and
   enrolments are kept. Confirm, then check the session list is unchanged.
10. Resize to 1199 px and to 767 px. Confirm the responsive rules in section 8.

Then sign out and sign in as the seeded **timetable officer**
(`j.barasa@northbridge.ac.ke`):

11. `/courses/` loads with `+ Create class` present; creating a course works.

Then as the seeded **faculty coordinator** (`s.kamau@northbridge.ac.ke`):

12. `/courses/` loads, with no `+ Create class` and no `Edit course`.
13. Visit `/courses/add/` directly — a 403 page naming who may reach it. The
    sidebar is unchanged.

Then as a seeded **lecturer** (`e.mwangi@northbridge.ac.ke`):

14. `/courses/` lists only CSC 214 and BIT 220 — the two assigned to Dr. Elias
    Mwangi — and no management actions.
15. Open `/students/`. It now lists the students enrolled in those two courses
    rather than an empty directory, which is the step-5 obligation
    `core/services/student_directory.py` records in its own docstring.
