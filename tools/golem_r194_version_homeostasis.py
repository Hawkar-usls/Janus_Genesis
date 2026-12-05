"""R19.4: version-aware adaptive update experiment.
Actual parent lineage from R19.3b; synthetic version QA for learned realization.
No deployment or self-awareness claim. Original language path remains frozen in modular arm."""
import copy,hashlib,json,math,os,random,re,sys,time
from pathlib import Path
import torch
from torch import nn
import torch.nn.functional as F
from golem_r171_teacher import digest
from golem_r18_atlas import read as read_atlas
from nimb_r2 import Journal
PIN="06d7e6228ca9aef2dc58eb55fe1c805aa3b66e4f8fb90b0e946ce6af47b1a662"
PRIOR="9002a26122a72b201830d770e418eae6aef65f2d99d788f1b55fb62fb951370b"
PARENT="dc18dba3a20c340a2b9983c769deae6cae0eb4ee404ff027ea9c76ec0eb21399"
CANDIDATE="bfcca9b26c441e8ab537e90a4251b623a2d1ca26a8303b3a938ca07a159cc499"
MODES=("changed","retained","admitted")
WORDS={"en":("no","yes"),"ru":("нет","да")}
def version_record(parent,candidate,old_correct,new_correct,old_false,new_false,old_lost):
    for h in (parent,candidate):
        if not isinstance(h,str) or not re.fullmatch("[0-9a-f]{64}",h):raise ValueError("invalid digest")
    for n in (old_correct,new_correct,old_false,new_false,old_lost):
        if type(n)!=int or n<0:raise ValueError("invalid measurement")
    changed=parent!=candidate
    retained=old_lost==0 and new_false<=old_false
    admitted=changed and retained and new_correct>old_correct
    return {"parent":parent,"candidate":candidate,"old_correct":old_correct,"new_correct":new_correct,"old_false":old_false,"new_false":new_false,"old_lost":old_lost,"changed":changed,"retained":retained,"admitted":admitted,"active":candidate if admitted else parent}
def seal_record(record):return {"record":record,"sha256":digest(record)}
def check_record(packet,expected_parent,actual_candidate):
    if set(packet)!={"record","sha256"} or digest(packet["record"])!=packet["sha256"]:raise ValueError("record integrity")
    r=packet["record"]
    if r["parent"]!=expected_parent or r["candidate"]!=actual_candidate:raise ValueError("stale or wrong version")
    canonical=version_record(*(r[k] for k in ("parent","candidate","old_correct","new_correct","old_false","new_false","old_lost")))
    if r!=canonical:raise ValueError("inconsistent status")
    return r
def tests():
    base=version_record(PARENT,CANDIDATE,201,585,0,24,0);assert base["changed"] and not base["retained"] and not base["admitted"] and base["active"]==PARENT
    assert check_record(seal_record(base),PARENT,CANDIDATE)==base
    good=version_record(PARENT,CANDIDATE,201,585,0,0,0);assert good["admitted"] and good["active"]==CANDIDATE
    old=version_record(PARENT,PARENT,201,201,0,0,0);assert not old["changed"] and not old["admitted"]
    for packet,p,c in (({"record":{**base,"admitted":True},"sha256":digest(base)},PARENT,CANDIDATE),(seal_record({**base,"admitted":True}),PARENT,CANDIDATE),(seal_record(base),CANDIDATE,CANDIDATE),(seal_record(base),PARENT,PARENT)):
        try:check_record(packet,p,c)
        except ValueError:pass
        else:raise AssertionError("must reject")
    return 8
def synthetic(seed,n,modes):
    rng=random.Random(seed);rows=[]
    # cover all state combinations, including changed but rejected updates
    combos=((0,1,0),(0,0,0),(1,0,0),(1,1,0),(1,1,1))
    for i in range(n):
        changed,retained,admitted=combos[i%len(combos)]
        parent=rng.randrange(1000,10000);current=parent if not changed else parent+10000
        for lang in ("en","ru"):
            for mode in modes:
                flags=(changed,retained,admitted)
                # Runtime metadata fields are authoritative, no learned introspection.
                q=(f"Parent {parent}; candidate {current}; retention {retained}; admitted {admitted}. {['Changed?','Retained?','Admitted?'][MODES.index(mode)]}" if lang=="en" else f"Родитель {parent}; версия {current}; сохранение {retained}; допуск {admitted}. {['Обновлена?','Сохранено?','Допущена?'][MODES.index(mode)]}")
                rows.append({"q":q,"lang":lang,"mode":mode,"flags":flags,"answer":WORDS[lang][flags[MODES.index(mode)]]})
    return rows
class VersionAdapter(nn.Module):
    """A version-conditioned separate language head. Only active on typed version requests."""
    def __init__(self):
        super().__init__();self.cond=nn.Linear(2+3+3,32);self.emb=nn.Embedding(258,24);self.gru=nn.GRU(24,32,batch_first=True);self.out=nn.Linear(32,258)
    def forward(self,c,x):
        h=torch.tanh(self.cond(c)).unsqueeze(0);z,_=self.gru(self.emb(x),h);return self.out(z)
def main(root,atlas,prior,out):
    assert not os.getenv("JANUS_GOLEM_OPENROUTER_TOKEN")
    out=Path(out);out.mkdir(parents=True,exist_ok=True);root=Path(root).resolve();prior=Path(prior)
    sys.path.insert(0,str(root))
    from janus_model.model import JanusTinyTransformer,JanusModelConfig,ByteTokenizer as T
    from janus_model.checkpoint_admission import preflight,checked_config
    _,methods=read_atlas(atlas);ids=["CONT_EWC","CONT_REPLAY","CONT_LWF","CONT_LINEAGE","CONT_ROLLBACK","CONT_ALIGN","EVAL_RETENTION"]
    assert set(ids)<=set(methods)
    test_count=tests()
    d=json.loads((prior/"result.json").read_text());seal=d.pop("receipt_sha256");assert seal==digest(d)==PRIOR
    assert d["prior_router_sha256"]==PARENT and d["new_router_sha256"]==CANDIDATE
    assert hashlib.sha256((prior/"expanded_router.pt").read_bytes()).hexdigest()==CANDIDATE
    old=d["results"]["original_router"];new=d["results"]["expanded_router"]
    # Measure backward transfer on identical archived item-level questions.
    oldrows=old["exam"]["rows"];newrows=new["exam"]["rows"]
    assert len(oldrows)==len(newrows)==768 and all(a["q"]==b["q"] and a["gold"]==b["gold"] for a,b in zip(oldrows,newrows))
    lost=sum(a["output"]==a["gold"] and b["output"]!=b["gold"] for a,b in zip(oldrows,newrows))
    actual=version_record(PARENT,CANDIDATE,old["exam"]["correct"],new["exam"]["correct"],old["negative"]["n"]-old["negative"]["correct"],new["negative"]["n"]-new["negative"]["correct"],lost)
    assert not actual["admitted"] and actual["active"]==PARENT
    packet=seal_record(actual);(out/"router_version_receipt.json").write_text(json.dumps(packet,indent=2))
    assert check_record(packet,PARENT,CANDIDATE)==actual
    p=root/"janus_model/checkpoints/promoted.pt";assert preflight(p,expected_sha256=PIN)==PIN
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True);torch.manual_seed(194)
    obj=torch.load(p,map_location="cpu",weights_only=True);base=JanusTinyTransformer(JanusModelConfig.from_dict(checked_config(obj["config"])));base.load_state_dict(obj["model_state"],strict=True);base.eval().requires_grad_(False)
    # Replay, development and final anchor are distinct. EWC estimates importance
    # on replay only; old generated behavior is a fidelity measure, not correctness.
    replay=["A verified note is a record.","Memory keeps a prior state.","A result can be checked independently.","A question can have an answer.","Память хранит опыт.","Ответ должен быть проверен."]
    dev_text=["A record preserves earlier evidence.","A question remains open.","Language conveys information.","Знание требует проверки.","История сохраняет результаты.","Проверка отличает факт от догадки."]
    old_prompts=["Memory means","The result is","Evidence shows","A question","Память —","Результат","Янус","Ответ:"]
    def text_loss(m,text):
        ids=T.encode(text,bos=True);x=torch.tensor([ids[:-1]]);y=torch.tensor(ids[1:]);z,_=m(x);return F.cross_entropy(z[0],y)
    @torch.no_grad()
    def retention(m):
        m.eval();return sum(float(text_loss(m,t)) for t in dev_text)/len(dev_text)
    @torch.no_grad()
    def old_outputs(m):
        m.eval();out=[]
        for q in old_prompts:
            seq=T.encode(q,bos=True);pred=[]
            for _ in range(12):
                z,_=m(torch.tensor([seq]));v=int(z[0,-1].argmax())
                if v==257:break
                pred.append(v);seq.append(v)
            out.append(pred)
        return out
    raw=(root/"janus_model/eval/JANUS_ANCHOR_EVAL-v1.txt").read_bytes();assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()=="63633267137d0130db3c3cde045f91fef895b38f"
    @torch.no_grad()
    def anchor(m):
        m.eval();ids=[256]+list(raw);loss=0.;n=0
        for i in range(0,len(ids)-1,128):
            seg=ids[i:i+129];z,_=m(torch.tensor([seg[:-1]]));y=torch.tensor(seg[1:]);loss+=float(F.cross_entropy(z[0],y,reduction="sum"));n+=len(y)
        return loss/n
    base_dev=retention(base);base_old=old_outputs(base)
    j=Journal(out/"experience.sqlite");state=j.state({"checkpoint":PIN});branch=j.fork(0,state)
    j.record(branch,"version_receipt","FAILURE",{"packet":packet,"interpretation":"candidate changed but rejected for negative control regression; active pointer simulated, not production"})
    def batch(rows):
        seq=[];ys=[]
        for r in rows:
            pre=T.encode(r["q"],bos=True);ids=pre+T.encode(r["answer"]+"\n");assert len(ids)<=129
            seq.append(ids[:-1]);ys.append([-100]*(len(pre)-1)+ids[len(pre):])
        n=max(map(len,seq));return torch.tensor([z+[0]*(n-len(z)) for z in seq]),torch.tensor([z+[-100]*(n-len(z)) for z in ys])
    @torch.no_grad()
    def native_score(m,rows):
        m.eval();ok=[]
        for i in range(0,len(rows),32):
            rr=rows[i:i+32];ss=[T.encode(r["q"],bos=True) for r in rr];gg=[[] for _ in rr];done=[False]*len(rr)
            for _ in range(10):
                n=max(map(len,ss));z,_=m(torch.tensor([s+[0]*(n-len(s)) for s in ss]));ts=z[torch.arange(len(ss)),torch.tensor([len(s)-1 for s in ss])].argmax(-1).tolist()
                for k,t in enumerate(ts):
                    if done[k]:continue
                    if t in (10,257):done[k]=True
                    else:ss[k].append(t);gg[k].append(t)
                if all(done):break
            ok.extend(ended and T.decode(g)==r["answer"] for r,g,ended in zip(rr,gg,done))
        return {"correct":sum(ok),"n":len(ok)}
    def cond(rows):
        return torch.tensor([[int(r["lang"]==l) for l in ("en","ru")]+[int(r["mode"]==m) for m in MODES]+list(r["flags"]) for r in rows],dtype=torch.float32)
    def adapter_batch(rows):
        seq=[[256]+list(r["answer"].encode())+[257] for r in rows];n=max(map(len,seq))
        return cond(rows),torch.tensor([z[:-1]+[0]*(n-len(z)) for z in seq]),torch.tensor([z[1:]+[-100]*(n-len(z)) for z in seq])
    @torch.no_grad()
    def adapter_answers(m,rows):
        m.eval();c=cond(rows);seq=torch.full((len(rows),1),256);gg=[[] for _ in rows];done=[False]*len(rows)
        for _ in range(10):
            ts=m(c,seq)[:,-1].argmax(-1);seq=torch.cat([seq,ts[:,None]],1)
            for i,t in enumerate(ts.tolist()):
                if done[i]:continue
                if t==257:done[i]=True
                elif t<256:gg[i].append(t)
                else:done[i]=True;gg[i].append(0)
            if all(done):break
        return [bytes(g).decode("utf-8",errors="replace") if done[i] else "HOLD" for i,g in enumerate(gg)]
    def adapter_score(m,rows):
        ans=adapter_answers(m,rows);return {"correct":sum(a==r["answer"] for a,r in zip(ans,rows)),"n":len(rows)}
    train1=synthetic(19401,30,("changed",));train2=synthetic(19402,30,("retained","admitted"))
    dev1=synthetic(19403,10,("changed",));dev2=synthetic(19404,10,("retained","admitted"))
    exam1=synthetic(19405,20,("changed",));exam2=synthetic(19406,20,("retained","admitted"))
    # IDs may collide across random seeds, so check exact prompt identity and
    # use distinct namespace prefixes when generating synthetic metadata.
    assert not {r["q"] for r in train1+train2}&{r["q"] for r in dev1+dev2+exam1+exam2}
    results={};saved={}
    # Same selective scope and 120 steps per generation. Adaptive arm computes
    # empirical diagonal Fisher and accepts dev blocks only with retention gate.
    for name in ("shared_sft","shared_ewc_adaptive"):
        m=copy.deepcopy(base);torch.manual_seed(194)
        for k,v in m.named_parameters():v.requires_grad_(k.startswith("blocks.layers.1.") or k.startswith("norm."))
        params=[v for v in m.parameters() if v.requires_grad]
        refs=[v.detach().clone() for v in params];fisher=[torch.zeros_like(v) for v in params]
        m.eval()
        for t in replay:
            gs=torch.autograd.grad(text_loss(m,t),params)
            for f,g in zip(fisher,gs):f.add_(g.detach().square()/len(replay))
        child=j.fork(0,j.state({"arm":name}),branch,name);history=[];attempts=[]
        for stage,train,dev in ((1,train1,dev1),(2,train2,dev2)):
            rng=random.Random(194+stage);lr=.0003;active=copy.deepcopy(m.state_dict());prev=retention(m);old_skill=native_score(m,dev1)["correct"] if stage==2 else 0;accepted=0
            opt=torch.optim.AdamW(params,lr=lr)
            for block in range(6):
                for i in range(20):
                    m.train();rows=rng.sample(train,12)
                    if stage==2 and name.endswith("adaptive"):rows+=rng.sample(train1,4)
                    x,y=batch(rows);z,_=m(x);loss=F.cross_entropy(z.reshape(-1,258),y.flatten(),ignore_index=-100)
                    if name.endswith("adaptive"):
                        # EWC to original anchor and LwF rehearsal; no final anchor used for tuning.
                        penalty=sum((f*(v-a).square()).sum() for v,a,f in zip(params,refs,fisher))
                        rx=torch.tensor([T.encode(replay[i%len(replay)],bos=True)])
                        with torch.no_grad():ref,_=base(rx)
                        zz,_=m(rx);loss=loss+50*penalty+4*F.kl_div(F.log_softmax(zz[0],dim=-1),F.softmax(ref[0],dim=-1),reduction="batchmean")
                    assert bool(loss.isfinite());opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(params,1);opt.step()
                rd=retention(m)-base_dev;ns=native_score(m,dev);prior_score=native_score(m,dev1)["correct"] if stage==2 else 0
                # Adaptive candidate may preserve prior checkpoint, unlike unguarded SFT.
                admit=name=="shared_sft" or (rd<=.02 and prior_score>=old_skill)
                weight=out/(f"{name}-stage{stage}-block{block}.pt");torch.save({"kind":name,"state":m.state_dict(),"base_sha256":PIN},weight)
                row={"stage":stage,"block":block,"lr":lr,"dev_retention_delta":rd,"dev_new_correct":ns["correct"],"dev_old_correct":prior_score,"accepted":admit,"sha256":hashlib.sha256(weight.read_bytes()).hexdigest()}
                history.append(row);j.record(child,f"stage{stage}-block{block}","SUCCESS" if admit else "FAILURE",row)
                if admit:active=copy.deepcopy(m.state_dict());old_skill=prior_score;accepted+=1
                else:
                    m.load_state_dict(active);lr*=.5;opt=torch.optim.AdamW(params,lr=lr)
            attempts.append({"stage":stage,"accepted_blocks":accepted,"old_dev_correct":native_score(m,dev1)["correct"]})
        saved[name]=m;results[name]={"attempts":attempts,"history":history,"fisher_nonzero":sum(int((f>0).sum()) for f in fisher),"steps":240}
        oldmem=j.memory();j.restore(child,state,"rollback");assert j.memory()==oldmem
    # Modular generations: freeze first learned version adapter while acquiring
    # the next skill in a new adapter. No language core tensor is modified.
    adapters={};mod_reports=[];mod_child=j.fork(0,j.state({"arm":"version_adapter"}),branch,"version_adapter")
    for stage,train in ((1,train1),(2,train2)):
        torch.manual_seed(194+stage);rng=random.Random(194+stage);ad=VersionAdapter();opt=torch.optim.AdamW(ad.parameters(),lr=.008)
        for step in range(240):
            rr=rng.sample(train, min(24,len(train)));c,x,y=adapter_batch(rr);z=ad(c,x)
            loss=F.cross_entropy(z.reshape(-1,258),y.flatten(),ignore_index=-100);opt.zero_grad();loss.backward();opt.step()
        ad.eval().requires_grad_(False);w=out/(f"version_adapter_{stage}.pt");torch.save({"kind":"version_adapter","stage":stage,"state":ad.state_dict(),"base_sha256":PIN},w)
        adapters[stage]=ad;mod_reports.append({"stage":stage,"sha256":hashlib.sha256(w.read_bytes()).hexdigest(),"parameters":sum(v.numel() for v in ad.parameters())})
        j.record(mod_child,"version-"+str(stage),"SUCCESS",mod_reports[-1])
    # Final exams only after update selection; actual manifest is separate from
    # synthetic records and reports the candidate, not a deployed active version.
    anchor0=anchor(base);baseline={"exam1":native_score(base,exam1),"exam2":native_score(base,exam2),"anchor_nll":anchor0}
    for name,m in saved.items():
        results[name].update(exam1=native_score(m,exam1),exam2=native_score(m,exam2),anchor_delta=anchor(m)-anchor0,old_output_exact=sum(a==b for a,b in zip(old_outputs(m),base_old)),old_output_n=len(base_old))
        j.record(branch,"final-"+name,"SUCCESS" if results[name]["anchor_delta"]<=.02 else "FAILURE",{k:v for k,v in results[name].items() if k!="history"})
    real=[]
    for lang in ("en","ru"):
        for mode in MODES:
            flags=tuple(int(actual[k]) for k in MODES)
            real.append({"lang":lang,"mode":mode,"flags":flags,"answer":WORDS[lang][flags[MODES.index(mode)]]})
    def response(row):return adapter_answers(adapters[1 if row["mode"]=="changed" else 2],[row])[0]
    observed=[{"language":r["lang"],"mode":r["mode"],"answer":response(r),"expected":r["answer"]} for r in real]
    modular={"exam1":adapter_score(adapters[1],exam1),"exam2":adapter_score(adapters[2],exam2),"anchor_delta":anchor(base)-anchor0,"old_output_exact":sum(a==b for a,b in zip(old_outputs(base),base_old)),"old_output_n":len(base_old),"actual_version_answers":observed,"actual_version_exact":sum(x["answer"]==x["expected"] for x in observed),"modules":mod_reports,"steps":480,"typed_interface_only":True}
    results["version_adapter"]=modular;j.record(mod_child,"final","SUCCESS",modular)
    assert hashlib.sha256(p.read_bytes()).hexdigest()==PIN and all(torch.equal(base.state_dict()[k],v) for k,v in obj["model_state"].items())
    result={"schema":"golem.r194.v1","prior_receipt":seal,"version_packet":packet,"lineage_tests":test_count,"atlas_methods":ids,"baseline":baseline,"arms":results,"new_api_calls":0,"production_changed":False,"independent_exam":False,"memory":j.memory(),"limits":"Actual R19.3b lineage evaluated from recorded results; retention checked on matching archived items and negative controls, not every earlier skill. Active pointer is simulation. Shared EWC and adaptive LR rollback combined, not isolated causal ablation. Empirical Fisher on six replay texts, dev retention proxy, final anchor separate. Modular typed version renderer is separate learned head, not free-form native language or self-awareness; state fields are supplied and all flag combinations covered. Old text behavior preserved by routing to frozen base, not by proving all earlier capabilities. No live AURA, Trinity or HOME promotion."}
    result["receipt_sha256"]=digest(result);(out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("R194_NATIVE "+json.dumps({**{k:v for k,v in result.items() if k not in ("memory","arms")},"arms":{k:{a:z for a,z in v.items() if a!="history"} for k,v in results.items()}},sort_keys=True),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
