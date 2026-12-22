"""The attendance register, its save, and one lecturer's audit history.

Views are thin by rule (AGENTS.md section 6): they read the request, call
`core.services.register` or `core.services.attendance_history`, and render.
Nothing here derives a status, stamps an arrival or decides what changed.

Two layers guard all three routes (AGENTS.md section 11). `RoleRequiredMixin`
reads the matrix cell `attendance.register`; the queryset decides which
sessions exist at all, so a lecturer who types another course's session id
gets a 404 from their own queryset rather than someone else's roster.
"""

from __future__ import annotations

import datetime as dt
import logging
from typing import Any

from django.contrib import messages
from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode
from django.views.generic import ListView, TemplateView, View

from apps.accounts.models import StaffUser
from apps.attendance.forms import AttendanceFormSet, initial_for
from apps.attendance.models import RegisterSaveAudit
from apps.policy.models import SystemPolicy
from core.mixins import RoleRequiredMixin
from core.services import register
from core.templatetags.format_tags import academic_date

logger = logging.getLogger(__name__)

#: AGENTS.md section 10.5 fixes the roster page size at 50 — the directories'
#: 25 is their own rule, not this screen's.
PAGE_SIZE = 50

#: The gold notice under the roster, transcribed from UI_Design/attendance.png.
REGISTER_NOTICE = (
    "Manual changes are logged with your staff ID. Students may be marked "
    "excused after the register is saved."
)


class AttendanceScreenMixin(RoleRequiredMixin):
    """Shell context and the scoped session queryset all three routes share."""

    required_area = "attendance.register"
    nav_key = "attendance"
    breadcrumb = "Attendance register"
    page_eyebrow = "LIVE REGISTER"
    page_title = ""
    page_supporting = ""

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.setdefault("nav_key", self.nav_key)
        context.setdefault("breadcrumb_section", self.breadcrumb)
        context.setdefault("page_eyebrow", self.page_eyebrow)
        context.setdefault("page_title", self.page_title)
        context.setdefault("page_supporting", self.page_supporting)
        return context

    def scoped_sessions(self):
        """Every class session this user may take a register for."""
        return register.visible_sessions(self.request.user, own_scoped=self.is_own_scoped())

    def get_session(self, session_id: int):
        return get_object_or_404(self.scoped_sessions(), pk=session_id)


class AttendanceRegisterView(AttendanceScreenMixin, TemplateView):
    """The register itself (UI_Design/attendance.png).

    `?session=` selects a session and is a real URL, so selection is
    bookmarkable and keyboard-reachable. `?date=` reaches another day, which
    is what makes backfilling a past session possible at all (design doc
    decision 12). `?q=` searches the roster and `?page=` pages it at 50.
    """

    template_name = "attendance/register.html"
    page_title = "Record attendance"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        now = timezone.localtime()
        today = now.date()

        session = self._selected_session()
        day = session.session_date if session else self._requested_day(today)
        cards = list(register.sessions_on(self.scoped_sessions(), day))

        context.update(
            {
                "now": now,
                "today": today,
                "day": day,
                "is_today": day == today,
                "session_cards": cards,
                "session_list_title": "Today's sessions"
                if day == today
                else f"Sessions on {academic_date(day)}",
                "session_chip": self._session_chip(cards, day, today, now),
                "selected": session,
                "date_value": day.isoformat(),
                "page_supporting": self._supporting(session, day),
                "register_notice": REGISTER_NOTICE,
                "timetable_url": reverse("courses"),
            }
        )
        if session is not None:
            context.update(self._roster_context(session, now))
        return context

    # --- Which session, and which day ---------------------------------------

    def _selected_session(self):
        """The session `?session=` names, or the first one on the chosen day.

        A session id that is not in this user's queryset is a 404, never a
        silent fall-back to a session they may see: falling back would tell a
        lecturer that somebody else's session id is valid.
        """
        requested = self.request.GET.get("session", "")
        if requested:
            if not requested.isdigit():
                raise Http404("No such class session.")
            return self.get_session(int(requested))

        day = self._requested_day(timezone.localdate())
        return register.sessions_on(self.scoped_sessions(), day).first()

    def _requested_day(self, today: dt.date) -> dt.date:
        """The day `?date=` names, or today. An unreadable date means today."""
        raw = self.request.GET.get("date", "")
        if not raw:
            return today
        try:
            return dt.date.fromisoformat(raw)
        except ValueError:
            return today

    def _session_chip(self, cards: list, day: dt.date, today: dt.date, now) -> dict[str, str]:
        """The count beside the session heading: `N live` today, `N scheduled` otherwise."""
        if day == today:
            live = register.live_count(cards, now)
            return {"key": "blue", "label": f"{live} live"}
        return {"key": "neutral", "label": f"{len(cards)} scheduled"}

    def _supporting(self, session, day: dt.date) -> str:
        """`Monday · 16 November 2026 · 10:00–12:00`, from the selected session."""
        if session is None:
            return f"No class sessions are scheduled for {academic_date(day)}."
        return register.session_window_sentence(session)

    # --- The roster panel ---------------------------------------------------

    def _roster_context(self, session, now) -> dict[str, Any]:
        """The roster form, its page of rows, its toolbar and its bulk control."""
        search = self.request.GET.get("q", "")
        students = register.roster_students(session, search=search)
        enrolled = register.roster_students(session).count()

        paginator = Paginator(students, PAGE_SIZE)
        page = paginator.get_page(self.request.GET.get("page"))
        entries = register.roster_for(session, page.object_list)

        formset = AttendanceFormSet(initial=initial_for(entries))
        rows = [
            {"form": form, "entry": entry}
            for form, entry in zip(formset.forms, entries, strict=True)
        ]

        context: dict[str, Any] = {
            "roster_title": f"{session.course.code} roster",
            "roster_sub_line": register.roster_sub_line(enrolled, session),
            "enrolled_total": enrolled,
            "formset": formset,
            "roster_rows": rows,
            "page_obj": page,
            "paginator": paginator,
            "is_filtered": bool(search.strip()),
            "search_value": search,
            "statuses": [
                {"value": value, "chip": register.chip_for(value)}
                for value in register.STATUS_ORDER
            ],
            "save_url": reverse("register_save", args=[session.pk]),
            "arrival_stamp": register.stamp_arrival(session, now).strftime("%H:%M"),
            "reset_url": self._register_url(session),
            "bulk_base_url": self._register_url(session, q=search),
        }
        context.update(_roster_toolbar(session, search))
        context.update(self._bulk_context(session, students, search))
        return context

    def _bulk_context(self, session, students, search: str) -> dict[str, Any]:
        """The confirmation `Mark all present` opens, when one is asked for.

        A real URL rather than a scripted overlay, so the whole control works
        with JavaScript switched off and is reachable by keyboard
        (AGENTS.md section 10.5).
        """
        requested = self.request.GET.get("bulk", "")
        if requested not in register.STATUS_ORDER:
            return {"bulk_status": ""}

        count = students.count()
        chip = register.chip_for(requested)
        return {
            "bulk_status": requested,
            "bulk_chip": chip,
            "confirm_title": register.bulk_confirmation_question(requested, count),
            "confirm_body": (
                f"Every one of the {count} student"
                f"{'' if count == 1 else 's'} currently listed on the "
                f"{session.course.code} roster will be marked {chip.label.lower()}."
                + (" That is the filtered roster, not the whole class." if search.strip() else "")
            ),
            "confirm_detail": (
                "The change is written when you confirm, and is logged against "
                "your staff ID in the register's audit trail. You can still "
                "change any individual row afterwards."
            ),
            "confirm_action_url": reverse("register_save", args=[session.pk]),
            "confirm_label": f"Mark {count} {'student' if count == 1 else 'students'} "
            f"{chip.label.lower()}",
            "confirm_cancel_url": self._register_url(session, q=search),
            # The status and the filter it applies to travel with the POST,
            # never in the action URL: the save reads one source for both.
            "confirm_hidden": [
                {"name": "bulk", "value": requested},
                {"name": "q", "value": search},
            ],
        }

    def _register_url(self, session, *, q: str = "", page: str = "") -> str:
        """The register's own URL, carrying the context worth keeping."""
        return register_url(session.pk, q=q, page=page)


class RegisterSaveView(AttendanceScreenMixin, View):
    """`Save register`, and the bulk control that writes a whole roster. POST only."""

    def post(self, request, *args: Any, **kwargs: Any):
        session = self.get_session(self.kwargs["session_id"])
        now = timezone.localtime()
        search = request.POST.get("q", "")
        page = request.POST.get("page", "")
        bulk = request.POST.get("bulk", "")

        rows = (
            self._bulk_rows(session, bulk, search, now) if bulk else self._submitted_rows(request)
        )
        if rows is None:
            return redirect(register_url(session.pk, q=search, page=page))

        try:
            result = register.save_register(
                session, rows, request.user, now, policy=SystemPolicy.load()
            )
        except register.RosterChanged as exc:
            messages.error(request, str(exc))
            return redirect(register_url(session.pk, q=search, page=page))

        messages.success(request, register.save_confirmation(session, result))
        logger.info(
            "Register saved: session=%s course=%s rows_changed=%s created=%s by user=%s",
            session.pk,
            session.course.code,
            result.rows_changed,
            result.created,
            request.user.pk,
        )
        return redirect(register_url(session.pk, q=search, page=page))

    def _submitted_rows(self, request):
        """The posted roster page, or None once the error has been reported."""
        formset = AttendanceFormSet(request.POST)
        if not formset.is_valid():
            messages.error(
                request,
                "The register was not saved. Check the arrival and departure "
                "times on the highlighted rows and submit again.",
            )
            return None
        return [form.as_row() for form in formset.forms]

    def _bulk_rows(self, session, status: str, search: str, now):
        """Every student on the *filtered* roster, at one status (section 10.5)."""
        if status not in register.STATUS_ORDER:
            messages.error(self.request, "That is not an attendance status.")
            return None
        entries = register.roster_for(session, register.roster_students(session, search=search))
        return register.bulk_rows(entries, status, session, now)


class RegisterAuditView(AttendanceScreenMixin, ListView):
    """One staff member's register saves, newest first.

    No screenshot exists for this screen, so it introduces no new visual
    language (design doc decision 11): the shared panel, data table and
    status chip only.
    """

    template_name = "attendance/audit.html"
    context_object_name = "audits"
    paginate_by = PAGE_SIZE
    breadcrumb = "Register audit history"
    page_eyebrow = "AUDIT TRAIL"

    #: Resolved once per request: both `get_queryset` and `get_context_data`
    #: need it, and the lookup must not cost two queries.
    _staff: StaffUser | None = None

    def get_staff(self) -> StaffUser:
        """The staff member whose saves are listed.

        A lecturer is own-scoped, so they may read their own history and
        nobody else's: another staff id is a 404, not a redacted page.
        """
        if self._staff is None:
            staff = get_object_or_404(StaffUser, staff_id=self.kwargs["staff_id"])
            if self.is_own_scoped() and staff.pk != self.request.user.pk:
                raise Http404("No audit history for that staff member.")
            self._staff = staff
        return self._staff

    def get_queryset(self):
        staff = self.get_staff()
        queryset = RegisterSaveAudit.objects.filter(saved_by=staff).select_related(
            "session__course", "saved_by"
        )
        if self.is_own_scoped():
            queryset = queryset.filter(session__course__lecturer=self.request.user)
        return queryset

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        staff = self.get_staff()
        total = self.get_queryset().count()
        context.update(
            {
                "staff": staff,
                "page_title": f"{staff.full_name}'s register saves",
                "page_supporting": (
                    f"{staff.staff_id} · every attendance register this account has saved, "
                    "newest first."
                ),
                "save_count_label": f"{total} save{'' if total == 1 else 's'}",
                "profile_url": reverse("lecturer_profile", args=[staff.staff_id]),
                "register_home_url": reverse("attendance"),
            }
        )
        return context


def _roster_toolbar(session, search: str) -> dict[str, Any]:
    """The roster's search box: the shared toolbar with no filters and no export.

    `attendance.png` shows neither control, but AGENTS.md section 10.5 and
    design doc decision 12 require search on a roster that paginates at 50.
    The selected session rides along as a hidden field, so searching does not
    throw the operator back to the first session of the day.
    """
    return {
        "toolbar_action": reverse("attendance"),
        "toolbar_hidden": [{"name": "session", "value": session.pk}],
        "toolbar_search": {
            "name": "q",
            "value": search,
            "label": f"Search the {session.course.code} roster by student name or ID",
            "placeholder": "Search student name or ID",
        },
        "toolbar_filters": [],
    }


def register_url(session_id: int, *, q: str = "", page: str = "") -> str:
    """The register URL for one session, carrying the search and page."""
    params = {"session": session_id}
    if q:
        params["q"] = q
    if page:
        params["page"] = page
    return f"{reverse('attendance')}?{urlencode(params)}"
