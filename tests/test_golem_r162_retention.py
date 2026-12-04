import json,unittest
from golem_r162_retention import FIXTURE,predict,score,no_labels
class RetentionExam(unittest.TestCase):
    def setUp(self):self.data=json.loads(FIXTURE.read_text())
    def test_training_and_holdout_disjoint(self):
        self.assertFalse({x["id"] for x in self.data["training"]}&{x["id"] for x in self.data["holdout"]})
    def test_labels_excluded(self):
        self.assertTrue(all("label" not in x for x in no_labels(self.data["holdout"])))
    def test_decline_is_not_proof(self):
        self.assertEqual(predict("evidence_first",{"audited_counted_artificial_clients":False,"unexplained_session_pattern":False,"npc_reports":True,"drop_pct":99}),"INSUFFICIENT")
    def test_audited_evidence(self):
        self.assertEqual(predict("evidence_first",{"audited_counted_artificial_clients":True,"unexplained_session_pattern":False,"npc_reports":False,"drop_pct":0}),"CONFIRMED")
    def test_unknown_rule(self):
        with self.assertRaises(ValueError):predict("unknown",{})
    def test_invalid_answers(self):
        with self.assertRaises(ValueError):score(self.data["holdout"],{})
    def test_offline_candidate(self):
        rows=self.data["holdout"]
        a=score(rows,{r["id"]:predict("decline_first",r) for r in rows})
        b=score(rows,{r["id"]:predict("evidence_first",r) for r in rows})
        print("GOLEM_R162_OFFLINE "+json.dumps({"heuristic":a,"authored_rule":b,"learned_from_external":False,"independent_exam":False},sort_keys=True))
        self.assertEqual(b["correct"],12)
        self.assertEqual(b["false_confirmed"],0)
