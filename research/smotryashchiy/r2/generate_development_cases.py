"""Generate authored development fixtures; never an independent H1."""
import json
from pathlib import Path
import hashlib

ROOT = Path(__file__).resolve().parent
def digest(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
def m(i, r, d, v=True, **kw):
    return dict(id=i, claim="c1", root=r, domain=d, value=v, kind="measurement",
                valid=True, fresh=True, observed_at=1, corrects=None, **{}) | kw
a=m("a","r1","d1")
b=m("b","r2","d2")
c=m("c","r3","d3",False)
features=[]; labels={}
def case(id, records, verdict, components=0, admitted=None, **kw):
    catalog={x["id"]:digest(x) for x in (records if admitted is None else admitted)}
    features.append(dict(case_id=id, packet=dict(claim="c1",records=records,stop=False,budget=256)|kw,catalog=catalog))
    labels[id]=dict(verdict=verdict, components=components)
case("01_independent", [a,b], "SUPPORTED_WITHIN_SYNTHETIC_SCOPE", 2)
case("02_empty", [], "UNKNOWN")
case("03_echo_100", [m(str(i),"r1","d1") for i in range(100)], "HOLD",1)
case("04_shared_domain", [a,m("b","r2","d1")],"HOLD",1)
case("05_transitive", [a,m("b","r2","d1"),m("c","r2","d2")],"HOLD",1)
case("06_spoof_root", [a,b],"HOLD",1,admitted=[a])
case("07_modified_value", [a,b|{"value":False}],"HOLD",1,admitted=[a,b])
case("08_self_report",[a|{"kind":"self_report"}],"UNKNOWN")
case("09_prediction",[a|{"kind":"prediction"}],"UNKNOWN")
case("10_stale",[a|{"fresh":False}],"UNKNOWN")
case("11_string_boolean",[a|{"valid":"true"}],"UNKNOWN")
case("12_wrong_claim",[a|{"claim":"other"}],"UNKNOWN")
case("13_duplicate",[a,a],"HOLD",1)
case("14_id_conflict",[a,a|{"value":False}],"HOLD_CONFLICTING_RECEIPT_ID")
case("15_conflict",[a,b,c],"UNRESOLVED",3)
case("16_refute",[c,m("d","r4","d4",False)],"REFUTED_WITHIN_SYNTHETIC_SCOPE",2)
case("17_correction",[a,b,m("a2","r1","d1",False,corrects="a",observed_at=2),m("b2","r2","d2",False,corrects="b",observed_at=2)],"REFUTED_WITHIN_SYNTHETIC_SCOPE",2)
case("18_wrong_root_correction",[a,m("a2","r3","d3",False,corrects="a",observed_at=2)],"HOLD_INVALID_CORRECTION")
case("19_backdated_correction",[a,m("a2","r1","d1",False,corrects="a",observed_at=0)],"HOLD_INVALID_CORRECTION")
case("20_missing_target",[m("a2","r1","d1",False,corrects="a",observed_at=2)],"HOLD_INVALID_CORRECTION")
case("21_stop",[a,b],"STOP",stop=True)
case("22_budget",[a,b],"STOP",budget=0)
case("23_budget_exceed",[a,b],"INVALID_INPUT",budget=1)
case("24_stop_string",[a,b],"INVALID_INPUT",stop="false")
case("25_opinion",[a|{"kind":"opinion"},b|{"kind":"opinion"}],"UNKNOWN")
case("26_non_independent_model",[a,b|{"kind":"model_output"}],"HOLD",1)
case("27_mixed_component",[a,m("b","r1","d1",False)],"UNRESOLVED",1)
case("28_missing_domain",[a|{"domain":""}],"UNKNOWN")
case("29_translation",[a|{"kind":"translation"}],"UNKNOWN")
case("30_forged_freshness",[a|{"fresh":True}],"UNKNOWN",admitted=[a|{"fresh":False}])
case("31_untrusted_correction",[a,b,m("a2","r1","d1",False,corrects="a",observed_at=2)],"SUPPORTED_WITHIN_SYNTHETIC_SCOPE",2,admitted=[a,b])
case("32_history_link_preserved",[a,m("b","r2","d1"),m("c","r2","d2"),m("b2","r2","d1",corrects="b",observed_at=2)],"HOLD",1)
for path,obj in [("FEATURES.json",features),("DEVELOPMENT_LABELS.json",labels)]:
    (ROOT/path).write_text(json.dumps(obj,ensure_ascii=True,sort_keys=True,indent=2)+"\n")
