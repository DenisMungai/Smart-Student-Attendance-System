"""Settings routes.

One screen, three tabs, three POST targets. Each tab posts to its own URL so
a rejected save on one tab cannot discard an unsaved edit on another (D6).
"""

from django.urls import path

from apps.accounts import settings_views

urlpatterns = [
    path("", settings_views.SettingsView.as_view(), name="settings"),
    path("profile/", settings_views.ProfileSaveView.as_view(), name="settings_profile"),
    path("security/", settings_views.SecuritySaveView.as_view(), name="settings_security"),
    path("system/", settings_views.SystemSaveView.as_view(), name="settings_system"),
]
