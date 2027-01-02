"""Source-bounded order experiment. Original DEMIURGE solver, isolated GENESIS Habitat.
The scholarly source summaries and encoded edges are human inputs, not agent discoveries.
"""
import hashlib,itertools,json,os,random,sys,types
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.genesis_git_habitat import GitHabitat
source=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir(parents=True,exist_ok=True)
pkg=types.ModuleType("janus_genesis")
pkg.__path__=[str(source/"janus_genesis")]
sys.modules["janus_genesis"]=pkg
from janus_genesis.agent import JanusAgent
from janus_genesis.inventory import Item
doc_path=ROOT/"research/croft/r16b_source_lanes.json"
doc=json.loads(doc_path.read_text())
def make_agent():
    a=JanusAgent(dict(n_embd=128,n_head=4,n_layer=4,lr=.001,gain=1.,temperature=1.))
    a.meta_goal="CROFT_SOURCE_ORDER"
    return a
def encode(n,edges):
    pairs=list(itertools.combinations(range(n),2))
    v={p:i+1 for i,p in enumerate(pairs)}
    def lit(a,b): return (v[tuple(sorted((a,b)))],a>b)
    c=[]
    for a,b,d in itertools.combinations(range(n),3):
        c.extend([[(v[a,b],True),(v[b,d],True),(v[a,d],False)],
                  [(v[a,b],False),(v[b,d],False),(v[a,d],True)]])
    return c+[[lit(a,b)] for a,b in edges],pairs
def exact(n,edges):
    return [p for p in itertools.permutations(range(n)) if all(p.index(a)<p.index(b) for a,b in edges)]
def sat(c,a):return any(bool(a[i-1])!=neg for i,neg in c)
def scenario(lane,seed,mode,home):
    random.seed(seed)
    n=len(lane["nodes"])
    full=[tuple(e) for e in lane["edges"]]
    if mode=="complete": obs=full[:]
    elif mode=="fragment_lost": obs=full[:len(full)//2]+full[len(full)//2+1:]
    elif mode=="objects_only":obs=[]
    elif mode=="conflict":obs=full+[full[0][::-1]]
    else:raise ValueError(mode)
    # Hide original enumeration from the solver by random renaming.
    ids=list(range(n));random.shuffle(ids)
    observed=[(ids[a],ids[b]) for a,b in obs]
    original_orders=exact(n,full)
    possible=exact(n,observed)
    roles={r:make_agent() for r in ("scribe","custodian","officiant","observer")}
    for i in ids:
        assert roles["custodian"].add_item(Item("component-"+str(i),{},item_type="artifact",unique=True))
    for i,(a,b) in enumerate(observed):
        assert roles["scribe"].add_item(Item("fragment-"+str(i),{},item_type="artifact",knowledge={"before":a,"after":b}))
    evidence=[(x.knowledge["before"],x.knowledge["after"]) for x in roles["scribe"].inventory.items]
    clauses,pairs=encode(n,evidence)
    # Original solver divides by n_clauses on timeout. Tautology makes even unconstrained two-node cases nonempty.
    if not clauses:clauses=[[(1,False),(1,True)]]
    task=SimpleNamespace(n_vars=len(pairs),clauses=clauses,difficulty=lambda:1)
    claimed,assignment,reward=roles["officiant"].solve_np_task(task,timeout=.35)
    verified=bool(assignment and len(assignment)==len(pairs) and all(sat(c,assignment) for c in clauses))
    candidate=None
    if verified:
        wins=[0]*n
        for (a,b),x in zip(pairs,assignment):
            wins[b if x else a]+=1
        candidate=tuple(sorted(range(n),key=lambda x:wins[x]))
        assert candidate in possible
    restored=[ids.index(x) for x in candidate] if candidate is not None else None
    state="CONFLICT" if not possible else "UNIQUE" if len(possible)==1 else "AMBIGUOUS"
    if mode in ("complete","objects_only","fragment_lost"):
        assert len(possible)>=len(original_orders)
    if mode=="conflict":assert not possible and not verified
    home.pulse(source="CROFT-R16B-"+lane["id"]+"-"+mode)
    return dict(lane=lane["id"],seed=seed,mode=mode,objects=len(roles["custodian"].inventory.items),
        observed_edges=obs,exact_compatible_orders=len(possible),full_source_orders=len(original_orders),
        state=state,agent_claimed_sat=claimed,candidate_verified=verified,
        candidate=restored,compatible_with_full_source=restored is not None and tuple(restored) in original_orders,
        agent_ids={k:a.id for k,a in roles.items()})
home=GitHabitat(out/"habitat")
home.initialize(resident_id="CROFT-R16B")
home.wake(reason="ISOLATED_RESEARCH",source="GITHUB_ACTIONS")
rows=[]
for lane in doc["lanes"]:
    modes=["complete","objects_only"]+(["fragment_lost","conflict"] if lane["edges"] else [])
    for mode in modes:
        for seed in range(3):rows.append(scenario(lane,seed,mode,home))
home.sleep(outcome="RESEARCH_COMPLETE")
journal=home.verify_journal()
summary=[]
for lane in doc["lanes"]:
    for mode in ("complete","objects_only","fragment_lost","conflict"):
        rr=[r for r in rows if r["lane"]==lane["id"] and r["mode"]==mode]
        if rr:summary.append(dict(lane=lane["id"],mode=mode,cases=len(rr),orders=rr[0]["exact_compatible_orders"],
            verified=sum(r["candidate_verified"] for r in rr),full_source_compatible=sum(r["compatible_with_full_source"] for r in rr)))
report=dict(schema="janus.croft.r16b.source_order.v1",run_id=os.getenv("GITHUB_RUN_ID"),genesis_sha=os.getenv("GITHUB_SHA"),
    source_lanes_sha256=hashlib.sha256(doc_path.read_bytes()).hexdigest(),
    demiurge_source_hashes={p:hashlib.sha256((source/p).read_bytes()).hexdigest() for p in ("janus_genesis/agent.py","janus_genesis/inventory.py")},
    summary=summary,rows=rows,habitat_journal=journal,claims="Constraint compatibility only; no historical identification; no learned weights; no independent organ certification.",
    no_cross_lane_fusion=True,external_provider_calls=0)
(out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
print("CROFT_R16B_CASES",len(rows))
for r in summary:print("CROFT_R16B_RESULT",json.dumps(r,sort_keys=True))
