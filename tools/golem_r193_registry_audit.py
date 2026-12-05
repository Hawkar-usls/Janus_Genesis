"""Read-only full JSON inventory with content-wide exam candidate discovery.
Heuristic evidence flags do not certify results or authorize reuse."""
import collections,hashlib,json,re,subprocess,sys
from pathlib import Path
MAIN="59baf8085618a0f51f900701aa4993452eeabdc3"
RESEARCH="6e0e503cf5b7fb05ef63f325c539550d164942ab"
FOCUS={
"data/JANUS-AUTODIDACT-HERITAGE-REUSE-INDEX-20261204.json":"c9bbf04c6a6d54987b41706c0b3f6e29bc17e1bd",
"data/JANUS-AUTODIDACT-R47-SEMANTIC-PLASTICITY-IMMUNITY-20261204.json":"2ffe5046fe8544f27edb214236a9bea3a180f1c5",
"data/JANUS-OMNI-R52J-NIMB-DUAL-CORTEX-RESULT-2026-12-04.json":"c9fdfb002b2fcfa3562b51100c228503a0554c4f",
"data/JANUS-OMNI-R52J-NIMB-SEMANTIC-POSITION-IMMUNITY-RESULT-2026-12-04.json":"463ecdd0eaf53195bcb0d9659467ff97bc0ff483",
"data/RENAISSANCE_R6_FUNCTIONAL_ADMISSION_005.json":"aa173020983aa5a9b4104543a1cd4f4feafa977c"}
RPATH="data/JANUS-COGNITIVE-SYMBIOSIS-R1.json"
RBLOB="bcbef7d3f36ad71903743088574ff65da1fedecf"
PAT=re.compile('exam|benchmark|evaluation|holdout|counterfactual|snap!|экзамен'.encode('utf-8'),re.I)
RUN=re.compile(rb'"(?:run|run_id|job|job_id|workflow_run_id)"\s*:\s*"?[0-9]{7,}')
MEAS=re.compile(rb'"(?:correct|passed|accuracy|score|metrics|actual_report|actual_custody|actual_result|results|receipt_sha256)"\s*:')
NEG=re.compile(rb'\b(?:HOLD|REJECTED|FAILURE|FAILED|NEGATIVE)\b',re.I)
def blob(raw):return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
def pin(root,commit):
    assert subprocess.check_output(["git","-C",str(root),"rev-parse","HEAD"],text=True).strip()==commit
def save(path,d):path.write_text(json.dumps(d,ensure_ascii=False,indent=2))
def main(root,research,out):
    root=Path(root);research=Path(research);out=Path(out);out.mkdir(parents=True,exist_ok=True);pin(root,MAIN);pin(research,RESEARCH)
    entries=[];counts=collections.Counter();domains=collections.Counter();unique={}
    tree=subprocess.check_output(["git","-C",str(root),"ls-tree","-r","-z","HEAD"])
    for entry in tree.split(b"\0"):
        if not entry:continue
        head,path=entry.split(b"\t",1);mode,typ,sha=head.decode().split();path=path.decode()
        if typ!="blob" or not path.lower().endswith(".json"):continue
        counts["json_paths"]+=1
        try:
            raw=(root/path).read_bytes();assert blob(raw)==sha
        except Exception as e:
            counts["unreadable_or_hash_mismatch"]+=1;entries.append({"path":path,"blob":sha,"state":"UNREADABLE_OR_HASH_MISMATCH","error":type(e).__name__});continue
        counts["byte_verified"]+=1;counts["bytes_read"]+=len(raw)
        if sha not in unique:
            flags={"content_exam_marker":bool(PAT.search(raw)),"run_marker":bool(RUN.search(raw)),"measurement_marker":bool(MEAS.search(raw)),"negative_marker":bool(NEG.search(raw))}
            try:
                doc=json.loads(raw);flags["valid_json"]=True
                if isinstance(doc,dict):flags["top_level_keys"]=sorted(doc)[:30]
            except (ValueError,UnicodeError,RecursionError):flags["valid_json"]=False
            unique[sha]=flags
        flags=unique[sha];name=bool(re.search(r'exam|snap|benchmark|evaluation|learning|admission|result|receipt|report|evidence',path,re.I))
        candidate=name or flags["content_exam_marker"]
        state="CANDIDATE_REVIEW" if candidate else "NO_EXAM_MARKER"
        if not flags["valid_json"]:state="INVALID_JSON"
        counts[state]+=1
        if candidate:
            domains[path.split("/")[0]]+=1
            counts["exam_candidate_paths"]+=1
            if flags["run_marker"] and flags["measurement_marker"]:counts["candidate_run_and_measurement_markers"]+=1
            if flags["negative_marker"]:counts["candidate_negative_marker"]+=1
        entries.append({"path":path,"blob":sha,"bytes":len(raw),"state":state,"filename_marker":name,**flags})
    counts["unique_json_blobs"]=len(unique)
    assert counts["json_paths"]>=9000
    focus={}
    for path,sha in FOCUS.items():
        raw=(root/path).read_bytes();assert blob(raw)==sha;focus[path]=json.loads(raw)
    raw=(research/RPATH).read_bytes();assert blob(raw)==RBLOB;current=json.loads(raw)
    h=focus[next(k for k in FOCUS if "HERITAGE" in k)]
    p=focus[next(k for k in FOCUS if "POSITION" in k)]["review"]
    dual=focus[next(k for k in FOCUS if "DUAL-CORTEX" in k)]["actual_report"]
    r47=focus[next(k for k in FOCUS if "R47" in k)]["actual_custody"]["report"]
    ren=focus[next(k for k in FOCUS if "RENAISSANCE" in k)]
    lessons={"heritage_prior_entries":len(h["entries"]),"position_pair_robust":p["pair_robust"],"position_free_both":p["free_both_exact"],"dual_cognitive_exact":dual["cognitive_exact"],"dual_language":dual["dual_complete"],"typed_baseline_correct":r47["deterministic_baseline_correct"],"typed_baseline_total":r47["external_rows"],"format_specialists":sum(x["decision"]=="FORMAT_SPECIALIST_ONLY" for x in r47["preserved"]),"nimb_library_tests":ren["nimb"]["total"],"rubicon_level":ren["rubicon"]["level"],"r192_status":current["golem_r192"]["status"]}
    controls=["separate cognitive and language exact scores","no multiple-choice position labels","retain specialists instead of promotion","exact deterministic oracle baseline separately reported","negative controls and missing/conflicting evidence HOLD","immutable parent and NIMB receipts","resource-gated execution only"]
    result={"schema":"golem.r193.registry_audit.v1","main_commit":MAIN,"research_commit":RESEARCH,"research_blob":RBLOB,"counts":dict(counts),"candidate_roots":dict(domains),"focus":FOCUS,"lessons":lessons,"controls":controls,"scope":"All tracked JSON paths in pinned main tree read and hash-checked; heuristic content markers and parse, not semantic adjudication or re-execution of each exam. One pinned research branch aggregate additionally read; other historical branches and external artifacts not exhaustively scanned. Candidate marker counts overlap; no PASS inference from markers."}
    save(out/"registry_inventory.json",entries);save(out/"registry_audit.json",result)
    print("R193_AUDIT "+json.dumps(result,sort_keys=True),flush=True)
    assert counts["unreadable_or_hash_mismatch"]==0
if __name__=="__main__":main(*sys.argv[1:])
