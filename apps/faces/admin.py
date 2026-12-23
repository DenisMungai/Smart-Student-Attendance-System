"""Admin for consent, templates and the attempt log.

All three are registered read-only, and the template's payload is not among
the fields shown. Two reasons, both from AGENTS.md section 12:

* A `FaceTemplate` typed in here would carry bytes no camera produced and no
  consent permitted, which is exactly the gate section 12.1 exists to close.
  Templates are created by `core.services.faces.enroll_student` or not at
  all.
* A consent row edited by hand would make the audit trail say something that
  did not happen. Consent is granted and withdrawn through the screens that
  log the act.

Deletion stays available on `FaceTemplate` and `FaceConsent`: an
administrator must be able to destroy biometric data from the admin as well
as from the UI. Deleting them here leaves the recogniser's in-memory model
stale until the next process restart, which is why the UI's revocation --
which invalidates it -- is the documented route (AGENTS.md 12.4).
"""

from __future__ import annotations

from django.contrib import admin

from .models import FaceConsent, FaceTemplate, FaceVerificationLog


class ReadOnlyAdmin(admin.ModelAdmin):
    """No adding and no editing; these rows are written by the service."""

    def has_add_permission(self, request) -> bool:
        return False

    def has_change_permission(self, request, obj=None) -> bool:
        return False


@admin.register(FaceConsent)
class FaceConsentAdmin(ReadOnlyAdmin):
    list_display = ["student", "explained_confirmed", "granted_at", "granted_by", "revoked_at"]
    list_filter = ["explained_confirmed", "revoked_at"]
    search_fields = ["student__full_name", "student__student_id"]
    list_select_related = ["student", "granted_by", "revoked_by"]
    readonly_fields = [
        "student",
        "explained_confirmed",
        "granted_at",
        "granted_by",
        "revoked_at",
        "revoked_by",
    ]


@admin.register(FaceTemplate)
class FaceTemplateAdmin(ReadOnlyAdmin):
    """The payload column is deliberately absent from both lists below.

    It is encrypted, so showing it would print a wall of base64, and
    rendering biometric data in a page that is neither the consent screen
    nor the desk is not something this admin needs to do.
    """

    list_display = ["student", "algorithm_version", "created_at", "payload_size"]
    list_filter = ["algorithm_version"]
    search_fields = ["student__full_name", "student__student_id"]
    list_select_related = ["student"]
    readonly_fields = ["student", "algorithm_version", "created_at", "payload_size"]
    exclude = ["payload"]

    @admin.display(description="Encrypted size")
    def payload_size(self, obj: FaceTemplate) -> str:
        return f"{len(obj.payload)} bytes"


@admin.register(FaceVerificationLog)
class FaceVerificationLogAdmin(ReadOnlyAdmin):
    list_display = ["attempted_at", "outcome", "matched_student", "confidence", "operator"]
    list_filter = ["outcome"]
    search_fields = ["matched_student__full_name", "matched_student__student_id"]
    list_select_related = ["matched_student", "operator", "session"]
    date_hierarchy = "attempted_at"
    readonly_fields = [
        "attempted_at",
        "session",
        "matched_student",
        "outcome",
        "confidence",
        "operator",
    ]

    def has_delete_permission(self, request, obj=None) -> bool:
        """The access log is not editable from either direction.

        AGENTS.md 12.6 requires every attempt to be logged; a log an
        administrator can quietly prune does not answer the question it
        exists to answer.
        """
        return False
