#!/usr/bin/env python3
"""JANUS YOLO: fail-closed, read-only integrity preflight.

Inputs are evidence supplied by an independent discovery step. YOLO does not
pretend that a filename search proves absence of a historical implementation.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path

REQUIRED = ("base_sha", "head_sha", "scope", "existing_mechanisms",
            "historical_fixes", "active_consumers", "proposed_changes",
            "independent_tests")
SHA_KEYS = ("base_sha", "head_sha")

def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()

def evaluate(evidence):
    reasons = []
    for key in REQUIRED:
        if key not in evidence:
            reasons.append("MISSING_" + key.upper())
    for key in SHA_KEYS:
        value = evidence.get(key)
        if not isinstance(value, str) or len(value) != 40 or any(c not in "0123456789abcdef" for c in value):
            reasons.append("INVALID_" + key.upper())
    for key in ("existing_mechanisms", "historical_fixes", "active_consumers",
                "proposed_changes", "independent_tests"):
        if key in evidence and not isinstance(evidence[key], list):
            reasons.append("INVALID_" + key.upper())
    if not isinstance(evidence.get("scope"), str) or not evidence.get("scope", "").strip():
        reasons.append("INVALID_SCOPE")
    if evidence.get("discovery_complete") is not True:
        reasons.append("DISCOVERY_NOT_ATTESTED")
    if evidence.get("integrity_verified") is not True:
        reasons.append("INTEGRITY_NOT_VERIFIED")
    if evidence.get("historical_fix_reviewed") is not True:
        reasons.append("HISTORY_NOT_REVIEWED")
    if evidence.get("consumer_reviewed") is not True:
        reasons.append("CONSUMER_NOT_REVIEWED")
    if evidence.get("minimum_change_verified") is not True:
        reasons.append("MINIMALITY_NOT_VERIFIED")
    if evidence.get("independent_tests_passed") is not True:
        reasons.append("INDEPENDENT_TESTS_NOT_PASSED")
    if not evidence.get("independent_tests"):
        reasons.append("NO_INDEPENDENT_TESTS")
    if evidence.get("base_sha") == evidence.get("head_sha"):
        reasons.append("NO_CHANGE_TO_ATTEST")
    return sorted(set(reasons))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", required=True)
    parser.add_argument("--receipt", required=True)
    args = parser.parse_args()
    try:
        evidence = json.loads(Path(args.evidence).read_text(encoding="utf-8"))
        if not isinstance(evidence, dict):
            raise ValueError("EVIDENCE_NOT_OBJECT")
        reasons = evaluate(evidence)
        digest = hashlib.sha256(canonical(evidence)).hexdigest()
    except (OSError, ValueError, TypeError) as exc:
        reasons = ["EVIDENCE_UNREADABLE_OR_INVALID"]
        digest = None
    receipt = {"protocol": "JANUS_YOLO_PREFLIGHT_V1",
               "verdict": "PASS" if not reasons else "HOLD",
               "reasons": reasons, "evidence_sha256": digest,
               "authority": "INTEGRATION_PRECHECK_ONLY",
               "training_authorized": False}
    receipt["receipt_sha256"] = hashlib.sha256(canonical(receipt)).hexdigest()
    output = Path(args.receipt)
    output.parent.mkdir(parents=True, exist_ok=True)
    tmp = output.with_suffix(output.suffix + ".tmp")
    tmp.write_bytes(canonical(receipt) + b"\n")
    os.replace(tmp, output)
    print(json.dumps(receipt, sort_keys=True))
    return 0 if not reasons else 1

if __name__ == "__main__":
    raise SystemExit(main())
