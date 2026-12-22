# Attendance register — live roster, audit trail, and the surfaces it unblocks

Build-order step 6 (Brief D). Steps 1–5 have landed; `AttendanceRecord` does
not exist yet, and three places in the application are visibly waiting for it.

---

## 1. Goal

Build the attendance register, faithful to its screenshot, and fill in the two
surfaces earlier steps deferred to this one.

| Screen | Screenshot | Route |
|---|---|---|
| Attendance register | `UI_Design/attendance.png` | `/attendance/` |
| Register save | — | `/attendance/<session_id>/save/` (POST) |
| Audit history | — (no screenshot) | `/attendance/audit/<staff_id>/` |

Also repaired, because both were deferred here in writing:

- `templates/students/profile.html` `?tab=attendance` — currently an empty
  state reading "Attendance records arrive with the live register at
  build-order step 6". It becomes the student's real session-by-session record.
- `templates/lecturers/profile.html` — `View audit history` was omitted with
  the note "it gets built with the attendance register". It returns as a real
  `Account actions` control.
- `core/services/student_directory.attendance_summary` — currently returns
  `{"present": 0, "late": 0, "excused": 0, "total": 0}` with a docstring saying
  step 6 feeds it. It starts counting real rows, which lights up every
  percentage already wired to `attendance_stats`.

Covers Brief D in full: class session selection, student roster, marking
attendance, arrival and departure times, status vocabulary, and the audit
trail of who changed what.

---

## 2. Documents read and screenshots viewed

- `AGENTS.md` — sections 2, 3, 5, 6, 7, 8, 9 (all), **10 (all — this is the
  section this step exists to satisfy)**, 11, 14, 15, 16, 17, 18, 19, 20.
- `docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`
  — section 8 (`attendance`, `policy`), decision 1 (rate formula), decision 2
  (derived late), decision 3 (24-hour), decision 6 (permission matrix),
  decision 9 (seed magnitudes), **decision 12 (register row behaviour — the
  controlling decision for this screen)**, decision 15 (removed controls),
  section 12 (build order), section 13 (acceptance).
- `Smart Student Attendance System.md` — section 6.8 (attendance register, with
  its component tree), 5.2 (tables), 8 (interaction and state rules), 9
  (accessibility), 10 (status vocabulary and formatting).
- **Screenshots viewed:** `UI_Design/attendance.png`. Also
  `UI_Design/studentProfile.png` and `UI_Design/lecturerProfile.png`, because
  this step changes a tab on one and a panel on the other.
- Django 5.1.15 docs via Context7 — `modelformset_factory` /
  `formset_factory`, `queryset`, `extra`, `edit_only`, and the management-form
  contract.

---

## 3. Existing code inspected

| File | What it already provides |
|---|---|
| `core/services/attendance_stats.py` | `attendance_rate` / `attendance_percentage`. **The formula already exists and is already tested.** This step feeds it; it does not reimplement it. |
| `apps/policy/models.py` | `SystemPolicy.load()`, `late_after_minutes`, `at_risk_threshold`, `warning_stages`. The late window is read from here, never hard-coded. |
| `apps/academics/models.py` | `ClassSession` (unique per course+date, `status`, `time_display`), `Course` (`schedule_display`, `lecturer_display`), `Enrollment` (the only origin of a roster). |
| `core/services/session_planner.py` | `session_window(session)` → aware start/end; `session_state(session, now)` → the chip. Both reused unchanged. |
| `core/services/course_directory.py` | `representative_session` and the two-prefetch shape for bounded session queries. |
| `core/permissions.py` | **`attendance.register`** already in `MATRIX`: Admin, Faculty coordinator, Lecturer, with Lecturer own-scoped. Do not add areas. |
| `core/mixins.py` | `RoleRequiredMixin`, `is_own_scoped()`. |
| `apps/accounts/lecturer_views.py` | The screen-mixin pattern this step copies for its own views. |
| `core/services/lecturer_directory.py` | The directory-service pattern: frozen dataclass rows, `build_rows`, bounded querysets. |
| `templates/components/*.html` | All twelve. `data_table.html` takes head/body templates; `status_chip.html` keys `good \| monitor \| warning \| neutral \| blue`; `confirm_dialog.html`; `empty_state.html`. |
| `static/css/app.css` | `.panel`, `.panel__header`, `.data-table` (header already tinted `--canvas-100`, matching the screenshot), `.chip`, `.notice`, `.row-menu` (the `<details>` dropdown precedent), `.profile` (the two-column grid precedent), `.table-summary`. |
| `static/js/shell.js` | The progressive-enhancement precedent: `[data-toolbar]`, `[data-course-chips]`. Every control works without it. |
| `templates/students/profile.html` | The `?tab=` routing and `TAB_PENDING` stub this step replaces. |

---

## 4. UI consistency checklist

Register against **workspace screen** (a new kind: two panels side by side, one
of them an editable table) — from `templates/courses/detail.html` for
multi-panel composition and `templates/students/directory.html` for the table,
10 members of 11 candidates in `templates/`, read 2026-12-22.

- [ ] page holder — `base/shell.html` extended, never copied; `nav_key="attendance"` — 10 of 10
- [ ] page header — `components/page_header.html`; the `Save register` action is the roster form's own submit, so the header block is hand-written with `form="register-form"` — 2 of 2 form screens (students/register, courses/form, lecturers/form)
- [ ] both panels — `.panel` + `.panel__header` + `.panel__title`, count chip on the right — 3 of 3 (courses/_sessions, courses/_enrolment, lecturers/_assigned_courses)
- [ ] roster table — `components/data_table.html` with the screen's own head/body templates; every `th` carries `scope`; `visually-hidden` caption — the shared piece, 3 of 3 table screens
- [ ] status chip — `components/status_chip.html`, key from a service dataclass, never a literal — the shared piece, 7 of 7 chip sites
- [ ] bulk control — the `<details>`/`<summary>` dropdown `.row-menu` already uses, so it works with no JavaScript — the shared piece, against inventing a new menu
- [ ] empty / no-sessions states — `components/empty_state.html`, a distinct body per cause — the shared piece, 6 of 6
- [ ] confirmation before a bulk change — `components/confirm_dialog.html` — the shared piece, 2 of 2
- [ ] success banner — `messages.success` naming record and action, as every write screen does — 8 of 8 write paths
- [ ] colour, spacing, type through `tokens.css` only; no literal anywhere else — AGENTS.md section 9.1, as asked
- [ ] not copied from the reference pages: their literals, the row-actions menu (the register has none), and pagination wording — the roster paginates at **50**, not the directories' 25

**Positions with no instance yet.** Each is new visual language, so each stays
inside existing tokens and components (design doc decision 11):

1. `.register` two-column grid, ~434 px / ~672 px. `.profile`'s 240/1fr ratio is wrong for this screen.
2. `.session-card` — bordered card, selected state an oxblood inset edge (UI spec 6.8 names it).
3. `.roster-check` — the green checkbox in column one.
4. Status chip rendered as a `<button>` opening the four-status menu.
5. Inline `<input type="time">` cells for arrival and departure.

---

## 5. Decisions and assumptions

Stated so they can be corrected before anything is written.

1. **Scope covers the two deferred surfaces** (confirmed with the user). The
   student profile's Attendance tab and the lecturer profile's
   `View audit history` both land in this step.

2. **The roster is a plain `formset_factory`, not a model formset.** The roster
   is "every enrolled student", but `AttendanceRecord` rows exist only for
   students already marked. A `modelformset_factory` over existing records
   would silently omit everyone unmarked, and materialising `ABSENT` rows on a
   GET would both mutate on a read and record an absence before the class has
   happened. So: one `AttendanceRowForm` per roster student carrying a hidden
   `student_id`, and `core/services/register.py` decides create-vs-update on
   save.

3. **Save writes one row per roster student, including `ABSENT`.** The
   screenshot shows an explicit `Absent` chip, and decision 12 treats absence
   as a recorded state. The rate formula is unaffected either way: its
   denominator is `total_sessions − excused`, counted from `ClassSession`,
   never from the number of records.

4. **A no-op save writes no `RegisterSaveAudit` row.** AGENTS.md 10.5 says one
   save writes exactly one audit row listing all changed rows; with nothing
   changed there is nothing to list, and a history of empty saves would bury
   the real ones on the audit screen. The save still confirms, saying nothing
   changed. **This is the one point where a literal reading of 10.5 is not
   met — correct me if the audit must record every save attempt.**

5. **Session selection is `?session=<id>`, defaulting to the first session
   today.** `?date=YYYY-MM-DD` reaches another day. A date control is not
   optional: decision 12 explicitly contemplates "backfilling a past session",
   which is unreachable without one.

6. **`8 live` is a real count** of today's sessions whose window contains now,
   from the seeded data. Smaller than the screenshot — an accepted deviation
   (AGENTS.md section 9.8), not a figure to fake.

7. **Search and pagination at 50 are built**, per AGENTS.md 10.5 and decision
   12, even though `attendance.png` shows neither: the screenshot's roster is
   four rows, and the rules are explicit. They sit in the roster panel header,
   using the existing toolbar vocabulary.

8. **`method` is always `MANUAL` in this step.** `FACE` arrives at step 9.

9. **The audit history screen has no screenshot**, so it introduces no new
   visual language: shared panel, data table and status chip only. It is
   reached from the lecturer profile and lists that lecturer's saves.

---

## 6. Files likely to change

**Added**

- `apps/attendance/` — new app: `__init__.py`, `apps.py`, `admin.py`, `models.py`, `forms.py`, `views.py`, `urls.py`, `migrations/`.
- `core/services/register.py` — roster assembly, derived late, the upsert, the audit payload.
- `core/services/attendance_history.py` — per-student and per-session summaries that the profile tab and `attendance_summary` both read.
- `templates/attendance/register.html`
- `templates/attendance/_session_list.html`
- `templates/attendance/_roster_head.html`
- `templates/attendance/_roster_rows.html`
- `templates/attendance/audit.html`
- `templates/students/_attendance_record.html`
- `tests/test_register_service.py`
- `tests/test_attendance_models.py`
- `tests/test_attendance_views.py`
- `tests/test_attendance_history.py`

**Changed**

- `config/settings.py` — add `apps.attendance` to `INSTALLED_APPS`.
- `config/urls.py` — point `attendance/` at the new app; drop `core_views.AttendanceView`.
- `core/views.py` — delete the `AttendanceView` placeholder.
- `core/services/student_directory.py` — `attendance_summary` counts real rows; the step-6 docstring goes.
- `apps/students/views.py` — the `attendance` tab stops being a `TAB_PENDING` entry.
- `templates/students/profile.html` — render the record instead of the empty state.
- `apps/accounts/lecturer_views.py` + `templates/lecturers/_account.html` — `View audit history` returns.
- `apps/academics/management/commands/seed_demo.py` — seed attendance across the elapsed sessions so every rate, chip and meter in the application has rows behind it.
- `static/css/app.css` — the five new elements in section 4.
- `static/js/shell.js` — status-menu and bulk-control enhancement; both degrade.
- `docs/superpowers/specs/...-design.md` — section 8 records anything the build changes.

---

## 7. Implementation requirements

### 7.1 Models (`apps/attendance/models.py`)

```python
class AttendanceRecord(models.Model):
    class Status(models.TextChoices):
        PRESENT = "PRESENT", "Present"
        LATE = "LATE", "Late"
        ABSENT = "ABSENT", "Absent"
        EXCUSED = "EXCUSED", "Excused"

    class Method(models.TextChoices):
        MANUAL = "MANUAL", "Manual"
        FACE = "FACE", "Face"
```

`session` FK, `student` FK, `status`, `arrival_time` (null), `departure_time`
(null), `method`, `note` (blank), `marked_by` FK → `StaffUser`, `marked_at`.
**`UniqueConstraint(session, student)`** — AGENTS.md section 8. All FKs
`PROTECT`: attendance history is never deleted.

`RegisterSaveAudit` — `session` FK, `saved_by` FK, `saved_at`, `rows_changed`
(int), `change_detail` (JSON: a list of `{student_id, field, from, to}`).

`AttendanceWarning` is **not** built here; it is step 7.

Exactly four statuses. Never a fifth, never a synonym (AGENTS.md 10.1).

### 7.2 Service (`core/services/register.py`)

Everything that decides a value lives here and is unit-testable without HTTP.

- `roster_for(session)` — enrolled students left-joined to their records,
  `select_related`, ordered by name. Bounded queries regardless of roster size.
- `derive_status(arrival, session, policy)` — returns `LATE` when
  `arrival > session.start_time + policy.late_after_minutes`, else `PRESENT`.
  **Reads `SystemPolicy`; a bare `10` or `75` here is a defect (10.4).**
- `stamp_arrival(session, now)` — the current time inside the session window,
  `session.start_time` outside it. This is what stops a backfilled register
  marking a whole class Late (decision 12).
- `save_register(session, rows, staff, now)` — upserts one record per roster
  student, computes the diff against what was stored, writes **one**
  `RegisterSaveAudit` when the diff is non-empty, and returns a result object
  carrying the counts. Runs in one `transaction.atomic`.

Services never import `django.http` and never touch a request (section 6).

### 7.3 Routes

```
/attendance/                      attendance        register, ?session= & ?date=
/attendance/<session_id>/save/    register_save     POST only
/attendance/audit/<staff_id>/     register_audit    one lecturer's saves
```

All three `required_area = "attendance.register"`. A lecturer is own-scoped:
the queryset narrows to sessions on courses they are assigned to, so typing
another course's session id gives a 404, not a leak.

### 7.4 Screen (`attendance.png`)

**Page header** — eyebrow `LIVE REGISTER`, serif title `Record attendance`,
supporting `Monday · 16 November 2026 · 10:00–12:00` (the selected session's
weekday, date and 24-hour window). Right action `Save register`, a navy
primary `<button form="register-form">`.

**Left panel, ~434 px** — serif `Today's sessions` heading with a blue
`N live` chip right-aligned. One `.session-card` per session:
`CSC 214 · Data Structures` in 600 weight, then
`LT 3 · 86 students · 10:00–12:00` in `--muted-600`. The selected card carries
an **oxblood inset left edge** (UI spec 6.8). Cards are links (`?session=`), so
selection is a real URL and keyboard-reachable. No sessions today →
`empty_state` offering the timetable, per UI spec 8.

**Right panel, ~672 px** — serif `CSC 214 roster`, sub-line
`86 enrolled · 16 Nov 2026`, and `Mark all present ⌄` at the right as a
`<details>` dropdown offering all four statuses. Choosing one goes to a
`confirm_dialog` naming the count: *"Mark 86 students present?"* (10.5).

Then `data_table` with five columns:

| Column | Content |
|---|---|
| (checkbox) | marks Present and stamps arrival (decision 12) |
| Student | name in 600, `STU-2023-0148` beneath in `--muted-600` |
| Arrival | inline `<input type="time">`, em dash when empty |
| Departure | inline `<input type="time">`, em dash when empty |
| Status | `status_chip` rendered as a **button** opening the four statuses |

Chip mapping: `Present` → `good`, `Late` → `monitor`, `Absent` → `warning`,
`Excused` → `blue`.

Then the gold `.notice`, transcribed verbatim: *"Manual changes are logged with
your staff ID. Students may be marked excused after the register is saved."*

Search and the 50-row pagination sit in the roster panel header (assumption 7).

**Save** — one POST, one audit row, and a confirmation naming the record and
the action: *"Attendance register saved for CSC 214."* (10.6). It must not
auto-dismiss before it can be read.

### 7.5 The three repaired surfaces

- **Student profile `?tab=attendance`** — a panel per the existing pattern:
  serif heading, a rate chip from `attendance_stats`, and a `data_table` of
  `Date | Course | Arrival | Departure | Status`. The semester summary's three
  meters start showing real numbers automatically, because they already read
  `attendance_summary`.
- **Lecturer profile** — `View audit history` as a `btn--secondary btn--block`
  in `Account actions`, linking to `/attendance/audit/<staff_id>/`.
- **Audit screen** — panel + `data_table`:
  `Saved at | Course | Session date | Rows changed`, newest first, with the
  change detail readable per row.

### 7.6 Seed data

`seed_demo` gains attendance across the elapsed half of the semester: a
believable spread of present, late, excused and absent, deterministic (a fixed
seed), and idempotent. At least one student must land below
`at_risk_threshold` so step 7 has something to warn about, and at least one
register save must produce a `RegisterSaveAudit` row so the audit screen is not
empty on a fresh database. Named records still match the screenshots.

---

## 8. Visual specification

Measured against `attendance.png` at 1440 px. Never write a raw hex or raw px
outside `tokens.css` (AGENTS.md 9.1).

**Shell** — sidebar 250 px `--navy-900`, `Attendance` the active full-width
white inset row; top bar 72 px; breadcrumb `Registry / Attendance register`.
Page body `--canvas-100`, 31 px horizontal padding.

**Workspace** — two columns, ~434 px and ~672 px, `--space-5` gap, aligned to
the top. Both panels: 1 px `--line-200`, 6–7 px radius, `--paper-0`, no shadow.

**Session card** — 1 px `--line-200`, 6 px radius, `--space-4` padding,
`--space-3` between cards. Selected: `--oxblood-600` border with a
`--space-1` inset left edge. Title 13 px / 600 `--ink-900`; meta 12 px
`--muted-600`.

**Roster table** — header 11 px / 600 `--muted-600` on `--canvas-100` (already
the `.data-table` default). Rows separated by 1 px `--line-200`, no zebra.
Student name 13 px / 600; student ID 11 px `--muted-600`. Time inputs at
control height, 12 px, bordered `--line-200`. Checkbox 18 px, checked
`--green-700`.

**Chips** — 10 px / 600, always with text. `Present` green, `Late` amber,
`Absent` oxblood, `Excused` blue, `N live` blue.

**Notice** — `--chip-amber-surface` ground with a `--space-1`
`--gold-500` inset start edge, 12 px `--ink-900`. The `.notice` class already
does this.

**Spacing** — the 4 px scale only. 24 px between stacked panels, 16–20 px panel
padding, 12 px between rows.

**Responsive** (AGENTS.md 9.7)

- ≥1200 px: two columns as above, all five roster columns.
- 768–1199 px: sidebar 220 px, 20 px padding, **the session list sits above the
  roster** (AGENTS.md 9.7 names this case explicitly).
- <768 px: sidebar becomes a drawer, roster rows become stacked record cards
  with the status chip always visible, and **the save action is fixed near the
  bottom of the viewport** (9.7, again explicit).

**Pixel fidelity** — at 1440 px the screen matches the screenshot in panel
ratio, card layout, column order, chip position and header layout. The only
sanctioned differences are the controls decision 12 adds (the status menu, the
inline time inputs, the bulk control's four options), the search and pagination
of assumption 7, and seeded magnitudes.

---

## 9. Security and privacy requirements

- Two layers on every view: `RoleRequiredMixin` for the matrix, and the
  queryset for what is visible. Hiding a control is never protection (11).
- A lecturer reaches **only** sessions on their own courses. A timetable
  officer gets 403 on all three routes.
- CSRF on every POST — save, bulk mark. Never `@csrf_exempt`.
- `marked_by` and `saved_by` come from `request.user`, never from the form. A
  posted staff id is ignored.
- The save is `transaction.atomic`: a partly-written register is not a state
  the database may hold.
- Attendance history is never deleted by anything in this step (8).
- ORM only; no string-built SQL.
- No new secret, nothing added to `.env`.

---

## 10. Accessibility requirements

- One `h1` per screen from `page_header`; panel headings are `h2`.
- Table headers carry `scope`; the table has a `visually-hidden` caption.
- **Status is never colour alone** — every chip carries its text label (16).
- Each row checkbox has an accessible name naming the student
  (`Mark Joyce Muthoni present`), never a bare checkbox.
- Each time input has a label naming the student and the field
  (`Arrival time for Joyce Muthoni`), `visually-hidden`.
- The status chip button is keyboard-reachable and operable, and states the
  current status in its accessible name — an explicit acceptance criterion
  (decision 12 and AGENTS.md 16).
- Session cards are links with `aria-current="true"` on the selected one.
- Visible focus states on every link, button, field, card and menu.
- The bulk control is operable by keyboard and its confirmation is unambiguous.
- The save confirmation names the record and the action and does not
  auto-dismiss.
- WCAG 2.2 AA contrast throughout.

---

## 11. Acceptance criteria

1. `/attendance/` matches `attendance.png` at 1440 px, with only the deviations
   named in section 8.
2. `Attendance` is the active sidebar item; the placeholder `AttendanceView` is
   gone from `core/views.py`.
3. Today's sessions list from real `ClassSession` rows; selecting one is a real
   URL; `?date=` reaches a past session for backfilling.
4. The checkbox marks Present and stamps arrival — the current time inside the
   session window, `session.start_time` outside it. **Backfilling a past
   session does not mark the class Late.**
5. An arrival later than `start_time + policy.late_after_minutes` defaults to
   `LATE`; changing `late_after_minutes` in Settings changes the outcome, with
   no bare `10` anywhere in the logic.
6. Staff can override any derived status, and the override is audited.
7. One save writes exactly **one** `RegisterSaveAudit` row listing every
   changed row; a no-op save writes none (assumption 4).
8. The save confirmation reads "Attendance register saved for CSC 214."
9. `Mark all present` applies to the **filtered** roster and confirms, naming
   the number of students affected.
10. The roster paginates at 50 and is searchable.
11. `AttendanceRecord` is unique per (session, student); a second save updates
    rather than duplicating.
12. **Permission matrix, every cell tested:** administrator and faculty
    coordinator reach all three routes for any session; a lecturer reaches only
    their own sessions and gets 404 on another's; a timetable officer gets 403
    on all three.
13. The student profile's Attendance tab shows real rows, and its semester
    meters show real numbers.
14. `View audit history` is on the lecturer profile and lists that lecturer's
    saves.
15. Every percentage already in the application — directory, profile, standing
    chips — is computed from `attendance_stats` over real rows. No second rate
    implementation appears anywhere.
16. No N+1: the roster issues a bounded number of queries regardless of roster
    size — assert it.
17. `python manage.py makemigrations --check --dry-run` reports no changes.
18. The existing 531 tests still pass.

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

All five must pass. The suite takes roughly twenty minutes on this machine.
Never claim a check passed without running it.

---

## 13. Manual test steps

```
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Watch the `runserver` terminal — saves and 403 refusals are logged there.

Sign in as the seeded **administrator** (`seed_demo` prints the credentials):

1. `/attendance/` — matches `UI_Design/attendance.png`. Confirm the two panels,
   the session cards, the oxblood selected edge, the five roster columns and
   the gold notice.
2. Tick a student. Arrival stamps the current time and the chip turns green.
3. Open a status chip with the keyboard alone. Confirm all four statuses are
   reachable and selectable without a mouse.
4. Set an arrival later than the late window. The status defaults to `Late`.
   Override it to `Present` and save.
5. Save. The banner reads "Attendance register saved for CSC 214." Check the
   terminal, then the Django admin: exactly one `RegisterSaveAudit` row, listing
   the rows you changed — including the override from step 4.
6. Save again without changing anything. No second audit row; the banner says
   nothing changed.
7. `Mark all present` — the dialog names the number of students. Confirm, then
   check the roster.
8. Use `?date=` to reach a session from two weeks ago. Tick a student.
   **Arrival stamps the session's start time, and the student is Present, not
   Late.**
9. Settings → change the late window. Return to the register and confirm the
   derived status moves with it.
10. Open a student from the roster → `?tab=attendance`. Their record shows the
    session you just marked, and the semester meters show real numbers.
11. `/lecturers/LEC-0086/` → `View audit history`. The saves are listed.
12. Resize to 1199 px and 767 px. Confirm the session list moves above the
    roster, then that the rows become stacked cards and the save action is
    fixed near the bottom.

Then as the seeded **lecturer** (`e.mwangi@northbridge.ac.ke`):

13. `/attendance/` lists only their own sessions. Reaching another lecturer's
    session id gives a 404, not someone else's roster.

Then as the seeded **timetable officer** (`j.barasa@northbridge.ac.ke`):

14. `/attendance/` returns 403 with an explanation, and the sidebar still shows
    the `Attendance` item.
