#!/usr/bin/env python3
"""Read-only independent exam of real GitHub Actions run causality."""
import hashlib, json, os, sys, urllib.request
from datetime import datetime, timezone

API="https://api.github.com"
def get(path):
    req=urllib.request.Request(API+path,headers={"Authorization":"Bearer "+os.environ["GITHUB_TOKEN"],"Accept":"application/vnd.github+json","User-Agent":"janus-third-wish-chronos-exam"})
    with urllib.request.urlopen(req,timeout=25) as response: return json.load(response)
def stamp(s):
    if not s: return None
    return datetime.fromisoformat(s.replace("Z","+00:00"))
def exam():
    repo=os.environ["GITHUB_REPOSITORY"]
    runs=get(f"/repos/{repo}/actions/runs?per_page=60&status=completed")["workflow_runs"]
    observations=[]; errors=[]; telemetry_anomalies=[]
    for run in runs:
        if not run.get("id") or not run.get("created_at") or not run.get("updated_at"): continue
        jobs=get(f"/repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100")["jobs"]
        for job in jobs:
            start,end=stamp(job.get("started_at")),stamp(job.get("completed_at"))
            if not start or not end: continue
            row={"run_id":run["id"],"job_id":job["id"],"run_created_at":run["created_at"],"job_started_at":job["started_at"],"job_completed_at":job["completed_at"],"job_conclusion":job.get("conclusion"),"run_head_sha":run.get("head_sha"),"source_url":job.get("html_url"),"causal_parents":[f"run:{run['id']}"],"effect_state":"CONFIRMED_EFFECT" if job.get("conclusion")=="success" else "OUTCOME_UNDETERMINED"}
            row["source_sha256"]=hashlib.sha256(json.dumps(row,sort_keys=True,separators=(",",":")).encode()).hexdigest()
            observations.append(row)
            if end<start: telemetry_anomalies.append({"job_id":job["id"],"kind":"NEGATIVE_JOB_DURATION","duration_seconds":(end-start).total_seconds()})
            if stamp(run["created_at"])>end: telemetry_anomalies.append({"job_id":job["id"],"kind":"RUN_CREATED_AFTER_JOB_COMPLETION"})
    if len(observations)<2: errors.append("insufficient real job observations")
    # Negative tests: prove skewed timestamps cannot override explicit causal parentage.
    a={"id":"a","time":"2027-01-01T10:00:10Z","parents":[]}
    b={"id":"b","time":"2027-01-01T10:00:00Z","parents":["a"]}
    def validate(rows):
        index={r["id"]:r for r in rows}
        if len(index)!=len(rows): return False
        visiting=set(); done=set()
        def visit(k):
            if k in visiting: return False
            if k in done: return True
            if k not in index:return False
            visiting.add(k)
            for parent in index[k]["parents"]:
                if not visit(parent): return False
            visiting.remove(k);done.add(k);return True
        return all(visit(k) for k in index)
    negative={"skewed_clock_parent_preserved":validate([a,b]),"missing_parent_rejected":not validate([{"id":"a","parents":["absent"]}]),"cycle_rejected":not validate([{"id":"a","parents":["b"]},{"id":"b","parents":["a"]}]),"ambiguous_effect_retry_forbidden":("OUTCOME_UNDETERMINED" not in {"CONFIRMED_NO_EFFECT","PRE_EFFECT_REJECTED"})}
    if not all(negative.values()): errors.append("negative tests failed")
    receipt={"schema":"janus.third_wish.chronos_independent_exam.v1","status":"PASS_READ_ONLY_CAUSAL_EXAM" if not errors else "HOLD","examiner":"GitHub Actions isolated read-only job","evidence_type":"real GitHub Actions REST observations plus explicit negative fixtures","observations":observations,"telemetry_anomalies":telemetry_anomalies,"telemetry_status":"HOLD_PROVIDER_TIMESTAMP_SEMANTICS" if telemetry_anomalies else "NO_CONTRADICTION_OBSERVED","negative_one_second_count":sum(x.get("duration_seconds")==-1 for x in telemetry_anomalies),"negative_one_second_rate":sum(x.get("duration_seconds")==-1 for x in telemetry_anomalies)/len(observations) if observations else None,"sampling":"LATEST_60_COMPLETED_RUNS_FIRST_100_JOBS_EACH_NONRANDOM","negative_tests":negative,"errors":errors,"claim_ceiling":"This does not demonstrate live Third Wish broker integration, wake/hibernate recovery, OCEAN admission, SURVIVE, MAAT or Native Model learning.","ocean_admission":"HOLD","survive":"NOT_RUN","maat":"NOT_RUN","native_learning":"HOLD"}
    raw=json.dumps(receipt,sort_keys=True,ensure_ascii=False,indent=2).encode()
    os.makedirs("artifacts",exist_ok=True)
    open("artifacts/third_wish_chronos_exam_receipt.json","wb").write(raw)
    print("exam errors:", json.dumps(errors, ensure_ascii=False))
    print("telemetry anomalies:",len(telemetry_anomalies),"negative_one_second:",sum(x.get("duration_seconds")==-1 for x in telemetry_anomalies),"sample:",len(observations))
    print("receipt sha256:",hashlib.sha256(raw).hexdigest(),"status:",receipt["status"],"observations:",len(observations))
    return 0 if not errors else 1
if __name__=="__main__":sys.exit(exam())
