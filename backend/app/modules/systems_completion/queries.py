"""Bounded pure operational views; completion is not another CPM scheduler."""

from datetime import timedelta

from sqlalchemy import func

from app.core.time import utc_now
from app.modules.quality.sources import instant, iso
from app.modules.systems_completion.models import CompletionHistory, CompletionSystem


class CompletionQueriesMixin:
    def dashboard(self, workspace):
        self._read_project(workspace)
        return {
            "counts": {
                name: self.db.scalar(self._scoped(model, workspace).with_only_columns(func.count(model.id)))
                for name, model in self.collections.items()
                if name != "history"
            },
            "authority": "COMPLETION_NOT_PROGRESS_AWP_CONTRACTS_COST_OR_CMMS",
        }

    def lookahead(self, workspace, *, horizon_days=14, system_id=None, subsystem_id=None, as_of=None):
        self._read_project(workspace)
        at = instant(as_of)
        if at > utc_now():
            self._error(422, "COMPLETION_FUTURE_LOOKAHEAD_OBSERVATION_FORBIDDEN")
        if horizon_days < 1 or horizon_days > 90:
            self._error(422, "COMPLETION_LOOKAHEAD_HORIZON_OUT_OF_RANGE")
        until = at + timedelta(days=horizon_days)
        rows, truncated = {}, []
        milestone_targets, dossier_gaps = [], []
        for name, model in self.collections.items():
            if name == "history":
                continue
            fields = [
                key
                for key in (
                    "planned_date",
                    "planned_for",
                    "planned_completion_date",
                    "planned_startup_date",
                    "planned_finish",
                    "due_date",
                )
                if hasattr(model, key)
            ]
            if not fields and name not in {"check-sheet-executions", "deficiencies", "punch", "dossiers"}:
                continue
            statement = self._scoped(model, workspace).where(model.created_at <= at)
            for key, value in (("system_id", system_id), ("subsystem_id", subsystem_id)):
                if value is not None and hasattr(model, key):
                    statement = statement.where(getattr(model, key) == value)
            if hasattr(model, "status"):
                statement = statement.where(
                    model.status.not_in({"ACCEPTED", "PASSED", "CLOSED", "REJECTED", "CANCELLED"})
                )
            candidates = list(self.db.scalars(statement.order_by(model.id).limit(201)))
            if len(candidates) > 200:
                truncated.append(name)
            selected = []
            for row in candidates[:200]:
                dates = [getattr(row, key) for key in fields if getattr(row, key) is not None]
                if not dates or any(
                    value.date() <= until.date() if hasattr(value, "date") else value <= until.date() for value in dates
                ):
                    selected.append(self._redact(workspace, self._out(row)))
                    milestone = {
                        "packages": "MC",
                        "precommissioning-packages": "RFC",
                        "commissioning-packages": "RFSU",
                        "turnover-packages": "TURNOVER",
                    }.get(name)
                    if milestone:
                        milestone_targets.append(
                            {
                                "milestone": milestone,
                                "package_id": row.id,
                                "system_id": row.system_id,
                                "subsystem_id": row.subsystem_id,
                                "target_date": str(dates[-1]) if dates else None,
                                "is_certificate": False,
                            }
                        )
                    if name == "turnover-packages" and row.status == "APPROVED":
                        target = {"system_id": row.system_id, "subsystem_id": row.subsystem_id, "package_id": row.id}
                        readiness = self.evaluate_readiness(workspace, "DOSSIER", target, as_of=at)
                        dossier_gaps.append(
                            {
                                **target,
                                "state": readiness["state"],
                                "gaps": [item for item in readiness["checks"] if item["state"] != "READY"],
                            }
                        )
            rows[name] = selected
        return {
            "as_of": iso(at),
            "horizon_days": horizon_days,
            "items": rows,
            "milestone_targets": milestone_targets,
            "dossier_gaps": dossier_gaps,
            "truncated_collections": truncated,
            "authority": "TARGETS_ONLY_NOT_P6_DATES",
        }

    def trace(self, workspace, system_id):
        self._read_project(workspace)
        system = self._get(CompletionSystem, workspace, system_id)
        data, entity_ids = {"system": self._out(system)}, {}
        for name, model in self.collections.items():
            if not hasattr(model, "system_id"):
                continue
            records = list(
                self.db.scalars(
                    self._scoped(model, workspace).where(model.system_id == system_id).order_by(model.id).limit(201)
                )
            )
            data[name] = {"items": [self._out(row) for row in records[:200]], "truncated": len(records) > 200}
            entity_ids[model.__name__] = {row.id for row in records[:200]}
        history = list(
            self.db.scalars(
                self._scoped(CompletionHistory, workspace).order_by(CompletionHistory.id.desc()).limit(1000)
            )
        )
        data["history"] = [
            self._out(row)
            for row in history
            if row.entity_id in entity_ids.get(row.entity_type, set())
            or (row.entity_type == "CompletionSystem" and row.entity_id == system_id)
        ]
        data["authority"] = "SOURCE_TRACE_WITHOUT_TRANSFER_OF_AUTHORITY"
        return self._redact(workspace, data)
