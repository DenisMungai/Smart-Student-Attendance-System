# Staff accounts: creating and managing the three non-lecturer roles

An addition after build-order step 10, requested by the user: an admin-only
way to create a new staff account of any role from the UI, instead of
dropping to `createsuperuser`.

The user chose **admin-only**, explicitly over a public sign-up page. There is
no public route in anything below.

---

## 1. Goal

A Registry Administrator can create, find and manage a staff account of **any**
of the four roles from inside the application, and the account is usable
afterwards.

Out of scope, and deliberately so:

- Any public or self-service registration route. Decision 16 and AGENTS.md §11
  rule it out, and the user chose the admin-only option over it.
- Any change to how a person *chooses* their own password. That already exists:
  the administrator sets an initial one, `must_change_password` flags the
  account, and Settings → Security clears it.
- Students. They are records, not users (AGENTS.md §11).

---

## 2. Documents read and screenshots viewed

**Documents**

- `AGENTS.md` — §1 "do not overbuild", §2 canonical sources, §6 layer
  boundaries, §9.2 the shell (**the sidebar is fixed at nine items**), §9.5
  components, §9.8 the deviation list, §11 roles and permissions in full,
  §14 forms, §15 interaction states, §16 accessibility, §17 security, §19
  checks.
- `docs/superpowers/specs/…-design.md` — decision 6 (the permission matrix),
  decision 16 (lecturer credentials, no email sent), §8 `accounts`.
- `Smart Student Attendance System.md` — §6.12 Settings and its tabbed panel,
  §9 accessibility.

**Screenshot viewed**

- `UI_Design/lecturerRegister.png` — and it settles the central question.
  The form already carries an **Account role** select, showing `Lecturer`, as
  the sixth field in the 2×2 grid. A role selector on a staff-creation form is
  therefore **what the screenshots specify**, not a departure from them.
- `UI_Design/settings.png` — the tabbed panel this work extends. It shows four
  tabs; step 10 removed Notifications, leaving three, so a fourth tab returns
  the strip to the width the screenshot draws.

---

## 3. Existing code inspected, and what is actually broken

**The role selector already exists and already works.** Verified against the
installed build rather than assumed:

```
LecturerForm fields: staff_id, full_name, department, phone, email, role,
                     assigned_courses
role choices: ADMIN, FACULTY_COORDINATOR, TIMETABLE_OFFICER, LECTURER
role required: True   department required: True   phone required: True
```

So an administrator can *already* create a faculty coordinator at
`/lecturers/add/`. The gap is not the selector. It is everything after it:

1. **`apps/accounts/lecturer_views.py`** — the screen is framed as a lecturer
   screen throughout: eyebrow `ACADEMIC STAFF`, title "Add lecturer",
   supporting "Create a lecturer account and assign department access", submit
   "Create lecturer account", and a gold notice naming "the lecturer's
   university email". Creating an administrator there reads as a mistake.
2. **`apps/accounts/forms.py`** — `LecturerForm.__init__` sets
   `department.required = True`. But `StaffUser.department` is nullable
   precisely because "an administrator belongs to the registry, not a teaching
   department", and the seeded `amina.mwangi` has `department=None`. **An
   administrator cannot be created through this form without inventing a
   department for them.**
3. **`assigned_courses`** is offered whatever the role, though `Course.lecturer`
   only ever points at a lecturer.
4. **`core/services/lecturer_directory.visible_lecturers()`** filters
   `role=LECTURER`. A coordinator created today **appears on no screen in the
   application afterwards** — and because `LecturerScreenMixin.get_lecturer()`
   is `get_object_or_404(visible_lecturers(), …)`, their profile 404s, so
   there is no way to reset their password or deactivate them either.
5. **`core/navigation.py`** — nine sidebar items, fixed by the screenshots.
   `tests/test_shell.py::test_sidebar_is_identical_for_every_role` asserts
   exactly nine. **A new sidebar entry is not available.**

Also inspected: `core/permissions.py` (`lecturers.manage` is ADMIN-only;
`settings.policy` is ADMIN-only), `apps/accounts/settings_views.py` and the
`templates/settings/` partials from step 10, and `templates/lecturers/`.

---

## 4. Decisions and assumptions

**D1 — the new surface is a fourth Settings tab, not a tenth sidebar item.**
The sidebar is fixed at nine entries by every screenshot and by a test.
Settings is already the Administration screen, already holds an ADMIN-only tab
(System), and already has the tab machinery from step 10. `settings.png` draws
four tabs; step 10 left three. A **Staff** tab returns the strip to the
screenshot's width and needs no navigation change and no new deviation.

**D2 — `Staff` is ADMIN-only, in the view, by a matrix cell.** It reuses the
existing `lecturers.manage` cell rather than inventing one: that cell is
already "Lecturers: create and deactivate", already ADMIN-only, and creating
staff is the same authority. **No change to decision 6.** The tab is hidden
from other roles *and* every route refuses them.

**D3 — `LecturerForm` is generalised into `StaffAccountForm`, and the lecturer
screens keep their wording.** One form, with the role driving three things:

| Role | Department | Assigned courses | Notice |
|---|---|---|---|
| `LECTURER` | required | shown | the existing invitation copy |
| any other | optional | hidden | the same copy, reworded to "staff member" |

The lecturer screens keep their own titles and their own URL, because
`lecturerRegister.png` specifies them. They subclass the generalised form with
the role pinned to `LECTURER`, so `/lecturers/add/` is unchanged on screen and
the role select stays where the screenshot draws it.

**D4 — a staff member cannot create or promote to a role above their own
through this screen, and cannot change their own role at all.** The screen is
ADMIN-only, so in practice only an administrator reaches it; the rule that
matters is the one step 10 already enforced — `StaffProfileForm` has no `role`
field, so nobody edits their own. A test asserts an administrator cannot
demote or deactivate *themselves* either, because an application with no
administrator cannot be repaired from inside itself.

**D5 — the directory lists all four roles, filtered by role.** `visible_staff()`
is a new, unfiltered queryset beside `visible_lecturers()`; the latter is
untouched, so the Lecturers screen keeps listing lecturers only, as
`lecturers.png` shows.

**D6 — password reset and deactivation are reachable for every role.** Today
they hang off the lecturer profile, which 404s for a coordinator. The Staff tab
carries both, reusing `LecturerPasswordResetForm` and the existing
deactivation confirmation; nothing new is written for them.

**D7 — no new model, no migration.** `StaffUser` already holds every field.

**D8 — the account is created exactly as a lecturer's is.** Unusable password,
`must_change_password=True`, invitation written to the server console, never an
email and never a logged password (decision 16).

---

## 5. Files likely to change

**New**

- `templates/settings/_staff_tab.html` — the directory, the add form, the
  row actions
- `tests/test_staff_accounts.py`

**Modified**

- `apps/accounts/forms.py` — `LecturerForm` → `StaffAccountForm`, with
  `LecturerForm` kept as the role-pinned subclass the lecturer screens use
- `apps/accounts/settings_views.py` — the Staff tab, its create POST, its
  password and deactivate POSTs
- `apps/accounts/settings_urls.py` — the new POST targets
- `core/services/lecturer_directory.py` — `visible_staff()` beside
  `visible_lecturers()`
- `templates/settings/settings.html` — the fourth tab
- `static/css/app.css` — only if the directory table needs anything the
  `data_table` component does not already give it
- `README.md` — the "how someone without an account gets one" answer
- `docs/superpowers/specs/…-design.md` — D1–D8 recorded as §12.2

**Explicitly unchanged:** `core/navigation.py`, `core/permissions.py`,
`templates/lecturers/`, and every screenshot-specified screen.

---

## 6. Implementation requirements

1. **One form, one role rule.** `StaffAccountForm` makes `department` required
   only for `LECTURER` and drops `assigned_courses` entirely for other roles —
   enforced in `clean()`, not in the template.
2. **The lecturer screens must not change on screen.** Their existing tests
   pass untouched; that is the regression guard.
3. **Views stay thin** (AGENTS.md §6). The Staff tab's POSTs follow the shape
   step 10 established: validate, save, message naming the record, redirect to
   the tab.
4. **Every save shows a confirmation naming the record and the action** (§15),
   and the invitation goes to the console (decision 16).
5. **No password is ever logged**, and no password is ever chosen by this code.
6. **CSRF on every POST**; no `@csrf_exempt`.
7. **No new dependency, no new model, no migration.**

---

## 7. Visual specification

Tokens only; no raw hex and no raw px outside `tokens.css`.

- The tab strip gains **Staff**, after System, in the existing `.tabs`
  component: 12 px, `--muted-600`, active `--oxblood-600` semibold over a 2 px
  oxblood border.
- The tab body is the existing `data_table` component: Name (a
  `person_cell`), Staff ID, Role, Department, a `status_chip` for the account
  state, and a row menu carrying Set password and Deactivate.
- Above it, the existing `table_toolbar`: a search box and a role filter.
- `+ Add staff member` is the panel header's action.
- The add form is the `.form-grid` 2×2 the lecturer form already uses, with
  the gold `.notice` beneath it.
- **Responsive:** the table scrolls horizontally below 768 px as every other
  directory does; the tab strip already scrolls (step 10).

---

## 8. Security and privacy requirements

1. **ADMIN-only in the view**, by `lecturers.manage`. A test posts every route
   as each of the other three roles and asserts 403 with nothing written.
2. **No public route.** A test asserts the create route refuses an anonymous
   request and that no URL name outside `login`, `logout` and `password_help`
   is reachable signed out.
3. **An administrator cannot demote or deactivate themselves**, so the
   application can always be administered.
4. **A new account gets an unusable password**; the administrator sets the
   first one explicitly afterwards.
5. **No password is ever logged** — not the value, not a hash.
6. **Email and staff ID stay unique** and are validated as such (§14).

---

## 9. Accessibility requirements

- The new tab is a link with `aria-current="page"` when open, like the other
  three.
- One `h1` per page — the page header's — with the tab's heading below it, no
  level skipped.
- The table is captioned, every header carries `scope`, and the account state
  chip carries its word, never colour alone.
- Every field has a real `<label>`; errors render below the field; the first
  invalid field takes focus (`core.forms.focus_first_error`).
- The row menu is keyboard-operable, as the directory row menus already are.
- `tests/test_accessibility.py` and `tests/test_responsive.py` already sweep
  all 19 surfaces; the Staff tab is checked by the Settings surface they
  already fetch.

---

## 10. Acceptance criteria

1. An administrator creates a Faculty Coordinator, a Timetable Officer and a
   second Administrator from Settings → Staff, and each can then sign in after
   the administrator sets their password.
2. **An administrator can be created without a department**, and the record
   stores `department=None`.
3. Assigned courses is offered for a lecturer and absent for every other role.
4. A lecturer created from the Staff tab appears in the Lecturers directory;
   a coordinator does not.
5. `/lecturers/add/` is unchanged — same eyebrow, title, supporting sentence,
   field order and submit label as `lecturerRegister.png`.
6. Set password and Deactivate work for a coordinator, which they cannot today.
7. Every route is 403 for the other three roles and redirects to login when
   signed out, with nothing written in either case.
8. An administrator cannot demote or deactivate their own account.
9. The sidebar still renders exactly nine items for every role.
10. The invitation reaches the server console; no password is logged.

---

## 11. Checks to run

```
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

All five must pass, and `makemigrations --check` must report no changes —
this step adds no model field. Report the exact output.

---

## 12. Manual test steps

1. Sign in as `amina.mwangi@northbridge.ac.ke` / `Reg1stry-Demo-2026`.
2. **Settings → Staff.** The table lists all seven seeded accounts with their
   roles.
3. **+ Add staff member** → create a Faculty Coordinator with **no
   department**. It saves; the console prints the invitation and no password.
4. Set a password for them from the row menu, sign out, and sign in as them.
   Settings → Security offers a change; System is absent and returns 403.
5. Create a Lecturer from the same form: Assigned courses appears, Department
   is required, and the new account shows up in the Lecturers directory.
6. Confirm the coordinator from step 3 is **not** in the Lecturers directory.
7. Open `/lecturers/add/` and compare it to `lecturerRegister.png`: unchanged.
8. As the coordinator, open `/settings/?tab=staff`: 403 with an explanation.
9. As the administrator, try to deactivate your own account: refused.
10. Confirm the sidebar still shows nine items.
