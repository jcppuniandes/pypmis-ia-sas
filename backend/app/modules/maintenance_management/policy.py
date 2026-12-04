"""Pure lifecycle rules; preparation, execution and service return are distinct."""

WORK_TRANSITIONS = {
    "approve": ("DRAFT", "APPROVED"),
    "start": ("APPROVED", "IN_PROGRESS"),
    "complete": ("IN_PROGRESS", "COMPLETED"),
    "return-service": ("COMPLETED", "RETURNED_TO_SERVICE"),
}
PRIORITIES = ("LOW", "NORMAL", "HIGH", "CRITICAL")


def next_work_status(status, action):
    if action == "cancel" and status in {"DRAFT", "APPROVED"}:
        return "CANCELLED"
    pair = WORK_TRANSITIONS.get(action)
    if not pair or pair[0] != status:
        raise ValueError("MAINTENANCE_INVALID_WORK_TRANSITION")
    return pair[1]


def assert_independent(actor, *preparers):
    if actor in {value for value in preparers if value is not None}:
        raise ValueError("MAINTENANCE_INDEPENDENT_DECISION_REQUIRED")


def pm_compliance(events, completed):
    """A bounded observed ratio, not an advanced reliability certification."""
    return {
        "due_events": events,
        "completed_due_events": completed,
        "compliance_percent": round(completed * 100 / events, 2) if events else None,
    }
