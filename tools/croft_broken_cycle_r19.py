"""CROFT R1.9: finite counterfactual ritual continuity, not an ancient causal reconstruction.
Original DEMIURGE SAT agents and isolated GENESIS Habitat. Historical observation
is a dated gallery gap and later reuse; underlying mechanisms are synthetic.
"""
import hashlib,itertools,json,os,random,sys,types
from pathlib import Path
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.genesis_git_habitat import GitHabitat
source=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve()
out.mkdir(parents=True,exist_ok=True)
pkg=types.ModuleType("janus_genesis");pkg.__path__=[str(source/"janus_genesis")];sys.modules["janus_genesis"]=pkg
from janus_genesis.agent import JanusAgent
from janus_genesis.inventory import Item
# The dated endpoints 132 and 113 BCE are 19 years apart. Intermediate years
# are a simplified observation window, not a complete excavated annual ledger.
YEARS=list(range(132,112,-1))
FACTORS=("artifact","knowledge","sequence","place","continuity")
def world(mode):
    rows=[]
    for t,year in enumerate(YEARS):
        gap=0<t<len(YEARS)-1
        last=t==len(YEARS)-1
        a=k=s=p=c=True
        archive=True; alternate=False; visible=True; reacquired=False
        if mode=="pause" and gap:c=False
        elif mode=="relocation" and gap:p=False;alternate=True
        elif mode=="irrecoverable_loss" and t>0:k=s=archive=False
        elif mode=="loss_reacquired" and gap:k=s=archive=False
        elif mode=="loss_reacquired" and last:reacquired=True
        elif mode=="observation_gap" and gap:visible=False
        elif mode=="artifact_replaced" and gap:a=False
        reproduced=a and k and s and (p or alternate) and c
        site_deposition=reproduced and p
        observed=site_deposition and visible
        rows.append(dict(year_bce=year,artifact=a,knowledge=k,sequence=s,place=p,continuity=c,archive=archive,
            alternate=alternate,visible=visible,reacquired=reacquired,reproduced=reproduced,
            site_deposition=site_deposition,observed=observed))
    return rows
modes=("pause","relocation","irrecoverable_loss","loss_reacquired","observation_gap","artifact_replaced")
worlds={m:world(m) for m in modes}
def features(rows):
    mid=rows[1:-1]
    return {"start_deposit":rows[0]["observed"],"gap_local_deposit":any(r["observed"] for r in mid),
       "end_deposit":rows[-1]["observed"],"alternate_deposit":any(r["reproduced"] and r["alternate"] for r in mid),
       "archive_survives":all(r["archive"] for r in mid),"reacquisition":any(r["reacquired"] for r in rows),
       "local_rite_during_gap":any(r["site_deposition"] for r in mid),"artifact_available":all(r["artifact"] for r in mid),
       "knowledge_available":all(r["knowledge"] for r in mid),"continuity_available":all(r["continuity"] for r in mid)}
F={m:features(w) for m,w in worlds.items()}
def candidates(obs):return [m for m in modes if all(F[m][k]==v for k,v in obs.items())]
def native_infer(obs,seed):
    random.seed(seed)
    a=JanusAgent(dict(n_embd=128,n_head=4,n_layer=4,lr=.001,gain=1.,temperature=1.))
    a.meta_goal="CROFT_CAUSAL_HYPOTHESIS"
    for i,(key,value) in enumerate(obs.items()):
        assert a.add_item(Item("evidence-"+str(i),{},item_type="artifact",knowledge={"key":key,"value":value}))
    data={i.knowledge["key"]:i.knowledge["value"] for i in a.inventory.items}
    # Encode one compatible hypothesis. Original SAT solver is only a witness proposer,
    # not an exhaustive causal identification algorithm. Independent enumeration supplies set.
    clauses=[[(i+1,False) for i in range(len(modes))]]
    clauses.extend([[(i+1,True),(j+1,True)] for i,j in itertools.combinations(range(len(modes)),2)])
    clauses.extend([[(i+1,True)] for i,m in enumerate(modes) if any(F[m][k]!=v for k,v in data.items())])
    task=SimpleNamespace(n_vars=len(modes),clauses=clauses,difficulty=lambda:1)
    claimed,answer,_=a.solve_np_task(task,timeout=.25)
    valid=bool(answer and len(answer)==len(modes) and all(any(bool(answer[i-1])!=neg for i,neg in c) for c in clauses))
    witness=modes[answer.index(True)] if valid else None
    allowed=candidates(obs)
    if witness:assert witness in allowed
    return dict(agent_id=a.id,claimed=claimed,verified=valid,witness=witness,compatible=allowed,
                status="OPEN" if len(allowed)>1 else "UNIQUE_WITHIN_MODEL" if allowed else "CONFLICT")
base=("start_deposit","gap_local_deposit","end_deposit")
question_keys=[k for k in next(iter(F.values())) if k not in base]
def best_question(allowed,known):
    splits=[]
    for q in question_keys:
        if q in known:continue
        yes=sum(F[m][q] for m in allowed);no=len(allowed)-yes
        if yes and no:splits.append((yes*yes+no*no,q,yes,no))
    return min(splits) if splits else None
home=GitHabitat(out/"habitat");home.initialize(resident_id="CROFT-R19");home.wake(reason="ISOLATED_RESEARCH",source="GITHUB_ACTIONS")
historic={"start_deposit":True,"gap_local_deposit":False,"end_deposit":True}
control=native_infer(historic,42)
assert set(control["compatible"])==set(modes)-{"irrecoverable_loss"} and control["status"]=="OPEN"
assert all(F[m]["end_deposit"] for m in control["compatible"])
# All nonempty subsets of five conditions; two regimes (no rescue / full functional substitutes).
faults=[]
for mask in range(1<<len(FACTORS)):
    lost=[f for i,f in enumerate(FACTORS) if mask>>i&1]
    for rescue in (False,True):
        effective={f:f not in lost or rescue for f in FACTORS}
        complete=all(effective.values())
        faults.append(dict(lost=lost,full_functional_substitution=rescue,complete=complete))
        assert complete==(rescue or not lost)
# Hidden scenario answers are synthetic. Never insert them into the historical observation.
tests=[]
for mode in modes:
    for seed in range(4):
        obs={k:F[mode][k] for k in base}
        first=native_infer(obs,seed)
        trace=[]
        while len(candidates(obs))>1:
            allowed=candidates(obs);pick=best_question(allowed,obs)
            if not pick:break
            _,q,yes,no=pick
            answer=F[mode][q];obs[q]=answer
            assert mode in candidates(obs) and len(candidates(obs))<len(allowed)
            trace.append(dict(question=q,answer=answer,yes=yes,no=no,remaining=candidates(obs)))
        final=native_infer(obs,seed+100)
        assert final["compatible"]==[mode]
        tests.append(dict(hidden_mode=mode,seed=seed,initial=first,trace=trace,final=final))
    home.pulse(source="CROFT-R19-"+mode)
home.sleep(outcome="RESEARCH_COMPLETE")
agg=dict(synthetic_scenarios=len(modes),agent_trials=len(tests),initial_witnesses=sum(r["initial"]["verified"] for r in tests),
    final_witnesses=sum(r["final"]["verified"] for r in tests),unique_after_simulated_answers=sum(r["final"]["compatible"]==[r["hidden_mode"]] for r in tests),
    history_compatible=len(control["compatible"]),fault_factor_controls=len(faults),
    additional_questions=sum(len(r["trace"]) for r in tests))
report=dict(schema="janus.croft.r19.broken_cycle.v1",run_id=os.getenv("GITHUB_RUN_ID"),genesis_sha=os.getenv("GITHUB_SHA"),
    source_pin="9c0d8adae171ec91317e33b6a95e3d0de3db9a96",
    source_hashes={p:hashlib.sha256((source/p).read_bytes()).hexdigest() for p in ("janus_genesis/agent.py","janus_genesis/inventory.py")},
    historical_source={"url":"https://www.degruyterbrill.com/document/doi/10.1515/9783111608051-005/pdf#page=8","pages":"112–113","observation":"Gallery use gap between 132 and 113 BCE, then reuse; not proof of absence of rite elsewhere."},
    historical_control=control,worlds=worlds,features=F,tests=tests,factor_controls=faults,aggregate=agg,
    next_historical_question=best_question(control["compatible"],historic),journal=home.verify_journal(),
    limitations=["Six hand-authored causal models, not an exhaustive historical model universe","Binary observation gap collapses unknown evidence and actual missing deposition into same observation, explicitly modelled as rival causes","Reacquisition is hypothetical, no source evidence it occurred","Five-factor AND and perfect substitute controls are assumptions, not learned findings","Synthetic answer oracle only; no historical probabilities, no actual priest agent continuity or neural training","No external providers, no production organ integration"])
(out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
print("CROFT_R19_AGG",json.dumps(agg))
print("CROFT_R19_HISTORY",json.dumps(control))
for m in modes:print("CROFT_R19_SCENARIO",json.dumps({"mode":m,**F[m]}))
print("CROFT_R19_NEXT_QUESTION",json.dumps(report["next_historical_question"]))
