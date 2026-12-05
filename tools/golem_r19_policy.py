"""R19 reviewed experiment allocator. Decision uses past development observations only."""
import math
ARMS=("sft_full","dpo_full","sft_selective","dpo_selective")
BLOCK=80
BUDGET=8
def choose(policy,history,prior,forecasts):
    if policy not in ("uniform","adaptive") or len(history)>=BUDGET:raise ValueError("budget")
    if set(prior)!=set(ARMS) or set(forecasts)!=set(ARMS):raise ValueError("arms")
    counts={a:sum(r["arm"]==a for r in history) for a in ARMS}
    if any(r["arm"] not in ARMS for r in history):raise ValueError("unknown arm")
    if policy=="uniform":return ARMS[len(history)%len(ARMS)],{"reason":"round_robin","counts":counts}
    for a in ARMS:
        if counts[a]==0:return a,{"reason":"explore_each","counts":counts}
    scores={}
    for a in ARMS:
        rr=[r for r in history if r["arm"]==a];last=rr[-1]
        # Exploration prior from prior dev pair rate, not historical test labels.
        # Forecasts are exploratory, not trusted, with persistence fallback.
        predicted=forecasts[a] if forecasts[a] is not None else last["paired"]
        if not 0<=predicted<=16:raise ValueError("forecast")
        scores[a]=max(r["paired"] for r in rr)/16 + 0.20*last["rank"]/16 + 0.20*predicted/16 + 0.15*prior[a] + 0.25/math.sqrt(counts[a]) - min(1,max(0,last["retention_delta"]-0.02))
    chosen=max(ARMS,key=lambda a:(scores[a],-ARMS.index(a)))
    return chosen,{"reason":"dev_forecast_exploration","counts":counts,"scores":scores}
def tests():
    prior={a:0 for a in ARMS};fc={a:None for a in ARMS};h=[]
    for i in range(4):
        a,_=choose("adaptive",h,prior,fc);assert a==ARMS[i]
        h.append({"arm":a,"paired":0,"rank":0,"retention_delta":0})
    h[-1]["paired"]=8
    assert choose("adaptive",h,prior,fc)[0]==ARMS[-1]
    assert choose("uniform",h,prior,fc)[0]==ARMS[0]
    h[-1]["retention_delta"]=2
    assert choose("adaptive",h,prior,fc)[0]!=ARMS[-1]
    try:choose("adaptive",h+h,prior,fc)
    except ValueError:pass
    else:raise AssertionError("budget")
    print("R19_POLICY_TESTS_PASS")
if __name__=="__main__":tests()
