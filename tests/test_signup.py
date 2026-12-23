"""Public self-registration from the login screen (design doc 12.3).

The route is anonymous and grants immediate access, so what it *cannot* do
matters more than what it can: the role is forced, no courses are awarded,
and the admin-side creator is untouched. Those are the tests that have to
hold even if the screen is restyled.
"""

from __future__ import annotations

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from tests.conftest import PASSWORD

User = get_user_model()

NEW_PASSWORD = "Reg1stry-N3w-Pass"


def signup_payload(in_department, **overrides) -> dict[str, str]:
    """A valid submission; override one key to make it invalid.

    The positional is `in_department`, not `department`, so a test may
    override the posted `department` key by name.
    """
    payload = {
        "full_name": "Grace Wanjiru",
        "staff_id": "FAC-0021",
        "email": "g.wanjiru@northbridge.ac.ke",
        "phone": "+254 711 443 229",
        "department": str(in_department.pk),
        "password": NEW_PASSWORD,
        "confirm_password": NEW_PASSWORD,
    }
    payload.update(overrides)
    return payload


@pytest.mark.django_db
def test_sign_up_page_is_reachable_anonymously(client):
    response = client.get(reverse("signup"))

    assert response.status_code == 200
    assert "Create your account" in response.content.decode()


@pytest.mark.django_db
def test_login_page_links_to_sign_up(client):
    response = client.get(reverse("login"))

    body = response.content.decode()
    assert reverse("signup") in body
    assert "Create an account" in body


@pytest.mark.django_db
def test_valid_submission_creates_an_active_lecturer_and_signs_them_in(client, reference_data):
    response = client.post(
        reverse("signup"), signup_payload(reference_data["department"]), follow=True
    )

    user = User.objects.get(email="g.wanjiru@northbridge.ac.ke")
    assert user.role == User.Role.LECTURER
    assert user.is_active is True
    assert user.must_change_password is False
    assert user.check_password(NEW_PASSWORD)
    # Signed in at once -- the whole point of the immediate-access choice.
    assert response.wsgi_request.user == user
    assert response.redirect_chain[-1][0] == reverse("overview")


@pytest.mark.django_db
def test_confirmation_names_the_new_account(client, reference_data):
    response = client.post(
        reverse("signup"), signup_payload(reference_data["department"]), follow=True
    )

    messages = [str(m) for m in response.context["messages"]]
    assert any("Grace Wanjiru" in message for message in messages)


@pytest.mark.django_db
def test_a_posted_role_is_ignored(client, reference_data):
    """The guard that keeps an open route survivable.

    Anyone can reach this form; nobody may choose what it creates.
    """
    for role in (User.Role.ADMIN, User.Role.FACULTY_COORDINATOR, User.Role.TIMETABLE_OFFICER):
        User.objects.filter(email="g.wanjiru@northbridge.ac.ke").delete()
        payload = signup_payload(reference_data["department"], role=role.value)

        client.post(reverse("signup"), payload)

        user = User.objects.get(email="g.wanjiru@northbridge.ac.ke")
        assert user.role == User.Role.LECTURER, f"posting role={role.value} changed the role"
        assert user.is_staff is False
        assert user.is_superuser is False


@pytest.mark.django_db
def test_a_new_account_holds_no_courses(client, reference_data, course):
    """Nobody awards themselves a course; the registry assigns them."""
    client.post(reverse("signup"), signup_payload(reference_data["department"]))

    user = User.objects.get(email="g.wanjiru@northbridge.ac.ke")
    assert user.courses.count() == 0


@pytest.mark.django_db
def test_posted_course_ids_are_ignored(client, reference_data, course):
    payload = signup_payload(reference_data["department"], assigned_courses=str(course.pk))

    client.post(reverse("signup"), payload)

    user = User.objects.get(email="g.wanjiru@northbridge.ac.ke")
    assert user.courses.count() == 0
    course.refresh_from_db()
    assert course.lecturer != user


@pytest.mark.django_db
def test_duplicate_email_is_rejected_below_the_field(client, reference_data, staff_factory):
    staff_factory(role="LECTURER", email="g.wanjiru@northbridge.ac.ke")

    response = client.post(reverse("signup"), signup_payload(reference_data["department"]))

    assert response.status_code == 200
    assert response.context["form"].errors["email"]
    assert User.objects.filter(email="g.wanjiru@northbridge.ac.ke").count() == 1


@pytest.mark.django_db
def test_duplicate_staff_id_is_rejected(client, reference_data, staff_factory):
    staff_factory(role="LECTURER", staff_id="FAC-0021")

    response = client.post(reverse("signup"), signup_payload(reference_data["department"]))

    assert response.status_code == 200
    assert response.context["form"].errors["staff_id"]
    assert not User.objects.filter(email="g.wanjiru@northbridge.ac.ke").exists()


@pytest.mark.django_db
def test_mismatched_passwords_are_rejected(client, reference_data):
    payload = signup_payload(reference_data["department"], confirm_password="Something-Else-1")

    response = client.post(reverse("signup"), payload)

    assert response.context["form"].errors["confirm_password"] == [
        "The two passwords do not match."
    ]
    assert not User.objects.filter(email="g.wanjiru@northbridge.ac.ke").exists()


@pytest.mark.django_db
def test_a_weak_password_is_rejected_by_the_project_validators(client, reference_data):
    payload = signup_payload(reference_data["department"], password="1234", confirm_password="1234")

    response = client.post(reverse("signup"), payload)

    assert response.context["form"].errors["password"]
    assert not User.objects.filter(email="g.wanjiru@northbridge.ac.ke").exists()


@pytest.mark.django_db
def test_the_typed_password_is_never_echoed_back(client, reference_data):
    payload = signup_payload(reference_data["department"], confirm_password="Something-Else-1")

    response = client.post(reverse("signup"), payload)

    assert NEW_PASSWORD not in response.content.decode()


@pytest.mark.django_db
def test_email_is_lowercased_and_name_whitespace_collapsed(client, reference_data):
    payload = signup_payload(
        reference_data["department"],
        email="  G.Wanjiru@NorthBridge.AC.KE ",
        full_name="  Grace   Wanjiru  ",
    )

    client.post(reverse("signup"), payload)

    user = User.objects.get(staff_id="FAC-0021")
    assert user.email == "g.wanjiru@northbridge.ac.ke"
    assert user.full_name == "Grace Wanjiru"


@pytest.mark.django_db
def test_department_is_required(client, reference_data):
    payload = signup_payload(reference_data["department"], department="")

    response = client.post(reverse("signup"), payload)

    assert response.context["form"].errors["department"]


@pytest.mark.django_db
def test_an_empty_submission_focuses_the_first_invalid_field(client):
    response = client.post(reverse("signup"), {})

    form = response.context["form"]
    assert form.fields["full_name"].widget.attrs.get("autofocus") is True


@pytest.mark.django_db
def test_a_signed_in_user_is_redirected_away(client, admin_staff):
    client.login(email=admin_staff.email, password=PASSWORD)

    response = client.get(reverse("signup"))

    assert response.status_code == 302
    assert response.url == reverse("overview")


@pytest.mark.django_db
def test_the_password_is_never_written_to_the_log(client, reference_data, caplog):
    with caplog.at_level("INFO"):
        client.post(reverse("signup"), signup_payload(reference_data["department"]))

    text = caplog.text
    assert "SELF-REGISTERED" in text
    assert "Grace Wanjiru" in text
    assert NEW_PASSWORD not in text
