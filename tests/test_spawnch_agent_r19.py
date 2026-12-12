import pathlib,sys,unittest
import numpy as np
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"research/spawnch"))
from agent_intellectual_evolution_r19 import Policy,ACTIONS,sha
class PolicyTest(unittest.TestCase):
    def test_parameters(self):
        p=Policy(1);self.assertEqual(sum(np.array(v).size for v in p.weights().values()),101)
    def test_update(self):
        p=Policy(1);x=np.array([1.,0.,0.,1.,1.,0.]);h=sha(p.weights())
        old=abs(p.values(x)[1][0]-1.)
        p.update(x,0,1.)
        self.assertNotEqual(sha(p.weights()),h);self.assertLess(abs(p.values(x)[1][0]-1.),old)
    def test_action_scope(self):
        p=Policy(1);self.assertTrue(all(0<=p.choose(np.ones(6))<len(ACTIONS) for _ in range(100)))
    def test_reproducible_init(self):self.assertEqual(Policy(42).weights(),Policy(42).weights())
if __name__=="__main__":unittest.main()
