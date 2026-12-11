"""Recovered R2.3b data-only tensor codec, adapted to actual native inference.
Source: c3ef843fae7b54b5ca900d806b8cbcb60aa10e72, genome.py.
Only trusted preflighted checkpoint import uses the existing weights-only loader.
No optimizer resume or cross-hardware exactness is claimed.
"""
import hashlib,json,math,sys
from pathlib import Path
import torch
DTYPES={"float32":torch.float32,"float64":torch.float64,"int64":torch.int64,"int32":torch.int32,"uint8":torch.uint8,"bool":torch.bool}
LIMIT=10_000_000
NODE_LIMIT=20000
def digest(b):return hashlib.sha256(b).hexdigest()
def read(p):
    if not p.is_file() or p.is_symlink() or p.stat().st_size>LIMIT:raise ValueError("FILE_BOUND")
    return p.read_bytes()
def save(p,b):
    p.parent.mkdir(parents=True,exist_ok=True)
    if p.exists():
        if read(p)!=b:raise ValueError("IMMUTABLE_CONFLICT")
    else:
        with p.open("xb") as f:f.write(b)
def pack(obj):
    if sys.byteorder!="little":raise ValueError("ENDIAN_UNSUPPORTED")
    raw=bytearray();nodes=0
    def encode(x,depth=0):
        nonlocal nodes
        nodes+=1
        if nodes>NODE_LIMIT or depth>32:raise ValueError("TREE_BOUND")
        if isinstance(x,torch.Tensor):
            if x.layout!=torch.strided or x.device.type!="cpu":raise ValueError("TENSOR_LAYOUT")
            name=str(x.dtype).removeprefix("torch.")
            if name not in DTYPES or x.ndim>8 or x.numel()>LIMIT:raise ValueError("TENSOR_TYPE")
            if x.is_floating_point() and not torch.isfinite(x).all():raise ValueError("NONFINITE")
            y=x.detach().contiguous().reshape(-1).view(torch.uint8)
            b=bytes(y.tolist())
            if len(raw)+len(b)>LIMIT:raise ValueError("BYTE_BOUND")
            item={"t":"tensor","dtype":name,"shape":list(x.shape),"offset":len(raw),"length":len(b),"sha256":digest(b)}
            raw.extend(b);return item
        if type(x) is dict or isinstance(x,dict):
            if any(type(k) not in (str,int) for k in x):raise ValueError("KEY_TYPE")
            return {"t":"dict","v":[[encode(k,depth+1),encode(v,depth+1)] for k,v in x.items()]}
        if type(x) in (tuple,list):return {"t":"tuple" if type(x) is tuple else "list","v":[encode(v,depth+1) for v in x]}
        if x is None or type(x) in (bool,int,str):
            if isinstance(x,str) and len(x)>16384:raise ValueError("STRING_BOUND")
            if type(x) is int and abs(x)>2**64:raise ValueError("INT_BOUND")
            return {"t":"scalar","v":x}
        if type(x) is float and math.isfinite(x):return {"t":"float","hex":x.hex()}
        raise ValueError("UNSUPPORTED_OBJECT")
    tree=encode(obj)
    return tree,bytes(raw)
def unpack(tree,raw):
    if sys.byteorder!="little" or len(raw)>LIMIT:raise ValueError("BYTE_BOUND")
    cursor=0;nodes=0
    def decode(x,depth=0):
        nonlocal cursor,nodes
        nodes+=1
        if nodes>NODE_LIMIT or depth>32 or type(x) is not dict:raise ValueError("TREE_BOUND")
        t=x.get("t")
        if t=="tensor":
            if set(x)!={"t","dtype","shape","offset","length","sha256"}:raise ValueError("TENSOR_SCHEMA")
            dtype=DTYPES.get(x["dtype"]);shape=x["shape"]
            if dtype is None or type(shape) is not list or len(shape)>8 or any(type(n) is not int or not 0<=n<=LIMIT for n in shape):raise ValueError("SHAPE")
            count=math.prod(shape)
            n=count*torch.empty((),dtype=dtype).element_size()
            if type(x["offset"]) is not int or type(x["length"]) is not int or x["offset"]!=cursor or n!=x["length"] or n>LIMIT or cursor+n>len(raw):raise ValueError("OFFSET")
            b=raw[cursor:cursor+n];cursor+=n
            if digest(b)!=x["sha256"]:raise ValueError("TENSOR_HASH")
            y=torch.frombuffer(bytearray(b),dtype=dtype).clone().reshape(shape) if n else torch.empty(shape,dtype=dtype)
            if y.is_floating_point() and not torch.isfinite(y).all():raise ValueError("NONFINITE")
            return y
        if t=="scalar" and set(x)=={"t","v"}:
            v=x["v"]
            if v is not None and type(v) not in (str,bool,int):raise ValueError("SCALAR")
            if type(v) is str and len(v)>16384 or type(v) is int and abs(v)>2**64:raise ValueError("SCALAR_BOUND")
            return v
        if t=="float" and set(x)=={"t","hex"}:
            v=float.fromhex(x["hex"])
            if not math.isfinite(v):raise ValueError("FLOAT")
            return v
        if t in ("list","tuple","dict") and set(x)=={"t","v"} and type(x["v"]) is list:
            if t=="dict":
                result={}
                for pair in x["v"]:
                    if type(pair) is not list or len(pair)!=2:raise ValueError("PAIR")
                    k=decode(pair[0],depth+1)
                    if type(k) not in (str,int) or k in result:raise ValueError("DUPLICATE_KEY")
                    result[k]=decode(pair[1],depth+1)
                return result
            values=[decode(v,depth+1) for v in x["v"]]
            return tuple(values) if t=="tuple" else values
        raise ValueError("NODE_SCHEMA")
    obj=decode(tree)
    if cursor!=len(raw):raise ValueError("TRAILING_BYTES")
    return obj

from janus_model.model import JanusTinyTransformer,JanusModelConfig,ByteTokenizer
from janus_model.checkpoint_admission import checked_config
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def seal(x):return {**x,"sha256":digest(canonical(x))}
def verify(x):return x.get("sha256")==digest(canonical({k:v for k,v in x.items() if k!="sha256"}))
def export_native(model,checkpoint_sha):
    if not isinstance(checkpoint_sha,str) or len(checkpoint_sha)!=64 or any(c not in "0123456789abcdef" for c in checkpoint_sha):raise ValueError("CHECKPOINT_ID")
    config=checked_config(model.config.to_dict())
    tree,raw=pack(dict(model.state_dict()))
    m=seal({"schema":"janus.native.portable.v1","checkpoint_sha256":checkpoint_sha,"config":config,"tree":tree,"payload_sha256":digest(raw),"payload_bytes":len(raw),"endian":"little","execution_authority":False})
    return m,raw
def restore_native(m,raw,expected_checkpoint,expected_manifest):
    if not verify(m) or m["sha256"]!=expected_manifest or m.get("schema")!="janus.native.portable.v1" or m.get("checkpoint_sha256")!=expected_checkpoint or m.get("execution_authority") is not False or m.get("endian")!="little" or len(raw)!=m.get("payload_bytes") or digest(raw)!=m.get("payload_sha256"):raise ValueError("MANIFEST_BINDING")
    config=checked_config(m["config"]);state=unpack(m["tree"],raw)
    if type(state) is not dict or any(type(k) is not str or not isinstance(v,torch.Tensor) for k,v in state.items()):raise ValueError("NATIVE_STATE")
    with torch.random.fork_rng(devices=[]):
        restored=JanusTinyTransformer(JanusModelConfig.from_dict(config))
    expected=restored.state_dict()
    if set(state)!=set(expected) or any(v.shape!=expected[k].shape or v.dtype!=expected[k].dtype for k,v in state.items()):raise ValueError("STATE_SCHEMA")
    if not torch.equal(state["token.weight"],state["lm_head.weight"]):raise ValueError("TIED_WEIGHTS")
    restored.load_state_dict(state,strict=True)
    restored.eval()
    return restored
@torch.no_grad()
def roundtrip(model,checkpoint_sha,out):
    model.eval();m,raw=export_native(model,checkpoint_sha)
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    save(out/"genome.json",canonical(m)+b"\n");save(out/"tensors.bin",raw)
    reread=json.loads(read(out/"genome.json"));restored=restore_native(reread,read(out/"tensors.bin"),checkpoint_sha,m["sha256"])
    orig=model.state_dict();new=restored.state_dict()
    exact=sum(torch.equal(v,new[k]) for k,v in orig.items())
    probes=["JANUS","Q:2>1?","Проверка памяти","C:M17|VERIFY|V1"]
    matches=[]
    for p in probes:
        x=torch.tensor([ByteTokenizer.encode(p,bos=True)])
        a,_=model(x);b,_=restored(x);matches.append(torch.equal(a,b))
    if exact!=len(orig) or not all(matches):raise ValueError("NATIVE_ROUNDTRIP_REGRESSION")
    receipt=seal({"schema":"janus.native.portable.receipt.v1","checkpoint_sha256":checkpoint_sha,"manifest_sha256":m["sha256"],"payload_sha256":m["payload_sha256"],"payload_bytes":len(raw),"exact_tensors":exact,"tensor_count":len(orig),"exact_logit_probes":sum(matches),"logit_probes":len(matches),"status":"PASS","restored_model_used_for_inference":False,"scope":"SAME_RUNTIME_WEIGHTS_ONLY"})
    save(out/"receipt.json",canonical(receipt)+b"\n")
    return restored,receipt
