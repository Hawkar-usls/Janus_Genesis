"""Bounded original agent residency. No arbitrary dispatch, device actions or promotion."""
import json,pathlib,sys
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/"_demiurge/research/ancestral"),str(ROOT),str(ROOT/"tools")]
from universal_agent_genome_r2 import verify
from native_agent_continuity_r11 import JanusAgent,wake,capture,canonical,sha,next_actions
DEST="Hawkar-usls/Janus_Genesis"
MISSION="NATIVE_SUPERVISOR_RESEARCH"
CACHE=ROOT/".janus-organ-residence/state.json"
def wake_strict(g):
    old=JanusAgent.__init__
    def deny(*a,**k):raise AssertionError("constructor on wake")
    JanusAgent.__init__=deny
    try:return wake(verify(g))
    finally:JanusAgent.__init__=old
def local_contract(a,g):
    from tools.janus_demiurge_boot_controller import _validate_objective_payload, PINNED_SUPERVISOR_HEAD
    obj={"objective_id":"resident-"+a.id,"supervisor_source_head":PINNED_SUPERVISOR_HEAD,
        "base_config":{"alpha":.1,"gamma":.9,"epsilon":.2},
        "target_config":{"alpha":.15,"gamma":.95,"epsilon":.1},
        "root_seed":1202,"generation_window":2,"segment_windows":1,"candidate_count":2,
        "patience_windows":1,"min_window_improvement":0.,"weights":None}
    checked=_validate_objective_payload(obj)
    assert checked["objective_id"]=="resident-"+a.id
    bad=dict(obj,candidate_count=999)
    try:_validate_objective_payload(bad)
    except ValueError:pass
    else:raise AssertionError("unbounded objective accepted")
    return {"scope":"original GENESIS objective admission validator only","objective":checked}
def seed():
    folder=ROOT/"research/demiurge-residence"
    raw=(folder/"emigrant.json").read_bytes()
    m=json.loads((folder/"transport.json").read_bytes());p=json.loads(raw)
    assert sha(raw)==m["packet_sha256"]
    assert p["origin_run"]==m["origin_run"] and p["origin_commit"]==m["origin_commit"]
    assert p["schema"]=="janus.organ.emigration.r1" and p["synthetic"] is True
    assert p["origin_repo"]=="Hawkar-usls/Janus-Demiurge" and p["destination_repo"]==DEST
    assert p["mission"]==MISSION and p["authority_delta"]==0
    g=p["genome"];assert sha(canonical(g))==p["genome_sha256"]
    a=wake_strict(g);assert canonical(capture(a))==canonical(g["native"])
    proof=local_contract(a,g)
    assert canonical(capture(a))==canonical(g["native"])
    b={"packet_sha256":sha(raw),"genome":g,"contract":proof,"expected":next_actions(a)}
    CACHE.parent.mkdir(exist_ok=False);CACHE.write_bytes(canonical(b))
    print("RESIDENT_SHA256="+sha(CACHE.read_bytes()))
def restore(digest):
    raw=CACHE.read_bytes();assert sha(raw)==digest
    b=json.loads(raw);g=b["genome"];a=wake_strict(g)
    assert canonical(capture(a))==canonical(g["native"])
    assert local_contract(a,g)==b["contract"]
    assert next_actions(a)==b["expected"]
    report={"status":"PASS_RESIDENT_REFERENCE","agent_id":g["agent_id"],"destination":DEST,
       "same_uuid":True,"constructor_calls":0,"cache_replay":True,
       "local_contract":b["contract"]["scope"],"original_agent_learning_updates":0,
       "autonomous_dispatch":False,"production_admission":"HOLD","p_vs_np":"OPEN"}
    (ROOT/"resident-report.json").write_bytes(canonical(report))
    print("ORGAN_RESIDENCE_RESULT",json.dumps(report))
if __name__=="__main__":
    if sys.argv[1]=="seed":seed()
    elif sys.argv[1]=="restore":restore(sys.argv[2])
    else:raise ValueError("mode")
