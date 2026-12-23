"""`SystemPolicyForm`: the three warning boxes, and whose rule decides.

The point of these is that the form owns the *shape* and the model owns the
*rule*. The form takes three integers and reassembles the stored JSON ladder;
the descending-order rule is `validate_warning_stages`, stated once, in
`apps/policy/models.py`, and only re-raised here.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.policy.forms import STAGE_FIELDS, SystemPolicyForm
from apps.policy.models import SystemPolicy

pytestmark = pytest.mark.django_db


def payload(**overrides) -> dict[str, object]:
    data = {
        "at_risk_threshold": 75,
        "late_after_minutes": 10,
        "warning_stage_first": 75,
        "warning_stage_second": 65,
        "warning_stage_final": 50,
        "institution_name": "Northbridge University",
        "registry_label": "University Registry",
    }
    data.update(overrides)
    return data


def bound(**overrides) -> SystemPolicyForm:
    return SystemPolicyForm(payload(**overrides), instance=SystemPolicy.load())


def test_the_three_boxes_open_at_the_stored_thresholds():
    policy = SystemPolicy.load()
    policy.warning_stages = [
        {"stage": "FIRST", "threshold": 80},
        {"stage": "SECOND", "threshold": 60},
        {"stage": "FINAL", "threshold": 40},
    ]
    policy.save()

    form = SystemPolicyForm(instance=SystemPolicy.load())

    assert form.fields["warning_stage_first"].initial == 80
    assert form.fields["warning_stage_second"].initial == 60
    assert form.fields["warning_stage_final"].initial == 40


def test_three_integers_are_reassembled_into_the_stored_json_shape():
    form = bound(warning_stage_first=80, warning_stage_second=60, warning_stage_final=40)

    assert form.is_valid(), form.errors
    policy = form.save()

    assert policy.warning_stages == [
        {"stage": "FIRST", "threshold": 80},
        {"stage": "SECOND", "threshold": 60},
        {"stage": "FINAL", "threshold": 40},
    ]


def test_there_is_no_raw_json_control():
    """A JSON textarea is not a control a registrar can use."""
    form = SystemPolicyForm(instance=SystemPolicy.load())

    assert "warning_stages" not in form.fields
    assert set(STAGE_FIELDS.values()) <= set(form.fields)


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"warning_stage_second": 80}, "warning_stage_second"),
        ({"warning_stage_final": 70}, "warning_stage_final"),
        ({"warning_stage_second": 65, "warning_stage_final": 65}, "warning_stage_final"),
    ],
)
def test_a_stage_that_does_not_descend_is_refused_against_its_own_box(overrides, field):
    form = bound(**overrides)

    assert not form.is_valid()
    assert field in form.errors
    assert "lower than the stage before it" in form.errors[field][0]


def test_the_models_own_message_is_what_the_field_reports():
    """The rule is not restated here; the model's sentence is re-raised."""
    form = bound(warning_stage_second=80)
    form.is_valid()

    assert form.errors["warning_stage_second"] == [
        "SECOND threshold must be lower than the stage before it."
    ]


def test_nothing_is_saved_when_the_ladder_is_refused():
    form = bound(at_risk_threshold=85, warning_stage_second=80)

    assert not form.is_valid()
    assert SystemPolicy.load().at_risk_threshold == 75


@pytest.mark.parametrize(
    "overrides,field",
    [
        ({"at_risk_threshold": 101}, "at_risk_threshold"),
        ({"at_risk_threshold": -1}, "at_risk_threshold"),
        ({"late_after_minutes": 121}, "late_after_minutes"),
        ({"warning_stage_first": 101}, "warning_stage_first"),
        ({"warning_stage_final": ""}, "warning_stage_final"),
    ],
)
def test_an_out_of_range_value_is_refused_against_its_field(overrides, field):
    form = bound(**overrides)

    assert not form.is_valid()
    assert field in form.errors


def test_an_empty_stage_box_does_not_mask_itself_with_a_ladder_error():
    form = bound(warning_stage_second="")

    assert not form.is_valid()
    assert list(form.errors) == ["warning_stage_second"]


def test_the_form_cannot_create_a_second_policy_row():
    """The model refuses it; the form must not work around the refusal."""
    SystemPolicy.load()
    form = SystemPolicyForm(payload())

    assert form.is_valid(), form.errors
    with pytest.raises(ValidationError):
        form.save()
    assert SystemPolicy.objects.count() == 1


def test_changed_labels_name_only_what_moved():
    form = bound(at_risk_threshold=85, institution_name="Eastvale University")

    assert form.is_valid(), form.errors
    assert form.changed_labels() == ["At-risk threshold", "Institution name"]


def test_an_unchanged_submission_reports_nothing_changed():
    form = bound()

    assert form.is_valid(), form.errors
    assert form.changed_labels() == []


def test_every_numeric_widget_states_the_models_own_limits():
    form = SystemPolicyForm(instance=SystemPolicy.load())

    assert form.fields["at_risk_threshold"].widget.attrs["max"] == 100
    assert form.fields["late_after_minutes"].widget.attrs["max"] == 120
    for name in STAGE_FIELDS.values():
        assert form.fields[name].widget.attrs["max"] == 100
        assert form.fields[name].widget.attrs["min"] == 0


def test_every_numeric_field_states_its_unit():
    form = SystemPolicyForm(instance=SystemPolicy.load())

    assert "percent" in form.fields["at_risk_threshold"].help_text
    assert "minutes" in form.fields["late_after_minutes"].help_text
    for name in STAGE_FIELDS.values():
        assert "percent" in form.fields[name].help_text
