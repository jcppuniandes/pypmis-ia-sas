"""Pure artifact safety tests, never governance or database release evidence."""

from copy import deepcopy

import pytest
from report_content import GATES, MARKER, _release, chapters


def accepted_context():
    return {
        "qa": {name: {"status": "PASS"} for name in GATES},
        "defects": {"s1_open": 0, "s2_open": 0},
        "release": {"status": MARKER, "artifact_review_completed": True},
    }


def test_report_always_has_exactly_48_substantive_chapters():
    content = chapters({})
    assert len(content) == 48 and len({heading for heading, _ in content}) == 48
    assert all(
        heading and paragraphs and all(len(text) > 30 for text in paragraphs)
        for heading, paragraphs in content
    )


@pytest.mark.parametrize("name", GATES)
@pytest.mark.parametrize("state", [None, "PENDIENTE", "FAIL", "RUNNING"])
def test_any_missing_or_nonpassing_mandatory_gate_retains_marker(name, state):
    context = accepted_context()
    if state is None:
        del context["qa"][name]
    else:
        context["qa"][name]["status"] = state
    assert MARKER not in _release(context)


@pytest.mark.parametrize("severity", ["s1_open", "s2_open"])
@pytest.mark.parametrize("value", [None, 1, "0", False])
def test_zero_critical_defects_requires_explicit_integer_zero(severity, value):
    context = accepted_context()
    context["defects"][severity] = value
    assert MARKER not in _release(context)


def test_extra_mandatory_gate_is_not_hidden_by_fixed_core_list():
    context = accepted_context()
    context["qa"]["additional"] = {"status": "FAIL", "mandatory": True}
    assert MARKER not in _release(context)
    context["qa"]["additional"]["mandatory"] = False
    assert MARKER in _release(context)


def test_marker_requires_visual_artifact_review_and_does_not_mutate_context():
    context = accepted_context()
    before = deepcopy(context)
    assert MARKER in _release(context)
    assert context == before
    context["release"]["artifact_review_completed"] = False
    assert MARKER not in _release(context)
