"""CROFT R2.0: synthetic transmission network, not reconstructed historical genealogy.
Original DEMIURGE agents hold explicit skill records; adapter models transmission.
Exact failure enumeration and independently implemented reachability check.
"""
import itertools,json,os,sys,types,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.genesis_git_habitat import GitHabitat
src=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]).resolve();out.mkdir(parents=True,exist_ok=True)
pkg=types.ModuleType("janus_genesis");pkg.__path__=[str(src/"janus_genesis")];sys.modules["janus_genesis"]=pkg
from janus_genesis.agent import JanusAgent
from janus_genesis.inventory import Item
SKILLS=("objects","order","recitation","practical_execution")
# Paths represent independent usable carriers, not actual historical individuals.
NETWORKS={
"single_keeper":{"keeper":SKILLS},
"two_keepers":{"keeper":SKILLS,"pupil":SKILLS},
"keeper_and_text":{"keeper":SKILLS,"archive":SKILLS[:3]},
"keeper_text_and_trained_pupil":{"keeper":SKILLS,"archive":SKILLS[:3],"pupil":SKILLS},
"distributed_practice":{"scribe":SKILLS[:3],"officiant":("practical_execution",),"archive":SKILLS[:3],"pupil":("practical_execution",)},
"two_sites":{"keeper":SKILLS,"archive":SKILLS[:3],"remote_keeper":SKILLS,"remote_archive":SKILLS[:3]}}
def agent():
    return JanusAgent(dict(n_embd=128,n_head=4,n_layer=4,lr=.001,gain=1.,temperature=1.))
home=GitHabitat(out/"habitat");home.initialize(resident_id="CROFT-R20");home.wake(reason="ISOLATED_RESEARCH",source="GITHUB_ACTIONS")
rows=[];summary=[]
for name,net in NETWORKS.items():
    keys=list(net)
    for mask in range(1<<len(keys)):
        removed=[k for i,k in enumerate(keys) if mask>>i&1]
        survivors=[k for k in keys if k not in removed]
        actors={}
        # Records surviving in the archive are represented by a scribe's inventory,
        # not by an assertion that archived text itself can perform a ritual.
        for k in survivors:
            a=agent()
            for skill in net[k]:
                assert a.add_item(Item(k+"-"+skill,{},item_type="artifact",knowledge={"skill":skill,"carrier":k},unique=True))
            actors[k]=a
        available={i.knowledge["skill"] for a in actors.values() for i in a.inventory.items}
        exact=all(any(skill in net[k] for k in survivors) for skill in SKILLS)
        recovered=available==set(SKILLS)
        assert recovered==exact
        rows.append(dict(network=name,removed=removed,survivors=survivors,missing=sorted(set(SKILLS)-available),
            executable=recovered,archive_only=bool(survivors) and all("archive" in k for k in survivors),
            agent_ids={k:a.id for k,a in actors.items()}))
    rr=[r for r in rows if r["network"]==name]
    cuts=[r["removed"] for r in rr if not r["executable"] and not any(set(s["removed"])<set(r["removed"]) for s in rr if not s["executable"])]
    summary.append(dict(network=name,cases=len(rr),success=sum(r["executable"] for r in rr),
        singleton_failures=sum(not r["executable"] and len(r["removed"])==1 for r in rr),minimal_cuts=cuts,
        min_cut=min(map(len,cuts))))
    home.pulse(source="CROFT-R20-"+name)
assert all(not r["executable"] for r in rows if r["archive_only"])
assert next(r for r in summary if r["network"]=="single_keeper")["min_cut"]==1
assert next(r for r in summary if r["network"]=="two_sites")["min_cut"]==2
# Shared-site loss: separate archives in same location not independent.
site_controls=[]
for removed in (["keeper","archive"],["remote_keeper","remote_archive"],list(NETWORKS["two_sites"])):
    available={s for k,ss in NETWORKS["two_sites"].items() if k not in removed for s in ss}
    site_controls.append(dict(removed=removed,recovered=available==set(SKILLS)))
assert [r["recovered"] for r in site_controls]==[True,True,False]
home.sleep(outcome="RESEARCH_COMPLETE")
report=dict(schema="janus.croft.r20.last_keeper.v1",run_id=os.getenv("GITHUB_RUN_ID"),genesis_sha=os.getenv("GITHUB_SHA"),
    native_source_sha256={p:hashlib.sha256((src/p).read_bytes()).hexdigest() for p in ("janus_genesis/agent.py","janus_genesis/inventory.py")},
    skills=SKILLS,summary=summary,rows=rows,site_controls=site_controls,journal=home.verify_journal(),
    claim_boundary="Synthetic skill carriers and Boolean completeness, not ancient causal proof or agent learning. Native agent inventories used, skill allocation and recovery rule authored adapter. No external calls, no learned weights.")
(out/"report.json").write_text(json.dumps(report,indent=2)+"\n")
print("CROFT_R20_AGG",json.dumps({"networks":len(summary),"failure_cases":len(rows),"site_controls":len(site_controls)}))
for r in summary:print("CROFT_R20_NETWORK",json.dumps(r))
