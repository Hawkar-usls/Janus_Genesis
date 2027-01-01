"""Exact source inventory for research tools shared by both Armor audits.

The five reviewed Git blobs have one direct process call each. A changed
file, path or primitive needs a new review. These labels confer no rights.
"""
from __future__ import annotations

import hashlib


# repo-relative path -> (Git blob id, observed primitive, inventory label)
REVIEWED = {
    "tools/third_wish_chronos_timestamp_forensics_r1.py": (
        "4e81852e1c33d6992166586c1ade9a64dbcf04a3", "urllib.request.urlopen",
        "READ_ONLY_GITHUB_ACTIONS_TIMESTAMP_FORENSICS_NOT_ARMOR_ADMITTED",
    ),
    "tools/third_wish_chronos_independent_exam_r1.py": (
        "6641345315125c44e590b7e8cd7a403ead1cfc94", "urllib.request.urlopen",
        "READ_ONLY_GITHUB_ACTIONS_TEMPORAL_EXAM_NOT_ARMOR_ADMITTED",
    ),
    "research/nimb_neural_population/river-r12a/48758456542/recovery-code/experiments/ocean_transformer/meta_next_train.py": (
        "b78ae9b1d47e27cba13d0583a45a5160f8724e3f", "subprocess.run",
        "ARCHIVED_RIVER_TRAINING_GIT_CLONE_AND_HISTORY_NOT_ARMOR_ADMITTED",
    ),
    "tools/osiris_dqn_inspection_r1.py": (
        "80092ed666f936c8ec5a1d602f6d030588b67185", "subprocess.run",
        "OSIRIS_GH_API_GET_COMMIT_OR_CONTENT_INSPECTION_NOT_ARMOR_ADMITTED",
    ),
    "tools/osiris_neural_native_link_r2a.py": (
        "57c43126b104fd61ff231075b63709cbef849a40", "subprocess.check_output",
        "OSIRIS_LOCAL_GIT_HEAD_INSPECTION_NOT_ARMOR_ADMITTED",
    ),
    "tools/population_knowledge_r74.py": (
        "02025bc8cb2fb938b8983f2176fdf4c798f7b468", "subprocess.check_output",
        "R74_REGISTRY_LOCAL_GIT_HEAD_CHECK_NOT_ARMOR_ADMITTED",
    ),
    "tools/population_registry_habitat_r76.py": (
        "f474fea4dd11bab88c1e0ab9de11639b79eeeb05", "subprocess.check_output",
        "R76_LOCAL_GIT_TREE_AND_BLOB_READER_NOT_ARMOR_ADMITTED",
    ),
}


def reviewed_label(path: str, raw: bytes, call: str) -> str | None:
    record = REVIEWED.get(path)
    if not record or call != record[1]:
        return None
    header = f"blob {len(raw)}\0".encode("ascii")
    blob = hashlib.sha1(header + raw, usedforsecurity=False).hexdigest()
    return record[2] if blob == record[0] else None
