# Smart Student Attendance System
## UI design specification

**Version:** 1.0  
**Date:** 16 December 2026  
**Product type:** University attendance administration platform  
**Primary users:** Registry administrators, lecturers, faculty coordinators and authorized support staff

## 1. Product direction

The interface is designed as an institutional registry tool rather than a generic SaaS dashboard. It should feel dependable, auditable and easy to use during a live class session. The visual system combines a deep university navy shell with warm gold identity accents, cool blue utility surfaces, restrained oxblood actions and high-contrast data tables.

The design keeps the reference-inspired features that support fast administration:

- A compact left navigation with persistent section context.
- A dashboard with operational metrics, an attendance trend chart and quick actions.
- Bright summary cards for high-level counts.
- Form-led registration and course setup screens.
- Clear course, lecturer and student records.
- A dedicated attendance capture workspace with manual and facial-verification paths.
- Report generation with period, course and department filters.
- Settings for staff profile and account preferences.

The design avoids decorative dashboards that hide important data. Every page prioritizes the next task, the current academic context and the record that will be changed.

## 2. Screen inventory

| Screen | Primary job | Main user |
|---|---|---|
| Login | Authenticate staff before registry access | All staff |
| Dashboard | Understand current attendance operations | Administrator, faculty coordinator |
| Students | Search and manage student records | Administrator |
| Student registration | Create a new student record | Administrator |
| Student profile | Review one student’s identity and attendance | Administrator, lecturer |
| Lecturers | Manage lecturer identities and accounts | Administrator |
| Lecturer profile | Review lecturer identity, courses and account | Administrator, faculty coordinator |
| Courses and classes | Create and maintain course sessions | Administrator, timetable officer |
| Attendance register | Record presence for a live class | Lecturer, administrator |
| Attendance analysis | Identify participation patterns and risk | Administrator, faculty coordinator |
| Reports | Generate formal attendance records | Administrator, faculty coordinator |
| Facial verification | Verify a student when consent is available | Lecturer, administrator |
| Settings | Maintain the signed-in staff profile and preferences | All staff |
| Lecturer creation | Create staff identity, account and course assignments | Administrator |
| Course creation | Create a course and first class session | Administrator, timetable officer |
| Attendance warnings | Review and action students below the policy threshold | Administrator, faculty coordinator |
| Face consent | Record permission before biometric enrollment | Administrator, lecturer |
| Report preview | Review a formal report before download | Administrator, faculty coordinator |

## 3. Global application shell

### 3.1 Layout regions

Every authenticated screen uses the same shell.

```text
Application shell
├── Sidebar navigation
│   ├── University identity block
│   ├── Workspace navigation
│   ├── Insights navigation
│   ├── Administration navigation
│   └── Academic year / semester footer
├── Top bar
│   ├── Breadcrumb
│   ├── Notification control
│   └── Staff identity menu
└── Page body
    ├── Page title block
    ├── Page-level action
    └── Screen-specific content
```

### 3.2 Sidebar

The sidebar is 250 px wide on desktop. It uses `Navy 900` as its background and remains fixed while the page body scrolls.

The identity block contains the university crest mark, the name “Northbridge University” and the descriptor “University Registry”. The crest is a simple gold shield mark with an “N” monogram. It is intentionally compact so that the brand remains visible without competing with operational content.

Navigation items use 13 px text and 11 px vertical padding. The active item uses a white surface, navy text and semibold weight. The active treatment is a full-width inset row rather than only a colored text state, which makes the current location obvious during live attendance work.

Navigation groups are separated by uppercase labels:

- **Workspace:** Overview, Students, Lecturers, Courses & classes, Attendance.
- **Insights:** Analysis, Reports.
- **Administration:** Face verification, Settings.

The footer displays the current academic year and semester. This keeps the academic context visible even when the user is deep inside a record.

### 3.3 Top bar

The top bar is 72 px high with a white background and a thin cool-gray border. The left side contains a breadcrumb with the current section in bold. The right side contains the notification control and the signed-in user block.

The user block includes an initials avatar, the staff member’s name and their role. The name is primary. The role is secondary and uses muted text. The block is separated from the notification control by a vertical divider.

### 3.4 Page body

The page body uses a pale gray background and 31 px horizontal padding on desktop. Content is capped by the screenshot canvas rather than forced into full-bleed layouts. Cards and tables use white surfaces so that information groups remain distinct from the application background.

Every internal page begins with:

1. An uppercase section eyebrow.
2. A serif page title.
3. A short supporting sentence.
4. A right-aligned primary action when the page has a clear creation or export task.

## 4. Design system

### 4.1 Color tokens

| Token | Value | Use |
|---|---:|---|
| `navy-900` | `#11233F` | Sidebar, primary buttons, headings |
| `navy-800` | `#193457` | Supporting dark surfaces and hover states |
| `ink-900` | `#1F2937` | Body text |
| `muted-600` | `#6B7280` | Secondary text, metadata, helper text |
| `gold-500` | `#C6A15B` | Crest, institutional accent, warnings with identity context |
| `oxblood-600` | `#8E303B` | Current period, destructive or attention actions, active accent |
| `green-700` | `#2F7659` | Present, healthy, active, successful states |
| `amber-700` | `#B97623` | Late, monitor, pending, warning states |
| `blue-700` | `#3669A9` | Informational states and secondary actions |
| `canvas-100` | `#F4F6F8` | Application background |
| `line-200` | `#DFE5EC` | Borders and dividers |
| `paper-0` | `#FFFFFF` | Cards, table surfaces, form surfaces |

Color communicates record state. It does not replace the written label. For example, an amber chip must always say “Late”, “Monitor” or “Pending”.

### 4.2 Typography

The system uses two type families.

- **Display and page headings:** Libre Baskerville, 28 px desktop page title, 15–17 px card headings.
- **Interface text:** DM Sans, 10–13 px depending on density.

The serif face is limited to page and section headings. It creates an academic tone without making tables or controls difficult to scan. DM Sans handles metadata, field labels, controls and tabular content.

Recommended weights:

- 400: body copy and helper text.
- 500: standard controls and metadata.
- 600: labels, table emphasis and secondary headings.
- 700: primary buttons, active navigation and important values.

### 4.3 Spacing and sizing

The base spacing unit is 4 px.

| Token | Value | Use |
|---|---:|---|
| `space-1` | 4 px | Icon-to-label gap |
| `space-2` | 8 px | Small internal gap |
| `space-3` | 12 px | Table cell and field spacing |
| `space-4` | 16 px | Card gap and control spacing |
| `space-5` | 20 px | Panel padding |
| `space-6` | 24 px | Section separation |
| `space-8` | 32 px | Page padding and major grouping |

Default control height is 39–43 px. Card radius is 6–7 px. The interface uses small radii to maintain an administrative, document-oriented feel instead of a consumer-app appearance.

### 4.4 Elevation and borders

Surfaces use a 1 px `line-200` border. Shadows are reserved for the overall application frame and rarely used inside the page. This prevents tables and forms from looking like floating tiles.

Recommended elevation levels:

- **Level 0:** flat page background.
- **Level 1:** white bordered card.
- **Level 2:** modal, popover or fixed utility panel.

### 4.5 Buttons

| Variant | Appearance | Use |
|---|---|---|
| Primary | Navy background, white text | Save, create, register, sign in |
| Secondary | White background, navy text, gray border | Import, export, cancel, secondary navigation |
| Gold | Gold background, navy text | Institutional emphasis or onboarding action |
| Danger / attention | Oxblood background, white text | Warning issuance or destructive action |

Buttons use semibold 12 px text and 5 px radius. Primary actions are placed at the right edge of title bars or form footers.

### 4.6 Status chips

Chips are compact, rounded labels with a 10 px semibold font.

- Green: Present, Active, Good standing, Healthy.
- Amber: Late, Monitor, Pending reset, Upcoming when the state needs attention.
- Red: Absent, Warning issued, Current period.
- Blue: Live now, Informational or scheduled state.

Every chip has a readable label. Do not use a colored dot as the only status signal.

## 5. Component hierarchy

### 5.1 Application-level components

```text
<App>
├── AuthBoundary
│   └── LoginScreen
└── AuthenticatedShell
    ├── Sidebar
    ├── TopBar
    ├── Breadcrumbs
    ├── NotificationControl
    ├── UserMenu
    └── RouteContent
```

### 5.2 Shared content components

```text
<PageHeader>
├── Eyebrow
├── PageTitle
├── SupportingText
└── PageAction

<Panel>
├── PanelHeader
│   ├── PanelTitle
│   └── PanelLink / PanelStatus
└── PanelBody

<DataTable>
├── TableToolbar
│   ├── SearchField
   │   ├── DepartmentFilter
   │   ├── YearFilter
   │   └── ExportAction
└── TableRows
    ├── PersonCell
    ├── StatusChip
    └── RowMenu
```

### 5.3 Form components

```text
<FormSection>
├── Notice / InstructionBanner
├── FormGrid
│   ├── FieldLabel
│   ├── TextInput
│   ├── SelectInput
│   ├── DateInput
│   ├── TimeInput
│   └── PhotoUpload
└── FormFooter
    ├── CancelButton
    └── SubmitButton
```

## 6. Screen specifications

### 6.1 Login screen

**Purpose:** Authenticate registry staff and establish trust before access to student records.

**Layout:** A two-column full-height composition. The left side occupies roughly 51% of the canvas and uses a deep navy campus-inspired visual treatment. The right side uses a light gray authentication surface.

**Hierarchy:**

```text
<LoginScreen>
├── Brand lockup
│   ├── Crest
│   ├── University name
│   └── Registry descriptor
├── Institutional statement
│   ├── Headline
│   └── Supporting copy
└── LoginPanel
    ├── Staff access eyebrow
    ├── Sign-in heading
    ├── University email field
    ├── Password field
    ├── Remember-me control
    ├── Password recovery link
    ├── Primary sign-in button
    └── Security / copyright note
```

The left panel should use a restrained campus or architectural image treatment when real imagery is available. The image should be darkened behind the brand lockup so the wordmark remains legible. Gold curves or a thin gold border may be used as an institutional accent, but the shape should not become decorative noise.

The form is narrow and centered in the right column. The primary sign-in button spans the form width. External identity providers can be added below the main action as secondary controls, but they are not the primary path.

### 6.2 Dashboard

**Purpose:** Give staff an immediate operational view of attendance activity.

**Layout order:**

1. Page header.
2. Four metric cards.
3. Quick actions panel.
4. Attendance trend panel.
5. Classes-in-progress panel.

**Hierarchy:**

```text
<Dashboard>
├── PageHeader
│   ├── Date eyebrow
│   ├── Attendance at a glance title
│   └── Export summary action
├── MetricCardGrid
│   ├── Present today
│   ├── Attendance rate
│   ├── Active classes
│   └── Needs attention
├── QuickActionsPanel
│   ├── Record attendance
│   ├── Add student
│   ├── Generate report
│   └── Manage courses
└── DashboardLowerGrid
    ├── AttendanceTrendPanel
    └── ClassesInProgressPanel
```

Metric cards show a large value, a short label and a trend or context line. The cards should not contain more than one main metric.

The trend panel uses a simple column chart for time-of-day attendance. The current period uses oxblood. Completed periods use pale blue. Each bar has a value label and time label.

Quick actions use pale blue card surfaces and short action-first labels. They are designed for high-frequency tasks, so each tile should be visually clickable and have a one-line description.

### 6.3 Students directory

**Purpose:** Search, filter and manage the active student registry.

The page uses a full-width bordered panel. The toolbar is above the table and contains search, department filter, year filter, import and export actions.

```text
<StudentsPage>
├── PageHeader
├── StudentDirectoryPanel
│   ├── DirectoryToolbar
│   │   ├── SearchField
│   │   ├── DepartmentFilter
│   │   ├── YearFilter
│   │   ├── ImportButton
│   │   └── ExportButton
│   ├── StudentTable
│   │   ├── PersonCell
│   │   ├── StudentID
│   │   ├── Programme
│   │   ├── Year
│   │   ├── AttendanceRate
│   │   ├── StandingChip
│   │   └── RowMenu
│   └── PaginationSummary
```

The person cell combines an initials avatar and name. Attendance rate is a numeric value and should be paired with a readable standing label. The row menu can contain view profile, edit record, issue warning and archive actions.

### 6.4 Student registration

**Purpose:** Create a complete student record without forcing staff to navigate between several screens.

The form uses a two-column grid. Identity fields appear first, followed by academic placement, contact fields and photo upload.

```text
<StudentRegistration>
├── PageHeader
├── RegistrationPanel
│   ├── InstructionBanner
│   ├── FormGrid
│   │   ├── Student ID
│   │   ├── Year of study
│   │   ├── Registration number
│   │   ├── Telephone
│   │   ├── Full name
│   │   ├── Email address
│   │   ├── Programme
│   │   ├── Department
│   │   └── Student photograph
│   └── FormFooter
│       ├── Cancel
│       └── Register student
```

Required fields use an asterisk and should be validated inline. The photograph control uses a circular preview, upload action and file constraint note. If facial verification is enabled later, consent should be collected in a separate explicit step rather than being implied by ordinary photograph upload.

### 6.5 Student profile

**Purpose:** Review identity, attendance status and administrative actions for one student.

The page uses a two-column layout. A dark profile summary card sits on the left. The details and attendance summary occupy the right.

```text
<StudentProfile>
├── PageHeader
├── ProfileLayout
│   ├── StudentSummaryCard
│   │   ├── Photo / initials
│   │   ├── Name
│   │   ├── Student ID
│   │   ├── Programme and year
│   │   ├── Status chip
│   │   └── Quick actions
│   └── ProfileContent
│       ├── Tabs
│       ├── DetailGrid
│       └── SemesterSummaryPanel
```

The summary panel should keep identity information visible while the user reviews attendance. The semester summary uses horizontal meters for present sessions, late arrivals and excused absence.

### 6.6 Lecturer management

**Purpose:** Manage lecturer identity, department assignment, course load and account status.

The directory structure follows the students page so that staff do not need to learn a different table pattern. The key difference is the use of assigned-course count and account state.

```text
<LecturersPage>
├── PageHeader
├── LecturerDirectoryPanel
│   ├── Search and department filters
│   └── LecturerTable
│       ├── LecturerCell
│       ├── StaffID
│       ├── Department
│       ├── AssignedCourses
│       ├── Contact
│       └── AccountStatus
```

A lecturer detail view may reuse the student profile layout with tabs for details, assigned courses and account settings.

### 6.7 Lecturer profile

**Purpose:** Review one lecturer’s identity, contact details, assigned courses and account actions.

The screen reuses the student profile layout so that administrators can move between student and staff records without learning a new pattern. The left column contains the lecturer summary and account actions. The right column contains tabbed details and a course assignment table.

```text
<LecturerProfile>
├── PageHeader
├── ProfileLayout
│   ├── LecturerSummaryCard
│   │   ├── Photo / initials
│   │   ├── Lecturer name
│   │   ├── Lecturer ID
│   │   ├── Department
│   │   ├── Account status
│   │   └── Account actions
│   └── ProfileContent
│       ├── Tabs
│       ├── DetailGrid
│       └── AssignedCoursesTable
```

The assigned-courses table shows course code, title, schedule, enrollment and session status. Account actions include password reset and audit history. Deactivation should require confirmation and should not delete historical attendance records.

### 6.7 Course and class management

**Purpose:** Maintain course units and the scheduled class sessions used for attendance.

The page uses a timetable-oriented directory table. Course code and title remain visually dominant. Session details are shown as a compact schedule string.

```text
<CoursesPage>
├── PageHeader
├── CourseManagementPanel
│   ├── SearchField
│   ├── SemesterFilter
│   ├── DepartmentFilter
│   ├── ImportTimetableAction
│   └── CourseTable
│       ├── CourseCode
│       ├── CourseTitle
│       ├── AssignedLecturer
│       ├── Venue
│       ├── Schedule
│       ├── EnrollmentCount
│       └── SessionStatus
```

The create-course flow should use a two-column form with course code and title, lecturer, venue, date, start time, end time, semester and academic year. Time fields should be explicit and formatted consistently.

### 6.8 Attendance register

**Purpose:** Record a live class register quickly and accurately.

This is the most operational screen. The layout is split into a session list and a roster panel.

```text
<AttendanceRegister>
├── PageHeader
├── AttendanceWorkspace
│   ├── SessionListPanel
│   │   ├── Today’s sessions heading
│   │   ├── Live session chip
│   │   └── Session cards
│   └── RosterPanel
│       ├── Course and date heading
│       ├── Bulk status control
│       ├── AttendanceTable
│       │   ├── Selection checkbox
│       │   ├── Student identity
│       │   ├── Arrival time
│       │   ├── Departure time
│       │   └── Status chip
│       ├── Audit notice
│       └── Save register action
```

The selected session card uses an oxblood inset edge. The roster table must keep status editing close to the student row. Present, late, absent and excused are separate states.

The save action must provide a visible confirmation and preserve an audit trail containing the staff member, timestamp and changed rows.

### 6.9 Attendance analysis

**Purpose:** Turn attendance records into academic support signals.

The page begins with four metric cards: average attendance, absenteeism, at-risk students and excused absence. The lower grid contains course comparison and participation health.

```text
<AttendanceAnalysis>
├── PageHeader
├── MetricCardGrid
├── AnalysisGrid
│   ├── CoursePerformancePanel
│   │   └── AttendanceMeterRows
│   └── ParticipationHealthPanel
│       ├── Donut summary
│       └── Legend
```

Horizontal meter rows should always show the percentage as text. The meter is a visual aid, not the only data representation.

The at-risk threshold is presented as a policy value. The interface should make the threshold configurable in the system settings or policy area rather than hard-coding it into the visual design.

### 6.10 Reports centre

**Purpose:** Generate daily, weekly, monthly, course and individual student attendance outputs.

The reports page has a filter toolbar, report-type cards and a recent-report archive.

```text
<ReportsPage>
├── PageHeader
├── ReportFilterPanel
│   ├── Period filter
│   ├── Department filter
│   ├── Course filter
│   └── Schedule report action
├── ReportTypeGrid
│   ├── Daily attendance report
│   ├── Course attendance report
│   └── Individual student record
└── RecentReportsPanel
    ├── Report name
    ├── Scope
    ├── Generated by
    ├── Date
    └── Format chip
```

The report preview should use the same table style as the attendance register. Generated files should carry the university name, report period, filter scope, generated-by identity and generation timestamp.

### 6.11 Attendance warnings

**Purpose:** Review students below the attendance policy threshold and record follow-up actions.

The screen combines warning metrics, search and filters with a student action table. Each row shows current attendance, last present date, warning stage and next action. The interface supports review, contact and bulk warning flows.

### 6.12 Report preview

**Purpose:** Let staff verify the official report before downloading or printing it.

The preview includes reporting period, scope, generator identity, summary metrics and a department-level result table. Download and print actions remain available in the preview toolbar.

### 6.13 Face consent enrollment

**Purpose:** Record student permission before creating a biometric template.

The screen makes purpose, stored data, access and withdrawal policy visible. The student must confirm that the consent form has been explained before continuing to the camera step.

### 6.11 Facial verification

**Purpose:** Offer consent-based identity verification as an optional attendance accelerator.

The screen intentionally places manual attendance beside the camera flow. Facial recognition must never be the only attendance method.

```text
<FacialVerification>
├── PageHeader
├── VerificationGrid
│   ├── CameraPanel
│   │   ├── Standby / live status
│   │   ├── Camera frame
│   │   ├── Scan indicator
│   │   └── Consent / privacy notice
│   └── VerificationResultPanel
│       ├── Match status
│       ├── Student identity result
│       ├── Security controls
│       ├── Retention policy
│       └── Manual fallback reference
```

The camera frame uses a dark navy surface with a gold scan line. A successful match should use a green confirmation state. An unsuccessful match should explain the next manual step instead of showing a generic error.

Face data controls must be visible in the interface:

- Consent is recorded before biometric enrollment.
- The system stores an encrypted face template rather than an unnecessary image copy.
- Access is restricted to authorized roles.
- Manual attendance remains available.
- The interface should expose a way to revoke consent or delete a registered template.

### 6.12 Settings

**Purpose:** Let staff manage their profile and notification preferences without mixing account settings into operational records.

The settings page uses a tabbed panel. The first tab shows the staff profile and notification preferences. Security and system tabs can be added without changing the shell.

```text
<Settings>
├── PageHeader
├── SettingsPanel
│   ├── Tabs
│   │   ├── Profile
│   │   ├── Security
│   │   ├── Notifications
│   │   └── System
│   └── ProfileContent
│       ├── StaffSummaryCard
│       ├── EditableProfileFields
│       ├── NotificationPreference
│       └── SecurityNotice
```

## 7. Responsive behavior

The primary design target is a 1440–1496 px desktop workspace because attendance entry and tables require horizontal room. The system should still behave predictably at tablet widths.

### Desktop: 1200 px and above

- Preserve the 250 px sidebar.
- Use two-column forms and analysis panels.
- Keep tables in their full column structure.
- Keep title actions right-aligned.

### Tablet: 768–1199 px

- Reduce sidebar width to 220 px.
- Reduce page padding to 20 px.
- Convert four metric cards to a two-by-two grid.
- Stack lower dashboard panels when they become narrower than 560 px.
- Keep attendance session list visible above the roster on portrait tablet widths.

### Narrow screens: below 768 px

- Collapse the sidebar into a drawer.
- Convert the top bar to a compact header with menu and user controls.
- Convert two-column forms to one column.
- Turn tables into stacked record cards or allow controlled horizontal scrolling.
- Keep status labels visible in every stacked row.
- Keep the save attendance action fixed near the bottom of the viewport during live entry.

## 8. Interaction and state rules

### Loading

Use skeleton rows inside tables and muted placeholder blocks inside cards. Do not replace an entire page with a spinner when the shell and page title can remain visible.

### Empty states

An empty state must explain what is missing and show the next action. Examples include “No students match these filters” with a clear action to reset filters, and “No classes scheduled today” with a link to the timetable.

### Errors

Field errors appear below the relevant field and use direct language. The first invalid field receives focus after submission. Server errors appear in a compact alert at the top of the relevant panel.

### Success

Successful saves use a confirmation banner or toast that states the record and action. Example: “Attendance register saved for CSC 214.” The confirmation should not disappear before the user can read it.

### Destructive actions

Archive, delete, revoke consent and issue-warning actions require a confirmation dialog with the record identity and consequence. The confirm action uses oxblood.

## 9. Accessibility requirements

- Meet WCAG 2.2 AA contrast for body text, controls and status text.
- Provide visible focus states for links, buttons, fields and table menus.
- Use semantic headings in page order.
- Pair every icon with a label or accessible name.
- Never rely on color alone to distinguish attendance status.
- Make table headers programmatically associated with table cells.
- Allow keyboard access to session selection, roster status changes and report filters.
- Provide descriptive camera-state text for users who cannot use the facial-verification view.
- Use explicit consent language and an accessible alternative for facial verification.

## 10. Content and data rules

The interface should display academic context wherever a record could be ambiguous. Course and attendance records should show semester and academic year. Student records should show student ID, registration number, programme, department and year of study.

Attendance values should use consistent terms throughout the system:

- **Present:** Student was present within the accepted arrival window.
- **Late:** Student arrived after the defined threshold.
- **Absent:** No valid attendance was recorded.
- **Excused:** Absence was approved and documented.

Dates use `DD Month YYYY` in human-readable views. Times use a consistent 12-hour or 24-hour convention selected at system level. The screenshot set uses a 12-hour convention in course setup examples and a compact 24-hour convention in roster timestamps; a production implementation should choose one convention and apply it everywhere.

## 11. Implementation notes for design handoff

The shell should be implemented as a reusable layout component. Page headers, panels, filters, tables, chips, metric cards and form fields should be shared components rather than copied per screen.

The data model implied by the UI contains these core entities:

- Student.
- Lecturer.
- Course.
- Class session.
- Attendance record.
- Attendance warning.
- Student face-consent record.
- Generated report.
- Staff account.

The attendance register should treat each class session as a distinct record. Arrival time, departure time and status belong to the student-session relationship. Reports should be generated from saved records rather than from the current client-side table state.

## 12. Screenshot references

The current visual set is available as individual screenshots:

- [Login](sandbox:/home/ubuntu/attendance_ui_screenshots/login.png)
- [Dashboard](sandbox:/home/ubuntu/attendance_ui_screenshots/dashboard.png)
- [Students](sandbox:/home/ubuntu/attendance_ui_screenshots/students.png)
- [Student registration](sandbox:/home/ubuntu/attendance_ui_screenshots/register.png)
- [Student profile](sandbox:/home/ubuntu/attendance_ui_screenshots/studentProfile.png)
- [Lecturers](sandbox:/home/ubuntu/attendance_ui_screenshots/lecturers.png)
- [Lecturer profile](sandbox:/home/ubuntu/attendance_ui_screenshots/lecturerProfile.png)
- [Lecturer creation](sandbox:/home/ubuntu/attendance_ui_screenshots/lecturerRegister.png)
- [Courses and classes](sandbox:/home/ubuntu/attendance_ui_screenshots/courses.png)
- [Course creation](sandbox:/home/ubuntu/attendance_ui_screenshots/courseCreate.png)
- [Attendance register](sandbox:/home/ubuntu/attendance_ui_screenshots/attendance.png)
- [Attendance analysis](sandbox:/home/ubuntu/attendance_ui_screenshots/analytics.png)
- [Attendance warnings](sandbox:/home/ubuntu/attendance_ui_screenshots/warnings.png)
- [Reports](sandbox:/home/ubuntu/attendance_ui_screenshots/reports.png)
- [Report preview](sandbox:/home/ubuntu/attendance_ui_screenshots/reportPreview.png)
- [Facial verification](sandbox:/home/ubuntu/attendance_ui_screenshots/facial.png)
- [Face consent enrollment](sandbox:/home/ubuntu/attendance_ui_screenshots/faceConsent.png)
- [Settings](sandbox:/home/ubuntu/attendance_ui_screenshots/settings.png)
