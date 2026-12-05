"""R19.1 budgeted experiment allocation, real model updates, no production change."""
import copy,hashlib,json,math,os,random,sys,time
from pathlib import Path
import torch
import torch.nn.functional as F
from golem_r171_teacher import cases,gold,prompt,digest
from nimb_r2 import Journal
from chronos_native_r20 import Predictor
from samurai_r52_selective_intelligence import session
from golem_r18_atlas import select as select_atlas
from golem_r19_policy import choose,ARMS,BLOCK,BUDGET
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
def main(root,packet,atlas,prior_path,out):
    assert not os.getenv("JANUS_GOLEM_OPENROUTER_TOKEN")
    root=Path(root).resolve();out=Path(out);out.mkdir(parents=True,exist_ok=True)
    plan=select_atlas(atlas,{"run":47452935613,"pair_correct":0,"pairs":32,"min_anchor_delta":0.0691971120040431})
    assert {"RL_DPO","TRAIN_SFT","CONT_LWF","EVAL_CF"}<=set(plan["selected"])
    (out/"method_queue.json").write_text(json.dumps(plan,ensure_ascii=False,indent=2))
    prior_doc=json.loads(Path(prior_path).read_text());prior_seal=prior_doc.pop("receipt_sha256")
    assert prior_seal==digest(prior_doc)=="a653a6ae4fec0aca0b03fec62fd0167a51a063efacf2a97896c0872912b277bf"
    assert set(prior_doc["arms"])==set(ARMS) and prior_doc["dev_pairs"]==16
    prior={a:prior_doc["arms"][a]["dev_selection"][0]/16 for a in ARMS}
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
    dev_values=[24,39,54,79];test_values=[25,35,45,55,65,75,85,95]
    train_values=[x for x in range(20,100) if x not in dev_values+test_values]
    assert not set(train_values)&(set(dev_values)|set(test_values)) and not set(dev_values)&set(test_values)
    train,stats=select(api+generate(train_values,191))
    dev,_=select(generate(dev_values,192));exam,_=select(generate(test_values,193))
    def identities(pp):return {digest(r) for p in pp for r in p}
    assert not identities(train)&(identities(dev)|identities(exam)) and not identities(dev)&identities(exam)
    p=root/"janus_model/checkpoints/promoted.pt";assert preflight(p,expected_sha256=PIN)==PIN
    torch.set_num_threads(2);torch.manual_seed(172);torch.use_deterministic_algorithms(True)
    obj=torch.load(p,map_location="cpu",weights_only=True)
    base=JanusTinyTransformer(JanusModelConfig.from_dict(checked_config(obj["config"])));base.load_state_dict(obj["model_state"],strict=True);base.eval()
    assert parameter_count(base)==446208
    j=Journal(out/"experience.sqlite");s=j.state({"checkpoint":PIN});b=j.fork(0,s)
    j.record(b,"curriculum","SUCCESS",{"prior_api_sha256":seal,"prior_result_sha256":prior_seal,"train_pairs":len(train),"train_sha256":digest(train),"samurai":stats,"dev_sha256":digest(dev),"exam_sha256":digest(exam)})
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
    def logp(m,x,y):
        return -nll(m,x,y)*(y!=-100).sum(dim=1)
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
    replay=[T.encode(t,bos=True) for t in ("A verified note is a record.","Memory keeps a prior state.","A result can be checked independently.","A question can have an answer.","Память хранит опыт.","Ответ должен быть проверен.")]
    retention_dev=[T.encode(t,bos=True) for t in ("A record preserves earlier evidence.","The question remains open.","Language conveys information.","We can compare different results.","Знание требует проверки.","История сохраняет результаты.")]
    @torch.no_grad()
    def retained(m):
        m.eval();loss=[]
        for ids in retention_dev:
            x=torch.tensor([ids[:-1]]);y=torch.tensor(ids[1:])
            z,_=m(x);loss.append(float(F.cross_entropy(z[0],y)))
        return sum(loss)/len(loss)
    base_ret=retained(base)
    policies={}; winners={}
    for policy in ("uniform","adaptive"):
        start=time.monotonic();cpu=time.process_time()
        states={};history=[];forecasts={a:None for a in ARMS}
        pb=j.fork(0,j.state({"policy":policy,"prior":prior}),b,policy)
        for a in ARMS:
            m=copy.deepcopy(base)
            if a.endswith("selective"):
                for k,v in m.named_parameters():v.requires_grad_(k.startswith("blocks.layers.1.") or k.startswith("norm."))
            params=[p for p in m.parameters() if p.requires_grad]
            states[a]={"m":m,"params":params,"opt":torch.optim.AdamW(params,lr=0.00015),"rng":random.Random(191),"step":0,"predictor":Predictor("symbiosis"),"branch":j.fork(0,j.state({"policy":policy,"arm":a}),pb,a),"best":None,"best_path":None}
        for block in range(BUDGET):
            a,decision=choose(policy,history,prior,forecasts);st=states[a];m=st["m"];m.train()
            prev=next((r["paired"] for r in reversed(history) if r["arm"]==a),None)
            forecast=forecasts[a]
            j.record(st["branch"],"decision-"+str(block),"DEFERRED",{"policy":policy,"arm":a,"block":block,"forecast":forecast,"persistence":prev,"decision":decision,"history_sha256":digest(history)})
            block_cpu=time.process_time()
            for _ in range(BLOCK):
                st["step"]+=1;step=st["step"];torch.manual_seed(191000+step)
                rs=[r for pair in st["rng"].sample(train,4) for r in pair];x,y=batch(rs);good=nll(m,x,y);loss=good.mean()
                if a.startswith("dpo"):
                    wx,wy=batch(rs,True)
                    with torch.no_grad():ref_margin=logp(base,x,y)-logp(base,wx,wy)
                    current_margin=-good*(y!=-100).sum(dim=1)-logp(m,wx,wy)
                    loss=loss-F.logsigmoid(0.1*(current_margin-ref_margin)).mean()
                rx=torch.tensor([replay[(step-1)%len(replay)]])
                with torch.no_grad():ref,_=base(rx)
                zz,_=m(rx);loss=loss+4*F.kl_div(F.log_softmax(zz[0],dim=-1),F.softmax(ref[0],dim=-1),reduction="batchmean")
                assert bool(loss.isfinite());st["opt"].zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(st["params"],1.0);st["opt"].step()
            ds=evaluate(m,dev);delta=retained(m)-base_ret
            # Select on dev only; retention gate is a separate development proxy.
            key=(int(delta<=0.02),ds["paired_both"],ds["rank_pairs"],-delta,ds["correct"])
            weight=out/(policy+"-"+a+"-"+str(st["step"])+".pt")
            torch.save({"config":m.config.to_dict(),"model_state":m.state_dict()},weight)
            sha=hashlib.sha256(weight.read_bytes()).hexdigest()
            row={"block":block,"arm":a,"step":st["step"],"paired":ds["paired_both"],"rank":ds["rank_pairs"],"correct":ds["correct"],"retention_delta":delta,"forecast":forecast,"persistence":prev,"cpu_seconds":time.process_time()-block_cpu,"weights_sha256":sha,"file":weight.name,"decision":decision}
            history.append(row)
            j.record(st["branch"],"outcome-"+str(block),"SUCCESS" if ds["paired_both"] else "FAILURE",row)
            if st["best"] is None or key>st["best"]:st["best"]=key;st["best_path"]=weight
            fp=st["predictor"].observe(ds["paired_both"]);forecasts[a]=fp if fp is not None and 0<=fp<=len(dev) else None
        assert len(history)==BUDGET and sum(s["step"] for s in states.values())==BUDGET*BLOCK
        chosen=max(ARMS,key=lambda a:states[a]["best"]);st=states[chosen]
        j.record(pb,"selection","SUCCESS",{"arm":chosen,"file":st["best_path"].name,"dev_key":list(st["best"]),"history_sha256":digest(history)})
        winners[policy]=(chosen,st["best_path"])
        comparable=[r for r in history if r["forecast"] is not None and r["persistence"] is not None]
        policies[policy]={"selected":chosen,"file":st["best_path"].name,"dev_key":list(st["best"]),"steps":{a:states[a]["step"] for a in ARMS},"history":history,"total_steps":BUDGET*BLOCK,"cpu_seconds":time.process_time()-cpu,"wall_seconds":time.monotonic()-start,"forecast_issued":len(comparable),"forecast_abs_error":sum(abs(r["forecast"]-r["paired"]) for r in comparable),"persistence_abs_error":sum(abs(r["persistence"]-r["paired"]) for r in comparable)}
        before=j.memory();j.restore(pb,s,"rollback-"+policy);assert j.memory()==before
    # Final exam and anchor read only after all scheduling and checkpoint choices.
    base_score=evaluate(base,exam);base_score["anchor_nll"]=anchor(base)
    for policy,(chosen,path) in winners.items():
        m=copy.deepcopy(base);m.load_state_dict(torch.load(path,map_location="cpu",weights_only=True)["model_state"],strict=True)
        score=evaluate(m,exam);score["anchor_nll"]=anchor(m)
        delta=score["anchor_nll"]-base_score["anchor_nll"];lost=sum(v and not score["items"][k] for k,v in base_score["items"].items())
        gate=score["paired_both"]>base_score["paired_both"] and lost==0 and delta<=0.02
        policies[policy].update(score=score,anchor_delta=delta,lost=lost,research_gate=gate)
        j.record(b,"final-"+policy,"SUCCESS" if gate else "FAILURE",{"policy":policy,"selection":chosen,"score":score,"gate":gate,"anchor_delta":delta})
    assert hashlib.sha256(p.read_bytes()).hexdigest()==PIN
    result={"schema":"golem.r19.v1","atlas_blob":plan["atlas_blob"],"prior_receipt_sha256":prior_seal,"prior_dev_rates":prior,"baseline":base_score,"policies":policies,"train_pairs":len(train),"dev_pairs":len(dev),"exam_pairs":len(exam),"exam_sha256":digest(exam),"train_sha256":digest(train),"samurai":stats,"memory":j.memory(),"new_api_calls":0,"production_changed":False,"independent_external_exam":False,"limitations":"Authored fixed candidate methods and policy; adaptive research scheduler is not native autonomous neural engineering or Rubicon execution; same task family, new split; matched steps not CPU; original Tachyon count forecast exploratory; dev retention proxy not final anchor; Nimb reference journal, no active memory. Retention measured on language anchor, old item loss vacuous if baseline zero."}
    result["receipt_sha256"]=digest(result);(out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("R19_NATIVE "+json.dumps({**{k:v for k,v in result.items() if k not in ("baseline","policies","memory")},"baseline":summary(base_score),"policies":{k:{**{a:z for a,z in v.items() if a!="score"},"score":summary(v["score"])} for k,v in policies.items()}},sort_keys=True),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
