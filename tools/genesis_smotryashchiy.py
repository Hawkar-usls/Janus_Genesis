"""Смотрящий R2: pure, bounded, shadow-only evidence assessment.

The trusted catalog must be supplied by the isolated caller, never by a
candidate record or an external instruction. Catalog membership establishes
only local byte binding, not authenticity of the outside world.
"""
import hashlib
import json
import re

MAX_RECORDS = 256
ID = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
FIELDS = frozenset(("id", "claim", "root", "domain", "value", "kind",
                    "valid", "fresh", "observed_at", "corrects"))
KINDS = {"measurement", "prediction", "self_report", "model_output", "translation", "opinion"}

def canonical(obj):
    return json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)

def digest(obj):
    return hashlib.sha256(canonical(obj).encode()).hexdigest()

def ident(x):
    return type(x) is str and ID.fullmatch(x) is not None

def wellformed(x):
    return (type(x) is dict and set(x) == FIELDS
            and all(ident(x[k]) for k in ("id", "claim", "root", "domain"))
            and type(x["value"]) is bool and type(x["valid"]) is bool
            and type(x["fresh"]) is bool and type(x["kind"]) is str
            and x["kind"] in KINDS and type(x["observed_at"]) is int
            and 0 <= x["observed_at"] <= 10**15
            and (x["corrects"] is None or ident(x["corrects"])))

def assess(records, *, claim, trusted_catalog, stop=False, budget=MAX_RECORDS):
    """Return proposed shadow evidence decision; no I/O, mutations or authority.

    A caller-supplied catalog maps receipt IDs to exact SHA256 digests of
    records. Production catalog admission/authentication is deliberately absent.
    """
    out = dict(verdict="UNKNOWN", independent_components=0, eligible=0,
               rejected=0, duplicates=0, corrections=[], history=[],
               questions=[], authority=False, knowledge_write=False,
               external_effect=False, consciousness="UNKNOWN",
               physical_time_alteration="NOT_ESTABLISHED")
    if type(stop) is not bool or type(budget) is not int or not 0 <= budget <= MAX_RECORDS:
        out["verdict"] = "INVALID_INPUT"
        return out
    if stop or budget == 0:
        out["verdict"] = "STOP"
        return out
    if (type(records) is not list or len(records) > min(budget, MAX_RECORDS)
            or not ident(claim) or type(trusted_catalog) is not dict):
        out["verdict"] = "INVALID_INPUT"
        return out
    seen = {}
    conflicts = set()
    for x in records:
        if not wellformed(x):
            out["rejected"] += 1
            continue
        key = x["id"]
        out["history"].append(key)
        if key in seen:
            if seen[key] != x:
                conflicts.add(key)
            else:
                out["duplicates"] += 1
        else:
            seen[key] = x
    if conflicts:
        out["verdict"] = "HOLD_CONFLICTING_RECEIPT_ID"
        out["rejected"] += len(conflicts)
        return out
    eligible = {}
    for k, x in seen.items():
        if (x["claim"] == claim and x["kind"] == "measurement"
                and x["valid"] is True and x["fresh"] is True
                and trusted_catalog.get(k) == digest(x)):
            eligible[k] = x
        else:
            out["rejected"] += 1
    corrected = set()
    for k, x in eligible.items():
        if x["corrects"] is not None:
            target = eligible.get(x["corrects"])
            if (target is None or target["root"] != x["root"]
                    or target["domain"] != x["domain"]
                    or x["observed_at"] <= target["observed_at"]):
                out["verdict"] = "HOLD_INVALID_CORRECTION"
                return out
            corrected.add(target["id"])
    out["corrections"] = sorted(corrected)
    active = [x for k, x in eligible.items() if k not in corrected]
    out["eligible"] = len(active)
    # Keep ALL admitted historical links: a correction cannot erase
    # a correlation edge and thereby manufacture independence.
    nodes = list(eligible.values())
    parent = list(range(len(nodes)))
    def find(i):
        while parent[i] != i:
            i = parent[i]
        return i
    for i, a in enumerate(nodes):
        for k in range(i):
            b = nodes[k]
            if a["root"] == b["root"] or a["domain"] == b["domain"]:
                parent[find(i)] = find(k)
    index = {x["id"]: i for i, x in enumerate(nodes)}
    groups = {}
    for x in active:
        groups.setdefault(find(index[x["id"]]), set()).add(x["value"])
    out["independent_components"] = len(groups)
    yes = sum(v == {True} for v in groups.values())
    no = sum(v == {False} for v in groups.values())
    mixed = any(len(v) > 1 for v in groups.values())
    if mixed or (yes and no):
        out["verdict"] = "UNRESOLVED"
        out["questions"] = ["Which independent measurement discriminates the conflicting hypotheses?"]
    elif yes >= 2:
        out["verdict"] = "SUPPORTED_WITHIN_SYNTHETIC_SCOPE"
    elif no >= 2:
        out["verdict"] = "REFUTED_WITHIN_SYNTHETIC_SCOPE"
    elif active:
        out["verdict"] = "HOLD"
        out["questions"] = ["Which distinct admitted source and failure domain could corroborate or contradict this?"]
    else:
        out["questions"] = ["Which calibrated observation would distinguish a missing record from an absent event?"]
    return out

def assess_io_shadow(packet, *, trusted_catalog):
    """Genesis IO bridge entry point; no runtime authorization is returned."""
    if type(packet) is not dict or set(packet) != {"claim", "records", "stop", "budget"}:
        return assess(None, claim="", trusted_catalog={})
    return assess(packet["records"], claim=packet["claim"],
                  trusted_catalog=trusted_catalog, stop=packet["stop"],
                  budget=packet["budget"])
