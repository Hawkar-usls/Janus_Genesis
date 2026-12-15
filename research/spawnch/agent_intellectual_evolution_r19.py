"""Bounded free-choice Genesis laboratory, original JanusWorld / JanusAgent.
A local experimental neural action-value policy, not a replacement for Janus.
No external tools, arbitrary code, real money, deployment or self-replication.
Equal opportunity counts, fixed independent exams; all synthetic residents."""
import argparse, collections, copy, gzip, hashlib, json, os, pathlib, random, resource, sys, time, types
import numpy as np
N=64
ROUNDS=20
ACTIONS=("EXPLORE","EXPLOIT","MUTATE","OBSERVE","REST")
CONFIG=dict(n_embd=128,n_head=4,n_layer=4,lr=.001,gain=1.,temperature=1.)
PIN="996222e10ac7817e5580c8365d334de9722cc6ef"
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(x):return hashlib.sha256(canonical(x)).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
class Policy:
    def __init__(self,seed):
        r=np.random.default_rng(seed)
        self.w=r.normal(0,.1,(6,8));self.b=np.zeros(8)
        self.v=r.normal(0,.1,(8,5));self.c=np.zeros(5)
        self.rng=r;self.steps=0
    def values(self,x):
        h=np.tanh(x@self.w+self.b);return h,h@self.v+self.c
    def choose(self,x):
        _,q=self.values(x)
        return int(self.rng.integers(5)) if self.rng.random()<.15 else int(np.argmax(q))
    def update(self,x,k,reward):
        h,q=self.values(x);e=float(np.clip(q[k]-reward,-2,2))
        dh=e*self.v[:,k].copy()*(1-h*h)
        self.v[:,k]-=.035*e*h;self.c[k]-=.035*e
        self.w-=.035*np.outer(x,dh);self.b-=.035*dh
        self.steps+=1
    def weights(self):return {"w":self.w.tolist(),"b":self.b.tolist(),"v":self.v.tolist(),"c":self.c.tolist()}
def feature(a,t):
    return np.array([1.,min(1,len(a.config_memory)/20),float(a.score),
      float(a.needs.get("energy",1)),float(a.needs.get("hunger",1)),t/ROUNDS],dtype=float)
def task_for(NPTask,seed,n,m):
    r=random.Random(seed);w=[r.choice((False,True)) for _ in range(n)]
    t=NPTask.__new__(NPTask);t.n_vars=n;t.n_clauses=m;t.clauses=[]
    for _ in range(m):
        cl=[(v,r.choice((False,True))) for v in r.sample(range(1,n+1),3)]
        if not any(w[v-1]!=neg for v,neg in cl):
            v,_=cl[0];cl[0]=(v,not w[v-1])
        t.clauses.append(cl)
    return t
def solve(a,t):
    start=time.monotonic();ok,ans,_=a.solve_np_task(t,timeout=.008)
    good=bool(ans) and len(ans)==t.n_vars and all(any(ans[v-1]!=neg for v,neg in cl) for cl in t.clauses)
    require(not ok or good,"false SAT claim")
    return int(good),time.monotonic()-start,ans
def state(a):
    return {"uuid":a.id,"race":a.race,"profession":a.profession,"class":a.agent_class,"faction":a.faction,
      "belief":a.belief,"xp":a.exp,"level":a.level,"score":a.score,"gold":a.gold,"config":dict(a.base_config),
      "memory":len(a.config_memory),"sat_memory":len(a.sat_memory),"hypotheses":len(a.hypotheses),"needs":dict(a.needs)}
def exam(a,NPTask,index):
    # No update to real agent; each question starts at the same frozen state.
    results=[]
    for k in range(8):
        clone=copy.deepcopy(a);random.seed(19190000+index*100+k)
        n,m=(6,12) if k<4 else (10,38)
        t=task_for(NPTask,990000+index*100+k,n,m)
        good,sec,ans=solve(clone,t);results.append({"task":k,"n":n,"m":m,"verified":good})
    return results
def run(source,out):
    sys.path.insert(0,str(source))
    pkg=types.ModuleType("janus_genesis");pkg.__path__=[str(source/"janus_genesis")];sys.modules["janus_genesis"]=pkg
    from janus_genesis.world import JanusWorld
    from janus_genesis.agent import JanusAgent
    from janus_genesis.np_task import NPTask
    from janus_genesis.social_learning import SocialLearningEngine
    start=time.monotonic()
    def guard():
        require(time.monotonic()-start<100 and resource.getrusage(resource.RUSAGE_SELF).ru_maxrss<1024*1024,"resource budget")
    arms=[];head="0"*64;seq=0
    with gzip.open(out/"events.jsonl.gz","wt",encoding="utf-8") as log:
        def event(d):
            nonlocal head,seq
            seq+=1;body={"seq":seq,"parent_sha256":head,**d};head=sha(body)
            log.write(canonical(dict(body,sha256=head)).decode()+"\n")
        for mode in ("native","free"):
            random.seed(1919);np.random.seed(1919)
            world=JanusWorld(save_file=str(out/f"{mode}-world.json"),real_economy=None,hrain_daemon=None)
            world.raid_chance_override=0.;world.market_chance_override=0.
            social=SocialLearningEngine();agents=[world.spawn_agent(CONFIG.copy()) for _ in range(N)]
            require(len({a.id for a in agents})==N and all(type(a) is JanusAgent for a in agents),"native identity")
            initial=[state(a) for a in agents];before=[exam(a,NPTask,i) for i,a in enumerate(agents)]
            policies=[Policy(19000+i) for i in range(N)]
            weights_initial=[sha(p.weights()) for p in policies]
            count=collections.Counter();attempts=valid=0
            biographies=[{"index":i,"initial":initial[i],"exam_before":before[i],"choices":{},"training_attempts":0,"training_solved":0} for i in range(N)]
            for tick in range(ROUNDS):
                for i,a in enumerate(agents):
                    guard();random.seed(19200000+tick*N+i);p=policies[i];x=feature(a,tick)
                    native=a.decide_action()
                    k=p.choose(x) if mode=="free" else ACTIONS.index({"OPTIMIZE":"MUTATE","RANDOMIZE":"MUTATE","SEARCH_PROOF":"EXPLORE"}.get(native,native) if native in ("EXPLORE","EXPLOIT","OPTIMIZE","RANDOMIZE","SEARCH_PROOF") else "EXPLORE")
                    action=ACTIONS[k];prior=state(a);count[action]+=1
                    b=biographies[i];b["choices"][action]=b["choices"].get(action,0)+1
                    teacher=None;applied=False
                    if action=="MUTATE":
                        a.base_config=a.mutate_config();a._update_current_config();applied=True
                    elif action=="EXPLOIT" and a.config_memory:
                        a.base_config=max(a.config_memory,key=lambda e:e["score"])["config"].copy();a._update_current_config();applied=True
                    elif action=="OBSERVE":
                        old=social.select_with_trust;selected=[]
                        def capture(learner,others):
                            t=old(learner,others);selected.append(t.id if t is not None else None);return t
                        social.select_with_trust=capture
                        try:proposal=social.observe_and_learn(a,agents,world)
                        finally:social.select_with_trust=old
                        teacher=selected[-1] if selected else None
                        if proposal is not None:a.base_config=proposal;a._update_current_config();applied=True
                    good=None;seconds=0.;task=None;answer=None
                    if action!="REST":
                        n,m=(6,12) if tick%2==0 else (10,38)
                        seed=19100000+tick*N+i;task=task_for(NPTask,seed,n,m)
                        good,seconds,answer=solve(a,task);world.reward_agent(a,float(good))
                        attempts+=1;valid+=good;b["training_attempts"]+=1;b["training_solved"]+=good
                        if good:social.add_success(a)
                        reward=float(good)-.05
                    else:
                        # Rest is a decision to abstain; no fabricated solver success.
                        reward=0.
                    if mode=="free":p.update(x,k,reward)
                    event({"arm":mode,"tick":tick,"agent":a.id,"index":i,"native_suggestion":native,
                      "action":action,"reason":"local learned action value with exploration" if mode=="free" else "original rule decision, mapped to allowed action",
                      "teacher":teacher,"configuration_changed":applied,"verified_sat":good,"solver_seconds":seconds,
                      "task":None if task is None else {"seed":seed,"clauses":task.clauses,"assignment":answer},
                      "reward":reward,"before":prior,"after":state(a),"policy_sha256":sha(p.weights())})
                random.seed(19300000+tick);world.update()
            after=[exam(a,NPTask,i) for i,a in enumerate(agents)]
            for i,a in enumerate(agents):
                b=biographies[i];b["final"]=state(a);b["exam_after"]=after[i];b["policy_steps"]=policies[i].steps
                b["policy_weights"]=policies[i].weights();b["weights_changed"]=weights_initial[i]!=sha(b["policy_weights"])
                b["exam_score_before"]=sum(e["verified"] for e in before[i])/8
                b["exam_score_after"]=sum(e["verified"] for e in after[i])/8;b["official_gs"]=None
            with gzip.open(out/f"{mode}-biographies.jsonl.gz","wt",encoding="utf-8") as f:
                for b in biographies:f.write(canonical(b).decode()+"\n")
            world.save()
            require({r["id"] for r in json.loads((out/f"{mode}-world.json").read_bytes())["population"]}=={a.id for a in agents},"saved identities")
            arms.append({"arm":mode,"agents":N,"opportunities":N*ROUNDS,"choices":dict(count),"attempts":attempts,"verified":valid,
              "exam_before":sum(e["verified"] for row in before for e in row),"exam_after":sum(e["verified"] for row in after for e in row),
              "protected_before":sum(e["verified"] for row in before for e in row[:4]),"protected_after":sum(e["verified"] for row in after for e in row[:4]),
              "novel_before":sum(e["verified"] for row in before for e in row[4:]),"novel_after":sum(e["verified"] for row in after for e in row[4:]),
              "policy_gradient_updates":sum(p.steps for p in policies),"weights_changed_agents":sum(b["weights_changed"] for b in biographies),
              "top_exam_agents":[{"uuid":b["final"]["uuid"],"index":b["index"],"exam_score":b["exam_score_after"],"choices":b["choices"]} for b in sorted(biographies,key=lambda b:(-b["exam_score_after"],b["index"]))[:3]]})
    b,c=arms
    gain=(c["exam_after"]-c["exam_before"])-(b["exam_after"]-b["exam_before"])
    result={"status":"PASS_BOUNDED_BEHAVIOR_EXAM","source_commit":PIN,"run_id":os.environ.get("GITHUB_RUN_ID"),
      "arms":arms,"exam_tasks_per_arm":N*8,"difference_in_improvement":gain,"candidate_reference_gain":gain>0 and c["protected_after"]>=c["protected_before"],
      "parameters_per_policy":101,"journal_events":seq,"journal_head":head,"elapsed_seconds":time.monotonic()-start,
      "peak_rss_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"scope":"original JanusWorld local to GENESIS repository; not browser canonical world",
      "official_gs":"UNKNOWN","production_admission":"HOLD","p_vs_np":"OPEN","external_effects":False,"gs_delta":0}
    result["receipt_sha256"]=sha(result);(out/"report.json").write_bytes(canonical(result))
    print("SPAWNCH_R19_RESULT",json.dumps(result),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);run(a.source.resolve(),a.out.resolve())
if __name__=="__main__":main()
