"""YOLO computer-vision research transfer: pure math, no model or trust bypass.

This module does not inspect repository integrity. Its scores are advisory and
cannot replace Git history, source provenance, independent tests, or YOLO preflight.
"""
from __future__ import annotations
import math

def _finite(value):
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("NON_FINITE")
    return number

def box_iou(a, b):
    """Intersection over union for [x1,y1,x2,y2] boxes."""
    if len(a) != 4 or len(b) != 4:
        raise ValueError("BOX_DIMENSIONS")
    ax1, ay1, ax2, ay2 = map(_finite, a)
    bx1, by1, bx2, by2 = map(_finite, b)
    if ax2 <= ax1 or ay2 <= ay1 or bx2 <= bx1 or by2 <= by1:
        raise ValueError("DEGENERATE_BOX")
    w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    h = max(0.0, min(ay2, by2) - max(ay1, by1))
    intersection = w * h
    union = (ax2-ax1)*(ay2-ay1) + (bx2-bx1)*(by2-by1) - intersection
    return intersection / union

def greedy_nms(detections, iou_threshold=0.5):
    """Class-aware greedy NMS. Input: {box, score, class_id} dictionaries."""
    threshold = _finite(iou_threshold)
    if not 0 <= threshold <= 1:
        raise ValueError("INVALID_THRESHOLD")
    indexed = []
    for index, detection in enumerate(detections):
        score = _finite(detection["score"])
        if not 0 <= score <= 1:
            raise ValueError("INVALID_SCORE")
        box_iou(detection["box"], detection["box"])
        indexed.append((index, detection, score))
    indexed.sort(key=lambda item: (-item[2], item[0]))
    kept = []
    for index, item, score in indexed:
        if any(item["class_id"] == prior["class_id"] and
               box_iou(item["box"], prior["box"]) > threshold
               for prior in kept):
            continue
        kept.append(item)
    return kept

def precision_recall(tp, fp, fn):
    """Detection metrics for a specified matching rule and IoU threshold."""
    if any(type(x) is not int or x < 0 for x in (tp, fp, fn)):
        raise ValueError("INVALID_COUNT")
    return {"precision": tp / (tp + fp) if tp + fp else 0.0,
            "recall": tp / (tp + fn) if tp + fn else 0.0}

RESEARCH_TRANSFER = {
    "origin": "You Only Look Once (object detection)",
    "target": "JANUS YOLO (integrity preflight)",
    "classification": "project_analogy",
    "hypothesis": "single-pass multi-scale evidence inspection may reduce preflight latency",
    "verified_mechanism": False,
    "authority": "ADVISORY_ONLY",
    "may_override_integrity_gate": False,
    "sources": [
        "https://arxiv.org/abs/1506.02640",
        "https://docs.ultralytics.com/guides/yolo-architecture/",
        "https://docs.ultralytics.com/models/",
    ],
}
