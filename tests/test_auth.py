"""Authentication: the StaffUser model, sign-in, sign-out and gating."""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from tests.conftest import PASSWORD

User = get_user_model()


@pytest.mark.django_db
def test_staff_user_is_created_and_authenticates_by_email(staff_factory):
    user = staff_factory(role="LECTURER", email="amina.mwangi@northbridge.ac.ke")

    assert user.USERNAME_FIELD == "email"
    assert user.get_username() == "amina.mwangi@northbridge.ac.ke"
    assert user.check_password(PASSWORD)
    assert user.role == "LECTURER"


@pytest.mark.django_db
def test_create_user_normalizes_email_and_requires_identity_fields():
    user = User.objects.create_user(
        email="Grace.Otieno@NorthBridge.AC.KE",
        full_name="Grace Otieno",
        staff_id="NU-STAFF-0042",
        password=PASSWORD,
    )
    assert user.email == "Grace.Otieno@northbridge.ac.ke"

    with pytest.raises(ValueError):
        User.objects.create_user(
            email="", full_name="No Email", staff_id="NU-STAFF-0043", password=PASSWORD
        )


@pytest.mark.django_db
def test_create_superuser_sets_admin_role_and_flags():
    user = User.objects.create_superuser(
        email="registrar@northbridge.ac.ke",
        full_name="Amina Mwangi",
        staff_id="NU-STAFF-0001",
        password=PASSWORD,
    )

    assert user.role == "ADMIN"
    assert user.is_staff is True
    assert user.is_superuser is True


@pytest.mark.django_db
def test_initials_and_str(staff_factory):
    user = staff_factory(full_name="Amina Mwangi")
    assert user.initials == "AM"
    assert str(user) == "Amina Mwangi"


@pytest.mark.django_db
def test_login_page_renders(client):
    response = client.get(reverse("login"))

    assert response.status_code == 200
    content = response.content.decode()
    assert "Sign in to Registry" in content
    assert "University email" in content
    assert "Sign in securely" in content


@pytest.mark.django_db
def test_valid_credentials_redirect_to_overview(client, admin_staff):
    response = client.post(
        reverse("login"),
        {"username": admin_staff.email, "password": PASSWORD},
    )

    assert response.status_code == 302
    assert response.url == reverse("overview")
    assert client.session.get("_auth_user_id") == str(admin_staff.pk)


@pytest.mark.django_db
def test_invalid_credentials_redisplay_the_form_with_an_alert(client, admin_staff):
    response = client.post(
        reverse("login"),
        {"username": admin_staff.email, "password": "wrong-password"},
    )

    assert response.status_code == 200
    content = response.content.decode()
    assert "That email and password do not match a staff account." in content
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_anonymous_overview_redirects_to_login_with_next(client):
    response = client.get(reverse("overview"))

    assert response.status_code == 302
    assert response.url == f"{reverse('login')}?next={reverse('overview')}"


@pytest.mark.django_db
def test_root_redirects_anonymous_to_login_and_authenticated_to_overview(client, admin_staff):
    anonymous = client.get("/")
    assert anonymous.status_code == 302
    assert anonymous.url == reverse("overview")

    client.force_login(admin_staff)
    authenticated = client.get("/", follow=True)
    assert authenticated.status_code == 200
    assert authenticated.redirect_chain[-1][0] == reverse("overview")


@pytest.mark.django_db
def test_logout_rejects_get_and_succeeds_on_post(client, admin_staff):
    client.force_login(admin_staff)

    get_response = client.get(reverse("logout"))
    assert get_response.status_code == 405
    assert client.session.get("_auth_user_id") == str(admin_staff.pk)

    post_response = client.post(reverse("logout"))
    assert post_response.status_code == 302
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_remember_me_unchecked_expires_session_with_browser(client, admin_staff):
    client.post(reverse("login"), {"username": admin_staff.email, "password": PASSWORD})
    assert client.session.get_expire_at_browser_close() is True


@pytest.mark.django_db
def test_remember_me_checked_keeps_configured_session_age(client, admin_staff):
    client.post(
        reverse("login"),
        {"username": admin_staff.email, "password": PASSWORD, "remember_me": "1"},
    )
    assert client.session.get_expire_at_browser_close() is False


@pytest.mark.django_db
def test_password_help_page_explains_administrator_reset(client):
    response = client.get(reverse("password_help"))

    assert response.status_code == 200
    assert "reset by an administrator" in response.content.decode()
