"""Pure foundation contracts, not PostgreSQL or browser release evidence."""

from copy import deepcopy

import pytest
from pydantic import ValidationError

from app.modules.systems_completion.commissioning_schemas import CommissioningCriterionIn, CommissioningMeasurementIn
from app.modules.systems_completion.commissioning_service import measurements_pass
from app.modules.systems_completion.migration_schema import MODELS
from app.modules.systems_completion.permissions import ACTIONS, ROLE_ACTIONS
from app.modules.systems_completion.policy import DEFAULT_PROFILE, SOD_KEYS, SystemsCompletionProfile
from app.modules.systems_completion.schemas import ReasonIn, SourcePinIn


def test_default_profile_is_valid_without_mutating_the_existing_configuration():
    body = deepcopy(DEFAULT_PROFILE)
    assert SystemsCompletionProfile.model_validate(body).model_dump() == body
    assert body == DEFAULT_PROFILE


@pytest.mark.parametrize("key", sorted(DEFAULT_PROFILE["readiness_policies"]))
def test_mandatory_authority_or_readiness_cannot_be_waived(key):
    body = deepcopy(DEFAULT_PROFILE)
    body["readiness_policies"][key] = False
    with pytest.raises(ValidationError):
        SystemsCompletionProfile.model_validate(body)


@pytest.mark.parametrize("key", sorted(SOD_KEYS))
def test_mandatory_independent_roles_cannot_be_collapsed(key):
    body = deepcopy(DEFAULT_PROFILE)
    body["separation_of_duties"][key] = False
    with pytest.raises(ValidationError):
        SystemsCompletionProfile.model_validate(body)


def test_configured_abc_punch_methodology_is_not_hardcoded_to_default_names():
    body = deepcopy(DEFAULT_PROFILE)
    body["punch_categories"] = {
        "A": {"blocking": True, "allow_open_turnover": False},
        "B": {"blocking": False, "allow_open_turnover": False},
        "C": {"blocking": False, "allow_open_turnover": True},
    }
    assert set(SystemsCompletionProfile.model_validate(body).punch_categories) == {"A", "B", "C"}
    body["punch_categories"]["A"]["allow_open_turnover"] = True
    with pytest.raises(ValidationError):
        SystemsCompletionProfile.model_validate(body)


def test_turnover_minimum_documents_must_belong_to_the_published_catalog():
    body = deepcopy(DEFAULT_PROFILE)
    body["required_turnover_document_types"] = ["INVENTED_DOCUMENT_AUTHORITY"]
    with pytest.raises(ValidationError):
        SystemsCompletionProfile.model_validate(body)


def test_completion_permissions_never_assign_native_domain_authority():
    assert all(set(actions) <= set(ACTIONS) for actions in ROLE_ACTIONS.values())
    assert not {
        "progress.capture",
        "awp.release",
        "cost.actual.record",
        "contracts.change.approve",
        "cmms.asset.activate",
    } & set(ACTIONS)


@pytest.mark.parametrize(
    "field",
    [
        "actual_cost",
        "progress_percentage",
        "awp_release",
        "p6_actual_date",
        "create_cmms_asset",
        "contract_certificate",
        "maintenance_plan",
    ],
)
def test_request_contracts_cannot_smuggle_other_authorities(field):
    with pytest.raises(ValidationError):
        ReasonIn(reason="Attempt to cross a domain boundary", **{field: True})


def test_source_identity_requires_exact_version_and_hash():
    with pytest.raises(ValidationError):
        SourcePinIn(source_type="QUALITY_ACCEPTANCE", source_id=7, source_version=1, source_hash="missing")


def criterion():
    return {
        "code": "PRESSURE",
        "label": "Pressure band",
        "kind": "NUMERIC",
        "mandatory": True,
        "uom": "bar",
        "lower_limit": "4",
        "upper_limit": "6",
        "expected": None,
    }


@pytest.mark.parametrize(
    "measurement,expected",
    [
        ({"code": "PRESSURE", "value": "5", "uom": "bar"}, True),
        ({"code": "PRESSURE", "value": "4", "uom": "bar"}, True),
        ({"code": "PRESSURE", "value": "6", "uom": "bar"}, True),
        ({"code": "PRESSURE", "value": "3.9", "uom": "bar"}, False),
        ({"code": "PRESSURE", "value": "6.1", "uom": "bar"}, False),
        ({"code": "PRESSURE", "value": "5", "uom": "psi"}, False),
        ({"code": "PRESSURE", "text": "PASS", "uom": "bar"}, False),
    ],
)
def test_numeric_acceptance_cannot_be_replaced_by_a_generic_pass(measurement, expected):
    assert measurements_pass([criterion()], [measurement]) is expected


def test_missing_mandatory_criterion_does_not_pass():
    assert not measurements_pass([criterion()], [])


def test_invalid_numeric_or_qualitative_criteria_and_observations_are_rejected():
    with pytest.raises(ValidationError):
        CommissioningCriterionIn(**(criterion() | {"lower_limit": "7"}))
    with pytest.raises(ValidationError):
        CommissioningMeasurementIn(code="PRESSURE", value="NaN", uom="bar")
    with pytest.raises(ValidationError):
        CommissioningMeasurementIn(code="PRESSURE", value="5", text="PASS", uom="bar")


def test_34_tables_use_canonical_project_and_tenant_identity():
    assert len(MODELS) == len({row.__tablename__ for row in MODELS}) == 34
    for model in MODELS:
        assert {"id", "tenant_id", "project_workspace_id", "created_by", "created_at", "version"} <= set(
            model.__table__.columns.keys()
        )
    by_name = {row.__name__: row for row in MODELS}
    assert (
        next(iter(by_name["ReadyForCommissioningCertificate"].__table__.c.package_id.foreign_keys)).target_fullname
        == "precommissioning_packages.id"
    )
    assert (
        next(iter(by_name["ReadyForStartUpCertificate"].__table__.c.package_id.foreign_keys)).target_fullname
        == "commissioning_packages.id"
    )
    assert (
        next(iter(by_name["TurnoverAcceptance"].__table__.c.package_id.foreign_keys)).target_fullname
        == "turnover_packages.id"
    )
