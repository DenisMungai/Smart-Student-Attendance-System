"""The consent screen, the capture screen, the verification desk and revocation.

Views are thin by rule (AGENTS.md section 6): they read the request, call
`core.services.faces`, and render. Nothing here decides whether consent
permits enrollment, what a frame contains, or whether an arrival is late --
the service does, and every one of those rules is tested without HTTP.

Two things are worth stating because they are easy to get wrong.

**The frame posts carry CSRF like every other POST.** There is no
`@csrf_exempt` anywhere in this file (AGENTS.md section 17); the camera
script reads the token the template renders and sends it as a header, which
is what `CsrfViewMiddleware` already accepts.

**Both camera screens render and remain useful without JavaScript.** With
the script absent the camera panel states what it needs, and every other
control on the page -- the session selector, the consent checkbox, the
manual register link, revocation -- is an ordinary form or link.
"""

from __future__ import annotations

import logging
from typing import Any

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import cached_property
from django.views.generic import TemplateView, View

from apps.faces.forms import FaceConsentForm, SessionSelectForm
from apps.faces.models import FaceVerificationLog
from apps.students.models import Student
from core.forms import focus_first_error
from core.mixins import RoleRequiredMixin
from core.services import face_engine, face_templates, faces, register, student_directory

logger = logging.getLogger(__name__)

#: The frame field both camera screens post.
FRAME_FIELD = "frame"

#: One slot per sample the capture screen tracks, numbered from 1.
SAMPLE_SLOTS: tuple[int, ...] = tuple(range(1, face_engine.ENROLLMENT_SAMPLES + 1))


class FaceScreenMixin(RoleRequiredMixin):
    """Shell context every face screen shares.

    `nav_key` is `faces` on all four, including the two that hang off a
    student URL: `faceConsent.png` shows **Face verification** as the active
    sidebar row and `Registry / Face consent` as the breadcrumb, not the
    Students row.
    """

    nav_key = "faces"
    breadcrumb = "Face verification"
    page_eyebrow = ""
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


class StudentFaceScreenMixin(FaceScreenMixin):
    """The three screens addressed by a student id.

    All three are `faces.enroll`, which is ADMIN only (D1): recording
    biometric consent, capturing samples and withdrawing consent are
    registry acts, not teaching ones.
    """

    required_area = "faces.enroll"
    breadcrumb = "Face consent"

    @cached_property
    def student(self) -> Student:
        """The student, from the directory queryset rather than from `objects`.

        Scoping is applied in the queryset, never in the template
        (AGENTS.md section 11), so an id outside the caller's scope is a 404
        from their own queryset rather than someone else's record. Cached
        because three of these screens read it from both the handler and the
        context, and a directory lookup per read would be a needless query.
        """
        return get_object_or_404(
            student_directory.visible_students(self.request.user, own_scoped=self.is_own_scoped()),
            student_id=self.kwargs["student_id"],
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        student = self.student
        context["student"] = student
        context.setdefault("state", faces.consent_state(student))
        context["consent_url"] = reverse("face_consent", args=[student.student_id])
        context["capture_url"] = reverse("face_capture", args=[student.student_id])
        context["revoke_url"] = reverse("face_revoke", args=[student.student_id])
        context["profile_url"] = student.get_absolute_url()
        context["consent_tab_url"] = f"{student.get_absolute_url()}?tab=consent"
        context["sample_target"] = face_engine.ENROLLMENT_SAMPLES
        # The template renders one slot per sample and cannot count, so the
        # numbers are supplied rather than computed in the page.
        context["sample_slots"] = SAMPLE_SLOTS
        return context


class FaceConsentView(StudentFaceScreenMixin, TemplateView):
    """Register face consent (UI_Design/faceConsent.png)."""

    template_name = "faces/consent.html"
    page_eyebrow = "OPTIONAL BIOMETRIC FEATURE"
    page_title = "Register face consent"
    page_supporting = "Record permission and create a secure face template for verification"

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context.setdefault(
            "form",
            FaceConsentForm(
                initial={"explained_confirmed": context["state"].is_recorded},
            ),
        )
        context["consent_terms"] = faces.CONSENT_TERMS
        context["cancel_url"] = context["profile_url"]
        return context

    def post(self, request, *args: Any, **kwargs: Any):
        """Both buttons write the same row; they differ only in where they go (D4).

        Neither can write one with the checkbox clear: that is a field error
        rendered below the control, so the refusal states its reason instead
        of miming it with a disabled button.
        """
        student = self.student
        form = FaceConsentForm(request.POST)
        if not form.is_valid():
            focus_first_error(form)
            return self.render_to_response(self.get_context_data(form=form))

        faces.grant_consent(student, request.user, explained=True)
        messages.success(
            request,
            f"Face consent was recorded for {student.full_name} ({student.student_id}).",
        )
        if request.POST.get("action") == "capture":
            return redirect("face_capture", student_id=student.student_id)
        return redirect(f"{student.get_absolute_url()}?tab=consent")


class FaceCaptureView(StudentFaceScreenMixin, TemplateView):
    """Enrollment capture -- the 19th surface, sanctioned by AGENTS.md 9.8.

    `faceConsent.png` ends at `Continue to camera` and nothing follows it, so
    this screen reuses the desk's camera panel rather than inventing a second
    one.
    """

    template_name = "faces/capture.html"
    page_eyebrow = "OPTIONAL BIOMETRIC FEATURE"
    page_title = "Capture face samples"
    page_supporting = (
        "Five samples are taken and stored as encrypted templates \u2014 no camera image is kept"
    )

    def get(self, request, *args: Any, **kwargs: Any):
        """Refuse the screen itself without consent, not only the frame post.

        The service gate is the one that counts (AGENTS.md 12.1); this is
        the courtesy that sends an operator who arrived by URL to the screen
        that records consent, rather than to a camera that will refuse every
        sample.
        """
        if not faces.consent_state(self.student).is_recorded:
            messages.error(
                request,
                f"Record face consent for {self.student.full_name} before capturing any sample.",
            )
            return redirect("face_consent", student_id=self.student.student_id)
        return super().get(request, *args, **kwargs)

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        context["frame_url"] = reverse("face_capture_frame", args=[self.student.student_id])
        context["engine_available"] = face_engine.get_engine().available
        return context


class FaceCaptureFrameView(StudentFaceScreenMixin, View):
    """One posted sample. Returns the capture panel for the script to swap in.

    The frame is held in memory, handed to the service and discarded; no
    unprocessed frame is written to disk (AGENTS.md 12.8).
    """

    def post(self, request, *args: Any, **kwargs: Any) -> HttpResponse:
        student = self.student
        frame = request.FILES.get(FRAME_FIELD)
        data = frame.read() if frame is not None else b""

        try:
            faces.enroll_student(student, data, request.user)
        except faces.ConsentMissing as exc:
            return self._panel(request, student, str(exc), status=403, outcome="NO_CONSENT")
        except faces.NoFaceDetected as exc:
            return self._panel(request, student, str(exc), status=200, outcome="NO_FACE")
        except face_templates.FrameUnreadable as exc:
            return self._panel(request, student, str(exc), status=400, outcome="ERROR")
        except face_templates.TemplateKeyMissing:
            # Never surfaced verbatim: the message names the environment
            # variable and belongs in the console, not on a desk screen.
            logger.exception("Face capture attempted without a usable encryption key")
            return self._panel(
                request,
                student,
                "Face templates cannot be stored on this installation. "
                "Continue with manual attendance and tell ICT Services.",
                status=500,
                outcome="ERROR",
            )

        state = faces.consent_state(student)
        note = (
            f"Sample {state.templates} of {face_engine.ENROLLMENT_SAMPLES} stored."
            if not state.is_complete
            else f"All {face_engine.ENROLLMENT_SAMPLES} samples stored. "
            f"{student.full_name} is enrolled."
        )
        return self._panel(request, student, note, status=200, outcome="STORED")

    def _panel(
        self,
        request,
        student: Student,
        note: str,
        *,
        status: int,
        outcome: str,
    ) -> HttpResponse:
        """Log every refusal before rendering it.

        `enroll_student` raises rather than logging, because the operator's
        wording belongs to the screen; the `FaceVerificationLog` row for a
        consentless attempt is written here so AGENTS.md 12.6 holds for the
        enrollment path too.
        """
        if outcome == "NO_CONSENT":
            FaceVerificationLog.objects.create(
                outcome=FaceVerificationLog.Outcome.NO_CONSENT,
                matched_student=student,
                operator=request.user,
            )
            logger.info(
                "Face capture refused: no consent for student=%s by user=%s",
                student.student_id,
                request.user.pk,
            )

        state = faces.consent_state(student)
        return render(
            request,
            "faces/_capture_panel.html",
            {
                "student": student,
                "state": state,
                "capture_note": note,
                "capture_outcome": outcome,
                "sample_target": face_engine.ENROLLMENT_SAMPLES,
                "sample_slots": SAMPLE_SLOTS,
                "profile_url": student.get_absolute_url(),
            },
            status=status,
        )


class FaceRevokeView(StudentFaceScreenMixin, TemplateView):
    """Withdraw consent: delete the templates, keep the record (AGENTS.md 12.4)."""

    template_name = "faces/revoke.html"
    page_eyebrow = "OPTIONAL BIOMETRIC FEATURE"
    page_title = "Withdraw face consent"
    page_supporting = "Deleting the stored templates is immediate and cannot be undone."

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        student = context["student"]
        state = context["state"]
        noun = "template" if state.templates == 1 else "templates"
        context.update(
            {
                "confirm_title": f"Withdraw face consent for {student.full_name}?",
                "confirm_body": (
                    f"{state.templates} encrypted face {noun} stored for "
                    f"{student.full_name} ({student.student_id}) will be deleted "
                    "immediately, and face verification will stop matching them."
                ),
                "confirm_detail": (
                    "The consent record itself is kept and stamped as withdrawn, so "
                    "the audit trail still shows that consent was given and then "
                    "withdrawn. Attendance history is untouched, and consent can be "
                    "recorded again later."
                ),
                "confirm_action_url": context["revoke_url"],
                "confirm_label": "Withdraw consent and delete templates",
                "confirm_cancel_url": f"{student.get_absolute_url()}?tab=consent",
            }
        )
        return context

    def post(self, request, *args: Any, **kwargs: Any):
        student = self.student
        deleted = faces.revoke_consent(student, request.user)
        noun = "template" if deleted == 1 else "templates"
        messages.success(
            request,
            f"Face consent was withdrawn for {student.full_name} "
            f"({student.student_id}). {deleted} encrypted face {noun} deleted.",
        )
        return redirect(f"{student.get_absolute_url()}?tab=consent")


class FaceDeskView(FaceScreenMixin, TemplateView):
    """The verification desk (UI_Design/facial.png)."""

    required_area = "faces.verify"
    template_name = "faces/desk.html"
    page_eyebrow = "OPTIONAL VERIFICATION"
    page_title = "Face verification desk"
    page_supporting = (
        "Consent-based matching for faster attendance \u2014 manual entry remains available"
    )

    def available_sessions(self):
        """Today's sessions the operator may take a register for.

        Scoped by `core.services.register.visible_sessions`, so a lecturer's
        selector offers their own sessions and nobody else's.
        """
        return register.sessions_on(
            register.visible_sessions(self.request.user, own_scoped=self.is_own_scoped()),
            timezone.localdate(),
        )

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        context = super().get_context_data(**kwargs)
        sessions = self.available_sessions()
        # `?session=` preselects the session the operator arrived from, which
        # is the only inference the desk makes -- and it is the operator's,
        # not a guess at "the live session" (D6).
        arrived_from = self.request.GET.get("session") or None
        form = SessionSelectForm(
            data={"session": arrived_from} if arrived_from else None,
            sessions=sessions,
        )
        if arrived_from:
            form.is_valid()

        context.update(
            {
                "form": form,
                "sessions": sessions,
                "has_sessions": sessions.exists(),
                "scan_url": reverse("face_scan"),
                "register_url": reverse("attendance"),
                "assurances": faces.DESK_ASSURANCES,
                "engine_available": face_engine.get_engine().available,
            }
        )
        context.setdefault("result", None)
        return context


class FaceScanView(FaceDeskView):
    """One posted frame, matched against the chosen session.

    Returns the result panel alone, which the camera script swaps into the
    desk. A browser with no JavaScript never reaches this route -- the desk
    tells it to use the manual register instead.
    """

    def post(self, request, *args: Any, **kwargs: Any) -> HttpResponse:
        form = SessionSelectForm(data=request.POST, sessions=self.available_sessions())
        if not form.is_valid():
            return render(
                request,
                "faces/_result_panel.html",
                {
                    "result": None,
                    "result_error": (
                        "Choose the class session this scan marks attendance for, then scan again."
                    ),
                    "assurances": faces.DESK_ASSURANCES,
                },
                status=400,
            )

        frame = request.FILES.get(FRAME_FIELD)
        result = faces.verify_frame(
            frame.read() if frame is not None else b"",
            form.cleaned_data["session"],
            request.user,
            now=timezone.localtime(),
        )
        return render(
            request,
            "faces/_result_panel.html",
            {
                "result": result,
                "result_error": "",
                "assurances": faces.DESK_ASSURANCES,
                "register_url": reverse("attendance"),
            },
        )
