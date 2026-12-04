"""Backend-derived Workspace Navigator.

The profile defines ordering only. Operational truth still comes from the
Workspace snapshot, WorkspaceModuleSetting, published Module Definitions,
status, RBAC and access resolved by the caller.
"""

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain.models import AdminConfiguration, EnterpriseWorkspace, WorkspaceModuleSetting
from app.modules.workspace_context.schemas import WorkspaceNavigatorItemOut

SUPPORTED_WORKSPACE_TYPES = frozenset(
    {"enterprise", "business-unit", "portfolio", "project", "property", "facility", "warehouse"}
)


@dataclass(frozen=True)
class NavigationDefinition:
    code: str
    label: str
    default_state: str = "READY"
    definition_code: str = ""
    permission_key: str = ""


DEFAULT_PROFILES: dict[str, tuple[NavigationDefinition, ...]] = {
    "enterprise": (
        NavigationDefinition("home", "Home"),
        NavigationDefinition("overview", "Overview"),
        NavigationDefinition("ideas", "Ideas", permission_key="idea.read"),
        NavigationDefinition(
            "business-analyses", "Business Analysis & Options", permission_key="business_analysis.read"
        ),
        NavigationDefinition("project-proposals", "Project Proposals", permission_key="project_proposal.read"),
        NavigationDefinition(
            "strategic-gate-decisions",
            "Strategic Gate Decisions",
            permission_key="strategic_gate.read",
        ),
    ),
    "business-unit": (
        NavigationDefinition("home", "Home"),
        NavigationDefinition("overview", "Overview"),
        NavigationDefinition("ideas", "Ideas", permission_key="idea.read"),
        NavigationDefinition(
            "business-analyses", "Business Analysis & Options", permission_key="business_analysis.read"
        ),
        NavigationDefinition("project-proposals", "Project Proposals", permission_key="project_proposal.read"),
        NavigationDefinition(
            "strategic-gate-decisions",
            "Strategic Gate Decisions",
            permission_key="strategic_gate.read",
        ),
    ),
    "portfolio": (
        NavigationDefinition("home", "Home"),
        NavigationDefinition("overview", "Overview"),
        NavigationDefinition("ideas", "Ideas", permission_key="idea.read"),
        NavigationDefinition(
            "business-analyses", "Business Analysis & Options", permission_key="business_analysis.read"
        ),
        NavigationDefinition("project-proposals", "Project Proposals", permission_key="project_proposal.read"),
        NavigationDefinition(
            "strategic-gate-decisions",
            "Strategic Gate Decisions",
            permission_key="strategic_gate.read",
        ),
        NavigationDefinition(
            "portfolio-projects",
            "Portfolio Projects",
            permission_key="portfolio_project.read",
        ),
        NavigationDefinition(
            "portfolio-evaluation",
            "Portfolio Evaluation",
            permission_key="portfolio_evaluation.read",
        ),
        NavigationDefinition(
            "prioritization-matrix",
            "Prioritization Matrix",
            permission_key="portfolio_prioritization.read",
        ),
        NavigationDefinition(
            "portfolio-analysis",
            "Portfolio Analysis",
            permission_key="portfolio_analysis.read",
        ),
        NavigationDefinition(
            "portfolio-budget-planning",
            "Portfolio Budget Planning",
            permission_key="portfolio_budget.read",
        ),
        NavigationDefinition(
            "portfolio-resource-planning",
            "Portfolio Resource Planning",
            permission_key="portfolio_resource.read",
        ),
        NavigationDefinition(
            "portfolio-scenario-convergence",
            "Portfolio Scenario Convergence",
            permission_key="portfolio_convergence.read",
        ),
        NavigationDefinition(
            "funds-overview",
            "Funds",
            permission_key="funds.read",
        ),
        NavigationDefinition(
            "investment-gate-preparation",
            "Investment Gate Preparation",
            permission_key="investment_gate_preparation.read",
        ),
    ),
    "project": (
        NavigationDefinition("home", "Home"),
        NavigationDefinition("overview", "Overview"),
        NavigationDefinition(
            "strategic-context",
            "Strategic Context",
            permission_key="portfolio_project.read",
        ),
        NavigationDefinition(
            "portfolio-memberships",
            "Portfolio Memberships",
            permission_key="portfolio_project.read",
        ),
        NavigationDefinition(
            "portfolio-planning-readiness",
            "Portfolio Planning Readiness",
            permission_key="portfolio_planning.readiness.read",
        ),
        NavigationDefinition(
            "portfolio-evaluations",
            "Portfolio Evaluations",
            permission_key="portfolio_evaluation.read",
        ),
        NavigationDefinition(
            "project-definition-fel",
            "Project Definition / FEL",
            permission_key="project_definition.read",
        ),
        NavigationDefinition(
            "project-funding",
            "Project Funding",
            permission_key="funds.read",
        ),
        NavigationDefinition(
            "investment-gate-evidence-linkage",
            "Investment Gate Preparation evidence linkage",
            permission_key="project_definition.read",
        ),
        NavigationDefinition("project-governance-context", "Project Governance Context"),
        NavigationDefinition("contract-source", "Contract Source"),
        NavigationDefinition("authorization-source", "Authorization Source"),
        NavigationDefinition("initialization-readiness", "Initialization Readiness"),
        NavigationDefinition("activation-readiness", "Activation Readiness"),
        NavigationDefinition("operational-setup", "Operational Setup", permission_key="operational_context.read"),
        NavigationDefinition("scope-manager", "Scope Manager", permission_key="scope_foundation.read"),
        NavigationDefinition("schedule-manager", "Schedule Manager", permission_key="schedule_foundation.read"),
        NavigationDefinition("awp", "AWP Execution", permission_key="awp.read"),
        NavigationDefinition("cost", "Cost Manager", permission_key="cost.read"),
        NavigationDefinition("progress", "Progress Manager", permission_key="progress.read"),
        NavigationDefinition("forecast", "Forecast & Performance", permission_key="forecast.read"),
        NavigationDefinition("engineering", "Engineering Manager", permission_key="engineering.read"),
        NavigationDefinition("procurement", "Procurement Manager", permission_key="procurement.read"),
        NavigationDefinition("contracts", "Contracts Manager", permission_key="contracts.read"),
        NavigationDefinition("field-operations", "Field Operations Manager", permission_key="field_operations.read"),
        NavigationDefinition("quality", "Quality Manager", permission_key="quality.read"),
        NavigationDefinition(
            "systems-completion", "Systems Completion Manager", permission_key="systems_completion.read"
        ),
        NavigationDefinition("commissioning", "Commissioning Manager", permission_key="systems_completion.read"),
        NavigationDefinition("asset-information", "Asset Information Manager", permission_key="asset_information.read"),
        NavigationDefinition("maintenance-management", "Maintenance Work Management", permission_key="maintenance_management.read"),
        NavigationDefinition(
            "operations-readiness-cmms", "Operations Readiness & CMMS Handover", permission_key="asset_information.read"
        ),
        NavigationDefinition("documents", "Documents"),
        NavigationDefinition("reports", "Reports"),
    ),
    "property": (
        NavigationDefinition("home", "Home"),
        NavigationDefinition("overview", "Overview"),
        NavigationDefinition("real-estate-information", "Real Estate Information"),
        NavigationDefinition("documents", "Documents"),
        NavigationDefinition("related-workspaces", "Related Workspaces"),
    ),
    "facility": (
        NavigationDefinition("home", "Home"),
        NavigationDefinition("overview", "Overview"),
        NavigationDefinition("documents", "Documents"),
        NavigationDefinition("asset-manager", "Asset Manager", "PLANNED"),
        NavigationDefinition("maintenance", "Maintenance", "PLANNED"),
        NavigationDefinition("space", "Space", "PLANNED"),
        NavigationDefinition("utilities", "Utilities", "PLANNED"),
    ),
    "warehouse": (
        NavigationDefinition("home", "Home"),
        NavigationDefinition("overview", "Overview"),
        NavigationDefinition("documents", "Documents"),
        NavigationDefinition("inventory", "Inventory", "PLANNED"),
        NavigationDefinition("receipts", "Receipts", "PLANNED"),
        NavigationDefinition("issues", "Issues", "PLANNED"),
        NavigationDefinition("transfers", "Transfers", "PLANNED"),
    ),
}


class WorkspaceNavigatorService:
    def __init__(self, db: Session, tenant_id: int):
        self.db = db
        self.tenant_id = tenant_id

    def resolve(
        self,
        workspace: EnterpriseWorkspace,
        *,
        user_permissions: set[str],
    ) -> tuple[list[WorkspaceNavigatorItemOut], list[str], list[str]]:
        metadata = self._metadata(workspace)
        definitions = self._module_definitions()
        settings = {
            row.module_key: row.enabled
            for row in self.db.scalars(
                select(WorkspaceModuleSetting).where(
                    WorkspaceModuleSetting.tenant_id == self.tenant_id,
                    WorkspaceModuleSetting.workspace_id == workspace.id,
                )
            ).all()
        }
        enabled = {str(code) for code in metadata.get("enabled_modules", []) if str(code)}
        if workspace.workspace_type_code == "project" and not enabled and not settings:
            enabled = {code for code in ("scope-manager", "schedule-manager", "cost-manager") if code in definitions}
        enabled.update(code for code, value in settings.items() if value)
        enabled.difference_update(code for code, value in settings.items() if not value)

        planned = {self._slug(str(code)) for code in metadata.get("planned_modules", []) if str(code)}
        strategic_project = workspace.workspace_type_code == "project" and (
            dict(metadata.get("_project") or {}).get("planning_origin") == "STRATEGIC_GATE"
            or bool(metadata.get("_portfolio_planning"))
        )
        project_metadata = dict(metadata.get("_project") or {})
        governance_model = str(project_metadata.get("governance_model") or "")
        strategic_project_items = {
            "strategic-context",
            "portfolio-memberships",
            "portfolio-planning-readiness",
            "portfolio-evaluations",
            "project-definition-readiness",
        }
        governance_project_items = {
            "project-governance-context",
            "contract-source",
            "authorization-source",
            "initialization-readiness",
            "activation-readiness",
        }
        profile, show_planned = self._profile(workspace.workspace_type_code)
        items: list[WorkspaceNavigatorItemOut] = []
        for item in profile:
            definition = definitions.get(item.definition_code) if item.definition_code else None
            state = item.default_state
            permission_key = item.permission_key
            reason = ""
            if item.code == "procurement" and (
                settings.get("procurement") is False
                or settings.get("procurement-manager") is False
                or not {"procurement", "procurement-manager"} & enabled
            ):
                continue
            if item.code == "contracts" and (
                settings.get("contracts") is False
                or settings.get("contracts-manager") is False
                or not {"contracts", "contracts-manager"} & enabled
            ):
                continue
            if item.code == "field-operations" and (
                settings.get("field-operations") is False
                or settings.get("field-operations-manager") is False
                or not {"field-operations", "field-operations-manager", "field_operations"} & enabled
            ):
                continue
            if item.code == "quality" and (
                settings.get("quality") is False
                or settings.get("quality-manager") is False
                or settings.get("quality-management") is False
                or not {"quality", "quality-manager", "quality-management"} & enabled
            ):
                continue
            if item.code in {"asset-information", "operations-readiness-cmms"}:
                from app.modules.asset_information.base import MODULE_GROUPS, asset_module_enabled

                if not asset_module_enabled(enabled, settings):
                    continue
                specific = MODULE_GROUPS[0 if item.code == "asset-information" else 1]
                if any(settings.get(key) is False for key in specific) or not (
                    set(enabled).intersection(specific) or any(settings.get(key) is True for key in specific)
                ):
                    continue
            if item.code == "maintenance-management":
                maintenance_keys = {"maintenance", "maintenance-management", "maintenance_management"}
                if any(settings.get(key) is False for key in maintenance_keys) or not (
                    enabled.intersection(maintenance_keys) or any(settings.get(key) is True for key in maintenance_keys)
                ):
                    continue
            if item.code in {"systems-completion", "commissioning"}:
                from app.modules.systems_completion.service import completion_module_enabled

                if not completion_module_enabled(enabled, settings):
                    continue
                specific = (
                    {"commissioning", "commissioning-manager"}
                    if item.code == "commissioning"
                    else {"systems-completion", "systems-completion-manager", "systems_completion"}
                )
                if any(settings.get(key) is False for key in specific):
                    continue
            if item.code == "engineering" and (
                settings.get("engineering") is False
                or settings.get("engineering-manager") is False
                or not {"engineering", "engineering-manager"} & enabled
            ):
                state = "DISABLED"
                reason = "Engineering Manager is not enabled for this Workspace"
            if item.code == "forecast" and (
                settings.get("forecast") is False
                or settings.get("forecast-performance") is False
                or (metadata.get("enabled_modules") and not {"forecast", "forecast-performance"} & enabled)
            ):
                state = "DISABLED"
                reason = "Forecast & Performance is explicitly disabled for this Workspace"
            if item.code == "progress" and (
                settings.get("progress") is False
                or settings.get("progress-manager") is False
                or (metadata.get("enabled_modules") and not {"progress", "progress-manager"} & enabled)
            ):
                state = "DISABLED"
                reason = "Progress Manager is explicitly disabled for this Workspace"
            if item.code == "cost" and (
                settings.get("cost") is False
                or settings.get("cost-manager") is False
                or (metadata.get("enabled_modules") and not {"cost", "cost-manager"} & enabled)
            ):
                state = "DISABLED"
                reason = "Cost Manager is explicitly disabled for this Workspace"
            if item.code in {"scope-manager", "schedule-manager", "awp"} and (
                settings.get(item.code) is False or (metadata.get("enabled_modules") and item.code not in enabled)
            ):
                state = "DISABLED"
                reason = f"{item.label} is explicitly disabled for this Workspace"
            if item.definition_code:
                if item.definition_code not in enabled or definition is None:
                    state = "DISABLED"
                    reason = "Module is not enabled for this Workspace"
                elif definition is not None:
                    permission_key = str(definition.content_json.get("permission_key", ""))
            if item.default_state == "PLANNED":
                state = "PLANNED"
                planned.add(item.code)
                reason = "Planned capability; no operational Module Definition exists"
            if item.code in strategic_project_items and not strategic_project:
                state = "HIDDEN"
                reason = "Strategic planning context is not attached to this Project"
            if item.code == "project-governance-context" and governance_model not in {
                "CONTRACTOR_DELIVERY",
                "DIRECT_INTERNAL",
            }:
                state = "HIDDEN"
                reason = "Generic governance context is used by non-strategic Project routes"
            if item.code == "contract-source" and governance_model != "CONTRACTOR_DELIVERY":
                state = "HIDDEN"
                reason = "Contract source is only available for CONTRACTOR_DELIVERY"
            if item.code == "authorization-source" and governance_model != "DIRECT_INTERNAL":
                state = "HIDDEN"
                reason = "Authorization source is only available for DIRECT_INTERNAL"
            if item.code in {"initialization-readiness", "activation-readiness"} and governance_model not in {
                "CONTRACTOR_DELIVERY",
                "DIRECT_INTERNAL",
            }:
                state = "HIDDEN"
                reason = "Governance-specific readiness is not attached to this Project"
            pending_safe = {"home", "overview"}
            if strategic_project:
                pending_safe.update(strategic_project_items)
            if governance_model in {"CONTRACTOR_DELIVERY", "DIRECT_INTERNAL"}:
                pending_safe.update(governance_project_items)
            if workspace.status in {"pending", "draft", "inactive"} and item.code not in pending_safe:
                state = "HIDDEN"
                reason = "Operational modules require an ACTIVE Workspace"
            if permission_key and permission_key not in user_permissions:
                state = "HIDDEN"
                reason = "Module permission is not granted"
            if state in {"DISABLED", "HIDDEN"} or (state == "PLANNED" and not show_planned):
                continue
            items.append(
                WorkspaceNavigatorItemOut(
                    code=item.code,
                    label=item.label,
                    route=f"/workspaces/{workspace.id}/{item.code}",
                    state=state,
                    permission_key=permission_key,
                    read_only=workspace.status == "archived",
                    reason=reason,
                )
            )
        return items, sorted(enabled), sorted(planned)

    def _profile(self, type_code: str) -> tuple[tuple[NavigationDefinition, ...], bool]:
        profile = DEFAULT_PROFILES[type_code]
        configuration = self.db.scalar(
            select(AdminConfiguration)
            .where(
                AdminConfiguration.tenant_id == self.tenant_id,
                AdminConfiguration.kind == "workspace_navigation_profile",
                AdminConfiguration.code == type_code,
                AdminConfiguration.status == "published",
            )
            .order_by(AdminConfiguration.revision.desc())
            .limit(1)
        )
        if configuration is None:
            return profile, True
        order = [self._slug(str(item)) for item in configuration.content_json.get("module_order", [])]
        by_code = {item.code: item for item in profile}
        ordered = [by_code.pop(code) for code in order if code in by_code]
        ordered.extend(item for item in profile if item.code in by_code)
        return tuple(ordered), bool(configuration.content_json.get("show_planned_modules", True))

    def _module_definitions(self) -> dict[str, AdminConfiguration]:
        rows = self.db.scalars(
            select(AdminConfiguration)
            .where(
                AdminConfiguration.tenant_id == self.tenant_id,
                AdminConfiguration.kind == "module_definition",
                AdminConfiguration.status == "published",
            )
            .order_by(AdminConfiguration.code, AdminConfiguration.revision.desc())
        ).all()
        result: dict[str, AdminConfiguration] = {}
        for row in rows:
            result.setdefault(row.code, row)
        return result

    @staticmethod
    def _metadata(workspace: EnterpriseWorkspace) -> dict:
        defaults = dict(workspace.defaults_json or {})
        enterprise = dict(defaults.get("_enterprise") or {})
        return {**defaults, **enterprise}

    @staticmethod
    def _slug(value: str) -> str:
        return "-".join(value.strip().lower().replace("_", "-").split())
