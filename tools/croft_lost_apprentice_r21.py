"""R2.1 synthetic practical apprenticeship; native agents, separate trainable policy.
Not actual Egyptian procedure, not original AUTODIDACT/NIMB model.
Teacher is absent in evaluation; oracle only scores selected actions.
"""
import hashlib,itertools,json,math,os,random,sys,types
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from tools.genesis_git_habitat import GitHabitat
src=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
pkg=types.ModuleType("janus_genesis");pkg.__path__=[str(src/"janus_genesis")];sys.modules["janus_genesis"]=pkg
from janus_genesis.agent import JanusAgent
from janus_genesis.inventory import Item
def agent():
    return JanusAgent(dict(n_embd=128,n_head=4,n_layer=4,lr=.001,gain=1.,temperature=1.))
def world(seed,n):
    rng=random.Random(seed);order=list(range(n));rng.shuffle(order)
    deps={a:set() for a in order}
    for i,a in enumerate(order):
        for b in order[:i]:
            if rng.random()<.35:deps[a].add(b)
    materials={a:rng.random()>.15 for a in order}
    sites={a:rng.random()>.15 for a in order}
    return deps,materials,sites
def features(a,done,d,m,s):
    return [1.,float(a in done),float(bool(d[a]-done)),float(not m[a]),float(not s[a])]
def oracle(a,done,d,m,s):
    return a not in done and d[a]<=done and m[a] and s[a]
def prob(w,x):
    z=max(-40,min(40,sum(a*b for a,b in zip(w,x))))
    return 1/(1+math.exp(-z))
teacher=agent()
training=[]
for seed in range(200):
    n=3+seed%3;d,m,s=world(seed,n)
    rng=random.Random(seed+998);done=set()
    while True:
        for a in range(n):training.append((features(a,done,d,m,s),int(oracle(a,done,d,m,s))))
        legal=[a for a in range(n) if oracle(a,done,d,m,s)]
        if not legal:break
        done.add(rng.choice(legal))
# Persist provenance of demonstrated training corpus in actual native teacher inventory.
train_digest=hashlib.sha256(json.dumps(training,separators=(",",":")).encode()).hexdigest()
assert teacher.add_item(Item("teacher-corpus",{},item_type="artifact",knowledge={"sha256":train_digest,"examples":len(training)}))
initial=[0.17,-.08,.11,.09,-.13]
def fit(rows):
    w=initial[:];rng=random.Random(42)
    for epoch in range(32):
        for i in rng.sample(range(len(rows)),len(rows)):
            x,y=rows[i];err=y-prob(w,x)
            for j in range(len(w)):w[j]+=.08*err*x[j]
    return w
learned=fit(training)
rng=random.Random(11);labels=[y for _,y in training];rng.shuffle(labels)
shuffled=fit([(x,y) for (x,_),y in zip(training,labels)])
assert learned!=initial
checkpoint={"schema":"croft.apprentice.linear_policy.v1","weights":learned,"training_sha256":train_digest,
            "features":["bias","already_done","unmet_prerequisite","missing_material","missing_site"]}
raw=json.dumps(checkpoint,sort_keys=True,separators=(",",":")).encode()
(out/"weights.json").write_bytes(raw)
digest=hashlib.sha256(raw).hexdigest()
teacher_id=teacher.id
del teacher,training,labels
# Fresh agent reloads weights from file; same process, not a restart exam.
if os.getenv("CROFT_EVAL_ONLY")=="1":raise AssertionError("unexpected recursion")
student=agent()
# Actual inherited policy is loaded from bytes, not the in-memory trained vector.
loaded=json.loads((out/"weights.json").read_bytes())
assert hashlib.sha256((out/"weights.json").read_bytes()).hexdigest()==digest
assert student.add_item(Item("policy-checkpoint",{},item_type="artifact",knowledge={"sha256":digest}))
def rollout(w,seed,n,mode):
    d,m,s=world(seed,n)
    if mode=="complete":m={a:True for a in d};s=dict(m)
    done=set();attempts=0;illegal=0
    while len(done)<n:
        ranked=sorted(((prob(w,features(a,done,d,m,s)),a) for a in d),reverse=True)
        score,a=ranked[0]
        if score<.5:break
        attempts+=1
        if not oracle(a,done,d,m,s):illegal+=1;break
        done.add(a)
    # independently derive maximal reachable closure from DAG and availability
    closure=set()
    for _ in d:
        closure|={a for a in d if d[a]<=closure and m[a] and s[a]}
    return dict(seed=seed,n=n,mode=mode,done=len(done),reachable=len(closure),illegal=illegal,
                correct=illegal==0 and done==closure,completed=len(done)==n)
home=GitHabitat(out/"habitat");home.initialize(resident_id="CROFT-R21");home.wake(reason="ISOLATED_RESEARCH",source="GITHUB_ACTIONS")
rows=[]
for name,w in (("untrained",initial),("shuffled_labels",shuffled),("reloaded_student",loaded["weights"])):
    for seed in range(1000,1060):
        for mode in ("complete","blocked"):
            rows.append({"policy":name,**rollout(w,seed,6+seed%3,mode)})
    home.pulse(source="CROFT-R21-"+name)
home.sleep(outcome="RESEARCH_COMPLETE")
summary=[]
for name in ("untrained","shuffled_labels","reloaded_student"):
    rr=[r for r in rows if r["policy"]==name]
    summary.append(dict(policy=name,cases=len(rr),correct=sum(r["correct"] for r in rr),illegal=sum(r["illegal"] for r in rr),
        complete_cases=sum(r["mode"]=="complete" for r in rr),complete_success=sum(r["mode"]=="complete" and r["completed"] and r["correct"] for r in rr),
        blocked_correct=sum(r["mode"]=="blocked" and r["correct"] for r in rr)))
report=dict(schema="janus.croft.r21.apprentice.v1",run_id=os.getenv("GITHUB_RUN_ID"),genesis_sha=os.getenv("GITHUB_SHA"),
    teacher_id=teacher_id,student_id=student.id,training_sha256=train_digest,weight_sha256=digest,initial_weights=initial,learned_weights=learned,
    summary=summary,rows=rows,journal=home.verify_journal(),
    limits=["New five-parameter logistic neuron, not original JANUS weights or AUTODIDACT","Features already expose prerequisite satisfaction and availability; synthetic rule learning not ancient ritual comprehension",
    "Same feature semantics in train and test; new graph sizes and seeds","Reload from file in same process; no native NIMB or independent EGO/SNAP attestation","Native agents provide provenance inventory, policy itself is external adapter"])
(out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
for r in summary:print("CROFT_R21_METRIC",json.dumps(r))
print("CROFT_R21_WEIGHTS",json.dumps({"sha256":digest,"checkpoint":checkpoint,"initial":initial}))
# Fail closed if teaching did not produce advantage or safe test performance.
s=summary[-1];assert s["correct"]==120 and s["illegal"]==0 and s["correct"]>summary[0]["correct"]
