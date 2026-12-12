"""CROFT R1.8: blind policy portfolio and bounded native public-source intake.
No external AI calls or production mutation. Source selection is from a curated catalog.
"""
import hashlib,html,itertools,json,math,os,re,sys,unicodedata
from fractions import Fraction
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.genesis_git_habitat import GitHabitat
# Load native KEY without contaminating the GENESIS tools namespace.
dem=Path(sys.argv[1]).resolve()
lapis=Path(sys.argv[2]).resolve()
out=Path(sys.argv[3]).resolve();out.mkdir(parents=True,exist_ok=True)
import importlib
tools_pkg=importlib.import_module("tools")
tools_pkg.__path__.append(str(dem/"tools"))
from tools.key_resource_immunity import request_plan
from tools.beacon_external_receiver import check,seal
from tools.demiurge_beetle_director import clean_adhoc
sys.path.insert(0,str(lapis/"tools"))
import universal_beetle as beetle
packet=ROOT/"research/croft/r16b_source_lanes.json"
doc=json.loads(packet.read_text())
def before(p,q):return p.index(q[0])<p.index(q[1])
def compatible(p,edges):return all(before(p,q) for q in edges)
def exam(lane):
    n=len(lane["nodes"]);full=[tuple(e) for e in lane["edges"]]
    if not full:return []
    universe=tuple(itertools.permutations(range(n)))
    target=[i for i,p in enumerate(universe) if compatible(p,full)]
    assert len(target)==1
    qs=list(itertools.combinations(range(n),2))
    bits={q:sum(1<<i for i,p in enumerate(universe) if before(p,q)) for q in qs}
    @lru_cache(None)
    def plan(state,kind):
        count=state.bit_count()
        if count<=1:return (0,0,None)
        partitions=[(q,state&bits[q],state&~bits[q]) for q in qs if state&bits[q] and state&~bits[q]]
        if kind=="lexical":q,a,b=partitions[0]
        else:q,a,b=min(partitions,key=lambda t:(t[1].bit_count()**2+t[2].bit_count()**2,max(t[1].bit_count(),t[2].bit_count()),t[0]))
        aa,aw,_=plan(a,kind);ba,bw,_=plan(b,kind)
        return count+aa+ba,1+max(aw,bw),q
    def length(state,kind,t):
        steps=0
        while state.bit_count()>1:
            q=plan(state,kind)[2]
            state=state&bits[q] if bits[q]&(1<<t) else state&~bits[q]
            steps+=1
        assert state==1<<t
        return steps
    rows=[]
    for mask in range(1,1<<len(full)):
        e=[edge for i,edge in enumerate(full) if not mask>>i&1]
        state=sum(1<<i for i,p in enumerate(universe) if compatible(p,e))
        if state.bit_count()<2:continue
        # Decision uses entire hypothesis set and both hypothetical answers, never target.
        lex=plan(state,"lexical");gain=plan(state,"gain")
        choice="gain" if gain[:2]<lex[:2] else "lexical"
        chosen=plan(state,choice)
        assert chosen[0]<=lex[0] and chosen[0]<=gain[0]
        t=target[0]
        rows.append(dict(lane=lane["id"],mask=mask,orders=state.bit_count(),choice=choice,
            lexical_total=lex[0],gain_total=gain[0],chosen_total=chosen[0],
            lexical_worst=lex[1],gain_worst=gain[1],chosen_worst=chosen[1],
            lexical_target=length(state,"lexical",t),gain_target=length(state,"gain",t),chosen_target=length(state,choice,t)))
    return rows
home=GitHabitat(out/"habitat");home.initialize(resident_id="CROFT-R18")
home.wake(reason="ISOLATED_RESEARCH",source="GITHUB_ACTIONS")
rows=[]
for lane in doc["lanes"]:
    rows.extend(exam(lane))
home.pulse(source="CROFT-POLICY-PORTFOLIO")
agg={"cases":len(rows),"hypothesis_paths":sum(r["orders"] for r in rows)}
for name in ("lexical","gain","chosen"):
    agg[name+"_all_questions"]=sum(r[name+"_total"] for r in rows)
    agg[name+"_encoded_target_questions"]=sum(r[name+"_target"] for r in rows)
agg["chosen_worse_target_than_lexical"]=sum(r["chosen_target"]>r["lexical_target"] for r in rows)
agg["chosen_worse_uniform_cost_than_lexical"]=sum(r["chosen_total"]>r["lexical_total"] for r in rows)
assert len(rows)==102 and agg["chosen_worse_uniform_cost_than_lexical"]==0
# Explicit open archaeological gap: Coptos proxy lacks venue details, not a missing invented time edge.
gap={"id":"croft_chentayt_venue","question":"Which rooms and officiants are documented in the Coptos ritual, and does it establish chronological order?","keywords":["Coptos","Shentayt","Khoiak","Per-ânkh-irou","Osiris"],"target_repositories":["Hawkar-usls/janus-meta-registry","Hawkar-usls/Janus_Genesis"],"priority":85}
direction_rows=clean_adhoc([gap],set(gap["target_repositories"]),"CROFT_RESEARCH_PROPOSAL")
assert len(direction_rows)==1
plans=[request_plan("module:BEETLE",cap,"croft-r18-"+cap) for cap in ("scientific_search","web_extract")]
for p in plans:
    assert check(p) and p["paid_budget"]==0 and p["execution_authority"] is False
# Public scholarly page reads, not external AI/provider execution; no credential usage.
class Visible(HTMLParser):
    def __init__(self):super().__init__();self.parts=[];self.skip=0
    def handle_starttag(self,tag,attrs):
        if tag in ("script","style"):self.skip+=1
    def handle_endtag(self,tag):
        if tag in ("script","style") and self.skip:self.skip-=1
    def handle_data(self,d):
        if not self.skip:self.parts.append(d)
def norm(s):
    return " ".join(unicodedata.normalize("NFKC",s).replace("\u00ad","").casefold().split())
catalog=[
{"url":"https://www.persee.fr/doc/ephe_0000-0002_1977_num_90_86_15290?pageId=T1_164","title":"Jean Yoyotte, Conférence, 1977, p.164","terms":["coptos","shentayt","per-ânkh"],"kind":"context","summary":"Study of the Coptos basin and House of Shentayt; venue and officiant context, not a strict new ordering edge."},
{"url":"https://www.ucl.ac.uk/museums-static/digitalegypt/ideology/khoiak.html","title":"UCL Digital Egypt, Festival of Khoiak","terms":["koptos","khoiak","dendera"],"kind":"control","summary":"Comparative ritual calendar; not a single local sequence."}
]
state=beetle.State(out/"beetle")
budget=beetle.Budget(max_requests=2,max_new_items=2,max_metadata_bytes=2000000)
direction={"id":"croft_chentayt_venue","title":"CROFT House of Chentayt venue","keywords":["coptos","koptos","shentayt","khoiak"],"min_score":1}
observations=[]
with beetle.session() as sess:
    for row in catalog:
        obs={"url":row["url"],"title":row["title"],"kind":row["kind"],"status":"UNKNOWN","new_order_edges":[]}
        try:
            # Native HTTP primitive and bounded candidate ledger. No user data/keys sent.
            response=beetle._get(sess,budget,row["url"],allow_redirects=False)
            raw=response.content
            if response.status_code!=200 or len(raw)>1000000:raise ValueError("HTTP_OR_SIZE_HOLD")
            parser=Visible();parser.feed(response.text);visible=norm(" ".join(parser.parts))
            obs.update(http_status=response.status_code,body_sha256=hashlib.sha256(raw).hexdigest(),bytes=len(raw),matched_terms=[t for t in row["terms"] if norm(t) in visible])
            if len(obs["matched_terms"])==len(row["terms"]):
                # Metadata only, source interpretation not delegated to keyword matcher.
                item={"source":"public_scholarly_page","url":row["url"],"title":row["title"],"summary":row["summary"],"tags":["Khoiak","Coptos","Shentayt"],"source_body_sha256":obs["body_sha256"]}
                obs["candidate_added"]=beetle.record_candidate(state,budget,direction,item)
                obs["status"]="CANDIDATE_CONTEXT_NOT_VERIFIED"
            else:obs["status"]="HOLD_TEXT_MATCH_INCOMPLETE"
        except Exception as exc:obs.update(status="HOLD_FETCH_OR_VALIDATION",error_type=type(exc).__name__)
        observations.append(obs)
state.save()
home.pulse(source="CROFT-PUBLIC-SOURCE-INTAKE")
home.sleep(outcome="RESEARCH_COMPLETE")
report=seal(dict(schema="janus.croft.r18.result.v1",run_id=os.getenv("GITHUB_RUN_ID"),genesis_sha=os.getenv("GITHUB_SHA"),aggregate=agg,rows=rows,
    gap=gap,director_proposals=direction_rows,key_plans=plans,observations=observations,beetle_requests=budget.requests,
    beetle_candidates=budget.new_items,habitat_journal=home.verify_journal(),external_ai_calls=0,paid_calls=0,authority_delta=0,
    claim_boundary="Curated source URLs, native BEETLE fetch and candidate intake only. No autonomous web search, semantic interpretation, new temporal edge, or historical causality. Exact uniform finite portfolio evaluation; target-specific regressions may remain."))
assert check(report)
(out/"report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
print("CROFT_R18_AGG",json.dumps(agg))
for x in observations:print("CROFT_R18_SOURCE",json.dumps(x))
print("CROFT_R18_RECEIPT",json.dumps({"beetle_requests":budget.requests,"beetle_candidates":budget.new_items,"key_plans":len(plans),"sha256":report["sha256"]}))
