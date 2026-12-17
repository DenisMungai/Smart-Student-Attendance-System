"""Server-side role enforcement.

Two layers guard every screen (AGENTS.md section 11): this mixin decides
whether the view may be reached at all, and the view's queryset decides which
records are visible. Hiding a nav link is presentation, never protection, so
the sidebar renders identically for every role.
"""

from __future__ import annotations

import logging

from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import render

from core import permissions

logger = logging.getLogger(__name__)


class RoleRequiredMixin(LoginRequiredMixin):
    """Requires sign-in, then a matrix cell for `required_area`.

    A barred screen renders a 403 that names the roles that may reach it and
    who to ask, rather than a hidden link or a bare error.
    """

    required_area: str = ""

    def get_required_area(self) -> str:
        if not self.required_area:
            raise ValueError(
                f"{type(self).__name__} must set `required_area` to a key in "
                "core.permissions.MATRIX."
            )
        return self.required_area

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return super().dispatch(request, *args, **kwargs)

        area = self.get_required_area()
        if not permissions.can_access(request.user, area):
            return self.render_forbidden(request, area)
        return super().dispatch(request, *args, **kwargs)

    def render_forbidden(self, request, area: str):
        rule = permissions.get_rule(area)
        logger.info(
            "Access refused: user=%s role=%s area=%s",
            request.user.pk,
            getattr(request.user, "role", None),
            area,
        )
        context = {
            "area_label": rule.label,
            "allowed_roles": permissions.allowed_roles_sentence(area),
        }
        return render(request, "base/403.html", context, status=403)

    def is_own_scoped(self) -> bool:
        """True when this user's queryset must be narrowed to their own courses."""
        return permissions.is_own_scoped(self.request.user, self.get_required_area())
