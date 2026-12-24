"""Fail-closed research classification; no automatic promotion to tested mechanism."""
from __future__ import annotations

from collections.abc import Mapping

CLASSES = frozenset({"primary_fact", "project_analogy", "hypothesis", "tested_mechanism"})

def validate_research_intake(item: Mapping[str, object]) -> dict[str, object]:
    kind = item.get("classification")
    if kind not in CLASSES:
        raise ValueError("INVALID_RESEARCH_CLASSIFICATION")
    source = item.get("source")
    if kind in {"primary_fact", "tested_mechanism"} and not (
        isinstance(source, str) and source.strip()
    ):
        raise ValueError("PRIMARY_SOURCE_REQUIRED")
    if kind == "tested_mechanism":
        evidence = item.get("independent_test")
        if not isinstance(evidence, Mapping) or not all(
            isinstance(evidence.get(key), str) and evidence.get(key).strip()
            for key in ("commit_sha", "test_id", "result_artifact_sha256")
        ):
            raise ValueError("INDEPENDENT_TEST_EVIDENCE_REQUIRED")
        if evidence.get("verdict") != "PASS":
            raise ValueError("INDEPENDENT_TEST_NOT_PASSED")
    return {"classification": kind, "admitted_for_research": True,
            "training_authorized": False, "mechanism_promoted": False}
