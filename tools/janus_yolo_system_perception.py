"""Read-only system perception adapter for JANUS YOLO.

Consumes independently collected, provenance-bound system events; never
changes GitHub, authorizes learning, or treats model scores as integrity proof.
"""
from __future__ import annotations
import hashlib
import json
from collections import defaultdict
from pathlib import Path

KINDS = frozenset({"commit", "workflow", "receipt", "agent", "model", "registry"})
def _canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

def inspect_events(events):
    if not isinstance(events, list):
        raise ValueError("EVENTS_NOT_LIST")
    seen = set()
    by_kind = defaultdict(int)
    by_source = defaultdict(int)
    defects = []
    for i, event in enumerate(events):
        if not isinstance(event, dict):
            defects.append({"index": i, "reason": "INVALID_EVENT"})
            continue
        kind, source, identity, sha = (event.get(k) for k in ("kind", "source", "identity", "sha256"))
        if kind not in KINDS or not isinstance(source, str) or not source.strip() or not isinstance(identity, str) or not identity.strip():
            defects.append({"index": i, "reason": "MISSING_IDENTITY_OR_SOURCE"})
            continue
        if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha):
            defects.append({"index": i, "reason": "INVALID_ARTIFACT_SHA256"})
            continue
        key = (source, identity)
        if key in seen:
            defects.append({"index": i, "reason": "DUPLICATE_IDENTITY"})
            continue
        seen.add(key)
        by_kind[kind] += 1
        by_source[source] += 1
    return {"schema": "janus.yolo.system_perception.v1",
            "verdict": "HOLD" if defects or not events else "OBSERVED_NOT_ATTESTED",
            "authority": "READ_ONLY_ADVISORY",
            "training_authorized": False,
            "event_count": len(events),
            "kind_counts": dict(sorted(by_kind.items())),
            "source_counts": dict(sorted(by_source.items())),
            "defects": defects,
            "events_sha256": hashlib.sha256(_canonical(events)).hexdigest()}

def inspect_file(path):
    return inspect_events(json.loads(Path(path).read_text(encoding="utf-8")))
