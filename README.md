# Smart Student Attendance System

A Django web application used by university registry staff to register students
and lecturers, maintain courses and class sessions, record live class
attendance, analyse participation, issue attendance warnings, generate formal
reports, and optionally verify student identity with consent-based facial
recognition.

**Build status:** build-order step 1 of 10 ("Foundation") is complete. The
project, settings, `StaffUser`, login screen, application shell and design
tokens exist. The nine sidebar destinations route to placeholder pages that use
the real shell and page header; each names the build-order step that delivers
it. No attendance data model exists yet.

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

Then create the database and an administrator account:

```powershell
python manage.py migrate
python manage.py createsuperuser
```

`createsuperuser` prompts for the university email (the login identifier), the
full name and the staff ID, in that order, then the password. Suggested values
that match the screenshots:

| Prompt | Value |
|---|---|
| Email | `amina.mwangi@northbridge.ac.ke` |
| Full name | `Amina Mwangi` |
| Staff ID | `NU-STAFF-0001` |
| Password | your choice |

A superuser is created with `role=ADMIN`, so it reaches every screen.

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
core/
  permissions.py     the four-role permission matrix (design doc decision 6)
  mixins.py          RoleRequiredMixin - the only place a role is checked
  navigation.py      sidebar structure, identical for every role
  context_processors.py   academic context for the shell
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

The design documents that govern the work are `AGENTS.md`,
`docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`,
`Smart Student Attendance System.md` and the screenshots in `UI_Design/`.
