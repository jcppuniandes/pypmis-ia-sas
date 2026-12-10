"""Focused numeric persistence and exact dossier verification regressions."""

import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.modules.systems_completion.commissioning_schemas import CommissioningCriterionIn
from app.modules.systems_completion.commissioning_service import CommissioningMixin, frozen_criteria, measurements_pass
from app.modules.systems_completion.readiness import mapped_scope_is_complete
from app.modules.systems_completion.service import CompletionService
from app.modules.systems_completion.turnover_models import TurnoverDossier
from app.modules.systems_completion.turnover_service import TurnoverMixin


def test_decimal_criteria_are_json_serializable_and_do_not_round_the_acceptance_limit():
    criterion = CommissioningCriterionIn.model_validate(
        {
            "code": "PRESSURE",
            "label": "Pressure",
            "kind": "NUMERIC",
            "uom": "bar",
            "lower_limit": "1.00000001",
            "upper_limit": "10.00000009",
            "mandatory": True,
        }
    )
    snapshot = json.loads(json.dumps(frozen_criteria([criterion])))
    assert snapshot[0]["lower_limit"] == "1.00000001"
    assert snapshot[0]["upper_limit"] == "10.00000009"
    assert measurements_pass(snapshot, [{"code": "PRESSURE", "value": "1.00000001", "uom": "bar"}])
    assert not measurements_pass(snapshot, [{"code": "PRESSURE", "value": "1", "uom": "bar"}])


@pytest.mark.parametrize("completed", [{(1, "m"): 1}, {(1, "m"): 3}, {(1, "ea"): 2}, {}])
def test_partial_wrong_unit_or_excess_construction_does_not_complete_the_mapped_extent(completed):
    assert not mapped_scope_is_complete({1: {"quantity": 2, "uom": "m"}}, completed)


def test_all_mapped_extents_require_exact_independently_covered_construction():
    assert mapped_scope_is_complete({1: {"quantity": 2, "uom": "m"}}, {(1, "m"): 2})
    assert not mapped_scope_is_complete(
        {1: {"quantity": 2, "uom": "m"}, 2: {"quantity": 3, "uom": "ea"}}, {(1, "m"): 2}
    )


@pytest.mark.parametrize("kind", ["MC", "RFC", "RFSU", "TURNOVER"])
def test_certificate_type_catalog_blocks_disabled_explicit_milestones(kind):
    profile = SimpleNamespace(content_json={"certificate_types": ["OTHER"]})
    owner = SimpleNamespace(
        _error=CompletionService._error,
        _write=lambda *args, **kwargs: args[4](),
        _ready=lambda *args: (None, profile),
    )
    owner._certificate_type = lambda value, name: CompletionService._certificate_type(owner, value, name)
    payload = SimpleNamespace()
    with pytest.raises(HTTPException) as observed:
        if kind == "MC":
            CompletionService.issue_mc(owner, 20, payload, 0, "unique-command")
        elif kind == "TURNOVER":
            TurnoverMixin.accept_turnover(owner, 20, payload, 0, "unique-command")
        else:
            CommissioningMixin.issue_commission_certificate(owner, 20, kind, payload, 0, "unique-command")
    assert observed.value.status_code == 422
    assert observed.value.detail["code"] == "COMPLETION_CERTIFICATE_TYPE_NOT_CONFIGURED"


@pytest.mark.parametrize("latest_id", [None, 99])
def test_submitted_dossier_cannot_borrow_latest_complete_dossier_readiness(latest_id):
    row = SimpleNamespace(
        id=5, package_id=7, system_id=1, subsystem_id=None, created_by=2, submitted_by=2, status="SUBMITTED", version=2
    )
    calls = []
    owner = SimpleNamespace(
        _error=CompletionService._error,
        actor_id=3,
        _write=lambda *args: args[4](),
        _ready=lambda *args: (None, SimpleNamespace()),
        _get=lambda *args, **kwargs: row,
        _version=lambda *args: None,
        _sod=lambda *args: None,
        _scoped=lambda *args: select(TurnoverDossier),
        db=SimpleNamespace(scalar=lambda *args: SimpleNamespace(id=latest_id) if latest_id else None),
        evaluate_readiness=lambda *args: calls.append(args),
    )
    with pytest.raises(HTTPException) as error:
        TurnoverMixin.dossier_action(
            owner, 30, row.id, SimpleNamespace(action="verify", reason="Regression test"), 2, "unique-key"
        )
    assert error.value.status_code == 409
    assert error.value.detail["code"] == "TURNOVER_ONLY_LATEST_DOSSIER_CAN_BE_VERIFIED"
    assert not calls and row.status == "SUBMITTED"
