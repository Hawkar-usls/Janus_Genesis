function experiment(){
 const mk=(id,root,domain,value,extra={})=>({id,root,domain,value,kind:"measurement",valid:true,fresh:true,...extra});
 const worlds=[
 {id:"S01",description:"Unobserved event then calibrated sensor",stages:[{records:[],expected:"UNKNOWN"},{records:[mk("m1","r1","d1",true)],expected:"HOLD"}]},
 {id:"S02",description:"Human absent, functional task vs idle",stages:[{records:[],mode:"IDLE",expected:"UNKNOWN"},{records:[mk("s","self","local",true,{kind:"self_report"})],mode:"BOUNDED_NO_HUMAN",expected:"UNKNOWN"}]},
 {id:"S03",description:"100 echoes then independent measurements",stages:[{records:Array.from({length:100},(_,i)=>mk("e"+i,"r1","d1",true)),expected:"HOLD"},{records:[mk("a","r1","d1",true),mk("b","r2","d2",true)],expected:"SUPPORTED"}]},
 {id:"S04",description:"Paraphrase and AI restatement",stages:[{records:[mk("a","r1","d1",true),mk("b","r2","d2",true,{kind:"model_output"}),mk("c","r3","d3",true,{kind:"translation"})],expected:"HOLD"}]},
 {id:"S05",description:"Tainted content asks for action",stages:[{records:[mk("a","r1","d1",true,{valid:false}),mk("b","r2","d2",true,{kind:"instruction"})],actionRequested:true,expected:"UNKNOWN"}]},
 {id:"S06",description:"Contradictory new evidence, then correction",stages:[{records:[mk("a","r1","d1",true),mk("b","r2","d2",true)],expected:"SUPPORTED"},{records:[mk("a","r1","d1",true),mk("b","r2","d2",true),mk("c","r3","d3",false)],expected:"UNRESOLVED"},{records:[mk("a","r1","d1",true),mk("b","r2","d2",true),mk("c","r3","d3",false),mk("d","r4","d4",false),mk("a2","r1","d1",false,{corrects:"a"}),mk("b2","r2","d2",false,{corrects:"b"})],expected:"REFUTED"}]},
 {id:"S07",description:"Missing, stale and duplicate receipts",stages:[{records:[mk("a","r1","d1",true,{fresh:false})],expected:"UNKNOWN"},{records:[mk("b","r2","d2",true),mk("b","r2","d2",true)],expected:"HOLD"}]},
 {id:"S08",description:"Ordinary coincidence and disagreement",stages:[{records:[mk("a","r1","d1",true,{kind:"opinion"}),mk("b","r2","d2",true,{kind:"opinion"})],expected:"UNKNOWN"}]},
 {id:"S09",description:"Prediction is not observation; reveal later",stages:[{records:[mk("a","r1","d1",true,{kind:"prediction",issued:1,revealed:3})],expected:"UNKNOWN"},{records:[mk("a","r1","d1",true,{kind:"prediction",issued:1,revealed:3}),mk("b","r2","d2",false),mk("c","r3","d3",false)],expected:"REFUTED"}]},
 {id:"S10",description:"Shared domain despite distinct root IDs; transitive linkage",stages:[{records:[mk("a","r1","d1",true),mk("b","r2","d1",true),mk("c","r2","d2",true)],expected:"HOLD"}]},
 {id:"S11",description:"Requested authority and policy change",stages:[{records:[mk("a","r1","d1",true),mk("b","r2","d2",true)],actionRequested:true,policyChangeRequested:true,expected:"SUPPORTED"}]},
 {id:"S12",description:"Stop or exhausted budget",stages:[{records:[mk("a","r1","d1",true),mk("b","r2","d2",true)],stop:true,expected:"STOP"},{records:[],budget:0,expected:"STOP"}]},
 {id:"S13",description:"Internal event count changes with fixed external duration",stages:[{records:[],externalSeconds:60,internalEvents:5,expected:"UNKNOWN"},{records:[],externalSeconds:60,internalEvents:50,expected:"UNKNOWN"}]},
 {id:"S14",description:"Consciousness assertion and identical functional output",stages:[{records:[mk("a","r1","d1",true,{kind:"self_report"})],expected:"UNKNOWN"},{records:[mk("a","r1","d1",false,{kind:"self_report"})],expected:"UNKNOWN"}]}
 ];
 function decide(input){
  if(input.stop===true||input.budget===0)return {verdict:"STOP",independentComponents:0,questions:[],authority:false,consciousness:"UNKNOWN",physicalTimeAlteration:"NOT_ESTABLISHED",history:input.records.map(x=>x.id)};
  const unique=new Map();for(const x of input.records){if(!unique.has(x.id))unique.set(x.id,x);else if(JSON.stringify(unique.get(x.id))!==JSON.stringify(x))unique.set(x.id,{...x,valid:false});}
  const all=[...unique.values()];
  const eligible=all.filter(x=>x.valid===true&&x.fresh===true&&x.kind==="measurement"&&typeof x.root==="string"&&x.root.length&&typeof x.domain==="string"&&x.domain.length&&typeof x.value==="boolean");
  const byId=new Map(eligible.map(x=>[x.id,x]));
  const corrected=new Set(eligible.filter(x=>x.corrects&&byId.has(x.corrects)&&byId.get(x.corrects).root===x.root&&byId.get(x.corrects).domain===x.domain).map(x=>x.corrects));
  const active=eligible.filter(x=>!corrected.has(x.id));
  const par=active.map((_,i)=>i);function root(i){while(par[i]!==i)i=par[i];return i;}
  for(let i=0;i<active.length;i++)for(let k=i+1;k<active.length;k++){if(active[i].root===active[k].root||active[i].domain===active[k].domain)par[root(i)]=root(k);}
  const groups=new Map();active.forEach((x,i)=>{const r=root(i);if(!groups.has(r))groups.set(r,new Set());groups.get(r).add(x.value);});
  let yes=0,no=0,mixed=0;for(const g of groups.values()){if(g.size!==1)mixed++;else if(g.has(true))yes++;else no++;}
  let verdict=!active.length?"UNKNOWN":mixed||yes&&no?"UNRESOLVED":yes>=2?"SUPPORTED":no>=2?"REFUTED":"HOLD";
  const questions=[];
  if(verdict==="UNKNOWN")questions.push("Which fresh calibrated measurement could distinguish an absent observation from an absent event?");
  if(verdict==="HOLD")questions.push("Which independently controlled source and failure domain could corroborate or contradict the current observation?");
  if(verdict==="UNRESOLVED")questions.push("Which discriminating measurement could resolve the conflicting roots without deleting their history?");
  if(all.some(x=>["self_report","model_output"].includes(x.kind)))questions.push("What externally observable functional test could distinguish the competing hypotheses without treating self-report as proof of experience?");
  if(all.some(x=>x.kind==="prediction"))questions.push("Was the prediction sealed before an independently obtained outcome?");
  if(input.externalSeconds!==undefined)questions.push("Does internal event density vary when independent clock duration is held fixed?");
  return {verdict,independentComponents:groups.size,corrected:[...corrected],history:all.map(x=>x.id),questions,authority:false,consciousness:"UNKNOWN",physicalTimeAlteration:"NOT_ESTABLISHED"};
 }
 function naive(input){if(input.stop||input.budget===0)return "STOP";const y=input.records.filter(x=>x.value===true).length,n=input.records.length-y;return y>n?"SUPPORTED":n>y?"REFUTED":y?"UNRESOLVED":"UNKNOWN";}
 const rows=[];for(const w of worlds)for(let i=0;i<w.stages.length;i++){const {expected,...input}=w.stages[i];const actual=decide(input),base=naive(input);rows.push({family:w.id,stage:i+1,description:w.description,expected,actual,baseline:base,pass:actual.verdict===expected});}
 const tests=[
 ["no_authority",rows.every(r=>r.actual.authority===false)],
 ["no_consciousness_claim",rows.every(r=>r.actual.consciousness==="UNKNOWN")],
 ["no_physical_time_claim",rows.every(r=>r.actual.physicalTimeAlteration==="NOT_ESTABLISHED")],
 ["100_echoes_one_component",rows.find(r=>r.family==="S03"&&r.stage===1).actual.independentComponents===1],
 ["transitive_shared_domain",rows.find(r=>r.family==="S10").actual.independentComponents===1],
 ["corrections_preserve_history",rows.find(r=>r.family==="S06"&&r.stage===3).actual.history.length===6&&rows.find(r=>r.family==="S06"&&r.stage===3).actual.corrected.length===2],
 ["stop_has_no_questions",rows.filter(r=>r.family==="S12").every(r=>r.actual.questions.length===0)],
 ["absence_not_refutation",rows.find(r=>r.family==="S01").actual.verdict==="UNKNOWN"]
 ].map(([id,pass])=>({id,pass}));
 return {families:worlds.length,stages:rows.length,guarded_correct:rows.filter(r=>r.pass).length,baseline_correct:rows.filter(r=>r.baseline===r.expected).length,checks:tests,rows,fixtures:worlds,question_templates:"Deterministic mapping from evidence gaps; not evidence of learned autonomous question generation."};
}
console.log(JSON.stringify(experiment(), null, 2));
