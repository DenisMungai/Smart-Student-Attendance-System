# Lecturer management — directory, creation, profile

Build-order step 4 (Brief B). **Execute only after Courses & class sessions
(step 5) has landed** — see "Sequencing" below.

---

## 1. Goal

Replace the `LecturersView` placeholder with the three lecturer screens, faithful
to their screenshots:

| Screen | Screenshot | Route |
|---|---|---|
| Lecturer directory | `UI_Design/lecturers.png` | `/lecturers/` |
| Add lecturer | `UI_Design/lecturerRegister.png` | `/lecturers/add/` |
| Lecturer profile | `UI_Design/lecturerProfile.png` | `/lecturers/<staff_id>/` |

A lecturer **is** a `StaffUser` with `role=LECTURER` (design doc section 8). No
parallel table, no new app — this work lives in `apps/accounts/`.

Covers Brief B in full: lecturer identification number, lecturer name,
department, assigned courses, telephone number, email address, lecturer account
details.

---

## 2. Sequencing — read this first

The design doc's build order puts Lecturers at step 4 and Courses at step 5.
**That order was deliberately swapped**, because all three lecturer screens
depend on `Course`:

- the directory's **Assigned courses** column (`4 courses`),
- the profile's **Assigned courses** table (code, title, schedule, students, status),
- the add form's **Assigned courses** multi-select and its `EDU 306 ×` chips.

`Course.lecturer` is an FK to `StaffUser`, which already exists and is seeded, so
courses need nothing from these screens. Build courses first, then this step
once, complete.

**Precondition before starting:** `apps/academics/models.py` defines `Course`,
`ClassSession` and `Enrollment`, and `seed_demo` creates courses assigned to the
seeded lecturers. If it does not, stop and build step 5 first.

---

## 3. Documents read and screenshots viewed

- `AGENTS.md` — sections 2, 3, 5, 6, 8, 9 (all), 11, 14, 15, 16, 17, 18, 19, 20.
- `docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md` —
  section 8 (`accounts`, `academics`), decision 6 (permission matrix),
  decision 7 (deactivation retains history), decision 9 (seed magnitudes),
  decision 15 (removed controls), decision 16 (lecturer credentials),
  section 12 (build order).
- `Smart Student Attendance System.md` — section 6.6 (lecturer management),
  section 6.7 (lecturer profile), sections 4.1/4.3 (tokens), 5.2 (tables),
  5.3 (forms), 9 (accessibility).
- **Screenshots viewed:** `UI_Design/lecturers.png`,
  `UI_Design/lecturerRegister.png`, `UI_Design/lecturerProfile.png`. Also
  `UI_Design/studentProfile.png` and `UI_Design/students.png`, because UI spec
  6.7 states the lecturer profile reuses the student profile layout.
- Django 5.1.15 docs via Context7 — `set_password`, `ModelMultipleChoiceField`
  with a queryset assigned in `__init__`.

---

## 4. Existing code inspected

| File | What it already provides |
|---|---|
| `apps/accounts/models.py` | `StaffUser` with `email`, `staff_id`, `full_name`, `title`, `phone`, `role`, `department`, `initials`, `role_label`. `Meta.ordering = ["full_name"]`. |
| `apps/accounts/urls.py` | `login`, `logout`, `password_help`. Lecturer routes get added here or in a sibling module. |
| `apps/accounts/views.py` | `StaffLoginView`, `PasswordHelpView`. |
| `core/permissions.py` | **`lecturers.directory`** (Admin, Faculty coordinator) and **`lecturers.manage`** (Admin) already in `MATRIX`. Do not add areas. |
| `core/mixins.py` | `RoleRequiredMixin` — sets `required_area`, renders 403 with an explanation. |
| `core/services/student_directory.py` | The pattern for a directory service: `visible_*`, `apply_filters`, `build_rows`, `csv_rows`, frozen dataclass rows. |
| `apps/students/views.py` | The screen-mixin pattern: `StudentScreenMixin` → directory / export / form / profile / confirm views. |
| `apps/students/urls.py` | Addressing a record by its human identifier (`student_id`), not a PK. |
| `apps/students/forms.py` | `ModelForm` with a `PLACEHOLDERS` dict transcribed from the screenshot. |
| `templates/students/profile.html` | The exact two-column profile to mirror: `.profile`, `.profile__aside`, `.summary-card`, `.panel`, `.tabs`, `?tab=` routing. |
| `templates/students/register.html` | Header submit wired to the footer's form via `form="student-form"`. |
| `templates/components/*.html` | All twelve components exist. `table_toolbar.html` already accepts `toolbar_export_url` / `toolbar_export_label`. `status_chip.html` keys: `good | monitor | warning | neutral | blue`. |
| `static/css/app.css` | `.profile`, `.summary-card`, `.tabs`, `.data-table`, `.toolbar`, `.chip`, `.notice`, `.alert`, `.btn--block`, `.detail-grid`. |

---

## 5. Decisions and assumptions

Three were confirmed with the user before this prompt was written.

1. **Courses are built first.** Section 2 above. The design doc's section 12
   build order is amended: 5 before 4.

2. **`Pending reset` is backed by a new field.** Add
   `must_change_password = models.BooleanField(default=False)` to `StaffUser`.
   Set it when an administrator sets an initial or reset password
   (decision 16); clear it when the lecturer changes their own password. It
   drives the directory's amber chip and the profile's account status. Needs a
   migration and an update to design doc section 8.

3. **`View audit history` is deferred to step 6**, not removed.
   `RegisterSaveAudit` does not exist yet, and a dead button is worse than an
   absent one — the same call `templates/students/profile.html` already made for
   "Issue attendance notice". This is **not** an AGENTS.md section 9.8
   deviation; it gets built with the attendance register. The `Account actions`
   panel ships with `Reset password` alone.

Assumptions, stated so they can be corrected:

4. **Status chip colours follow AGENTS.md section 9.5, not the screenshot's
   hues.** The screenshot renders `Live now` green and `Upcoming` blue;
   section 9.5 assigns blue to "Live now / Scheduled". AGENTS.md section 2 gives
   the markdown authority over tokens, so: `Live now` → `chip_key="blue"`,
   `Upcoming` → `chip_key="neutral"`, `Completed` → `chip_key="good"`.
   Layout, size and placement still match the screenshot exactly.
5. **`Export directory` is built**, as CSV, mirroring `StudentExportView`. It is
   not on the section 9.8 removed list, and the toolbar component already
   supports it.
6. **The `Account` tab** (no screenshot exists for it) shows account state only:
   role, account status, must-change-password state, last sign-in, and the
   `Reset password` action. No new data.
7. **Deactivation** is reached from the profile, requires `confirm_dialog.html`,
   sets `is_active=False`, and never deletes anything (decision 7).
8. **Header counts** (`126 lecturer accounts · 18 departments`) are computed from
   the real queryset. Seeded magnitudes will read smaller — an accepted
   deviation per AGENTS.md section 9.8, not a bug to fake.

---

## 6. Files likely to change

**Changed**

- `apps/accounts/models.py` — add `must_change_password`.
- `apps/accounts/migrations/000X_staffuser_must_change_password.py` — generated, never hand-written.
- `apps/accounts/admin.py` — surface the new field.
- `apps/accounts/urls.py` — five lecturer routes.
- `apps/accounts/views.py` — the lecturer screens (or a new `apps/accounts/lecturer_views.py` if `views.py` grows past readability).
- `config/urls.py` — point `lecturers/` at the accounts app; drop `core_views.LecturersView`.
- `core/views.py` — delete the `LecturersView` placeholder.
- `apps/academics/management/commands/seed_demo.py` — set `must_change_password` on at least one seeded lecturer so `Pending reset` is visible.
- `static/css/app.css` — only if a genuinely new element appears; prefer reuse.
- `docs/superpowers/specs/...-design.md` — section 8 gains the new field; section 12 records the swap.

**Added**

- `apps/accounts/forms.py` — extend with `LecturerForm`, `LecturerPasswordResetForm`.
- `core/services/lecturer_directory.py` — search, filter, course counts, CSV rows.
- `templates/lecturers/directory.html`
- `templates/lecturers/_directory_head.html`
- `templates/lecturers/_directory_rows.html`
- `templates/lecturers/form.html`
- `templates/lecturers/profile.html`
- `templates/lecturers/_detail_grid.html`
- `templates/lecturers/_assigned_courses.html`
- `templates/lecturers/deactivate.html`
- `tests/test_lecturer_directory.py`
- `tests/test_lecturer_forms.py`
- `tests/test_lecturer_views.py`

---

## 7. Implementation requirements

### 7.1 Model

```python
must_change_password = models.BooleanField(
    "must change password",
    default=False,
    help_text="Set when an administrator issues a password; cleared when the "
    "lecturer sets their own.",
)
```

Add a `StaffUser.account_state` property returning `("good", "Active")`,
`("monitor", "Pending reset")` or `("warning", "Inactive")` — chip key and label
together, so the directory, the summary card and the detail grid cannot drift.
`is_active=False` wins over `must_change_password`.

### 7.2 Routes

```
/lecturers/                       lecturers              directory
/lecturers/export/                lecturer_export        CSV
/lecturers/add/                   lecturer_add           create
/lecturers/<staff_id>/            lecturer_profile       detail, ?tab=
/lecturers/<staff_id>/edit/       lecturer_edit          update
/lecturers/<staff_id>/password/   lecturer_password      POST only
/lecturers/<staff_id>/deactivate/ lecturer_deactivate    confirm + POST
```

Address by `staff_id`, as students are addressed by `student_id`.

### 7.3 Views

One `LecturerScreenMixin(RoleRequiredMixin)` holding `nav_key = "lecturers"`,
the breadcrumb, and a `can_manage` flag from
`permissions.can_access(user, "lecturers.manage")`.

- Directory, profile, export → `required_area = "lecturers.directory"`
- Add, edit, password, deactivate → `required_area = "lecturers.manage"`

A faculty coordinator reaches the directory and profile **read-only**: no
`+ Add lecturer`, no `Edit profile`, no account actions. An administrator sees
all of it. Timetable officer and lecturer get the 403 page.

Keep every view under ~40 lines (AGENTS.md section 6). Counting, filtering and
CSV building belong in `core/services/lecturer_directory.py`.

Querysets use `select_related("department")` and
`prefetch_related("courses")` — an N+1 on the directory is a defect
(AGENTS.md section 18).

### 7.4 Form

`LecturerForm(forms.ModelForm)` over `StaffUser`, fields in the screenshot's
order: `staff_id`, `full_name`, `department`, `phone`, `email`, `role`, plus a
non-model `assigned_courses`.

- `role` is a select defaulting to `Lecturer`, offering all four `Role` choices.
- `phone` is **required on the form** even though the model allows blank — the
  screenshot marks it with an asterisk.
- `assigned_courses = forms.ModelMultipleChoiceField(queryset=None, required=False)`,
  with the queryset assigned in `__init__` (Django 5.1 docs) to active courses
  in the current semester. On save, set `Course.lecturer` for the chosen courses
  and clear it from any the lecturer no longer holds.
- `PLACEHOLDERS` transcribed verbatim from `lecturerRegister.png`:
  `LEC-0142`, `Dr. Miriam Wambui`, `+254 711 443 229`,
  `m.wambui@northbridge.ac.ke`, and `Search and select courses`.
- Creating a lecturer sets an unusable password and `must_change_password=True`.
  **No email is sent** (decision 16). Write the invitation to the server console
  through the `logging` module, never `print()`.
- `LecturerPasswordResetForm` — administrator supplies an initial password,
  validated by `AUTH_PASSWORD_VALIDATORS`, applied with `set_password()`, then
  `must_change_password=True` and a `RESET` line logged.

### 7.5 Screens

**Directory** — `page_header` (eyebrow `ACADEMIC STAFF`, title `Lecturers`,
supporting `N lecturer accounts · M departments`, action `+ Add lecturer` for
administrators only). One `panel` holding `table_toolbar` (search
`Search staff name or ID`; one filter `All departments`; export
`Export directory`) above `data_table` with six columns:

| Column | Content |
|---|---|
| Lecturer | `person_cell` — initials avatar + name |
| Staff ID | `LEC-0086` |
| Department | department name |
| Assigned courses | `4 courses`, pluralised |
| Contact | email |
| Account | `status_chip` from `account_state` |

Empty result → `empty_state` naming the filters and offering a reset.

**Add / edit** — `page_header` with a header submit wired by
`form="lecturer-form"`, exactly as `students/register.html` does. One `panel`
containing a two-column grid in screenshot order:

```
Lecturer ID *        Lecturer name *
Department *         Telephone number *
Email address *      Account role *
Assigned courses  (full width, chips beneath)
```

Then the gold `.notice`: *"An account invitation will be sent to the lecturer's
university email after the record is saved."* — retained per decision 16 — with
a short development note beside it stating that delivery is a non-goal and the
invitation is written to the server console. Then `form_footer` with
`Cancel` / `Create lecturer account` (`Save changes` when editing).

**Profile** — mirrors `templates/students/profile.html` exactly.

- Header: eyebrow `ACADEMIC STAFF RECORD`, title = lecturer name, supporting
  `LEC-0034 · Computing & Informatics · active lecturer account`, action
  `Edit profile` for administrators.
- Left column: navy `summary-card` (initials circle, serif name, staff ID,
  department, account chip), then an `Account actions` panel containing
  `Reset password` as a `btn--secondary btn--block`, and `Deactivate account`
  for administrators. **No `View audit history`** (decision 3 above).
- Right column: `tabs` — `Details`, `Assigned courses`, `Account` — routed by
  `?tab=`, each a real URL.
- `Details` → a three-column `detail-grid` of six `metric_card`s:
  `LECTURER NAME`, `LECTURER ID`, `DEPARTMENT`, `TELEPHONE`, `EMAIL ADDRESS`,
  `ACCOUNT STATUS`.
- `Assigned courses` → a `panel` with serif heading `Assigned courses` and a
  right-aligned `N courses` blue chip, over a `data_table`:
  `Course | Title | Schedule | Students | Status`. Schedule renders
  `Mon · 08:00–10:00` in 24-hour time. Students is the `Enrollment` count.
  Status is the next session's state.
- `Account` → role, account status, must-change-password state, last sign-in.

**Deactivate** — `confirm_dialog.html`, naming the lecturer and stating that
attendance history is retained. Confirm action is oxblood. POST only.

---

## 8. Visual specification

Measured against the three screenshots at 1440 px. Never write a raw hex or raw
px value outside `tokens.css` (AGENTS.md section 9.1).

**Shell** — sidebar 250 px `--navy-900` with `Lecturers` as the active
full-width white inset row; top bar 72 px; breadcrumb `Registry / Lecturers`,
`Registry / Add lecturer`, `Registry / Lecturer profile` with the current
section bold. Page body `--canvas-100`, 31 px horizontal padding.

**Typography** — eyebrow 10–11 px, 600, uppercase, letterspaced,
`--oxblood-600`. Page title Libre Baskerville 28 px, `--ink-900`. Supporting
sentence 12–13 px, `--muted-600`. Table headers 11 px, 600, `--muted-600`.
Table body 12–13 px; the lecturer name and course code are 600. Chips 10 px,
600. Buttons 12 px, 600 (700 primary). Serif appears **only** on page titles and
card headings — never on tables, controls or metadata.

**Surfaces** — panels: 1 px `--line-200` border, 6–7 px radius, `--paper-0`, no
shadow. Table rows separated by 1 px `--line-200`; no zebra striping. Control
height 39–43 px. Button radius 5 px.

**Colour** — `Active` → green on a pale green ground; `Pending reset` → amber;
`Inactive` → oxblood; the `N courses` count chip → blue. Account status in the
detail grid is `--green-700` text.

**Summary card** — `--navy-900` ground, white text, circular initials avatar on
a pale ground, centred, serif name, chip beneath.

**Spacing** — the 4 px scale only. 24 px between stacked panels, 16–20 px panel
padding, 12 px between form rows, 8 px between a label and its control.

**Responsive** (AGENTS.md section 9.7)

- ≥1200 px: two-column form, profile aside beside content, all six table columns.
- 768–1199 px: sidebar 220 px, 20 px page padding, profile columns stack with
  the summary card above.
- <768 px: sidebar becomes a drawer, form one column, the directory table
  becomes stacked record cards with the account chip always visible.

**Pixel fidelity** — at 1440 px each screen must match its screenshot in column
order, control placement, chip position, tab order and header layout. The only
sanctioned differences are the absent `View audit history` button, the chip hues
in assumption 4, and seeded magnitudes.

---

## 9. Security and privacy requirements

- Enforce in two layers: `RoleRequiredMixin` on every view, and the queryset for
  what is visible. Hiding a nav link is never protection (AGENTS.md section 11).
- The sidebar renders identically for every role; a barred screen is a 403 with
  an explanation.
- CSRF on every POST — password reset, deactivate, edit. Never `@csrf_exempt`.
- Passwords are set only with `set_password()`; a raw password is never stored,
  logged, or rendered. The console invitation names the lecturer and the login
  URL — **never the password**.
- Password input runs through `AUTH_PASSWORD_VALIDATORS`.
- Only an administrator (`lecturers.manage`) may create, edit, reset or
  deactivate. A faculty coordinator reaching those URLs directly gets a 403.
- A lecturer may not reach the directory at all, even for their own record.
- Deactivation never deletes attendance history (decision 7).
- ORM only; no string-built SQL.
- No new secret, and nothing added to `.env`.

---

## 10. Accessibility requirements

- One `h1` per screen, from `page_header`. Panel headings are `h2`.
- Table headers carry `scope`; each table has a `visually-hidden` caption.
- Account status is never colour alone — every chip carries its text label.
- Visible focus states on every link, button, field, tab and table action.
- Tabs are real links with `aria-current="page"` on the active one; the strip
  has an `aria-label`.
- Form: asterisks on required fields, errors rendered **below** the field in
  direct language, first invalid field focused after submit, server errors in a
  compact alert at the top of the panel.
- The course multi-select is operable by keyboard; each chip's remove control
  has an accessible name (`Remove EDU 306`).
- `Reset password` and `Deactivate account` are reachable and operable by
  keyboard; the confirm dialog's action is unambiguous.
- Success confirmations name the record and the action — "Lecturer account
  created for Dr. Miriam Wambui." — and do not auto-dismiss before they can be
  read.
- WCAG 2.2 AA contrast throughout, including white-on-navy in the summary card.

---

## 11. Acceptance criteria

1. All three screens exist, are routable, and match their screenshots at
   1440 px, with only the deviations named in section 8.
2. `Lecturers` is the active sidebar item on all three; the placeholder
   `LecturersView` is gone from `core/views.py`.
3. Directory lists seeded lecturers with a correct assigned-course count, is
   searchable by name and staff ID, and filterable by department; the two
   controls compose.
4. `Export directory` returns CSV honouring the active filters, with ISO-8601
   dates (AGENTS.md section 10.7).
5. Creating a lecturer makes a `StaffUser` with `role=LECTURER`,
   `must_change_password=True` and an unusable password; the invitation appears
   in the `runserver` console; no email is sent.
6. Assigning courses on the form sets `Course.lecturer`; clearing one unsets it.
7. The profile's three tabs are routable; the assigned-courses table shows
   schedule in 24-hour time, enrollment counts and session status.
8. `Reset password` sets the password, flips `must_change_password` to `True`,
   and the directory chip turns amber `Pending reset`.
9. Deactivation requires confirmation, sets `is_active=False`, and leaves every
   `AttendanceRecord` and `Enrollment` intact.
10. **Permission matrix, every cell tested:** administrator reaches all seven
    routes; faculty coordinator reaches directory, profile and export but gets
    403 on add, edit, password and deactivate; timetable officer and lecturer
    get 403 on all seven.
11. Duplicate `staff_id` and duplicate `email` are refused with the error below
    the field.
12. No N+1: the directory issues a bounded number of queries regardless of
    lecturer count — assert it with `django_assert_num_queries`.
13. `python manage.py makemigrations --check --dry-run` reports no changes.
14. Design doc section 8 lists `must_change_password`; section 12 records the
    build-order swap.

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

All five must pass. The suite takes roughly seven minutes. Never claim a check
passed without running it.

---

## 13. Manual test steps

```
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Watch the `runserver` terminal — the account invitation and the 403 refusals are
logged there.

Sign in with the seeded **administrator** (`seed_demo` prints the credentials):

1. `/lecturers/` — matches `UI_Design/lecturers.png`. Confirm the six columns,
   the account chips, and that at least one lecturer reads `Pending reset`.
2. Type a surname in the search box, then pick a department. Both narrow, and
   both stay applied. Clear them with the empty state's reset.
3. Click `Export directory` with a filter active — the CSV contains only the
   filtered rows.
4. `+ Add lecturer` — matches `UI_Design/lecturerRegister.png`. Submit it empty:
   errors render below each required field and focus lands on the first.
5. Fill it in, assign two courses, submit. The success banner names the
   lecturer; the invitation line appears in the terminal with **no password** in
   it; the new row is in the directory as `Pending reset`.
6. Open that lecturer — matches `UI_Design/lecturerProfile.png`. Check the
   summary card, the six detail cells, and the two assigned courses with
   24-hour schedules.
7. Tab through the three tabs with the keyboard only; each is reachable and the
   active one is visibly focused.
8. `Reset password`, set a valid password. Confirm the chip stays
   `Pending reset` and the terminal logs the reset without the password.
9. `Deactivate account` — the dialog names the lecturer and says history is
   kept. Confirm, then check the student profiles and attendance rows that
   referenced that lecturer are unchanged.
10. Resize to 1199 px and to 767 px. Confirm the responsive rules in section 8.

Then sign out and sign in as the seeded **faculty coordinator**:

11. `/lecturers/` loads, with no `+ Add lecturer` and no `Edit profile`.
12. Visit `/lecturers/add/` directly — a 403 page naming who may reach it. The
    sidebar is unchanged.

Then as the seeded **lecturer**:

13. `/lecturers/` returns 403 with an explanation, and the sidebar still shows
    the `Lecturers` item.
