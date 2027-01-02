"""R1.7 missing-link: bounded information acquisition on R1.6B source constraints.
Native Akinator CNF operations + witness checks; new ranking adapter, not full organ integration.
All responses in the exam are simulated, not newly discovered ancient evidence.
"""
import hashlib,importlib.util,itertools,json,math,os,random,sys
from fractions import Fraction
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.genesis_git_habitat import GitHabitat
src=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir(parents=True,exist_ok=True)
spec=importlib.util.spec_from_file_location("native_akinator",src)
ak=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=ak
spec.loader.exec_module(ak)
packet=ROOT/"research/croft/r16b_source_lanes.json"
doc=json.loads(packet.read_text())
def before(p,a,b):return p.index(a)<p.index(b)
def orders(n,e):
    return tuple(p for p in itertools.permutations(range(n)) if all(before(p,*x) for x in e))
def split(h,q):
    return tuple(p for p in h if before(p,*q)),tuple(p for p in h if not before(p,*q))
def rank(h,qs):
    rows=[]
    for q in qs:
        a,b=split(h,q)
        if a and b:rows.append((Fraction(len(a)**2+len(b)**2,len(h)),max(len(a),len(b)),q,a,b))
    return sorted(rows,key=lambda x:x[:3])
def formula(n,edges):
    pairs=list(itertools.combinations(range(n),2))
    v={p:i+1 for i,p in enumerate(pairs)}
    def lit(a,b):return v[a,b] if a<b else -v[b,a]
    c=[]
    for a,b,d in itertools.combinations(range(n),3):
        c.extend([[-lit(a,b),-lit(b,d),lit(a,d)],[lit(a,b),lit(b,d),-lit(a,d)]])
    c.extend([[lit(a,b)] for a,b in edges])
    return ak.canon_cnf(c),v
def native_check(n,e,q,a,b):
    cnf,v=formula(n,e)
    for bit,group in ((1,a),(0,b)):
        p=group[0]
        witness={i:int(before(p,*pair)) for pair,i in v.items()}
        assert ak.verify_total_assignment(cnf,witness)
        reduced=ak.restrict(cnf,v[q],bit)
        _,_,ok,_=ak.unit_propagate(reduced)
        assert ok and ak.verify_total_assignment(reduced,witness)
    return True
def walk(h,qs,truth,policy,e,n):
    steps=[]
    while len(h)>1:
        ranked=rank(h,qs)
        assert ranked
        pick=ranked[0] if policy=="gain" else min(ranked,key=lambda x:x[2])
        _,worst,q,a,b=pick
        # Native certificate on both sides of every chosen question.
        native_check(n,e,q,a,b)
        bit=before(truth,*q)
        nxt=a if bit else b
        assert truth in nxt and len(nxt)<len(h)
        steps.append(dict(question=q,simulated_answer=bit,before=len(h),after=len(nxt),yes=len(a),no=len(b)))
        e=e+([q] if bit else [q[::-1]])
        h=nxt
    assert h==(truth,)
    return steps
home=GitHabitat(out/"habitat")
home.initialize(resident_id="CROFT-R17")
home.wake(reason="ISOLATED_RESEARCH",source="GITHUB_ACTIONS")
rows=[]
holds=[]
for lane in doc["lanes"]:
    n=len(lane["nodes"]);full=[tuple(x) for x in lane["edges"]]
    if not full:
        holds.append(dict(lane=lane["id"],status="OPEN_CONTEXT_ONLY",reason="No historical chronological truth supplied"))
        continue
    truth_orders=orders(n,full)
    assert len(truth_orders)==1
    truth=truth_orders[0]
    qs=list(itertools.combinations(range(n),2))
    for mask in range(1,1<<len(full)):
        e=[edge for i,edge in enumerate(full) if not mask>>i&1]
        h=orders(n,e)
        if len(h)<2:continue
        ranked=rank(h,qs)
        best=ranked[0]
        _,_,q,a,b=best
        native_check(n,e,q,a,b)
        gain=math.log2(len(h))-(len(a)*math.log2(len(a))+len(b)*math.log2(len(b)))/len(h)
        # Candidate is chosen before the sealed source answer is consulted.
        g=walk(h,qs,truth,"gain",e,n)
        base=walk(h,qs,truth,"lexical",e,n)
        rows.append(dict(lane=lane["id"],mask=mask,available_edges=e,candidates=len(h),
            question=q,question_text=[lane["nodes"][i] for i in q],yes=len(a),no=len(b),
            information_gain_bits=gain,greedy_steps=len(g),baseline_steps=len(base),
            greedy_trace=g,baseline_trace=base,source=lane["source"],url=lane["url"],
            answer_provenance="SIMULATED_FROM_R16B_ENCODED_SOURCE_ONLY"))
    home.pulse(source="CROFT-R17-"+lane["id"])
home.sleep(outcome="RESEARCH_COMPLETE")
journal=home.verify_journal()
summary=[]
for lane in doc["lanes"]:
    rr=[r for r in rows if r["lane"]==lane["id"]]
    if rr:
        summary.append(dict(lane=lane["id"],cases=len(rr),gain_questions=sum(r["greedy_steps"] for r in rr),
            baseline_questions=sum(r["baseline_steps"] for r in rr),first_question=rr[-1]["question_text"],
            first_split=[rr[-1]["yes"],rr[-1]["no"]],all_missing_candidates=rr[-1]["candidates"]))
aggregate=dict(cases=len(rows),gain_questions=sum(r["greedy_steps"] for r in rows),baseline_questions=sum(r["baseline_steps"] for r in rows),
    better=sum(r["greedy_steps"]<r["baseline_steps"] for r in rows),equal=sum(r["greedy_steps"]==r["baseline_steps"] for r in rows),
    worse=sum(r["greedy_steps"]>r["baseline_steps"] for r in rows),context_holds=len(holds))
report=dict(schema="janus.croft.r17.missing_link.v1",run_id=os.getenv("GITHUB_RUN_ID"),genesis_sha=os.getenv("GITHUB_SHA"),
    native_akinator_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),source_packet_sha256=hashlib.sha256(packet.read_bytes()).hexdigest(),
    summary=summary,aggregate=aggregate,rows=rows,holds=holds,habitat_journal=journal,
    limitations=["Uniform prior over formal order candidates only","Simulated answers from known manually encoded source, not external retrieval",
    "Native Akinator primitive verification only, ranking adapter newly authored","Lexical baseline is a weak deterministic comparator",
    "No BEETLE/GRAF/TACHYON/EGO/AIFC/AUTODIDACT production integration or neural training","No historical or supernatural claim"])
(out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
print("CROFT_R17_AGGREGATE",json.dumps(aggregate))
for r in summary:print("CROFT_R17_LANE",json.dumps(r))
for r in holds:print("CROFT_R17_HOLD",json.dumps(r))
