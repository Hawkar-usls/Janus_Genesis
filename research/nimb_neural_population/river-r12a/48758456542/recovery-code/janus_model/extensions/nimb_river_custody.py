"""RIVER research custody on the existing NIMB population archive, no promotion."""
from __future__ import annotations
import argparse, hashlib, json, shutil
from pathlib import Path
import torch
from janus_model.extensions.native_continuity import filehash
from experiments.ocean_transformer import meta_next_train as ocean

RUN="48758456542"
CHECKPOINT="0b1eb655bc401f579c8dff8adab6fd29bff875c4489f4dc1ef4e2db2b2946e6e"
SNAPSHOT="ea8456af9bc69dd06ded0abe10222a26af58bfb23801b87ba5dc14ee875fa9b2"
TENSOR="0633b0caf3d315804c0616c6757cba0bf672141ef5c62030e6fb5f02f6a721dd"
PARENT="fb5208bddea9f22cc5a8e302ca537e07711b6f2fcdf8fb97af97cb1c7a612977"
REJECTED="f886ed81d097bc288c012dc857796ab6ba859eeec0ce453d0a5c31d40ad7c778"
BUDGET=128*1024*1024
MAX_FILE=4*1024*1024
NAMES=("weights.pt","snapshot.json","heredity.json")

def require(ok, reason):
    if not ok: raise ValueError(reason)

def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode()

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def only(root,name):
    files=list(root.rglob(name))
    require(len(files)==1,"ARTIFACT_LAYOUT")
    p=files[0]
    require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=MAX_FILE,"FILE_BOUND")
    return p

def verify(files):
    require(all(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=MAX_FILE for p in files.values()),"FILE_BOUND")
    require(filehash(files["weights.pt"])==CHECKPOINT and filehash(files["snapshot.json"])==SNAPSHOT,"SOURCE_BYTES")
    report=json.loads(files["heredity.json"].read_bytes())
    require(report["schema"]=="janus.river.heredity.r11.v1" and report["run_id"]==RUN and report["snapshot_sha256"]==SNAPSHOT and report["native_organ_admission"] is False and report["production_promotion"] is False,"REPORT_SCOPE")
    rows=report["generations"]
    require(len(rows)==2 and report["accepted_local_generations"]==1,"GENERATION_COUNT")
    for row,expected in zip(rows,(PARENT,REJECTED)):
        require(row["receipt_sha256"]==expected and digest({k:v for k,v in row.items() if k!="receipt_sha256"})==expected,"RECEIPT_HASH")
    require(rows[0]["checkpoint_sha256"]==CHECKPOINT and rows[0]["candidate_tensor_sha256"]==TENSOR and rows[0]["accepted_for_local_research_only"] is True and rows[1]["parent_receipt_sha256"]==PARENT and rows[1]["accepted_for_local_research_only"] is False,"GENERATION_GATE")
    snapshot=json.loads(files["snapshot.json"].read_bytes())
    ck=torch.load(files["weights.pt"],map_location="cpu",weights_only=True)
    require(ck["source_sha256"]==SNAPSHOT and ck["cfg"]==ocean.CFG.to_dict() and ck["generation"]==1 and ck["production_promotion"] is False,"CHECKPOINT_SCOPE")
    require(ocean.tensor_digest(ck["state"])==TENSOR,"TENSOR_HASH")
    require(all(bool(torch.isfinite(v).all()) for v in ck["state"].values()),"NONFINITE")
    model=ocean.make_model();model.load_state_dict(ck["state"],strict=True)
    seq,tr,val,test=ocean.split(snapshot)
    score=ocean.metrics(ocean.model_logits(model,seq,val),seq,val,len(snapshot["labels"]),1.)
    require(score==rows[0]["validation"]["candidate"],"RESTORED_VALIDATION_MISMATCH")
    return {"schema":"janus.nimb.river.research_custody.v1","source_run":RUN,"source_artifacts":[16507748706,16508250377],"source_head":snapshot["source_head"],"snapshot_sha256":SNAPSHOT,"tensor_sha256":TENSOR,"generation_receipt":PARENT,"rejected_receipt":REJECTED,"files":{k:{"sha256":filehash(v),"bytes":v.stat().st_size} for k,v in sorted(files.items())},"label_map_sha256":digest(snapshot["labels"]),"split_sha256":digest([tr,val,test]),"restored_validation":score,"status":"RESEARCH_CUSTODY_ONLY","native_admission":False,"production_promotion":False,"optimizer_rng_resume":False,"gs_delta":0}

def stage(download,root):
    files={"weights.pt":only(download,"river-r11-g1.pt"),"snapshot.json":only(download,"janus_meta_additions_snapshot.json"),"heredity.json":only(download,"river-r11-heredity.json")}
    manifest=verify(files)
    dest=root/"river-r12a"/RUN
    manifest_bytes=canonical(manifest)+b"\n"
    if dest.exists():
        require((dest/"manifest.json").read_bytes()==manifest_bytes,"IMMUTABLE_MANIFEST")
        require(verify({n:dest/n for n in NAMES})==manifest,"IMMUTABLE_PAYLOAD")
        return manifest
    used=0
    for p in root.rglob("*"):
        require(not p.is_symlink(),"SYMLINK")
        if p.is_file():used+=p.stat().st_size
    require(used+sum(v.stat().st_size for v in files.values())+len(manifest_bytes)<=BUDGET,"HOLD_BYTE_BUDGET")
    dest.mkdir(parents=True)
    for n,p in files.items():shutil.copyfile(p,dest/n)
    require(verify({n:dest/n for n in NAMES})==manifest,"COPY_VERIFICATION")
    (dest/"manifest.json").write_bytes(manifest_bytes)
    return manifest

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--download",type=Path)
    p.add_argument("--root",type=Path,required=True)
    p.add_argument("--verify-only",action="store_true")
    a=p.parse_args()
    if a.verify_only:
        dest=a.root/"river-r12a"/RUN
        m=verify({n:dest/n for n in NAMES})
        require((dest/"manifest.json").read_bytes()==canonical(m)+b"\n","MANIFEST_READBACK")
    else:
        require(a.download is not None,"DOWNLOAD_REQUIRED")
        m=stage(a.download,a.root)
    print("NIMB_RIVER_CUSTODY="+canonical(m).decode(),flush=True)

if __name__=="__main__":main()
