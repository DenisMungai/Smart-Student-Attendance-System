"""The policy singleton and its warning-stage validation.

AGENTS.md section 10.4 forbids a hard-coded 75 anywhere in attendance logic.
These tests pin the row that replaces it: there is exactly one, it always
exists, and it cannot hold a stage ladder that step 7 could not interpret.
"""

from __future__ import annotations

import pytest
from django.core.exceptions import ValidationError

from apps.policy.models import SystemPolicy, validate_warning_stages


class TestSingleton:
    def test_load_creates_the_row_on_a_fresh_database(self, db):
        assert SystemPolicy.objects.count() == 0
        policy = SystemPolicy.load()
        assert policy.pk == SystemPolicy.SINGLETON_PK
        assert SystemPolicy.objects.count() == 1

    def test_load_returns_the_same_row_every_time(self, db):
        first = SystemPolicy.load()
        first.at_risk_threshold = 80
        first.save()

        second = SystemPolicy.load()
        assert second.pk == first.pk
        assert second.at_risk_threshold == 80

    def test_a_second_row_is_refused(self, db):
        SystemPolicy.load()
        with pytest.raises(ValidationError):
            SystemPolicy.objects.create(institution_name="Elsewhere University")
        assert SystemPolicy.objects.count() == 1

    def test_the_refusal_leaves_the_existing_policy_untouched(self, db):
        policy = SystemPolicy.load()
        policy.institution_name = "Northbridge University"
        policy.save()

        with pytest.raises(ValidationError):
            SystemPolicy.objects.create(institution_name="Elsewhere University")

        assert SystemPolicy.load().institution_name == "Northbridge University"

    def test_editing_the_loaded_row_still_works(self, db):
        policy = SystemPolicy.load()
        policy.institution_name = "Renamed University"
        policy.save()
        assert SystemPolicy.load().institution_name == "Renamed University"

    def test_delete_is_refused(self, db):
        policy = SystemPolicy.load()
        with pytest.raises(ValidationError):
            policy.delete()
        assert SystemPolicy.objects.count() == 1


class TestDefaults:
    def test_defaults_match_the_design_doc(self, db):
        policy = SystemPolicy.load()
        assert policy.at_risk_threshold == 75
        assert policy.late_after_minutes == 10
        assert policy.institution_name == "Northbridge University"
        assert policy.registry_label == "University Registry"

    def test_default_warning_stages_descend(self, db):
        stages = SystemPolicy.load().warning_stages
        assert [stage["stage"] for stage in stages] == ["FIRST", "SECOND", "FINAL"]
        assert [stage["threshold"] for stage in stages] == [75, 65, 50]

    def test_two_rows_do_not_share_one_mutable_default(self, db):
        policy = SystemPolicy.load()
        policy.warning_stages[0]["threshold"] = 90
        assert SystemPolicy().warning_stages[0]["threshold"] == 75

    def test_there_is_no_time_format_field(self, db):
        """Design doc decision 3: 24-hour time is not user-editable."""
        field_names = {field.name for field in SystemPolicy._meta.get_fields()}
        assert "time_format" not in field_names


class TestWarningStageValidation:
    def test_the_default_ladder_is_valid(self):
        validate_warning_stages(
            [
                {"stage": "FIRST", "threshold": 75},
                {"stage": "SECOND", "threshold": 65},
                {"stage": "FINAL", "threshold": 50},
            ]
        )

    @pytest.mark.parametrize(
        ("stages", "reason"),
        [
            ("not a list", "not a list"),
            ([{"stage": "FIRST", "threshold": 75}], "too few stages"),
            (
                [
                    {"stage": "FIRST", "threshold": 75},
                    {"stage": "SECOND", "threshold": 65},
                    {"stage": "FINAL", "threshold": 50},
                    {"stage": "EXTRA", "threshold": 40},
                ],
                "too many stages",
            ),
            (
                [
                    {"stage": "FIRST", "threshold": 75},
                    {"stage": "THIRD", "threshold": 65},
                    {"stage": "FINAL", "threshold": 50},
                ],
                "wrong stage name",
            ),
            (
                [
                    {"stage": "FIRST", "threshold": 50},
                    {"stage": "SECOND", "threshold": 65},
                    {"stage": "FINAL", "threshold": 75},
                ],
                "ascending thresholds",
            ),
            (
                [
                    {"stage": "FIRST", "threshold": 65},
                    {"stage": "SECOND", "threshold": 65},
                    {"stage": "FINAL", "threshold": 50},
                ],
                "equal thresholds",
            ),
            (
                [
                    {"stage": "FIRST", "threshold": 140},
                    {"stage": "SECOND", "threshold": 65},
                    {"stage": "FINAL", "threshold": 50},
                ],
                "threshold above 100",
            ),
            (
                [
                    {"stage": "FIRST", "threshold": "75"},
                    {"stage": "SECOND", "threshold": 65},
                    {"stage": "FINAL", "threshold": 50},
                ],
                "threshold not a number",
            ),
            (["FIRST", "SECOND", "FINAL"], "entries are not objects"),
        ],
    )
    def test_invalid_ladders_are_refused(self, stages, reason):
        with pytest.raises(ValidationError):
            validate_warning_stages(stages)

    def test_save_refuses_an_invalid_ladder(self, db):
        policy = SystemPolicy.load()
        policy.warning_stages = [{"stage": "FIRST", "threshold": 10}]
        with pytest.raises(ValidationError):
            policy.save()
