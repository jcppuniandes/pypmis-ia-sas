"""One operational domain, two shell views, distinct explicit lifecycle authorities."""

from app.modules.systems_completion.commissioning_models import (
    CommissioningExecution,
    CommissioningPackage,
    CommissioningProcedure,
    EnergizationAuthorization,
    FunctionalTest,
    FunctionalTestExecution,
    PreCommissioningExecution,
    PreCommissioningPackage,
    PreCommissioningProcedure,
    ReadyForCommissioningCertificate,
    ReadyForStartUpCertificate,
)
from app.modules.systems_completion.commissioning_service import COMMISSIONING_COLLECTIONS, CommissioningMixin
from app.modules.systems_completion.models import (
    CompletionCheckSheetExecution,
    CompletionPackage,
    CompletionSystem,
    MechanicalCompletionCertificate,
)
from app.modules.systems_completion.queries import CompletionQueriesMixin
from app.modules.systems_completion.readiness import CompletionReadinessMixin
from app.modules.systems_completion.service import COLLECTIONS, CompletionService
from app.modules.systems_completion.turnover_models import TurnoverAcceptance, TurnoverDossier, TurnoverPackage
from app.modules.systems_completion.turnover_service import TURNOVER_COLLECTIONS, TurnoverMixin

SOURCE_MODELS = {
    "COMPLETION_TARGET": CompletionPackage,
    "SYSTEM_TARGET": CompletionSystem,
    "PRECOMMISSIONING_TARGET": PreCommissioningPackage,
    "COMMISSIONING_TARGET": CommissioningPackage,
    "TURNOVER_TARGET": TurnoverPackage,
    "MC": MechanicalCompletionCertificate,
    "RFC": ReadyForCommissioningCertificate,
    "RFSU": ReadyForStartUpCertificate,
    "CHECK_SHEET_EXECUTION": CompletionCheckSheetExecution,
    "PRECOMMISSIONING_EXECUTION": PreCommissioningExecution,
    "COMMISSIONING_EXECUTION": CommissioningExecution,
    "FUNCTIONAL_TEST": FunctionalTest,
    "FUNCTIONAL_TEST_EXECUTION": FunctionalTestExecution,
    "PRECOMMISSIONING_PROCEDURE": PreCommissioningProcedure,
    "COMMISSIONING_PROCEDURE": CommissioningProcedure,
    "ENERGIZATION_AUTHORIZATION": EnergizationAuthorization,
    "TURNOVER_ACCEPTANCE": TurnoverAcceptance,
    "TURNOVER_DOSSIER": TurnoverDossier,
}


class SystemsCompletionService(
    CompletionQueriesMixin, CompletionReadinessMixin, CommissioningMixin, TurnoverMixin, CompletionService
):
    collections = COLLECTIONS | COMMISSIONING_COLLECTIONS | TURNOVER_COLLECTIONS
