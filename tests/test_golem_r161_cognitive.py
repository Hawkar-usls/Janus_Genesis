import unittest
from golem_r161_cognitive import read_cases,public_cases,local_baseline,score
class Exam(unittest.TestCase):
    def test_egress(self):
        c=read_cases();self.assertEqual(len(c),8);self.assertTrue(all(set(x)=={"id","query","passages"} for x in public_cases(c)))
    def test_baseline(self):
        c=read_cases();self.assertEqual(set(local_baseline(c)),{x["id"] for x in c})
    def test_score(self):
        c=read_cases();b=local_baseline(c);s=score(c,b,{x["id"]:x["answer"] for x in c})
        self.assertEqual(s["external_correct"],8);self.assertEqual(s["wins"],8-s["baseline_correct"]);self.assertFalse(s["independent_exam"])
    def test_invalid(self):
        with self.assertRaises(ValueError):score(read_cases(),{},{"Q1":"A"})
