"""CROFT R1.6A: synthetic ritual ordering, original DEMIURGE SAT agents in isolated GENESIS GitHabitat.
Not historical reconstruction or supernatural evidence. No providers, production writes, or neural training.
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
N=6
pairs=list(itertools.combinations(range(N),2))
v={p:i+1 for i,p in enumerate(pairs)}
def lit(a,b):
    return (v[tuple(sorted((a,b)))],a>b)
def sat(clause,answer):
    return any(bool(answer[i-1])!=neg for i,neg in clause)
def constraints(edges):
    # Forbid cyclic triples in both orientations (total order).
    c=[]
    for a,b,d in itertools.combinations(range(N),3):
        c.extend([[(v[a,b],True),(v[b,d],True),(v[a,d],False)],
                  [(v[a,b],False),(v[b,d],False),(v[a,d],True)]])
    return c+[[lit(a,b)] for a,b in edges]
def decode(a):
    return sorted(range(N),key=lambda x:sum(sat([lit(y,x)],a) for y in range(N) if x!=y))
def enumerate_orders(edges):
    # Separate exact oracle uses permutations, not SAT solver or answer.
    return [p for p in itertools.permutations(range(N)) if all(p.index(a)<p.index(b) for a,b in edges)]
def make_agent(role):
    a=JanusAgent(dict(n_embd=128,n_head=4,n_layer=4,lr=.001,gain=1.,temperature=1.))
    a.meta_goal="CROFT_RECONSTRUCTION"
    return a
def evaluate(seed,mode,home):
    random.seed(seed)
    roles={x:make_agent(x) for x in ("scribe","custodian","officiant","transport","observer")}
    target=list(range(N));random.shuffle(target)
    truth=list(zip(target,target[1:]))
    observed={"complete":truth,"artifacts_only":[],"one_fragment_lost":truth[:2]+truth[3:],
              "redundant_copy":truth,"corrupted_fragment":truth+[(truth[0][1],truth[0][0])]}[mode]
    # Contents are opaque synthetic component IDs; no historical relic identity asserted.
    cust=roles["custodian"]
    for i in range(N):
        assert cust.add_item(Item("component-"+str(i),{},item_type="artifact",unique=True))
    assert len(cust.inventory.items)==N
    for j,(a,b) in enumerate(observed):
        holder=roles[("scribe","officiant","transport")[j%3]]
        assert holder.add_item(Item("record-"+str(j),{},item_type="artifact",knowledge={"before":a,"after":b}))
    # Adapter relays only recorded evidence, never the hidden target order.
    edges=[(i.knowledge["before"],i.knowledge["after"]) for a in roles.values() for i in a.inventory.items if "before" in i.knowledge]
    clauses=constraints(edges)
    task=SimpleNamespace(n_vars=len(pairs),clauses=clauses,difficulty=lambda:1)
    agent=roles["officiant"]
    claimed,assignment,reward=agent.solve_np_task(task,timeout=.25)
    verified=bool(assignment and len(assignment)==len(pairs) and all(sat(c,assignment) for c in clauses))
    candidate=decode(assignment) if verified else None
    possible=enumerate_orders(edges)
    # A candidate is not unique historical recovery; exact oracle is for the synthetic experiment only.
    state="CONTRADICTORY_EVIDENCE" if not possible else "AMBIGUOUS" if len(possible)>1 else "UNIQUE"
    if verified: assert tuple(candidate) in possible
    home.pulse(source="CROFT-"+mode)
    return dict(seed=seed,mode=mode,artifact_count=len(cust.inventory.items),evidence_edges=edges,
                original_agent_ids={k:a.id for k,a in roles.items()},agent_claimed_sat=claimed,
                candidate_verified=verified,candidate=candidate,exact_compatible_orders=len(possible),
                identifiability=state,target=target,target_recovered=candidate==target,
                claim_boundary="SYNTHETIC_CONSTRAINT_MODEL_ONLY")
home=GitHabitat(out/"habitat")
home.initialize(resident_id="CROFT-R16A")
home.wake(reason="ISOLATED_RESEARCH",source="GITHUB_ACTIONS")
rows=[]
for seed in range(8):
    for mode in ("complete","artifacts_only","one_fragment_lost","redundant_copy","corrupted_fragment"):
        rows.append(evaluate(seed,mode,home))
home.sleep(outcome="RESEARCH_COMPLETE")
journal=home.verify_journal()
for row in rows:
    n=row["exact_compatible_orders"]
    assert (row["mode"]=="artifacts_only" and n==720 or row["mode"] in ("complete","redundant_copy") and n==1 or row["mode"]=="one_fragment_lost" and n>1 or row["mode"]=="corrupted_fragment" and n==0)
summary={m:{"cases":sum(r["mode"]==m for r in rows),"verified_candidates":sum(r["mode"]==m and r["candidate_verified"] for r in rows),"unique_orders":sum(r["mode"]==m and r["identifiability"]=="UNIQUE" for r in rows),"target_recovered":sum(r["mode"]==m and r["target_recovered"] for r in rows)} for m in ("complete","artifacts_only","one_fragment_lost","redundant_copy","corrupted_fragment")}
report={"schema":"janus.croft.r16a.synthetic_ordering.v1","run_id":os.getenv("GITHUB_RUN_ID"),"genesis_sha":os.getenv("GITHUB_SHA"),"demiurge_pin":"9c0d8adae171ec91317e33b6a95e3d0de3db9a96","source_hashes":{p:hashlib.sha256((source/p).read_bytes()).hexdigest() for p in ("janus_genesis/agent.py","janus_genesis/inventory.py")},"summary":summary,"rows":rows,"habitat_journal":journal,"native_sat_solver":True,"scenario_adapter_authored_for_exam":True,"production_integration":False,"historical_claim":False,"external_provider_calls":0,"neural_training":False}
(out/"report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False)+"\n")
print(json.dumps(summary,indent=2))
