"""The archive row every generated report writes.

AGENTS.md section 13: "Generation writes a `GeneratedReport` row so the
archive reflects reality." Generating a file without recording it would make
the archive a claim rather than a record, so the row and the file are written
together or not at all.

Two things here are deliberate and are worth stating, because neither is
obvious from design doc section 8's field list.

**The file is not media.** A generated report names students and the sessions
they missed. `MEDIA_ROOT` is served by the web server with no authentication
in production, and by Django itself while DEBUG is on, so a report stored
there would be readable by anyone who guessed its URL -- the same leak
section 17 forbids for face data, over the same class of data. Report files
therefore live under `REPORT_STORAGE_ROOT`, outside `MEDIA_ROOT`, and the only
way to read one is the authenticated, role-checked download view. The stored
name also carries a `secrets.token_urlsafe` component so that a filename is
not guessable even to someone with shell access to the directory listing of a
backup.

**`payload` holds the builder's output.** A report issued on 3 November must
still say what it said on 3 November after November's registers are saved.
Re-querying at preview time would quietly rewrite history, so the preview, and
both format buttons beside it, render from this stored snapshot. It is the
same argument as `AttendanceWarning.attendance_rate_at_issue`: an official
record is a snapshot, not a live view.
"""

from __future__ import annotations

import secrets
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.functional import cached_property
from django.utils.text import slugify

#: Random component of a stored filename, in URL-safe bytes before encoding.
FILENAME_TOKEN_BYTES = 9


class ReportStorage(FileSystemStorage):
    """Private storage rooted at `REPORT_STORAGE_ROOT`, read lazily.

    `FileSystemStorage` resolves an explicit `location` once and caches it,
    and its `setting_changed` handler only knows the `MEDIA_*` settings. A
    storage constructed with `location=settings.REPORT_STORAGE_ROOT` would
    therefore ignore an override of that setting -- which means a test could
    not redirect it, and every test that generated a report would write a
    real file into the working tree. Reading the setting on first access and
    dropping the cache when it changes keeps the root configurable, so tests
    point it at a temporary directory and leave nothing behind.
    """

    def __init__(self, **kwargs: object) -> None:
        super().__init__(location=None, **kwargs)

    @cached_property
    def base_location(self) -> str:
        return str(settings.REPORT_STORAGE_ROOT)

    def _clear_cached_properties(self, setting: str, **kwargs: object) -> None:
        super()._clear_cached_properties(setting, **kwargs)
        if setting == "REPORT_STORAGE_ROOT":
            self.__dict__.pop("base_location", None)
            self.__dict__.pop("location", None)


def report_storage() -> ReportStorage:
    """Private storage, outside `MEDIA_ROOT` and never served by the web server.

    A callable rather than a module-level instance so the migration records
    the reference and not a machine-specific absolute path.
    """
    return ReportStorage()


def report_upload_path(instance: GeneratedReport, filename: str) -> str:
    """`monthly/2026-11-03-Ab3kQ1x-monthly-attendance.pdf`.

    The date makes a directory listing readable, the token makes a filename
    unguessable, and the slug keeps a downloaded file recognisable in the
    reader's Downloads folder.
    """
    stamp = timezone.localdate().isoformat()
    token = secrets.token_urlsafe(FILENAME_TOKEN_BYTES)
    stem = slugify(instance.name)[:60] or "report"
    suffix = Path(filename).suffix.lower() or f".{instance.format.lower()}"
    return f"{instance.report_type.lower()}/{stamp}-{token}-{stem}{suffix}"


class GeneratedReportQuerySet(models.QuerySet):
    """Scoping, written once (AGENTS.md section 11).

    A lecturer sees the reports they generated and no one else's, applied in
    the queryset rather than in a template, so typing another lecturer's
    report id into the URL produces a 404 from their own queryset instead of
    someone else's students.
    """

    def visible_to(self, user: object, *, own_scoped: bool) -> GeneratedReportQuerySet:
        queryset = self.select_related("generated_by")
        return queryset.filter(generated_by=user) if own_scoped else queryset

    def of_format(self, value: str) -> GeneratedReportQuerySet:
        return self.filter(format=value) if value else self

    def of_type(self, value: str) -> GeneratedReportQuerySet:
        return self.filter(report_type=value) if value else self

    def matching(self, search: str) -> GeneratedReportQuerySet:
        search = search.strip()
        return self.filter(name__icontains=search) if search else self


class GeneratedReportManager(models.Manager.from_queryset(GeneratedReportQuerySet)):
    """Where a report becomes a record."""

    def record(self, *, data: object, actor: object, file_format: str) -> GeneratedReport:
        """Render `data` as `file_format`, store both, return the row.

        One row and one file per generation, written together: AGENTS.md
        section 13 requires the row so "the archive reflects reality", and a
        row whose file failed to write would be exactly the lie it is meant
        to prevent. The payload is stored alongside, so the preview and every
        later export render the snapshot rather than a fresh query.

        Imported here rather than at module scope: the renderers import the
        policy and academics models, and a model module that imported them
        back at load time would make app loading order matter.
        """
        from core.services import report_files

        report = self.model(
            name=data.name,
            report_type=data.report_type,
            scope=data.scope,
            period_start=data.period_start,
            period_end=data.period_end,
            generated_by=actor,
            format=file_format,
            payload=data.as_payload(),
        )
        report.file.save(
            report_files.filename_for(data, file_format),
            ContentFile(report_files.render(data, file_format)),
            save=True,
        )
        return report


class GeneratedReport(models.Model):
    """One report that was generated, with the file it produced. Brief G."""

    class Type(models.TextChoices):
        DAILY = "DAILY", "Daily attendance report"
        WEEKLY = "WEEKLY", "Weekly attendance report"
        MONTHLY = "MONTHLY", "Monthly attendance report"
        COURSE = "COURSE", "Course attendance report"
        STUDENT = "STUDENT", "Individual student record"

    class Format(models.TextChoices):
        PDF = "PDF", "PDF"
        XLSX = "XLSX", "XLSX"
        CSV = "CSV", "CSV"

    name = models.CharField(max_length=200)
    report_type = models.CharField(max_length=16, choices=Type.choices)

    #: The filters the report was generated under: department, course,
    #: student and the readable label the archive prints. Stored rather than
    #: re-derived so the archive can name a scope whose department has since
    #: been renamed.
    scope = models.JSONField(default=dict, blank=True)

    period_start = models.DateField()
    period_end = models.DateField()

    generated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="generated_reports",
    )
    generated_at = models.DateTimeField(auto_now_add=True)

    format = models.CharField(max_length=8, choices=Format.choices)
    file = models.FileField(
        upload_to=report_upload_path,
        storage=report_storage,
        max_length=255,
    )

    #: The builder's output, exactly as it was when the report was issued.
    payload = models.JSONField(default=dict, blank=True)

    objects = GeneratedReportManager()

    class Meta:
        verbose_name = "generated report"
        verbose_name_plural = "generated reports"
        ordering = ["-generated_at", "-pk"]
        indexes = [
            models.Index(fields=["-generated_at"], name="report_generated_at_idx"),
            models.Index(fields=["report_type"], name="report_type_idx"),
            models.Index(fields=["format"], name="report_format_idx"),
            models.Index(fields=["generated_by"], name="report_generated_by_idx"),
        ]

    def __str__(self) -> str:
        return self.name

    def get_absolute_url(self) -> str:
        return reverse("report_preview", args=[self.pk])

    @property
    def download_url(self) -> str:
        return reverse("report_download", args=[self.pk])

    @property
    def scope_label(self) -> str:
        """What the archive's Scope column prints."""
        return self.scope.get("label", "") or "—"

    @property
    def format_chip(self) -> str:
        """Chip tone for the format, matching UI_Design/reports.png.

        PDF reads red and XLSX blue there. CSV has no screenshot, so it takes
        the neutral chip rather than borrowing a meaning it has not been
        given. The chip always carries its format as text (section 16).
        """
        return {
            self.Format.PDF: "warning",
            self.Format.XLSX: "blue",
            self.Format.CSV: "neutral",
        }.get(self.format, "neutral")
