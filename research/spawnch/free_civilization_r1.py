"""Bounded Genesis civilization experiment. Local world overlay, no external authority.
Exact R1.9 policy inheritance; legacy world snapshot is explicitly partial."""
import argparse, collections, copy, gzip, json, pathlib, random, resource, sys, time, types, os
import numpy as np
from agent_intellectual_evolution_r19 import Policy, canonical, sha, require, state, task_for, solve, exam, PIN
PARENT="7b9732ed30ebaf36333e0fbece63566dd5925e15ea04e0dd6aed625c94d7c3ca"
N=64
ROUNDS=24
ACTIONS=("EXPLORE","EXPLOIT","MUTATE","OBSERVE","REST","SCHOOL","CLAIM","BUILD","TRADE","RESEARCH","PVP")
def inherit(weights,seed):
    p=Policy(seed)
    p.w=np.array(weights["w"]);p.b=np.array(weights["b"]);oldv=np.array(weights["v"]);oldc=np.array(weights["c"])
    require(p.w.shape==(6,8) and p.b.shape==(8,) and oldv.shape==(8,5) and oldc.shape==(5,),"parent weights")
    p.v=np.concatenate([oldv,np.repeat(oldv.mean(axis=1,keepdims=True),6,axis=1)],axis=1)
    p.c=np.concatenate([oldc,np.repeat(oldc.mean(),6)])
    require(sha({"w":p.w.tolist(),"b":p.b.tolist(),"v":p.v[:,:5].tolist(),"c":p.c[:5].tolist()})==sha(weights),"inheritance")
    return p
def read_parent(root):
    r=json.loads((root/"report.json").read_bytes())
    require(r.pop("receipt_sha256")==PARENT==sha(r) and r["run_id"]=="48292637478","parent report")
    last={};head="0"*64;seq=0
    with gzip.open(root/"events.jsonl.gz","rt") as f:
        for line in f:
            d=json.loads(line);h=d.pop("sha256");seq+=1
            require(d["seq"]==seq and d["parent_sha256"]==head and sha(d)==h,"parent journal");head=h
            if d["arm"]=="free":last[d["agent"]]=d["policy_sha256"]
    require(head==r["journal_head"] and seq==r["journal_events"],"journal end")
    with gzip.open(root/"free-biographies.jsonl.gz","rt") as f:b=[json.loads(l) for l in f]
    w=json.loads((root/"free-world.json").read_bytes());rows={a["id"]:a for a in w["population"]}
    require(len(b)==len(rows)==len(last)==N,"parent census")
    for x in b:require(sha(x["policy_weights"])==last[x["final"]["uuid"]] and x["final"]["uuid"] in rows,"weight provenance")
    return b,rows
def choose(p,x):
    _,q=p.values(x)
    k=int(p.rng.integers(len(ACTIONS))) if p.rng.random()<.30 else int(np.argmax(q))
    return k,q.tolist()
def run(source,parent,out):
    sys.path.insert(0,str(source))
    pkg=types.ModuleType("janus_genesis");pkg.__path__=[str(source/"janus_genesis")];sys.modules["janus_genesis"]=pkg
    from janus_genesis.world import JanusWorld
    from janus_genesis.agent import JanusAgent
    from janus_genesis.np_task import NPTask
    from janus_genesis.social_learning import SocialLearningEngine
    bios,rows=read_parent(parent);start=time.monotonic();arms=[];seq=0;head="0"*64
    def guard():require(time.monotonic()-start<145 and resource.getrusage(resource.RUSAGE_SELF).ru_maxrss<1024*1024,"resource budget")
    with gzip.open(out/"civilization-events.jsonl.gz","wt") as log:
        def emit(d):
            nonlocal seq,head
            seq+=1;d={"seq":seq,"parent_sha256":head,**d};head=sha(d);log.write(canonical(dict(d,sha256=head)).decode()+"\n")
        for mode in ("frozen","adaptive"):
            random.seed(2019);np.random.seed(2019)
            world=JanusWorld(save_file=str(out/f"{mode}-world.json"),real_economy=None,hrain_daemon=None)
            world.raid_chance_override=world.market_chance_override=0.
            agents=[];policies=[];social=SocialLearningEngine()
            for i,b in enumerate(bios):
                uid=b["final"]["uuid"];d=copy.deepcopy(rows[uid])
                # Legacy world snapshot lacks actual memories and RNG. Never fabricate them.
                d["belief"]=b["final"]["belief"]
                a=JanusAgent.from_dict(d);a.needs=dict(b["final"]["needs"])
                require(a.id==uid,"UUID")
                agents.append(a);policies.append(inherit(b["policy_weights"],20000+i))
            world.population=agents
            # Fresh local overlay: one virtual territory per index; voluntary schools.
            schools={};members={};land={};buildings={};knowledge=[set() for _ in agents]
            tokens=[12]*N;counts=collections.Counter();success=collections.Counter();stats=[collections.Counter() for _ in agents]
            initial=[sha(p.weights()) for p in policies]
            before=[exam(a,NPTask,i) for i,a in enumerate(agents)]
            for tick in range(ROUNDS):
                choices=[];features=[]
                for i,a in enumerate(agents):
                    guard();x=np.array([1.,min(1,len(a.config_memory)/20),float(a.score),float(a.needs.get("energy",1)),float(a.needs.get("hunger",1)),tick/ROUNDS])
                    k,q=choose(policies[i],x);choices.append((k,q));features.append(x)
                trade=[i for i,(k,q) in enumerate(choices) if ACTIONS[k]=="TRADE"]
                duel=[i for i,(k,q) in enumerate(choices) if ACTIONS[k]=="PVP"]
                trade_peer={};duel_peer={}
                for group,peers in ((trade,trade_peer),(duel,duel_peer)):
                    for a,b in zip(group[::2],group[1::2]):peers[a]=b;peers[b]=a
                outcomes={};rewarded={}
                for i,a in enumerate(agents):
                    guard();random.seed(21000000+tick*N+i);k,q=choices[i];action=ACTIONS[k];counts[action]+=1;stats[i][action]+=1
                    detail={};reward=0.;prior=state(a);before_tokens=tokens[i];ok=False
                    if action in ("EXPLORE","EXPLOIT","MUTATE","OBSERVE","RESEARCH","PVP"):
                        if action=="MUTATE":a.base_config=a.mutate_config();a._update_current_config()
                        if action=="EXPLOIT" and a.config_memory:a.base_config=max(a.config_memory,key=lambda e:e["score"])["config"].copy();a._update_current_config()
                        if action=="OBSERVE":
                            peer=agents[int(policies[i].rng.integers(N))]
                            ok=a.observe(peer);detail={"teacher":peer.id,"copied":ok}
                        if action=="PVP" and i not in duel_peer:
                            detail={"status":"NO_MUTUAL_OPPONENT"}
                        else:
                            n,m=(6,12) if tick%2==0 else (10,38)
                            if action=="RESEARCH":
                                n=int(policies[i].rng.choice([6,8,10,12]));m=3*n;detail["self_selected_difficulty"]=n
                            seed=22000000+tick*N+(min(i,duel_peer[i]) if action=="PVP" else i)
                            t=task_for(NPTask,seed,n,m)
                            if action=="PVP":random.seed(seed)
                            good,sec,ans=solve(a,t);world.reward_agent(a,float(good));ok=bool(good)
                            detail.update(seed=seed,clauses=t.clauses,assignment=ans,verified=good,seconds=sec)
                            stats[i]["sat_attempts"]+=1;stats[i]["sat_solved"]+=good
                            if good:knowledge[i].add(sha({"seed":seed,"n":n,"m":m}))
                            reward=float(good)-.05
                            if action=="PVP":outcomes[i]=good
                    elif action=="SCHOOL":
                        if i not in members:
                            candidates=[s for s,v in schools.items() if len(v)<8]
                            s=int(policies[i].rng.choice(candidates)) if candidates and policies[i].rng.random()<.7 else i
                            if s not in schools:schools[s]=set()
                            if len(schools[s])<8:schools[s].add(i);members[i]=s;ok=True
                        detail={"school":members.get(i),"members":len(schools.get(members.get(i),[]))}
                        reward=.20 if ok else 0.
                    elif action=="CLAIM":
                        if i not in land:land[i]=i;ok=True
                        detail={"territory":land.get(i)};reward=.15 if ok else 0.
                    elif action=="BUILD":
                        if i in land and tokens[i]>=3 and buildings.get(i,0)<3:
                            tokens[i]-=3;buildings[i]=buildings.get(i,0)+1;ok=True
                        detail={"territory":land.get(i),"structures":buildings.get(i,0)};reward=.35 if ok else 0.
                    elif action=="TRADE":
                        j=trade_peer.get(i)
                        if j is not None and i<j:
                            # Mutual offers: exchange one verifiable research digest each; one virtual token from buyer.
                            if knowledge[i] and knowledge[j] and tokens[j]>0:
                                ki=sorted(knowledge[i])[0];kj=sorted(knowledge[j])[0]
                                knowledge[i].add(kj);knowledge[j].add(ki);tokens[j]-=1;tokens[i]+=1
                                rewarded[i]=rewarded[j]={"peer":agents[j].id if i<j else agents[i].id,"digests":[ki,kj]}
                        if i in rewarded:ok=True;reward=.2;detail={"peer":agents[j].id,"exchange":rewarded[i]["digests"]}
                        else:detail={"status":"NO_MATCH_OR_RESOURCES"}
                    elif action=="REST":ok=True;reward=0.
                    if ok:success[action]+=1
                    if mode=="adaptive":policies[i].update(features[i],k,reward)
                    emit({"arm":mode,"tick":tick,"agent":a.id,"action":action,"predicted_values":q,"result":detail,"reward":reward,"success":ok,"state_before":prior,"state_after":state(a),"tokens_before":before_tokens,"tokens_after":tokens[i],"policy_sha256":sha(policies[i].weights())})
                for i,j in duel_peer.items():
                    if i<j and i in outcomes and j in outcomes:
                        win=i if outcomes[i]>outcomes[j] else j if outcomes[j]>outcomes[i] else None
                        if win is not None:stats[win]["pvp_wins"]+=1
                        stats[i]["pvp_matches"]+=1;stats[j]["pvp_matches"]+=1
                        emit({"arm":mode,"tick":tick,"action":"PVP_RESULT","agents":[agents[i].id,agents[j].id],"verified":[outcomes[i],outcomes[j]],"winner":None if win is None else agents[win].id})
                require(sum(tokens)+3*sum(buildings.values())==12*N and min(tokens)>=0,"virtual resource conservation")
                random.seed(23000000+tick);world.update()
            after=[exam(a,NPTask,i) for i,a in enumerate(agents)]
            records=[]
            for i,a in enumerate(agents):
                pre=sum(v["verified"] for v in before[i]);post=sum(v["verified"] for v in after[i])
                records.append({"uuid":a.id,"index":i,"parent_weights_sha256":sha(bios[i]["policy_weights"]),"weights":policies[i].weights(),"updates":policies[i].steps,"before_exam":before[i],"after_exam":after[i],"reference_exam_score":post/8,"official_gs":None,"activity":dict(stats[i]),"school":members.get(i),"territory":land.get(i),"structures":buildings.get(i,0),"knowledge":sorted(knowledge[i]),"virtual_tokens":tokens[i],"native_state":a.to_dict(),"needs":a.needs})
            with gzip.open(out/f"{mode}-citizens.jsonl.gz","wt") as f:
                for row in records:f.write(canonical(row).decode()+"\n")
            arms.append({"arm":mode,"agents":N,"choices":dict(counts),"success_by_action":dict(success),"schools":len(schools),"multi_member_schools":sum(len(v)>1 for v in schools.values()),"school_members":len(members),"territories":len(land),"structures":sum(buildings.values()),"trade_participants":success["TRADE"],"pvp_matches":sum(s["pvp_matches"] for s in stats)//2,"sat_attempts":sum(s["sat_attempts"] for s in stats),"sat_solved":sum(s["sat_solved"] for s in stats),"exam_before":sum(sum(v["verified"] for v in row) for row in before),"exam_after":sum(sum(v["verified"] for v in row) for row in after),"protected_before":sum(sum(v["verified"] for v in row[:4]) for row in before),"protected_after":sum(sum(v["verified"] for v in row[:4]) for row in after),"updates":sum(p.steps for p in policies),"changed_policies":sum(sha(p.weights())!=initial[i] for i,p in enumerate(policies)),"top_reference":[{"uuid":r["uuid"],"score":r["reference_exam_score"],"activity":r["activity"]} for r in sorted(records,key=lambda r:-r["reference_exam_score"])[:3]]})
    result={"status":"PASS_BOUNDED_CIVILIZATION_REFERENCE","run_id":os.environ.get("GITHUB_RUN_ID"),"parent_report":PARENT,"inherited_uuids":N,"inherited_parameters_per_agent":101,"expanded_parameters_per_agent":155,"arms":arms,"journal_events":seq,"journal_head":head,"full_native_state_inheritance":False,"missing_parent_state":["config_memory","sat_memory","hypotheses","RNG","other legacy serializer omissions"],"official_gs":"UNKNOWN","elapsed_seconds":time.monotonic()-start,"production_admission":"HOLD","p_vs_np":"OPEN","external_effects":False,"gs_delta":0}
    result["receipt_sha256"]=sha(result);(out/"report.json").write_bytes(canonical(result));print("SPAWNCH_FREE_CIV_R1_RESULT",json.dumps(result),flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--source",type=pathlib.Path,required=True);p.add_argument("--parent",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True);run(a.source.resolve(),a.parent.resolve(),a.out.resolve())
