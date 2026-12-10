from datetime import UTC, datetime
from decimal import Decimal as D

import pytest

from app.modules.maintenance_management.recurrence import accumulated, monthly_page, obligation_compliance, threshold_page


def day(month, date, year=2027):
    return datetime(year, month, date, 5, tzinfo=UTC)


@pytest.mark.parametrize("year,feb", [(2027, 28), (2028, 29)])
def test_calendar_anchor_timezone_and_inclusive_paging(year, feb):
    anchor, end = day(1, 31, year), day(3, 31, year)
    def project(after):
        return monthly_page(anchor, "America/Bogota", 1, anchor, end, after=after, limit=2)
    first = project(-1)
    last = project(first["next_after"])
    assert last["next_after"] is None
    times = [i["due_at"] for i in first["items"] + last["items"]]
    assert times == [d.isoformat() for d in (anchor, day(2, feb, year), end)]
    assert first["items"][0]["local"].endswith("00:00:00-05:00")


def test_counter_replacement_and_jump():
    total = accumulated(D("998"), D("0"), D("2"), "h", "h")
    assert threshold_page(D("998"), total, D("100"), D(0))["items"] == [{"ordinal": 10, "threshold": "1000"}]
    p = threshold_page(D("990"), D("1210"), D("100"), D(0), limit=2)
    p2 = threshold_page(D("990"), D("1210"), D("100"), D(0), after=p["next_after"])
    assert [i["threshold"] for i in p["items"] + p2["items"]] == ["1000", "1100", "1200"]


@pytest.mark.parametrize("initial,reading,unit", [(D(3),D(2),"h"), (D(0),D(2),"km"), (D(0),0.1,"h"),
                                                 (D(0),D("1.000000001"),"h")])
def test_counter_rejects_invalid_input(initial, reading, unit):
    with pytest.raises(ValueError):
        accumulated(D(0), initial, reading, "h", unit)


def test_obligations_without_orders_and_future_exclusions():
    obligations = list(zip("ABCDE",[day(3,5),day(3,10),day(3,15),day(3,20),day(4,5)],strict=True))
    closes = [("A",day(3,4)),("B",day(3,10)),("C",day(3,17)),("D",day(4,1))]
    result = obligation_compliance(obligations + obligations,closes,day(3,1),day(4,30),day(3,31))
    assert (result["denominator"],result["on_time"],result["late"],result["pending"]) == (4,2,1,1)
    assert (result["on_time_pct"],result["executed_pct"]) == (50,75)
    assert obligation_compliance([],[],day(3,1),day(3,31),day(3,31))["executed_pct"] is None
