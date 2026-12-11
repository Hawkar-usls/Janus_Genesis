"""OSIRIS R2A: two DQN policies schedule native BEETLE -> GENESIS cold replay.
Only original public ACKed bytes; no writeback, no authority, no synthetic packets.
Training uses real native bridge transitions for prefix <=60, evaluation suffix.
This is one-link recovery scheduling, NOT autonomous whole-organism assembly.
"""
from __future__ import annotations
import argparse, hashlib, json, random, shutil, sys, time, subprocess
from pathlib import Path
import torch
from torch import nn
import torch.nn.functional as F
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools.genesis_beetle_memory_bridge import sync
A=(1,4,16,32)
SEEDS=(231,232,233)
CUT=60
END=111
def need(v,s):
    if not v:raise ValueError(s)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def blob(p):
    b=p.read_bytes();return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
def write(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+"\n")
def head(p):return subprocess.check_output(["git","-C",str(p),"rev-parse","HEAD"],text=True).strip()
def net():return nn.Sequential(nn.Linear(5,32),nn.ReLU(),nn.Linear(32,len(A)))
def main():
    ap=argparse.ArgumentParser()
    for k in ("inbox","producer","home","out"):ap.add_argument("--"+k,type=Path,required=True)
    a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True);torch.set_num_threads(1)
    inbox=a.inbox/"data/beetle-inbox"
    qp=a.producer/"data/beetle-state/mirrors/Hawkar-usls__Janus_Genesis/delivery.json"
    real=a.home/"state/habitat_cloud_home/memory/beetle"
    need(blob(inbox/"ACK.json")=="95f1143376467690cf3c3945037295ecc36a5223","ACK_DRIFT")
    need(blob(qp)=="e94abec3e9106358375d0fe2c9de48156d8f64d5","QUEUE_DRIFT")
    need(blob(real/"CURSOR.json")=="3a1d0706152c31c9d93ead4f08f43b9ca2cb9df5","HOME_DRIFT")
    queue=json.loads(qp.read_bytes());ack=json.loads((inbox/"ACK.json").read_bytes())
    expected=json.loads((real/"CURSOR.json").read_bytes())
    need(len(queue["entries"])==ack["last_sequence"]==expected["last_sequence"]==END,"COHORT")
    need(sha(real/"CONTEXT.json")==expected["context_sha256"],"REAL_CONTEXT")
    plan={"schema":"janus.osiris.native_link_replay.r2a.plan","pins":{"inbox":head(a.inbox),"producer":head(a.producer),"home":head(a.home)},
          "cut":CUT,"end":END,"actions":list(A),"seeds":list(SEEDS),"reward":"loaded/111 - 0.02 per invocation - 0.001 * CPU seconds",
          "scope":"one native data-ingestion connection, isolated replay; no source writeback"}
    write(a.out/"plan.json",plan)
    base=a.out/"prefixes";base.mkdir()
    # Actual prior prefix states, generated only via native handler on genuine packets.
    rolling=base/"0";rolling.mkdir()
    for i in range(1,CUT+1):
        dest=base/str(i);shutil.copytree(rolling,dest)
        r=sync(inbox,dest,queue,max_batches=1)
        need(r["loaded"]==1 and r["last_sequence"]==i,"PREFIX")
        rolling=dest
    def state(i,end,who):
        # Only the currently visible next packet size; no future outcome features.
        nxt=queue["entries"][min(i,END-1)]["batch_id"]
        size=(inbox/"batches"/(nxt+".json")).stat().st_size if i<end else 0
        return torch.tensor([i/END,(end-i)/END,min(size/4000000,1),float(who),float(i==0)],dtype=torch.float32)
    def runstep(home,i,end,k):
        n=min(A[k],end-i);need(n>0,"EMPTY_STEP")
        start=time.process_time();r=sync(inbox,home,queue,max_batches=n);cpu=time.process_time()-start
        need(r["loaded"]==n and r["last_sequence"]==i+n,"NATIVE_TRANSITION")
        need(r["scientific_authority_delta"]==0,"AUTHORITY")
        return i+n,n/END-.02-.001*cpu,cpu,r
    # Each transition label comes from a real call of the original bridge.
    table={};tmp=a.out/"_probe"
    for i in range(CUT):
        for k in range(len(A)):
            shutil.copytree(base/str(i),tmp)
            j,reward,cpu,r=runstep(tmp,i,CUT,k)
            table[(i,k)]=(j,reward,cpu)
            shutil.rmtree(tmp)
    write(a.out/"native-training-transitions.json",[{"prefix":i,"action":A[k],"next":j,"reward":r,"cpu":cpu} for (i,k),(j,r,cpu) in table.items()])
    def train(seed):
        rng=random.Random(seed);torch.manual_seed(seed)
        ms=[net(),net()];ts=[net(),net()];opts=[torch.optim.Adam(m.parameters(),lr=.003) for m in ms]
        for m,t in zip(ms,ts):t.load_state_dict(m.state_dict())
        replay=[[],[]];updates=[0,0]
        for ep in range(160):
            i=rng.randrange(CUT);who=0
            while i<CUT:
                x=state(i,CUT,who)
                with torch.no_grad():k=rng.randrange(len(A)) if rng.random()<max(.12,1-ep/130) else int(ms[who](x).argmax())
                j,r,_=table[(i,k)]
                replay[who].append((x,k,r,state(j,CUT,1-who),j==CUT));replay[who]=replay[who][-512:]
                if len(replay[who])>=16:
                    xs,ks,rs,ys,done=zip(*rng.sample(replay[who],16))
                    q=ms[who](torch.stack(xs)).gather(1,torch.tensor(ks)[:,None]).squeeze(1)
                    with torch.no_grad():target=torch.tensor(rs)+.98*ts[1-who](torch.stack(ys)).max(1).values*(1-torch.tensor(done,dtype=torch.float32))
                    loss=F.smooth_l1_loss(q,target);need(bool(torch.isfinite(loss)),"LOSS")
                    opts[who].zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(ms[who].parameters(),1.,error_if_nonfinite=True);opts[who].step();updates[who]+=1
                i=j;who=1-who
            if ep%5==0:
                for m,t in zip(ms,ts):t.load_state_dict(m.state_dict())
        return ms,updates
    results=[]
    for seed in SEEDS:
        ms,updates=train(seed);torch.save({"state_list":[m.state_dict() for m in ms],"scope":"research_only"},a.out/f"dqn-{seed}.pt")
        for policy in ("fixed_max","random","dqn"):
            home=a.out/f"{seed}-{policy}";shutil.copytree(base/str(CUT),home)
            i=CUT;who=0;rng=random.Random(seed);trace=[];score=cpu=0.
            while i<END:
                with torch.no_grad():k=len(A)-1 if policy=="fixed_max" else rng.randrange(len(A)) if policy=="random" else int(ms[who](state(i,END,who)).argmax())
                j,r,c,receipt=runstep(home,i,END,k);score+=r;cpu+=c
                trace.append({"agent":who,"from":i,"to":j,"batch_limit":A[k],"reward":r,"cpu":c,"context_sha256":receipt["context_sha256"]})
                i=j;who=1-who
            folder=home/"memory/beetle";cur=json.loads((folder/"CURSOR.json").read_bytes())
            need(all(cur[k]==expected[k] for k in ("last_sequence","batch_id","sha256","rolling_sha256","context_sha256")),"COLD_CONTEXT_MISMATCH")
            need(sha(folder/"CONTEXT.json")==expected["context_sha256"],"CONTEXT_BYTES")
            again=sync(inbox,home,queue,max_batches=1)
            need(again["status"]=="UP_TO_DATE" and again["loaded"]==0,"REPLAY")
            row={"seed":seed,"policy":policy,"updates":updates if policy=="dqn" else [0,0],"score":score,"cpu":cpu,"calls":len(trace),"restored_batches":END-CUT,"exact_context":True,"idempotent":True,"trace":trace}
            results.append(row);write(home/"receipt.json",row)
            print("OSIRIS_R2A_ARM",json.dumps({k:v for k,v in row.items() if k!="trace"}),flush=True)
    report={"schema":"janus.osiris.native_link_replay.r2a.result","plan_sha256":sha(a.out/"plan.json"),"real_training_transitions":len(table),"results":results,
            "native_bridge_replayed":True,"whole_organism_assembly":False,"live_state_mutation":False,"native_croft_execution":False,"independent_attestation":False,"gs_delta":0}
    write(a.out/"result.json",report)
    # Small visual audit of actual sequence; no fabricated progress.
    lines=["<!doctype html><meta charset=utf-8><title>OSIRIS R2A</title><style>body{font:16px system-ui;max-width:950px;margin:2rem auto}progress{width:90%;height:22px}table{border-collapse:collapse}td,th{padding:7px;border:1px solid #ccc}</style><h1>BEETLE → GENESIS: native cold replay</h1><p>Isolated real-packet replay, not live assembly.</p>"]
    for r in results:
        lines.append(f"<h2>{r['policy']} / {r['seed']}</h2><p>{r['calls']} native calls; exact context restored</p><table><tr><th>Agent</th><th>From</th><th>To</th><th>Progress</th></tr>")
        for t in r["trace"]:lines.append(f"<tr><td>{t['agent']}</td><td>{t['from']}</td><td>{t['to']}</td><td><progress max=111 value={t['to']}></progress></td></tr>")
        lines.append("</table>")
    (a.out/"assembly.html").write_text("".join(lines),encoding="utf-8")
    shutil.rmtree(base)
if __name__=="__main__":main()
