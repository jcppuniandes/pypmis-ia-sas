"""One asset domain, with separate readiness and acceptance authorities."""

from app.modules.asset_information.base import BaseAssetService
from app.modules.asset_information.core_service import CoreServiceMixin
from app.modules.asset_information.foundation_service import FoundationMixin
from app.modules.asset_information.infrastructure_models import AssetHistory
from app.modules.asset_information.migration_schema import MODELS
from app.modules.asset_information.models import CORE_COLLECTIONS
from app.modules.asset_information.operations_service import OPERATIONS_COLLECTIONS, OperationsMixin
from app.modules.asset_information.queries import AssetQueriesMixin
from app.modules.asset_information.sources import AssetSourcesMixin


class AssetInformationService(
    AssetQueriesMixin, AssetSourcesMixin, CoreServiceMixin, FoundationMixin, OperationsMixin, BaseAssetService
):
    collections = CORE_COLLECTIONS | OPERATIONS_COLLECTIONS | {"history": AssetHistory}
    models = MODELS
