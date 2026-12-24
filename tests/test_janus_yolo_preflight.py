import json
import subprocess
import sys
from pathlib import Path

from tools.janus_yolo_preflight import evaluate, canonical
import hashlib

BASE = {"base_sha": "a"*40, "head_sha": "b"*40,
        "scope": "src", "existing_mechanisms": [], "historical_fixes": [],
        "active_consumers": [], "proposed_changes": ["repair"],
        "independent_tests": ["independent-run-1"],
        "discovery_complete": True, "integrity_verified": True,
        "historical_fix_reviewed": True, "consumer_reviewed": True,
        "minimum_change_verified": True, "independent_tests_passed": True}

def test_complete_evidence_passes():
    assert evaluate(BASE) == []

def test_missing_discovery_blocks():
    assert "DISCOVERY_NOT_ATTESTED" in evaluate({**BASE, "discovery_complete": False})

def test_history_and_consumer_required():
    reasons = evaluate({**BASE, "historical_fix_reviewed": False,
                        "consumer_reviewed": False})
    assert "HISTORY_NOT_REVIEWED" in reasons
    assert "CONSUMER_NOT_REVIEWED" in reasons

def test_no_independent_tests_blocks():
    assert "NO_INDEPENDENT_TESTS" in evaluate({**BASE, "independent_tests": []})

def test_same_sha_blocks():
    assert "NO_CHANGE_TO_ATTEST" in evaluate({**BASE, "head_sha": "a"*40})

def test_cli_writes_hold_receipt(tmp_path):
    evidence = tmp_path / "evidence.json"
    receipt = tmp_path / "receipt.json"
    evidence.write_text(json.dumps({"scope": "x"}))
    result = subprocess.run([sys.executable, "-m", "tools.janus_yolo_preflight",
                             "--evidence", str(evidence), "--receipt", str(receipt)],
                            capture_output=True, text=True)
    assert result.returncode == 1
    data = json.loads(receipt.read_text())
    assert data["verdict"] == "HOLD"
    assert data["training_authorized"] is False
    sha = data.pop("receipt_sha256")
    assert hashlib.sha256(canonical(data)).hexdigest() == sha
