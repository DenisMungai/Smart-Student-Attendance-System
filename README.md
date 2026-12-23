# Smart Student Attendance System

A Django web application used by university registry staff to register students
and lecturers, maintain courses and class sessions, record live class
attendance, analyse participation, issue attendance warnings, generate formal
reports, and optionally verify student identity with consent-based facial
recognition.

**Build status: complete.** All ten build-order steps are delivered and all 19
surfaces are real — the 18 screens in `UI_Design/` plus the face enrollment
capture screen. Nothing routes to a placeholder.

---

## From clone to running app, in five commands

Windows PowerShell, from the project root. Each line is one command to paste.

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
```

```powershell
pip install -r requirements.txt
```

```powershell
python -c "from django.core.management.utils import get_random_secret_key as k; from cryptography.fernet import Fernet as f; open('.env','w').write(f'SECRET_KEY={k()}\nDEBUG=True\nALLOWED_HOSTS=127.0.0.1,localhost\nFACE_ENCRYPTION_KEY={f.generate_key().decode()}\n')"
```

```powershell
python manage.py migrate; python manage.py seed_demo
```

```powershell
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. `seed_demo` prints the password for the seeded
accounts on its last line — sign in as `amina.mwangi@northbridge.ac.ke`.

The third command writes a `.env` holding two freshly generated keys. No secret
is committed and none is printed above; `.env` is git-ignored, and
`.env.example` is the committed reference for what belongs in it. On macOS or
Linux the only difference is the second half of the first line:
`source .venv/bin/activate`.

`seed_demo` is idempotent — running it twice creates nothing the second time —
and `--password` only sets passwords for accounts the run **creates**. On an
existing database the seeded staff keep their original password; delete
`db.sqlite3` and re-migrate for a known one.

### Seeded accounts

| Account | Staff ID | Role |
|---|---|---|
| `amina.mwangi@northbridge.ac.ke` | `ADM-0012` | Registry Administrator |
| `e.mwangi@northbridge.ac.ke` | `LEC-0086` | Lecturer |
| `w.njoroge@northbridge.ac.ke` | `LEC-0112` | Lecturer |
| `p.achieng@northbridge.ac.ke` | `LEC-0034` | Lecturer |
| `s.kamau@northbridge.ac.ke` | `FAC-0007` | Faculty Coordinator |
| `j.barasa@northbridge.ac.ke` | `TTO-0003` | Timetable Officer |

Amina Mwangi is `role=ADMIN` and a superuser, so she reaches every screen and
the Django admin. The demo intake is 60 students, 6 courses, 4 lecturers, 3
departments and two weeks of sessions. The four students in
`UI_Design/students.png` are seeded exactly: Joyce Muthoni `STU-2023-0148`,
Daniel Kiptoo `STU-2024-0286`, Anne Njeri `STU-2022-0031` and Owen Maina
`STU-2025-0452`. No photographs are seeded; `media/` is git-ignored.

### How someone without an account gets one

**There is no sign-up page, and that is deliberate** — a public registration
route on an attendance system would let anyone create a staff account. Accounts
are issued by a Registry Administrator:

- **Lecturers** — **Lecturers → Add lecturer** (`lecturerRegister.png`).
- **Any role**, including a second administrator — **Settings → Staff → Add a
  staff member**. An administrator may be created without a department; a
  lecturer may not.

Either way the account is created with an *unusable* password and flagged
`must_change_password`, so it reads "Pending reset" until its owner chooses
their own. No email is sent — delivery is an explicit non-goal — so the
invitation is written to the `runserver` console instead. The administrator
then sets a first password (from the lecturer profile, or the Staff tab's
**Manage** menu), tells the person directly, and they change it at
**Settings → Security**, which clears the flag.

Forgotten passwords work the same way: `/password-help/` explains that an
administrator resets it. There is no self-service email reset.

**Students never get accounts.** They are records, not users.

To create the very first account on a fresh database,
`python manage.py createsuperuser` prompts for the university email (the login
identifier), the full name and the staff ID, in that order, then the password.

---

## Requirements

- Python 3.12
- No Node, npm, or any JavaScript build step. The CSS is hand-written and HTMX
  is vendored locally.

---

## Checks

Run from the project root with `.venv` active. All five must pass.

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

---

## The 19 surfaces

| Screen | Path | Screenshot |
|---|---|---|
| Sign in | `/login/` | `login.png` |
| Overview | `/overview/` | `dashboard.png` |
| Students directory | `/students/` | `students.png` |
| Register student | `/students/register/` | `register.png` |
| Student profile | `/students/<id>/` | `studentProfile.png` |
| Lecturers directory | `/lecturers/` | `lecturers.png` |
| Add lecturer | `/lecturers/add/` | `lecturerRegister.png` |
| Lecturer profile | `/lecturers/<staff-id>/` | `lecturerProfile.png` |
| Courses & classes | `/courses/` | `courses.png` |
| Create course | `/courses/add/` | `courseCreate.png` |
| Course detail | `/courses/<code>/` | — |
| Attendance register | `/attendance/` | `attendance.png` |
| Attendance analysis | `/analysis/` | `analytics.png` |
| Attendance warnings | `/analysis/warnings/` | `warnings.png` |
| Reports centre | `/reports/` | `reports.png` |
| Report preview | `/reports/<id>/` | `reportPreview.png` |
| Face verification desk | `/face-verification/` | `facial.png` |
| Face consent | `/students/<id>/consent/` | `faceConsent.png` |
| Face enrollment capture | `/students/<id>/consent/capture/` | — (added surface) |
| Settings | `/settings/` | `settings.png` |

---

## Roles and access

Four roles: `ADMIN`, `FACULTY_COORDINATOR`, `TIMETABLE_OFFICER`, `LECTURER`.
Permissions are a matrix, not a hierarchy, implemented once in
`core/permissions.py` and enforced by `core/mixins.RoleRequiredMixin`.

The sidebar renders identically for every role. A role that may not open a
screen receives a 403 that names the roles permitted there and who to ask.
Hiding a link is presentation, never protection.

There is no student login: students are records, not users. Staff sign in with
their university email, not a username.

---

## Settings and the attendance policy

`/settings/` is a tabbed panel with three tabs, each a URL (`?tab=security`)
rather than a JavaScript widget, so the screen works with scripting off and
every tab has an address a keyboard user can reach.

- **Profile** — the signed-in staff member's own name, email and telephone.
  Role and staff ID are shown and are not editable by their owner.
- **Security** — change your own password. The current one is required, the
  project's `AUTH_PASSWORD_VALIDATORS` decide what is strong enough, and the
  session is re-authenticated so a save does not sign you out.
- **System** — the attendance policy itself. **Administrator only**, enforced
  in the view and not merely by hiding the tab.
- **Staff** — every staff account, of every role, with search and a role
  filter. Create an account of any of the four roles, set its first password
  and deactivate it. **Administrator only**, by the same `lecturers.manage`
  cell that guards lecturer creation.

`SystemPolicy` is the single home for the at-risk threshold, the late window
and the three warning stages. **A bare `75` in attendance logic is a defect.**
Raising the at-risk threshold in the System tab raises the at-risk count on the
analysis screen and lengthens the warnings list; changing the institution name
changes the sidebar wordmark on the next page. There is deliberately no
time-format setting: time is 24-hour everywhere, in the UI and in exports.

---

## Project layout

```text
manage.py
config/              settings, urls, wsgi, asgi
apps/accounts/       StaffUser, login, lecturer screens, Settings screens
apps/academics/      Department, Programme, AcademicYear, Semester, Course,
                     ClassSession, Enrollment, seed_demo
apps/students/       Student, directory/registration/profile
apps/attendance/     AttendanceRecord, RegisterSaveAudit, AttendanceWarning
apps/faces/          FaceConsent, FaceTemplate, FaceVerificationLog
apps/reports/        GeneratedReport, reports centre, preview, archive
apps/policy/         SystemPolicy singleton and the form the System tab posts
core/
  permissions.py     the four-role permission matrix (design doc decision 6)
  mixins.py          RoleRequiredMixin - the only place a role is checked
  navigation.py      sidebar structure, identical for every role
  forms.py           focus the first invalid field after a failed submission
  context_processors.py   academic context for the shell
  services/          every computation a user sees a number from
  templatetags/      academic_date and clock filters; chip/meter helpers
templates/
  base/              shell.html, _sidebar.html, _topbar.html, 403/404/500
  components/        page_header, panel, data_table, table_toolbar, status_chip,
                     person_cell, metric_card, meter_row, form_field,
                     form_footer, empty_state, confirm_dialog
  students/ lecturers/ courses/ attendance/ analysis/ reports/ faces/ settings/
static/
  css/tokens.css     the only file that may hold a raw hex or a raw px value
  css/app.css        shell, login, buttons, forms, tables, chips, meters, charts
  js/shell.js        mobile drawer, identity menu, toolbar submit-on-change
  vendor/htmx.min.js vendored; no build step
media/               uploaded photographs; git-ignored, served only when DEBUG
tests/
```

### Layering

Views stay thin: they parse the request, call a service and render. Anything
that computes a number a user sees belongs in `core/services/` and is unit
tested without HTTP. Templates display; they do not calculate.

### The shell

`templates/base/shell.html` is the only place the sidebar and top bar are
written. Page templates extend it. Copying shell markup into a page template is
a defect.

### Design tokens

`static/css/tokens.css` is the only file in the project that may contain a raw
hex colour or a raw px value. Everything else references the custom properties
it defines. `tests/test_tokens.py` and `tests/test_responsive.py` enforce it.

---

## Responsive and accessibility

UI spec section 7 names three widths and the stylesheet declares exactly three:
1200 px and above, 768–1199 px, and below 768 px. There is no JavaScript
layout, so the whole of the responsive behaviour lives in `app.css`.
`tests/test_responsive.py` parses the stylesheet and asserts that every
multi-column layout the 19 surfaces use reaches a single column by 375 px, that
no fourth breakpoint has crept in, and that the three behaviours the spec names
by hand — the sidebar drawer, the session list above the roster, and a save
action within thumb reach — are declared.

`tests/test_accessibility.py` renders all 19 surfaces and asserts one `h1` per
screen with no level skipped, a caption and a `scope` on every table header,
readable text in every status chip, an accessible name on every control, a
named landmark for every `<nav>`, and that nothing removes a focus outline.
Contrast is computed against `tokens.css` with the WCAG 2.2 formula rather than
eyeballed.

Two token pairs fall short of 4.5:1 and are named in that file rather than
quietly edited away, because both involve a colour transcribed verbatim from UI
spec 4.1:

- `--muted-600` on `--canvas-100` measures 4.46:1. The same text on
  `--paper-0` is 4.83:1, so only helper text sitting directly on the page
  background is affected.
- `--amber-700` on the amber chip surface measures 3.28:1, and reaches only
  3.70:1 even on pure white, so no choice of surface can carry it to 4.5:1. It
  clears the 3:1 AA asks of large text and UI components, and the chip always
  carries the word "Late" as well as the colour.

---

## Student records and privacy

Archiving a student sets `status=ARCHIVED` and keeps every field, including the
attendance history. Nothing in the application deletes a student, and an
archived record can be returned to the directory from its profile.

Uploaded photographs are validated for type and size, then opened, stripped of
EXIF, cropped square, resized to 512 px and written out again as a fresh JPEG
by `core/services/images.py`. The bytes on disk are never the bytes uploaded.
**Uploading a photograph is not consent to facial recognition** — consent is a
separate, explicit step.

Facial recognition is an optional accelerator and is never the only method:
manual attendance works with no camera attached and OpenCV absent. No raw
portrait is stored as biometric data — only a derived 160×160 grayscale patch,
Fernet-encrypted, with the key in `.env`. Revoking consent deletes the
templates, retrains the recogniser and logs the action.

---

## Environment variables

Every variable is listed with a placeholder and a comment in `.env.example`,
which is the committed reference. `.env` itself is git-ignored and must never
be committed.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Django cryptographic signing key |
| `DEBUG` | Defaults to `False`; set `True` only in development |
| `ALLOWED_HOSTS` | Comma-separated hostnames this instance serves |
| `FACE_ENCRYPTION_KEY` | Fernet key for face templates at rest |
| `SEED_DEMO_PASSWORD` | Optional: the password `seed_demo` gives new accounts |

---

The design documents that govern the work are `AGENTS.md`,
`docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`,
`Smart Student Attendance System.md` and the screenshots in `UI_Design/`.
