"""The application shell: sidebar, top bar, page header and 403 behaviour."""

from __future__ import annotations

import pytest
from django.urls import reverse
from django.utils.html import escape

from core.navigation import NAV_GROUPS

ALL_NAV_URLS = [item.url_name for group in NAV_GROUPS for item in group.items]
#: Labels as they appear in rendered HTML ("Courses & classes" is escaped).
ALL_NAV_LABELS = [escape(item.label) for group in NAV_GROUPS for item in group.items]


@pytest.mark.django_db
def test_every_sidebar_link_resolves_and_renders(client, admin_staff):
    client.force_login(admin_staff)

    for url_name in ALL_NAV_URLS:
        response = client.get(reverse(url_name))
        assert response.status_code == 200, url_name


@pytest.mark.django_db
def test_sidebar_renders_the_three_groups_in_order(client, admin_staff):
    client.force_login(admin_staff)
    content = client.get(reverse("overview")).content.decode()

    workspace = content.index("Workspace")
    insights = content.index("Insights")
    administration = content.index("Administration")
    assert workspace < insights < administration

    for label in ALL_NAV_LABELS:
        assert label in content


@pytest.mark.django_db
def test_sidebar_is_identical_for_every_role(client, staff_factory):
    """Links are never hidden: presentation is not protection (AGENTS.md 11)."""

    def sidebar_links(role: str) -> list[str]:
        user = staff_factory(role=role)
        client.force_login(user)
        content = client.get(reverse("overview")).content.decode()
        start = content.index('class="sidebar__nav"')
        end = content.index('class="sidebar__footer"')
        section = content[start:end]
        return [label for label in ALL_NAV_LABELS if label in section]

    baseline = sidebar_links("ADMIN")
    assert len(baseline) == 9
    for role in ("FACULTY_COORDINATOR", "TIMETABLE_OFFICER", "LECTURER"):
        assert sidebar_links(role) == baseline


@pytest.mark.django_db
def test_active_item_is_a_white_inset_row_marked_aria_current(client, admin_staff):
    client.force_login(admin_staff)
    content = client.get(reverse("students")).content.decode()

    assert "nav-item nav-item--active" in content
    assert 'aria-current="page"' in content
    # The active row belongs to the page that is open, not to another link.
    active_fragment = content[content.index("nav-item--active") :][:400]
    assert "Students" in active_fragment


@pytest.mark.django_db
def test_top_bar_shows_breadcrumb_and_identity_without_a_notification_bell(client, staff_factory):
    user = staff_factory(role="ADMIN", full_name="Amina Mwangi")
    client.force_login(user)
    content = client.get(reverse("overview")).content.decode()

    assert "Registry" in content
    assert 'aria-label="Breadcrumb"' in content
    assert "Amina Mwangi" in content
    assert "Registry Administrator" in content
    assert ">AM<" in content
    assert "notification" not in content.lower()


@pytest.mark.django_db
def test_shell_provides_skip_link_landmarks_and_academic_footer(
    client, admin_staff, current_period
):
    client.force_login(admin_staff)
    content = client.get(reverse("overview")).content.decode()

    assert 'class="skip-link" href="#main-content"' in content
    assert 'id="main-content"' in content
    assert 'aria-label="Primary"' in content
    assert "Academic Year 2026/27" in content
    assert "Semester I" in content


@pytest.mark.django_db
def test_wordmark_and_descriptor_come_from_the_policy(client, admin_staff):
    """The screenshots' NORTHBRIDGE / UNIVERSITY REGISTRY, read from the policy.

    Both are stored in their real case; the capitals are a CSS treatment.
    """
    client.force_login(admin_staff)
    content = client.get(reverse("overview")).content.decode()

    assert 'class="sidebar__wordmark">Northbridge<' in content
    assert 'class="sidebar__descriptor">University Registry<' in content


@pytest.mark.django_db
def test_shell_renders_before_any_reference_data_exists(client, admin_staff):
    """A migrated but unseeded database must not 500 the shell."""
    response = client.get(reverse("overview"))
    assert response.status_code == 302  # signed out, but it resolved

    client.force_login(admin_staff)
    response = client.get(reverse("overview"))

    assert response.status_code == 200
    assert "Academic Year" not in response.content.decode()


@pytest.mark.django_db
def test_each_page_has_exactly_one_h1(client, admin_staff):
    client.force_login(admin_staff)

    for url_name in ALL_NAV_URLS:
        content = client.get(reverse(url_name)).content.decode()
        assert content.count("<h1") == 1, url_name


@pytest.mark.django_db
def test_sign_out_is_a_post_form_not_a_link(client, admin_staff):
    client.force_login(admin_staff)
    content = client.get(reverse("overview")).content.decode()

    assert f'<form method="post" action="{reverse("logout")}"' in content
    assert "csrfmiddlewaretoken" in content
    assert f'href="{reverse("logout")}"' not in content


@pytest.mark.django_db
def test_barred_screen_returns_403_that_explains_the_refusal(client, staff_factory):
    lecturer = staff_factory(role="LECTURER")
    client.force_login(lecturer)

    response = client.get(reverse("lecturers"))

    assert response.status_code == 403
    content = response.content.decode()
    assert "Lecturers: directory and profile" in content
    assert "Registry Administrator or Faculty Coordinator" in content
    assert "Lecturer" in content


@pytest.mark.django_db
def test_timetable_officer_is_barred_from_reports_but_reaches_courses(client, staff_factory):
    officer = staff_factory(role="TIMETABLE_OFFICER")
    client.force_login(officer)

    assert client.get(reverse("courses")).status_code == 200
    assert client.get(reverse("reports")).status_code == 403


@pytest.mark.django_db
def test_no_sidebar_destination_is_a_placeholder_any_more(client, admin_staff):
    """Settings was the last one; step 10 deleted the class and the template."""
    client.force_login(admin_staff)

    for url_name in ALL_NAV_URLS:
        content = client.get(reverse(url_name)).content.decode()
        assert "is not built yet" not in content, url_name
        assert "build-order" not in content.lower(), url_name


@pytest.mark.django_db
def test_the_face_verification_link_now_reaches_a_real_screen(client, admin_staff):
    """Build-order step 9 replaced the placeholder with the desk itself."""
    client.force_login(admin_staff)
    content = client.get(reverse("faces")).content.decode()

    assert "Face verification desk" in content
    assert "step 9" not in content
