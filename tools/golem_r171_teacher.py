"""R17.1: two bounded free distillable teacher requests, strict synthetic curriculum."""
import base64,hashlib,json,os,re,sys,time,urllib.error
from decimal import Decimal
from pathlib import Path
from golem_r162_retention import request,compact,digest
URL="https://api.github.com/repos/Hawkar-usls/Janus_Genesis/contents/golem/R171_LEDGER.json"
REF="probe/golem-r171-nutrition-ledger"
API="https://openrouter.ai/api/v1/chat/completions"
OUT=Path(os.environ.get("RUNNER_TEMP","."))/"r171-teacher"
def strict(pairs):
    d={}
    for k,v in pairs:
        if k in d:raise ValueError("duplicate key")
        d[k]=v
    return d
def reserve(stage):
    token=os.environ["GITHUB_TOKEN"]
    d=request(URL+"?ref=probe%2Fgolem-r171-nutrition-ledger",token)
    expected=[] if stage=="father" else ["father"]
    if stage not in ("father","spirit","recovery") or not re.fullmatch(r"[a-f0-9]{40}",d["sha"]) or d["encoding"]!="base64":raise ValueError("ledger")
    s=json.loads(base64.b64decode("".join(d["content"].split()),validate=True),object_pairs_hook=strict)
    if s!={"schema":"golem.r171.v1","limit":2,"reservations":expected}:raise ValueError("spent or malformed ledger")
    s["reservations"].append(stage)
    r=request(URL,token,{"message":"Reserve R171 "+stage,"branch":REF,"sha":d["sha"],"content":base64.b64encode(compact(s)).decode()},method="PUT")
    sha=r["commit"]["sha"]
    if not re.fullmatch(r"[a-f0-9]{40}",sha):raise ValueError("reservation")
    OUT.mkdir(exist_ok=True);(OUT/(stage+".reservation")).write_text(sha)
    print("R171_RESERVE",stage,sha,flush=True)
def cases(start=1,n=24):
    result=[]
    for i in range(n):
        lang="ru" if i%2 else "en"; a=start+i//2; yes=(i//2)%2==0; b=a if yes else a+1
        result.append({"id":f"T{i:02}","lang":lang,"a":a,"b":b})
    return result
def gold(t):
    return ("да" if t["a"]==t["b"] else "нет") if t["lang"]=="ru" else ("yes" if t["a"]==t["b"] else "no")
def prompt(t,variant):
    a,b=t["a"],t["b"]
    q=({"ru":[f"x={a}, y={b}. x равно y?",f"x={a}, y={b}. Они равны?"],"en":[f"x={a}, y={b}. Is x equal to y?",f"x={a}, y={b}. Are they equal?"]}[t["lang"]])[variant]
    return q+"\nA:"
def call(stage,payload,system):
    token=os.environ["JANUS_GOLEM_OPENROUTER_TOKEN"]
    res=(OUT/(stage+".reservation")).read_text()
    if not token or not re.fullmatch(r"[a-f0-9]{40}",res):raise ValueError("credential or reservation")
    body={"model":"openrouter/free","stream":False,"temperature":0,"max_tokens":1400,
          "provider":{"max_price":{"prompt":0,"completion":0,"request":0},"enforce_distillable_text":True,"ignore":["Groq"]},
          "messages":[{"role":"system","content":system},{"role":"user","content":compact(payload).decode()}],
          "response_format":{"type":"json_object"}}
    if stage=="recovery":
        body["model"]="nvidia/nemotron-3.5-super-vl:free"
        body["max_tokens"]=4096
        body["reasoning"]={"effort":"low"}
    if token.encode() in compact(body):raise ValueError("credential gate")
    started=time.monotonic();r=request(API,token,body)
    u=r.get("usage",{});cost=u.get("cost");model=r.get("model");provider=r.get("provider","")
    if cost is None or isinstance(cost,bool) or Decimal(str(cost))!=0 or not isinstance(model,str) or not model.endswith(":free") or str(provider).lower().startswith("groq"):raise ValueError("free route unverified")
    c=r["choices"][0];m=c["message"]
    # Persist only constrained parsed data, never log arbitrary provider text.
    meta={"role":stage,"model":model,"provider":str(provider)[:120],"cost_usd":"0","reservation_commit":res,"request_sha256":digest(body),"response_sha256":digest(r),"latency_ms":round((time.monotonic()-started)*1000),"tokens":{k:v for k,v in u.items() if k in ("prompt_tokens","completion_tokens","total_tokens") and type(v) is int},"distillable_route_required":True,"finish_reason":c.get("finish_reason")}
    (OUT/(stage+".meta.json")).write_text(json.dumps(meta,ensure_ascii=False))
    print("R171_API "+json.dumps(meta,sort_keys=True),flush=True)
    if c.get("finish_reason")!="stop" or m.get("tool_calls"):raise ValueError("incomplete")
    answer=json.loads(m["content"],object_pairs_hook=strict)
    return answer,meta
def validate_father(ans,rows):
    if not isinstance(ans,dict) or set(ans)!={t["id"] for t in rows}:raise ValueError("teacher schema")
    good=[];bad=[]
    for t in rows:
        v=ans[t["id"]]
        if isinstance(v,list) and len(v)==2 and type(v[0]) is int and v[0] in (0,1) and type(v[1]) is str and v[1]==gold(t):
            good.append({"task":t,"variant":v[0],"answer":v[1]})
        else:bad.append(t["id"])
    return good,bad
def main(stage):
    if stage.startswith("reserve-"):reserve(stage[8:]);return
    rows=cases()
    if stage=="father":
        payload=[{**t,"variants":[prompt(t,0),prompt(t,1)]} for t in rows]
        ans,meta=call(stage,payload,"For each ID choose either wording variant 0 or 1, varying the choices, and answer the equality question. For en use exactly yes/no; for ru exactly да/нет. Return one JSON object mapping every ID to [integer variant, lowercase answer]. No other fields.")
        good,bad=validate_father(ans,rows)
        packet={"verified":good,"rejected_ids":bad,"meta":meta}
        (OUT/"father.json").write_text(json.dumps(packet,ensure_ascii=False))
        print("R171_FATHER",len(good),len(bad),flush=True)
        if len(good)<16:raise ValueError("insufficient verified examples")
    elif stage=="recovery":
        payload=[{"id":t["id"],"lang":t["lang"],"a":t["a"],"b":t["b"]} for t in rows]
        ans,meta=call(stage,payload,"Return only a JSON object mapping every ID to [0 or 1 wording choice, answer]. Alternate wording choices if possible. Answer equality a=b with exactly yes/no for en, да/нет for ru. Do not explain.")
        verified,bad=validate_father(ans,rows)
        packet={"schema":"golem.r171.curriculum.v1","rows":verified,"father":meta,"spirit":None,"father_rejected":bad,"critic_rejected":[],"review":"exact deterministic oracle only; no external critic"}
        packet["sha256"]=digest(packet)
        (OUT/"curriculum.json").write_text(json.dumps(packet,ensure_ascii=False))
        print("R171_CURRICULUM "+json.dumps({"rows":len(verified),"sha256":packet["sha256"],"variants":{str(i):sum(r["variant"]==i for r in verified) for i in (0,1)}}),flush=True)
        if len(verified)<16 or any(sum(r["task"]["lang"]==l and r["answer"]==a for r in verified)<2 for l,a in (("ru","да"),("ru","нет"),("en","yes"),("en","no"))):raise ValueError("insufficient balanced examples")
    elif stage=="spirit":
        f=json.loads((OUT/"father.json").read_text());good=f["verified"]
        ans,meta=call(stage,good,"Review each teacher example. Return a JSON object mapping each task.id to boolean true if its answer is correct for equality and language, otherwise false. No extra text.")
        if not isinstance(ans,dict) or set(ans)!={r["task"]["id"] for r in good} or any(type(v) is not bool for v in ans.values()):raise ValueError("critic schema")
        verified=[r for r in good if ans[r["task"]["id"]] and r["answer"]==gold(r["task"])]
        packet={"schema":"golem.r171.curriculum.v1","rows":verified,"father":f["meta"],"spirit":meta,"father_rejected":f["rejected_ids"],"critic_rejected":[r["task"]["id"] for r in good if not ans[r["task"]["id"]]]}
        packet["sha256"]=digest(packet)
        (OUT/"curriculum.json").write_text(json.dumps(packet,ensure_ascii=False))
        print("R171_CURRICULUM "+json.dumps({"rows":len(verified),"sha256":packet["sha256"],"variants":{str(i):sum(r["variant"]==i for r in verified) for i in (0,1)}}),flush=True)
        if len(verified)<16 or any(sum(r["task"]["lang"]==l and r["answer"]==a for r in verified)<2 for l,a in (("ru","да"),("ru","нет"),("en","yes"),("en","no"))):raise ValueError("insufficient balanced examples")
    else:raise ValueError("stage")
if __name__=="__main__":
    try:main(sys.argv[1])
    except urllib.error.HTTPError as e:print("R171_HTTP_HOLD",e.code,flush=True);raise SystemExit(1)
    except Exception as e:print("R171_HOLD",type(e).__name__,flush=True);raise SystemExit(1)
