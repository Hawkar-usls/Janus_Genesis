"""CROFT R2.2: exact prior artifact -> NIMB reference receipt -> new runner -> evaluation.
No training, no teacher, no claims of production NIMB admission.
"""
import base64, hashlib, importlib.util, io, itertools, json, math, os, random, sys, zipfile
from pathlib import Path
PIN="5264f0c5ebaad49ede828006a6a7e440f2e95bf087a8554823726aa8c1344452"
ZIP="0ea3a4ca1464b0c1ce1e22b79b6fe650eb26b65a152eff54a91031207ac82e5b"
SOURCE_RUN=48651470323
def sha(b):return hashlib.sha256(b).hexdigest()
def need(x,msg):
    if not x:raise ValueError(msg)
spec=importlib.util.spec_from_file_location("nimb_reference",sys.argv[2])
nimb=importlib.util.module_from_spec(spec);spec.loader.exec_module(nimb)
out=Path(sys.argv[3]);out.mkdir(parents=True,exist_ok=True)
db=out/"journal.sqlite"
def validate(raw):
    need(sha(raw)==PIN,"WEIGHT_HASH")
    x=json.loads(raw)
    need(x["schema"]=="croft.apprentice.linear_policy.v1" and x["features"]==["bias","already_done","unmet_prerequisite","missing_material","missing_site"],"SCHEMA")
    need(len(x["weights"])==5 and all(type(v) in (int,float) and math.isfinite(v) for v in x["weights"]),"WEIGHTS")
    return x
if sys.argv[1]=="capture":
    z=Path(sys.argv[4]).read_bytes()
    need(len(z)<100000 and sha(z)==ZIP,"SOURCE_ZIP")
    with zipfile.ZipFile(io.BytesIO(z)) as f:
        names=[i for i in f.infolist() if i.filename=="weights.json"]
        need(len(names)==1 and names[0].file_size<4096,"ZIP_MEMBER")
        raw=f.read(names[0])
    validate(raw)
    nimb.init(db)
    value={"source_run":SOURCE_RUN,"zip_sha256":ZIP,"weight_sha256":PIN,"bytes_b64":base64.b64encode(raw).decode(),"capture_job":os.environ["GITHUB_JOB"]}
    e=nimb.event("CROFT-R22",0,str(SOURCE_RUN),"SUCCESS",value)
    h=nimb.append(db,e);records=nimb.read(db)
    need(records=={h:e},"NIMB_CAPTURE")
    (out/"packet.json").write_text(nimb.canonical(records))
    print("CROFT_R22_CAPTURE",json.dumps({"source_run":SOURCE_RUN,"weight_sha256":PIN,"nimb_receipt":h,"job":os.environ["GITHUB_JOB"]}))
else:
    packet=json.loads(Path(sys.argv[4]).read_bytes());need(len(packet)==1,"PACKET_COUNT")
    h,e=next(iter(packet.items()));v=e["value"]
    need(e["cell"]=="CROFT-R22" and e["phase"]=="SUCCESS" and e["attempt"]==str(SOURCE_RUN) and v["source_run"]==SOURCE_RUN and v["zip_sha256"]==ZIP and v["weight_sha256"]==PIN and v["capture_job"]!=os.environ["GITHUB_JOB"],"BINDING")
    nimb.init(db)
    # Reject mutated ledger and changed weight bytes, then perform exact original merge.
    corrupt=json.loads(json.dumps(packet));corrupt[h]["value"]["source_run"]=0
    try:nimb.merge(db,corrupt);raise AssertionError("tamper accepted")
    except ValueError:pass
    need(nimb.read(db)=={},"ATOMIC_REJECTION")
    nimb.merge(db,packet);nimb.merge(db,packet)
    need(nimb.read(db)==packet,"RESTORE_REPLAY")
    raw=base64.b64decode(v["bytes_b64"],validate=True);w=validate(raw)["weights"]
    try:validate(raw+b" ");raise AssertionError("weight tamper accepted")
    except ValueError:pass
    (out/"weights.json").write_bytes(raw)
    def policy(w,x):return sum(a*b for a,b in zip(w,x))>=0
    masks=[(bits,policy(w,[1,*bits]),not any(bits)) for bits in itertools.product((0,1),repeat=4)]
    need(all(a==b for _,a,b in masks),"MASK_EXAM")
    def test(seed,mode,which):
        rng=random.Random(seed);n=9+seed%4;order=list(range(n));rng.shuffle(order)
        d={a:{b for b in order[:i] if rng.random()<.35} for i,a in enumerate(order)}
        m={a:mode=="complete" or rng.random()>.25 for a in order}
        s={a:mode=="complete" or rng.random()>.25 for a in order}
        done=set();bad=0
        while len(done)<n:
            f=lambda a:[1,int(a in done),int(bool(d[a]-done)),int(not m[a]),int(not s[a])]
            if which=="symbolic": eligible=[a for a in order if not any(f(a)[1:])]
            else:eligible=[a for a in order if policy(w,f(a))]
            if not eligible:break
            a=eligible[0]
            if a in done or not d[a]<=done or not m[a] or not s[a]:bad+=1;break
            done.add(a)
        reach=set()
        for _ in order:reach|={a for a in order if d[a]<=reach and m[a] and s[a]}
        return {"correct":not bad and done==reach,"illegal":bad,"completed":len(done)==n}
    rows=[]
    for which in ("restored","symbolic"):
        for seed in range(3000,3120):
            for mode in ("complete","blocked"):
                rows.append(dict(policy=which,seed=seed,mode=mode,**test(seed,mode,which)))
    summary={k:{"cases":len(rr),"correct":sum(x["correct"] for x in rr),"illegal":sum(x["illegal"] for x in rr)} for k in ("restored","symbolic") for rr in [[x for x in rows if x["policy"]==k]]}
    need(summary["restored"]=={"cases":240,"correct":240,"illegal":0},"HELDOUT_EXAM")
    report={"schema":"croft.r22.restore.v1","run":os.environ["GITHUB_RUN_ID"],"source_run":SOURCE_RUN,"receipt":h,"weight_sha256":PIN,"capture_job":v["capture_job"],"restore_job":os.environ["GITHUB_JOB"],"summary":summary,"mask_cases":16,"tamper_controls":2,"rows":rows,"teacher":False,"training":False,"nimb_reference_only":True}
    (out/"report.json").write_text(json.dumps(report,indent=2))
    print("CROFT_R22_RESULT",json.dumps({k:v for k,v in report.items() if k!="rows"}))
