# Faces — consent, enrollment, verification desk and revocation

Build-order step 9 (design doc §12). Brief F.

---

## 1. Goal

Deliver the optional biometric accelerator, in full, behind a consent gate
that cannot be bypassed:

1. **Face consent** (`/students/<pk>/consent/`) — the student profile's third
   tab, which has been routable since step 3 and currently renders a
   `TAB_PENDING` placeholder naming step 9. `UI_Design/faceConsent.png`.
2. **Enrollment capture** (`/students/<pk>/consent/capture/`) — the 19th
   surface. `faceConsent.png` ends at `Continue to camera`; nothing follows
   it. Sanctioned by AGENTS.md §9.8. Captures 5 samples.
3. **Face verification desk** (`/face-verification/`) — replaces
   `core.views.FaceVerificationView`, the placeholder naming step 9.
   `UI_Design/facial.png`.
4. **Revocation** — reachable from the consent tab, deletes templates,
   retrains, logs.

Plus:

- The `apps/faces/` app and its three models — `FaceConsent`, `FaceTemplate`,
  `FaceVerificationLog` (design doc §8 lines 233–243) — added to
  `INSTALLED_APPS`.
- `core/services/face_engine.py` — the engine interface, the OpenCV
  implementation and `NullFaceEngine` (AGENTS.md §12.2).
- `core/services/face_templates.py` — Fernet encryption, decryption and the
  160×160 grayscale normalisation.

Out of scope: Settings and the responsive/accessibility sweeps (step 10).

---

## 2. Documents read and screenshots viewed

**Documents**

- `AGENTS.md` — §6 layer boundaries, §7 stack, §9 UI fidelity (9.1 tokens,
  9.2 shell, 9.3 page header, 9.5 components, 9.8 the two sanctioned
  additions), §10.1 status vocabulary, §11 permissions, **§12 facial
  recognition rules 1–10 in full**, §13 n/a, §14 forms, §15 interaction
  states, §16 accessibility, §17 security and privacy, §18 code standards,
  §19 checks.
- `docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`
  — §3 non-goals (line 64: no raw face photographs as biometric data, no
  enrollment without a consent record), §7 stack table lines 143–145, §8
  `faces` models (233–243), **§10 facial recognition design in full
  (433–481)**, decision 6 matrix, §12 build order item 9 (543), brief F,
  coverage map row F.
- `Smart Student Attendance System.md` — §6.13 Face consent enrollment,
  §6.11 Facial verification (the `FacialVerification` component tree, the
  dark navy camera surface with a gold scan line, the green confirmation
  state, "explain the next manual step instead of showing a generic error",
  and the five face-data controls the interface must expose), §4.1/4.3
  tokens, §7 responsive, §8 interaction states, §9 accessibility.
- Context7, `/websites/opencv`: `LBPHFaceRecognizer::create(radius=1,
  neighbors=8, grid_x=8, grid_y=8, threshold=DBL_MAX)`; `predict` returns a
  label **and a distance**, and "if the distance to the nearest neighbor is
  larger than the threshold, this method returns -1"; `update()` is
  supported by LBPH only and "will preserve the old model data and extend
  the existing model"; the recognizer "expects the data given as grayscale
  images".

**Verified against the installed build rather than assumed** (cv2 4.13.0):

- `cv2.face.LBPHFaceRecognizer_create()` exists — `opencv-contrib-python` is
  installed, so no compiler and no model download, as §10 promised.
- `cv2.data.haarcascades` + `haarcascade_frontalface_default.xml` is present
  on disk, so detection needs no downloaded asset.
- `predict()` returns `(label, distance)`. **Lower is a better match.** With
  `setThreshold(0.0)` a prediction returns `(-1, 1.7976931348623157e+308)`.
- `update()` extends a trained model and `getLabels()` returns every label,
  confirming incremental enrollment works.

`cryptography` 47.0.0 and Pillow 12.1.1 are installed; all three are pinned
in `requirements.txt` with step 9 named in the comment.

**Screenshots viewed**

- `UI_Design/faceConsent.png` — oxblood eyebrow `OPTIONAL BIOMETRIC FEATURE`,
  serif "Register face consent", supporting "Record permission and create a
  secure face template for verification", right action `Save consent`. Left:
  the navy identity card (avatar initials, serif name, student ID,
  "BSc Computer Science · Year 3", amber chip "Consent not recorded"). Right:
  a panel headed "Consent and privacy" with a blue chip "Required before
  capture"; a cream alert with a gold left border ("The student must
  understand that facial verification is optional. Manual attendance remains
  available even after consent is recorded."); four bordered rows — PURPOSE /
  STORED DATA / ACCESS / WITHDRAWAL, uppercase muted label over a semibold
  value; a green checkbox "Student consent form has been explained and
  signed"; footer `Cancel` (secondary) and `Continue to camera` (navy).
- `UI_Design/facial.png` — oxblood eyebrow `OPTIONAL VERIFICATION`, serif
  "Face verification desk", supporting "Consent-based matching for faster
  attendance — manual entry remains available", right action `Open manual
  register`. Two panels: "Verification camera" with a blue `Standby` chip,
  a navy frame labelled `LIVE CAMERA FEED` carrying a gold oval guide and a
  gold horizontal scan line, and a cream alert beneath it; "Verification
  result" with an amber `Awaiting scan` chip, a large circled `?`, serif "No
  student verified", "Last scan: none", and three bordered rows — SECURITY
  CONTROLS / FALLBACK METHOD / RETENTION.
- `UI_Design/studentProfile.png` — re-read for the entry point. The profile
  already carries a **Face consent** tab beside Profile details and
  Attendance record, and the navy identity card on `faceConsent.png` is the
  same `.summary-card` this screen already renders.

---

## 3. Existing code inspected

- `apps/students/views.py` lines 37–52 — `TABS` already lists
  `("consent", "Face consent")` and `TAB_PENDING["consent"]` renders "Face
  consent and enrolment are delivered at build-order step 9… no biometric
  data exists for this student." Step 9 replaces that placeholder; the tab
  itself is not new.
- `templates/students/profile.html` — the `.summary-card` navy identity card
  and the two-column `.profile` layout the consent screen reuses verbatim.
- `core/permissions.py` line 126 — a single `faces` cell, ADMIN + LECTURER
  with `own=(LECTURER,)`. Split per D1 below.
- `core/mixins.py` — `RoleRequiredMixin`, `required_area`, `is_own_scoped()`,
  `render_forbidden()`. Every view uses it; no view re-implements a check.
- `apps/attendance/models.py` — `AttendanceRecord.Method.FACE` **already
  exists** (line 46) and `method` defaults to `MANUAL` (line 63). Step 9
  writes the first `FACE` record; it adds no field.
- `core/services/register.py` — `stamp_arrival`, `derive_status`,
  `resolve_row`, `save_register`, `RosterChanged`. Verification reuses
  `stamp_arrival` and `derive_status` so a face-marked arrival obeys the same
  late rule as a hand-marked one.
- `core/services/images.py` — `process_photograph`, `_read`,
  `_verify_decodable`, `_normalise`. The frame decoder follows its shape:
  validate, then re-encode with Pillow, never trust the upload.
- `apps/reports/models.py` — `ReportStorage` and the private-storage
  argument, as the precedent for keeping sensitive bytes off `MEDIA_ROOT`.
  Face templates go further and live in the database.
- `config/settings.py` lines 17 and 27 — `FACE_ENCRYPTION_KEY` is already
  read from the environment with a `""` default, and `.env.example` already
  documents how to generate one. No settings work beyond using it.
- `templates/components/` — `page_header`, `panel`, `status_chip`,
  `form_field`, `form_footer`, `confirm_dialog`, `empty_state`,
  `person_cell`, `data_table`. All reused; none copied.

---

## 4. Decisions and assumptions

**D1 — The `faces` matrix cell splits in two. (Confirmed with the user.)**
`faces.verify` → ADMIN + LECTURER, `own=(LECTURER,)`. `faces.enroll` → ADMIN
only, covering the consent screen, the capture screen and revocation.
AGENTS.md §11 grants a lecturer "their own courses, sessions, students,
analysis, reports and face verification" — face verification, and nothing
further — and `faceConsent.png` shows the Registry Administrator recording
consent. Recording biometric consent is a registry act. Update
`core/permissions.py`, decision 6 in the design doc, and
`tests/test_permissions_matrix.py`, which has a case per cell.

**D2 — The match threshold is a centralised constant. (Confirmed with the
user.)** `FACE_MATCH_MAX_DISTANCE` in `core/services/face_engine.py`,
documented and unit tested. AGENTS.md §10.4's "policy, not constants" names
the at-risk threshold, the late window and the warning stages, and the design
doc's §8 `SystemPolicy` field list does not include a face threshold. Adding
one would also oblige step 10 to render a Settings control that no screenshot
shows.

**D3 — Distance in, confidence out.** LBPH returns a distance where lower is
better. Storing it raw in `FaceVerificationLog.confidence` would make a
"confidence" column that reads backwards, and a later reader comparing it the
obvious way would accept every wrong face. The engine therefore returns a
`FaceMatch` carrying both: `distance` as OpenCV gave it, and `confidence` as
a 0–1 figure derived from it. The log stores the confidence, and the column's
docstring states the conversion.

**D4 — Two actions on the consent screen, one of which saves and leaves.**
The screenshot shows `Save consent` top-right and `Continue to camera`
bottom-right. Both write the same `FaceConsent` row; they differ only in
where they go next — `Save consent` returns to the consent tab, `Continue to
camera` goes on to capture. Neither can write a row with the checkbox clear:
that is a form validation error, not a disabled button, so the reason is
stated rather than mimed.

**D5 — Consent is re-grantable, and revocation is not a delete.** Revoking
sets `revoked_at` and `revoked_by` and deletes the `FaceTemplate` rows; the
`FaceConsent` row stays. A consent record that vanished on revocation would
destroy the evidence that consent was once given and withdrawn, which is the
opposite of what an audit trail is for. Re-granting clears the revocation
fields on the same row and is logged.

**D6 — The desk's session selector is required, never inferred.** AGENTS.md
§12.9: `AttendanceRecord` is unique per (session, student) and cannot exist
without one. The selector defaults to `?session=` when the operator arrived
from a register, and otherwise must be chosen; with nothing chosen, the Scan
control is unavailable and the panel says why. **Never infer "the live
session"** — concurrent live sessions are normal.

**D7 — A frame is processed and discarded.** AGENTS.md §12.8: camera frames
are posted to the server and no unprocessed frame is ever written to disk.
The view holds the bytes in memory, hands them to the engine, and keeps only
the derived patch — and only during enrollment, where consent exists.
Verification keeps nothing but the log row.

**D8 — The recogniser is rebuilt from stored templates, not cached to disk.**
A model file on disk would be a second copy of biometric data outside the
encrypted column and outside revocation's reach. The engine trains from the
decrypted patches in memory, cached per process and invalidated whenever a
template is added or deleted.

**D9 — `NullFaceEngine` is selected by import failure, not by a setting.**
AGENTS.md §12.2 requires the app to run with OpenCV absent. `get_engine()`
attempts the OpenCV engine and falls back, logging once at WARNING. A setting
would let a misconfiguration silently disable verification on a working
install.

**D10 — No consent, no enrollment, enforced in the service.** AGENTS.md
§12.1 says server-side and "not only in the UI". `enroll_student()` raises
`ConsentMissing` before it looks at a frame, and a test calls it directly
with no consent row to prove the gate does not depend on a view.

---

## 5. Files likely to change

**New**

- `apps/faces/` — `__init__.py`, `apps.py`, `admin.py`, `models.py`,
  `forms.py`, `views.py`, `urls.py`, `migrations/0001_initial.py`
- `core/services/face_engine.py`, `core/services/face_templates.py`
- `templates/faces/desk.html`, `templates/faces/capture.html`,
  `templates/faces/_consent_tab.html`, `templates/faces/_result_panel.html`
- `static/js/faces.js`
- `tests/test_face_templates.py`, `tests/test_face_engine.py`,
  `tests/test_face_consent.py`, `tests/test_faces_views.py`

**Modified**

- `config/settings.py` (`INSTALLED_APPS`), `config/urls.py`
- `core/views.py` (drop `FaceVerificationView`)
- `core/permissions.py` (D1)
- `apps/students/views.py`, `templates/students/profile.html` (consent tab)
- `apps/academics/management/commands/seed_demo.py` (one consented student,
  one unconsented, so both chip states are reachable — no real face data)
- `static/css/app.css`
- `docs/superpowers/specs/…-design.md` (decision 6, plus D1–D10)
- `tests/test_permissions_matrix.py`, `tests/test_shell.py` (the placeholder
  test now points at `settings`, the last remaining placeholder)

---

## 6. Implementation requirements

1. **Models** exactly as design doc §8 lines 233–243. `FaceTemplate.payload`
   is `BinaryField`. `FaceVerificationLog.outcome` is the five-value
   `TextChoices` the doc names: `MATCH`, `NO_MATCH`, `LOW_CONFIDENCE`,
   `NO_CONSENT`, `ERROR`.
2. **`face_templates.py`** — `encrypt(patch) -> bytes`,
   `decrypt(payload) -> ndarray`, `normalise(frame) -> ndarray`. Normalisation
   produces the cropped, aligned 160×160 grayscale patch and nothing else. A
   missing or malformed `FACE_ENCRYPTION_KEY` raises at first use with a
   message naming the variable and the generation command — never a silent
   plaintext fallback.
3. **`face_engine.py`** — a `FaceEngine` protocol with `detect`, `enroll`,
   `verify`; `OpenCVFaceEngine`; `NullFaceEngine` returning `NO_MATCH`.
   `FACE_MATCH_MAX_DISTANCE` and `ENROLLMENT_SAMPLES = 5` are named constants.
4. **Services never import `django.http`** and never touch a request.
5. **Views are thin.** A verification POST parses the frame, calls the
   service, returns the result panel. Anything over ~40 lines means logic
   belongs in a service.
6. **Every attempt is logged** to `FaceVerificationLog`, match or not,
   including `NO_CONSENT` and `ERROR` (§12.6).
7. **A match writes an `AttendanceRecord`** with `method=FACE` against the
   chosen session, reusing `register.stamp_arrival` and
   `register.derive_status` so the late rule is the register's, not a second
   copy. Unique per (session, student): a second scan updates, never
   duplicates.
8. **Revocation** deletes templates, sets the revocation fields, invalidates
   the cached recogniser and logs — behind `confirm_dialog.html` naming the
   student and the consequence, with an oxblood confirm (§15).
9. **Uploaded frames are validated and re-encoded with Pillow** before
   OpenCV sees them (§17), following `images.py`.
10. **CSRF stays on every POST**, including the frame posts. No
    `@csrf_exempt` (§17).
11. **`static/js/faces.js`** is plain ES5-compatible script in the existing
    `shell.js` idiom — no bundler, no framework. It requests `getUserMedia`,
    draws to a canvas, posts the frame, and swaps the result panel. With
    JavaScript off, the page still renders and still says what to do.

---

## 7. Visual specification

Tokens only — no raw hex, no raw px outside the three breakpoints (§9.1).

- **Consent screen** reuses `.profile` and `.summary-card` unchanged. The
  four bordered rows reuse the `.detail-grid` cell the profile already has
  (uppercase 10 px muted label, 13 px semibold value). The cream alert is a
  new `.notice` block: `--canvas-100` ground, 3 px `--gold-500` left border,
  12 px `--ink-900` text. The identity chip is amber "Consent not recorded"
  or green "Consent recorded".
- **Desk** is a two-panel grid, camera left and result right, both
  `components/panel.html`. The camera frame is `--navy-900`, 6 px radius,
  with `LIVE CAMERA FEED` at 10 px uppercase `--paper-0` at 70% and the gold
  oval guide and scan line as inline SVG — not an image, and not JavaScript.
  Chips: blue `Standby` / `Live`, amber `Awaiting scan`, green on a match,
  oxblood on a failure, each **always carrying its text label** (§9.5).
- **Result panel**: a 72 px circle (`--canvas-100`, `?` in `--muted-600`),
  17 px serif status line, 11 px `--muted-600` "Last scan: …", then the three
  bordered rows. On a match the circle becomes `--green-700` with the
  student's initials and the three rows stay.
- **Responsive** (§9.7): at 768–1199 px the two panels stack, camera first;
  below 768 px the frame goes full width and the scan action is fixed near
  the bottom of the viewport, as the register's save action is.

---

## 8. Security and privacy requirements

1. No `FaceTemplate` without an active `FaceConsent` with
   `explained_confirmed=True`, enforced in the service (§12.1).
2. Manual attendance works with no camera and with OpenCV absent (§12.2).
3. Only the derived 160×160 grayscale patch is stored, Fernet-encrypted, in
   the database. Never a portrait, never a file in `media/` (§12.3).
4. Revocation deletes templates, retrains and logs, and is reachable from the
   UI (§12.4).
5. A non-match or low-confidence result names the next step — "Student ID +
   manual confirmation" — never a generic error (§12.5).
6. Every attempt is logged (§12.6).
7. The desk visibly states consent-before-enrolment, the fallback method and
   the retention policy. The screenshot's three rows already are those three
   statements (§12.7).
8. No unprocessed frame is written to disk (§12.8).
9. Verification always targets an explicit `ClassSession` (§12.9).
10. `FACE_ENCRYPTION_KEY` stays in `.env`, never in the database, never in a
    template, never in version control (§17). `.env.example` already carries
    the placeholder and the generation command.
11. Face data is reachable only by the roles D1 names, and every access path
    is logged.

---

## 9. Accessibility requirements

- The camera is not the only route: every state is described in text (§16,
  "descriptive camera-state text for users who cannot use the facial
  verification view").
- Scan, session selection and the consent checkbox are keyboard operable with
  a visible focus ring.
- The result panel is an `aria-live="polite"` region, so a result is
  announced rather than only drawn.
- Never colour alone: every chip and every result carries text.
- One `h1` per page; the four and three bordered rows are `<dl>` pairs, not
  divs.
- The consent checkbox is a real `<input type="checkbox">` with a `<label>`,
  and its error renders below the field in direct language (§14).

---

## 10. Acceptance criteria

1. `/students/<pk>/consent/` matches `faceConsent.png`; the placeholder is
   gone.
2. The checkbox is required; clearing it and submitting produces a field
   error, not a silent no-op, and writes no row.
3. `Continue to camera` reaches the capture screen; `Save consent` returns to
   the tab. Both write one `FaceConsent`.
4. Capture takes 5 samples and writes 5 encrypted `FaceTemplate` rows. No
   file appears under `media/`, and no row's payload contains a readable
   image header.
5. `enroll_student()` called directly with no consent row raises
   `ConsentMissing` and writes nothing.
6. `/face-verification/` matches `facial.png`, including the three rows and
   `Open manual register`.
7. With no session chosen, scanning is unavailable and the panel says why.
8. A match writes one `AttendanceRecord` with `method=FACE`; a second scan
   updates it rather than raising.
9. A non-match names Student ID + manual confirmation.
10. Every attempt writes a `FaceVerificationLog` row, including `NO_CONSENT`.
11. With `cv2` unimportable, every page still renders and verification
    returns `NO_MATCH` — proved by a test that patches the import.
12. Revoking deletes the templates, keeps the `FaceConsent` row with
    `revoked_at` set, and logs.
13. A lecturer reaches the desk for their own students and gets 403 on the
    consent and capture screens. A faculty coordinator and a timetable
    officer get 403 on all three. The sidebar is identical for every role.
14. `tests/test_permissions_matrix.py` covers both new cells.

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

Watch the `runserver` terminal: enrollment, verification and revocation each
log there.

A camera is needed for steps 4–8. `getUserMedia` requires a secure context;
`http://127.0.0.1:8000` qualifies, a LAN IP does not.

1. Sign in as the administrator, `amina.mwangi@northbridge.ac.ke`.
2. Open a student profile → **Face consent**. The placeholder is gone and the
   screen matches `faceConsent.png`.
3. Submit with the checkbox clear: an error appears below it and no consent
   is recorded. Tick it and press **Continue to camera**.
4. Allow the camera, capture 5 samples, and confirm the chip turns green.
5. Check `media/` — nothing new. In the Django admin, a `FaceTemplate`
   payload is opaque bytes.
6. Go to **Face verification**, pick a session, and scan the same student:
   green confirmation naming them, and the register for that session now
   shows them Present by Face.
7. Scan someone unenrolled: the panel names Student ID + manual confirmation.
8. Scan the same student twice: still one `AttendanceRecord`.
9. Revoke consent from the profile tab, confirm the oxblood dialog, and
   rescan: no match, and the templates are gone from the admin.
10. Stop the server, rename `cv2` in `.venv` (or set a break), restart, and
    confirm every page still loads and the desk reports no match rather than
    erroring.
11. Sign in as the lecturer `e.mwangi@northbridge.ac.ke`: the desk is
    reachable, the consent and capture screens return 403 with an
    explanation, and the sidebar is unchanged.
12. Sign in as the timetable officer `j.barasa@northbridge.ac.ke`: all three
    return 403.
13. Tab through session select, scan, the consent checkbox and the revoke
    dialog without a mouse; the focus ring is visible at every stop.
14. Turn JavaScript off and reload the desk: the page renders, states its
    three controls, and offers `Open manual register`.
