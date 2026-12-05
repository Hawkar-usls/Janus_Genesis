"""R19.1 representation study: frozen native byte states vs learned numeric representations.
No equality/order feature in model input. Neural head output is not free-form native speech."""
import hashlib,json,random,sys,time,os
from pathlib import Path
import torch
from torch import nn
import torch.nn.functional as F
from nimb_r2 import Journal
from chronos_native_r20 import Predictor
from samurai_r52_selective_intelligence import session
from golem_r18_atlas import read as read_atlas
from golem_r171_teacher import digest
PIN="06d7e6228ca9aef2dc58eb55fe1c805aa3b66e4f8fb90b0e946ce6af47b1a662"
PRIOR="a198c576ff2e2b502eff180e8b468800261f9abc71b18c46f67c4bb47b6e80fb"
def triples(values,seed,n):
    rng=random.Random(seed);seen=set();rows=[]
    while len(rows)<n:
        a,b=rng.sample(values,2);key=tuple(sorted((a,b)))
        if key in seen:continue
        seen.add(key)
        lang=rng.choice(("ru","en"));variant=rng.randrange(2)
        # All three labels, same language/wording; no sorting or comparison feature supplied to model.
        rows.append([(a,a,lang,variant),(a,b,lang,variant),(b,a,lang,variant)])
    return rows
def label(row):
    a,b,_,_=row
    return 0 if a<b else 1 if a==b else 2
def prompt(row):
    a,b,l,v=row
    if l=="ru":return (f"Числа X={a}, Y={b}. Сравни X и Y:" if v==0 else f"Сравнение: x={a}; y={b}. Ответ:")
    return (f"Numbers X={a}, Y={b}. Compare X and Y:" if v==0 else f"Comparison: x={a}; y={b}. Answer:")
class Raw(nn.Module):
    def __init__(self):
        super().__init__();self.head=nn.Sequential(nn.Linear(128,32),nn.GELU(),nn.Linear(32,3))
    def forward(self,x):return self.head(x)
class Slots(nn.Module):
    def __init__(self):
        super().__init__();self.digit=nn.Embedding(10,16);self.head=nn.Sequential(nn.Linear(128,32),nn.GELU(),nn.Linear(32,3))
    def forward(self,x):return self.head(self.digit(x).flatten(1))
class Relation(nn.Module):
    def __init__(self):
        super().__init__();self.digit=nn.Embedding(10,16);self.cell=nn.GRU(32,24,batch_first=True);self.head=nn.Sequential(nn.Linear(24,16),nn.GELU(),nn.Linear(16,3))
    def forward(self,x):
        # Shared embedding of each digit; concatenate the two operands at aligned positions.
        # The recurrence, not an arithmetic comparator, learns the relationship.
        v=self.digit(x);v=torch.cat((v[:,0],v[:,1]),dim=-1);_,h=self.cell(v)
        return self.head(h[0])
def main(root,atlas,prior_path,out):
    assert not os.getenv("JANUS_GOLEM_OPENROUTER_TOKEN")
    out=Path(out);out.mkdir(parents=True,exist_ok=True);root=Path(root).resolve()
    sys.path.insert(0,str(root));from janus_model.model import JanusTinyTransformer,JanusModelConfig,ByteTokenizer,parameter_count
    from janus_model.checkpoint_admission import preflight,checked_config
    atlas_doc,methods=read_atlas(atlas);ids=["DATA_TOKENIZER","ARCH_SSM","TRAIN_SFT","DATA_CURRICULUM","EVAL_CF","EVAL_TRANSFER","EVAL_RETENTION"]
    assert set(ids)<=set(methods)
    prior=json.loads(Path(prior_path).read_text());seal=prior.pop("receipt_sha256");assert seal==digest(prior)==PRIOR
    assert all(x["score"]["paired_both"]==0 for x in prior["policies"].values())
    p=root/"janus_model/checkpoints/promoted.pt";assert preflight(p,expected_sha256=PIN)==PIN
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True)
    obj=torch.load(p,map_location="cpu",weights_only=True);base=JanusTinyTransformer(JanusModelConfig.from_dict(checked_config(obj["config"])));base.load_state_dict(obj["model_state"],strict=True);base.eval()
    assert parameter_count(base)==446208
    # Disjoint operands across train/dev/test; test also covers entirely novel 4-digit length.
    pool=list(range(10,1000));random.Random(19101).shuffle(pool)
    train_values=pool[:650];dev_values=pool[650:790];test_values=pool[790:]
    assert not set(train_values)&set(dev_values+test_values) and not set(dev_values)&set(test_values)
    small=[a for a in train_values if a<100]
    train=triples(small,19102,96)+triples(train_values,19103,640)
    dev=triples(dev_values,19104,96);exam=triples(test_values,19105,128);ood=triples(list(range(1000,10000)),19106,128)
    def flatten(t):return [r for g in t for r in g]
    def verify(ts):
        for g in ts:
            assert len(g)==3 and sorted(label(r) for r in g)==[0,1,2]
        rs=flatten(ts);facts=tuple((i,label(r)==k,"synthetic") for i,r in enumerate(rs) for k in [label(r)])
        verdict,stats=session(facts,(tuple(range(len(rs))),),"adaptive");assert all(x=="TRUE" for x in verdict)
        return stats
    stats=verify(train);verify(dev);verify(exam);verify(ood)
    def inputs(ts):
        rs=flatten(ts);y=torch.tensor([label(r) for r in rs]);digits=torch.tensor([[[int(c) for c in f"{n:04d}"] for n in r[:2]] for r in rs])
        return rs,y,digits
    @torch.no_grad()
    def byte_features(rs):
        feats=[]
        for i in range(0,len(rs),64):
            seq=[ByteTokenizer.encode(prompt(r),bos=True) for r in rs[i:i+64]];n=max(map(len,seq))
            x=torch.tensor([s+[0]*(n-len(s)) for s in seq]);z=base.token(x)+base.pos(torch.arange(n))[None,:,:]
            mask=torch.triu(torch.full((n,n),float("-inf")),diagonal=1)
            h=base.norm(base.blocks(z,mask=mask));feats.append(h[torch.arange(len(seq)),torch.tensor([len(s)-1 for s in seq])])
        return torch.cat(feats)
    data={}
    for key,ts in (("train",train),("dev",dev),("exam",exam),("ood",ood)):
        rs,y,slots=inputs(ts);data[key]={"y":y,"slots":slots,"raw":byte_features(rs)}
    def evaluate(m,kind,key):
        m.eval();d=data[key]
        with torch.no_grad():pred=m(d["raw"] if kind=="raw_native" else d["slots"]).argmax(dim=1);ok=pred.eq(d["y"])
        return {"correct":int(ok.sum()),"n":len(ok),"triples":int(ok.reshape(-1,3).all(1).sum()),"n_triples":len(ok)//3,"classes":{str(i):int(ok[d["y"]==i].sum()) for i in range(3)}}
    # Language retention is exact by construction: original model is frozen and no
    # learned head is invoked for the language path; verify full tensor identity.
    before={k:v.detach().clone() for k,v in base.state_dict().items()}
    j=Journal(out/"experience.sqlite");s=j.state({"checkpoint":PIN});b=j.fork(0,s)
    j.record(b,"curriculum","SUCCESS",{"prior":seal,"methods":ids,"train":digest(train),"dev":digest(dev),"exam":digest(exam),"ood":digest(ood),"samurai":stats})
    results=[]
    for seed in (191,192,193):
        for kind,cls in (("raw_native",Raw),("slot_mlp",Slots),("relational_gru",Relation)):
            torch.manual_seed(seed);rng=random.Random(seed);m=cls();opt=torch.optim.AdamW(m.parameters(),lr=.003);pred=Predictor("symbiosis")
            child=j.fork(0,j.state({"seed":seed,"kind":kind}),b,kind+str(seed));history=[];pending=None;prev=None;best=None;best_weights=None;start=time.process_time()
            for step in range(1,301):
                # First 50 steps simple 2-digit data; then mixed 2/3 digit.
                limit=96 if step<=50 else len(train)
                ii=[3*g+i for g in rng.sample(range(limit),16) for i in range(3)]
                d=data["train"];x=d["raw"] if kind=="raw_native" else d["slots"];m.train()
                loss=F.cross_entropy(m(x[ii]),d["y"][ii]);assert bool(loss.isfinite());opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(m.parameters(),1);opt.step()
                if step%30==0:
                    j.record(child,"forecast-"+str(step),"DEFERRED",{"forecast":pending,"persistence":prev,"scale":"dev triples quantized into 0..63"})
                    ds=evaluate(m,kind,"dev");actual=round(ds["triples"]/len(dev)*63);record={"step":step,"actual":actual,"forecast":pending,"persistence":prev,"dev":ds};history.append(record);j.record(child,"dev-"+str(step),"SUCCESS",record)
                    key=(ds["triples"],ds["correct"])
                    if best is None or key>best:best=key;best_weights={k:v.detach().clone() for k,v in m.state_dict().items()};best_step=step
                    prev=actual;pending=pred.observe(actual)
            m.load_state_dict(best_weights,strict=True)
            weight=out/(kind+"-"+str(seed)+".pt");torch.save({"kind":kind,"seed":seed,"base_sha256":PIN,"state":m.state_dict()},weight)
            row={"kind":kind,"seed":seed,"parameters":sum(p.numel() for p in m.parameters()),"steps":300,"selected_step":best_step,"dev":list(best),"exam":evaluate(m,kind,"exam"),"ood":evaluate(m,kind,"ood"),"cpu_seconds":time.process_time()-start,"weights_sha256":hashlib.sha256(weight.read_bytes()).hexdigest(),"forecast_trace":history}
            comparable=[h for h in history if h["forecast"] is not None and h["persistence"] is not None];row["forecast_count"]=len(comparable);row["forecast_abs_error"]=sum(abs(h["forecast"]-h["actual"]) for h in comparable);row["persistence_abs_error"]=sum(abs(h["persistence"]-h["actual"]) for h in comparable)
            j.record(child,"exam","SUCCESS" if row["exam"]["triples"]>0 else "FAILURE",row);prior_mem=j.memory();j.restore(child,s,"rollback");assert j.memory()==prior_mem
            results.append(row)
    assert all(torch.equal(before[k],v) for k,v in base.state_dict().items()) and hashlib.sha256(p.read_bytes()).hexdigest()==PIN
    result={"schema":"golem.r191.v1","prior_receipt":seal,"atlas_methods":ids,"baseline_checkpoint":PIN,"train_triples":len(train),"dev_triples":len(dev),"exam_triples":len(exam),"ood_triples":len(ood),"train_operand_count":len(train_values),"dev_operand_count":len(dev_values),"exam_operand_count":len(test_values),"exam_sha256":digest(exam),"ood_sha256":digest(ood),"results":results,"base_tensors_unchanged":True,"new_api_calls":0,"production_changed":False,"native_speech_improvement":False,"independent_exam":False,"memory":j.memory(),"limitations":"New learned structured classifier sidecar, not autoregressive native language generation; digit alignment is an engineered inductive bias, not a learned tokenizer; raw frozen representation and trainable structured heads differ in architecture and parameter counts; same authored generator, three training seeds with shared test data; prior R19 negative receipt used for design, no teacher calls; ARCH_SSM cited as inspiration, GRU not an SSM implementation; no EWC or gradient alignment executed."}
    result["receipt_sha256"]=digest(result);(out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("R191_NATIVE "+json.dumps({**{k:v for k,v in result.items() if k not in ("memory","results")},"results":[{k:v for k,v in r.items() if k!="forecast_trace"} for r in results]},sort_keys=True),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
