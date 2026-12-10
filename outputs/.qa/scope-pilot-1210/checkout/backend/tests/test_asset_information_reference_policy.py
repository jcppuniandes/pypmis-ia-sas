"""Read-query contracts; real PostgreSQL/browser checks remain separate gates."""

from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql

from app.modules.asset_information.queries import AssetQueriesMixin


@pytest.mark.parametrize(
    "kind,expected_types",
    [("FACILITY", ["facility"]), ("GEOGRAPHIC_WORKSPACE", ["region", "district", "site", "linear-asset"])],
)
def test_canonical_physical_picker_uses_scoped_semijoin_not_json_distinct(kind, expected_types):
    captured, projects = [], []

    def scalars(query):
        captured.append(query.compile(dialect=postgresql.dialect()))
        return []

    owner = SimpleNamespace(
        tenant_id=17, db=SimpleNamespace(scalars=scalars), _read_project=lambda workspace: projects.append(workspace)
    )
    result = AssetQueriesMixin.reference_targets(owner, 27, kind, limit=50, after_id=4)
    assert result == {"items": [], "next_cursor": None} and projects == [27]
    sql = str(captured[0])
    assert "EXISTS (SELECT" in sql and "SELECT DISTINCT" not in sql
    assert "enterprise_workspaces.tenant_id =" in sql
    assert "enterprise_workspace_links.target_workspace_id = enterprise_workspaces.id" in sql
    assert "enterprise_workspace_links.source_workspace_id =" in sql
    assert "enterprise_workspace_links.valid_from IS NULL" in sql
    assert "enterprise_workspace_links.valid_to IS NULL" in sql
    assert "LIMIT" in sql and "enterprise_workspaces.id >" in sql
    assert expected_types in list(captured[0].params.values())
    assert "LOCATED_AT" in list(captured[0].params.values())
