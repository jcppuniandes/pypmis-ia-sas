"""A request-local validation memo never transfers authority or leaks freshness."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.time import utc_now
from app.modules.systems_completion.commissioning_models import (
    CommissioningExecution,
    FunctionalTestExecution,
    PreCommissioningExecution,
)
from app.modules.systems_completion.models import CompletionCheckSheetExecution, CompletionSystem
from app.modules.systems_completion.schemas import ReasonIn
from app.modules.systems_completion.service import CompletionService
from app.modules.systems_completion.sources import CompletionSourceMixin, terminal_successor_states
from app.modules.systems_completion.turnover_models import TurnoverDossier


class MemoOwner(CompletionSourceMixin):
    _error = staticmethod(CompletionService._error)

    def __init__(self):
        self.tenant_id, self.actor_id = 2, 3
        self.transaction = object()
        self.db = SimpleNamespace(get_transaction=lambda: self.transaction, refresh=lambda *args, **kwargs: None)
        self.calls, self.scope_checks, self.denied = [], [], False
        self.state = "CURRENT"
        self.raise_once = False

    def _read_project(self, workspace):
        self.scope_checks.append(workspace)
        if self.denied:
            self._error(403, "SCOPE_DENIED")

    def _source_lookup(self, workspace, kind, identity, at):
        self.calls.append((self.tenant_id, self.actor_id, workspace, kind, identity, at))
        if self.raise_once:
            self.raise_once = False
            self._error(409, "STALE_SOURCE")
        return {"source_state": self.state, "facts": {"marker": "original"}, "id": identity}


def test_only_identical_successful_observations_are_memoized_and_returns_are_deep_copies():
    owner = MemoOwner()
    first = owner.source_lookup(20, "MC", 5)
    first["facts"]["marker"] = "tampered"
    second = owner.source_lookup(20, "MC", 5)
    assert second["facts"]["marker"] == "original"
    second["facts"]["marker"] = "changed again"
    assert owner.source_lookup(20, "MC", 5)["facts"]["marker"] == "original"
    assert len(owner.calls) == 1 and owner.scope_checks == [20, 20, 20]


def test_role_and_workspace_are_checked_before_a_cache_hit():
    owner = MemoOwner()
    owner.source_lookup(20, "MC", 5)
    owner.denied = True
    with pytest.raises(HTTPException) as observed:
        owner.source_lookup(20, "MC", 5)
    assert observed.value.status_code == 403 and len(owner.calls) == 1


def test_a_new_transaction_actor_tenant_workspace_type_identity_or_exact_instant_does_not_reuse_proof():
    owner = MemoOwner()
    at = utc_now() - timedelta(seconds=3)
    owner.source_lookup(20, "MC", 5, at)
    owner.source_lookup(20, "MC", 5, at)
    owner.source_lookup(20, "MC", 5, at + timedelta(microseconds=1))
    owner.source_lookup(21, "MC", 5, at)
    owner.source_lookup(20, "RFC", 5, at)
    owner.source_lookup(20, "MC", 6, at)
    owner.actor_id = 4
    owner.source_lookup(20, "MC", 5, at)
    owner.tenant_id = 5
    owner.source_lookup(20, "MC", 5, at)
    owner.transaction = object()
    owner.source_lookup(20, "MC", 5, at)
    assert len(owner.calls) == 8
    other = MemoOwner()
    other.source_lookup(20, "MC", 5, at)
    assert len(other.calls) == 1


def test_failed_or_stale_resolutions_are_never_reused_as_success():
    owner = MemoOwner()
    at = utc_now() - timedelta(seconds=1)
    owner.raise_once = True
    with pytest.raises(HTTPException):
        owner.source_lookup(20, "MC", 5, at)
    owner.source_lookup(20, "MC", 5, at)
    assert len(owner.calls) == 2
    owner.state = "STALE"
    owner.source_lookup(20, "MC", 6, at)
    owner.source_lookup(20, "MC", 6, at)
    assert len(owner.calls) == 4


@pytest.mark.parametrize("fails", [False, True])
def test_every_command_clears_prior_and_result_memos_even_on_failure(fails):
    owner = MemoOwner()
    owner._project = lambda _ws: SimpleNamespace(id=20)
    owner._redact = lambda _ws, value: value
    owner._command = lambda _name, _key, _body, callback: callback()
    at = utc_now() - timedelta(seconds=1)
    owner.source_lookup(20, "MC", 5, at)

    def apply():
        owner.source_lookup(20, "MC", 5, at)
        if fails:
            owner._error(409, "COMMAND_FAILURE")
        return {"ok": True}

    payload = ReasonIn(reason="Request local memo regression")
    if fails:
        with pytest.raises(HTTPException):
            CompletionService._write(owner, "unit", 20, payload, "unit-key", apply)
    else:
        assert CompletionService._write(owner, "unit", 20, payload, "unit-key", apply) == {"ok": True}
    assert owner._completion_source_memo == {} and owner._completion_source_now is None
    owner.source_lookup(20, "MC", 5, at)
    assert len(owner.calls) == 3


def test_request_memo_is_bounded():
    owner = MemoOwner()
    at = utc_now() - timedelta(seconds=1)
    for identity in range(1, 133):
        owner.source_lookup(20, "MC", identity, at)
    assert len(owner._completion_source_memo) == 128
    owner.source_lookup(20, "MC", 1, at)
    assert len(owner.calls) == 133


@pytest.mark.parametrize(
    "model,status",
    [
        (PreCommissioningExecution, "FAILED"),
        (CommissioningExecution, "CONDITIONAL"),
        (FunctionalTestExecution, "FAILED"),
        (CompletionCheckSheetExecution, "REJECTED"),
        (TurnoverDossier, "VERIFIED"),
        (TurnoverDossier, "REJECTED"),
    ],
)
def test_terminal_failed_successor_invalidates_previously_passed_source(model, status):
    assert status in terminal_successor_states(model)
    assert not {"DRAFT", "SUBMITTED", "READY", "IN_PROGRESS"} & terminal_successor_states(model)
    assert "FAILED" not in terminal_successor_states(CompletionSystem)
