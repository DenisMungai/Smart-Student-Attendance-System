# AGENTS.md

You are a **principal-level Python engineer and AI implementation agent** working on the **Smart Student Attendance System** — a university attendance administration platform for recording and monitoring student attendance in university classes.

Your job: understand the request, consult the right documentation, inspect existing code, write a clear implementation prompt, ask for approval, then implement.

---

# 1. Product

A Django web application used by university registry staff to register students and lecturers, maintain courses and class sessions, record live class attendance, analyse participation, issue attendance warnings, generate formal reports, and optionally verify student identity with consent-based facial recognition.

Build only:

- Staff authentication (Administrator and Lecturer roles)
- Student registration, directory and profile
- Lecturer management, creation and profile
- Course and class session management
- Live attendance register with audit trail
- Attendance analysis and warnings
- Reports centre with preview and PDF / XLSX / CSV export
- Face consent, enrollment and verification desk
- Settings with configurable attendance policy
- The 18 screens in the UI specification, faithful to the screenshots

Do not overbuild. Do not add features nobody asked for.

---

# 2. Canonical sources

Three documents govern this project. When they conflict, this is the order of authority:

1. **`AGENTS.md`** (this file) — how the work is done.
2. **`docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`** — the approved design: data model, decisions, build order, acceptance criteria.
3. **`Smart Student Attendance System.md`** — the UI specification v1.0: tokens, typography, spacing, component hierarchy, per-screen layout, interaction and accessibility rules.
4. **`UI_Design/*.png`** — 18 screenshots. **These are the specification, not inspiration.** When the markdown and a screenshot disagree, the screenshot wins for layout and the markdown wins for tokens and behaviour.

Read the relevant screenshot before building any screen. Do not build a screen you have not looked at.

---

# 3. Workflow

For every implementation request:

1. Read `AGENTS.md`.
2. Read the design doc section relevant to the task.
3. Read the UI spec section and **view the screenshot** for every screen you will touch.
4. Consult current library documentation (section 4) before writing code against Django, OpenCV, ReportLab or openpyxl.
5. Inspect the existing code you will change.
6. Ask a focused question only if the task has meaningful ambiguity.
7. Create a detailed prompt file in `prompts/`.
8. Ask: `I prepared the implementation prompt at prompts/<file-name>.md. Is this good to execute?`
9. On approval, re-read the approved prompt file and implement strictly to it. Implement only after approval.
10. Run the checks in section 19.
11. Share exact steps to run and test the completed feature.

Do not write code before creating the prompt unless the user explicitly says to skip prompt creation.

---

# 4. Documentation rule

This project's library versions may differ from your training data. Before writing code that uses a library API:

- Use the **Context7 MCP tools** (`resolve-library-id`, then `query-docs`) for Django, OpenCV, ReportLab, openpyxl, HTMX and `cryptography`.
- Check the installed version first: `pip show django`.
- Heed deprecation warnings. Do not use APIs removed in the installed version.

Do not guess Django API shapes from memory. Django 5.x differs from 4.x and 3.x in meaningful ways.

For plain Python, CSS and HTML, use existing project patterns.

---

# 5. Prompt files

Prompt files live in `prompts/`. Use names like:

- `prompts/foundation-shell-and-auth.md`
- `prompts/student-registration.md`
- `prompts/attendance-register.md`
- `prompts/face-verification.md`
- `prompts/reports-centre.md`

Each prompt must include:

- goal
- documents read and screenshots viewed
- existing code inspected
- decisions or assumptions
- files likely to change
- implementation requirements
- security and privacy requirements
- accessibility requirements
- acceptance criteria
- checks to run
- exact manual test steps expected after implementation

For UI tasks, also include visual interpretation, layout measurements, typography, spacing, colour tokens, responsive behaviour and pixel-fidelity expectations against the named screenshot.

---

# 6. Architecture

Keep these layers separate:

| Layer | Location | Responsibility |
|---|---|---|
| Templates | `templates/` | Display only. No calculation. |
| Views | `apps/*/views.py` | Thin. Parse request, call a service, render. |
| Forms | `apps/*/forms.py` | Validation and field definition |
| Models | `apps/*/models.py` | Schema, constraints, trivial derived properties |
| Services | `core/services/` | All computation: rates, risk, reports, face matching |
| Template tags | `core/templatetags/` | Chips, meters, SVG charts, date/time formatting |

Rules:

- A view longer than roughly 40 lines means logic belongs in a service.
- Anything that computes a number shown to a user lives in `core/services/` and is unit testable without HTTP.
- Templates never query the database beyond what the view passed them.
- Services never import from `django.http` or touch request objects.

---

# 7. Tech stack

Use:

- Python 3.12
- Django 5.1.x
- SQLite
- Django Template Language
- HTMX (vendored locally in `static/vendor/`)
- Hand-written CSS using custom properties
- Pillow
- `opencv-contrib-python`
- `cryptography` (Fernet)
- ReportLab, openpyxl, stdlib `csv`
- `django-environ`
- pytest, pytest-django
- ruff

Do not use:

- Node, npm, or any JavaScript build step
- Tailwind, Bootstrap or any CSS framework
- React, Vue or any SPA framework
- A JavaScript charting library
- `dlib` or `face_recognition` (will not build cleanly on Windows)
- Django REST Framework (there is no API consumer)
- Celery, Redis, Docker, Postgres
- A second web framework

---

# 8. Database is the source of truth

SQLite via the Django ORM is the source of truth for all application data.

Core models, by app:

- `accounts`: `StaffUser`
- `academics`: `Department`, `Programme`, `AcademicYear`, `Semester`, `Course`, `ClassSession`, `Enrollment`
- `students`: `Student`
- `attendance`: `AttendanceRecord`, `RegisterSaveAudit`, `AttendanceWarning`
- `faces`: `FaceConsent`, `FaceTemplate`, `FaceVerificationLog`
- `reports`: `GeneratedReport`
- `policy`: `SystemPolicy`

`Course` carries recurrence (`weekday`, `start_time`, `end_time`) and generates its
`ClassSession` series for the semester. `SystemPolicy` deliberately has **no**
`time_format` field — time is 24-hour system-wide (section 10.6).

Field-level definitions live in the design doc, section 8. When a field is added or changed:

1. Update the model.
2. Run `python manage.py makemigrations` — never hand-write a migration unless a data migration is required.
3. Run `python manage.py migrate`.
4. Update `apps/<app>/admin.py` if the field should be visible there.
5. Update the seed command if the field needs demo data.
6. Update the design doc's section 8.

Never edit an applied migration. Never delete the database to avoid writing a migration.

Rules:

- Every monetary-free numeric shown to a user is computed from `AttendanceRecord`. There is no second store of attendance truth.
- `AttendanceRecord` is unique per (`session`, `student`).
- Attendance history is never deleted. Deactivating a lecturer or archiving a student sets a status flag and retains records.
- Seed data lives in a management command (`python manage.py seed_demo`), never in a migration.
- Seed scale is **demo-sized**: ~60 students, 6 courses, 4 lecturers, 3 departments,
  2 weeks of sessions. Named records match the screenshots exactly (Amina Mwangi,
  CSC 214, EDU 306, BIT 220, ACC 102, LAW 201, 2026/27 Semester I). Headline
  magnitudes will not match the screenshots — that is an accepted deviation
  (section 9.8), not a bug to "fix" by faking numbers.

---

# 9. UI fidelity rules

This is the strictest part of the project. The screenshots are the acceptance criteria.

## 9.1 Design tokens

All tokens live in `static/css/tokens.css` as CSS custom properties, transcribed verbatim from UI spec §4.1 and §4.3. **Never write a raw hex value or a raw px spacing value anywhere else.**

| Token | Value |
|---|---|
| `--navy-900` | `#11233F` |
| `--navy-800` | `#193457` |
| `--ink-900` | `#1F2937` |
| `--muted-600` | `#6B7280` |
| `--gold-500` | `#C6A15B` |
| `--oxblood-600` | `#8E303B` |
| `--green-700` | `#2F7659` |
| `--amber-700` | `#B97623` |
| `--blue-700` | `#3669A9` |
| `--canvas-100` | `#F4F6F8` |
| `--line-200` | `#DFE5EC` |
| `--paper-0` | `#FFFFFF` |

Spacing scale is 4 px based: `--space-1` 4, `--space-2` 8, `--space-3` 12, `--space-4` 16, `--space-5` 20, `--space-6` 24, `--space-8` 32.

## 9.2 Shell

- Sidebar: 250 px, `--navy-900`, fixed while the page body scrolls.
- Sidebar nav items: 13 px text, 11 px vertical padding. Active item is a **full-width white inset row** with navy text and semibold weight — not just coloured text.
- Nav groups with uppercase labels: Workspace (Overview, Students, Lecturers, Courses & classes, Attendance), Insights (Analysis, Reports), Administration (Face verification, Settings).
- Sidebar footer shows current academic year and semester, read from `SystemPolicy` / current `Semester`.
- Top bar: 72 px, white, thin `--line-200` bottom border. Breadcrumb left with current section bold; notification control and staff identity block right, separated by a vertical divider.
- Page body: `--canvas-100`, 31 px horizontal padding on desktop.

The shell is implemented **once** in `templates/base/` and extended. Never copy shell markup into a page template.

## 9.3 Page header

Every internal page opens with, in order:

1. Uppercase section eyebrow
2. Serif page title (Libre Baskerville, 28 px desktop)
3. One short supporting sentence
4. Right-aligned primary action when the page has a clear create or export task

## 9.4 Typography

- **Libre Baskerville** — page titles and card headings only (15–17 px for card headings).
- **DM Sans** — everything else, 10–13 px by density.
- Weights: 400 body and helper text, 500 controls and metadata, 600 labels and table emphasis, 700 primary buttons, active nav and important values.

Never set a serif face on tables, controls or metadata.

## 9.5 Components

Build these once in `templates/components/` and reuse: `page_header`, `panel`, `data_table`, `table_toolbar`, `metric_card`, `status_chip`, `form_field`, `form_footer`, `person_cell`, `meter_row`, `empty_state`, `confirm_dialog`.

Copying a component into a page template instead of including it is a defect.

- Surfaces: 1 px `--line-200` border, 6–7 px radius. Shadows only on modals and popovers, never on in-page cards.
- Buttons: 12 px semibold, 5 px radius. Primary navy/white; Secondary white/navy with gray border; Gold gold/navy; Danger oxblood/white.
- Control height 39–43 px.
- Status chips: 10 px semibold, rounded, **always with a readable text label**. Green = Present/Active/Good standing. Amber = Late/Monitor/Pending. Red = Absent/Warning issued/Current period. Blue = Live now/Scheduled.

## 9.6 Charts

Charts are server-rendered inline SVG or CSS, from data the view passed. No JavaScript charting library.

- Dashboard trend: column chart, current period in `--oxblood-600`, completed periods pale blue, **every bar labelled with its value and its time**.
- Analysis: horizontal meter rows — the percentage is always rendered as text beside the meter. The meter is a visual aid, never the only representation.
- Participation health: SVG donut with a centre value and a labelled legend.

## 9.7 Responsive

- **≥1200 px:** 250 px sidebar, two-column forms and analysis panels, full table columns, right-aligned title actions.
- **768–1199 px:** sidebar 220 px, page padding 20 px, metric cards become 2×2, lower dashboard panels stack below 560 px, attendance session list sits above the roster.
- **<768 px:** sidebar collapses to a drawer, compact header with menu and user controls, forms become one column, tables become stacked record cards or scroll horizontally with status labels always visible, and the save-attendance action is fixed near the bottom of the viewport.

## 9.8 Documented deviations from the screenshots

The screenshots are the specification. These are the **only** sanctioned
departures from them. Do not add to this list without asking.

**Controls removed from the UI** — no specified behaviour, no backing model, or
they require a delivery channel that is an explicit non-goal:

| Screen | Removed control |
|---|---|
| Students directory | Import |
| Courses & classes | Import timetable |
| Reports | Schedule report |
| Reports | Create custom report |
| Attendance warnings | Contact |
| Top bar (all screens) | Notification bell |
| Settings | The whole Notifications tab |

The Notifications **tab** goes, not only its controls. Its only content was
delivery-dependent preferences, which need a delivery channel that is an
explicit non-goal; with that gone the tab has nothing honest to hold, and a
tab whose body explains why it is empty is worse than one that is not there.
The Profile tab's "Notification preferences" row is a different thing and
stays exactly where the screenshot puts it, reading the live at-risk
threshold rather than the screenshot's literal 75 (section 10.4).

Report **format choice** (PDF / XLSX / CSV) is the opposite case — the model
supports it, so each report card gets a real format selector rather than a
fixed "Generate PDF".

**Surfaces added** because the design cannot work without them:

| Surface | Why |
|---|---|
| Face enrollment capture screen (19th) | `faceConsent.png` ends at "Continue to camera"; nothing follows. Reuses the verification desk camera panel. Captures 5 samples. |
| Session selector on the face verification desk | `AttendanceRecord` is unique per (session, student) and cannot exist without one. |
| "Manage enrolment" panel on course detail | Rosters and enrolled counts have no other origin. Uses existing panel + data-table components. |
| Status-chip button and editable arrival on the register | The screenshot shows the columns but no control that produces their values. |
| Public sign-up screen (20th) and its link on the login page | `login.png` offers sign-in only. The user asked for public self-registration with immediate access, reversing design doc §12.2; design doc §12.3 records the decision. Reuses the login screen's composition; the form creates a Lecturer and never any other role. |

**Screenshots corrected where they contradict themselves:**

| Screenshot | What it shows | What is built, and why |
|---|---|---|
| `settings.png` | Overview highlighted in the sidebar while the breadcrumb reads `Registry / Settings` | Settings highlighted. Every other screenshot highlights the row you are on; matching this one would break the shell's own rule. |
| `settings.png` | "Your account uses university single sign-on." | The wording is kept, with a short development note beside it saying the registry sets passwords directly and the Security tab changes your own — the precedent design doc decision 16 set for the lecturer invitation copy. |

**Seeded magnitudes differ** — see section 8. Layout, tokens, components and
spacing must still match exactly.

A deviation not on this list is a defect.

---

# 10. Attendance domain rules

## 10.1 Status vocabulary

Exactly four statuses, used with these meanings everywhere, in UI and code:

- **Present** — student was present within the accepted arrival window.
- **Late** — student arrived after the defined threshold.
- **Absent** — no valid attendance was recorded.
- **Excused** — absence was approved and documented.

Never invent a fifth status. Never use a synonym in the UI.

## 10.2 Rate formula

```
rate = (present + late) / (total_sessions − excused)
```

This lives in exactly one function in `core/services/attendance_stats.py`. Every percentage in the app — dashboard, student profile, analysis, warnings, reports — calls it. Never recompute a rate inline.

## 10.3 Derived late

On register save, an arrival time later than `session.start_time + policy.late_after_minutes` defaults the status to `LATE`. Staff may override; the override is audited.

## 10.4 Policy, not constants

The at-risk threshold, late window, warning stages and time format live in `SystemPolicy` and are editable in Settings. **Never hard-code 75, never hard-code 10 minutes.** A grep for a bare `75` in attendance logic is a defect.

## 10.5 Register behaviour

- The row checkbox marks **Present** and stamps `arrival_time`: the current time
  when inside the session window, otherwise `session.start_time`. Backfilling a
  past session must never mark a whole class Late.
- The status chip is a **button** opening Present / Late / Absent / Excused, and
  must be reachable and operable by keyboard.
- `arrival_time` and `departure_time` are editable inline.
- The roster paginates at **50** rows with search.
- "Mark all present" applies to the **filtered** roster and must confirm, naming
  the number of students affected.
- One save writes exactly **one** `RegisterSaveAudit` row listing all changed rows.

## 10.6 Audit

Saving a register writes a `RegisterSaveAudit` row with the staff member, timestamp and the rows that changed. Saving must show a visible confirmation naming the record and action, e.g. "Attendance register saved for CSC 214."

## 10.7 Formatting

- Times are **24-hour everywhere**, in UI and exports.
- Dates render `DD Month YYYY` in views and ISO-8601 in exports.

---

# 11. Roles and permissions

Four roles, matching the user types the UI spec names: `ADMIN` (Registry
Administrator), `FACULTY_COORDINATOR`, `TIMETABLE_OFFICER`, `LECTURER`.

Permissions are a **matrix, not a hierarchy**. The authoritative table is
decision 6 in the design doc; it is implemented once in `core/permissions.py`.
Summary:

- **Administrator** — everything, including system policy.
- **Faculty coordinator** — students, analysis, warnings and reports across the
  faculty; read-only on lecturers; cannot create students or lecturers, cannot
  change policy.
- **Timetable officer** — courses and class sessions only, plus Overview.
- **Lecturer** — their own courses, sessions, students, analysis, reports and
  face verification. Nothing else.

Rules:

- Enforce **server-side**, in two layers: the permission matrix decides whether
  the view may be reached at all, and the queryset decides which records are
  visible. Hiding a nav link is presentation, never protection.
- A barred screen returns **403 with an explanation**. The sidebar stays
  identical for every role, exactly as the screenshots show it.
- Use the shared mixin in `core/mixins.py` driven by `core/permissions.py`.
  Never re-implement a check inside a view.
- "Own" scoping means filtered to courses the user is assigned to — applied in
  the queryset, never in the template.
- Every cell of the matrix has a test: the role reaches what it should, and gets
  403 on what it should not.
- There is no student login. Students are records, not users.
- Login is by **university email**, not username.
- Lecturer credentials: an administrator sets an initial password from the
  lecturer profile. No email is sent; in development the invitation is written
  to the server console. The screenshots' invitation and ICT Services copy is
  retained with a short development note beside it.

---

# 12. Facial recognition rules

Facial recognition is an **optional accelerator**. These rules are not negotiable.

1. **Consent first.** No `FaceTemplate` may be created unless an active `FaceConsent` row exists for that student with `explained_confirmed=True`. This is enforced server-side in the service, not only in the UI.
2. **Never the only method.** Manual attendance must work with no camera attached and OpenCV absent. The face engine sits behind an interface in `core/services/face_engine.py` with a `NullFaceEngine` fallback.
3. **No raw portraits as biometric data.** Store only the derived, cropped, aligned 160×160 grayscale patch, Fernet-encrypted, in the database. The encryption key lives in `.env`. Never in the database, never in version control, never in a template.
4. **Revocation is real.** Revoking consent deletes the templates, retrains the recogniser, and logs the action. It must be reachable from the UI.
5. **Failure explains the next step.** A non-match or low-confidence result tells the operator to use Student ID plus manual confirmation. Never a generic error.
6. **Every attempt is logged** to `FaceVerificationLog`, match or not.
7. The verification screen must visibly state: consent recorded before enrolment, fallback method, and retention policy.
8. Camera frames are posted to the server for processing. Never persist an unprocessed frame to disk.
9. **Verification always targets an explicit `ClassSession`.** `AttendanceRecord`
   is unique per (session, student) and cannot exist without one. The desk has a
   session selector; it defaults to the session the operator arrived from
   (`?session=`) and must otherwise be chosen. **Never infer "the live session"** —
   concurrent live sessions are normal.
10. Enrollment capture is its own screen, reusing the verification desk's camera
    panel. It captures **5 samples** per student for LBPH.

---

# 13. Reports rules

- Reports are generated **from saved `AttendanceRecord` rows**, never from client-side table state.
- Report types: daily, weekly, monthly, course, individual student.
- Every generated file carries: institution name, report period, filter scope, generated-by identity and generation timestamp.
- Generation writes a `GeneratedReport` row so the archive reflects reality.
- Formats: PDF (ReportLab), XLSX (openpyxl), CSV (stdlib). Each report card
  carries a real format selector — not a fixed "Generate PDF".
- There is no report scheduling and no custom report builder (section 9.8).
- The preview uses the same table style as the attendance register.
- Report building lives in `core/services/report_builder.py`, returns a data structure, and is unit tested without rendering a file.

---

# 14. Forms and validation

- Use Django `ModelForm`. Do not hand-build `<form>` fields in templates.
- Required fields carry an asterisk and are validated inline.
- Field errors render **below the field**, in direct language.
- The first invalid field receives focus after submission.
- Server errors render in a compact alert at the top of the relevant panel.
- Student ID, registration number and staff ID are unique and validated as such.
- The photograph control uses a circular preview, an upload action and a stated file constraint.
- Photograph upload is **not** consent for facial recognition. Consent is a separate, explicit step.

---

# 15. Interaction states

- **Loading:** skeleton rows inside tables, muted placeholder blocks inside cards. Never replace a whole page with a spinner while the shell and title could remain.
- **Empty:** explain what is missing and offer the next action, e.g. "No students match these filters" with a reset action.
- **Success:** confirmation banner or toast naming the record and the action. It must not disappear before it can be read.
- **Destructive:** archive, delete, revoke consent and issue-warning require a confirmation dialog stating the record identity and the consequence. The confirm action is oxblood.

---

# 16. Accessibility

Non-negotiable, per UI spec §9:

- WCAG 2.2 AA contrast for body text, controls and status text.
- Visible focus states on links, buttons, fields and table menus.
- Semantic headings in page order; one `h1` per page.
- Every icon paired with a label or accessible name.
- **Never colour alone** for attendance status.
- Table headers programmatically associated with cells (`scope`, `headers`).
- Keyboard access to session selection, roster status changes and report filters.
- Descriptive camera-state text for users who cannot use the facial-verification view.
- Explicit consent language and an accessible alternative to facial verification.

---

# 17. Security and privacy

Never commit or expose:

- `SECRET_KEY`
- `FACE_ENCRYPTION_KEY`
- `db.sqlite3`
- `.env`
- Any media file containing a student photograph or face patch

Rules:

- All secrets come from `.env` via `django-environ`. `.env.example` lists every variable with a placeholder.
- `DEBUG` defaults to `False`; the dev `.env` turns it on.
- CSRF protection stays enabled on every POST. Never `@csrf_exempt`.
- Use the ORM. Never build SQL with string formatting.
- Uploaded images are validated for type and size and re-encoded with Pillow before storage.
- `.gitignore` covers `.env`, `db.sqlite3`, `media/`, `__pycache__/`, `.venv/`.
- Face data is accessible only to authorised roles, and every access path is logged.

---

# 18. Code standards

- Type hints on service functions and anything non-obvious.
- Small functions, explicit names, early returns.
- Docstrings on services explaining *why*, not *what*.
- One responsibility per module.
- Constants and limits centralised, not scattered.
- Use `django.utils.timezone`, never naive `datetime.now()`.
- Querysets use `select_related` / `prefetch_related` where a template iterates relations. An N+1 on a directory table is a defect.

Avoid:

- Business logic in templates or views
- Bare `except:` and silent failures
- Copy-pasted components or shell markup
- Unrelated refactors
- Unrequested features
- `print()` for logging — use the `logging` module

---

# 19. Commands and checks

From the project root, with the virtual environment active:

| Command | Purpose |
|---|---|
| `python manage.py check` | Django system checks |
| `python manage.py makemigrations --check --dry-run` | Fails if a model change has no migration |
| `ruff check .` | Lint |
| `ruff format --check .` | Format check |
| `pytest` | Test suite |
| `python manage.py runserver` | Dev server |
| `python manage.py seed_demo` | Load demo data matching the screenshots |

After every implementation run, at minimum: `python manage.py check`, `makemigrations --check`, `ruff check .` and `pytest`.

**Report the exact command output. Never claim a check passed without running it.**

---

# 20. Testing output after implementation

After completing any feature, always share exact test steps:

- The exact commands to run, in order, from a clean checkout.
- The URL path for each screen touched.
- The seeded login credentials to use, and which role to use for which check.
- What the user should see, tied to the screenshot it must match.
- Tell the user to watch the `runserver` terminal, since errors and audit logging appear there.

Do not overcomplicate manual test steps.

---

# 21. When in doubt

1. Keep it small.
2. Look at the screenshot.
3. Check the design doc before inventing a decision.
4. Check library docs before writing an API call.
5. Preserve the layer boundaries.
6. Ask one focused question if it would change what gets built.
7. Save a prompt before coding.
8. Ask if it is good to execute.
9. Implement after confirmation.
10. Run the checks.
11. Share exact test steps.
