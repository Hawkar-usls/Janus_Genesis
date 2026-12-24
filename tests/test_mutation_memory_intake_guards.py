from __future__ import annotations
import json
import multiprocessing
from pathlib import Path
import pytest
from janus_genesis.bidirectional_fitness import MutationMemory, MutationExperimentRecord
from janus_genesis.research_intake import validate_research_intake

def record(i):
    return MutationExperimentRecord(
        baseline_fingerprint=f"base-{i}", contract_fingerprint="contract",
        load_fingerprint="load", mutation_operator="operator",
        region_descriptor="region", evidence={}, evaluation={}, outcome="OBSERVED",
    )

def writer(path, start, count):
    memory = MutationMemory(Path(path))
    for i in range(start, start + count):
        memory.append(record(i))

def test_corrupt_jsonl_rejected_without_rewrite(tmp_path):
    path = tmp_path / "memory.jsonl"
    path.write_text('{"broken":\n')
    before = path.read_bytes()
    with pytest.raises(ValueError):
        MutationMemory(path).append(record(1))
    assert path.read_bytes() == before

def test_truncated_valid_json_rejected(tmp_path):
    path = tmp_path / "memory.jsonl"
    path.write_text(json.dumps(record(1).to_dict()))
    with pytest.raises(ValueError, match="Truncated"):
        list(MutationMemory(path).iter_records())

def test_parallel_writers_preserve_all_records(tmp_path):
    path = tmp_path / "memory.jsonl"
    processes = [
        multiprocessing.Process(target=writer, args=(str(path), n * 10, 10))
        for n in range(3)
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join(20)
        assert process.exitcode == 0
    rows = list(MutationMemory(path).iter_records())
    assert len(rows) == 30
    assert len({r.baseline_fingerprint for r in rows}) == 30

@pytest.mark.parametrize("item", [
    {"classification": "primary_fact"},
    {"classification": "tested_mechanism", "source": "paper"},
    {"classification": "tested_mechanism", "source": "paper",
     "independent_test": {"commit_sha": "a", "test_id": "b",
                          "result_artifact_sha256": "c", "verdict": "FAIL"}},
    {"classification": "unclassified", "source": "paper"},
])
def test_intake_rejects_unproven_claims(item):
    with pytest.raises(ValueError):
        validate_research_intake(item)

def test_analogy_does_not_authorize_training():
    result = validate_research_intake({"classification": "project_analogy"})
    assert result["training_authorized"] is False
    assert result["mechanism_promoted"] is False
