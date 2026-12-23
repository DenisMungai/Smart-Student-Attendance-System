# Public sign-up from the login screen

## Goal

Give the login screen a **Create an account** option so a new user can register
themselves and sign in immediately, without an administrator.

This reverses an earlier decision. Design doc §12.2 records: *"The user asked
for a way to create new accounts from the UI and chose **admin-only** over a
public sign-up page. Nothing below opens a public route."* The user has now
chosen the opposite — a public registration form granting **immediate access**
— after being shown that choice and its consequence. The design doc and
`AGENTS.md` §9.8 are updated here so neither keeps contradicting the build.

## Documents read and screenshots viewed

- `AGENTS.md` — §2 canonical sources, §6 layers, §9.3–9.5 page header /
  typography / components, §9.8 documented deviations, §11 roles and
  permissions, §14 forms and validation, §16 accessibility, §17 security,
  §19 checks.
- `docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`
  — §3 non-goals, decision 6 (permission matrix), decision 16 (no email
  delivery), §12.2 (staff accounts, admin-only).
- `Smart Student Attendance System.md` — §6.1 Login screen (two-column
  composition, panel hierarchy, narrow centred form, full-width primary
  button), §4.1/§4.3 tokens, §9 accessibility.
- `UI_Design/login.png` — **viewed.** Two columns, left navy ≈51 % with crest,
  wordmark, serif statement and campus line; right light-gray panel with
  `STAFF ACCESS` eyebrow, serif "Sign in to Registry", supporting sentence,
  two fields, remember-me left / oxblood "Forgot password?" right, full-width
  navy "Sign in securely", and a two-line footnote. The screenshot shows **no
  sign-up control** — see "Decisions" below.

## Existing code inspected

- `apps/accounts/models.py` — `StaffUser`: `USERNAME_FIELD = "email"`,
  unique `email` and `staff_id`, nullable `department`, `role` defaulting to
  `LECTURER`, `must_change_password`, `account_state`.
- `apps/accounts/forms.py` — `StaffAuthenticationForm`, `StaffAccountForm`
  (the admin-side creator: unusable password, `must_change_password = True`,
  `log_invitation`), `LecturerForm`, `OwnPasswordChangeForm`,
  `_style_lecturer_form`, `log_*` helpers.
- `apps/accounts/views.py` — `StaffLoginView` (remember-me session expiry,
  `focus_first_error` on invalid), `PasswordHelpView`.
- `apps/accounts/urls.py` — `login`, `logout`, `password_help`.
- `apps/accounts/settings_urls.py` / `settings_views.py` — the existing
  admin-only `StaffCreateView` on the Settings → Staff tab.
- `templates/accounts/login.html`, `templates/accounts/password_help.html` —
  the standalone (non-shell) page pattern and its markup.
- `static/css/app.css` lines ~673–840 and the ≤768 px block at ~968 — the
  `.login__*` classes.
- `config/settings.py` — `LOGIN_URL = "login"`, `LOGIN_REDIRECT_URL =
  "overview"`, `AUTH_PASSWORD_VALIDATORS`, CSRF middleware enabled.
- `core/forms.py` `focus_first_error`, `core/context_processors.py`
  (`institution_name`, `campus_name`).
- `tests/test_auth.py`, `tests/test_staff_accounts.py` — the auth and
  account-creation test patterns.

## Decisions and assumptions

1. **The route is public and grants immediate access.** `POST` creates an
   active `StaffUser` with a usable password, logs the person in with
   `django.contrib.auth.login`, and redirects to `LOGIN_REDIRECT_URL`. No
   approval step, no `is_active = False`, no email. This is the user's
   explicit instruction.

2. **The role is forced to `LECTURER` server-side.** The form renders no role
   control and the view ignores any posted `role`. A public form that could
   mint a Registry Administrator would hand anyone who finds the URL the
   system policy, every student record and the face-biometric data — that is a
   different request from the one made. A self-registered lecturer is scoped
   by the existing queryset rules to courses they are assigned, and they are
   assigned none until the registry assigns them. An administrator promotes
   from Settings → Staff afterwards. **Flagged for the approval step: say so
   if you want any role selectable here instead.**

3. **No assigned courses on this form.** `Course.lecturer` is a registry and
   timetable decision; the signer-up cannot award themselves a course.

4. **Department is required**, as it is for any lecturer in
   `StaffAccountForm` (design doc §12.2 D4).

5. **`must_change_password = False`.** The flag means "an administrator issued
   this password"; here the person chose their own, so the amber "Pending
   reset" chip would be a lie.

6. **No email-domain restriction and no rate limiting.** Both are real
   exposures of a public route and both are features nobody asked for
   (`AGENTS.md` §18). Stated here so the gap is a recorded choice, not an
   oversight. Say so at approval and either is a small addition.

7. **The form is its own class, not a `StaffAccountForm` subclass.** The two
   differ in nearly everything that matters — password handling, role, the
   course control, the invitation log, who may post it. Sharing a base here
   would couple the admin screen to a public one; `StaffAccountForm` and its
   50 guarding tests are left untouched.

8. **The screenshot is departed from, on instruction.** `login.png` draws no
   sign-up control, so a new row goes in the `AGENTS.md` §9.8 deviation table
   ("Do not add to this list without asking" — this prompt is that ask), and
   a §12.3 is appended to the design doc recording the reversal of §12.2 and
   of the §3 non-goal, with the reason and the date.

9. **No model change, therefore no migration.** Every field already exists.

## Files likely to change

| File | Change |
|---|---|
| `apps/accounts/forms.py` | New `StaffSignUpForm` + `log_self_registration` |
| `apps/accounts/views.py` | New `StaffSignUpView` |
| `apps/accounts/urls.py` | `path("sign-up/", …, name="signup")` |
| `templates/accounts/signup.html` | New standalone page |
| `templates/accounts/login.html` | "Create an account" link under the form |
| `static/css/app.css` | `.login__alt` (and a password-grid rule if needed) |
| `tests/test_signup.py` | New test module |
| `AGENTS.md` | §9.8 deviation row |
| `docs/…-design.md` | §3 non-goal amended, new §12.3 |

## Implementation requirements

### Form — `StaffSignUpForm` in `apps/accounts/forms.py`

- `ModelForm` over `StaffUser`, `fields = ["full_name", "staff_id", "email",
  "phone", "department"]`, plus two `CharField`s with `PasswordInput`:
  `password` (`autocomplete="new-password"`, `strip=False`) and
  `confirm_password`.
- Labels: Full name, Staff ID, University email, Telephone number,
  Department, Password, Confirm password. All required; `department`
  `empty_label = "Select a department"`, queryset `Department.objects.all()`.
- Placeholders: reuse `STAFF_PLACEHOLDERS`; add one for email consistent with
  the login screenshot's `name@northbridge.ac.ke`.
- Widget classes via the existing `_style_lecturer_form` helper, so the fields
  match every other form in the app.
- `clean_full_name` collapses whitespace; `clean_staff_id` strips;
  `clean_email` strips and lower-cases. Uniqueness on `email` and `staff_id`
  comes from the model constraints through `validate_unique` — do not
  hand-roll it. The duplicate-email message must not confirm who holds the
  address beyond Django's default wording.
- `clean_password` runs `validate_password` against the project validators.
  `clean` adds a `confirm_password` error — "The two passwords do not match."
  — when the pair differs.
- `save(commit=True)`: set `role = StaffUser.Role.LECTURER` unconditionally,
  `set_password(...)`, `must_change_password = False`, `is_active = True`,
  save, then `log_self_registration(user)`.
- `log_self_registration` logs name, staff ID, email, role and that the
  account was self-registered with immediate access — **never** the password
  (`AGENTS.md` §17, matching `log_invitation`'s discipline).

### View — `StaffSignUpView` in `apps/accounts/views.py`

- `CreateView` (or `FormView`) with `form_class = StaffSignUpForm`,
  `template_name = "accounts/signup.html"`.
- `dispatch`: an already-signed-in user is redirected to
  `LOGIN_REDIRECT_URL`, mirroring `redirect_authenticated_user`.
- `form_valid`: save, then `login(self.request, user)` with the model backend
  named explicitly, then `messages.success` naming the record and action
  (`AGENTS.md` §15) — e.g. *"Account created for Grace Wanjiru. You are
  signed in."* — then redirect to `overview`.
- `form_invalid`: call `focus_first_error(form)`, exactly as `StaffLoginView`
  does.
- Under 40 lines (`AGENTS.md` §6). No business logic beyond wiring.

### Templates

`templates/accounts/signup.html` — copy the two-column shell of
`login.html` verbatim (brandside, arcs, lockup, statement, campus line) so the
composition stays pixel-identical to `login.png`, and change only the right
panel:

- eyebrow `STAFF ACCESS`
- `<h1 class="login__title">Create your account</h1>` (one `h1`)
- supporting sentence: one short line, e.g. *"Register your staff details to
  get access to attendance and reports."*
- the seven fields in a single column, in the order above, each rendered
  through the existing `form_field` component so errors land **below** the
  field (`AGENTS.md` §14)
- a non-field error alert at the top of the panel when present
- full-width navy primary button, "Create account"
- below it: `Already have an account? <a>Sign in</a>` → `{% url 'login' %}`
- the same two-line security/copyright footnote as the login page

`templates/accounts/login.html` — add, between the form and the
`login__note`, a single line: `New to Registry? <a class="login__alt-link"
href="{% url 'signup' %}">Create an account</a>`. Do not disturb the existing
remember-me / forgot-password row.

### CSS

Add only what the new line and the taller panel need, in `static/css/app.css`
beside the other `.login__*` rules, using tokens exclusively — no raw hex, no
raw px spacing (`AGENTS.md` §9.1). Expect `.login__alt` (13 px, centred,
`--muted-600`, `--space-4` top margin) and `.login__alt-link`
(`--oxblood-600`, 600 weight, matching `.login__forgot`). If the seven-field
panel overflows at ≤768 px, allow the form side to scroll; do not shrink the
control height below the 39–43 px band (`AGENTS.md` §9.5).

### Documentation

- `AGENTS.md` §9.8, "Surfaces added" table: a row for the sign-up screen and
  the login-page link — *"`login.png` shows sign-in only; the user asked for
  public self-registration with immediate access, reversing design doc §12.2."*
- Design doc: amend the §3 non-goal bullet so it no longer reads as a blanket
  ban on self-service (students remain records, not users — that part stands),
  and append **§12.3 Public sign-up (added after §12.2, at the user's
  request)** recording the reversal, the immediate-access choice, the
  role-forced-to-lecturer decision, and the two accepted exposures from
  assumption 6.

## Security and privacy requirements

- CSRF stays on; no `@csrf_exempt` anywhere (`AGENTS.md` §17).
- The password is never logged, never put in a message, never rendered back
  into the form on error.
- `role` is set in `save()`, never read from `cleaned_data` — a posted
  `role=ADMIN` must have no effect. **This gets its own test.**
- `is_staff` / `is_superuser` are untouched; the route cannot create a Django
  admin user.
- The new route is the only anonymous-reachable write path besides login.
  Every other view keeps its `RoleRequiredMixin`; `core/permissions.py` is not
  edited and decision 6 is unchanged.
- An account created here reaches exactly the Lecturer row of the permission
  matrix, and with no assigned courses its querysets return nothing until the
  registry assigns one.

## Accessibility requirements

- One `<h1>` per page; headings in document order (`AGENTS.md` §16).
- Every field has a real `<label>`; required fields carry the asterisk the
  other forms use.
- Errors render below their field in direct language; the first invalid field
  receives focus after submission (`focus_first_error`).
- Visible focus states on both links and the button, inherited from the
  existing styles.
- The password fields state their constraint in help text rather than only
  failing after submission.
- WCAG 2.2 AA contrast for the new link in both panels.

## Acceptance criteria

1. `GET /sign-up/` renders anonymously and matches `login.png`'s two-column
   composition, with only the right-hand panel's contents changed.
2. The login page shows **Create an account**, linking to `/sign-up/`; the
   remember-me row and forgot-password link are unchanged.
3. A valid submission creates an active `StaffUser`, signs the person in, and
   lands on `/overview/` with a confirmation naming them.
4. The created account has `role == LECTURER`, `must_change_password` is
   `False`, holds no courses, and its directory chip reads **Active**.
5. Posting `role=ADMIN` (or any other role) still yields a `LECTURER`.
6. A duplicate email or duplicate staff ID is rejected with the error below
   the offending field and no account created.
7. Mismatched passwords, or a password failing the project validators, are
   rejected below the field; the typed password is not echoed.
8. A signed-in user visiting `/sign-up/` is redirected to `/overview/`.
9. No new model field and no new migration: `makemigrations --check` is clean.
10. `AGENTS.md` §9.8 and design doc §3/§12.3 describe what was built.

## Checks to run

```
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

All five, with exact output reported (`AGENTS.md` §19).

## Exact manual test steps expected after implementation

From the project root, with the virtual environment active:

```
.\.venv\Scripts\Activate.ps1
python manage.py migrate
python manage.py seed_demo        # only if the database is empty
python manage.py runserver
```

Watch the `runserver` terminal — the self-registration line is logged there.

1. Open http://127.0.0.1:8000/login/ — confirm **Create an account** under the
   sign-in button, and that the page otherwise matches `UI_Design/login.png`.
2. Click it. At http://127.0.0.1:8000/sign-up/ confirm the left navy panel is
   identical to the login page and the right panel reads "Create your account".
3. Submit the form empty — every required field reports below itself, and
   focus lands on Full name.
4. Fill in: Full name `Grace Wanjiru`, Staff ID `FAC-0021`, email
   `g.wanjiru@northbridge.ac.ke`, phone `+254 711 443 229`, any department,
   password `Attendance!2026` typed differently in the two boxes. Confirm the
   mismatch error below **Confirm password**.
5. Correct the confirmation and submit. You should land on `/overview/` signed
   in as Grace Wanjiru, with a confirmation banner naming her. The terminal
   logs the self-registration and no password.
6. Open **Settings → Staff** as an administrator (`amina.mwangi@…`, the seeded
   password). Grace Wanjiru appears in the staff list as **Lecturer**,
   **Active**.
7. Sign out, return to `/sign-up/`, and submit the same email again — rejected
   below the email field, no second account.
8. While signed in, visit `/sign-up/` directly — you are redirected to
   `/overview/`.
