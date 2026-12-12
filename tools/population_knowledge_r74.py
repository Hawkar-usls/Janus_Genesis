"""GENESIS typed compiler for the R7.4 bounded historical JSON research pool.
The fields are real source data, not executable commands or verified claims.
"""
import hashlib,json,subprocess
from pathlib import Path
REGISTRY="f18f43137cea45d851808b44d4cfb94d82d45fd0"
# Whole top-level sections are disjoint before any neural ranking.
SOURCES={
"JANUS-STRUCTURAL-JSON-INTELLIGENCE-R12-2026-12-11.json":("4201ce09ffffb22b94fe482a81448bebaba1d975",["method","organs"],["limitations","future"]),
"JANUS-STRUCTURAL-PLASTICITY-RECOVERY-R12B-2026-12-11.json":("1fc05f56b0f45b22bcf8d0559b89cfa1adb5d1b6",["diagnosis","heritage"],["repair","limits"]),
"JANUS-THEORY-OF-BECOMING-STRUCTURAL-UNDERSTANDING-R311T-2026-12-12.json":("b12d285fa174d7359de93624d7604d0b1c5ceb77",["thesis_ru","heritage","formalization"],["implementation","next"]),
"JANUS-THEORY-OF-BECOMING-CONTEXTUAL-INTELLIGENCE-R311V-2026-12-12.json":("c3a74871cc7834976a0a7b5e6716918c6ea9e9bb",["thesis_ru","formalization","implementation"],["verified_r311u","next"]),
"JANUS-THEORY-OF-BECOMING-CAUSAL-ATTENTION-R311W-2026-12-12.json":("ea8345b6159dcf2ee0e1f4beedd765dd905bffd3",["thesis_ru","algorithm","formulas"],["limits","next"]),
"JANUS-THEORY-OF-BECOMING-ADAPTIVE-CONTEXT-BUDGET-R311U-2026-12-12.json":("ed054d1bba0346309fb00357bad7e07f58154772",["interpretation","algorithm","formalization"],["limitations","next"])}
def need(x,msg):
    if not x:raise ValueError(msg)
def canonical(obj):return json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)
def compile_pool(root):
    root=Path(root)
    need(subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True,timeout=10).strip()==REGISTRY,"R74_REGISTRY_COMMIT")
    out=[]
    for name,(blob,train,held) in SOURCES.items():
        path=root/"data"/name
        need(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=65536,"R74_FILE")
        raw=path.read_bytes()
        need(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==blob,"R74_BLOB")
        obj=json.loads(raw);need(not set(train)&set(held) and all(k in obj for k in train+held),"R74_FIELDS")
        texts=[canonical({k:obj[k] for k in fields}) for fields in (train,held)]
        need(all(len(t.encode())>=256 for t in texts),"R74_MIN_BYTES")
        out.append({"path":"data/"+name,"blob":blob,"source_sha256":hashlib.sha256(raw).hexdigest(),"train_fields":train,"held_fields":held,"train":texts[0],"held":texts[1]})
    return out
