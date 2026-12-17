# Prompt — Foundation, application shell and authentication

**Build order step:** 1 of 10 (design doc §12 — "Foundation").
**Status:** awaiting approval.

---

## 1. Goal

Stand up the Django project and the two things every later step depends on:

1. **The login screen** (`UI_Design/login.png`), authenticating registry staff by
   university email.
2. **The authenticated application shell** — sidebar, top bar, page body, page
   header — implemented **once** in `templates/base/` and extended by every
   later screen, with the design tokens transcribed verbatim into
   `static/css/tokens.css`.

Plus the project scaffolding that makes steps 2–10 boring: settings via
`django-environ`, the `StaffUser` model, the permission matrix in one place,
the shared components the shell needs, the responsive and accessibility
behaviour of the shell, ruff/pytest configuration, and a README that gets a
reviewer from clone to running app.

**Explicitly not in this step:** the real Overview dashboard (metric cards,
trend chart, classes-in-progress) needs `AttendanceRecord` data and arrives at
build-order steps 6–7. This step routes `/overview/` and the other eight nav
destinations to placeholder pages that use the real shell and page header, so
no sidebar link 404s.

---

## 2. Documents read and screenshots viewed

- `AGENTS.md` — whole file; §§6, 7, 9.1–9.7, 11, 14, 16, 17, 18, 19 govern this step.
- `docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`
  — §5 constraints, §7 stack, §8 `accounts`, §9 decisions 3, 4, 5, 6, 16,
  §11 project structure, §12 build order step 1, §13 acceptance.
- `Smart Student Attendance System.md` — §3 (shell), §4.1–4.6 (tokens, type,
  spacing, borders, buttons, chips), §5 (component hierarchy), §6.1 (login),
  §6.2 (dashboard, for the shell around it), §7 (responsive), §8 (states),
  §9 (accessibility), §10 (content and data rules).
- **Screenshots viewed:** `UI_Design/login.png`, `UI_Design/dashboard.png`.

**Library documentation consulted (Context7, `/django/django`, v5.1):**

- Custom user model: `AUTH_USER_MODEL`, subclassing `AbstractUser`,
  `USERNAME_FIELD` must be `unique=True`, custom manager via `BaseUserManager`
  with `normalize_email`.
- `LoginView` — `template_name`, `authentication_form`, `redirect_field_name`
  (`next`), `redirect_authenticated_user`, `LOGIN_REDIRECT_URL`.
- `LogoutView` — **POST only** in Django 5.x. The sign-out control must be a
  form that POSTs, never a link.

Installed version to confirm before coding: `pip show django` must report 5.1.x.

---

## 3. Existing code inspected

None — the repository currently contains only `AGENTS.md`,
`Smart Student Attendance System.md`, `UI_Design/*.png` and the design doc.
Environment verified: Python 3.12.10, pip 26.2.1, no virtual environment,
Django not installed.

---

## 4. Decisions and assumptions

1. **The Django project lives at the current repository root.** `manage.py`,
   `config/`, `apps/`, `core/`, `templates/`, `static/`, `tests/` are created
   beside the existing `AGENTS.md`. The design doc's tree names that root
   `smart_attendance/`; the folder on disk is the one we are in. The folder is
   not renamed.
2. **`django-admin startproject config .`** — settings package is `config`,
   matching design doc §11.
3. **Virtual environment at `.venv`**, git-ignored. Created and used for every
   command in this step.
4. **`StaffUser`** subclasses `AbstractUser`, `USERNAME_FIELD = "email"`
   (unique), `username` removed, `REQUIRED_FIELDS = ["full_name", "staff_id"]`
   so `createsuperuser` works before the seed command exists.
   `department` FK is declared **nullable** now and pointed at
   `academics.Department` in step 2 — to avoid a cross-app dependency on an app
   that does not yet exist, this step omits the field entirely and step 2 adds
   it by migration. Role choices: `ADMIN`, `FACULTY_COORDINATOR`,
   `TIMETABLE_OFFICER`, `LECTURER`.
5. **The permission matrix is written now**, in `core/permissions.py`, as data
   (screen-area key → set of allowed roles, plus an "own-scoped" marker),
   transcribed from design doc decision 6, with `core/mixins.py` enforcing it
   and a 403 template that explains the refusal. Later steps consume it; none
   re-implement it. Writing it now is what stops step 3 inventing its own.
6. **Sidebar footer academic context** comes from a single context processor,
   `core.context_processors.shell_context`. `AcademicYear`, `Semester` and
   `SystemPolicy` do not exist until step 2, so this step returns documented
   constants ("Academic Year 2026/27", "Semester I · Registrar's Office",
   institution "Northbridge University"). Step 2 replaces the body of that one
   function with DB reads. No template changes in step 2.
7. **"Forgot password?" stays on the login screen** (it is not on the §9.8
   removal list) and links to a static page explaining that registry staff
   passwords are reset by an administrator from the lecturer profile — the only
   behaviour consistent with design doc decision 16, which rules out email
   delivery. No Django password-reset email flow is wired up.
8. **The notification bell is omitted** from the top bar per AGENTS.md §9.8.
   The vertical divider that separated it from the identity block goes with it;
   the identity block keeps its position at the right edge.
9. **Dates and times are rendered by template filters**, not by Django's
   locale formatting: `core/templatetags/format_tags.py` provides
   `academic_date` (`DD Month YYYY`) and `clock` (24-hour `HH:MM`).
   Django 5.x always localizes `{{ value|date }}`, so relying on the
   `DATE_FORMAT` setting would silently produce the wrong format.
   Timezone `Africa/Nairobi` (the login screenshot reads "Nairobi Campus"),
   `USE_TZ = True`.
10. **Only the components this step uses are built**: `page_header`, `panel`,
    `form_field`, `form_footer`, `empty_state`. The remaining seven from
    AGENTS.md §9.5 are built when the screen that first needs them is built,
    rather than guessed at now.
11. **HTMX is vendored** to `static/vendor/htmx.min.js` in this step (one
    download), so no later step needs the network. It is loaded by the shell
    but not yet used.
12. **Fonts** load from Google Fonts with a local fallback stack
    (`Libre Baskerville, Georgia, serif` / `DM Sans, Segoe UI, system-ui,
    sans-serif`), per design doc §7. The app is legible with no network.
13. **`git init`** is run and a `.gitignore` created covering `.env`,
    `db.sqlite3`, `media/`, `__pycache__/`, `.venv/`. No commit is made unless
    asked.

---

## 5. Files likely to change

Everything is new.

```text
manage.py
requirements.txt
pyproject.toml                  # ruff + pytest-django config
pytest.ini                      # or [tool.pytest.ini_options] in pyproject
.env.example
.env                            # dev only, git-ignored, DEBUG=True
.gitignore
README.md
config/__init__.py settings.py urls.py wsgi.py asgi.py
apps/__init__.py
apps/accounts/__init__.py apps.py models.py managers.py admin.py forms.py
                 views.py urls.py migrations/0001_initial.py
core/__init__.py permissions.py mixins.py context_processors.py
core/templatetags/__init__.py format_tags.py
templates/base/shell.html            # sidebar + top bar + body
templates/base/_sidebar.html _topbar.html _icons.html
templates/base/403.html 404.html 500.html
templates/components/page_header.html panel.html form_field.html
                     form_footer.html empty_state.html
templates/accounts/login.html password_help.html
templates/placeholder.html           # used by the eight not-yet-built screens
static/css/tokens.css
static/css/app.css
static/js/shell.js                   # mobile drawer toggle only
static/vendor/htmx.min.js
tests/__init__.py conftest.py test_auth.py test_permissions_matrix.py
      test_shell.py test_tokens.py
```

---

## 6. Implementation requirements

### 6.1 Project and settings

- `requirements.txt` pinned to the design doc §7 stack. This step installs only
  what it needs — `Django~=5.1.0`, `django-environ`, `pytest`, `pytest-django`,
  `ruff`. Pillow, opencv-contrib-python, cryptography, ReportLab and openpyxl
  are listed in `requirements.txt` with their pins but may be installed now;
  do not import them anywhere yet.
- `config/settings.py` reads `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` and
  `FACE_ENCRYPTION_KEY` via `django-environ`. `DEBUG` defaults to `False`;
  the dev `.env` sets it `True` (AGENTS.md §17).
- `.env.example` lists every variable with a placeholder and a one-line comment,
  including `FACE_ENCRYPTION_KEY` even though step 9 is the first consumer.
- `AUTH_USER_MODEL = "accounts.StaffUser"`, set **before** the first migration.
- `LOGIN_URL = "login"`, `LOGIN_REDIRECT_URL = "overview"`,
  `LOGOUT_REDIRECT_URL = "login"`.
- `TIME_ZONE = "Africa/Nairobi"`, `USE_TZ = True`.
- Templates: `DIRS = [BASE_DIR / "templates"]`, `APP_DIRS = True`, with
  `core.context_processors.shell_context` added.
- Static: `STATICFILES_DIRS = [BASE_DIR / "static"]`, `STATIC_ROOT` set,
  `MEDIA_ROOT = BASE_DIR / "media"` for later steps.
- Password validators left at Django's defaults.

### 6.2 `StaffUser`

- `AbstractUser` subclass; `username = None`; `email` unique, the login
  identifier; `staff_id` unique; `full_name`; `title`; `phone`; `role` with the
  four choices, default `LECTURER`; `is_active`.
- `StaffUserManager(BaseUserManager)` with `create_user` and `create_superuser`
  that normalize the email, require it, and set `role=ADMIN` plus
  `is_staff`/`is_superuser` for superusers.
- `initials` property (for the top-bar avatar) and `__str__` returning
  `full_name`.
- Registered in `apps/accounts/admin.py` with a `UserAdmin` subclass whose
  fieldsets reflect the real fields (the default `UserAdmin` references
  `username` and will error otherwise).

### 6.3 Permission matrix

- `core/permissions.py` holds the decision-6 table as module-level data:
  each screen-area key maps to the roles allowed and whether access is
  own-scoped. Public helpers: `can_access(user, area) -> bool` and
  `is_own_scoped(user, area) -> bool`. Type-hinted, no Django request objects.
- `core/mixins.py` provides `RoleRequiredMixin` (login required + `can_access`,
  otherwise render `templates/base/403.html` with HTTP 403 and a sentence
  saying which role is required and who to ask). Views never re-check by hand.
- The sidebar renders **identically for every role** (AGENTS.md §11). Links are
  not hidden.

### 6.4 Login screen — `UI_Design/login.png`

Full-height two-column composition, no shell.

- **Left column, ~51% width**, `--navy-900` with a subtle darker-to-lighter
  vertical gradient and large, very low-contrast concentric arc shapes in the
  lower right (pure CSS, no image asset). Content inset ~124 px from the left:
  - Brand lockup: gold shield with an "N" monogram (inline SVG, `--gold-500`),
    beside "NORTHBRIDGE UNIVERSITY" in Libre Baskerville ~17 px, letter-spaced,
    white, with "REGISTRY & ACADEMIC AFFAIRS" beneath it in DM Sans ~10 px,
    letter-spaced, pale blue-white.
  - Institutional statement, vertically centred: Libre Baskerville ~46 px /
    1.22 line-height, white, three lines — "Every class." / "Every student." /
    "Accounted for." Supporting copy below in DM Sans 13 px, ~1.6 line-height,
    muted pale blue, two lines, max-width ~400 px.
  - Footer at the bottom inset: "Northbridge University · Nairobi Campus",
    DM Sans 11 px, muted pale blue.
- **Right column**, `--canvas-100`, form block ~400 px wide, vertically and
  horizontally centred:
  - Eyebrow "STAFF ACCESS" — DM Sans 10 px, 700, uppercase, ~0.12em tracking,
    `--oxblood-600`.
  - Title "Sign in to Registry" — Libre Baskerville 26 px, `--navy-900`.
  - Supporting line — DM Sans 12 px, `--muted-600`.
  - "University email" and "Password" fields via the `form_field` component:
    label DM Sans 13 px/600 `--ink-900`, input `--paper-0`, 1 px `--line-200`,
    5 px radius, 40 px high, 12 px text, full width, `space-5` between fields.
  - Row: "Remember me" checkbox + label (12 px) on the left, "Forgot password?"
    link in `--oxblood-600` 12 px/600 on the right.
  - Primary button "Sign in securely" — full width, `--navy-900`, white,
    12 px/700, 5 px radius, ~42 px high.
  - Two centred footer lines, DM Sans 11 px `--muted-600`: "Access is monitored
    and protected by university policy." and "© 2026 Northbridge University".
- Behaviour: `LoginView` with `authentication_form` = a subclass of
  `AuthenticationForm` whose username field is relabelled "University email",
  typed `email`, with `autocomplete="username"` and autofocus.
  `redirect_authenticated_user = True`. "Remember me" unchecked sets
  `request.session.set_expiry(0)`; checked leaves the configured age.
- Errors: a failed sign-in renders a compact alert at the top of the form panel
  (UI spec §8) reading "That email and password do not match a staff account."
  Field errors render below their field. The first invalid field takes focus.
- Below 768 px the left column is hidden and the form fills the viewport.

### 6.5 Application shell — the sidebar and top bar in `UI_Design/dashboard.png`

- **Sidebar** 250 px, `--navy-900`, `position: fixed`, full height, body scrolls
  independently.
  - Identity block: gold shield mark, "NORTHBRIDGE" Libre Baskerville ~17 px/700
    white, "UNIVERSITY REGISTRY" DM Sans ~10 px letter-spaced pale blue beneath.
    A 1 px low-opacity white divider sits below the block.
  - Group labels "WORKSPACE", "INSIGHTS", "ADMINISTRATION": DM Sans 10 px/600,
    uppercase, ~0.1em tracking, muted pale blue, `space-4` above, `space-2` below.
  - Nav items: inline-SVG glyph + label, DM Sans 13 px, 11 px vertical padding,
    pale blue-white text, rounded 5 px, full width inside `space-3` side inset.
    Hover lightens to `--navy-800`.
  - **Active item** is a full-width white inset row: `--paper-0` background,
    `--navy-900` text, weight 600 — not a coloured text state.
    Marked `aria-current="page"`.
  - Items, in order: Workspace — Overview, Students, Lecturers,
    Courses & classes, Attendance. Insights — Analysis, Reports.
    Administration — Face verification, Settings.
  - Footer pinned to the bottom above a divider: "Academic Year 2026/27" and
    "Semester I · Registrar's Office", DM Sans 11 px, muted pale blue,
    from the context processor.
- **Top bar** 72 px, `--paper-0`, 1 px `--line-200` bottom border.
  - Left: breadcrumb "Registry / Overview", DM Sans 13 px `--muted-600`, with
    the current section in `--ink-900`/600. Marked up as `nav[aria-label]`.
  - Right: identity block — 34 px circular avatar with initials (pale blue
    surface, `--blue-700` text, 12 px/700), name DM Sans 13 px/600
    `--ink-900`, role DM Sans 11 px `--muted-600` beneath. No notification bell
    (§9.8). The name is a button opening a small menu whose only item is a
    **sign-out form that POSTs** to `LogoutView`.
- **Page body**: `--canvas-100`, 31 px horizontal padding, `space-6` top padding.
- **Page header component** — eyebrow (DM Sans 11 px/700, uppercase, ~0.1em
  tracking, `--oxblood-600`), serif title (Libre Baskerville 28 px,
  `--navy-900`, the page's single `h1`), supporting sentence (DM Sans 13 px,
  `--muted-600`), optional right-aligned primary action.
- **Placeholder pages** for Students, Lecturers, Courses & classes, Attendance,
  Analysis, Reports, Face verification, Settings and Overview: real shell, real
  page header with that screen's eyebrow/title/supporting sentence, and an
  `empty_state` panel naming the build-order step that delivers the screen.

### 6.6 Tokens, CSS and responsive

- `static/css/tokens.css` holds the twelve colour tokens and the seven spacing
  tokens from AGENTS.md §9.1 **verbatim**, plus radius, control-height, font
  stack and font-size custom properties.
  **No raw hex value and no raw px spacing value appears in any other file.**
  Hand-written CSS only; no framework, no build step.
- `static/css/app.css` carries the shell, login, buttons (primary, secondary,
  gold, danger per UI spec §4.5), form controls, panels and the three
  breakpoints:
  - **≥1200 px** — 250 px sidebar, right-aligned title actions.
  - **768–1199 px** — sidebar 220 px, page padding 20 px.
  - **<768 px** — sidebar becomes an off-canvas drawer behind a labelled menu
    button in a compact header; forms single-column.
- `static/js/shell.js` — the drawer toggle only: `aria-expanded` kept in sync,
  Escape closes, focus moves into the drawer on open and back to the button on
  close. No other JavaScript in this step.

### 6.7 Accessibility (UI spec §9, AGENTS.md §16)

- One `h1` per page, from the page-header component; headings in document order.
- Visible focus rings on every link, button, field and menu — a 2 px outline
  with offset, never `outline: none` without a replacement.
- Every sidebar glyph is `aria-hidden` and paired with its visible text label;
  icon-only controls carry an accessible name.
- `nav` landmarks for the sidebar and breadcrumb; `main` wraps the page body;
  a "Skip to main content" link is the first focusable element.
- WCAG 2.2 AA contrast verified for body text, muted text on both white and
  navy, and the oxblood eyebrow on `--canvas-100`.
- The drawer is reachable and dismissible by keyboard.

### 6.8 Security and privacy (AGENTS.md §17)

- All secrets from `.env` via `django-environ`; `.env.example` is the committed
  reference; `.env`, `db.sqlite3`, `media/`, `__pycache__/`, `.venv/` are
  git-ignored.
- `DEBUG` defaults to `False`.
- CSRF protection on every POST, including sign-out. No `@csrf_exempt`.
- `SESSION_COOKIE_HTTPONLY` and `X_FRAME_OPTIONS` at Django's secure defaults;
  `SECURE_*` production flags enabled only when `DEBUG` is `False`.
- No secret, key or password is written into a template, a fixture or the README.

### 6.9 Code standards (AGENTS.md §18)

- Type hints on `core/permissions.py`, the manager and the context processor.
- Views stay thin; nothing in this step computes a user-visible number.
- `logging` module, never `print()`.
- `django.utils.timezone`, never naive `datetime.now()`.
- No shell markup copied into a page template — `templates/base/shell.html` is
  extended, never duplicated.

---

## 7. Acceptance criteria

1. `python manage.py runserver` starts clean; `/` redirects an anonymous
   visitor to the login screen and an authenticated one to `/overview/`.
2. The login screen placed beside `UI_Design/login.png` at 1440 px matches:
   two columns at ~51/49, the navy panel with crest lockup, three-line serif
   headline and campus footer, and the right-hand form with the oxblood
   eyebrow, serif heading, two fields, remember-me row, full-width navy button
   and two footer lines.
3. Signing in with a valid staff email and password reaches `/overview/`;
   an invalid attempt redisplays the form with the alert at the top of the
   panel and no stack trace.
4. Every authenticated page renders the shell beside `UI_Design/dashboard.png`:
   250 px navy sidebar with the three labelled groups in the specified order,
   a **white full-width inset active row**, the academic-year footer, and a
   72 px white top bar with breadcrumb left and identity block right.
5. The sidebar is identical for all four roles. A role denied an area gets a
   403 page that explains the refusal, never a hidden link.
6. `tokens.css` contains all twelve colour tokens and seven spacing tokens at
   their specified values, and no other CSS file contains a raw hex colour.
7. At 1100 px the sidebar is 220 px and page padding 20 px; below 768 px the
   sidebar is a keyboard-operable drawer and the login left panel is hidden.
8. Keyboard only: skip link → sidebar → breadcrumb → identity menu → sign out,
   with a visible focus state at every stop.
9. Sign-out works and is a POST. A GET to the logout URL does not sign the user
   out.
10. `python manage.py check`, `makemigrations --check --dry-run`,
    `ruff check .`, `ruff format --check .` and `pytest` are all clean.

**Tests written in this step**

- `StaffUser` is created and authenticated by email; `create_superuser` sets
  `role=ADMIN`, `is_staff`, `is_superuser`.
- Login page renders 200; valid credentials redirect to `/overview/`; invalid
  credentials return 200 with an error and no session.
- Anonymous access to `/overview/` redirects to the login URL with `?next=`.
- Logout rejects GET and succeeds on POST.
- The permission matrix returns the design doc's decision-6 answer for every
  (role, area) pair — table-driven over all four roles and all fifteen areas.
- `tokens.css` defines each required token at its exact value, and `app.css`
  contains no `#rrggbb` literal.

---

## 8. Checks to run

From the project root with `.venv` active, reporting exact output:

```
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

---

## 9. Exact manual test steps after implementation

```powershell
cd "c:\Users\munga\Downloads\Smart Sudent Attendant System"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
#   paste the value into SECRET_KEY in .env, and set DEBUG=True
python manage.py migrate
python manage.py createsuperuser
#   email: amina.mwangi@northbridge.ac.ke
#   full name: Amina Mwangi
#   staff ID: NU-STAFF-0001
#   password: your choice
python manage.py runserver
```

Then, in a browser at **1440 px wide**:

1. Open `http://127.0.0.1:8000/` — you are redirected to
   `http://127.0.0.1:8000/login/`. Compare the page with
   `UI_Design/login.png`.
2. Submit a wrong password — the form redisplays with the alert at the top of
   the panel; you stay signed out.
3. Sign in with the superuser you created — you land on
   `http://127.0.0.1:8000/overview/`. Compare the sidebar and top bar with
   `UI_Design/dashboard.png`. The page body shows the Overview page header and
   a panel saying the dashboard arrives with build-order step 7.
4. Click each of the nine sidebar links — each loads, the clicked item becomes
   the white inset active row, and the breadcrumb's second segment changes.
5. Press Tab from the top of the page — the skip link appears first, and every
   subsequent stop shows a visible focus ring. Reach the identity menu with the
   keyboard, open it, and sign out with Enter.
6. Narrow the window to ~1100 px — the sidebar becomes 220 px and the page
   padding tightens. Narrow to ~600 px — the sidebar collapses into a drawer;
   open it with the menu button, close it with Escape.
7. Visit `http://127.0.0.1:8000/admin/` and confirm `StaffUser` is listed and
   editable.

Watch the terminal running `runserver` — errors and request logging appear
there.
