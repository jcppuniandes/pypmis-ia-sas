"""All O3C facts require incremental Alembic constraints, never startup create_all."""

from app.modules.systems_completion.commissioning_models import COMMISSIONING_MODELS
from app.modules.systems_completion.consumer_models import CompletionConsumerDecision
from app.modules.systems_completion.models import CORE_MODELS
from app.modules.systems_completion.turnover_models import TURNOVER_MODELS

MODELS = (*CORE_MODELS, *COMMISSIONING_MODELS, *TURNOVER_MODELS, CompletionConsumerDecision)
COMPLETION_MIGRATION_TABLE_NAMES = {model.__tablename__ for model in MODELS}
