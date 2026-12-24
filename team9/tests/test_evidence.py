"""Evidence register: validation rules and the committed register itself."""
import copy

import pytest

from evidence import register as ev

REG = ev.load()


def test_committed_register_is_valid():
    assert ev.check(REG) == []


def test_records_keep_status_dates_and_sources():
    for r in REG["records"]:
        assert r["status"] != "completed" or r["completion_date"], r["id"]
        assert r["source"]["url"].startswith("https://") and r["checked"] == "2026-10-30"
        assert r["establishes"] and r["unverified"], r["id"]
        assert "lat" not in r and "lon" not in r and "geometry" not in r, "no map position for a record"


@pytest.mark.parametrize("edit, msg", [
    (lambda g: g["records"][0].update(status="done"), "status must be one of"),
    (lambda g: g["records"][0].update(status="completed", completion_date=None), "needs a completion_date"),
    (lambda g: g["records"][0].update(category="other"), "category must be one of"),
    (lambda g: g["records"][0]["source"].update(url="http://x.org"), "https://"),
    (lambda g: g["records"][0]["source"].update(published="April 2026"), "YYYY-MM-DD"),
    (lambda g: g["records"][0].pop("unverified"), "missing 'unverified'"),
    (lambda g: g["records"][1].update(id=g["records"][0]["id"]), "duplicate id"),
    (lambda g: g["actions"][0]["basis"].append({"source": "VAL-01"}), "is not a record of locality"),
    (lambda g: g["actions"][0]["basis"].append({"data": "shortage"}), "unknown data key"),
    (lambda g: g["actions"][0]["basis"].append({"note": "x"}), "needs 'source', 'data' or 'scenario'"),
    (lambda g: g["actions"][0].update(locality="XYZ"), "unknown locality"),
])
def test_check_catches_bad_edits(edit, msg):
    g = copy.deepcopy(REG)
    edit(g)
    assert any(msg in p for p in ev.check(g)), ev.check(g)
