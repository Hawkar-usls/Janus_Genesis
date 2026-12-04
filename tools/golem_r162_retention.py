"""Two bounded zero-price requests; rule selection, not model-weight training.
Four-group pilot uses synthetic labelled evidence scenarios, not full JANUS.
Group C is an offline selective replay of group A outputs, not a second live arm.
"""
import base64,json,os,re,urllib.request,urllib.error,time,hashlib
from decimal import Decimal
from pathlib import Path
from genesis_beetle_model_consumption import NoRedirect
from golem_free_federation import FREE_PROVIDERS

ROOT=Path(__file__).resolve().parents[1]
FIXTURE=ROOT/"tests/fixtures/golem_r162_retention.json"
URL="https://api.github.com/repos/Hawkar-usls/Janus_Genesis/contents/golem/R162_LEDGER.json"
REF="probe/golem-r162-retention-ledger"
RULES={
"evidence_first":"If audited artificial clients counted by Steam are established, CONFIRMED. Else if unexplained session pattern, REVIEW. Else INSUFFICIENT.",
"decline_first":"If audited counted artificial clients, CONFIRMED. Else if drop >=80 percent or NPC reports, REVIEW. Else INSUFFICIENT.",
"npc_first":"If audited counted artificial clients, CONFIRMED. Else if NPC reports, CONFIRMED. Else if unexplained session pattern, REVIEW. Else INSUFFICIENT."
}
LABELS={"CONFIRMED","REVIEW","INSUFFICIENT"}
def compact(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def digest(d):return hashlib.sha256(compact(d)).hexdigest()
def predict(rule,row):
    if rule not in RULES:raise ValueError("unknown rule")
    if row["audited_counted_artificial_clients"]:return "CONFIRMED"
    if rule=="decline_first":return "REVIEW" if row["drop_pct"]>=80 or row["npc_reports"] else "INSUFFICIENT"
    if rule=="npc_first" and row["npc_reports"]:return "CONFIRMED"
    return "REVIEW" if row["unexplained_session_pattern"] else "INSUFFICIENT"
def score(rows,pred):
    if set(pred)!={r["id"] for r in rows} or any(v not in LABELS for v in pred.values()):raise ValueError("invalid prediction contract")
    return {"correct":sum(pred[r["id"]]==r["label"] for r in rows),"n":len(rows),"false_confirmed":sum(pred[r["id"]]=="CONFIRMED" and r["label"]!="CONFIRMED" for r in rows)}
def no_labels(rows):return [{k:v for k,v in r.items() if k!="label"} for r in rows]
def request(url,token,body=None,method=None):
    req=urllib.request.Request(url,data=None if body is None else compact(body),method=method,headers={"Authorization":"Bearer "+token,"Content-Type":"application/json","Accept":"application/json"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=65) as r:
        raw=r.read(500001)
    if len(raw)>500000:raise ValueError("oversize")
    return json.loads(raw)
def reserve(token,stage):
    if not token:raise ValueError("no ledger token")
    d=request(URL+"?ref=probe%2Fgolem-r162-retention-ledger",token)
    if not re.fullmatch(r"[a-f0-9]{40}",d["sha"]) or d["encoding"]!="base64":raise ValueError("ledger encoding")
    state=json.loads(base64.b64decode("".join(d["content"].split()),validate=True))
    expected=[] if stage=="distill" else ["distill"]
    if stage not in ("distill","evaluate") or state!={"schema":"golem.r162.retention.v1","limit":2,"reservations":expected}:raise ValueError("invalid or spent ledger")
    state["reservations"].append(stage)
    receipt=request(URL,token,{"message":"Reserve bounded GOLEM R162 "+stage,"branch":REF,"sha":d["sha"],"content":base64.b64encode(compact(state)).decode()},method="PUT")
    commit=receipt["commit"]["sha"]
    if not re.fullmatch(r"[a-f0-9]{40}",commit):raise ValueError("missing commit")
    return commit
def external(token,payload,system):
    p=next(p for p in FREE_PROVIDERS if p.name=="openrouter-free")
    if p.model!="openrouter/free" or p.endpoint!="https://openrouter.ai/api/v1/chat/completions":raise ValueError("route drift")
    body={"model":p.model,"stream":False,"temperature":0,"max_tokens":1024,"provider":{"max_price":{"prompt":0,"completion":0},"ignore":["Groq"]},"messages":[{"role":"system","content":system},{"role":"user","content":compact(payload).decode()}],"response_format":{"type":"json_object"}}
    if not token or token.encode() in compact(body):raise ValueError("credential gate")
    start=time.monotonic();r=request(p.endpoint,token,body);ms=round((time.monotonic()-start)*1000)
    cost=r.get("usage",{}).get("cost")
    if cost is None or isinstance(cost,bool) or Decimal(str(cost))!=0 or not isinstance(r.get("model"),str) or not r["model"].endswith(":free") or str(r.get("provider","")).lower().startswith("groq"):raise ValueError("nonbillable not verified")
    c=r["choices"][0]
    if c["finish_reason"]!="stop" or c["message"].get("tool_calls"):raise ValueError("unfinished")
    def unique(pairs):
        d={}
        for k,v in pairs:
            if k in d:raise ValueError("duplicate")
            d[k]=v
        return d
    return json.loads(c["message"]["content"],object_pairs_hook=unique),{"model":r["model"],"cost_usd":"0","latency_ms":ms,"request_sha256":digest(body),"response_sha256":digest(r)}
def emit(**kw):print("GOLEM_R162 "+json.dumps(kw,sort_keys=True),flush=True)
def main(stage):
    d=json.loads(FIXTURE.read_text());p=Path(os.environ["RUNNER_TEMP"],"golem-r162-retained.json")
    if stage.startswith("reserve-"):
        s=stage.removeprefix("reserve-")
        commit=reserve(os.environ.get("GITHUB_TOKEN"),s)
        Path(os.environ["RUNNER_TEMP"],"golem-r162-"+s).write_text(commit)
        emit(status="RESERVED",stage=s,commit=commit);return
    if stage=="distill":
        commit=Path(os.environ["RUNNER_TEMP"],"golem-r162-distill").read_text()
        answer,meta=external(os.environ.get("JANUS_GOLEM_OPENROUTER_TOKEN"),{"rules":RULES,"training":d["training"]},"Select exactly one rule that best matches the labelled examples. Return JSON with only field rule, whose value is a listed rule ID.")
        if not isinstance(answer,dict) or set(answer)!={"rule"} or answer["rule"] not in RULES:raise ValueError("rule")
        rule=answer["rule"];train=score(d["training"],{r["id"]:predict(rule,r) for r in d["training"]})
        if train["correct"]!=train["n"]:raise ValueError("training verification failed")
        packet={"rule":rule,"training_score":train,"source":meta,"reservation_commit":commit,"fixture_sha256":digest(d),"weight_training":False}
        p.write_text(json.dumps(packet));emit(status="DISTILL_PASS",**packet);return
    if stage=="retention":
        if os.getenv("JANUS_GOLEM_OPENROUTER_TOKEN"):raise ValueError("offline retention must not have token")
        packet=json.loads(p.read_text());rule=packet["rule"]
        if packet["fixture_sha256"]!=digest(d):raise ValueError("fixture drift")
        rows=d["holdout"];b={r["id"]:predict("decline_first",r) for r in rows};a={r["id"]:predict(rule,r) for r in rows}
        emit(status="OFFLINE_RETENTION_PASS",rule=rule,group_B=score(rows,b),group_D=score(rows,a),external_requests=0,retained_rule_sha256=digest(packet),model_weight_training=False);return
    if stage=="evaluate":
        commit=Path(os.environ["RUNNER_TEMP"],"golem-r162-evaluate").read_text()
        rows=d["holdout"]
        ans,meta=external(os.environ.get("JANUS_GOLEM_OPENROUTER_TOKEN"),no_labels(rows),"Classify each synthetic case. CONFIRMED means independently audited intentional artificial Steam CCU. REVIEW means unexplained session-level pattern without proof. INSUFFICIENT means other evidence including NPC reports or a large decline alone. Return JSON mapping each H ID to one label; no extra text.")
        direct=score(rows,ans)
        packet=json.loads(p.read_text())
        rule=packet["rule"]
        # Selectivity replay: audited cases use retained rule; remaining use direct outputs.
        combined={r["id"]:predict(rule,r) if r["audited_counted_artificial_clients"] else ans[r["id"]] for r in rows}
        emit(status="FOUR_GROUP_PILOT_PASS",group_A=direct,group_B=score(rows,{r["id"]:predict("decline_first",r) for r in rows}),group_C_replay=score(rows,combined),group_D=score(rows,{r["id"]:predict(rule,r) for r in rows}),selective_replay_local_cases=sum(r["audited_counted_artificial_clients"] for r in rows),external_requests_total=2,independent_exam=False,native_gain_proven=False,retained_rule=rule,reservation_commit=commit,**meta);return
    raise ValueError("stage")
if __name__=="__main__":
    import sys
    try:main(sys.argv[1])
    except urllib.error.HTTPError as e:
        emit(status="HTTP_HOLD",http=e.code);raise SystemExit(1)
    except Exception as e:
        emit(status="HOLD",error_type=type(e).__name__);raise SystemExit(1)
