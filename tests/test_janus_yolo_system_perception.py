from tools.janus_yolo_system_perception import inspect_events

def test_missing_events_hold():
    assert inspect_events([])["verdict"] == "HOLD"

def test_missing_hash_hold():
    result = inspect_events([{"kind": "workflow", "source": "actions", "identity": "run-1"}])
    assert result["verdict"] == "HOLD"
    assert result["defects"][0]["reason"] == "INVALID_ARTIFACT_SHA256"

def test_duplicate_identity_hold():
    e = {"kind": "receipt", "source": "registry", "identity": "r1", "sha256": "a"*64}
    assert inspect_events([e, e])["defects"][0]["reason"] == "DUPLICATE_IDENTITY"

def test_valid_event_is_observation_only():
    e = {"kind": "model", "source": "github", "identity": "g66", "sha256": "b"*64}
    r = inspect_events([e])
    assert r["verdict"] == "OBSERVED_NOT_ATTESTED"
    assert r["training_authorized"] is False
    assert r["kind_counts"] == {"model": 1}
