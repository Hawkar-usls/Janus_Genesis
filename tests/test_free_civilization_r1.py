import pathlib,sys,unittest,numpy as np
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"research/spawnch"))
from free_civilization_r1 import inherit,choose,ACTIONS
from agent_intellectual_evolution_r19 import Policy,sha
class CivilizationTests(unittest.TestCase):
    def test_inherit(self):
        w=Policy(1).weights();p=inherit(w,2)
        self.assertEqual(sha(w),sha({"w":p.w.tolist(),"b":p.b.tolist(),"v":p.v[:,:5].tolist(),"c":p.c[:5].tolist()}))
    def test_parameters(self):
        p=inherit(Policy(1).weights(),2)
        self.assertEqual(sum(np.array(v).size for v in p.weights().values()),155)
    def test_new_gradient(self):
        p=inherit(Policy(1).weights(),2);x=np.ones(6);old=sha(p.weights());p.update(x,10,1.)
        self.assertNotEqual(old,sha(p.weights()))
    def test_choices(self):
        p=inherit(Policy(1).weights(),2)
        self.assertTrue(all(0<=choose(p,np.ones(6))[0]<len(ACTIONS) for _ in range(100)))
if __name__=="__main__":unittest.main()
