"""R19.2: actual learned R19.1 GRU -> frozen language bridge and standalone distillation.
Structured operands supplied by the experiment; no production or external API."""
import copy,hashlib,json,os,random,sys,time
from pathlib import Path
import torch
from torch import nn
import torch.nn.functional as F
from golem_r191_representation import Relation,triples,label,PIN
from golem_r171_teacher import digest
from golem_r18_atlas import read as read_atlas
from nimb_r2 import Journal
from samurai_r52_selective_intelligence import session
PRIOR="0706b5198cf700fcf8e0ddd7cc611bad5da11db4c95471111ef2f63d84895a20"
WORDS={"en":["less","equal","greater"],"ru":["меньше","равно","больше"]}
YES={"en":["no","yes"],"ru":["нет","да"]}
def task(row,mode):
    a,b,l,v=row
    if mode==0:
        q=(f"X={a}; Y={b}. Compare X to Y:" if v==0 else f"Compare {a} and {b}:") if l=="en" else (f"X={a}; Y={b}. Сравни X и Y:" if v==0 else f"Сравни {a} и {b}:")
        return q,WORDS[l],label(row)
    prop=mode-1
    en=["less than","equal to","greater than"][prop];ru=["меньше","равно","больше"][prop]
    q=(f"Is {a} {en} {b}?" if v==0 else f"X={a}; Y={b}. Is X {en} Y?") if l=="en" else (f"Число {a} {ru} {b}?" if v==0 else f"X={a}; Y={b}. X {ru} Y?")
    return q,YES[l],int(label(row)==prop)
def main(root,atlas,prior_dir,out):
    assert not os.getenv("JANUS_GOLEM_OPENROUTER_TOKEN")
    root=Path(root).resolve();prior_dir=Path(prior_dir);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(root))
    from janus_model.model import JanusTinyTransformer,JanusModelConfig,ByteTokenizer as T
    from janus_model.checkpoint_admission import preflight,checked_config
    _,methods=read_atlas(atlas);method_ids=["DISTILL_LOGIT","DISTILL_RESPONSE","TRAIN_MULTITASK","PEFT_FREEZE","CONT_LWF","CONT_ALIGN","EVAL_CF","EVAL_TRANSFER"]
    assert set(method_ids)<=set(methods)
    prior=json.loads((prior_dir/"result.json").read_text());seal=prior.pop("receipt_sha256");assert seal==digest(prior)==PRIOR
    # Selection by development score only, never R19.1 exam.
    chosen=max((x for x in prior["results"] if x["kind"]=="relational_gru"),key=lambda x:tuple(x["dev"]))
    teacher_path=prior_dir/("relational_gru-"+str(chosen["seed"])+".pt")
    assert hashlib.sha256(teacher_path.read_bytes()).hexdigest()==chosen["weights_sha256"]
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True);torch.manual_seed(192)
    teacher=Relation();pack=torch.load(teacher_path,map_location="cpu",weights_only=True)
    assert pack["base_sha256"]==PIN and pack["kind"]=="relational_gru" and pack["seed"]==chosen["seed"]
    teacher.load_state_dict(pack["state"],strict=True);teacher.eval();teacher.requires_grad_(False)
    p=root/"janus_model/checkpoints/promoted.pt";assert preflight(p,expected_sha256=PIN)==PIN
    obj=torch.load(p,map_location="cpu",weights_only=True);base=JanusTinyTransformer(JanusModelConfig.from_dict(checked_config(obj["config"])));base.load_state_dict(obj["model_state"],strict=True);base.eval();base.requires_grad_(False)
    pool=list(range(10,1000));random.Random(19101).shuffle(pool)
    tr=triples(pool[:650],19201,384);dev=triples(pool[650:790],19202,32);exam=triples(pool[790:],19203,64)
    old_ood=triples(list(range(1000,10000)),19106,128);old_vals={n for g in old_ood for row in g for n in row[:2]}
    ood=triples([n for n in range(1000,10000) if n not in old_vals],19204,64)
    @torch.no_grad()
    def semantic(rows):
        x=torch.tensor([[[int(c) for c in f"{n:04d}"] for n in r[:2]] for r in rows])
        v=teacher.digit(x);_,h=teacher.cell(torch.cat((v[:,0],v[:,1]),dim=-1));h=h[0]
        return h,teacher.head(h)
    def dataset(groups,modes,filter_teacher=False):
        result=[];rejected=0
        for g in groups:
            h,logits=semantic(g)
            for mode in modes:
                if filter_teacher and any(int(logits[i].argmax())!=label(r) for i,r in enumerate(g)):
                    rejected+=3;continue
                for i,r in enumerate(g):
                    q,opts,y=task(r,mode);prob=logits[i].softmax(-1)
                    if mode:prob=torch.stack((1-prob[mode-1],prob[mode-1]))
                    result.append({"q":q,"opts":opts,"y":y,"h":h[i],"prob":prob,"row":r,"mode":mode})
        # Use SAMURAI for exact synthetic labels; teacher is fallible.
        facts=tuple((i,task(r["row"],r["mode"])[2]==r["y"],"synthetic") for i,r in enumerate(result))
        v,_=session(facts,(tuple(range(len(result))),),"adaptive");assert all(x=="TRUE" for x in v)
        return result,rejected
    train,rejected=dataset(tr,(0,1,2,3),True);dv,_=dataset(dev,(0,1,2,3));ev,_=dataset(exam,(0,1,2,3));od,_=dataset(ood,(0,1,2,3))
    assert len(train)>1000 and len(dv)==384 and len(ev)==len(od)==768
    assert not {r["q"] for r in train}&({r["q"] for r in ev}|{r["q"] for r in dv}|{r["q"] for r in od})
    j=Journal(out/"experience.sqlite");s=j.state({"checkpoint":PIN});b=j.fork(0,s)
    j.record(b,"curriculum","SUCCESS",{"teacher_sha256":chosen["weights_sha256"],"teacher_seed":chosen["seed"],"accepted":len(train),"rejected":rejected,"methods":method_ids,"train_sha256":digest([(r["q"],r["y"]) for r in train]),"exam_sha256":digest([(r["q"],r["y"]) for r in ev])})
    # Feature bridge: add a learned projection of the 24-dimensional GRU state
    # to the final prompt token. Output still comes from the original byte LM.
    class Bridge(nn.Module):
        def __init__(self):
            super().__init__();self.project=nn.Sequential(nn.Linear(24,128),nn.Tanh(),nn.Linear(128,128))
        def forward(self,h):return self.project(h)
    def forward(m,x,bridge=None,h=None,positions=None):
        if bridge is None:return m(x)[0]
        n=x.shape[1];z=m.token(x)+m.pos(torch.arange(n))[None,:,:]
        add=F.one_hot(positions,n).to(z.dtype).unsqueeze(-1)*bridge(h).unsqueeze(1)
        mask=torch.triu(torch.full((n,n),float("-inf")),diagonal=1)
        return m.lm_head(m.norm(m.blocks(z+add,mask=mask)))
    def encode(rows,indices):
        xx=[];yy=[];positions=[]
        for r,k in zip(rows,indices):
            pre=T.encode(r["q"],bos=True);seq=pre+T.encode(r["opts"][k]+"\n")
            assert len(seq)<=129
            xx.append(seq[:-1]);yy.append([-100]*(len(pre)-1)+seq[len(pre):]);positions.append(len(pre)-1)
        n=max(map(len,xx))
        return torch.tensor([x+[0]*(n-len(x)) for x in xx]),torch.tensor([y+[-100]*(n-len(y)) for y in yy]),torch.tensor(positions)
    def losses(m,rows,idx,bridge=None):
        x,y,pos=encode(rows,idx);h=torch.stack([r["h"] for r in rows]);z=forward(m,x,bridge,h,pos)
        loss=F.cross_entropy(z.reshape(-1,258),y.reshape(-1),ignore_index=-100,reduction="none").reshape(y.shape)
        return loss.sum(1)/(y!=-100).sum(1)
    @torch.no_grad()
    def score(m,rows,bridge=None):
        m.eval()
        if bridge is not None:bridge.eval()
        correct=[];answers=[];modes={str(k):[0,0] for k in range(4)};langs={"ru":[0,0],"en":[0,0]}
        # Batched greedy generation with per-row prompt positions; pad only to right.
        for i in range(0,len(rows),32):
            batch=rows[i:i+32];seq=[T.encode(r["q"],bos=True) for r in batch];pos=torch.tensor([len(x)-1 for x in seq]);h=torch.stack([r["h"] for r in batch]);generated=[[] for _ in batch];done=[False]*len(batch)
            for _ in range(16):
                n=max(map(len,seq));x=torch.tensor([a+[0]*(n-len(a)) for a in seq]);z=forward(m,x,bridge,h,pos)
                nxt=z[torch.arange(len(seq)),torch.tensor([len(a)-1 for a in seq])].argmax(-1).tolist()
                for k,t in enumerate(nxt):
                    if done[k]:continue
                    if t in (10,257):done[k]=True
                    else:seq[k].append(t);generated[k].append(t)
                if all(done):break
            for r,g,ended in zip(batch,generated,done):
                a=T.decode(g).strip();ok=ended and a==r["opts"][r["y"]];correct.append(ok);answers.append(a)
                for bucket in (modes[str(r["mode"])],langs[r["row"][2]]):bucket[0]+=int(ok);bucket[1]+=1
        return {"correct":sum(correct),"n":len(correct),"triples":sum(all(correct[i:i+3]) for i in range(0,len(correct),3)),"n_triples":len(correct)//3,"modes":modes,"languages":langs,"answers":answers,"items":correct}
    raw=(root/"janus_model/eval/JANUS_ANCHOR_EVAL-v1.txt").read_bytes();assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()=="63633267137d0130db3c3cde045f91fef895b38f"
    @torch.no_grad()
    def anchor(m):
        m.eval();ids=[256]+list(raw);total=0.;count=0
        for i in range(0,len(ids)-1,128):
            seg=ids[i:i+129];z,_=m(torch.tensor([seg[:-1]]));y=torch.tensor(seg[1:]);total+=float(F.cross_entropy(z[0],y,reduction="sum"));count+=len(y)
        return total/count
    replay=[T.encode(t,bos=True) for t in ("A verified note is a record.","Memory keeps a prior state.","A result can be checked independently.","A question can have an answer.","Память хранит опыт.","Ответ должен быть проверен.")]
    def compact(x):return {k:v for k,v in x.items() if k not in ("answers","items")}
    arms={};selected={}
    for name in ("bridge","native_sft","native_distill","native_distill_align"):
        torch.manual_seed(192);rng=random.Random(192);m=copy.deepcopy(base);bridge=Bridge() if name=="bridge" else None
        if bridge is None:
            for k,v in m.named_parameters():v.requires_grad_(k.startswith("blocks.layers.1.") or k.startswith("norm."))
        params=list(bridge.parameters()) if bridge is not None else [v for v in m.parameters() if v.requires_grad]
        opt=torch.optim.AdamW(params,lr=.003 if bridge is not None else .00015);best=None;best_state=None;best_step=0;conflicts=0;cpu=time.process_time()
        child=j.fork(0,j.state({"arm":name}),b,name)
        for step in range(1,321):
            rows=rng.sample(train,12);gold=[r["y"] for r in rows]
            if bridge is not None:m.eval();bridge.train()
            else:m.train()
            loss=losses(m,rows,gold,bridge).mean()
            if "distill" in name:
                # Two/three candidate sequence scores, length-normalized.
                # Teacher logits provide soft targets; no teacher at native inference.
                logits=torch.stack([-losses(m,rows,[min(k,len(r["opts"])-1) for r in rows]) for k in range(3)],dim=1)
                target=torch.stack([F.pad(r["prob"],(0,3-len(r["opts"]))) for r in rows]);mask=torch.stack([torch.arange(3)<len(r["opts"]) for r in rows])
                logits=logits.masked_fill(~mask,-1e4);loss=loss-(target*F.log_softmax(logits,dim=1)).sum(1).mean()
            if bridge is None:
                rx=torch.tensor([replay[(step-1)%len(replay)]])
                with torch.no_grad():ref,_=base(rx)
                zz,_=m(rx);ret=4*F.kl_div(F.log_softmax(zz[0],dim=-1),F.softmax(ref[0],dim=-1),reduction="batchmean")
                if name.endswith("align"):
                    g=torch.autograd.grad(loss,params,allow_unused=False);r=torch.autograd.grad(ret,params,allow_unused=False)
                    dot=sum((a*b).sum() for a,b in zip(g,r));norm=sum((b*b).sum() for b in r)
                    # Project new task gradient away from conflicting retention gradient.
                    coeff=dot/(norm+1e-12) if float(dot)<0 else torch.zeros_like(dot);conflicts+=int(float(dot)<0)
                    opt.zero_grad()
                    for v,a,bv in zip(params,g,r):v.grad=(a-coeff*bv+bv).detach()
                else:opt.zero_grad();(loss+ret).backward()
            else:opt.zero_grad();loss.backward()
            assert bool(loss.isfinite());torch.nn.utils.clip_grad_norm_(params,1);opt.step()
            if step%80==0:
                ds=score(m,dv,bridge);key=(ds["triples"],ds["correct"])
                j.record(child,"dev-"+str(step),"SUCCESS",{"step":step,"score":compact(ds)})
                if best is None or key>best:best=key;best_step=step;best_state=copy.deepcopy((bridge if bridge is not None else m).state_dict())
        (bridge if bridge is not None else m).load_state_dict(best_state,strict=True)
        path=out/(name+".pt");torch.save({"kind":name,"base_sha256":PIN,"teacher_sha256":chosen["weights_sha256"],"state":(bridge if bridge is not None else m).state_dict()},path)
        sha=hashlib.sha256(path.read_bytes()).hexdigest();selected[name]=(m,bridge,child)
        arms[name]={"steps":320,"selected_step":best_step,"dev":list(best),"gradient_conflicts":conflicts,"weights_sha256":sha,"cpu_seconds":time.process_time()-cpu}
    base_score=score(base,ev);base_ood=score(base,od);base_anchor=anchor(base)
    for name,(m,bridge,child) in selected.items():
        ex=score(m,ev,bridge);oo=score(m,od,bridge);delta=anchor(m)-base_anchor
        lost=sum(a and not b for a,b in zip(base_score["items"],ex["items"]))
        arms[name].update(exam=ex,ood=oo,anchor_delta=delta,lost=lost,research_gate=bridge is None and ex["triples"]>base_score["triples"] and oo["triples"]>base_ood["triples"] and delta<=.02 and lost==0)
        if bridge is not None:arms[name]["disabled_bridge"]=score(m,ev,None)
        j.record(child,"exam","SUCCESS" if arms[name]["research_gate"] else "FAILURE",arms[name]);mem=j.memory();j.restore(child,s,"rollback");assert mem==j.memory()
    assert hashlib.sha256(p.read_bytes()).hexdigest()==PIN
    result={"schema":"golem.r192.v1","prior_receipt":seal,"teacher_seed":chosen["seed"],"teacher_sha256":chosen["weights_sha256"],"train_rows":len(train),"rejected_rows":rejected,"dev_rows":len(dv),"exam_rows":len(ev),"ood_rows":len(od),"baseline":base_score,"baseline_ood":base_ood,"baseline_anchor":base_anchor,"arms":arms,"method_ids":method_ids,"new_api_calls":0,"production_changed":False,"independent_exam":False,"memory":j.memory(),"limitations":"Structured operands and generated comparison/predicate questions; bridge is experimental AURA-style connection, not deployed AURA. Standalone arms use only text in inference. Teacher-derived soft targets on verified training rows; no external teacher. Same authored generator, fresh pair draws, prior numeric pools reused, new 4-digit operands exclude old OOD operands. Gradient projection only on sampled replay, not EWC. Same steps, different CPU. No autonomous Rubicon or native promotion."}
    result["receipt_sha256"]=digest(result);(out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("R192_NATIVE "+json.dumps({**{k:v for k,v in result.items() if k not in ("memory","arms","baseline","baseline_ood")},"baseline":compact(base_score),"baseline_ood":compact(base_ood),"arms":{k:{a:compact(z) if a in ("exam","ood","disabled_bridge") else z for a,z in v.items()} for k,v in arms.items()}},sort_keys=True),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
