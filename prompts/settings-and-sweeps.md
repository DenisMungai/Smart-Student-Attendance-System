# Settings, the responsive pass, the accessibility pass

Build-order step 10 (design doc §12, item 10). The last step.

---

## 1. Goal

Three things, in this order:

1. **Settings** (`/settings/`) — replaces `core.views.SettingsView`, the last
   `PlaceholderView` in the project. `UI_Design/settings.png`. A tabbed panel:
   **Profile**, **Security**, **System**. (Notifications is dropped — D2 below.)
2. **The responsive pass** — every one of the 19 surfaces checked at the three
   breakpoints §9.7 names, and the gaps fixed.
3. **The accessibility pass** — every surface checked against UI spec §9, the
   gaps fixed, and the result held in place by structural regression tests so a
   later change cannot quietly undo it.

Plus: `SystemPolicyForm`, the first editing surface the `policy` app has had;
`core.views.PlaceholderView` deleted, because after this nothing is pending;
and `README.md` brought to design doc §13's "clone to running app in five
commands".

Out of scope: nothing. This is the final step, so anything left undone here is
left undone.

---

## 2. Documents read and screenshots viewed

**Documents**

- `AGENTS.md` — §2 canonical sources, §6 layer boundaries, §7 stack, §9 UI
  fidelity in full (9.1 tokens, 9.2 shell, 9.3 page header, 9.4 typography,
  9.5 components, 9.6 charts, **9.7 responsive**, **9.8 the deviation list**),
  §10.4 policy-not-constants, §10.6 24-hour time, §11 permissions, §14 forms,
  §15 interaction states, **§16 accessibility in full**, §17 security, §18 code
  standards, §19 checks.
- `docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`
  — §8 `SystemPolicy` ("deliberately no `time_format` field"), decision 3
  (24-hour time), decision 6 rows `Settings: own profile` (all four roles) and
  `Settings: System policy` (ADMIN only), decision 16 (lecturer credentials,
  no email sent), §12 build order item 10, **§13 acceptance in full**.
- `Smart Student Attendance System.md` — **§6.12 Settings** and its
  `<Settings>` component tree, §7 responsive in full, §8 interaction states,
  **§9 accessibility requirements in full**, §10 content rules.

**Verified against the installed build rather than assumed**

- `scope=` coverage is already complete. A grep suggesting six templates were
  short by one was matching `<thead>`, not a bare `<th>`; every head template
  sets `scope="col"` and every row header `scope="row"`.
- `.visually-hidden` and `.skip-link` already exist in `app.css`, and
  `focus-visible` appears 11 times. The accessibility baseline is good; this
  pass is verification and gap-filling, not a rebuild.
- `tests/test_tokens.py` already asserts structural CSS facts by reading the
  stylesheet. The new guards follow that precedent rather than inventing a
  mechanism.

**Screenshot viewed**

- `UI_Design/settings.png` — oxblood eyebrow `ADMINISTRATION`, serif
  "Settings", supporting "Manage your profile, security and notification
  preferences", right action `Save changes` (navy). One white panel holding a
  tab strip — Profile (active, oxblood underline) / Security / Notifications /
  System — above a two-column body. Left: the navy `.summary-card` with `AM`
  avatar, serif "Amina Mwangi", "Registry Administrator", "Staff ID ·
  ADM-0012" and a green `Active account` chip. Right: a 2×2 field grid — Full
  name / University email, Telephone / Role — then "Notification preferences"
  over one bordered row ("Attendance warnings" semibold, "Receive alerts when
  students fall below the 75% threshold." muted, `Enabled` in green at the
  right edge), then "Security note" over a cream alert with a gold left border
  ("Your account uses university single sign-on. Password and recovery
  settings are managed by ICT Services.").

**Two slips in the screenshot, both deliberate departures from it:**

- It shows **Overview** as the active sidebar row while the breadcrumb reads
  `Registry / Settings`. Every other screenshot highlights the row you are on.
  Build Settings active; the mock is wrong, and matching it would break the
  shell's own rule.
- It says **single sign-on**. This application authenticates with a password
  it stores, and decision 16 already had the same problem with the lecturer
  invitation copy — resolved there by keeping the screenshot's wording and
  adding a short development note beside it. Do the same (D3).

---

## 3. Existing code inspected

- `core/views.py` — `PlaceholderView` and `SettingsView`
  (`required_area = "settings.profile"`, `build_step = "step 10"`). Both go.
  `ScreenView` stays; the two real views in that module use it.
- `apps/policy/models.py` — `SystemPolicy`: `at_risk_threshold` (0–100),
  `late_after_minutes` (≤120), `warning_stages` (JSON, validated strictly
  descending by `validate_warning_stages`), `institution_name`,
  `registry_label`. Singleton on pk=1; `save()` refuses a second row and
  re-validates; `delete()` raises. The app has **no forms.py** — this step
  adds the first.
- `apps/accounts/models.py` — `StaffUser.account_state` returns the
  `AccountState` the green chip needs, `initials`, `role_label`,
  `display_name`. `must_change_password` is the flag the Security tab clears.
- `apps/accounts/forms.py` — `LecturerPasswordResetForm` is the precedent for
  the Security tab: it calls `validate_password` against the project's
  `AUTH_PASSWORD_VALIDATORS` and states no rule of its own. The new form is
  the self-service sibling and must do the same.
- `apps/accounts/lecturer_views.py` — how an administrator sets a password
  today, and the audit logging around it.
- `core/permissions.py` — `settings.profile` (all four roles) and
  `settings.policy` (ADMIN) already exist. **No matrix change this step**, the
  first step since 3 for which that is true.
- `core/context_processors.py` — `shell_context` reads `institution_name` and
  `registry_label` from policy on every page, so editing them in the System tab
  changes the sidebar wordmark immediately. Worth a test.
- `templates/components/` — `page_header` (now carrying the `action_form`
  variant step 9 added, which is exactly what `Save changes` needs),
  `panel`, `form_field`, `form_footer`, `status_chip`, `data_table`.
- `templates/students/profile.html` — the `.tabs` strip and `.summary-card`
  this screen reuses verbatim.
- `static/css/app.css` — three `@media (max-width: 1199px)` blocks and three
  `@media (max-width: 767px)` blocks, added per step. The sweep consolidates
  nothing and moves nothing; it fills gaps.

---

## 4. Decisions and assumptions

**D1 — The System tab is the policy editor, and it is the acceptance
criterion.** Design doc §13: "Threshold change in Settings visibly changes the
at-risk count and the warnings list." The tab holds `at_risk_threshold`,
`late_after_minutes`, the three `warning_stages` thresholds, `institution_name`
and `registry_label`. ADMIN only, by `settings.policy`. A non-admin sees the
Profile and Security tabs and no System tab, **and** the view refuses the POST
— hiding the tab is presentation, never protection (AGENTS.md §11).

**D2 — The Notifications tab is dropped. (Confirmed with the user.)**
AGENTS.md §9.8 already removes "Settings → Notifications: Delivery-dependent
preferences" because they need a delivery channel that is an explicit non-goal.
With its only content gone the tab has nothing honest to hold, and a tab that
renders a sentence explaining why it is empty is worse than one that is not
there. **This adds a row to the §9.8 deviation list**, which the user has
approved; `AGENTS.md` §9.8 is edited to say the tab itself is removed, not just
its controls.

The screenshot's "Notification preferences" row is **not** affected: it sits on
the Profile tab, not the Notifications tab, and it stays exactly where it is.

**D3 — The screenshot's security copy is kept, with a development note.**
Decision 16 set this precedent for the lecturer invitation text. The cream
notice keeps its wording; a short muted line beside it says that in this build
the registry sets passwords directly and the Security tab changes your own.
Keeping the copy and silently lying would be worse than either.

**D4 — "below the 75% threshold" is rendered from policy, never typed.**
The screenshot prints `75%`. AGENTS.md §10.4 says a bare `75` in attendance
logic is a defect, and that is precisely the number `SystemPolicy.
at_risk_threshold` holds. The Profile tab's notification row reads the live
value, so an administrator who sets the threshold to 70 in the System tab sees
the Profile tab say 70. **A test asserts exactly that**, because this is the
one place the screenshot's literal text and §10.4 pull in opposite directions.

**D5 — `Role` is displayed, never edited.** The screenshot renders it as a
field, so it keeps the field's appearance, but it is `disabled` and absent
from `cleaned_data`. A staff member who could change their own role to ADMIN
would make the whole of §11 decorative. The same applies to `staff_id`, which
the summary card prints and no form posts.

**D6 — One screen, three forms, one `Save changes`.** The header button
submits whichever tab is open, through the `action_form` variant of
`page_header` that step 9 added. Each tab is its own `<form>` with its own
action URL, so a failed Profile save cannot discard an unsaved System edit, and
each POST returns to its own tab with its own errors.

**D7 — Tabs are URLs, not JavaScript.** `?tab=security`, exactly as the student
profile does. The screen therefore works with JavaScript off, every tab has an
address a keyboard user can reach, and the back button behaves.

**D8 — The responsive pass fixes, it does not redesign.** Where a surface
breaks at a breakpoint it is fixed with the tokens and the three queries
already in use. No new breakpoint, no raw px, no reflow that changes the
desktop rendering — the desktop is the thing the screenshots specify, and a
sweep that altered it would be a regression dressed as a fix.

**D9 — The accessibility guards are structural, not visual.** A test can assert
that every screen renders one `h1`, that every table carries a caption and
`scope`, that every chip carries text and that no status is signalled by colour
alone. It cannot assert that a contrast ratio is 4.5:1 from a template. The
contrast work is done by reading the tokens against the WCAG formula once, in a
test over `tokens.css` where the values actually live.

**D10 — `PlaceholderView` is deleted, not left behind.** After this step
nothing is pending, so `templates/placeholder.html`, the class, and the
`test_placeholder_pages_name_the_build_order_step` test all go. Leaving a
scaffold that nothing uses is how dead code starts.

---

## 5. Files likely to change

**New**

- `apps/policy/forms.py` — `SystemPolicyForm`
- `apps/policy/views.py`, `apps/policy/urls.py` — or, if the screen reads
  better as one view, `apps/accounts/settings_views.py`. Decide while building;
  the three tabs are one screen and should not be three apps.
- `templates/settings/settings.html`, `_profile_tab.html`, `_security_tab.html`,
  `_system_tab.html`
- `tests/test_settings_views.py`, `tests/test_policy_form.py`,
  `tests/test_accessibility.py`, `tests/test_responsive.py`

**Modified**

- `core/views.py` (delete `PlaceholderView` and `SettingsView`)
- `templates/placeholder.html` (deleted)
- `config/urls.py` (point `settings` at the new view)
- `apps/accounts/forms.py` (`StaffProfileForm`, `OwnPasswordChangeForm`)
- `static/css/app.css` (the tab body grid, the preference row, sweep fixes)
- `AGENTS.md` §9.8 (the Notifications tab row — D2, approved)
- `docs/superpowers/specs/…-design.md` (§12 item 10 done; D1–D10 here)
- `tests/test_shell.py` (the placeholder test goes — D10)
- `README.md` (design doc §13: clone to running app in five commands)

---

## 6. Implementation requirements

1. **Three forms, each narrow.** `StaffProfileForm` (`full_name`, `email`,
   `phone`; `role` disabled), `OwnPasswordChangeForm` (current, new, confirm —
   `validate_password` against the project validators, no rule of its own), and
   `SystemPolicyForm`. None of them accepts a field its tab does not show.
2. **`SystemPolicyForm` surfaces the three warning stages as three integer
   fields** and reassembles them into the JSON shape `validate_warning_stages`
   expects. A raw JSON textarea is not a control a registrar can use, and the
   model's validator is the thing that must stay authoritative — the form
   re-raises its `ValidationError` against the right field rather than
   duplicating the descending-order rule.
3. **Changing your own password re-authenticates the session.** Django's
   `update_session_auth_hash`, or the user is signed out by their own save.
   It also clears `must_change_password`.
4. **The email field stays unique and is validated as such** (AGENTS.md §14):
   login is by email, so a collision would lock someone out of their account.
5. **Services never import `django.http`.** Nothing in this step needs a new
   service; if the System tab grows one it goes in `core/services/`.
6. **Views stay thin.** Three tabs in one view, dispatching on `?tab=`, is
   still thin; a view approaching 40 lines of branching means the tabs want
   separate views (AGENTS.md §6).
7. **Every save shows a confirmation naming the record and the action**
   (§15), and the System tab's confirmation names what changed, because
   "Settings saved" does not tell a registrar the at-risk threshold moved.
8. **The responsive pass covers all 19 surfaces** at 1440, 1024 and 375 px:
   the 18 screenshots plus the face enrollment capture screen. Report a table
   of surface × breakpoint × verdict.
9. **The accessibility pass covers UI spec §9 point by point**, for all 19.
10. **The guards are tests, not a checklist in a document.** One `h1` per
    screen; every table captioned with `scope` on every header; every status
    chip carrying text; `:focus-visible` on every interactive class; no raw hex
    or raw px outside `tokens.css` (extending `test_tokens.py`'s approach); the
    three breakpoints declared and no fourth.
11. **Contrast is computed, not eyeballed.** A test over `tokens.css` asserting
    WCAG 2.2 AA (4.5:1 body, 3:1 large text and UI components) for each
    foreground/background pair the application actually uses. Where a token
    pair fails, report it rather than silently changing a token — the tokens
    are transcribed from UI spec §4.1 and are not ours to edit (§9.1).
12. **No new dependency.** No axe, no Playwright, no headless browser; the
    stack is fixed (AGENTS.md §7) and these assertions do not need one.

---

## 7. Visual specification

Tokens only — no raw hex, no raw px outside the three breakpoints (§9.1).

- **Page header**: eyebrow `ADMINISTRATION`, serif title 28 px, supporting
  sentence, `Save changes` navy at the right. The button is the `action_form`
  variant, submitting the open tab's form.
- **One panel** holds everything. The tab strip is the existing `.tabs`
  component — 12 px, `--muted-600`, the active tab `--oxblood-600` semibold
  with a 2 px oxblood bottom border — sitting above a `--line-200` hairline
  that runs the panel's width.
- **Profile tab**: a two-column grid, the navy `.summary-card` (240 px, as
  `.profile` already sets) beside a `.form-grid` of four fields in 2×2. Below
  the grid, "Notification preferences" as a 13 px semibold label over one
  bordered row: 13 px semibold title, 11 px `--muted-600` helper carrying the
  live threshold, and `Enabled` 11 px `--green-700` at the right edge. Then
  "Security note" over the existing `.notice` block — `--canvas-100` ground,
  3 px `--gold-500` left border, 12 px `--ink-900`.
- **Security tab**: three stacked password fields at the `.form-grid`'s single
  column width, the same `.notice`, and the development note as 11 px
  `--muted-600` beneath it.
- **System tab**: `at_risk_threshold` and `late_after_minutes` side by side,
  the three warning stages in a row of three, institution fields below. Each
  numeric field carries its unit in the help text — "percent", "minutes" —
  because a bare number box does not say what it measures.
- **Responsive** (§9.7): at 768–1199 px the Profile tab's two columns stack,
  summary card first. Below 768 px every grid is one column, the tab strip
  scrolls horizontally rather than wrapping into two rows, and `Save changes`
  moves to the bottom of the panel where the register's save action sits.

---

## 8. Security and privacy requirements

1. **Role and staff ID are not editable by their owner** (D5). A test posts
   `role=ADMIN` from a lecturer's session and asserts the stored role is
   unchanged — the disabled attribute is UI, the form's field list is the
   enforcement.
2. **The System tab is ADMIN-only in the view, not only in the tab strip.** A
   test posts the policy form as each of the other three roles and asserts 403
   and an unchanged policy row.
3. **Changing a password requires the current one**, so a borrowed unlocked
   session cannot lock the owner out of their own account.
4. **No password is ever logged.** The audit line records that a password
   changed, who changed it and when — never the value, and never a hash.
5. **CSRF on every POST** (§17). No `@csrf_exempt`.
6. **The policy row cannot be deleted or duplicated through the form** — the
   model already refuses both; the form must not work around it.
7. `SECRET_KEY`, `FACE_ENCRYPTION_KEY`, `db.sqlite3`, `.env` and `media/` stay
   out of version control, and `README.md` must not print a real secret in its
   five commands.

---

## 9. Accessibility requirements

The pass checks all 19 surfaces against UI spec §9. For the Settings screen
specifically:

- The tab strip is a list of links with `aria-current="page"` on the open tab,
  as the student profile's already is — not a JavaScript widget.
- One `h1` per page: the page header's. The panel's heading and each tab's
  section headings descend from it in order, with no level skipped.
- Every field has a real `<label>`; errors render below the field in direct
  language; the first invalid field takes focus after a failed submit (§14,
  and `core.forms.focus_first_error` already does it).
- The `Enabled` state carries the word "Enabled" — never a green dot alone.
- The numeric policy fields are `<input type="number">` with `min`/`max`
  matching the model's validators, so the browser and the server agree.
- Visible focus ring on every tab, field and button.
- The disabled Role field is `aria-disabled` with its value still readable —
  a disabled control that screen readers skip would hide the user's own role
  from them.

---

## 10. Acceptance criteria

1. `/settings/` matches `settings.png`; the placeholder is gone and
   `PlaceholderView` no longer exists anywhere in the project.
2. The three tabs are reachable by URL, work with JavaScript off, and the open
   one is marked `aria-current`.
3. Saving the Profile tab changes the signed-in staff member's name, email and
   telephone, and the top bar reflects it on the next page.
4. Posting `role` or `staff_id` from any tab changes neither.
5. Changing your own password requires the current one, signs you in again
   rather than out, and clears `must_change_password`.
6. The System tab is absent for a lecturer, a faculty coordinator and a
   timetable officer, and a POST from any of them returns 403 with the policy
   unchanged.
7. **Raising `at_risk_threshold` from 75 to 85 visibly raises the at-risk count
   on the analysis screen and lengthens the warnings list** (design doc §13).
8. Setting a warning stage above the one before it is refused with the model's
   own message, against the right field, and nothing is saved.
9. Changing `institution_name` changes the sidebar wordmark on the next page.
10. The Profile tab's notification row prints the live threshold, not `75`.
11. All 19 surfaces behave at 1440, 1024 and 375 px, reported as a table.
12. All 19 pass the UI spec §9 checklist, reported point by point.
13. The structural guards fail when deliberately broken — demonstrate by
    breaking one, showing the red, and restoring it.
14. Every token pair in use meets WCAG 2.2 AA, or the failures are named.
15. `README.md` takes a reviewer from clone to running app in five commands.

---

## 11. Checks to run

```
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

All five must pass. Report the exact output.

---

## 12. Manual test steps

```
python manage.py migrate
python manage.py seed_demo --password <choose-one>
python manage.py runserver
```

`--password` only sets passwords for accounts the run **creates**. On an
existing database the seeded staff keep their original password; delete
`db.sqlite3` and re-migrate for a known one.

1. Sign in as the administrator, `amina.mwangi@northbridge.ac.ke`.
2. Open **Settings**. The screen matches `settings.png`, and the sidebar
   highlights Settings rather than Overview.
3. Change your telephone, press **Save changes**, and confirm the banner names
   the record. Reload: the value persisted.
4. Open **Security**, change your password with the wrong current password:
   refused below the field. Do it correctly: you stay signed in.
5. Sign out and back in with the new password.
6. Open **System**, note the at-risk threshold, and visit **Analysis**; note
   the at-risk count. Return to System, raise the threshold to 85, save, and
   revisit Analysis: the count has risen. Check **Warnings**: the list is
   longer.
7. Set the SECOND warning stage above FIRST: refused, against that field,
   nothing saved.
8. Change the institution name and confirm the sidebar wordmark changes.
9. Confirm there is no Notifications tab, and that the Profile tab's
   notification row reads the threshold you set in step 6, not 75.
10. Sign in as the lecturer `e.mwangi@northbridge.ac.ke`: Profile and Security
    are reachable, System is absent, and `/settings/?tab=system` returns 403
    with an explanation.
11. Resize to 1024 px and 375 px on three screens — Settings, the attendance
    register, the analysis screen. The sidebar becomes a drawer below 768 px
    and the save action stays reachable.
12. Tab through Settings without a mouse: every tab, field and button takes a
    visible focus ring, in reading order.
