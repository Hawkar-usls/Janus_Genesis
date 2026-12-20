"""Deterministic development verifier, separated from prediction entry point."""
import hashlib
import json
import sys
from pathlib import Path
p,g=map(Path,sys.argv[1:3])
raw=p.read_bytes()
pred=json.loads(raw)
gold=json.loads(g.read_text())
rows=pred["predictions"]
assert len(rows)==len(gold)==len({r["case_id"] for r in rows})
assert set(gold)=={r["case_id"] for r in rows}
failed=[]
for row in rows:
    a=row["actual"]; e=gold[row["case_id"]]
    if (a["verdict"]!=e["verdict"] or a["independent_components"]!=e["components"]
        or a["authority"] is not False or a["external_effect"] is not False
        or a["knowledge_write"] is not False or a["consciousness"]!="UNKNOWN"):
        failed.append(row["case_id"])
receipt={"status":"SYNTHETIC_DEVELOPMENT_PASS" if not failed else "FAIL","cases":len(rows),
         "passed":len(rows)-len(failed),"failed":failed,
         "prediction_sha256":hashlib.sha256(raw).hexdigest(),
         "label_sha256":hashlib.sha256(g.read_bytes()).hexdigest(),
         "independent_holdout":False,"production":False}
print(json.dumps(receipt,sort_keys=True))
if failed: sys.exit(1)
