import unittest
from tools.janus_yolo_cv_research import box_iou, greedy_nms, precision_recall, RESEARCH_TRANSFER

class YOLOCVResearchTests(unittest.TestCase):
    def test_iou_identical_and_disjoint(self):
        assert box_iou((0,0,2,2),(0,0,2,2)) == 1
        assert box_iou((0,0,1,1),(2,2,3,3)) == 0

    def test_iou_partial_overlap(self):
        assert abs(box_iou((0,0,2,2),(1,1,3,3)) - (1/7)) < 1e-12

    def test_invalid_box_rejected(self):
        with self.assertRaises(ValueError):
            box_iou((0,0,0,1),(0,0,1,1))

    def test_class_aware_nms_and_tie_order(self):
        detections = [
            {"box": [0,0,2,2], "score": 0.9, "class_id": 1},
            {"box": [0,0,2,2], "score": 0.9, "class_id": 1},
            {"box": [0,0,2,2], "score": 0.8, "class_id": 2},
        ]
        assert greedy_nms(detections) == [detections[0], detections[2]]

    def test_nonfinite_confidence_rejected(self):
        with self.assertRaises(ValueError):
            greedy_nms([{"box": [0,0,1,1], "score": float("nan"), "class_id": 1}])

    def test_precision_recall(self):
        assert precision_recall(8,2,2) == {"precision": 0.8, "recall": 0.8}

    def test_cv_analogy_cannot_authorize_integrity(self):
        assert RESEARCH_TRANSFER["classification"] == "project_analogy"
        assert RESEARCH_TRANSFER["may_override_integrity_gate"] is False
        assert RESEARCH_TRANSFER["verified_mechanism"] is False
