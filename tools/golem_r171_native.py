"""R171 actual teacher-conditioned weights, isolated CPU, no API credentials."""
import copy,hashlib,json,random,sys,os
from pathlib import Path
import torch
import torch.nn.functional as F
from golem_r171_teacher import cases,gold,prompt,digest,validate_father
PIN="06d7e6228ca9aef2dc58eb55fe1c805aa3b66e4f8fb90b0e946ce6af47b1a662"
def main(root,packet,out):
    if os.getenv("JANUS_GOLEM_OPENROUTER_TOKEN"):raise ValueError("unexpected API credential")
    root=Path(root).resolve();out=Path(out);out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(root))
    from janus_model.model import JanusTinyTransformer,JanusModelConfig,ByteTokenizer as T,parameter_count
    from janus_model.checkpoint_admission import preflight,checked_config
    from nimb_r2 import Journal
    d=json.loads(Path(packet).read_text());seal=d.pop("sha256")
    assert digest(d)==seal and d["schema"]=="golem.r171.curriculum.v1"
    assert all(m["distillable_route_required"] is True and m["cost_usd"]=="0" for m in (d["father"],d["spirit"]) if m is not None)
    assert d["spirit"] is not None or (d["father"]["role"]=="recovery" and d.get("review")=="exact deterministic oracle only; no external critic")
    rows=d["rows"];known={t["id"]:t for t in cases()}
    assert len(rows)>=16 and len({r["task"]["id"] for r in rows})==len(rows)
    assert all(r["task"]==known[r["task"]["id"]] and r["answer"]==gold(r["task"]) and type(r["variant"]) is int and r["variant"] in (0,1) for r in rows)
    p=root/"janus_model/checkpoints/promoted.pt";assert preflight(p,expected_sha256=PIN)==PIN
    torch.set_num_threads(2);torch.manual_seed(171);torch.use_deterministic_algorithms(True)
    obj=torch.load(p,map_location="cpu",weights_only=True)
    base=JanusTinyTransformer(JanusModelConfig.from_dict(checked_config(obj["config"])));base.load_state_dict(obj["model_state"],strict=True);base.eval()
    assert parameter_count(base)==446208
    j=Journal(out/"experience.sqlite");s=j.state({"checkpoint":PIN});b=j.fork(0,s)
    j.record(b,"teacher","SUCCESS",{"packet":d,"sha256":seal})
    # Test inputs never sent to API. Same authored test job, not independent external blind.
    exam=[]
    for i in range(16):
        for lang in ("en","ru"):
            a=50+i; t={"id":f"E{i}-{lang}","lang":lang,"a":a,"b":a if i%2==0 else a+1}
            exam.append(t)
    def batch(rs,teacher):
        xx=[];yy=[]
        for r in rs:
            q=prompt(r["task"],r["variant"] if teacher else 0)
            pre=T.encode(q,bos=True);seq=pre+T.encode(r["answer"]+"\n")
            assert len(seq)<=129
            xx.append(seq[:-1]);yy.append([-100]*(len(pre)-1)+seq[len(pre):])
        n=max(map(len,xx));return torch.tensor([x+[0]*(n-len(x)) for x in xx]),torch.tensor([y+[-100]*(n-len(y)) for y in yy])
    raw=(root/"janus_model/eval/JANUS_ANCHOR_EVAL-v1.txt").read_bytes()
    assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()=="63633267137d0130db3c3cde045f91fef895b38f"
    @torch.no_grad()
    def anchor(m):
        ids=[256]+list(raw);total=0.;count=0
        for i in range(0,len(ids)-1,128):
            seg=ids[i:i+129];z,_=m(torch.tensor([seg[:-1]]));y=torch.tensor(seg[1:])
            total+=float(F.cross_entropy(z[0],y,reduction="sum"));count+=len(y)
        return total/count
    @torch.no_grad()
    def evaluate(m):
        m.eval();scores={};answers={};groups={"ru":0,"en":0};pairs=0
        for i,t in enumerate(exam):
            cf={**t,"b":t["a"]+1 if t["b"]==t["a"] else t["a"]}
            ok=[]
            for k,q in enumerate((t,cf)):
                ids=T.encode(prompt(q,i%2),bos=True);pred=[];ended=False
                for _ in range(10):
                    z,_=m(torch.tensor([ids+pred]));v=int(z[0,-1].argmax())
                    if v in (10,257):ended=True;break
                    pred.append(v)
                a=T.decode(pred).strip();key=t["id"]+":"+str(k);scores[key]=ended and a==gold(q);answers[key]=a;ok.append(scores[key])
            groups[t["lang"]]+=int(ok[0]);pairs+=int(all(ok))
        return {"items":scores,"answers":answers,"correct":sum(scores.values()),"groups":groups,"paired_both":pairs,"anchor_nll":anchor(m)}
    base_score=evaluate(base);variants={}
    replay=[T.encode(t,bos=True) for t in ("A verified note is a record.","Memory keeps a prior state.","A result can be checked independently.","A question can have an answer.")]
    for name,use_teacher,selective,steps in (("oracle_control",False,True,120),("api_selective",True,True,120),("api_full_replay",True,False,120)):
        m=copy.deepcopy(base);torch.manual_seed(171);m.train()
        if selective:
            for k,v in m.named_parameters():v.requires_grad_(k.startswith("blocks.layers.1.") or k.startswith("norm."))
        params=[v for v in m.parameters() if v.requires_grad];opt=torch.optim.AdamW(params,lr=0.0005)
        rng=random.Random(171)
        for step in range(steps):
            x,y=batch(rng.sample(rows,8),use_teacher);z,_=m(x)
            loss=F.cross_entropy(z.reshape(-1,258),y.reshape(-1),ignore_index=-100)
            rx=torch.tensor([replay[step%len(replay)]])
            with torch.no_grad():ref,_=base(rx)
            zz,_=m(rx);loss=loss+2*F.kl_div(F.log_softmax(zz[0],dim=-1),F.softmax(ref[0],dim=-1),reduction="batchmean")
            assert bool(loss.isfinite());opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(params,1.0);opt.step()
        score=evaluate(m);lost=sum(v and not score["items"][k] for k,v in base_score["items"].items())
        delta=score["anchor_nll"]-base_score["anchor_nll"]
        gate=score["paired_both"]>base_score["paired_both"] and lost==0 and delta<=0.02
        path=out/(name+".pt");torch.save({"config":m.config.to_dict(),"model_state":m.state_dict()},path)
        sha=hashlib.sha256(path.read_bytes()).hexdigest()
        child=j.fork(0,j.state({"checkpoint":sha}),b,name)
        result={"score":score,"anchor_delta":delta,"lost":lost,"research_gate":gate,"weights_sha256":sha,"steps":steps,"teacher_wording":use_teacher}
        j.record(child,"exam","SUCCESS" if gate else "FAILURE",result)
        before=j.memory();j.restore(child,s,"rollback");assert before==j.memory()
        variants[name]=result
    assert hashlib.sha256(p.read_bytes()).hexdigest()==PIN
    result={"schema":"golem.r171.native.v1","baseline":base_score,"arms":variants,"curriculum_sha256":seal,"rows":len(rows),"exam_items":64,"paired_tasks":32,"memory":j.memory(),"production_changed":False,"independent_external_exam":False,"native_trinity_proven":False}
    result["receipt_sha256"]=digest(result);(out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    def small(x):return {k:v for k,v in x.items() if k not in ("items","answers")}
    print("R171_NATIVE "+json.dumps({"baseline":small(base_score),"arms":{k:{**{a:b for a,b in v.items() if a!="score"},"score":small(v["score"])} for k,v in variants.items()},"receipt_sha256":result["receipt_sha256"]},sort_keys=True),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
