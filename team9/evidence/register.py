"""
register.py - Evidence register (evidence/register.json): the team's research file on recovery since 2021.

Not shown on the map (presented orally and in the policy brief). The register is edited by hand. This module loads and
validates it. It never moves, shrinks or re-scores the 2021 footprint, and attaches no record to a map position: records
are linked to their municipality only.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
REGISTER = HERE / "register.json"
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RECORD_FIELDS = ["id", "locality", "scope", "measure", "category", "status", "status_as_of", "description", "source",
                 "event_date", "completion_date", "checked", "establishes", "unverified"]
SOURCE_FIELDS = ["title", "publisher", "url", "published"]
ACTION_FIELDS = ["id", "locality", "kind", "finding", "basis", "action", "actor", "info_needed"]
DATA_KEYS = {"candidates", "documented_capacity", "exposure", "no_official_shelter_list", "not_mapped_note"}


def load(path=REGISTER):
    return json.loads(Path(path).read_text())


def _check_source(s, where):
    out = [f"{where}: source missing '{k}'" for k in SOURCE_FIELDS if k not in s]
    if not str(s.get("url", "")).startswith("https://"):
        out.append(f"{where}: source url must start with https://")
    if s.get("published") and not DATE.match(s["published"]):
        out.append(f"{where}: published must be YYYY-MM-DD or null")
    return out


def check(reg):
    """List of problems (empty = valid). Run on every build, so a bad edit stops map.py with a clear message."""
    out = []
    locs = {l["id"] for l in reg.get("localities", [])}
    ids = [r.get("id") for r in reg.get("records", [])] + [a.get("id") for a in reg.get("actions", [])]
    out += [f"duplicate id {i}" for i in {i for i in ids if ids.count(i) > 1}]
    for r in reg.get("records", []):
        w = r.get("id", "?")
        out += [f"{w}: missing '{k}'" for k in RECORD_FIELDS if k not in r]
        if r.get("locality") not in locs:
            out.append(f"{w}: unknown locality {r.get('locality')}")
        if r.get("status") not in reg["status_values"]:
            out.append(f"{w}: status must be one of {reg['status_values']}")
        if r.get("category") not in reg["category_values"]:
            out.append(f"{w}: category must be one of {reg['category_values']}")
        if not DATE.match(str(r.get("checked", ""))):
            out.append(f"{w}: checked must be YYYY-MM-DD")
        if r.get("status") == "completed" and not r.get("completion_date"):
            out.append(f"{w}: 'completed' needs a completion_date supported by the source")
        for s in [r.get("source", {})] + r.get("additional_sources", []):
            out += _check_source(s, w)
    recs = {r.get("id"): r.get("locality") for r in reg.get("records", [])}
    for a in reg.get("actions", []):
        w = a.get("id", "?")
        out += [f"{w}: missing '{k}'" for k in ACTION_FIELDS if k not in a]
        if a.get("locality") not in locs:
            out.append(f"{w}: unknown locality {a.get('locality')}")
        if a.get("kind") not in ("finding", "gap"):
            out.append(f"{w}: kind must be 'finding' or 'gap'")
        for b in a.get("basis", []):
            if "source" in b and recs.get(b["source"]) != a.get("locality"):
                out.append(f"{w}: basis source {b['source']} is not a record of locality {a.get('locality')}")
            if "data" in b and b["data"] not in DATA_KEYS:
                out.append(f"{w}: unknown data key {b['data']} (one of {sorted(DATA_KEYS)})")
            if not {"source", "data", "scenario"} & set(b):
                out.append(f"{w}: each basis item needs 'source', 'data' or 'scenario'")
    return out
