"""GENESIS habitat interpreter for typed owner-scoped research instructions.
No shell, network, provider, permission changes, arbitrary text execution or admission.
"""
import hashlib,json,re
from pathlib import Path
AGENTS=("SCOUT_HRAIN_02","SCOUT_GENESIS_17")
TASK_PATH="agent-observatory/POPULATION_RESEARCH_TASKS_R71.json"
def need(ok,reason):
    if not ok:raise ValueError(reason)
def unique(pairs):
    out={}
    for k,v in pairs:
        need(k not in out,"R71_DUPLICATE_KEY");out[k]=v
    return out
def compile_tasks(path,commit):
    path=Path(path)
    need(re.fullmatch("[a-f0-9]{40}",commit) and path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=16384,"R71_SOURCE")
    raw=path.read_bytes();obj=json.loads(raw,object_pairs_hook=unique)
    need(set(obj)=={"schema","revision","issuer","status","source","habitat","consumer","authority_delta","production_promotion","external_provider_calls","tasks"},"R71_FIELDS")
    need(obj["schema"]=="janus.population.research_tasks.r71.v1" and type(obj["revision"]) is int and obj["revision"]>=1 and obj["issuer"]=="OWNER_REQUEST_COORDINATED_TASKS" and obj["status"]=="ACTIVE","R71_CONTRACT")
    need(obj["source"]=="data/JANUS-DEMIURGE-R7-CONTINUOUS-NEURAL-POPULATION-2026-12-12.json" and obj["habitat"]=="Hawkar-usls/Janus_Genesis" and obj["consumer"]=="Hawkar-usls/Janus-Demiurge","R71_ROUTE")
    need(type(obj["authority_delta"]) is int and obj["authority_delta"]==0 and obj["production_promotion"] is False and obj["external_provider_calls"] is False,"R71_AUTHORITY")
    tasks={}
    for t in obj["tasks"]:
        need(set(t)=={"agent","task_id","objective","operation","lr_ceiling","peer_query_budget","required_exam"},"R71_TASK_FIELDS")
        a=t["agent"];need(a in AGENTS and a not in tasks and re.fullmatch("R71-[A-Z0-9-]{1,64}",t["task_id"]),"R71_AGENT")
        need(isinstance(t["objective"],str) and 0<len(t["objective"])<=600,"R71_OBJECTIVE")
        need(t["operation"] in ("OWN_REPLAY","ALIGNED_PEER") and t["lr_ceiling"] in (0.0000075,0.000015,0.00003) and type(t["peer_query_budget"]) is int and 0<=t["peer_query_budget"]<=3 and t["required_exam"]==["own","peer","anchor"],"R71_BOUNDS")
        need(t["operation"]!="OWN_REPLAY" or t["peer_query_budget"]==0,"R71_PEER")
        tasks[a]={k:t[k] for k in ("task_id","operation","lr_ceiling","peer_query_budget","required_exam")}
    need(set(tasks)==set(AGENTS) and len({t["task_id"] for t in tasks.values()})==len(AGENTS),"R71_COVERAGE")
    return {"schema":"janus.genesis.population_task_receipt.r71.v1","registry_commit":commit,"registry_path":TASK_PATH,"registry_sha256":hashlib.sha256(raw).hexdigest(),"revision":obj["revision"],"tasks":tasks,"authority_delta":0,"production_promotion":False}
