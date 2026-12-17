# Smart Student Attendance System

A Django web application used by university registry staff to register students
and lecturers, maintain courses and class sessions, record live class
attendance, analyse participation, issue attendance warnings, generate formal
reports, and optionally verify student identity with consent-based facial
recognition.

**Build status:** build-order steps 1-2 of 10 are complete. Step 1
("Foundation") delivered the project, settings, `StaffUser`, login screen,
application shell and design tokens. Step 2 ("Reference data") added the
`academics` and `policy` apps, the `StaffUser.department` FK and the
`seed_demo` command, so the shell's wordmark and academic footer now read the
database rather than constants. The nine sidebar destinations still route to
placeholder pages, each naming the build-order step that delivers it. No
attendance data model exists yet.

---

## Requirements

- Python 3.12
- No Node, npm, or any JavaScript build step. The CSS is hand-written and HTMX
  is vendored locally.

---

## From clone to running app

```powershell
cd "path\to\Smart Sudent Attendant System"

python -m venv .venv
.\.venv\Scripts\Activate.ps1

pip install -r requirements.txt

copy .env.example .env
```

Generate a secret key and paste it into `.env`:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Edit `.env` and set:

- `SECRET_KEY` to the value you just generated
- `DEBUG=True` for local development

Then create the database and load the demo data:

```powershell
python manage.py migrate
python manage.py seed_demo
```

`seed_demo` creates the reference data and seven staff accounts whose names and
staff IDs match the screenshots, then prints the password to sign in with. It
is idempotent — running it twice creates nothing the second time.

| Account | Staff ID | Role |
|---|---|---|
| `amina.mwangi@northbridge.ac.ke` | `ADM-0012` | Registry Administrator |
| `e.mwangi@northbridge.ac.ke` | `LEC-0086` | Lecturer |
| `w.njoroge@northbridge.ac.ke` | `LEC-0112` | Lecturer |
| `p.achieng@northbridge.ac.ke` | `LEC-0034` | Lecturer |
| `s.kamau@northbridge.ac.ke` | `FAC-0007` | Faculty Coordinator |
| `j.barasa@northbridge.ac.ke` | `TTO-0003` | Timetable Officer |

Amina Mwangi is `role=ADMIN` and a superuser, so she reaches every screen and
the Django admin. Set your own password with `--password`, or the
`SEED_DEMO_PASSWORD` environment variable.

To create an account by hand instead, `python manage.py createsuperuser`
prompts for the university email (the login identifier), the full name and the
staff ID, in that order, then the password.

Run the server:

```powershell
python manage.py runserver
```

Open <http://127.0.0.1:8000/>. Errors and access refusals are logged to the
terminal running `runserver`.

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
| `FACE_ENCRYPTION_KEY` | Fernet key for face templates at rest (first used at step 9) |

---

## Project layout

```text
manage.py
config/              settings, urls, wsgi, asgi
apps/accounts/       StaffUser, its manager, admin, login views
apps/academics/      Department, Programme, AcademicYear, Semester, seed_demo
apps/policy/         SystemPolicy singleton: thresholds, warning stages
core/
  permissions.py     the four-role permission matrix (design doc decision 6)
  mixins.py          RoleRequiredMixin - the only place a role is checked
  navigation.py      sidebar structure, identical for every role
  context_processors.py   academic context for the shell
  services/academic_calendar.py   current year/semester, shell labels
  views.py           placeholder destinations for the nine nav links
  templatetags/      academic_date and clock filters
templates/
  base/              shell.html, _sidebar.html, _topbar.html, _icons.html, 403/404/500
  components/        page_header, panel, form_field, form_footer, empty_state
  accounts/          login.html, password_help.html
  placeholder.html
static/
  css/tokens.css     the twelve colour and seven spacing tokens, verbatim
  css/app.css        shell, login, buttons, forms, panels, breakpoints
  js/shell.js        mobile drawer and identity menu only
  vendor/htmx.min.js vendored, loaded by the shell, not yet used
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
it defines. `tests/test_tokens.py` enforces this.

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

## Checks

Run from the project root with `.venv` active:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

---

## Not in this step

The Overview dashboard's metric cards, trend chart and classes-in-progress
panel need `AttendanceRecord` data and arrive at build-order steps 6-7. The
other eight screens arrive at the steps their placeholder pages name.

`Course`, `ClassSession` and `Enrollment` belong to `academics` but arrive at
step 5, once there are students to enrol. The Settings screen that edits
`SystemPolicy` arrives at step 10; until then the policy is editable through
the Django admin. `seed_demo` grows at steps 3 and 5 rather than being joined
by further seed commands.

### Attendance policy, not constants

`SystemPolicy` is the single home for the at-risk threshold (75), the late
window (10 minutes) and the three warning stages. A bare `75` in attendance
logic is a defect. There is deliberately no time-format setting: time is
24-hour everywhere, in the UI and in exports.

The design documents that govern the work are `AGENTS.md`,
`docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`,
`Smart Student Attendance System.md` and the screenshots in `UI_Design/`.
