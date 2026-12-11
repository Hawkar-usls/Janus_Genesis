"""Native training continuity: typed tensor state, sealed atomic checkpoint.
Scope: one exact input lineage and compatible CPU runtime; no promotion authority.
"""
import base64,hashlib,json,math,os,platform,random,re,tempfile
from pathlib import Path
import torch
from janus_model.extensions import native_portable as p
SCHEMA="janus.native.training-continuity.v1"
MAX_FILE=16_000_000
MAX_STEPS=4096
def filehash(path):
    h=hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def configure():
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.backends.mkldnn.enabled=False
def fingerprint():
    lines=Path("/proc/cpuinfo").read_text().splitlines() if Path("/proc/cpuinfo").exists() else []
    cpu={}
    for line in lines:
        if ":" in line:
            k,v=(s.strip() for s in line.split(":",1))
            if k in ("vendor_id","model name","flags") and k not in cpu:cpu[k]=v
    return {"torch":str(torch.__version__),"python":platform.python_version(),"machine":platform.machine(),"cpu":cpu,"threads":torch.get_num_threads(),"interop_threads":torch.get_num_interop_threads(),"deterministic":torch.are_deterministic_algorithms_enabled(),"mkldnn":torch.backends.mkldnn.enabled}
def identity(args,parent,seed,config):
    if not 1<=args.steps<=MAX_STEPS or not 1<=args.batch_size<=64 or not math.isfinite(args.lr) or not 0<args.lr<=.01:raise ValueError("CONTINUITY_BUDGET")
    root=Path(__file__).resolve().parent.parent
    files=[root/"train_registry.py",root/"model.py",root/"eval_contract.py",root/"checkpoint_admission.py",root/"extensions/native_portable.py",Path(__file__)]
    return {"parent":parent,"train":filehash(args.train),"holdout":filehash(args.holdout),"corpus":filehash(args.corpus_manifest),"anchor":filehash(args.anchor),"steps":args.steps,"batch_size":args.batch_size,"lr":args.lr,"seed":seed,"config":config,"runtime":fingerprint(),"implementation":{f.name:filehash(f) for f in files}}
def batch_digest(x,y):
    return hashlib.sha256(bytes(x.contiguous().reshape(-1).view(torch.uint8).tolist())+bytes(y.contiguous().reshape(-1).view(torch.uint8).tolist())).hexdigest()
def atomic(path,data):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=path.parent,prefix=".continuity-")
    try:
        with os.fdopen(fd,"wb") as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(name,path)
        d=os.open(path.parent,os.O_RDONLY)
        try:os.fsync(d)
        finally:os.close(d)
    finally:
        if os.path.exists(name):os.unlink(name)
def save(root,ident,model,opt,g,trace):
    step=len(trace)
    if not 1<=step<=ident["steps"]:raise ValueError("STEP_BOUND")
    state={"model":dict(model.state_dict()),"optimizer":opt.state_dict(),"python_rng":random.getstate(),"torch_rng":torch.get_rng_state(),"batch_rng":g.get_state(),"trace":trace}
    tree,raw=p.pack(state)
    m=p.seal({"schema":SCHEMA,"identity":ident,"step":step,"tree":tree,"payload_sha256":p.digest(raw),"payload_bytes":len(raw),"promotion_authority":False})
    wrapper={"manifest":m,"payload":base64.b64encode(raw).decode("ascii")}
    b=p.canonical(wrapper)+b"\n"
    if len(b)>MAX_FILE:raise ValueError("CONTINUITY_FILE_BOUND")
    atomic(Path(root)/"latest.json",b)
    r=p.seal({"schema":"janus.native.training-continuity.receipt.v1","manifest_sha256":m["sha256"],"payload_sha256":m["payload_sha256"],"identity_sha256":p.digest(p.canonical(ident)),"step":step,"target":ident["steps"],"trace_sha256":p.digest(p.canonical(trace)),"promotion_authority":False})
    atomic(Path(root)/"latest-receipt.json",p.canonical(r)+b"\n")
    print("NATIVE_CONTINUITY_COMMIT="+p.canonical(r).decode(),flush=True)
    return r
def read(root,ident,expected):
    path=Path(root)/"latest.json"
    if path.is_symlink() or not path.is_file() or not 0<path.stat().st_size<=MAX_FILE:raise ValueError("CONTINUITY_FILE_BOUND")
    w=json.loads(path.read_bytes());m=w["manifest"]
    if set(w)!={"manifest","payload"} or not re.fullmatch("[a-f0-9]{64}",expected or "") or not p.verify(m) or m["sha256"]!=expected or m.get("schema")!=SCHEMA or m.get("identity")!=ident or m.get("promotion_authority") is not False:raise ValueError("CONTINUITY_IDENTITY")
    raw=base64.b64decode(w["payload"],validate=True)
    if len(raw)!=m["payload_bytes"] or p.digest(raw)!=m["payload_sha256"]:raise ValueError("CONTINUITY_PAYLOAD")
    s=p.unpack(m["tree"],raw)
    if set(s)!={"model","optimizer","python_rng","torch_rng","batch_rng","trace"} or not 1<=m["step"]<=ident["steps"]:raise ValueError("CONTINUITY_SCHEMA")
    trace=s["trace"]
    if type(trace) is not list or len(trace)!=m["step"]:raise ValueError("TRACE_COUNT")
    for i,r in enumerate(trace,1):
        if set(r)!={"step","batch_sha256","loss_hex"} or r["step"]!=i or not re.fullmatch("[a-f0-9]{64}",r["batch_sha256"]) or not math.isfinite(float.fromhex(r["loss_hex"])):raise ValueError("TRACE_SCHEMA")
    return s,m
def restore(root,ident,expected,model,opt,g):
    s,m=read(root,ident,expected)
    model_state=s["model"];current=model.state_dict()
    if type(model_state) is not dict or set(model_state)!=set(current) or any(not isinstance(v,torch.Tensor) or v.shape!=current[k].shape or v.dtype!=current[k].dtype for k,v in model_state.items()):raise ValueError("MODEL_STATE")
    if not torch.equal(model_state["token.weight"],model_state["lm_head.weight"]):raise ValueError("TIED_WEIGHTS")
    o=s["optimizer"];default=opt.state_dict()
    if type(o) is not dict or set(o)!={"state","param_groups"} or o["param_groups"]!=default["param_groups"]:raise ValueError("OPTIMIZER_GROUP")
    ids=default["param_groups"][0]["params"];params=list(model.parameters())
    # State IDs are positional; shape compatibility alone cannot prove binding.
    if len(opt.param_groups)!=1 or len(default["param_groups"])!=1:raise ValueError("OPTIMIZER_BINDING")
    bound=opt.param_groups[0]["params"]
    if len(bound)!=len(params) or any(a is not b for a,b in zip(bound,params)):raise ValueError("OPTIMIZER_BINDING")
    if set(o["state"])!=set(ids) or len(ids)!=len(params):raise ValueError("OPTIMIZER_IDS")
    for i,param in zip(ids,params):
        v=o["state"][i]
        if set(v)!={"step","exp_avg","exp_avg_sq"} or v["step"].numel()!=1 or v["step"].item()!=m["step"]:raise ValueError("OPTIMIZER_STEP")
        if any(v[k].shape!=param.shape or v[k].dtype!=param.dtype for k in ("exp_avg","exp_avg_sq")):raise ValueError("OPTIMIZER_TENSOR")
        if not bool((v["exp_avg_sq"]>=0).all().item()):raise ValueError("OPTIMIZER_SECOND_MOMENT")
    for key in ("torch_rng","batch_rng"):
        if s[key].dtype!=torch.uint8 or s[key].ndim!=1:raise ValueError("RNG_SCHEMA")
    # Validate RNG blobs before changing the candidate.
    torch.Generator().set_state(s["torch_rng"]);torch.Generator().set_state(s["batch_rng"]);random.Random().setstate(s["python_rng"])
    model.load_state_dict(model_state,strict=True);opt.load_state_dict(o)
    random.setstate(s["python_rng"]);torch.set_rng_state(s["torch_rng"]);g.set_state(s["batch_rng"])
    print("NATIVE_CONTINUITY_RESUME="+p.canonical({"step":m["step"],"manifest_sha256":expected,"remaining":ident["steps"]-m["step"]}).decode(),flush=True)
    return s["trace"]
