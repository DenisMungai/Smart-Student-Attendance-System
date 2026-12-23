# Smart Student Attendance System — Design

**Date:** 16 December 2026
**Status:** Awaiting approval
**Design source:** `Smart Student Attendance System.md` (UI spec v1.0) + `UI_Design/*.png` (18 screens)
**Coursework source:** project objective brief, sections A–G

---

## 1. Intent and why

Build a working, demonstrable attendance management application for university
classes, as specified by the coursework brief, presented through the exact
institutional interface already designed in the UI spec and screenshots.

Two audiences must both be satisfied:

1. **The marker.** Every lettered requirement in the brief (A student
   registration, B lecturer management, C course and class management,
   D attendance recording, E attendance analysis, F facial recognition,
   G reporting) must be visibly working, backed by a real database, with
   reports and an optional image-based recognition feature.
2. **The design.** The screenshots are not a mood board. They are the
   specification. A reviewer should be able to put a screenshot beside the
   running app and see the same thing.

The system is an **institutional registry tool**, not a generic dashboard.
It is used by staff during a live class, so the attendance register is the
screen that must be fastest and least ambiguous.

---

## 2. Goals

- Implement all 18 screens in the UI spec, faithful to its tokens, type scale,
  spacing, component hierarchy and status vocabulary.
- Cover brief sections A–G with real, persisted behaviour — not mock screens.
- Keep attendance records auditable: who changed what, when.
- Make facial recognition genuinely functional, genuinely optional, and
  genuinely consent-gated.
- Run on one machine with a short, boring setup: clone, install, migrate, seed,
  run. No Docker, no Node, no compilers, no model downloads.

## 3. Non-goals

- Student-facing login. The UI spec is explicit that users are registry staff;
  the brief's "student registration" means staff creating student records.
  Students remain records, not users. (Staff self-service *is* now in scope:
  §12.3 opened a public sign-up route at the user's request.)
- Timetable generation, grading, fees, LMS integration, SMS/email delivery.
- Mobile apps. The design target is a 1440–1496 px desktop workspace.
- Production hosting concerns: Postgres, Docker, CI, horizontal scaling.
- Real-time push (WebSockets). Polling where liveness is needed is enough.
- Bulk import, report scheduling, a custom report builder, outbound contact and
  in-app notifications. These controls appear in the screenshots but have no
  specified behaviour, no backing model and no delivery channel. They are
  **omitted from the UI entirely** (decision 15).

## 4. Anti-goals

Things that would make this a failure even if it technically ran:

- **Facial recognition as the only path to attendance.** The brief and the UI
  spec both forbid it. Manual entry stays adjacent and always available.
- **Storing raw student face photographs as biometric data**, or enrolling a
  face without a recorded, explicit consent record.
- **Reports generated from whatever is on screen.** Spec §11: reports are
  generated from saved records.
- **A hard-coded 75% at-risk threshold.** Spec §6.9: it is a policy value,
  configurable in settings.
- **Colour-only status.** Spec §4.6 and §9: every chip carries a readable label.
- **A pretty shell over a fake database.** Seed data exists to populate the
  demo, not to replace persistence.

---

## 5. Constraints

| Constraint | Source | Consequence |
|---|---|---|
| Python | User | Rules out a JS/TS stack |
| Windows 11, Python 3.12.10, pip 26.2.1 | Environment check | No build-from-source dependencies (no dlib) |
| "Easy and not painful to build" face recognition | User | OpenCV LBPH, pip-only, no model download |
| Academic project / demo | User | SQLite, rich seed data, zero-step run |
| Desktop-first 1440 px, degrade to tablet and narrow | Spec §7 | CSS breakpoints at 1200 / 768 |
| WCAG 2.2 AA | Spec §9 | Contrast, focus states, label-not-colour, keyboard paths |
| Camera access requires a secure context | Browser | `localhost` is a secure context; documented |

---

## 6. Approaches considered

### A. Django + templates + HTMX — **chosen**

Django's ORM, migrations, custom user model, permission system, ModelForms with
inline validation, sessions, CSRF and pagination map directly onto what this
app is: nine entities, two staff roles, forms on most screens, tables on the
rest. The admin site is a free back door for demo data management.
HTMX (a single CDN script) handles roster status toggles, table filtering and
face-scan polling without introducing a bundler.

*Trades off:* Django conventions must be learned and followed; more files than a
Flask app of the same size.

### B. FastAPI + Jinja2 + SQLModel + Alembic

Modern and pleasant for JSON APIs, but this app is server-rendered forms. Auth,
sessions, CSRF, form validation, flash messages, pagination and an admin would
all be hand-written — several hundred lines of plumbing that Django already has,
tested, with nothing gained for a single-machine demo.

*Rejected:* highest effort-to-feature ratio of the three.

### C. Flask + SQLAlchemy + Flask-Login + WTForms + Flask-Migrate

The middle path. Workable, but assembles five libraries to reach where Django
starts, and each is a separate thing to configure, document and defend in a
write-up.

*Rejected:* all of Django's cost, less of its benefit.

### Rejected outright

- **Tkinter / PyQt desktop app** — every screenshot is a web layout with a
  browser-style shell. A desktop toolkit cannot reproduce it.
- **Streamlit / Gradio** — cannot express this design system at all.
- **React/Next front end** — a build toolchain, a second language, and an
  explicit non-goal for an academic demo.

---

## 7. The stack

| Layer | Choice | Note |
|---|---|---|
| Framework | Django 5.1.x | LTS-adjacent, stable on 3.12 |
| Database | SQLite | File-based, zero setup |
| Templates | Django Template Language | Server-rendered |
| Interactivity | HTMX 2.x via CDN, with a vendored local copy | No build step |
| CSS | Hand-written, CSS custom properties from spec §4.1 | No framework, no build |
| Fonts | Libre Baskerville + DM Sans (Google Fonts, local fallback stack) | Spec §4.2 |
| Charts | Server-rendered inline SVG + CSS meters | Values always rendered as text |
| Images | Pillow | Student photo handling |
| Face detection | `opencv-contrib-python` Haar cascade (bundled with OpenCV) | No download |
| Face recognition | `cv2.face.LBPHFaceRecognizer` | Pure pip, incremental `update()` |
| Encryption at rest | `cryptography` (Fernet) | Face templates only |
| PDF reports | ReportLab | |
| Excel reports | openpyxl | |
| CSV reports | stdlib `csv` | |
| Config | `django-environ` + `.env` | Secret key, encryption key |
| Tests | pytest + pytest-django | |
| Lint/format | ruff | One tool, fast |

---

## 8. Data model

Django apps, each owning its entities:

### `accounts`
- **`StaffUser`** (`AbstractUser`) — the brief's "lecturer account details" and
  the spec's "Staff account". Fields: `staff_id` (unique), `full_name`, `email`
  (login identifier), `phone`, `department` (FK), `role`, `title`, `is_active`,
  `must_change_password`, `last_login`.

  `must_change_password` is set when an administrator issues an initial or
  replacement password (decision 16) and cleared when the lecturer chooses
  their own. It is what backs the amber **Pending reset** chip in
  `lecturers.png`; `is_active=False` outranks it, and the three states
  (Active / Pending reset / Inactive) are decided once, in
  `StaffUser.account_state`.

  **Four roles**, matching the user types the UI spec names throughout:
  `ADMIN` (Registry Administrator), `FACULTY_COORDINATOR`,
  `TIMETABLE_OFFICER`, `LECTURER`.

  A lecturer **is** a `StaffUser` with `role=LECTURER` — not a parallel table.
  This keeps "assigned courses" a simple FK and avoids two sources of truth for
  a person's identity. Permissions are a matrix, not a hierarchy — see
  decision 6.

### `academics`
- **`Department`** — name, code.
- **`Programme`** — name, code, `department` FK.
- **`AcademicYear`** — label (`2026/27`), start, end, `is_current`.
- **`Semester`** — `academic_year` FK, label (`Semester I`), start, end, `is_current`.
- **`Course`** — `code` (`CSC 214`, unique), `slug` (`csc-214`, unique,
  derived from the code in `save()` because the code contains a space and the
  URL must not), `title`, `lecturer` FK → StaffUser (limited to
  `role=LECTURER`), `department` FK (derived from the lecturer in `save()`:
  `courseCreate.png` has no department field), `semester` FK, `venue`,
  `weekday`, `start_time`, `end_time`, `expected_enrollment` (nullable; the
  planning figure the create form collects, never what the directory's
  `Enrolled` column shows), `is_active`. Brief C: code, title, assigned
  lecturer, venue, semester, academic year. The recurrence fields produce the
  `Mon · 10:00–12:00` schedule string in `courses.png` and drive session
  generation (decision 10).
- **`ClassSession`** — `course` FK, `session_date`, `start_time`, `end_time`,
  `venue` (defaults from course), `status`
  (`SCHEDULED` | `LIVE` | `COMPLETED` | `CANCELLED`). Brief C: class date,
  starting time, ending time. Spec §11: each class session is a distinct record.
- **`Enrollment`** — `student` FK, `course` FK, `enrolled_on`. Drives roster
  membership and the "86 enrolled" counts.

### `students`
- **`Student`** — `student_id` (unique, brief A.1), `registration_number`
  (unique, A.2), `full_name` (A.3), `programme` FK (A.4), `department` FK (A.5),
  `year_of_study` (A.6), `phone` (A.7), `email` (A.8), `photograph` (A.9),
  `status` (`ACTIVE` | `ARCHIVED`), `created_at`.

### `attendance`
- **`AttendanceRecord`** — `session` FK, `student` FK, `status`
  (`PRESENT` | `LATE` | `ABSENT` | `EXCUSED`), `arrival_time`,
  `departure_time`, `method` (`MANUAL` | `FACE`), `note`, `marked_by` FK,
  `marked_at`. Unique together (`session`, `student`). This is the
  student–session relationship the spec §11 requires.
- **`RegisterSaveAudit`** — `session` FK, `saved_by` FK, `saved_at`,
  `rows_changed` (int), `change_detail` (JSON). Spec §6.8: the save must
  preserve an audit trail of staff member, timestamp and changed rows.

  *Recorded at build (step 6).* `change_detail` is a list of
  `{student_id, student, field, from, to}`, one entry per changed value, with
  `field` one of `status`, `arrival`, `departure`; `rows_changed` counts
  students, not entries. The list is capped at 200 entries so one save over a
  very large roster cannot write a blob nobody reads — the count stays exact.
  A save that changed nothing writes **no** audit row: AGENTS.md §10.5 asks
  for one row listing all changed rows, and with nothing changed there is
  nothing to list. All FKs are `PROTECT`; attendance history is never deleted.
- **`AttendanceWarning`** — `student` FK, `course` FK (nullable, for an
  overall warning), `stage` (`FIRST` | `SECOND` | `FINAL`),
  `attendance_rate_at_issue`, `issued_by` FK, `issued_at`, `next_action`,
  `status` (`OPEN` | `ACKNOWLEDGED` | `RESOLVED`).

### `faces`
- **`FaceConsent`** — `student` OneToOne, `explained_confirmed` (bool),
  `granted_at`, `granted_by` FK, `revoked_at`, `revoked_by` FK.
  Enrollment is blocked unless an active consent row exists.
- **`FaceTemplate`** — `student` FK, `payload` (Fernet-encrypted bytes),
  `algorithm_version`, `created_at`. See §10 for what the payload is and why.
- **`FaceVerificationLog`** — `attempted_at`, `session` FK (nullable),
  `matched_student` FK (nullable), `outcome`
  (`MATCH` | `NO_MATCH` | `LOW_CONFIDENCE` | `NO_CONSENT` | `ERROR`),
  `confidence`, `operator` FK.

### `reports`
- **`GeneratedReport`** — `name`, `report_type`
  (`DAILY` | `WEEKLY` | `MONTHLY` | `COURSE` | `STUDENT`), `scope` (JSON:
  department / course / student / period, plus the readable `label` the
  archive prints), `period_start`, `period_end`, `generated_by` FK (PROTECT —
  a report outlives its author's deactivation), `generated_at`, `format`
  (`PDF` | `XLSX` | `CSV`), `file`, and `payload` (JSON). Backs the "Recent
  reports" archive.

  `payload` holds the report builder's output as it stood when the report was
  issued; see decision 17. `file` is stored under `REPORT_STORAGE_ROOT`
  (`private/reports/`), **outside `MEDIA_ROOT`**, with a
  `secrets.token_urlsafe` component in its name, and is reachable only
  through the authenticated, role-checked download view — a generated report
  names students and their attendance, which §17 forbids serving from an
  unauthenticated path.

### `policy`
- **`SystemPolicy`** — singleton. `at_risk_threshold` (default 75),
  `late_after_minutes` (default 10), `warning_stages`,
  `institution_name` (default "Northbridge University"), `registry_label`
  (default "University Registry").

  `warning_stages` is a `JSONField` holding exactly three entries, validated on
  save: stages `FIRST`, `SECOND`, `FINAL` in that order, each with an integer
  `threshold` 0–100, strictly descending. Default `75 / 65 / 50`. Step 7 picks
  the lowest stage a student's rate falls below.

  The singleton is reached through `SystemPolicy.load()`, which creates the row
  on first read, so no caller handles a missing policy. A second row and any
  delete are both refused with an explanation rather than silently absorbed.
  Spec §6.9 requires the threshold to live here, not in code.
  There is deliberately **no `time_format` field** — decision 3 fixes 24-hour
  time system-wide, and a user-editable setting would contradict it.

---

## 9. Decisions made in this design

These were not specified and are my calls. They are cheap to change.

1. **Attendance rate formula.**
   `rate = (present + late) / (total sessions − excused)`.
   A late arrival still attended. An excused absence is documented and approved,
   so it should not punish the student — it leaves the denominator.
   Exposed as a single function so a marker can see and change it.
2. **"Late" is derived, then editable.** When a register is saved with an
   arrival time later than `start_time + late_after_minutes`, status defaults to
   `LATE`. Staff may override. Overrides are audited.
3. **24-hour time everywhere.** Spec §10 says pick one convention; rosters
   already use 24-hour and that is the operational screen.
4. **Dates render `DD Month YYYY`** in views, ISO in exports.
5. **Login is by university email**, matching the login screenshot's "University
   email" field, not a username.
6. **Permissions are a four-role matrix, enforced server-side.**
   Scoping alone is not enough; some screens are barred outright.

   | Screen area | Admin | Faculty coordinator | Timetable officer | Lecturer |
   |---|:--:|:--:|:--:|:--:|
   | Overview | ✓ | ✓ | ✓ | ✓ own |
   | Students: directory, profile | ✓ | ✓ | — | ✓ own students |
   | Students: register, archive | ✓ | — | — | — |
   | Lecturers: directory, profile | ✓ | ✓ read | — | — |
   | Lecturers: create, deactivate | ✓ | — | — | — |
   | Courses & sessions: view | ✓ | ✓ | ✓ | ✓ own |
   | Courses & sessions: create, edit | ✓ | — | ✓ | — |
   | Attendance register | ✓ | ✓ | — | ✓ own |
   | Analysis | ✓ | ✓ | — | ✓ own |
   | Warnings: view | ✓ | ✓ | — | ✓ own |
   | Warnings: issue | ✓ | ✓ | — | — |
   | Reports | ✓ | ✓ | — | ✓ own |
   | Face verification desk (`faces.verify`) | ✓ | — | — | ✓ own sessions |
   | Face consent, enrollment, revocation (`faces.enroll`) | ✓ | — | — | — |
   | Settings: own profile | ✓ | ✓ | ✓ | ✓ |
   | Settings: System policy | ✓ | — | — | — |

   The two face rows were one row until build-order step 9 split them
   (decision D1 below). AGENTS.md §11 grants a lecturer "their own courses,
   sessions, students, analysis, reports and face verification" — face
   verification, and nothing further — and `faceConsent.png` shows the
   Registry Administrator recording consent. Recording biometric consent,
   capturing samples and withdrawing consent are registry acts.

   "own" means scoped by queryset to courses the user is assigned to.
   A barred screen returns **403 with an explanation**, not a hidden link —
   the sidebar stays identical to the screenshots for every role.
   The matrix lives in one place, `core/permissions.py`, and is unit tested
   role-by-role.
7. **Deactivating a lecturer never deletes attendance history** (spec §6.7).
   Archiving a student likewise — `status=ARCHIVED`, records retained.
8. **The spec's duplicate section numbers** (6.7, 6.11, 6.12 each appear twice)
   are treated as distinct screens; all are built.
9. **Seed data is demo-sized, with screenshot-accurate names.**
   Roughly 60 students, 6 courses, 4 lecturers across 3 departments, 2 weeks of
   sessions, a few hundred attendance records. Named records match the
   screenshots exactly — Amina Mwangi as Registry Administrator, CSC 214 Data
   Structures, EDU 306 Curriculum Studies, BIT 220 Systems Analysis, ACC 102,
   LAW 201, Academic Year 2026/27 Semester I.

   **Accepted deviation:** headline figures will not read 1,842 students or
   1,284 present. Layout, components and tokens match the screenshots; the
   magnitudes do not. This is the deliberate trade for a seed that runs in
   seconds and a database a reviewer can actually inspect. Every figure shown
   is still computed from real `AttendanceRecord` rows — the anti-goal is a
   fake database, not a small one.

10. **Class sessions are generated from course recurrence.**
    Creating a course with a weekday and time generates one `ClassSession` per
    week for the semester. `+ Create class` on the course page adds or extends
    sessions. Without this nothing explains `courses.png`'s `Mon · 10:00–12:00`
    schedule string or a term's worth of sessions.

11. **Enrollment gets a small management surface.** A "Manage enrolment" panel
    on the course detail page adds and removes students. The 18 screenshots
    have no such screen, but rosters cannot exist without it and brief C is
    otherwise half-demonstrable. It follows the existing panel and data-table
    components, so it introduces no new visual language.

12. **Attendance register row behaviour.** The screenshots show a checkbox, an
    arrival column and a status chip, but no control that produces either.
    Resolved as:
    - The checkbox marks **Present** and stamps `arrival_time`. Within the
      session window it stamps the current time; outside it (backfilling a past
      session) it stamps `session.start_time`, so a late save never marks a
      whole class Late.

      *Recorded at build (step 6).* The stamped time is then read by
      `derive_status`, so a student ticked three quarters of an hour into the
      class is stored as **Late**, not Present. "Marks Present" and the derived
      late of AGENTS.md §10.3 meet here, and deriving wins: storing `Present`
      against a 10:45 arrival would make the record contradict itself, and
      Late would be unreachable through the screen's primary control. Staff can
      still override to Present, and the override is audited.
    - The status chip is a **button** opening Present / Late / Absent /
      Excused. Keyboard reachable, which an acceptance criterion requires.
    - `arrival_time` and `departure_time` are editable inline.
    - The register **paginates at 50** with search. "Mark all present" applies
      to the filtered roster and asks for confirmation naming the count.
    - One save writes **one** `RegisterSaveAudit` row listing every changed row.

13. **The face verification desk requires a class session.**
    `AttendanceRecord` is unique on (`session`, `student`) and cannot exist
    without one, and `facial.png` has no selector. A session selector is added
    to the camera panel header. It defaults to the session the operator arrived
    from (`?session=`), and when opened cold it must be chosen explicitly —
    never inferred, because concurrent live sessions are normal.

14. **Face enrollment capture is a 19th screen.** `faceConsent.png` ends at
    "Continue to camera" and no screenshot follows. The capture screen reuses
    the verification desk's camera panel layout and captures **5 samples** for
    LBPH. Designed from the spec's component vocabulary, not invented freehand.

15. **Unspecified controls are omitted, not faked.** Import students, Import
    timetable, Schedule report, Create custom report, Contact, and the
    notification bell have no specified behaviour, no backing model, and in
    several cases need a delivery channel that is an explicit non-goal.
    They are **removed from the UI**. Report format choice (PDF / XLSX / CSV),
    which the model does support, becomes a real selector on each report card.

    **Accepted deviation:** these screens will differ from their screenshots by
    the absence of those controls. Omitting them was chosen over dead buttons.
    The full list is reproduced in `AGENTS.md` §9.8 so it stays visible.

16. **Lecturer credentials.** No email is sent — delivery is a non-goal. An
    administrator sets an initial password from the lecturer profile, and in
    development the invitation is written to the server console. The
    screenshots' "an account invitation will be sent" and "managed by ICT
    Services" copy is retained, with a short development note beside it.

17. **The report period selector resolves the first report card.**
    `reports.png` shows three report cards, but brief G requires five report
    types and `report_type` holds five. `reportPreview.png` settles which
    reading is right: it is a *monthly* report, which is not one of the three
    cards, so the three cards cannot be the whole set. The `Report period`
    filter therefore selects the granularity of the first card, which
    retitles itself — Today → "Daily attendance report", This week → Weekly,
    This month → Monthly. All five types are reachable, the screenshot's
    three-card grid is unchanged, and the preview's own title becomes
    reproducible. The card's description names the resolved period in words
    ("Class-by-class presence for 01–31 October 2026"), so the retitling is
    never silent.

18. **A generated report is a snapshot, not a live view.**
    `GeneratedReport.payload` stores the builder's output, and the preview,
    the download and every later re-export render that stored payload rather
    than re-querying. Re-querying would let a report issued on 3 November
    quietly change when November's registers are saved — the same argument as
    `AttendanceWarning.attendance_rate_at_issue`. It is what makes a report an
    official record rather than a view of today's database.

    The two format buttons beside the preview re-render from that same stored
    payload, so an exported XLSX cannot disagree with the PDF beside it, and
    re-exporting writes no second `GeneratedReport` row: it is the same
    report, read differently.

---

## 10. Facial recognition design

**Engine:** OpenCV Haar cascade for detection, `cv2.face.LBPHFaceRecognizer`
for 1:N matching. Chosen because it installs with one `pip install
opencv-contrib-python`, needs no compiler and no downloaded model, and runs on
CPU in milliseconds — the user's stated requirement.

**Flow:**
1. **Consent** (`faceConsent.png`) — purpose, stored data, access, retention and
   withdrawal are shown; staff confirm the form was explained; a `FaceConsent`
   row is written. No consent, no enrollment. This is a hard server-side gate.
2. **Enrollment** — browser captures frames via `getUserMedia`, posts them to
   the server, server detects the face, normalises to 160×160 grayscale, and
   stores it encrypted.
3. **Verification** (`facial.png`) — a frame is posted, detected, matched
   against the trained recogniser. Above the confidence threshold: green
   confirmation with the student identity, and an `AttendanceRecord` with
   `method=FACE`. Below it, or no match: the screen explains the manual step
   (spec §6.11 — "explain the next manual step instead of a generic error").
4. **Revocation** — deletes templates, marks consent revoked, retrains the
   recogniser, logs the action.

**On "encrypted template, not an image copy" (spec §6.11).**
LBPH is trained from image samples; it cannot be trained from a histogram alone.
Being honest about this rather than pretending otherwise:

- The original student photograph is **never** used as biometric data.
- What is stored is a derived artefact: a cropped, aligned, 160×160 grayscale
  face patch — not a recognisable portrait file in the media directory —
  **encrypted at rest with Fernet (AES-128-CBC + HMAC)**, with the key in
  `.env`, never in the database and never in version control.
- Templates live in the database, not on disk, so a stolen media folder yields
  nothing.
- Incremental enrollment uses `recognizer.update()`, so adding one student does
  not require decrypting everyone else's.
- Keeping the encrypted patches (rather than only the trained model file) is a
  deliberate trade-off: it is what makes consent revocation and model rebuild
  possible. The alternative — an opaque, unrebuildable model blob — would make
  "delete my face data" unverifiable.

This trade-off is documented in the app's own privacy panel, not just here.

**Fallback is structural, not decorative.** The face verification screen carries
an "Open manual register" action at the top; the attendance register never
requires the camera; and `FaceEngine` sits behind a small interface with a
`NullFaceEngine` that returns `NO_MATCH`, so the app runs fully with OpenCV
absent or no camera attached.

### 10.1 Decisions taken while building it (step 9)

Ten decisions the sections above left open. D1 and D2 were confirmed with the
user; the rest follow from rules already written down.

- **D1 — the `faces` matrix cell splits in two.** `faces.verify` is ADMIN +
  LECTURER (own-scoped); `faces.enroll` is ADMIN alone and covers the consent
  screen, the capture screen and revocation. Decision 6 above carries the
  split, and `tests/test_permissions_matrix.py` asserts both cells.
- **D2 — the match threshold is a centralised constant, not policy.**
  `FACE_MATCH_MAX_DISTANCE` lives in `core/services/face_engine.py`. AGENTS.md
  §10.4's "policy, not constants" names the at-risk threshold, the late window
  and the warning stages; §8's `SystemPolicy` field list has no face
  threshold, and adding one would oblige Settings to render a control no
  screenshot shows. A match threshold is a property of the recogniser, not of
  the institution's attendance rules.
- **D3 — distance in, confidence out.** LBPH returns a *distance*, lower being
  better. `FaceVerificationLog.confidence` stores a 0–1 figure derived from it,
  because a column named "confidence" that counts downwards is a trap: a later
  reader comparing it the obvious way would accept every wrong face.
- **D4 — two actions on the consent screen, one of which saves and leaves.**
  `Save consent` and `Continue to camera` write the same `FaceConsent` row and
  differ only in where they go next. Neither can write one with the checkbox
  clear: that is a field error, so the reason is stated rather than mimed by a
  disabled button.
- **D5 — consent is re-grantable, and revocation is not a delete.** Revoking
  stamps `revoked_at` / `revoked_by` and deletes the templates; the consent row
  stays, because a record that vanished on revocation would destroy the
  evidence that consent was given and withdrawn. Re-granting clears the stamps
  on the same row.
- **D6 — the desk's session selector is required, never inferred.** It defaults
  to `?session=` when the operator arrived from a register and must otherwise
  be chosen. Concurrent live sessions are normal, so "the live session" is not
  a thing the desk may guess (AGENTS.md §12.9).
- **D7 — a frame is processed and discarded.** The view holds the bytes in
  memory, hands them to the service, and keeps only the derived patch — and
  only during enrollment, where consent exists. Verification keeps nothing but
  the log row.
- **D8 — the recogniser is rebuilt from stored templates, not cached to disk.**
  A model file would be a second copy of biometric data outside the encrypted
  column and outside revocation's reach. The engine trains from the decrypted
  patches in memory, cached per process and invalidated whenever a template is
  added or deleted.
- **D9 — `NullFaceEngine` is selected by import failure, not by a setting.**
  `get_engine()` attempts the OpenCV engine and falls back, logging once at
  WARNING. A setting would let a misconfiguration silently disable verification
  on a working install.
- **D10 — no consent, no enrollment, enforced in the service.**
  `enroll_student()` raises `ConsentMissing` before it looks at a frame, and a
  test calls it directly with no consent row to prove the gate does not depend
  on a view (AGENTS.md §12.1: "not only in the UI").
- **D11 — a scan may only name a student on the session's own roster.** The
  recogniser is trained per course, from the enrolled students alone, and the
  match is checked against `Enrollment` again before a record is written.
  `register.save_register` raises `RosterChanged` for a submitted student who
  is not enrolled, because enrolment is the only origin of a roster (AGENTS.md
  §8); a face-marked arrival may not be the one way round that rule. Narrowing
  before the comparison rather than after it also means an out-of-roster
  student's patches are never decrypted for a session they have nothing to do
  with, and removes a class of wrong answer where a stranger from another
  course is the nearest neighbour and shadows the student actually present.
  The trained course is cached, so the rebuild happens once per session rather
  than once per scan.

Two modules carry step 9's logic beyond the two the brief named.
`core/services/face_engine.py` owns pixels and `core/services/face_templates.py`
owns what is stored; neither may touch the ORM, because §12.2 requires the
application to run with OpenCV absent and because the engine is unit tested
without a database. The consent gate, the attendance write and the logging
therefore live in a third service, `core/services/faces.py`, which is the only
one of the three that touches models and the only one where those rules could
honestly sit.

---

## 11. Project structure

```text
smart_attendance/
├── manage.py
├── requirements.txt
├── .env.example
├── README.md
├── AGENTS.md
├── config/                 # settings, urls, wsgi
├── apps/
│   ├── accounts/           # StaffUser, auth, settings screen
│   ├── academics/          # Department, Programme, Course, ClassSession
│   ├── students/           # Student directory, registration, profile
│   ├── attendance/         # Register, analysis, warnings
│   ├── faces/              # Consent, enrollment, verification
│   ├── reports/            # Generation, preview, archive
│   └── policy/             # SystemPolicy singleton
├── core/
│   ├── services/           # attendance_stats, report_builder, face_engine
│   ├── templatetags/       # chips, meters, svg charts, date/time filters
│   └── mixins.py           # role enforcement
├── templates/
│   ├── base/               # shell: sidebar, topbar, page header
│   ├── components/         # panel, data_table, metric_card, chip, form_field
│   └── <app>/              # one folder per app
├── static/
│   ├── css/tokens.css      # spec §4.1 and §4.3, verbatim
│   ├── css/app.css
│   ├── js/                 # camera.js, roster.js
│   └── vendor/htmx.min.js
└── tests/
```

**Layering rule:** views are thin. Anything that computes (attendance rates,
risk, report contents, face matching) lives in `core/services/` and is unit
tested without HTTP. Templates display; they do not calculate.

---

## 12. Build order

1. **Foundation** — project, settings, `StaffUser`, login screen, application
   shell (sidebar, top bar, page header), `tokens.css`. The shell is built once
   and reused; it is the single highest-leverage piece.
2. **Reference data** — Department, Programme, AcademicYear, Semester, policy
   singleton, seed command.
3. **Students** — directory, registration, profile. (Brief A)
4. **Lecturers** — directory, creation, profile. (Brief B)
5. **Courses and sessions** — directory, creation, detail. (Brief C)

**Steps 4 and 5 were built in the reverse order.** All three lecturer screens
read `Course` — the directory's "Assigned courses" count, the profile's
assigned-courses table and the create form's multi-select — while `Course`
needs nothing from the lecturer screens, because `Course.lecturer` is an FK to
`StaffUser`, which step 1 delivered. The dependency runs one way only, so
courses shipped first. Step 5 also implements the lecturer own-scoping that
`core/services/student_directory.visible_students` had deferred.
6. **Attendance register** — the operational screen, with audit. (Brief D)
7. **Analysis and warnings** — metrics, meters, donut, thresholds. (Brief E)
8. **Reports** — generation, preview, archive, PDF/XLSX/CSV. (Brief G)
9. **Faces** — consent, enrollment, verification desk. (Brief F)
10. **Settings**, responsive passes, accessibility pass, tests. (Brief, and
    the last step.)

Each step ends with the screen matching its screenshot. **All ten are
complete**: step 10 delivered the Settings screen, deleted `PlaceholderView`
and `templates/placeholder.html` -- nothing is pending any more -- and ran
the responsive and accessibility passes over all 19 surfaces, leaving
structural guards behind so a later change cannot quietly undo them.

---

## 12.1 Decisions taken while building step 10

Ten decisions the sections above left open. D2 was confirmed with the user;
the rest follow from rules already written down.

- **D1 -- the System tab is the policy editor, and it is this step's
  acceptance criterion.** It holds `at_risk_threshold`, `late_after_minutes`,
  the three `warning_stages` thresholds, `institution_name` and
  `registry_label`. ADMIN only, by the `settings.policy` cell of decision 6.
  A non-admin is not offered the tab *and* is refused the URL and the POST:
  hiding a tab is presentation, never protection (AGENTS.md section 11).
- **D2 -- the Notifications tab is dropped. (Confirmed with the user.)**
  AGENTS.md section 9.8 already removed its only content as
  delivery-dependent; a tab whose body explains why it is empty is worse than
  one that is not there. Section 9.8 now records the removal of the tab
  itself. The Profile tab's "Notification preferences" row is unaffected.
- **D3 -- the screenshot's single sign-on copy is kept, with a development
  note.** Decision 16 set the precedent for the lecturer invitation text. The
  cream notice keeps its wording; a muted line beside it says that in this
  build the registry sets passwords directly and the Security tab changes
  your own. Keeping the copy and silently lying would be worse than either.
- **D4 -- "below the 75% threshold" is rendered from policy, never typed.**
  That number is exactly what `SystemPolicy.at_risk_threshold` holds, and a
  bare 75 in attendance copy is a defect (AGENTS.md section 10.4). The
  Profile tab reads the live value, and a test asserts it.
- **D5 -- role is displayed, never edited.** It keeps the field's appearance
  but is `readonly` with `aria-disabled`, and it is not a field of
  `StaffProfileForm` at all -- the field list is the enforcement, the HTML
  attribute is only the signal. `readonly` rather than `disabled` because a
  disabled control some screen readers skip would hide a user's own role from
  them (UI spec section 9). `staff_id` is printed and posted by nothing.
- **D6 -- one screen, three forms, one `Save changes`.** The header button
  submits whichever tab is open, through the `action_form` variant of
  `page_header`. Each tab is its own `<form>` posting to its own URL, so a
  rejected profile save cannot discard an unsaved policy edit.
- **D7 -- tabs are URLs, not JavaScript.** `?tab=security`, as the student and
  lecturer profiles already do. The screen works with scripting off, every tab
  has an address a keyboard user can reach, and the back button behaves.
- **D8 -- the responsive pass fixes, it does not redesign.** Six gaps were
  found at 375 px and closed with the tokens and the two queries already in
  use. No new breakpoint, no raw px, and no change to the desktop rendering
  the screenshots specify.
- **D9 -- the accessibility guards are structural.** A test can assert one
  `h1` per screen, a caption and `scope` on every table, text in every chip
  and a name on every control. It cannot assert a contrast ratio from a
  template, so contrast is computed against `tokens.css` with the WCAG 2.2
  formula. Two pairs fall short and are named rather than edited away:
  `--muted-600` on `--canvas-100` at 4.46:1, and `--amber-700` on the amber
  chip surface at 3.28:1 -- the latter cannot reach 4.5:1 on any ground, so
  fixing it would mean changing a UI spec 4.1 token, which section 9.1 puts
  beyond this project's reach.
- **D10 -- `PlaceholderView` is deleted, not left behind.** The class, its
  template and the test that asserted its text all go. A scaffold nothing
  uses is how dead code starts.

Three raw px values the sweep found in `app.css` -- the summary card's 240 px,
the meter label's 160 px and an inline field's 260 px basis -- moved into
`tokens.css`, which AGENTS.md section 9.1 makes the only file allowed to hold
one. The sidebar's three group labels stopped being `<h2>` elements, because
they precede every page's `<h1>` and put the document's headings out of order;
they are paragraphs now, still named by `aria-labelledby`.

---

## 12.2 Staff accounts (added after step 10, at the user's request)

The user asked for a way to create new accounts from the UI and chose
**admin-only** over a public sign-up page. Nothing below opens a public route.

Inspecting the build first changed what the work was. `lecturerRegister.png`
already draws an **Account role** select, and `LecturerForm` already offered
all four roles -- so an administrator could already create a faculty
coordinator. The gaps were everything after that: `department` was required
of every role although `StaffUser.department` is nullable precisely so an
administrator need not have one; `assigned_courses` was offered whatever the
role; and `visible_lecturers()` filters `role=LECTURER`, so a coordinator
created that way **appeared on no screen afterwards** and their profile 404ed,
leaving no way to set their password or deactivate them.

- **D1 -- the surface is a fourth Settings tab, not a tenth sidebar item.**
  The sidebar is fixed at nine entries by every screenshot and by a test.
  Settings is already the Administration screen and already holds an
  ADMIN-only tab. `settings.png` draws four tabs and step 10 left three, so a
  **Staff** tab returns the strip to the screenshot's width.
- **D2 -- it reuses the `lecturers.manage` cell.** Creating and deactivating
  staff is the authority decision 6 already gave the administrator alone.
  **Decision 6 is unchanged**, and no cell was invented.
- **D3 -- `LecturerForm` became `StaffAccountForm`, with `LecturerForm` kept
  as the subclass carrying the screenshot's wording.** Behaviour lives in the
  base, wording in the subclass; `/lecturers/add/` is byte-for-byte the screen
  `lecturerRegister.png` specifies, and its 50 existing tests are the guard.
- **D4 -- department is required of a lecturer and of nobody else**, and a
  non-lecturer is saved holding no courses whatever was posted. An empty
  submission is judged as a lecturer, because the untouched control reads
  Lecturer.
- **D5 -- `visible_staff()` sits beside `visible_lecturers()`**, which is
  untouched: `lecturers.png` lists lecturers and must keep doing so.
- **D6 -- an administrator may not deactivate their own account.** An
  application whose last administrator deactivated themselves cannot be
  repaired from inside itself.
- **D7 -- no new model, no migration, no new dependency.**
- **D8 -- the account is created exactly as a lecturer's is:** unusable
  password, `must_change_password`, invitation to the server console, never
  an email and never a logged password (decision 16). The invitation now
  names the role and the screen that issues the first password, which differ
  by role.

**One departure from the approved prompt.** Its acceptance criterion 3 asked
that assigned courses be "absent for every other role". Hiding it on the role
chosen needs the page to react before submission, which means JavaScript, and
the stack forbids it (AGENTS.md section 7). The control is therefore always
rendered, says "Lecturers only -- a course chosen for any other role is
ignored", and `clean()` discards it. The *effect* the criterion asked for
holds; the control is visible rather than absent.

---

## 12.3 Public sign-up (added after §12.2, at the user's request)

**This reverses §12.2's central choice.** There, the user was offered a public
sign-up page and chose admin-only. On 2026-12-23 they asked for a "create an
account option for new users" on the login screen, were shown §12.2's record,
the §3 non-goal and the consequence — anyone who reaches the URL enters a
system holding student personal data and face biometrics — and chose
**immediate access**: no approval step, no inactive account, no email.

`/sign-up/` is therefore a public route, and the login page links to it.
§12.2's "Nothing below opens a public route" is superseded for this surface
only; everything §12.2 built stays exactly as it is.

- **D1 — the role is forced to `LECTURER`, server-side.** The form renders no
  role control and `StaffSignUpForm.save()` writes `Role.LECTURER` whatever
  the request contains. "Immediate access" was the decision; "any role for
  anyone" was not, and a public form that could mint a Registry Administrator
  would hand a stranger the system policy, every student record and the face
  templates. An administrator promotes from Settings → Staff.
- **D2 — no assigned courses.** `Course.lecturer` is a registry and timetable
  decision. A self-registered lecturer holds none, so the decision-6 "own"
  scoping shows them nothing until the registry assigns one. That is the
  property that makes an open route survivable, not an oversight.
- **D3 — `must_change_password` stays `False`.** The flag means "an
  administrator issued this password" (decision 16). Here the person chose
  their own, so the directory's amber "Pending reset" chip would be a lie.
  The account's chip reads **Active**.
- **D4 — a separate form, not a `StaffAccountForm` subclass.** The two agree
  on almost nothing: password handling, the role, the course control, the
  invitation log, and who may post. Sharing a base would tie the admin
  screen's 50 guarding tests to a public route. `StaffAccountForm` and
  `LecturerForm` are untouched.
- **D5 — decision 6 is unchanged and `core/permissions.py` is not edited.**
  A self-registered account lands on the existing Lecturer row of the matrix.
  Every other view keeps its `RoleRequiredMixin`.
- **D6 — no model change, no migration.** Every field already existed.
- **D7 — no email-domain restriction and no rate limiting.** Both are real
  exposures of an open route and both are features nobody asked for
  (AGENTS.md §18). Recorded here as an accepted choice rather than left as an
  oversight; either is a small addition when wanted.

**Known consequence, stated plainly.** With this route open, the registry no
longer controls who holds an account — only what a new account can reach.
D1 and D2 bound the blast radius to "a lecturer with no courses"; they do not
remove it. Closing the route later is deleting one URL, one view, one form,
one template and the login link.

## 13. Acceptance

- All 18 screens exist, routable, and visually match their screenshot at
  1440 px: sidebar 250 px, top bar 72 px, serif page titles, correct tokens —
  except for the controls listed in decision 15, and the magnitude of seeded
  figures per decision 9. Plus the two added surfaces: face enrollment capture
  (decision 14) and the enrolment panel (decision 11).
- Brief A–G each demonstrable end-to-end on seeded data.
- `AttendanceRecord` is the only source for every rate shown anywhere.
- Attendance rate, absenteeism, at-risk and warning logic are unit tested,
  including the excused-absence edge case.
- Threshold change in Settings visibly changes the at-risk count and the
  warnings list.
- Face enrollment is refused without consent; revocation removes templates;
  manual attendance works with the camera unplugged.
- Generated files carry institution name, period, scope, generated-by and
  timestamp (spec §6.10).
- Keyboard-only path through session selection, roster status change and report
  filters; visible focus states throughout.
- Every cell of the decision-6 permission matrix is covered by a test: each
  role reaches what it should and gets 403 on what it should not.
- `ruff check` and `pytest` clean.
- `README.md` gets a reviewer from clone to running app in five commands.

---

## 14. Left to the builder

- Exact Django app/module splits below the level named above.
- Form widget composition, template partial granularity, URL naming.
- Test case selection beyond the acceptance list.
- Icon set (inline SVG, matching the sidebar glyphs in the screenshots).
- Pagination page size, search field debounce, HTMX swap targets.

---

## Appendix A — Coursework brief, sections A–G

Reproduced verbatim so the implementation can be checked against it without
leaving the repository.

**Project objective:** To develop a computerized attendance application for
recording and monitoring student attendance in university classes.

**A. Student registration.** Students should create: 1. Student identification
number. 2. Registration number. 3. Full name. 4. Programme. 5. Department.
6. Year of study. 7. Telephone number. 8. Email address. 9. Student photograph.

**B. Lecturer management.** Lecturer identification number. Lecturer name.
Department. Assigned courses. Telephone number. Email address. Lecturer account
details.

**C. Course and class management.** Students should implement: 1. Course code.
2. Course title. 3. Assigned lecturer. 4. Class venue. 5. Class date.
6. Starting time. 7. Ending time. 8. Semester. 9. Academic year.

**D. Attendance recording.** The system should support: Recording student
attendance. Selecting the course. Selecting the class session. Recording
attendance dates. Recording arrival times. Recording departure times.
Identifying present students. Identifying absent students. Recording late
arrivals. Recording excused absences.

**E. Attendance analysis.** Students should create features for: 1. Calculating
attendance percentages. 2. Calculating absenteeism percentages. 3. Identifying
students with poor attendance. 4. Tracking attendance by course. 5. Tracking
attendance by student. 6. Comparing attendance across semesters. 7. Generating
attendance warnings.

**F. Facial recognition (advanced option).** Students who implement facial
recognition should include: Face image registration with consent. Face
detection. Face recognition. Matching captured faces with registered students.
Recording attendance after successful verification. Handling unsuccessful
recognition. A manual attendance alternative. Facial data must be securely
handled, and students should not use facial recognition as the only attendance
method.

**G. Reporting.** Daily attendance reports. Weekly attendance reports. Monthly
attendance reports. Course attendance reports. Individual student attendance
records. Attendance percentage charts.

**Expected deliverables:** A working attendance management application with a
database, attendance reports and optionally an image-based recognition feature.

### Coverage map

| Brief | Where it is built |
|---|---|
| A | `students` app — registration form, directory, profile |
| B | `accounts` app — lecturer creation, directory, profile, account actions |
| C | `academics` app — course creation with recurrence, session generation |
| D | `attendance` app — register, four statuses, arrival/departure, audit |
| E | `core/services/attendance_stats.py` — analysis screen, warnings |
| E.6 "compare across semesters" | Analysis screen, "Compare semesters" control |
| F | `faces` app — consent, enrollment, desk, manual fallback, logging |
| G | `reports` app — daily/weekly/monthly/course/student, charts on analysis |
