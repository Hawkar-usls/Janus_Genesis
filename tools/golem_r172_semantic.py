"""R17.2: paired semantic learning, real prior API curriculum, source-pinned organs.
No API requests, no active model changes, same-owner synthetic exam."""
import copy,hashlib,json,math,os,random,sys,time
from pathlib import Path
import torch
import torch.nn.functional as F
from golem_r171_teacher import cases,gold,prompt,digest
from nimb_r2 import Journal
from chronos_native_r20 import Predictor
from samurai_r52_selective_intelligence import session
PIN="06d7e6228ca9aef2dc58eb55fe1c805aa3b66e4f8fb90b0e946ce6af47b1a662"
CURRICULUM="ee9d0bddccdcb01fd385ef8c46e6a73dd94172395480dc3f66077c784ca17b34"
def make_pair(a,b,lang,variant):
    assert type(a)==type(b)==int and a!=b and 0<=a<=99 and 0<=b<=99
    return [{"lang":lang,"a":a,"b":x,"variant":variant} for x in (a,b)]
def exact(r):return gold(r)
def select(pairs):
    """Use original SAMURAI three-valued query engine as evidence check.
    Oracle-derived synthetic facts are authoritative for the specified equality task,
    external teacher assertions are not promoted to facts."""
    flat=[r for p in pairs for r in p];ids=[digest(r) for r in flat]
    facts=tuple((k,r["a"]==r["b"],"synthetic") for k,r in zip(ids,flat))
    verdict,stats=session(facts,(tuple(ids),),"adaptive")
    assert all(v==("TRUE" if r["a"]==r["b"] else "FALSE") for r,v in zip(flat,verdict))
    assert all(len(p)==2 and exact(p[0])!=exact(p[1]) for p in pairs)
    assert len(ids)==len(set(ids))
    return pairs,stats
def generate(values,seed):
    rng=random.Random(seed);result=[]
    for a in values:
        for lang in ("en","ru"):
            for variant in (0,1):
                b=rng.choice([x for x in range(10,100) if x!=a])
                result.append(make_pair(a,b,lang,variant))
    return result
def main(root,packet,out):
    assert not os.getenv("JANUS_GOLEM_OPENROUTER_TOKEN")
    root=Path(root).resolve();out=Path(out);out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(root))
    from janus_model.model import JanusTinyTransformer,JanusModelConfig,ByteTokenizer as T,parameter_count
    from janus_model.checkpoint_admission import preflight,checked_config
    d=json.loads(Path(packet).read_text());seal=d.pop("sha256")
    assert seal==CURRICULUM==digest(d) and d["father"]["cost_usd"]=="0" and d["father"]["distillable_route_required"] is True
    known={t["id"]:t for t in cases()};assert len(d["rows"])==24 and len({r["task"]["id"] for r in d["rows"]})==24
    assert all(r["task"]==known[r["task"]["id"]] and r["answer"]==gold(r["task"]) and type(r["variant"]) is int and r["variant"] in (0,1) for r in d["rows"])
    # Preserve actual API wording selections; generate the opposite answer by oracle.
    api=[]
    for r in d["rows"]:
        t=r["task"];a=t["a"];other=t["b"] if t["b"]!=a else a+1
        api.append(make_pair(a,other,t["lang"],r["variant"]))
    train_values=[x for x in range(20,100) if x%5 not in (0,1) and not 50<=x<=65]
    dev_values=[20,30,40,70];test_values=[21,31,41,66,71,81,91,96]
    assert not set(train_values)&(set(dev_values)|set(test_values)) and not set(dev_values)&set(test_values)
    train,stats=select(api+generate(train_values,172))
    dev,_=select(generate(dev_values,173));exam,_=select(generate(test_values,174))
    def identities(pp):return {digest(r) for p in pp for r in p}
    assert not identities(train)&(identities(dev)|identities(exam)) and not identities(dev)&identities(exam)
    p=root/"janus_model/checkpoints/promoted.pt";assert preflight(p,expected_sha256=PIN)==PIN
    torch.set_num_threads(2);torch.manual_seed(172);torch.use_deterministic_algorithms(True)
    obj=torch.load(p,map_location="cpu",weights_only=True)
    base=JanusTinyTransformer(JanusModelConfig.from_dict(checked_config(obj["config"])));base.load_state_dict(obj["model_state"],strict=True);base.eval()
    assert parameter_count(base)==446208
    j=Journal(out/"experience.sqlite");s=j.state({"checkpoint":PIN});b=j.fork(0,s)
    j.record(b,"curriculum","SUCCESS",{"prior_api_sha256":seal,"train_pairs":len(train),"train_sha256":digest(train),"samurai":stats})
    def encode(r,answer):
        pre=T.encode(prompt(r,r["variant"]),bos=True);seq=pre+T.encode(answer+"\n")
        assert len(seq)<=129
        return seq[:-1],[-100]*(len(pre)-1)+seq[len(pre):]
    def batch(rs,wrong=False):
        seq=[encode(r,exact({**r,"b":r["a"]+1 if r["b"]==r["a"] else r["a"]}) if wrong else exact(r)) for r in rs]
        n=max(len(x) for x,y in seq)
        return torch.tensor([x+[0]*(n-len(x)) for x,y in seq]),torch.tensor([y+[-100]*(n-len(y)) for x,y in seq])
    def nll(m,x,y):
        z,_=m(x);raw=F.cross_entropy(z.reshape(-1,258),y.reshape(-1),ignore_index=-100,reduction="none").reshape(y.shape)
        return raw.sum(dim=1)/(y!=-100).sum(dim=1)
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
    def evaluate(m,pairs):
        m.eval();items={};answers={};pair_ok=0;rank_pairs=0;groups={"ru":0,"en":0}
        for pair in pairs:
            x,y=batch(pair);wx,wy=batch(pair,True);rank=nll(m,x,y)<nll(m,wx,wy)
            rank_pairs+=int(bool(rank.all()))
            ok=[]
            for r in pair:
                ids=T.encode(prompt(r,r["variant"]),bos=True);pred=[];ended=False
                for _ in range(10):
                    z,_=m(torch.tensor([ids+pred]));v=int(z[0,-1].argmax())
                    if v in (10,257):ended=True;break
                    pred.append(v)
                ans=T.decode(pred).strip();k=digest(r);items[k]=ended and ans==exact(r);answers[k]=ans;ok.append(items[k])
            pair_ok+=int(all(ok));groups[pair[0]["lang"]]+=int(all(ok))
        return {"items":items,"answers":answers,"correct":sum(items.values()),"paired_both":pair_ok,"rank_pairs":rank_pairs,"groups":groups}
    def summary(score):return {k:v for k,v in score.items() if k not in ("items","answers")}
    base_score=evaluate(base,exam);base_score["anchor_nll"]=anchor(base)
    replay=[T.encode(t,bos=True) for t in ("A verified note is a record.","Memory keeps a prior state.","A result can be checked independently.","A question can have an answer.","Память хранит опыт.","Ответ должен быть проверен.")]
    results={}
    # All arms get the same paired samples, optimizer steps and replay; ranking
    # arms do one extra wrong-answer forward. Costs are measured, not equal.
    for name,selective,ranking in (("paired_ce_full",False,False),("contrast_full",False,True),("contrast_selective",True,True)):
        started=time.monotonic();cpu=time.process_time()
        m=copy.deepcopy(base);torch.manual_seed(172);m.train()
        if selective:
            for k,v in m.named_parameters():v.requires_grad_(k.startswith("blocks.layers.1.") or k.startswith("norm."))
        params=[v for v in m.parameters() if v.requires_grad];opt=torch.optim.AdamW(params,lr=0.00015)
        rng=random.Random(172);pred=Predictor("symbiosis");history=[]
        child=j.fork(0,j.state({"arm":name}),b,name)
        previous=None;pending=None
        for step in range(1,161):
            rs=[r for pair in rng.sample(train,4) for r in pair];x,y=batch(rs);good=nll(m,x,y);loss=good.mean()
            if ranking:
                wx,wy=batch(rs,True);bad=nll(m,wx,wy);loss=loss+F.relu(0.3+good-bad).mean()
            rx=torch.tensor([replay[(step-1)%len(replay)]])
            with torch.no_grad():ref,_=base(rx)
            zz,_=m(rx);loss=loss+4*F.kl_div(F.log_softmax(zz[0],dim=-1),F.softmax(ref[0],dim=-1),reduction="batchmean")
            assert bool(loss.isfinite());opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(params,1.0);opt.step()
            if step%20==0:
                # Forecast dev paired success before reading new outcome; original
                # TACHYON modulo-64 predictor may abstain; no exam data exposed.
                j.record(child,"forecast-"+str(step),"DEFERRED",{"step":step,"tachyon":pending,"persistence":previous})
                dev_score=evaluate(m,dev)["paired_both"];m.train()
                history.append({"step":step,"actual":dev_score,"tachyon":pending,"persistence":previous})
                j.record(child,"observed-"+str(step),"SUCCESS",history[-1])
                previous=dev_score;raw_pred=pred.observe(dev_score);pending=raw_pred if raw_pred is not None and 0<=raw_pred<=len(dev) else None
        score=evaluate(m,exam);score["anchor_nll"]=anchor(m)
        lost=sum(v and not score["items"][k] for k,v in base_score["items"].items());delta=score["anchor_nll"]-base_score["anchor_nll"]
        gate=score["paired_both"]>base_score["paired_both"] and lost==0 and delta<=0.02
        weight=out/(name+".pt");torch.save({"config":m.config.to_dict(),"model_state":m.state_dict()},weight)
        sha=hashlib.sha256(weight.read_bytes()).hexdigest()
        comparable=[r for r in history if r["tachyon"] is not None and r["persistence"] is not None]
        forecasts={"issued":len(comparable),"tachyon_abs_error":sum(abs(r["tachyon"]-r["actual"]) for r in comparable),"persistence_abs_error":sum(abs(r["persistence"]-r["actual"]) for r in comparable),"trace":history}
        result={"score":score,"anchor_delta":delta,"lost":lost,"research_gate":gate,"weights_sha256":sha,"steps":160,"forecast":forecasts,"wall_seconds":time.monotonic()-started,"cpu_seconds":time.process_time()-cpu}
        j.record(child,"exam","SUCCESS" if gate else "FAILURE",result)
        before=j.memory();j.restore(child,s,"rollback");assert before==j.memory()
        results[name]=result
    assert hashlib.sha256(p.read_bytes()).hexdigest()==PIN
    result={"schema":"golem.r172.v1","baseline":base_score,"arms":results,"api_curriculum_sha256":seal,"api_seed_pairs":len(api),"train_pairs":len(train),"dev_pairs":len(dev),"exam_pairs":len(exam),"samurai":stats,"memory":j.memory(),"new_api_calls":0,"production_changed":False,"independent_external_exam":False,"limitations":"authored equality task only; original TACHYON used as exploratory modulo-count forecast, not a validated learning predictor; same-run authored split; extra rank compute; NIMB tags simulation-class receipts"}
    result["receipt_sha256"]=digest(result);(out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("R172_NATIVE "+json.dumps({**{k:v for k,v in result.items() if k not in ("baseline","arms","memory")},"baseline":summary(base_score),"arms":{k:{**{a:z for a,z in v.items() if a!="score"},"score":summary(v["score"])} for k,v in results.items()}},sort_keys=True),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
