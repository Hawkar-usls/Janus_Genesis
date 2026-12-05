"""Read-only atlas admission and bounded experiment selection. No arbitrary method execution."""
import hashlib,json
from pathlib import Path
BLOB="52742a286d32e13b84e82a64f9ebe971c77854ce"
PIN="bec57de77c4df8fde3a313070c7dfef8d84d5440"
ALLOWED={"CPU","CPU_OR_GPU"}
def read(path):
    raw=Path(path).read_bytes()
    if hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()!=BLOB:raise ValueError("atlas source drift")
    d=json.loads(raw)
    if d["id"]!="JANUS_AI_FRONTIER_ATLAS" or d["version"]!="1.0":raise ValueError("identity")
    methods={m["id"]:m for m in d["methods"]};domains={x["id"]:x for x in d["domains"]};sources={x["id"] for x in d["source_index"]}
    if (len(methods),len(domains),len(sources))!=(164,14,54) or len(d["methods"])!=164:raise ValueError("inventory")
    for m in methods.values():
        if m["domain"] not in domains or not set(m["source_ids"])<=sources:raise ValueError("unresolved references")
    if any(sum(m["domain"]==k for m in methods.values())!=v["method_count"] for k,v in domains.items()):raise ValueError("domain count")
    return d,methods
def select(path,prior):
    d,methods=read(path)
    if prior!={"run":47452935613,"pair_correct":0,"pairs":32,"min_anchor_delta":0.0691971120040431}:raise ValueError("prior evidence mismatch")
    # Reviewed static dispatch only, not arbitrary code generated from untrusted JSON.
    ids=["JSON_COUNTERFACTUAL","DATA_LINEAGE","DATA_CONTAMINATION","TRAIN_MASK","TRAIN_SFT","PEFT_TARGETS","CONT_BALANCED","CONT_LWF","RL_DPO","RL_HACKING","EVAL_CF","EVAL_SHORTCUTS","EVAL_RETENTION","EVAL_BUDGET","EVAL_NEGATIVE"]
    for k in ids:
        if methods[k]["resource_class"] not in ALLOWED:raise ValueError("resource gate")
    queue=[]
    for m in methods.values():
        queue.append({"id":m["id"],"domain":m["domain"],"organs":m["janus_organs"],"priority":m["priority"],"resource":m["resource_class"],"state":"SELECTED_RESEARCH" if m["id"] in ids else "CPU_CANDIDATE_REVIEW" if m["resource_class"] in ALLOWED else "RESOURCE_HOLD"})
    return {"atlas_blob":BLOB,"atlas_commit":PIN,"prior":prior,"selected":ids,"queue":queue,"total":len(queue),"cpu_candidates":sum(m["resource_class"] in ALLOWED for m in methods.values()),"authority":False,"automatic_execution":False}
if __name__=="__main__":
    import sys
    d=select(sys.argv[1],{"run":47452935613,"pair_correct":0,"pairs":32,"min_anchor_delta":0.0691971120040431})
    Path(sys.argv[2]).write_text(json.dumps(d,ensure_ascii=False,indent=2))
    print("R18_ATLAS "+json.dumps({k:v for k,v in d.items() if k!="queue"},sort_keys=True))
