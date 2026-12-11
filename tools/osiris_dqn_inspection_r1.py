"""OSIRIS R1 DQN planning pilot on original CROFT/DEMIURGE inventories.
Read-only, fixed public Git objects; no autonomous code execution or mutations.
Two small DQN policies choose inspection order, not changes to the organism.
"""
from __future__ import annotations
import argparse, hashlib, html, json, random, re, subprocess, os
from pathlib import Path
import torch
from torch import nn
import torch.nn.functional as F

OLD="48772352663"
NEW="48816547406"
N=24
BUDGET=12
SEEDS=(193,194,195)
def need(ok,msg):
    if not ok:raise ValueError(msg)
def digest(b):return hashlib.sha256(b).hexdigest()
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
def load(root,rid):
    p=root/"scout_swarm/outbox/runs"/rid/"OSIRIS_REASSEMBLY_RECEIPT.json"
    b=p.read_bytes();d=json.loads(b)
    need(d["run_id"]==rid and d["schema"]=="janus.osiris.reassembly_receipt.v1","RECEIPT_ID")
    need(d["inventories_received"]==17 and len(d["rows"])==17,"ROSTER")
    tasks=[]
    for row in sorted(d["rows"],key=lambda x:x["agent_id"]):
        repo=row["target_repo"];commit=row["target_commit"]
        need(re.fullmatch(r"Hawkar-usls/[A-Za-z0-9_.-]+",repo) and re.fullmatch("[0-9a-f]{40}",commit),"PIN")
        base={"agent":row["agent_id"],"repo":repo,"commit":commit}
        tasks.append(dict(base,kind="commit",path="",expected=commit))
        for f in sorted(row["expected"],key=lambda f:f["path"]):
            need(re.fullmatch(r"[A-Za-z0-9_./-]+",f["path"]) and ".." not in f["path"].split("/"),"PATH")
            need(re.fullmatch("[0-9a-f]{40}",f["git_blob"]),"BLOB")
            tasks.append(dict(base,kind="fragment",path=f["path"],expected=f["git_blob"]))
    need(len(tasks)==N,"TASK_COUNT")
    return tasks,digest(b)
def api(endpoint):
    # GET only; no execution of source contents; errors remain UNKNOWN.
    try:
        p=subprocess.run(["gh","api","--method","GET",endpoint],capture_output=True,text=True,timeout=20)
        return json.loads(p.stdout) if p.returncode==0 else None
    except (ValueError,OSError,subprocess.TimeoutExpired):return None
def verify(t):
    suffix="commits/"+t["commit"] if t["kind"]=="commit" else "contents/"+t["path"]+"?ref="+t["commit"]
    obj=api("repos/"+t["repo"]+"/"+suffix)
    if not isinstance(obj,dict):return "UNKNOWN"
    return "PIN_MATCH" if obj.get("sha")==t["expected"] else "PIN_MISMATCH"
def features(done,tasks,actor):
    return torch.tensor([float(x) for x in done]+[float(t["kind"]=="fragment") for t in tasks]+[float(actor)],dtype=torch.float32)
def reward(t,status):
    # Explicit utility chosen for this inspection pilot, NOT Gear Score.
    if status!="PIN_MATCH":return -0.25
    return 2.0 if t["kind"]=="fragment" else 1.0
def masked(q,done):
    return q.masked_fill(torch.tensor(done,dtype=torch.bool),-1e9)
def train(tasks,seed):
    random.seed(seed);torch.manual_seed(seed)
    agents=[nn.Sequential(nn.Linear(2*N+1,32),nn.ReLU(),nn.Linear(32,N)) for _ in range(2)]
    targets=[nn.Sequential(nn.Linear(2*N+1,32),nn.ReLU(),nn.Linear(32,N)) for _ in range(2)]
    opts=[torch.optim.Adam(m.parameters(),lr=.003) for m in agents]
    for m,t in zip(agents,targets):t.load_state_dict(m.state_dict())
    replay=[[],[]];updates=[0,0]
    for episode in range(100):
        done=[False]*N
        for step in range(BUDGET):
            i=step%2;m=agents[i];x=features(done,tasks,i)
            avail=[k for k,v in enumerate(done) if not v]
            eps=max(.1,1-episode/80)
            with torch.no_grad():k=random.choice(avail) if random.random()<eps else int(masked(m(x),done).argmax())
            done[k]=True
            # Historical inventory reports these pins present; replay label only.
            r=reward(tasks[k],"PIN_MATCH")
            # Shared next state; other agent acts next. Cooperative Bellman target.
            replay[i].append((x,k,r,features(done,tasks,1-i),done.copy(),step==BUDGET-1))
            replay[i]=replay[i][-512:]
            if len(replay[i])<16:continue
            batch=random.sample(replay[i],16)
            xs,ks,rs,nxs,masks,ends=zip(*batch)
            q=m(torch.stack(xs)).gather(1,torch.tensor(ks)[:,None]).squeeze(1)
            with torch.no_grad():
                nextq=targets[1-i](torch.stack(nxs)).masked_fill(torch.tensor(masks),-1e9).max(1).values
                y=torch.tensor(rs)+.95*nextq*(1-torch.tensor(ends,dtype=torch.float32))
            loss=F.smooth_l1_loss(q,y)
            need(bool(torch.isfinite(loss)),"DQN_NONFINITE")
            opts[i].zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True);opts[i].step();updates[i]+=1
        if episode%5==0:
            for m,t in zip(agents,targets):t.load_state_dict(m.state_dict())
    return agents,updates
def rollout(tasks,statuses,policy,seed,models=None):
    rng=random.Random(seed);done=[False]*N;rows=[];score=0.
    for step in range(BUDGET):
        i=step%2;avail=[k for k,v in enumerate(done) if not v]
        if policy=="random":k=rng.choice(avail)
        elif policy=="fixed":k=max(avail,key=lambda z:tasks[z]["kind"]=="fragment")
        else:
            with torch.no_grad():k=int(masked(models[i](features(done,tasks,i)),done).argmax())
        done[k]=True;r=reward(tasks[k],statuses[k]);score+=r
        rows.append(dict(tasks[k],step=step+1,actor="DQN-A" if i==0 else "DQN-B",status=statuses[k],reward=r,cumulative=score))
    return {"policy":policy,"seed":seed,"score":score,"verified":sum(x["status"]=="PIN_MATCH" for x in rows),"fragments_verified":sum(x["status"]=="PIN_MATCH" and x["kind"]=="fragment" for x in rows),"trace":rows}
def main():
    p=argparse.ArgumentParser();p.add_argument("--demiurge",type=Path,required=True);p.add_argument("--registry",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True);torch.set_num_threads(1)
    mission=a.registry/"data/JANUS-CROFT-GENESIS-DEMIURGE-OSIRIS-REASSEMBLY-R1-2026-12-11-v1.0.json"
    data=json.loads(mission.read_bytes());need(data["mission"]=="OSIRIS_REASSEMBLY_R1","CROFT_MISSION")
    old,oh=load(a.demiurge,OLD);new,nh=load(a.demiurge,NEW)
    need([(t["agent"],t["kind"],t["path"]) for t in old]==[(t["agent"],t["kind"],t["path"]) for t in new],"ROSTER_DRIFT")
    # Verify all fixed exam objects once before the offline comparison; the
    # policies receive only the observed status of their selected actions.
    statuses=[verify(t) for t in new]
    results=[];updates=[]
    for seed in SEEDS:
        models,u=train(old,seed);updates.append(u)
        for policy in ("random","fixed","dqn"):results.append(rollout(new,statuses,policy,seed,models))
        torch.save({"agents":[m.state_dict() for m in models],"scope":"inspection_only"},a.out/f"dqn-{seed}.pt")
    report={"schema":"janus.osiris.dqn.inspection.r1","status":"INSPECTION_PILOT_ONLY__RESTORATION_HOLD","run":os.getenv("GITHUB_RUN_ID"),
            "croft_mission_sha256":digest(mission.read_bytes()),"training_receipt_sha256":oh,"exam_receipt_sha256":nh,
            "real_inventory_tasks":N,"pin_statuses":[dict(t,status=s) for t,s in zip(new,statuses)],
            "updates":updates,"comparisons":results,"same_roster_between_snapshots":True,"independent_generalization":False,
            "native_croft_execution":False,"production_assembly":False,"authority_delta":0,"gs_delta":0,"paid_api_calls":0}
    write(a.out/"result.json",report)
    body=["<!doctype html><meta charset='utf-8'><title>OSIRIS · DQN inspection</title><style>body{font:16px system-ui;background:#101827;color:#eee;max-width:1100px;margin:32px auto;padding:20px}table{border-collapse:collapse;width:100%}td,th{border:1px solid #475569;padding:7px}h2{color:#a5d8ff}small{color:#aab}</style><h1>OSIRIS · DQN × CROFT</h1><p>Воспроизведение порядка проверки реальных фрагментов. Не физическая сборка и не допуск к исполнению.</p>"]
    for r in results:
        body.append(f"<h2>{r['policy']} · seed {r['seed']} · {r['score']:.2f}</h2><table><tr><th>Шаг</th><th>Агент</th><th>Орган</th><th>Объект</th><th>Проверка</th><th>Награда</th></tr>")
        for x in r["trace"]:
            body.append("<tr>"+"".join("<td>"+html.escape(str(v))+"</td>" for v in (x["step"],x["actor"],x["repo"],x["path"] or x["commit"],x["status"],x["cumulative"]))+"</tr>")
        body.append("</table>")
    (a.out/"inspection.html").write_text("".join(body),encoding="utf-8")
    print("OSIRIS_DQN_RESULT",json.dumps({"pins":{s:statuses.count(s) for s in set(statuses)},"updates":updates,"scores":[[r["policy"],r["seed"],r["score"]] for r in results],"gs_delta":0}),flush=True)
if __name__=="__main__":main()
