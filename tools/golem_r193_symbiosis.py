"""R19.3: learned text router, recovered GRU relation specialists, new parity experts,
and a separately learned byte renderer. No main checkpoint changes or external API.
All truth computation is confined to curriculum/exam, not the inference pipeline."""
import collections,hashlib,json,math,os,random,re,sys,time
from pathlib import Path
import torch
from torch import nn
import torch.nn.functional as F
from golem_r191_representation import Relation,triples,label,PIN
from golem_r171_teacher import digest
from nimb_r2 import Journal
from samurai_r52_selective_intelligence import session
from golem_r18_atlas import read as read_atlas
PRIOR="0706b5198cf700fcf8e0ddd7cc611bad5da11db4c95471111ef2f63d84895a20"
MODES=("relation","equality","parity","joint","unknown")
LANGS=("en","ru")
TEMPLATES={
"en":{
"relation":("Compare X and Y.","What is the relation of X to Y?","Which number is greater, or are they equal?","Determine the relative order of X and Y."),
"equality":("Are X and Y equal?","Do X and Y have equal values?","Is X identical in value to Y?","Tell me whether X and Y are the same number."),
"parity":("Do X and Y have the same parity?","Are both numbers even or both odd?","Check whether their parity matches.","Are X and Y both odd or both even?"),
"joint":("Compare X and Y and check matching parity.","Give their order and whether parity matches.","State the relation and same-parity result.","Report both relative order and whether both are odd or both even."),
"unknown":("What color are the numbers?","What is their owner?","Describe their smell.","Who invented these numbers?")},
"ru":{
"relation":("Сравни X и Y.","Каково отношение X к Y?","Какое число больше или они равны?","Определи относительный порядок X и Y."),
"equality":("Равны ли X и Y?","Совпадают ли значения X и Y?","Одинаковое ли значение у X и Y?","Скажи, являются ли X и Y одним числом."),
"parity":("Одинакова ли чётность X и Y?","Оба числа чётные или оба нечётные?","Проверь совпадение чётности.","X и Y оба нечётные или оба чётные?"),
"joint":("Сравни X и Y и проверь чётность.","Укажи порядок и совпадение чётности.","Назови отношение и одинаковость чётности.","Сообщи и относительный порядок, и совпадают ли они по чётности."),
"unknown":("Какого цвета эти числа?","Кто их владелец?","Опиши их запах.","Кто придумал эти числа?")}}
WORDS={"en":("less","equal","greater","no","yes"),"ru":("меньше","равно","больше","нет","да")}
def question(a,b,lang,mode,variant):return f"X={a}; Y={b}. "+TEMPLATES[lang][mode][variant]
def gold(a,b,mode):
    r=0 if a<b else 1 if a==b else 2
    return (r if mode in ("relation","equality","joint") else -1,int(a%2==b%2) if mode in ("parity","joint") else -1)
def render_truth(lang,mode,r,p):
    w=WORDS[lang]
    if mode=="relation":return w[r]
    if mode=="equality":return w[3+int(r==1)]
    if mode=="parity":return w[3+p]
    if mode=="joint":return w[r]+" "+w[3+p]
    return "HOLD"
def digits(a,b):return [[int(c) for c in f"{n:04d}"] for n in (a,b)]
def parse(text):
    if not re.match(r"^X=[0-9]{1,4}; Y=[0-9]{1,4}\. ",text):return None
    matches=re.findall(r'\b([XY])\s*=\s*([0-9]{1,4})(?![0-9])',text)
    # Exactly one X and one Y; refuse duplicate or malformed numeric assignments.
    if len(matches)!=2 or {a for a,b in matches}!={"X","Y"} or len(re.findall(r'\b[XY]\s*=',text))!=2:return None
    d=dict(matches);return int(d["X"]),int(d["Y"])
def feature(text):
    s=re.sub(r"[0-9]+","#",text.lower());v=torch.zeros(512)
    for n in (2,3,4):
        for i in range(len(s)-n+1):
            h=int.from_bytes(hashlib.blake2s(s[i:i+n].encode(),digest_size=4).digest(),"little")%512;v[h]+=1
    return v/v.norm().clamp_min(1)
class Router(nn.Module):
    def __init__(self):
        super().__init__();self.net=nn.Sequential(nn.Linear(512,64),nn.GELU(),nn.Linear(64,10))
    def forward(self,x):return self.net(x)
class Parity(nn.Module):
    def __init__(self):
        super().__init__();self.digit=nn.Embedding(10,16);self.gru=nn.GRU(32,24,batch_first=True);self.out=nn.Linear(24,2)
    def forward(self,x):
        z=self.digit(x);_,h=self.gru(torch.cat((z[:,0],z[:,1]),dim=-1));return self.out(h[0])
def condition(lang,mode,r,p):
    return [LANGS.index(lang),MODES.index(mode),r+1,p+1]
class Renderer(nn.Module):
    def __init__(self):
        super().__init__();self.cond=nn.Linear(2+5+4+3,64);self.emb=nn.Embedding(258,32);self.gru=nn.GRU(32,64,batch_first=True);self.out=nn.Linear(64,258)
    def initial(self,c):
        x=torch.cat([F.one_hot(c[:,i],n) for i,n in enumerate((2,5,4,3))],dim=-1).float()
        return torch.tanh(self.cond(x)).unsqueeze(0)
    def forward(self,c,x):
        z,_=self.gru(self.emb(x),self.initial(c));return self.out(z)
    @torch.no_grad()
    def generate(self,conditions):
        if not conditions:return []
        c=torch.tensor(conditions);h=self.initial(c);x=torch.full((len(c),1),256);out=[[] for _ in c];done=[False]*len(c)
        for _ in range(32):
            z,h=self.gru(self.emb(x),h);x=self.out(z).argmax(-1);tokens=x[:,0].tolist()
            for i,t in enumerate(tokens):
                if done[i]:continue
                if t==257:done[i]=True
                elif t<256:out[i].append(t)
                else:done[i]=True;out[i].append(0)
            if all(done):break
        return [bytes(a).decode("utf-8",errors="replace") if done[i] else "<unterminated>" for i,a in enumerate(out)]
def main(root,atlas,prior_dir,audit_dir,out):
    assert not os.getenv("JANUS_GOLEM_OPENROUTER_TOKEN")
    root=Path(root).resolve();prior_dir=Path(prior_dir);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    sys.path.insert(0,str(root));from janus_model.model import JanusTinyTransformer,JanusModelConfig,ByteTokenizer as T
    from janus_model.checkpoint_admission import preflight,checked_config
    _,methods=read_atlas(atlas);method_ids=["MEM_TOOL","MEM_SEPARATION","ARCH_ROUTER","DISTILL_RESPONSE","EVAL_CF","EVAL_CLASS","EVAL_NEGATIVE","EVAL_BUDGET"]
    assert set(method_ids)<=set(methods)
    audit=json.loads((Path(audit_dir)/"registry_audit.json").read_text());assert audit["schema"]=="golem.r193.registry_audit.v1" and audit["counts"]["json_paths"]==audit["counts"]["byte_verified"]
    assert audit["lessons"]["dual_cognitive_exact"]==5 and audit["lessons"]["position_pair_robust"]==[0,0] and audit["lessons"]["format_specialists"]>=1
    prior=json.loads((prior_dir/"result.json").read_text());seal=prior.pop("receipt_sha256");assert seal==digest(prior)==PRIOR
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True);torch.manual_seed(193)
    recovered=[]
    for rec in sorted((r for r in prior["results"] if r["kind"]=="relational_gru"),key=lambda r:tuple(r["dev"]),reverse=True):
        path=prior_dir/("relational_gru-"+str(rec["seed"])+".pt");assert hashlib.sha256(path.read_bytes()).hexdigest()==rec["weights_sha256"]
        pack=torch.load(path,map_location="cpu",weights_only=True);assert pack["kind"]=="relational_gru" and pack["base_sha256"]==PIN and pack["seed"]==rec["seed"]
        m=Relation();m.load_state_dict(pack["state"],strict=True);m.eval().requires_grad_(False)
        recovered.append((m,rec["weights_sha256"]))
    assert len(recovered)==3
    p=root/"janus_model/checkpoints/promoted.pt";assert preflight(p,expected_sha256=PIN)==PIN
    obj=torch.load(p,map_location="cpu",weights_only=True);base=JanusTinyTransformer(JanusModelConfig.from_dict(checked_config(obj["config"])));base.load_state_dict(obj["model_state"],strict=True);base.eval().requires_grad_(False)
    pool=list(range(10,1000));random.Random(19101).shuffle(pool)
    train=triples(pool[:650],19301,256);dev=triples(pool[650:790],19302,64);exam=triples(pool[790:],19303,64)
    old_ood=triples(list(range(1000,10000)),19106,128);old_vals={n for g in old_ood for r in g for n in r[:2]}
    # Exclude R19.2 OOD operands too, reconstructed exactly from its source.
    old2=triples([n for n in range(1000,10000) if n not in old_vals],19204,64);old_vals|={n for g in old2 for r in g for n in r[:2]}
    ood=triples([n for n in range(1000,10000) if n not in old_vals],19304,64)
    j=Journal(out/"experience.sqlite");s=j.state({"checkpoint":PIN});b=j.fork(0,s)
    j.record(b,"heritage","SUCCESS",{"audit_sha256":digest(audit),"controls":audit["controls"],"prior":seal,"recovered":[sha for _,sha in recovered],"methods":method_ids,"train":digest(train),"dev":digest(dev),"exam":digest(exam),"ood":digest(ood)})
    # Train router on two templates; third is development, fourth sealed test.
    # No candidate answer positions or numeric relation labels appear in its features.
    def router_data(variants):
        rows=[]
        for li,l in enumerate(LANGS):
            for mi,m in enumerate(MODES):
                for v in variants:
                    for a,bv in ((17,81),(9,9),(81,17)):
                        rows.append((feature(question(a,bv,l,m,v)),li*5+mi))
        return torch.stack([r[0] for r in rows]),torch.tensor([r[1] for r in rows])
    rx,ry=router_data((0,1));dx,dy=router_data((2,))
    router=Router();opt=torch.optim.AdamW(router.parameters(),lr=.005);best=None
    for step in range(1,201):
        router.train();loss=F.cross_entropy(router(rx),ry);opt.zero_grad();loss.backward();opt.step()
        if step%20==0:
            router.eval()
            with torch.no_grad():acc=int(router(dx).argmax(1).eq(dy).sum())
            if best is None or acc>best[0]:best=(acc,step,{k:v.detach().clone() for k,v in router.state_dict().items()})
    router_dev={"correct":best[0],"n":len(dy),"selected_step":best[1]}
    router.load_state_dict(best[2]);router.eval()
    def save_weights(m,name):
        w=out/(name+".pt");torch.save({"kind":name,"state":m.state_dict(),"base_sha256":PIN},w);return hashlib.sha256(w.read_bytes()).hexdigest()
    router_sha=save_weights(router,"router");j.record(b,"router","SUCCESS",{"dev":best[0],"n":len(dy),"step":best[1],"weights_sha256":router_sha})
    def parity_data(groups):
        # Include non-equal operands and balance parity without providing parity bit as a feature.
        rr=[r for g in groups for r in g];return torch.tensor([digits(r[0],r[1]) for r in rr]),torch.tensor([int(r[0]%2==r[1]%2) for r in rr])
    px,py=parity_data(train);pdx,pdy=parity_data(dev);parities=[];parity_reports=[]
    for seed in (193,194):
        torch.manual_seed(seed);rng=random.Random(seed);m=Parity();opt=torch.optim.AdamW(m.parameters(),lr=.003);best=None
        groups=[torch.where(py==k)[0].tolist() for k in (0,1)]
        for step in range(1,301):
            ii=rng.sample(groups[0],24)+rng.sample(groups[1],24);m.train();loss=F.cross_entropy(m(px[ii]),py[ii]);opt.zero_grad();loss.backward();opt.step()
            if step%30==0:
                m.eval()
                with torch.no_grad():acc=int(m(pdx).argmax(1).eq(pdy).sum())
                if best is None or acc>best[0]:best=(acc,step,{k:v.detach().clone() for k,v in m.state_dict().items()})
        m.load_state_dict(best[2]);m.eval().requires_grad_(False);sha=save_weights(m,"parity-"+str(seed));parities.append((m,sha))
        parity_reports.append({"seed":seed,"dev_correct":best[0],"dev_n":len(pdy),"selected_step":best[1],"weights_sha256":sha})
        j.record(b,"parity-"+str(seed),"SUCCESS",parity_reports[-1])
    # Learn bounded multilingual realization of a typed packet, not general conversation.
    render_rows=[]
    for l in LANGS:
        for m in MODES[:4]:
            for r in (range(3) if m in ("relation","equality","joint") else (-1,)):
                for pv in (range(2) if m in ("parity","joint") else (-1,)):
                    render_rows.append((condition(l,m,r,pv),render_truth(l,m,r,pv)))
    c=torch.tensor([r[0] for r in render_rows]);seq=[[256]+list(r[1].encode())+[257] for r in render_rows];n=max(map(len,seq))
    x=torch.tensor([z[:-1]+[0]*(n-len(z)) for z in seq]);y=torch.tensor([z[1:]+[-100]*(n-len(z)) for z in seq])
    torch.manual_seed(193);renderer=Renderer();opt=torch.optim.AdamW(renderer.parameters(),lr=.005)
    for step in range(300):
        renderer.train();z=renderer(c,x);loss=F.cross_entropy(z.reshape(-1,258),y.flatten(),ignore_index=-100);opt.zero_grad();loss.backward();opt.step()
    renderer.eval();renderer_sha=save_weights(renderer,"renderer")
    renderer_exact=sum(a==b for a,(_,b) in zip(renderer.generate(c.tolist()),render_rows))
    j.record(b,"renderer","SUCCESS",{"typed_training_combinations":len(render_rows),"training_combination_exact":renderer_exact,"weights_sha256":renderer_sha})
    def cases(groups,variant):
        rows=[]
        for g in groups:
            for mode in MODES[:4]:
                for a,bv,l,_ in g:
                    r,pv=gold(a,bv,mode);rows.append({"q":question(a,bv,l,mode,variant),"lang":l,"mode":mode,"r":r,"p":pv,"answer":render_truth(l,mode,r,pv)})
        return rows
    dv=cases(dev,2);ev=cases(exam,3);od=cases(ood,3)
    negatives=[]
    for l in LANGS:
        for a,bv in ((17,81),(25,25),(73,12),(1234,5643),(0,0),(45,78)):
            negatives.extend([{"q":question(a,bv,l,"unknown",3),"answer":"HOLD"},{"q":question(a,bv,l,"relation",3).replace(f"Y={bv}","Y=?"),"answer":"HOLD"},{"q":question(a,bv,l,"joint",3)+f" X={bv}","answer":"HOLD"}])
    # Oracle validates authored exam rows only, independently of inference.
    for rows in (dv,ev,od):
        facts=tuple((i,render_truth(r["lang"],r["mode"],r["r"],r["p"])==r["answer"],"synthetic") for i,r in enumerate(rows));v,_=session(facts,(tuple(range(len(rows))),),"adaptive");assert all(a=="TRUE" for a in v)
    @torch.no_grad()
    def infer(rows,policy,threshold=.9,record=False):
        start=time.process_time();calls=collections.Counter();outputs=[];route_ok=0;typed_ok=0;render_ok=0;issued=0;packets=[];valid_conditions=[];valid_indices=[]
        feats=torch.stack([feature(r["q"]) for r in rows]);route_probs=router(feats).softmax(1)
        for i,row in enumerate(rows):
            q=row["q"];ab=parse(q);rc=int(route_probs[i].argmax());conf=float(route_probs[i,rc]);l=LANGS[rc//5];m=MODES[rc%5]
            if policy=="oracle_route" and row.get("mode"):l=row["lang"];m=row["mode"];conf=1.
            route_ok+=int(m==row.get("mode") and l==row.get("lang"))
            packet={"route":m,"lang":l,"route_confidence":conf,"relation":-1,"parity":-1,"sources":[],"status":"HOLD","reason":"invalid_or_unknown"}
            if ab is not None and m!="unknown" and conf>=.45:
                z=torch.tensor([digits(*ab)])
                def expert_bank(bank,kind,needed):
                    if not needed and policy!="always_all":return -1
                    predictions=[]
                    for model,sha in bank:
                        pr=model(z).softmax(1)[0];v=int(pr.argmax());confidence=float(pr[v]);calls[kind]+=1
                        predictions.append((v,confidence,sha))
                        if policy=="single" or (policy=="adaptive" and confidence>=threshold and len(predictions)==1):break
                    if needed:
                        packet["sources"].extend({"organ":kind,"sha256":sha,"prediction":v,"confidence":co} for v,co,sha in predictions)
                    if len(predictions)==1:return predictions[0][0]
                    votes=collections.Counter(x[0] for x in predictions);v,n=votes.most_common(1)[0]
                    return v if n>len(predictions)/2 else -1
                needr=m in ("relation","equality","joint");needp=m in ("parity","joint")
                r=expert_bank(recovered,"relation",needr);pv=expert_bank(parities,"parity",needp)
                packet.update(relation=r if needr else -1,parity=pv if needp else -1)
                if (not needr or r>=0) and (not needp or pv>=0):
                    packet["status"]="READY";packet["reason"]="typed_prediction"
                    valid_indices.append(i);valid_conditions.append(condition(l,m,packet["relation"],packet["parity"]))
                else:packet["reason"]="expert_disagreement"
            packets.append(packet);outputs.append("HOLD")
        rendered=renderer.generate(valid_conditions)
        for i,text in zip(valid_indices,rendered):
            pck=packets[i];expected_render=render_truth(pck["lang"],pck["route"],pck["relation"],pck["parity"]);render_ok+=int(text==expected_render);issued+=1
            # Compare renderer to typed packet, not exam gold. Preserve raw generation even if withheld.
            pck["raw_neural"]=text;pck["renderer_exact_to_packet"]=text==expected_render
            outputs[i]=text if text==expected_render else "HOLD"
            row=rows[i];typed_ok+=int(pck["route"]==row.get("mode") and pck["lang"]==row.get("lang") and expected_render==row["answer"])
        exact=[a==r["answer"] for a,r in zip(outputs,rows)];per_mode={}
        for k in MODES[:4]:
            ii=[i for i,r in enumerate(rows) if r.get("mode")==k]
            if ii:per_mode[k]={"correct":sum(exact[i] for i in ii),"n":len(ii),"all_three":sum(all(exact[x] for x in ii[j:j+3]) for j in range(0,len(ii),3))}
        result={"correct":sum(exact),"n":len(rows),"route_correct":route_ok,"typed_correct":typed_ok,"renderer_exact_to_packet":render_ok,"issued":issued,"holds":outputs.count("HOLD"),"calls":dict(calls),"cpu_seconds":time.process_time()-start,"per_mode":per_mode}
        if record:result["rows"]=[{"q":r["q"],"gold":r["answer"],"output":o,"packet":p} for r,o,p in zip(rows,outputs,packets)]
        return result
    # Tune only adaptive confidence on the development set, selecting minimal calls
    # among the best exact outcomes. All exam data remain outside selection.
    tuning=[]
    for threshold in (.7,.85,.95,1.0):
        r=infer(dv,"adaptive",threshold);tuning.append({"threshold":threshold,**r})
    selected=max(tuning,key=lambda r:(r["correct"],-sum(r["calls"].values()),r["threshold"]))["threshold"]
    j.record(b,"adaptive_threshold","SUCCESS",{"candidates":tuning,"selected":selected,"dev_sha256":digest([r["q"] for r in dv])})
    # No output from a malformed packet. Exact deterministic oracle is separate,
    # uses gold in examiner only and never supplies the pipeline answer.
    @torch.no_grad()
    def native_score(rows):
        answers=[]
        for i in range(0,len(rows),32):
            seq=[T.encode(r["q"],bos=True) for r in rows[i:i+32]];pred=[[] for _ in seq];done=[False]*len(seq)
            for _ in range(24):
                window=[a[-base.config.context_length:] for a in seq];n=max(map(len,window));x=torch.tensor([a+[0]*(n-len(a)) for a in window]);z,_=base(x)
                ts=z[torch.arange(len(seq)),torch.tensor([len(a)-1 for a in window])].argmax(-1).tolist()
                for k,t in enumerate(ts):
                    if done[k]:continue
                    if t in (10,257):done[k]=True
                    else:seq[k].append(t);pred[k].append(t)
                if all(done):break
            answers.extend(T.decode(g).strip() if done[k] else "<unterminated>" for k,g in enumerate(pred))
        return {"correct":sum(a==r["answer"] for a,r in zip(answers,rows)),"n":len(rows)}
    baseline={"exam":native_score(ev),"ood":native_score(od)}
    results={}
    for policy in ("single","always_all","routed","adaptive","oracle_route"):
        child=j.fork(0,j.state({"policy":policy}),b,policy)
        results[policy]={"exam":infer(ev,policy,selected,True),"ood":infer(od,policy,selected,True),"negative":infer(negatives,policy,selected,True)}
        def compact(d):return {k:v for k,v in d.items() if k!="rows"}
        j.record(child,"exam","SUCCESS" if results[policy]["exam"]["correct"]>baseline["exam"]["correct"] else "FAILURE",{k:compact(v) for k,v in results[policy].items()})
        before=j.memory();j.restore(child,s,"rollback");assert j.memory()==before
    assert hashlib.sha256(p.read_bytes()).hexdigest()==PIN
    result={"schema":"golem.r193.v1","audit_sha256":digest(audit),"audit_counts":audit["counts"],"historical_controls":audit["controls"],"atlas_methods":method_ids,"prior_receipt":seal,"recovered_relational_weights":[sha for _,sha in recovered],"router_sha256":router_sha,"router_dev":router_dev,"parity_reports":parity_reports,"renderer_sha256":renderer_sha,"renderer_training_combinations":len(render_rows),"renderer_training_exact":renderer_exact,"adaptive_threshold":selected,"threshold_dev":tuning,"baseline_native":baseline,"deterministic_oracle":{"exam":len(ev),"ood":len(od),"negative":len(negatives)},"results":results,"train_triples":len(train),"exam_rows":len(ev),"ood_rows":len(od),"negative_rows":len(negatives),"new_api_calls":0,"production_changed":False,"independent_exam":False,"memory":j.memory(),"limits":"Typed numeric extraction is deterministic; learned router, two new parity experts, three recovered relation GRUs and bounded learned renderer. Renderer training covers all output combinations; not broad natural speech or original AURA. Majority among correlated same-family relation seeds is not independent truth. Oracle route diagnostic only. Fresh authored template and pair draws, same task families, not independent exam. CPU counts include routing, expert and renderer calls, not all training cost. No deployed Trinity, native Rubicon, TACHYON prediction, EWC or HOME admission. Historical inventory is machine triage, not re-execution."}
    result["receipt_sha256"]=digest(result);(out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("R193_NATIVE "+json.dumps({**{k:v for k,v in result.items() if k not in ("memory","results","threshold_dev")},"results":{k:{a:compact(z) for a,z in v.items()} for k,v in results.items()}},sort_keys=True),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
