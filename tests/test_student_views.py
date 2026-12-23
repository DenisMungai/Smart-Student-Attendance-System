"""The three student screens, their permissions and their flows."""

from __future__ import annotations

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from PIL import Image

from apps.students.models import Student

ADMIN = "ADMIN"
COORDINATOR = "FACULTY_COORDINATOR"
TIMETABLE = "TIMETABLE_OFFICER"
LECTURER = "LECTURER"


@pytest.fixture
def signed_in(client, staff_factory):
    def _sign_in(role: str = ADMIN):
        user = staff_factory(role=role)
        client.force_login(user)
        return user

    return _sign_in


def registration_payload(reference_data, **overrides) -> dict[str, str]:
    payload = {
        "student_id": "STU2025001",
        "year_of_study": "2",
        "registration_number": "REG/2025/1045",
        "phone": "0712 345 678",
        "full_name": "John Mwangi Kamau",
        "email": "john.mwangi@students.ac.ke",
        "programme": str(reference_data["programme"].id),
        "department": str(reference_data["department"].id),
    }
    payload.update(overrides)
    return payload


# --- Permission matrix (design doc decision 6) ------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role,expected",
    [(ADMIN, 200), (COORDINATOR, 200), (LECTURER, 200), (TIMETABLE, 403)],
)
def test_who_may_open_the_directory(client, signed_in, role, expected):
    signed_in(role)
    assert client.get(reverse("students")).status_code == expected


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role,expected",
    [(ADMIN, 200), (COORDINATOR, 403), (LECTURER, 403), (TIMETABLE, 403)],
)
def test_who_may_open_the_registration_form(client, signed_in, role, expected):
    signed_in(role)
    assert client.get(reverse("student_register")).status_code == expected


@pytest.mark.django_db
@pytest.mark.parametrize(
    "role,expected",
    [(ADMIN, 200), (COORDINATOR, 200), (TIMETABLE, 403)],
)
def test_who_may_open_a_profile(client, signed_in, student, role, expected):
    signed_in(role)
    url = reverse("student_profile", args=[student.student_id])
    assert client.get(url).status_code == expected


@pytest.mark.django_db
@pytest.mark.parametrize("role", [COORDINATOR, LECTURER, TIMETABLE])
def test_only_an_administrator_may_edit_or_archive(client, signed_in, student, role):
    signed_in(role)
    assert client.get(reverse("student_edit", args=[student.student_id])).status_code == 403
    assert client.get(reverse("student_archive", args=[student.student_id])).status_code == 403
    assert client.post(reverse("student_archive", args=[student.student_id])).status_code == 403


@pytest.mark.django_db
def test_a_refusal_explains_itself(client, signed_in):
    signed_in(TIMETABLE)
    content = client.get(reverse("students")).content.decode()
    assert "You cannot open this screen" in content
    assert "Registry Administrator" in content


@pytest.mark.django_db
def test_signed_out_visitors_are_sent_to_the_login_screen(client, student):
    response = client.get(reverse("students"))
    assert response.status_code == 302
    assert reverse("login") in response.url


# --- Directory --------------------------------------------------------------


@pytest.mark.django_db
def test_the_directory_lists_active_students_with_their_standing(
    client, signed_in, student_factory
):
    signed_in(ADMIN)
    student_factory(full_name="Joyce Muthoni", student_id="STU-2023-0148")
    content = client.get(reverse("students")).content.decode()

    assert "Joyce Muthoni" in content
    assert "STU-2023-0148" in content
    assert "Not yet recorded" in content
    # Decision 9: a student with no elapsed sessions gets an em dash, never
    # an invented percentage.
    assert "—" in content
    assert "%" not in content.split("</table>")[0].split("<tbody>")[1]


@pytest.mark.django_db
def test_the_directory_counts_only_active_records(client, signed_in, student_factory):
    signed_in(ADMIN)
    student_factory()
    archived = student_factory()
    archived.status = Student.Status.ARCHIVED
    archived.save(update_fields=["status"])

    content = client.get(reverse("students")).content.decode()
    assert "1 active student record " in content


@pytest.mark.django_db
def test_import_csv_is_absent_and_export_is_offered(client, signed_in, student_factory):
    signed_in(ADMIN)
    student_factory()
    content = client.get(reverse("students")).content.decode()
    assert "Import CSV" not in content
    assert reverse("student_export") in content


@pytest.mark.django_db
def test_search_and_filters_narrow_the_table(client, signed_in, student_factory):
    signed_in(ADMIN)
    student_factory(full_name="Joyce Muthoni")
    student_factory(full_name="Owen Maina", year_of_study=4)

    content = client.get(reverse("students"), {"q": "Joyce"}).content.decode()
    assert "Joyce Muthoni" in content
    assert "Owen Maina" not in content

    content = client.get(reverse("students"), {"year": "4"}).content.decode()
    assert "Owen Maina" in content
    assert "Joyce Muthoni" not in content


@pytest.mark.django_db
def test_no_match_shows_the_empty_state_with_a_reset(client, signed_in, student_factory):
    signed_in(ADMIN)
    student_factory()
    content = client.get(reverse("students"), {"q": "nobody at all"}).content.decode()

    assert "No students match these filters" in content
    assert "Reset filters" in content


@pytest.mark.django_db
def test_a_lecturer_sees_only_students_enrolled_on_their_own_courses(
    client, signed_in, student_factory
):
    """Step 5 made the scope real; the empty state now explains enrolment."""
    signed_in(LECTURER)
    student_factory(full_name="Joyce Muthoni")
    content = client.get(reverse("students")).content.decode()

    assert "Joyce Muthoni" not in content
    assert "No students are linked to your courses yet" in content


@pytest.mark.django_db
def test_the_register_action_is_offered_only_to_those_who_may_use_it(
    client, signed_in, student_factory
):
    student_factory()

    signed_in(ADMIN)
    assert "+ Register student" in client.get(reverse("students")).content.decode()

    signed_in(COORDINATOR)
    assert "+ Register student" not in client.get(reverse("students")).content.decode()


@pytest.mark.django_db
def test_the_directory_paginates(client, signed_in, student_factory):
    signed_in(ADMIN)
    for _ in range(26):
        student_factory()

    content = client.get(reverse("students")).content.decode()
    assert "Showing 1&ndash;25 of 26 students" in content
    assert "Page 1 of 2" in content


@pytest.mark.django_db
def test_the_directory_table_associates_headers_with_cells(client, signed_in, student_factory):
    signed_in(ADMIN)
    student_factory()
    content = client.get(reverse("students")).content.decode()
    assert '<th scope="col">Student ID</th>' in content
    assert 'scope="row"' in content


# --- Export -----------------------------------------------------------------


@pytest.mark.django_db
def test_export_returns_the_filtered_queryset_as_csv(client, signed_in, student_factory):
    signed_in(ADMIN)
    student_factory(full_name="Joyce Muthoni")
    student_factory(full_name="Owen Maina")

    response = client.get(reverse("student_export"), {"q": "Joyce"})
    body = response.content.decode()

    assert response["Content-Type"] == "text/csv"
    assert "attachment" in response["Content-Disposition"]
    assert "Joyce Muthoni" in body
    assert "Owen Maina" not in body


@pytest.mark.django_db
def test_export_is_barred_from_a_role_that_cannot_read_the_directory(client, signed_in):
    signed_in(TIMETABLE)
    assert client.get(reverse("student_export")).status_code == 403


# --- Registration -----------------------------------------------------------


@pytest.mark.django_db
def test_the_form_shows_the_screenshot_field_set(client, signed_in, reference_data):
    signed_in(ADMIN)
    content = client.get(reverse("student_register")).content.decode()

    for label in [
        "Student ID",
        "Year of study",
        "Registration no.",
        "Telephone",
        "Full name",
        "Email address",
        "Programme",
        "Department",
        "Student photograph",
    ]:
        assert label in content
    assert "Upload photo" in content
    assert "JPG or PNG · maximum 5 MB" in content
    assert "Register student" in content


@pytest.mark.django_db
def test_registering_lands_on_the_profile_with_a_confirmation(client, signed_in, reference_data):
    signed_in(ADMIN)
    response = client.post(
        reverse("student_register"), registration_payload(reference_data), follow=True
    )

    student = Student.objects.get(student_id="STU2025001")
    assert response.redirect_chain[-1][0] == reverse("student_profile", args=["STU2025001"])
    assert "John Mwangi Kamau was registered as STU2025001." in response.content.decode()
    assert student.full_name == "John Mwangi Kamau"


@pytest.mark.django_db
def test_an_invalid_submission_shows_errors_below_the_fields_not_a_500(
    client, signed_in, reference_data
):
    signed_in(ADMIN)
    response = client.post(reverse("student_register"), {})

    assert response.status_code == 200
    content = response.content.decode()
    assert content.count('class="field__error"') >= 8
    assert "This record was not saved." in content
    assert Student.objects.count() == 0


@pytest.mark.django_db
def test_a_duplicate_student_id_is_reported_against_its_field(
    client, signed_in, reference_data, student_factory
):
    signed_in(ADMIN)
    existing = student_factory()
    response = client.post(
        reverse("student_register"),
        registration_payload(reference_data, student_id=existing.student_id),
    )
    assert response.status_code == 200
    assert "already registered" in response.content.decode()


@pytest.mark.django_db
def test_a_renamed_text_file_is_refused_without_a_500(client, signed_in, reference_data):
    signed_in(ADMIN)
    disguised = SimpleUploadedFile("payload.jpg", b"plain text", content_type="image/jpeg")
    response = client.post(
        reverse("student_register"),
        {**registration_payload(reference_data), "photograph": disguised},
    )

    assert response.status_code == 200
    assert "readable image" in response.content.decode()
    assert Student.objects.count() == 0


@pytest.mark.django_db
def test_an_uploaded_photograph_is_stored_re_encoded(client, signed_in, reference_data):
    signed_in(ADMIN)
    buffer = io.BytesIO()
    Image.new("RGB", (900, 600), (10, 60, 120)).save(buffer, format="JPEG")
    original = buffer.getvalue()

    client.post(
        reverse("student_register"),
        {
            **registration_payload(reference_data),
            "photograph": SimpleUploadedFile("photo.jpg", original, "image/jpeg"),
        },
    )

    student = Student.objects.get(student_id="STU2025001")
    student.photograph.open("rb")
    stored = student.photograph.read()
    student.photograph.close()

    assert stored != original
    assert Image.open(io.BytesIO(stored)).size == (512, 512)
    student.photograph.delete(save=False)


@pytest.mark.django_db
def test_editing_a_record_keeps_the_same_student(client, signed_in, reference_data, student):
    signed_in(ADMIN)
    response = client.post(
        reverse("student_edit", args=[student.student_id]),
        registration_payload(
            reference_data,
            student_id=student.student_id,
            registration_number=student.registration_number,
            full_name="Joyce W Muthoni",
        ),
        follow=True,
    )

    student.refresh_from_db()
    assert student.full_name == "Joyce W Muthoni"
    assert Student.objects.count() == 1
    assert "record was updated" in response.content.decode()


# --- Profile ----------------------------------------------------------------


@pytest.mark.django_db
def test_the_profile_shows_the_identity_block_and_detail_grid(client, signed_in, student):
    signed_in(ADMIN)
    content = client.get(reverse("student_profile", args=[student.student_id])).content.decode()

    assert "Joyce Muthoni" in content
    assert "STU-2023-0148 · active student record" in content
    assert "Active student" in content
    assert "Registration no." in content
    assert "Year of study" in content
    assert "Registered" in content
    assert content.count("<h1") == 1


@pytest.mark.django_db
def test_all_three_profile_tabs_are_routable(client, signed_in, student):
    signed_in(ADMIN)
    url = reverse("student_profile", args=[student.student_id])

    details = client.get(url).content.decode()
    assert "Current semester summary" in details

    attendance = client.get(url, {"tab": "attendance"}).content.decode()
    assert "Attendance record" in attendance
    # The step-6 placeholder is gone; the tab now renders the real record.
    assert "build-order step 6" not in attendance

    consent = client.get(url, {"tab": "consent"}).content.decode()
    # The step-9 placeholder is gone; the tab now renders the real panel.
    assert "build-order step 9" not in consent
    assert "No face template is stored for this student" in consent
    # Uploading a photograph is still not consent (AGENTS.md section 14).
    assert "not consent" in consent


@pytest.mark.django_db
def test_an_unknown_tab_falls_back_to_the_details_tab(client, signed_in, student):
    signed_in(ADMIN)
    url = reverse("student_profile", args=[student.student_id])
    assert "Current semester summary" in client.get(url, {"tab": "nope"}).content.decode()


@pytest.mark.django_db
def test_the_semester_summary_shows_an_empty_state_not_zeroed_meters(client, signed_in, student):
    signed_in(ADMIN)
    content = client.get(reverse("student_profile", args=[student.student_id])).content.decode()
    assert "No sessions recorded this semester" in content
    assert "meter__fill" not in content


@pytest.mark.django_db
def test_a_missing_student_is_a_404(client, signed_in):
    signed_in(ADMIN)
    assert client.get(reverse("student_profile", args=["STU-9999-9999"])).status_code == 404


# --- Archive ----------------------------------------------------------------


@pytest.mark.django_db
def test_archiving_asks_first_and_names_the_student(client, signed_in, student):
    signed_in(ADMIN)
    content = client.get(reverse("student_archive", args=[student.student_id])).content.decode()

    assert "Archive Joyce Muthoni?" in content
    assert "Nothing is deleted." in content
    assert "btn--danger" in content

    student.refresh_from_db()
    assert not student.is_archived


@pytest.mark.django_db
def test_archiving_keeps_the_row_and_drops_the_active_count(client, signed_in, student):
    signed_in(ADMIN)
    response = client.post(reverse("student_archive", args=[student.student_id]), follow=True)

    student.refresh_from_db()
    assert student.is_archived
    assert Student.objects.filter(pk=student.pk).exists()
    assert "was archived" in response.content.decode()
    assert "0 active student records" in client.get(reverse("students")).content.decode()


@pytest.mark.django_db
def test_an_archived_student_can_be_returned_to_the_directory(client, signed_in, student):
    signed_in(ADMIN)
    client.post(reverse("student_archive", args=[student.student_id]))
    client.post(reverse("student_restore", args=[student.student_id]))

    student.refresh_from_db()
    assert student.status == Student.Status.ACTIVE
