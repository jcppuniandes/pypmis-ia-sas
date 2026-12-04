"""Asset administrative publication reuses AdminConfiguration and the O1 ledger."""

from copy import deepcopy

from pydantic import Field, ValidationError
from sqlalchemy import select

from app.core.time import utc_now
from app.domain.models import AdminConfiguration, EnterpriseWorkspace, SecurityRole
from app.modules.asset_information.contracts import Code, ReasonIn
from app.modules.asset_information.policy import DEFAULT_PROFILE, PROFILE_KIND, AssetProfile
from app.modules.basic_data.service import _hash
from app.modules.operational_context.models import OperationalContextCommand


class AssetProfileIn(ReasonIn):
    code: Code
    name: str = Field(min_length=3, max_length=180)
    content_json: dict


class AssetProfileUpdateIn(ReasonIn):
    name: str = Field(min_length=3, max_length=180)
    content_json: dict


class AssetProfilesMixin:
    def _asset_configuration(self, identity, *, lock=False):
        self._require_schema()
        query = select(AdminConfiguration).where(
            AdminConfiguration.tenant_id == self.tenant_id,
            AdminConfiguration.id == identity,
            AdminConfiguration.kind == PROFILE_KIND,
        )
        row = self.db.scalar(query.with_for_update().execution_options(populate_existing=True) if lock else query)
        if row is None:
            self._error(404, "ASSET_PROFILE_NOT_FOUND")
        return row

    def _validated_asset_content(self, value):
        try:
            result = AssetProfile.model_validate(value).model_dump(mode="json")
            start, end = (self._instant(result[key]) for key in ("effective_from", "effective_to"))
            if any(
                result[key] is not None and at is None for key, at in (("effective_from", start), ("effective_to", end))
            ) or (start and end and end <= start):
                raise ValueError("Invalid effective profile window")
        except (ValidationError, ValueError, TypeError) as error:
            self._error(422, "ASSET_PROFILE_INVALID:" + type(error).__name__)
        target = result["scope"]["workspace_id"]
        if (
            target is not None
            and self.db.scalar(
                select(EnterpriseWorkspace.id).where(
                    EnterpriseWorkspace.id == target, EnterpriseWorkspace.tenant_id == self.tenant_id
                )
            )
            is None
        ):
            self._error(422, "ASSET_PROFILE_WORKSPACE_INVALID")
        for identity in result["skill_role_references"]:
            if (
                self.db.scalar(
                    select(SecurityRole.id).where(
                        SecurityRole.id == identity,
                        SecurityRole.tenant_id == self.tenant_id,
                        SecurityRole.status == "active",
                    )
                )
                is None
            ):
                self._error(422, "ASSET_PROFILE_ROLE_REFERENCE_INVALID")
        return result

    def _asset_profile(self, project):
        now, selected = utc_now(), []
        for row in self.db.scalars(
            select(AdminConfiguration).where(
                AdminConfiguration.tenant_id == self.tenant_id,
                AdminConfiguration.kind == PROFILE_KIND,
                AdminConfiguration.status == "published",
            )
        ):
            body = row.content_json
            start, end = (self._instant(body.get(key)) for key in ("effective_from", "effective_to"))
            if (start and now < start) or (end and now >= end):
                continue
            scope = body["scope"]
            if scope["type"] == "tenant":
                rank = 0
            elif project is not None and scope["workspace_id"] == project.id:
                rank = 100
            elif (
                project is not None
                and body["inherit_to_descendants"]
                and scope["workspace_id"] in self._workspace_paths.get(project.id, [])
            ):
                rank = 50
            else:
                continue
            selected.append((rank, row))
        if not selected:
            return None
        priority = max(rank for rank, _ in selected)
        winners = [row for rank, row in selected if rank == priority]
        if len({row.code for row in winners}) != 1:
            self._error(409, "ASSET_PROFILE_AMBIGUOUS")
        row = max(winners, key=lambda value: value.revision)
        if _hash(row.content_json) != row.content_hash:
            self._error(409, "ASSET_PROFILE_HASH_MISMATCH")
        return row

    def _asset_admin_profile(self):
        profile = self._asset_profile(None)
        if profile is None:
            self._error(409, "ASSET_PUBLISHED_TENANT_PROFILE_REQUIRED")
        return profile

    def _asset_pinned_profile(self, row):
        profile = self._asset_configuration(row.configuration_id)
        if (
            profile.status != "published"
            or profile.content_hash != row.configuration_hash
            or _hash(profile.content_json) != profile.content_hash
        ):
            self._error(409, "ASSET_PINNED_PROFILE_INVALID")
        return profile.content_json

    def profiles(self):
        self._require_schema()
        self._permission("admin.configure")
        rows = self.db.scalars(
            select(AdminConfiguration)
            .where(AdminConfiguration.tenant_id == self.tenant_id, AdminConfiguration.kind == PROFILE_KIND)
            .order_by(AdminConfiguration.code, AdminConfiguration.revision.desc())
        )
        current = self._asset_profile(None)
        return {
            "items": [self._profile_out(row) for row in rows],
            "default_content": deepcopy(DEFAULT_PROFILE),
            "effective_tenant_content": deepcopy(current.content_json) if current else None,
            "effective_tenant_profile": self._profile_out(current) if current else None,
            "allowed_actions": self.allowed_actions(),
        }

    def create_profile(self, payload, key, expected=0):
        self._permission("admin.configure")
        self._require_schema()
        self._version(0, expected)

        def apply():
            content = self._validated_asset_content(payload.content_json)
            code = payload.code.upper()
            if (
                self.db.scalar(
                    select(AdminConfiguration.id)
                    .where(
                        AdminConfiguration.tenant_id == self.tenant_id,
                        AdminConfiguration.kind == PROFILE_KIND,
                        AdminConfiguration.code == code,
                    )
                    .limit(1)
                )
                is not None
            ):
                self._error(409, "ASSET_PROFILE_CODE_EXISTS")
            row = AdminConfiguration(
                tenant_id=self.tenant_id,
                kind=PROFILE_KIND,
                code=code,
                name=payload.name,
                status="draft",
                revision=1,
                version=1,
                content_json=content,
                content_hash=_hash(content),
                created_by_user_id=self.actor_id,
            )
            self.db.add(row)
            self.db.flush()
            self._profile_audit(row, "PROFILE_CREATED", payload.reason)
            return self._profile_out(row)

        return self._global_write("profile.create", payload, key, apply, expected=expected)

    def update_profile(self, identity, payload, expected, key):
        self._permission("admin.configure")

        def apply():
            row = self._asset_configuration(identity, lock=True)
            self._version(row.version, expected)
            if row.status != "draft":
                self._error(409, "ASSET_PUBLISHED_PROFILE_IMMUTABLE")
            row.name = payload.name
            row.content_json = self._validated_asset_content(payload.content_json)
            row.content_hash, row.version, row.updated_at = _hash(row.content_json), row.version + 1, utc_now()
            self.db.flush()
            self._profile_audit(row, "PROFILE_UPDATED", payload.reason)
            return self._profile_out(row)

        return self._global_write("profile.update", payload, key, apply, identity, expected)

    def publish_profile(self, identity, payload, expected, key):
        self._permission("admin.publish")

        def apply():
            row = self._asset_configuration(identity, lock=True)
            self._version(row.version, expected)
            if (
                row.status != "draft"
                or self._validated_asset_content(row.content_json) != row.content_json
                or _hash(row.content_json) != row.content_hash
            ):
                self._error(409, "ASSET_PROFILE_PUBLICATION_INVALID")
            edits = self.db.execute(
                select(
                    OperationalContextCommand.actor_id, OperationalContextCommand.result_json["version"].as_integer()
                ).where(
                    OperationalContextCommand.tenant_id == self.tenant_id,
                    OperationalContextCommand.command_type == "asset_information.profile.update",
                    OperationalContextCommand.result_json["id"].as_integer() == identity,
                )
            ).all()
            if {version for _, version in edits} != set(range(2, row.version + 1)):
                self._error(409, "ASSET_PROFILE_EDITOR_PROVENANCE_REQUIRED")
            self._sod(row, "author_cannot_publish", row.created_by_user_id, *(actor for actor, _ in edits))
            for contender in self.db.scalars(
                select(AdminConfiguration).where(
                    AdminConfiguration.tenant_id == self.tenant_id,
                    AdminConfiguration.kind == PROFILE_KIND,
                    AdminConfiguration.status == "published",
                    AdminConfiguration.code != row.code,
                )
            ):
                if contender.content_json["scope"] == row.content_json["scope"]:
                    left_start, left_end = (
                        self._instant(contender.content_json.get(key)) for key in ("effective_from", "effective_to")
                    )
                    right_start, right_end = (
                        self._instant(row.content_json.get(key)) for key in ("effective_from", "effective_to")
                    )
                    if not (
                        (left_end and right_start and left_end <= right_start)
                        or (right_end and left_start and right_end <= left_start)
                    ):
                        self._error(409, "ASSET_PROFILE_OVERLAPPING_SCOPE")
            row.status, row.version, row.updated_at = "published", row.version + 1, utc_now()
            self.db.flush()
            self._profile_audit(row, "PROFILE_PUBLISHED", payload.reason)
            return self._profile_out(row)

        return self._global_write("profile.publish", payload, key, apply, identity, expected)

    def successor_profile(self, identity, payload, expected, key):
        self._permission("admin.configure")

        def apply():
            old = self._asset_configuration(identity, lock=True)
            self._version(old.version, expected)
            if (
                old.status != "published"
                or self.db.scalar(
                    select(AdminConfiguration.id)
                    .where(
                        AdminConfiguration.tenant_id == self.tenant_id,
                        AdminConfiguration.kind == PROFILE_KIND,
                        AdminConfiguration.code == old.code,
                        AdminConfiguration.revision > old.revision,
                    )
                    .limit(1)
                )
                is not None
            ):
                self._error(409, "ASSET_PROFILE_SUCCESSOR_CONFLICT")
            row = AdminConfiguration(
                tenant_id=self.tenant_id,
                kind=PROFILE_KIND,
                code=old.code,
                name=old.name,
                status="draft",
                revision=old.revision + 1,
                version=1,
                content_json=deepcopy(old.content_json),
                content_hash=old.content_hash,
                created_by_user_id=self.actor_id,
            )
            self.db.add(row)
            self.db.flush()
            self._profile_audit(row, "PROFILE_SUCCESSOR_CREATED", payload.reason)
            return self._profile_out(row)

        return self._global_write("profile.successor", payload, key, apply, identity, expected)
