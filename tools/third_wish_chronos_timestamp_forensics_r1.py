#!/usr/bin/env python3
"""Forensic read-only preservation of three GitHub Actions timestamp anomalies."""
import hashlib
import json
import os
import urllib.request
from datetime import datetime

IDS=(164757466873,164754760617,164754189079)
def get(path):
    req=urllib.request.Request("https://api.github.com"+path,headers={"Authorization":"Bearer "+os.environ["GITHUB_TOKEN"],"Accept":"application/vnd.github+json","User-Agent":"janus-chronos-forensics"})
    with urllib.request.urlopen(req,timeout=25) as response:
        return json.load(response)
def parse(value):
    return datetime.fromisoformat(value.replace("Z","+00:00")) if value else None
def digest(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()).hexdigest()
def main():
    repo=os.environ["GITHUB_REPOSITORY"]
    records=[]
    for job_id in IDS:
        path=f"/repos/{repo}/actions/jobs/{job_id}"
        job=get(path)
        if job.get("id")!=job_id:
            raise RuntimeError("JOB_ID_PROVENANCE_MISMATCH")
        start,end=parse(job.get("started_at")),parse(job.get("completed_at"))
        steps=[{"number":s.get("number"),"name":s.get("name"),"started_at":s.get("started_at"),"completed_at":s.get("completed_at"),"conclusion":s.get("conclusion")} for s in job.get("steps",[])]
        row={"job_id":job_id,"run_id":job.get("run_id"),"run_attempt":job.get("run_attempt"),"api_path":path,"html_url":job.get("html_url"),"started_at":job.get("started_at"),"completed_at":job.get("completed_at"),"steps":steps,"negative_duration_seconds":(end-start).total_seconds() if start and end else None,"classification":"UNRESOLVED_PROVIDER_TIMESTAMP_CONTRADICTION" if start and end and end<start else "RECHECK_NO_NEGATIVE_DURATION","automatic_effect_retry_authorized":False}
        # Compare provider's second-resolution job fields with individual step fields.
        step_deltas=[]
        for s in steps:
            ss,se=parse(s.get("started_at")),parse(s.get("completed_at"))
            step_deltas.append({"step_number":s.get("number"),"duration_seconds":(se-ss).total_seconds() if ss and se else None,"starts_before_job":ss<start if ss and start else None,"ends_after_job":se>end if se and end else None})
        row["step_time_checks"]=step_deltas
        row["timestamp_precision"]="ISO8601_SECONDS" if all((not v or "." not in v) for v in (job.get("started_at"),job.get("completed_at"))) else "SUBSECOND_PRESENT"
        row["rounding_hypothesis"]="POSSIBLE_NOT_PROVEN; one-second inversion cannot establish clock skew vs lifecycle timestamp semantics"
        row["step_sequence_inconsistencies"]=[x for x in step_deltas if x["duration_seconds"] is not None and x["duration_seconds"]<0]
        row["source_sha256"]=digest(row)
        records.append(row)
    # Bounded descriptive baseline: first 20 recent completed workflow runs,
    # latest-attempt jobs only, excluding the three preselected anomaly IDs.
    runs=get(f"/repos/{repo}/actions/runs?per_page=30").get("workflow_runs",[])
    cohort=[]
    for run in runs[:20]:
        if run.get("status")!="completed":
            continue
        result=get(f"/repos/{repo}/actions/runs/{run['id']}/jobs?per_page=100&filter=latest")
        for job in result.get("jobs",[]):
            if job.get("id") in IDS:
                continue
            start,end=parse(job.get("started_at")),parse(job.get("completed_at"))
            if start is None or end is None:
                continue
            cohort.append({"job_id":job["id"],"run_id":run["id"],"duration_seconds":(end-start).total_seconds(),"conclusion":job.get("conclusion")})
    neg=sum(x["duration_seconds"]<0 for x in cohort)
    neg_one=sum(x["duration_seconds"]==-1 for x in cohort)
    baseline={"selection":"FIRST_20_RECENT_COMPLETED_RUNS_LATEST_ATTEMPT_FIRST_100_JOBS_EACH","sample_size":len(cohort),"negative_count":neg,"negative_one_second_count":neg_one,"negative_one_second_rate":neg_one/len(cohort) if cohort else None,"selection_bias":"RECENT_NONRANDOM_SINGLE_REPOSITORY; NOT_PROVIDER_WIDE","jobs":cohort}
    receipt={"baseline":baseline,"schema":"janus.third_wish.chronos_timestamp_forensics.v1","status":"HOLD_PROVIDER_SEMANTICS_UNVERIFIED","provider":"GitHub Actions REST jobs endpoint","observations":records,"interpretation":"Job timestamps are provider-reported telemetry. Negative duration does not prove reversed physical causality. No chronology correction or data deletion permitted.","ocean_admission":"HOLD","survive":"NOT_RUN","maat":"NOT_RUN"}
    os.makedirs("artifacts",exist_ok=True)
    raw=json.dumps(receipt,sort_keys=True,ensure_ascii=False,indent=2).encode()
    open("artifacts/third_wish_chronos_timestamp_forensics.json","wb").write(raw)
    print("forensics_sha256",hashlib.sha256(raw).hexdigest())
    print("baseline_sample",len(cohort),"negative",neg,"negative_one_second",neg_one,"rate",baseline["negative_one_second_rate"])
    for r in records: print("job",r["job_id"],"duration_seconds",r["negative_duration_seconds"],"classification",r["classification"],"steps",len(r["steps"]),"step_inversions",len(r["step_sequence_inconsistencies"]),"precision",r["timestamp_precision"])
if __name__=="__main__":main()
