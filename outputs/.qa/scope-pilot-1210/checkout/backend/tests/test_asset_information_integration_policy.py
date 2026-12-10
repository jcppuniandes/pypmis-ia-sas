"""Auxiliary O4A integration-contract unit tests; no PostgreSQL or governance proof.

These exercise real service branches with recording in-memory collaborators.
They do not open an engine/session, authorize actors, or replace the PG release gate.
"""

from copy import deepcopy
from datetime import datetime
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import select

from app.domain.models import AdminConfiguration
from app.modules.asset_information.base import BaseAssetService
from app.modules.asset_information.core_service import CoreServiceMixin
from app.modules.asset_information.models import AssetAttributeValue, AssetClass, AssetClassAttributeDefinition
from app.modules.asset_information.operations_service import OperationsMixin
from app.modules.asset_information.schemas import AttributeDefinitionIn, TechnicalDataIn
from app.modules.asset_information.service import AssetInformationService
from app.modules.asset_information.sources import AssetSourcesMixin
from app.modules.engineering_foundation.integration_models import EngineeringMapping
from app.modules.scope_foundation.models import PlanItemScopeLink
from app.modules.systems_completion.facade import SystemsCompletionService
from app.modules.systems_completion.readiness import CompletionReadinessMixin


@pytest.mark.parametrize("status", ["current", "approved", "issued", "superseded", "void", "draft", "unknown"])
def test_asset_document_requires_current_canonical_cde_state_after_native_checks(monkeypatch, status):
    calls = []
    resolved = {"document_id": 19, "attachment_id": 23, "sha256": "a" * 64}

    def canonical(self, workspace, pin, as_of=None):
        calls.append((workspace, pin, as_of))
        return resolved

    monkeypatch.setattr(SystemsCompletionService, "_document", canonical)
    owner = object.__new__(BaseAssetService)
    owner.tenant_id = 3
    statements = []

    def scalar(statement):
        statements.append(str(statement.compile(compile_kwargs={"literal_binds": True})))
        return SimpleNamespace(status=status)

    owner.db = SimpleNamespace(scalar=scalar)
    owner._error = reject
    pin = {"document_id": 19, "attachment_id": 23}
    if status in {"current", "approved", "issued"}:
        assert owner._document(88, pin, NOW) is resolved
    else:
        with pytest.raises(HTTPException, match="ASSET_CDE_DOCUMENT_NOT_CURRENT") as caught:
            owner._document(88, pin, NOW)
        assert caught.value.status_code == 409
    assert calls == [(88, pin, NOW)]
    assert "documents.tenant_id = 3" in statements[0] and "documents.id = 19" in statements[0]


@pytest.mark.parametrize("stage", ["COMPLETION", "RFC", "RFSU", "TURNOVER", "DOSSIER", "AS_BUILT"])
def test_native_certificate_readiness_protocol_is_not_interpreted_as_an_asset_id(monkeypatch, stage):
    calls = []

    def native(self, workspace, requested_stage, target, as_of=None):
        calls.append((workspace, requested_stage, target, as_of))
        return {"state": "READY", "basis_hash": "native-governed-basis"}

    monkeypatch.setattr(CompletionReadinessMixin, "evaluate_readiness", native)
    target = {"system_id": 1, "subsystem_id": 2, "package_id": 3}
    # Unit dispatch proof only; PostgreSQL separately verifies the real native basis.
    owner = object()
    result = OperationsMixin.evaluate_readiness(owner, 88, stage, target)
    assert result["basis_hash"] == "native-governed-basis"
    assert calls == [(88, stage, target, None)]


@pytest.mark.parametrize(
    "method",
    ["_capture_check", "_dossier_evidence", "_punch_checks", "_completion_evidence", "commissioning_stage_evidence"],
)
def test_asset_source_owner_has_the_complete_native_certificate_read_protocol(method):
    assert callable(getattr(AssetInformationService, method, None))


NOW = datetime(2026, 11, 23, 10)
HASH = "a" * 64
REASON = "Auxiliary pure contract regression"


def reject(status, detail):
    raise HTTPException(status, detail)


def compiled(statement):
    return str(statement.compile(compile_kwargs={"literal_binds": True}))


@pytest.mark.parametrize(
    "policy,existing_workspace,rejected",
    [
        ("ALLOW", 7, False),
        ("ALLOW", 8, False),
        ("WORKSPACE", 7, True),
        ("WORKSPACE", 8, False),
        ("TENANT", 7, True),
        ("TENANT", 8, True),
    ],
)
def test_serial_uniqueness_honors_allow_workspace_and_tenant_contract(policy, existing_workspace, rejected):
    owner = CoreServiceMixin()
    owner.tenant_id, owner._error = 1, reject
    queries = []
    existing = SimpleNamespace(asset_code="OTHER", serial_number="SERIAL-1")

    def scoped_rows(statement):
        query = compiled(statement)
        queries.append(query)
        if "asset_equipment.project_workspace_id = 7" in query and existing_workspace != 7:
            return []
        return [existing]

    owner.db = SimpleNamespace(scalars=scoped_rows)
    candidate = SimpleNamespace(asset_code="NEW", serial_number="serial-1")
    profile = {"code_policy": {"uniqueness_scope": "WORKSPACE", "serial_uniqueness": policy}}
    if rejected:
        with pytest.raises(HTTPException, match="ASSET_SERIAL_ALREADY_ACTIVE"):
            owner._core_uniqueness(7, candidate, profile)
    else:
        owner._core_uniqueness(7, candidate, profile)
    assert len(queries) == (1 if policy == "ALLOW" else 2)
    assert all("asset_equipment.tenant_id = 1" in query for query in queries)
    if policy == "WORKSPACE":
        assert "asset_equipment.project_workspace_id = 7" in queries[1]
    elif policy == "TENANT":
        assert "asset_equipment.project_workspace_id =" not in queries[1]


class RecordingSession:
    """Only local object capture; deliberately no database connection methods."""

    def __init__(self):
        self.added = []
        self.flush_count = 0

    def add(self, row):
        if row not in self.added:
            row.id = row.id or 100 + len(self.added)
            self.added.append(row)

    def flush(self):
        self.flush_count += 1


class PureCommandHarness(CoreServiceMixin):
    _new_global = BaseAssetService._new_global
    _new = BaseAssetService._new
    _out = staticmethod(BaseAssetService._out)
    _error = staticmethod(reject)

    def __init__(self):
        self.tenant_id, self.actor_id = 1, 2
        self.db = RecordingSession()
        self.profile = AdminConfiguration(
            id=19,
            tenant_id=1,
            kind="asset_information_profile",
            status="published",
            content_json={"scope": {"type": "tenant", "workspace_id": None}},
            content_hash=HASH,
        )
        self.asset_class = AssetClass(id=3, tenant_id=1, status="DRAFT", version=4, configuration_id=19)
        self.recorded = []
        self.conflict_values = None

    def _permission(self, *_args):
        pass

    def _version(self, actual, expected):
        assert actual == expected

    def _global_get(self, model, identity, *, lock=False):
        assert model is AssetClass and identity == 3 and lock
        return self.asset_class

    def _asset_pinned_profile(self, _row):
        # This real contract returns content, not the AdminConfiguration object.
        return deepcopy(self.profile.content_json)

    def _asset_configuration(self, identity):
        assert identity == self.profile.id
        return self.profile

    def _ready(self, workspace, _action):
        assert workspace == 7
        return SimpleNamespace(id=workspace), self.profile

    def _global_write(self, _operation, _payload, _key, apply, *_args, **_kwargs):
        return apply()

    def _write(self, _operation, workspace, _payload, _key, apply, *_args, **_kwargs):
        assert workspace == 7
        return apply()

    def _record(self, row, event, _reason, *, changed=False):
        if changed:
            row.version += 1
        self.recorded.append((row, event))
        return {"id": row.id, "version": row.version}

    def _core_detect_conflicts(self, workspace, candidate_id, _data_id, values, profile, _reason):
        assert workspace == 7 and candidate_id == 5 and profile is self.profile
        self.conflict_values = deepcopy(values)
        return []


def test_define_attribute_uses_admin_configuration_row_not_pinned_content_dict():
    owner = PureCommandHarness()
    payload = AttributeDefinitionIn(attribute_code="TAG_LABEL", title="Tag label", data_type="TEXT", reason=REASON)
    result = owner.core_define_attribute(3, payload, 4, "pure-attribute-definition")
    definition = next(row for row in owner.db.added if isinstance(row, AssetClassAttributeDefinition))
    assert definition.configuration_id == owner.profile.id
    assert definition.configuration_hash == owner.profile.content_hash
    assert definition.asset_class_id == owner.asset_class.id
    assert definition.attribute_code == "TAG_LABEL"
    assert result["class_version"] == 5
    assert [event for _row, event in owner.recorded] == ["CLASS_ATTRIBUTE_DEFINED", "CLASS_DEFINITION_CHANGED"]


def test_document_attribute_persists_resolved_revision_pin_in_value_and_conflict_payload():
    owner = PureCommandHarness()
    owner._core_candidate = lambda *_args, **_kwargs: SimpleNamespace(id=5, asset_class_id=3)
    owner._core_definitions = lambda _identity: [
        AssetClassAttributeDefinition(id=4, attribute_code="MANUAL", data_type="DOCUMENT_REFERENCE")
    ]
    resolved = {
        "source_system": "PYPMIS_CDE",
        "document_id": 21,
        "attachment_id": 22,
        "document_version": 6,
        "attachment_version": 3,
        "binding_id": 9,
        "sha256": HASH,
        "revision": "C",
    }
    requests = []

    def docs(workspace, pins):
        assert workspace == 7
        values = [pin.model_dump() if hasattr(pin, "model_dump") else pin for pin in pins]
        requests.append(deepcopy(values))
        return [deepcopy(resolved) if value["document_id"] == 21 else dict(value, sha256="b" * 64) for value in values]

    owner._docs = docs
    payload = TechnicalDataIn(
        candidate_id=5,
        data_code="TECH-1",
        attributes=[{"attribute_code": "MANUAL", "value": {"document_id": 21, "attachment_id": 22}}],
        document_references=[{"document_id": 31, "attachment_id": 32}],
        reason=REASON,
    )
    owner.core_propose_technical(7, payload, "pure-document-attribute", 0)
    value = next(row for row in owner.db.added if isinstance(row, AssetAttributeValue))
    assert value.value_json == {"value": resolved}
    assert owner.conflict_values["MANUAL"] == {"value": resolved, "unit_code": None}
    assert requests[1] == [{"document_id": 21, "attachment_id": 22, "source_hash": None}]
    assert payload.attributes[0].value == {"document_id": 21, "attachment_id": 22}


def engineering_mapping(**updates):
    return EngineeringMapping(
        **{
            "id": 60,
            "revision_id": 40,
            "design_package_id": None,
            "target_kind": "PLAN",
            "target_id": 50,
            "schedule_version_id": None,
            "external_id": None,
            "version": 2,
            "action": "SET",
            **updates,
        }
    )


def source_harness(rows, *, linked=True, stale=False):
    owner = AssetSourcesMixin()
    owner._error = reject
    owner._scoped = lambda model, _workspace: select(model)
    queries, lookups = [], []

    def scalars(statement):
        queries.append(compiled(statement))
        return rows

    def scalar(statement):
        queries.append(compiled(statement))
        return SimpleNamespace(id=70) if linked else None

    def source_lookup(workspace, kind, identity, at):
        assert workspace == 7 and at == NOW
        lookups.append((kind, identity))
        if stale and kind == "ENGINEERING_MAPPING":
            reject(409, "ASSET_ENGINEERING_MAPPING_NOT_CURRENT")
        return {"source_type": kind, "source_id": identity}

    owner.db = SimpleNamespace(scalars=scalars, scalar=scalar)
    owner.source_lookup = source_lookup
    return owner, queries, lookups


@pytest.mark.parametrize("kind", ["ENGINEERING_REVISION", "IFC_RELEASE"])
def test_plan_only_engineering_lineage_uses_native_plan_scope_link_and_revalidates_mapping(kind):
    owner, queries, lookups = source_harness([engineering_mapping()])
    pin = {"source_type": kind, "source_id": 40 if kind == "ENGINEERING_REVISION" else 41, "facts": {"revision_id": 40}}
    owner._engineering_subject(7, pin, 9, NOW)
    assert lookups == [("PLAN", 50), ("ENGINEERING_MAPPING", 60)]
    assert "engineering_mappings.revision_id = 40" in queries[0]
    link_table = PlanItemScopeLink.__tablename__
    assert f"{link_table}.plan_item_id = 50" in queries[1]
    assert f"{link_table}.scope_item_id = 9" in queries[1]
    assert f"{link_table}.created_at <=" in queries[1]


def test_plan_only_engineering_lineage_rejects_absent_exact_scope_link():
    owner, _queries, lookups = source_harness([engineering_mapping()], linked=False)
    with pytest.raises(HTTPException, match="ASSET_ENGINEERING_WRONG_SCOPE"):
        owner._engineering_subject(7, {"source_type": "ENGINEERING_REVISION", "source_id": 40}, 99, NOW)
    assert lookups == [("PLAN", 50)]


def test_withdrawn_plan_mapping_cannot_supply_engineering_subject_lineage():
    owner, _queries, lookups = source_harness(
        [engineering_mapping(), engineering_mapping(id=61, version=3, action="REMOVE")]
    )
    with pytest.raises(HTTPException, match="ASSET_ENGINEERING_WRONG_SCOPE"):
        owner._engineering_subject(7, {"source_type": "ENGINEERING_REVISION", "source_id": 40}, 9, NOW)
    assert not lookups


def test_plan_scope_identity_does_not_bypass_native_mapping_currentness():
    owner, _queries, lookups = source_harness([engineering_mapping()], stale=True)
    with pytest.raises(HTTPException, match="ASSET_ENGINEERING_MAPPING_NOT_CURRENT"):
        owner._engineering_subject(7, {"source_type": "ENGINEERING_REVISION", "source_id": 40}, 9, NOW)
    assert lookups[-1] == ("ENGINEERING_MAPPING", 60)
