# Analysis and warnings — metrics, meters, donut, and the warning record

Build-order step 7 (design doc §12). Brief E, plus the charts half of Brief G
that the analysis screen carries.

---

## 1. Goal

Deliver the three screens that turn `AttendanceRecord` rows into support
signals, and the model that records what staff did about them:

1. **Overview dashboard** (`/overview/`) — replaces `core.views.OverviewView`,
   the placeholder that names "step 7" itself. `UI_Design/dashboard.png`.
2. **Attendance analysis** (`/analysis/`) — replaces `core.views.AnalysisView`.
   `UI_Design/analytics.png`.
3. **Attendance warnings** (`/analysis/warnings/`) — a new route, no
   placeholder today. `UI_Design/warnings.png`.

Plus:

- The `AttendanceWarning` model and its migration (design doc §8, lines
  228–231). `apps/attendance/models.py:18` records that it was deliberately
  deferred to this step.
- `core/services/attendance_stats.py` grows from the rate formula alone into
  the module Brief E names: cohort metrics, at-risk counts, course comparison,
  warning-stage derivation. The existing `attendance_rate` /
  `attendance_percentage` functions are not touched — everything added calls
  them.

Out of scope: the Reports centre, report preview, PDF/XLSX (step 8), faces
(step 9), the Settings form (step 10). The threshold this step reads is already
editable through the Django admin, which is how the acceptance criterion
"threshold change visibly changes the at-risk count" is demonstrated until
step 10 builds the Settings screen.

---

## 2. Documents read and screenshots viewed

**Documents**

- `AGENTS.md` — §6 layer boundaries, §9 UI fidelity (9.1 tokens, 9.5
  components, 9.6 charts, 9.7 responsive, 9.8 deviations), §10 attendance
  domain rules (10.2 rate formula, 10.4 policy-not-constants), §11 permissions,
  §15 interaction states, §16 accessibility, §18 code standards, §19 checks.
- `docs/superpowers/specs/2026-12-16-smart-student-attendance-system-design.md`
  — §8 `AttendanceWarning` fields (228–231) and `SystemPolicy.warning_stages`
  (253–258, including "Step 7 picks the lowest stage a student's rate falls
  below"), decision 6 matrix rows for warnings (302–303), §12 build order
  (487–511), §13 acceptance (515–537), coverage map row E (606).
- `Smart Student Attendance System.md` — §6.2 Dashboard (layout order,
  hierarchy, trend-panel and quick-action rules), §6.9 Attendance analysis,
  §6.11 Attendance warnings, §4.1/4.3 tokens, §5 component hierarchy, §7
  responsive, §8 interaction states, §9 accessibility.
- Context7, `/django/django` at 5.1: conditional aggregation
  (`Count("…", filter=Q(…))`), and the `values()`-then-`annotate()` grouping
  rule — `values()` before `annotate()` groups, `values()` with the aggregate
  inline does not. Every per-course and per-period tally in this step depends
  on getting that order right.

**Screenshots viewed**

- `UI_Design/dashboard.png` — date eyebrow, serif title, `Export summary`
  primary button top-right. Four KPI cards: Present today 1,284 (+6.8% vs last
  Monday, green), Attendance rate 88.4% (+2.1 pts this semester, green),
  Active classes 42 (8 currently in session, blue), Needs attention 37
  (Students below 75%, oxblood). Quick actions panel with a
  `Shortcuts for today →` link and four pale-blue tiles. Lower grid, two
  columns: "Today's attendance" column chart (bars at 08:00 82%, 10:00 94%
  oxblood, 12:00 76%, 14:00 88%, 16:00 69%, 18:00 51%; legend "Current period /
  Completed periods") beside "Classes in progress" (Course / Venue / Rate, rate
  as a coloured chip: CSC 214 96% green, EDU 306 78% amber, BIT 220 88% blue).
- `UI_Design/analytics.png` — `INSIGHTS` eyebrow, `Download analysis` button.
  Four KPI cards: Average attendance 88.4%, Absenteeism 11.6%, At-risk students
  37 (9 new this week, oxblood), Excused absences 4.8%. Lower grid: "Attendance
  by course" with five meter rows (CSC 214 94% green, BIT 220 88% green,
  EDU 306 78% amber, ACC 102 74% amber, LAW 201 91% green) and a
  `Compare semesters →` panel action, beside "Participation health" — a green
  SVG donut, centre `82%`, a `Healthy` chip in the panel header, caption
  "1,512 students above the 75% threshold", legend "Good standing 82% /
  Needs support 18%".
- `UI_Design/warnings.png` — **the sidebar's active item is Analysis**, which
  is what fixes the route and nav key below. `STUDENT SUPPORT` eyebrow,
  breadcrumb "Registry / Attendance warnings", `Export warning list` button.
  Four KPI cards: Students below 75% 37, Warnings issued 24, Follow-ups due 8
  (amber), Resolved this month 16. Toolbar: search "Search student or ID",
  "All warning stages", "All departments", right-aligned `Bulk issue warning`.
  Table: Student (person cell) / Programme / Attendance (chip) / Last present /
  Warning stage (chip) / Next action (button). Rows: Owen Maina, BCom
  Accounting, 62%, 12 Nov 2026, First warning, Review · Daniel Kiptoo, BA
  Education, 71%, 15 Nov 2026, Monitor, Contact · Aisha Njeri, BSc Information
  Technology, 68%, 14 Nov 2026, First warning, Review.

---

## 3. Existing code inspected

- `core/services/attendance_stats.py` — `attendance_rate` and
  `attendance_percentage`, both pure, both returning `None` for "no opinion
  yet" when the denominator is zero. Everything this step adds calls them.
- `core/services/student_directory.py` — `standing_for(percentage, policy)`
  and `_monitor_floor(policy)` already classify a student as good / monitor /
  at-risk against the policy; `attendance_summary`, `percentage_for`,
  `build_rows`, `csv_rows`. The warnings screen's standing logic must reuse
  `standing_for`, not restate it.
- `core/services/attendance_history.py` — `SessionCounts`, `summaries_for`,
  `summary_for`, `session_tally`. The per-session tallies the dashboard trend
  needs.
- `core/services/academic_calendar.py` — `AcademicContext`,
  `current_semester()`, `academic_context()`. The "Compare semesters" control
  and every "this semester" figure read from here.
- `core/permissions.py` — `MATRIX` already holds `analysis`,
  `warnings.view` (ADMIN, FACULTY_COORDINATOR, LECTURER own-scoped) and
  `warnings.issue` (ADMIN, FACULTY_COORDINATOR only). **No new area keys are
  needed; do not add any.**
- `core/mixins.py` `RoleRequiredMixin`, `core/navigation.py` (nav groups keyed
  Workspace / Insights / Administration), `core/views.py` (the placeholder base
  being replaced), `core/templatetags/ui_tags.py` (`initials`, `meter_width`,
  `page_range_start`, `query_without_page`), `format_tags.py` (`academic_date`,
  `clock`).
- `templates/components/` — all twelve exist: `panel.html` (`panel_title`,
  `panel_action_label`/`panel_action_url`, `panel_content_template`),
  `metric_card.html` (`metric_label`, `metric_value`, `metric_meta`,
  `metric_tone`), `meter_row.html` (`meter_label`, `meter_value`,
  `meter_total`, `meter_tone`, `meter_value_label`; the track is already
  `aria-hidden`), `status_chip.html` (`chip_key` good/monitor/warning/neutral/
  blue, `chip_label`), `table_toolbar.html` (one GET form; `toolbar_search`,
  `toolbar_filters`, `toolbar_export_url`/`toolbar_export_label`,
  `toolbar_hidden`), `confirm_dialog.html` (rendered as a page, not an overlay,
  with `confirm_hidden` for parameters), `data_table.html`, `person_cell.html`,
  `empty_state.html`, `page_header.html`, `form_field.html`,
  `form_footer.html`.
- `static/css/tokens.css` — the twelve tokens plus `--chip-blue-surface
  #E4EDF8`, `--avatar-surface #DCE6F2`, `--focus-ring: var(--blue-700)`.
- `static/css/app.css:1494–1522` — `.metric-card` today is the **profile
  detail cell**: `--text-10` uppercase label over a `--text-13` value. It is
  not the large serif KPI card the three screenshots show. See D5.
- `apps/attendance/models.py` — `AttendanceRecord` (four statuses, `attended`
  property, unique per session+student, `PROTECT` throughout),
  `RegisterSaveAudit`. Line 18 states `AttendanceWarning` is this step's work.
- `apps/policy/models.py` — `SystemPolicy.load()`, `at_risk_threshold` (75),
  `late_after_minutes`, `warning_stages` (JSON, exactly FIRST/SECOND/FINAL,
  strictly descending, default 75/65/50, validated on save).
- `apps/students/views.py:128` and `apps/accounts/lecturer_views.py:126` — the
  established export pattern: a view subclassing the directory view, overriding
  `render_to_response` to return `HttpResponse(content_type="text/csv")` fed by
  a `csv_rows` generator in the service. See D6.
- `templates/attendance/` and `templates/students/` — the house pattern of a
  page template plus `_partial.html` fragments.

---

## 4. UI consistency checklist

- No raw hex and no raw px spacing outside `tokens.css` (§9.1). The pale blue
  of the quick-action tiles and the completed trend bars must reuse
  `--chip-blue-surface`; only if that reads visibly wrong against the
  screenshot may a new **named** token be added to `tokens.css`.
- Components are included, never copied (§9.5). Three screens, four KPI cards
  each — that is twelve `metric_card` includes, not a bespoke card.
- Serif (Libre Baskerville) on page titles and card/panel headings only. The
  KPI value is the one further serif use the screenshots show. Never on tables,
  controls or metadata (§9.4).
- Every status chip carries a readable label; colour is never the only signal
  (§9.5, §16).
- Surfaces: 1 px `--line-200`, 6–7 px radius, no shadow on in-page cards.
- Charts are server-rendered inline SVG or CSS from view-supplied data. No
  JavaScript charting library (§9.6, §7 stack).

---

## 5. Decisions and assumptions

**D1 — Warnings lives under Analysis.** Route `/analysis/warnings/`, URL name
`warnings`, `nav_key = "analysis"`. `warnings.png` shows the **Analysis** nav
item active and the sidebar otherwise unchanged, so warnings is a destination
of the Insights group rather than a tenth nav item. The sidebar gains no entry.
Breadcrumb reads "Registry / Attendance warnings".

**D2 — The Warning stage column shows the issued stage, not the eligible
stage.** The screenshot settles this: Daniel Kiptoo at 71% shows `Monitor`
while Owen Maina at 62% shows `First warning`. Under policy defaults 71% falls
below only the FIRST threshold and 62% falls below FIRST and SECOND, so a
derived-stage column would read "First warning" and "Second warning" — not what
the screenshot shows. Therefore: the column renders the stage of the student's
most recent **OPEN** `AttendanceWarning`, and renders a `Monitor` chip
(amber) when the student is below `at_risk_threshold` with no open warning.

**D3 — `Contact` is gone; the Next action button is stage-dependent.**
AGENTS.md §9.8 removes `Contact` from this screen (no delivery channel; that
is an explicit non-goal). The column still needs a control, so: a Monitor row
offers **Issue warning**, a row with an open warning offers **Review**.
`Issue warning` opens the confirmation page; `Review` opens the student profile
anchored at their attendance. Both are real `<a>`/`<button>` elements, never a
dead button.

**D4 — Warnings are issued by staff, never auto-generated.** Nothing in a
nightly job or a save hook creates an `AttendanceWarning`. The screen derives
*candidates* from `AttendanceRecord` and policy on every request; a row only
becomes a warning when someone with `warnings.issue` acts. This keeps
`AttendanceRecord` the single source of truth (§13 acceptance) and keeps the
model a record of human decisions.

**D5 — `metric_card` gains a `metric_variant` context, not a sibling
component.** The existing `.metric-card` is the profile detail cell
(`--text-13` value). The three screens here need the large serif KPI card.
Add an optional `metric_variant` ("kpi") that appends `.metric-card--kpi`, and
style that modifier: serif value around 28–32 px, label `--text-11`, meta line
`--text-11` tinted by `metric_tone`. The profile grid keeps today's appearance
because it passes no variant. Copying the component is a defect (§9.5).

**D6 — The three export buttons are CSV, now.** `Export summary`,
`Download analysis` and `Export warning list` follow the pattern already in the
codebase at `apps/students/views.py:128` and
`apps/accounts/lecturer_views.py:126` — a view subclass returning `text/csv`
from a `csv_rows` generator in the service layer. Stdlib `csv` only; no
ReportLab, no openpyxl, no `GeneratedReport` row (step 8 owns those). Each
export carries institution name, period, scope, generated-by and generation
timestamp as leading rows, per §13 and spec §6.10, so step 8 inherits the
header rather than reworking it. Dates ISO-8601 in exports, times 24-hour
(§10.7).

**D7 — `attendance_rate_at_issue` is a snapshot.** Captured from
`attendance_stats` at the moment of issue and never recomputed. A warning is a
record of what was true when it was issued; later attendance must not rewrite
history. The screen's live "Attendance" column is the *current* rate and will
legitimately differ from it.

**D8 — Trend buckets are the two-hour teaching periods the screenshot shows.**
08:00, 10:00, 12:00, 14:00, 16:00, 18:00. Each bar is the rate across today's
sessions whose `start_time` falls in that bucket, computed through
`attendance_rate`. The bucket containing the current local time renders
oxblood; buckets already past render pale blue; a bucket with no sessions is
omitted rather than drawn at 0%. Every bar carries its value label and its time
label (§9.6).

**D9 — "Compare semesters" is a semester selector, not a second screen.**
Brief E.6 requires comparison. The panel action puts a `?semester=` GET
parameter on the analysis screen; when a semester other than the current one is
chosen, each meter row shows the comparison semester's percentage beside the
current one and the KPI meta lines read "vs <that semester>". Options come from
`academic_calendar`. No new route, no new template.

**D10 — "Needs attention" and "At-risk students" are one number.** Both cards
show the count of active students whose current percentage is below
`policy.at_risk_threshold`, from a single service function. The card captions
read the threshold out of policy; the literal `75` never appears in Python,
templates or CSS (§10.4). The donut caption "N students above the 75%
threshold" interpolates the policy value.

**D11 — Lecturer scoping is a queryset concern.** All three screens are
own-scoped for `LECTURER` by the decision-6 matrix. Scope by the courses the
user is assigned to, inside the service's queryset, never in a template and
never by hiding a card (§11). A faculty coordinator and an administrator see
the whole institution.

**D12 — Quick action tiles link only to routes that exist.** Record attendance
→ `attendance`, Add student → `student_register`, Manage courses → `courses`.
"Generate report" points at the existing `reports` route, which is still the
step-8 placeholder; that is a live link to a real page that explains itself,
not a dead control. `Shortcuts for today →` links to the attendance register.

**D13 — Participation health is a two-slice donut.** Good standing (green,
`--green-700`) versus Needs support (pale, `--line-200`), centre value is the
good-standing percentage, header chip reads Healthy / Monitor / At risk from
the same `standing_for` thresholds. Drawn as inline SVG with
`stroke-dasharray` on a circle; the legend carries both labels and both
percentages as text, so the donut is never the only representation.

**D14 — Seeded magnitudes will not match the screenshots** (§9.8, design doc
decision 9). ~60 students cannot produce 1,284 present or 1,512 above
threshold. Layout, tokens, components and spacing must match exactly; the
numbers will not. Do not fake figures to match.

---

## 6. Files likely to change

| File | Change |
|---|---|
| `apps/attendance/models.py` | Add `AttendanceWarning`; replace the line-18 note explaining its absence |
| `apps/attendance/migrations/00xx_attendancewarning.py` | `makemigrations` output — never hand-written |
| `apps/attendance/admin.py` | Register `AttendanceWarning` |
| `core/services/attendance_stats.py` | Cohort metrics, course comparison, at-risk counts, stage derivation, trend buckets. Existing two functions untouched |
| `core/services/warnings.py` | New: candidate rows, filters, issue + bulk issue, CSV rows |
| `core/views.py` | `OverviewView` and `AnalysisView` become real; `PlaceholderView` stays for reports/faces/settings |
| `apps/attendance/views.py` | `WarningsView`, `WarningIssueView` (confirm + POST), `WarningBulkIssueView`, `WarningExportView` |
| `apps/attendance/urls.py` | — |
| `config/urls.py` | `analysis/` becomes an include so `analysis/warnings/` can hang off it; `overview/`, `analysis/` keep their URL names |
| `templates/overview.html`, `templates/analysis/analysis.html`, `templates/attendance/warnings.html` + `_` partials | New |
| `templates/components/metric_card.html` | Add optional `metric_variant` |
| `static/css/app.css` | `.metric-card--kpi`, quick-action tiles, column chart, donut, warnings table |
| `apps/*/management/commands/seed_demo.py` | Seed a few open warnings so the screen is not empty on a fresh database |
| `tests/` | Service unit tests, permission-matrix tests, view tests |
| `docs/superpowers/specs/…-design.md` | §8 only if a field genuinely differs from the spec |

---

## 7. Implementation requirements

### 7.1 Model

`AttendanceWarning` exactly as the design doc specifies: `student` FK,
`course` FK nullable (an overall warning has no course), `stage`
(`FIRST`/`SECOND`/`FINAL` `TextChoices`), `attendance_rate_at_issue`,
`issued_by` FK to `StaffUser`, `issued_at`, `next_action`, `status`
(`OPEN`/`ACKNOWLEDGED`/`RESOLVED`). All FKs `PROTECT` — warning history is
never deleted, matching `AttendanceRecord`. Index whatever the warnings list
filters on. `makemigrations` then `migrate`; never edit an applied migration.

### 7.2 Services — all computation lives here

In `core/services/attendance_stats.py`, every function pure or
queryset-in/dataclass-out, typed, unit-testable without HTTP, and calling
`attendance_rate` / `attendance_percentage` for every percentage:

- cohort metrics for a queryset and period (average attendance, absenteeism as
  its complement, excused share, present-today count, active/in-session class
  counts);
- `at_risk_count(students, policy)` — one function behind both D10 cards;
- per-course comparison rows for the analysis meters, tone from
  `student_directory.standing_for`;
- participation split for the donut;
- trend buckets per D8;
- `stage_for(percentage, policy)` — the lowest stage whose threshold the rate
  falls below, per design doc line 258, returning `None` above every threshold.

In `core/services/warnings.py`: candidate rows (student, programme, current
percentage, last present date, open-warning stage or Monitor, next action),
search/stage/department filtering, `issue_warning(...)` and
`bulk_issue(...)` writing snapshots per D7, and `csv_rows`.

Services never import `django.http` and never touch a request (§6).

### 7.3 Views

Thin — parse, call a service, render; under ~40 lines each. `RoleRequiredMixin`
with the existing area keys: `overview`, `analysis`, `warnings.view`, and
`warnings.issue` on the issue and bulk-issue views. A barred role gets 403 with
an explanation, and the sidebar is identical for every role. Lecturer scoping is
applied in the queryset. Use `select_related`/`prefetch_related` wherever a
template iterates a relation — an N+1 on these tables is a defect (§18).

### 7.4 Templates

Page templates extend the existing base; shell markup is never copied. Compose
from the twelve components. Partials follow the `_name.html` convention already
in `templates/attendance/` and `templates/students/`. Templates display only —
no calculation, no queries beyond what the view passed (§6).

Interaction states (§15): skeleton rows while a table loads; an empty state that
explains and offers a reset when filters match nothing ("No students match these
filters"); a success banner naming the record and action after a warning is
issued, which must not auto-dismiss; and `confirm_dialog` before issuing —
single or bulk — stating the identity (or the exact count) and the consequence,
confirm action in oxblood.

---

## 8. Visual specification

Shared: sidebar 250 px `--navy-900` with the correct item active (Overview,
Analysis, Analysis), top bar 72 px white with a `--line-200` bottom border,
page body `--canvas-100` at 31 px horizontal padding, page header in the §9.3
order — uppercase eyebrow, 28 px serif title, one supporting sentence,
right-aligned primary action. KPI grid is four equal columns, `--space-5` gap,
cards 1 px `--line-200`, radius 6–7 px, no shadow.

**Dashboard.** Eyebrow is the live date, `MONDAY · 16 NOVEMBER 2026` style,
uppercase, `--oxblood-600`. Meta lines: green for a rise, `--oxblood-600` for
"Students below 75%", `--blue-700` for "8 currently in session". Quick actions
panel: serif heading left, `Shortcuts for today →` right in `--oxblood-600`,
four pale-blue tiles each with a bold action-first label and a one-line
description, visibly clickable with a visible focus state. Lower grid is two
columns, chart panel wider than the classes panel. Column chart: bars on a
baseline rule, value label above each bar, time label below, current period
`--oxblood-600`, completed `--chip-blue-surface`, legend with both swatches
labelled. Classes in progress: Course (code bold over title in `--muted-600`) /
Venue / Rate as a status chip.

**Analysis.** Eyebrow `INSIGHTS`. Lower grid two columns. "Attendance by
course": course code label, meter track, percentage as text at the right —
green at or above threshold, amber below — with `Compare semesters →` as the
panel action. "Participation health": serif heading with a standing chip
right-aligned in the header, SVG donut with a large serif centre percentage,
caption beneath, legend of two labelled dots with their percentages.

**Warnings.** Eyebrow `STUDENT SUPPORT`. Toolbar in one row: search field,
two selects, right-aligned `Bulk issue warning`. Table columns Student /
Programme / Attendance / Last present / Warning stage / Next action; person
cell is an initials avatar beside a bold name; Attendance is a chip (red below
the lower stage, amber between); Last present is `DD Month YYYY`; Warning stage
is a chip (red First/Second/Final warning, amber Monitor); Next action is a
secondary white/navy button.

**Responsive (§9.7).** ≥1200 px as above. 768–1199 px: sidebar 220 px, padding
20 px, KPI cards 2×2, the lower grids stack below 560 px. <768 px: sidebar
becomes a drawer, one column throughout, the warnings table becomes stacked
record cards or scrolls horizontally with the stage label always visible.

---

## 9. Security and privacy requirements

- CSRF on every POST — issue, bulk issue. Never `@csrf_exempt` (§17).
- `issued_by` comes from `request.user`, never from the form, so a posted staff
  id cannot claim someone else's name. Same rule `AttendanceRecord.marked_by`
  already follows.
- Enforce server-side in two layers (§11): the matrix decides whether the view
  is reachable, the queryset decides which records are visible. A lecturer who
  edits the URL to another faculty's student gets 403 or an empty queryset, not
  data.
- ORM only; no string-formatted SQL.
- The CSV exports carry no field the screen does not already show to that role.
- Issuing a warning is a decision about a named person: log it through the
  `logging` module with the actor, the student and the stage. Never `print()`.

---

## 10. Accessibility requirements

- WCAG 2.2 AA contrast on body text, controls and status text.
- One `<h1>` per page; panel headings `<h2>`; headings in page order.
- Status never conveyed by colour alone — every chip and every meter carries
  its text (§16). The meter track and the donut arc are `aria-hidden`; their
  values are text beside them.
- The column chart is not an image: each bar's value and time are real text.
  Give the chart an accessible name and, where the shape carries meaning, a
  short text summary.
- Table headers associated with cells via `scope`.
- Full keyboard path: toolbar search → filters → each row's Next action →
  Bulk issue warning → confirmation → confirm/cancel. Visible focus states
  throughout, using `--focus-ring`.
- Every icon paired with a label or accessible name.
- The success banner is announced, and does not disappear before it can be read.

---

## 11. Acceptance criteria

1. All three screens render at 1440 px matching their screenshot in layout,
   tokens, spacing and component structure — allowing the §9.8 deviations
   (no `Contact`, no notification bell) and the D14 magnitudes.
2. `/analysis/warnings/` shows Analysis active in the sidebar; the sidebar
   gains no new item.
3. Every percentage on all three screens traces to `attendance_stats`, and
   `AttendanceRecord` is its only source. No rate is recomputed inline.
4. No literal `75`, `65`, `50` or `10` in attendance logic. Changing
   `SystemPolicy.at_risk_threshold` in the Django admin visibly changes the
   at-risk count, the donut split, the chip tones and the warnings list.
5. `stage_for` picks the lowest stage the rate falls below; above every
   threshold it returns `None`.
6. Unit tests for rate, absenteeism, at-risk, trend buckets and stage
   derivation, **including the excused-absence edge case** — a student whose
   every session is excused has no rate and is neither at risk nor a warning
   candidate, not a 0% at-risk student.
7. Issuing a warning writes one `AttendanceWarning` with a snapshot rate and
   `issued_by` from the session; bulk issue writes one per selected student and
   confirms with the exact count first.
8. Every decision-6 cell for `analysis`, `warnings.view` and `warnings.issue`
   has a test: the role reaches what it should and gets 403 on what it should
   not. A lecturer sees only their own courses' students.
9. The three CSV exports download, carry the institution/period/scope/
   generated-by/timestamp header, use ISO-8601 dates, and respect the active
   filters and the role's scope.
10. Keyboard-only path through filters, a row action, bulk issue and the
    confirmation; visible focus throughout.
11. Empty, loading and success states exist and read as §15 requires.
12. No raw hex or raw px spacing outside `tokens.css`; no component copied into
    a page template; no shell markup duplicated.

---

## 12. Checks to run

From the project root, virtual environment active, reporting exact output:

```
python manage.py check
python manage.py makemigrations --check --dry-run
ruff check .
ruff format --check .
pytest
```

All five must pass. `makemigrations --check` failing means the
`AttendanceWarning` migration was not generated.

---

## 13. Manual test steps

```
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Watch the `runserver` terminal — errors and the warning-issue log line appear
there.

1. Sign in as the seeded **administrator** (university email, not a username).
2. `/overview/` — compare against `UI_Design/dashboard.png`: four KPI cards,
   quick actions, trend chart with a labelled bar per period and the current
   period in oxblood, classes in progress with rate chips. Click each quick
   action tile and confirm all four land on a real page.
3. `Export summary` → a CSV downloads with the institution/period/scope/
   generated-by header.
4. `/analysis/` — compare against `UI_Design/analytics.png`: four KPI cards,
   five-ish meter rows each showing its percentage as text, donut with a centre
   value and a labelled legend. Use `Compare semesters →`, pick another
   semester, confirm the comparison figures appear.
5. `/analysis/warnings/` — compare against `UI_Design/warnings.png`. Confirm
   Analysis is the active sidebar item. Search a student, filter by stage and
   by department, confirm the empty state appears with a reset when nothing
   matches.
6. On a Monitor row press `Issue warning`: the confirmation names the student
   and the consequence, the confirm button is oxblood. Confirm, then check the
   success banner names the student, the row's stage chip changes, and the
   "Warnings issued" card increments.
7. `Bulk issue warning` with a filter applied: the confirmation names the exact
   number of students. Confirm, then verify that many rows changed.
8. `Export warning list` → CSV reflects the active filters.
9. Django admin → System policy → set `at_risk_threshold` to 85, save. Reload
   `/overview/` and `/analysis/`: "Needs attention" and "At-risk students" rise
   together, the donut split moves, and more students appear on the warnings
   list. Set it back to 75.
10. Sign in as the seeded **lecturer**: all three screens show only their own
    courses' students, and `Issue warning` / `Bulk issue warning` are not
    reachable — a direct URL returns 403 with an explanation. The sidebar looks
    identical to the administrator's.
11. Sign in as the seeded **timetable officer**: `/analysis/` and
    `/analysis/warnings/` return 403 with an explanation; `/overview/` works.
12. Tab through the warnings screen from the search field to the confirmation's
    confirm button without a mouse, checking the focus ring is visible at every
    stop.
