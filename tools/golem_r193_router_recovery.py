"""R19.3b: isolate router repair; byte-identical original specialists and renderer.
Train expanded bilingual intent curriculum; select only on fresh development prompts."""
import collections,hashlib,json,os,random,sys,time
from pathlib import Path
import torch
import torch.nn.functional as F
from golem_r193_symbiosis import (PIN,PRIOR,MODES,LANGS,TEMPLATES,WORDS,Router,Parity,Renderer,Relation,triples,question,gold,render_truth,digits,parse,feature,condition)
from golem_r171_teacher import digest
from nimb_r2 import Journal
R193="33958a80cca4e00e0f02bb65e7b88d971b33c23bb306eda4861a369eb05bb122"
# Diverse authored curriculum; none of the fresh dev/test strings below are included.
TRAIN={
"en":{
"relation":["Compare the two numbers.","Find their ordering.","Which is larger?","Determine whether X is smaller, larger or equal.","State the relative order.","What numerical relation holds?","Tell which number is greater.","Order the values without changing X and Y.","Give the comparison result.","Is X above or below Y, or equal?"],
"equality":["Check equality.","Do the two values coincide?","Are the numbers identical?","Tell whether the values match exactly.","Is X the same value as Y?","Test numerical equality.","Do they have the same magnitude?","Check whether X equals Y.","Are they equal to one another?","Do X and Y represent an identical number?"],
"parity":["Check parity.","Are the numbers both odd or both even?","Is their evenness the same?","Do both have matching odd/even status?","Does their parity agree?","Determine if they have equal parity.","Check matching parity of the pair.","Are they alike in being even or odd?","Tell if both have the same parity class.","Compare oddness only."],
"joint":["Compare them and report matching parity.","Give both the numerical relation and parity agreement.","Find the relative order plus same-parity status.","State which is greater and whether both are even or odd.","Return ordering and matching odd/even class.","Tell the comparison result and whether parity is identical.","Give two results: relative order and parity match.","Determine both comparison and parity agreement.","Report whether X is smaller, equal or greater and if parity matches.","Find order together with common parity."],
"unknown":["What is the sum of X and Y?","Calculate their product.","What color are X and Y?","Who owns the numbers?","Describe their units.","What is the square root of X?","Find the difference.","What is their weight?","Compare their colors, not their values.","What is the history of the numbers?","Tell me a joke about equality.","Calculate the quotient."]},
"ru":{
"relation":["Сравни два числа.","Определи их порядок.","Какое число больше?","Укажи, X меньше, больше или равно Y.","Назови относительный порядок.","Какое числовое отношение выполняется?","Скажи, какое значение больше.","Определи порядок значений.","Дай результат сравнения.","X больше, меньше или равен Y?"],
"equality":["Проверь равенство.","Совпадают ли два значения?","Идентичны ли числа?","Скажи, совпадают ли значения точно.","X имеет то же значение, что и Y?","Проверь числовое равенство.","Одинакова ли величина двух чисел?","Проверь, равно ли X числу Y.","Равны ли они друг другу?","Представляют ли X и Y одно число?"],
"parity":["Проверь чётность.","Оба числа нечётные или оба чётные?","Совпадает ли их чётность?","Одинаковый ли у чисел статус чётности?","Совпадают ли классы чётности?","Определи, равна ли их чётность.","Проверь совпадение чётности пары.","Оба ли они чётные либо нечётные?","Скажи, одинаковая ли чётность у обоих.","Сравни только чётность."],
"joint":["Сравни числа и сообщи совпадение чётности.","Укажи числовое отношение и совпадение чётности.","Найди относительный порядок и общую чётность.","Скажи, какое больше и оба ли чётные или нечётные.","Верни порядок и совпадение классов чётности.","Дай результат сравнения и одинаковость чётности.","Два результата: порядок и совпадение чётности.","Определи одновременно отношение и чётность.","Укажи меньше, равно или больше и совпадение чётности.","Найди порядок вместе с общей чётностью."],
"unknown":["Какова сумма X и Y?","Вычисли произведение.","Какого цвета X и Y?","Кому принадлежат числа?","Назови единицы измерения.","Каков квадратный корень X?","Найди разность.","Сколько они весят?","Сравни цвет чисел, а не их величину.","Расскажи историю чисел.","Расскажи шутку о равенстве.","Вычисли частное."]}}
DEV={
"en":{"relation":["Give the order of these values.","Which side is numerically larger?","Identify their comparison relation."],"equality":["Check if these values are exactly equal.","Do they denote the identical value?","Are X and Y numerically the same?"],"parity":["Do the values share a parity class?","Are they both even, or both odd?","Determine whether odd/even types match."],"joint":["Give the comparison and matching parity together.","Find the relative order and same parity status.","Tell which is larger and whether odd/even types match."],"unknown":["Find their average.","What is the color of X?","Tell me who chose Y."]},
"ru":{"relation":["Укажи порядок этих величин.","Какая сторона численно больше?","Определи отношение сравнения."],"equality":["Проверь, точно ли равны значения.","Обозначают ли они идентичную величину?","Численно ли одинаковы X и Y?"],"parity":["Принадлежат ли значения одному классу чётности?","Оба ли чётные либо оба нечётные?","Определи совпадение типов чётности."],"joint":["Дай сравнение и совпадение чётности вместе.","Найди относительный порядок и одинаковую чётность.","Скажи, какое больше и совпадают ли классы чётности."],"unknown":["Найди их среднее.","Каков цвет X?","Скажи, кто выбрал Y."]}}
TEST={
"en":{"relation":["Determine the numerical order of the pair.","Say whether X falls below, equals or exceeds Y.","Compare these values by magnitude."],"equality":["Check whether the two numbers denote exactly the same value.","Tell if the numerical values coincide.","Are the values of X and Y equal?"],"parity":["Decide whether both have the same odd/even class.","Do these two numbers match in parity?","Report if they are either both even or both odd."],"joint":["Provide the relative order plus whether their parity matches.","Compare X with Y; also determine parity agreement.","Give the magnitude comparison and common odd/even status."],"unknown":["What are the units of these values?","Can you compute the total of both numbers?","Which person selected the numbers?","Describe the color comparison, not the numeric order."]},
"ru":{"relation":["Определи числовой порядок пары.","Скажи, X ниже, равен или выше Y по величине.","Сравни данные значения по величине."],"equality":["Проверь, обозначают ли числа одну и ту же величину.","Скажи, совпадают ли числовые значения.","Равны ли значения чисел X и Y?"],"parity":["Реши, относятся ли оба к одному классу чётности.","Совпадают ли эти два числа по чётности?","Сообщи, являются ли оба чётными либо оба нечётными."],"joint":["Укажи относительный порядок и совпадает ли их чётность.","Сравни X с Y и дополнительно проверь общую чётность.","Дай сравнение величин и совпадение чётного или нечётного статуса."],"unknown":["Какие у величин единицы?","Можешь вычислить сумму обоих чисел?","Кто выбрал эти числа?","Опиши сравнение цветов, а не числовой порядок."]}}
def main(prior191,prior193,out):
    assert not os.getenv("JANUS_GOLEM_OPENROUTER_TOKEN")
    prior191=Path(prior191);prior193=Path(prior193);out=Path(out);out.mkdir(parents=True,exist_ok=True)
    torch.set_num_threads(2);torch.use_deterministic_algorithms(True);torch.manual_seed(193)
    a=json.loads((prior191/"result.json").read_text());aseal=a.pop("receipt_sha256");assert aseal==digest(a)==PRIOR
    bdoc=json.loads((prior193/"result.json").read_text());bseal=bdoc.pop("receipt_sha256");assert bseal==digest(bdoc)==R193
    assert bdoc["results"]["routed"]["exam"]["correct"]==108 and bdoc["results"]["oracle_route"]["exam"]["correct"]==765
    def load(directory,name,sha,cls,expected_kind):
        p=directory/(name+".pt");assert hashlib.sha256(p.read_bytes()).hexdigest()==sha
        z=torch.load(p,map_location="cpu",weights_only=True);assert z["kind"]==expected_kind and z["base_sha256"]==PIN
        m=cls();m.load_state_dict(z["state"],strict=True);return m.eval().requires_grad_(False)
    recovered=[]
    for r in sorted((r for r in a["results"] if r["kind"]=="relational_gru"),key=lambda r:tuple(r["dev"]),reverse=True):
        recovered.append((load(prior191,"relational_gru-"+str(r["seed"]),r["weights_sha256"],Relation,"relational_gru"),r["weights_sha256"]))
    assert [sha for _,sha in recovered]==bdoc["recovered_relational_weights"]
    parities=[(load(prior193,"parity-"+str(r["seed"]),r["weights_sha256"],Parity,"parity-"+str(r["seed"])),r["weights_sha256"]) for r in bdoc["parity_reports"]]
    renderer=load(prior193,"renderer",bdoc["renderer_sha256"],Renderer,"renderer")
    old_router=load(prior193,"router",bdoc["router_sha256"],Router,"router")
    def makeq(a,b,phrase):return f"X={a}; Y={b}. "+phrase
    train_phrases=set();rows=[]
    for li,l in enumerate(LANGS):
        for mi,m in enumerate(MODES):
            phrases=list(TEMPLATES[l][m][:2])+TRAIN[l][m]
            if m=="joint":
                connector=" Also " if l=="en" else " Также "
                phrases += [x.rstrip(".?")+ "."+connector+y[0].lower()+y[1:] for x in TRAIN[l]["relation"][:5] for y in TRAIN[l]["parity"][:5]]
            for phrase in phrases:
                for prefix in ("","Please: ","Task: ") if l=="en" else ("","Пожалуйста: ","Задача: "):
                    text=prefix+phrase;train_phrases.add(text)
                    rows.append((feature(makeq(17,81,text)),li*5+mi))
    assert not train_phrases&{t for lang in LANGS for mode in MODES for t in DEV[lang][mode]+TEST[lang][mode]}
    assert not {t for l in LANGS for m in MODES for t in DEV[l][m]}&{t for l in LANGS for m in MODES for t in TEST[l][m]}
    x=torch.stack([r[0] for r in rows]);y=torch.tensor([r[1] for r in rows])
    devx=torch.stack([feature(makeq(19,42,t)) for l in LANGS for m in MODES for t in DEV[l][m]])
    devy=torch.tensor([li*5+mi for li,l in enumerate(LANGS) for mi,m in enumerate(MODES) for _ in DEV[l][m]])
    new=Router();opt=torch.optim.AdamW(new.parameters(),lr=.003);rng=random.Random(1931);best=None
    j=Journal(out/"experience.sqlite");s=j.state({"checkpoint":PIN});b=j.fork(0,s)
    j.record(b,"prior","SUCCESS",{"prior_receipt":bseal,"reused_specialist_hashes":[sha for _,sha in recovered+parities],"renderer_sha256":bdoc["renderer_sha256"],"curriculum_rows":len(rows),"unique_phrases":len(train_phrases)})
    for step in range(1,301):
        ii=rng.sample(range(len(rows)),min(64,len(rows)));new.train();loss=F.cross_entropy(new(x[ii]),y[ii]);opt.zero_grad();loss.backward();opt.step()
        if step%20==0:
            new.eval()
            with torch.no_grad():
                z=new(devx);key=(int(z.argmax(1).eq(devy).sum()),-float(F.cross_entropy(z,devy)))
            j.record(b,"dev-"+str(step),"SUCCESS",{"step":step,"correct":key[0],"n":len(devy),"nll":-key[1]})
            if best is None or key>best[0]:best=(key,step,{k:v.detach().clone() for k,v in new.state_dict().items()})
    new.load_state_dict(best[2]);new.eval().requires_grad_(False)
    w=out/"expanded_router.pt";torch.save({"kind":"expanded_router","base_sha256":PIN,"state":new.state_dict()},w);router_sha=hashlib.sha256(w.read_bytes()).hexdigest()
    pool=list(range(10,1000));random.Random(19101).shuffle(pool)
    dev=triples(pool[650:790],19311,64);exam=triples(pool[790:],19312,64)
    vals=set()
    for seed in (19106,19204,19304):
        g=triples([n for n in range(1000,10000) if n not in vals],seed,128 if seed==19106 else 64);vals|={n for t in g for r in t for n in r[:2]}
    ood=triples([n for n in range(1000,10000) if n not in vals],19313,64)
    def cases(groups,templates):
        out=[]
        for i,g in enumerate(groups):
            for m in MODES[:4]:
                for a,bv,l,_ in g:
                    r,p=gold(a,bv,m);t=templates[l][m][i%len(templates[l][m])]
                    out.append({"q":makeq(a,bv,t),"lang":l,"mode":m,"r":r,"p":p,"answer":render_truth(l,m,r,p)})
        return out
    def neg(templates):
        out=[]
        for l in LANGS:
            for i,(a,bv) in enumerate(((17,81),(25,25),(73,12),(1234,5643),(0,0),(45,78))):
                for t in templates[l]["unknown"]:
                    out.append({"q":makeq(a,bv,t),"answer":"HOLD","category":"unsupported"})
                q=makeq(a,bv,templates[l]["relation"][i%3]);out.extend([{"q":q.replace(f"Y={bv}","Y=?"),"answer":"HOLD","category":"malformed"},{"q":q+f" X={bv}","answer":"HOLD","category":"duplicate"},{"q":q.replace(f"X={a}",f"X={a}.5"),"answer":"HOLD","category":"malformed"}])
        return out
    dv=cases(dev,DEV);dn=neg(DEV);ev=cases(exam,TEST);od=cases(ood,TEST);ne=neg(TEST)
    router=old_router
    @torch.no_grad()
    def infer(rows,policy,threshold=.9,record=False,route_threshold=.45):
        start=time.process_time();calls=collections.Counter();outputs=[];route_ok=0;typed_ok=0;render_ok=0;issued=0;packets=[];valid_conditions=[];valid_indices=[]
        feats=torch.stack([feature(r["q"]) for r in rows]);route_probs=router(feats).softmax(1)
        for i,row in enumerate(rows):
            q=row["q"];ab=parse(q);rc=int(route_probs[i].argmax());conf=float(route_probs[i,rc]);l=LANGS[rc//5];m=MODES[rc%5]
            if policy=="oracle_route" and row.get("mode"):l=row["lang"];m=row["mode"];conf=1.
            route_ok+=int(m==row.get("mode") and l==row.get("lang"))
            packet={"route":m,"lang":l,"route_confidence":conf,"relation":-1,"parity":-1,"sources":[],"status":"HOLD","reason":"invalid_or_unknown"}
            if ab is not None and m!="unknown" and conf>=route_threshold:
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

    def compact(d):return {k:v for k,v in d.items() if k!="rows"}
    results={};calibration={}
    for name,model in (("original_router",old_router),("expanded_router",new)):
        router=model;trials=[]
        for t in (.3,.4,.45,.55,.65,.75,.85,.95):
            known=infer(dv,"routed",record=False,route_threshold=t);negative=infer(dn,"routed",record=False,route_threshold=t)
            trials.append({"threshold":t,"known_correct":known["correct"],"known_issued":known["issued"],"negative_correct":negative["correct"],"negative_n":negative["n"],"false_releases":negative["n"]-negative["correct"]})
        chosen=max(trials,key=lambda z:(-z["false_releases"],z["known_correct"],-z["threshold"]))
        t=chosen["threshold"];calibration[name]={"selected":chosen,"trials":trials}
        child=j.fork(0,j.state({"router":name}),b,name);j.record(child,"calibration","SUCCESS",calibration[name])
        results[name]={"exam":infer(ev,"routed",record=True,route_threshold=t),"ood":infer(od,"routed",record=True,route_threshold=t),"negative":infer(ne,"routed",record=True,route_threshold=t)}
        j.record(child,"exam","SUCCESS",{k:compact(v) for k,v in results[name].items()});mem=j.memory();j.restore(child,s,"rollback");assert mem==j.memory()
    router=new
    results["expanded_adaptive"]={"exam":infer(ev,"adaptive",bdoc["adaptive_threshold"],True,calibration["expanded_router"]["selected"]["threshold"]),"ood":infer(od,"adaptive",bdoc["adaptive_threshold"],True,calibration["expanded_router"]["selected"]["threshold"]),"negative":infer(ne,"adaptive",bdoc["adaptive_threshold"],True,calibration["expanded_router"]["selected"]["threshold"])}
    results["oracle_route"]={"exam":infer(ev,"oracle_route",record=True),"ood":infer(od,"oracle_route",record=True)}
    j.record(b,"adaptive_and_oracle","SUCCESS",{k:{a:compact(z) for a,z in results[k].items()} for k in ("expanded_adaptive","oracle_route")})
    for name in ("original_router","expanded_router","expanded_adaptive"):
        rr=results[name]["negative"]["rows"];results[name]["negative"]["by_category"]={k:{"correct":sum(r["output"]=="HOLD" for r,i in zip(rr,ne) if i["category"]==k),"n":sum(i["category"]==k for i in ne)} for k in ("unsupported","malformed","duplicate")}
    result={"schema":"golem.r193.router_recovery.v1","parent_receipt":bseal,"new_router_sha256":router_sha,"prior_router_sha256":bdoc["router_sha256"],"specialists_frozen":True,"renderer_frozen":True,"train_phrases":len(train_phrases),"train_rows":len(rows),"training_steps":300,"router_dev_correct":best[0][0],"router_dev_n":len(devy),"selected_step":best[1],"calibration":calibration,"exam_rows":len(ev),"ood_rows":len(od),"negative_rows":len(ne),"results":results,"new_api_calls":0,"production_changed":False,"independent_exam":False,"memory":j.memory(),"limits":"Same learned router architecture; expanded authored training paraphrases, new authored dev/test templates and pair draws, not independent. Original relation/parity/renderer weights loaded from exact prior receipts; no retraining those organs. Exact output validated against predicted packet not gold at runtime. Threshold tuned on dev with negative-release priority. New test contains unsupported tasks, not a comprehensive safety proof. No native speech or production admission."}
    result["receipt_sha256"]=digest(result);(out/"result.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
    print("R193_REPAIR "+json.dumps({**{k:v for k,v in result.items() if k not in ("memory","results","calibration")},"calibration":{k:v["selected"] for k,v in calibration.items()},"results":{k:{a:compact(z) for a,z in v.items()} for k,v in results.items()}},sort_keys=True),flush=True)
if __name__=="__main__":main(*sys.argv[1:])
