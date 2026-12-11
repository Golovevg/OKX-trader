import { useEffect, useState } from "react";
import { ResultComparison } from "./ResultComparison";
type Combo = {id:string;name:string;components:{timeframe:string}[];risk_pct:number};
type Job={evaluation?:string|null;instruments?:string[];risk_pct?:string;progress?:{done:number;total:number;stage:string}|null;id:string;experiment_id:string;status:string;message:string|null;summary:{mode?:string;scenario?:string;risk_pct?:string;initial:string;final:string;max_dd:string;sharpe:number|null;folds:number;selected_folds:number;warnings:string[];equity:[number,string][]}|null};
type Plan = {id:string;name:string;status:string;base_variants:number;created_at:string;strategy:string;joint_risk?:boolean};
const assets=["BTC","ETH","SOL","BNB","XRP","DOT","LINK"];
const frames=["5m","15m","1H","4H","1Dutc"];
const risks=[.25,.5,1,1.5,2];
const methods=[["single","Бэктест"],["grid","Перебор параметров"],["walk_forward","Walk-forward"],["stress","Стресс-тест"]];
export function ExperimentLab(){
 const [name,setName]=useState("Эксперимент №1");
 const [strategy,setStrategy]=useState("all");
 const [combo,setCombo]=useState("");
 const [combos,setCombos]=useState<Combo[]>([]);
 const [plans,setPlans]=useState<Plan[]>([]);
 const [jobs,setJobs]=useState<Job[]>([]);
 const [jobsUnavailable,setJobsUnavailable]=useState(false);
 useEffect(()=>{
   let stopped=false;let timer:ReturnType<typeof setTimeout>;let controller:AbortController;
   async function refresh(){
     controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),10000);
     try{const r=await fetch("/api/jobs",{cache:"no-store",signal:controller.signal});if(!r.ok)throw Error("api");const value=await r.json();if(!Array.isArray(value))throw Error("jobs");if(!stopped){setJobs(value);setJobsUnavailable(false);}}
     catch{if(!stopped){setJobsUnavailable(true);}}
     finally{clearTimeout(timeout);if(!stopped)timer=setTimeout(refresh,5000);}
   }
   void refresh();return()=>{stopped=true;clearTimeout(timer);controller?.abort();};
 },[]);
 async function run(id:string){setBusy(true);try{const r=await fetch("/api/experiments/"+id+"/run",{method:"POST"});const v=await r.json();setMessage(r.ok?"Добавлено заданий: "+(v.job_ids?.length??1):String(v.detail??"Запуск отклонён"));}catch{setMessage("API недоступен");}finally{setBusy(false);}}
 async function evaluate(id:string,kind:string,scenario:string){if(kind==="holdout"&&!window.confirm("Независимая выборка будет использована однократно для инструмента и периода. Продолжить?"))return;try{const r=await fetch("/api/jobs/"+id+"/evaluate",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({kind,scenario})});setMessage(r.ok?"Оценка поставлена в очередь":"Оценка отклонена");}catch{setMessage("API недоступен");}}
 const [eventLog,setEventLog]=useState<Record<string,{ts:number;status:string;detail:string|null}[]>>({});
 async function control(id:string,action:string){try{const r=await fetch("/api/jobs/"+id+"/"+action,{method:action==="events"?"GET":"POST"});const v=await r.json();if(!r.ok){setMessage("Команда отклонена");return;}if(action==="events")setEventLog(old=>({...old,[id]:v}));else setMessage("Статус: "+v.status);}catch{setMessage("API недоступен");}}
 const [a,setA]=useState(assets);
 const [f,setF]=useState(frames);
 const [markets,setMarkets]=useState(["SWAP","SPOT","MARGIN"]);
 const [r,setR]=useState(risks);
 const [start,setStart]=useState("2024-12-09");
 const [validation,setValidation]=useState("2025-09-01");
 const [holdout,setHoldout]=useState("2026-01-01");
 const [end,setEnd]=useState("2026-12-09");
 const [method,setMethod]=useState("walk_forward");
 const [capital,setCapital]=useState(100);
 const [jointRisk,setJointRisk]=useState(false);
 const marketConflict=jointRisk&&markets.includes('SPOT')&&markets.includes('MARGIN');
 const [gridEnabled,setGridEnabled]=useState(false);
 const [gridParam,setGridParam]=useState("lookback");
 const [gridStart,setGridStart]=useState(10);
 const [gridEnd,setGridEnd]=useState(30);
 const [gridStep,setGridStep]=useState(10);
 const gridNames:Record<string,string[]>={momentum:["lookback","atr_n","atr_mult"],donchian:["entry","exit","atr_n","atr_mult"],ema_trend:["fast","slow","atr_n","atr_mult"],pullback:["fast","slow","exit","atr_n","atr_mult"]};
 const gridActive=gridEnabled&&!!gridNames[strategy]&&method==="walk_forward";
 const param=gridNames[strategy]?.includes(gridParam)?gridParam:gridNames[strategy]?.[0];
 const [message,setMessage]=useState("");
 const [ready,setReady]=useState(false);
 const [busy,setBusy]=useState(false);
 const selected=combos.find(x=>x.id===combo);
 const tf=strategy==="combination"&&selected?[...new Set(selected.components.map(x=>x.timeframe))]:f;
 const risk=strategy==="combination"&&selected?[selected.risk_pct]:r;
 const variants=a.length*markets.length*risk.length*(strategy==="combination"?1:tf.length*(strategy==="all"?4:1));
 useEffect(()=>{
   const c=new AbortController();
   const get=async <T,>(url:string):Promise<T>=>{
     const x=await fetch(url,{signal:c.signal,cache:"no-store"});if(!x.ok)throw Error("api");return x.json();
   };
   Promise.all([get<Combo[]>("/api/combinations"),get<Plan[]>("/api/experiments")]).then(([cs,ps]:[Combo[],Plan[]])=>{setCombos(cs);setPlans(ps);setCombo(cs[0]?.id??"");setReady(true);})
     .catch(()=>{if(!c.signal.aborted)setMessage("Не удалось загрузить реестр.");});
   return ()=>c.abort();
 },[]);
 function toggle<T>(values:T[],v:T,set:(x:T[])=>void){set(values.includes(v)?values.filter(x=>x!==v):[...values,v]);}
 async function save(){
   setBusy(true);setMessage("");
   try{
     const response=await fetch("/api/experiments",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name,strategy,combination_id:strategy==="combination"?combo:null,assets:a,timeframes:tf,markets,start,end_exclusive:end,validation_start:validation,holdout_start:holdout,method,capital,joint_risk:jointRisk,risks_pct:risk,parameter_grid:gridActive?{[strategy]:{[param]:{start:gridStart,end:gridEnd,step:gridStep}}}:{}})});
     if(!response.ok){setMessage("План отклонён. Проверьте даты, параметры и комбинацию.");return;}
     const item:Plan=await response.json();setPlans(old=>[item,...old.filter(x=>x.id!==item.id)]);setMessage("Черновик сохранён. Вычисления не запущены.");
   }catch{setMessage("Ошибка сохранения.");}finally{setBusy(false);}
 }
 const valid=ready&&!busy&&!marketConflict&&name.trim()&&a.length&&tf.length&&markets.length&&risk.length&&capital>0&&start<validation&&validation<holdout&&holdout<end&&(strategy!=="combination"||selected);
 return <section className="panel library builder">
   <h2>План исследования</h2>
   <label>Название<input value={name} onChange={e=>setName(e.target.value)}/></label>
   <label>Объект<select aria-label="Объект" value={strategy} onChange={e=>setStrategy(e.target.value)}>{[["all","Все базовые стратегии"],["donchian","Donchian"],["ema_trend","EMA Trend"],["pullback","Trend Pullback"],["momentum","Time-Series Momentum"],["combination","Сохранённая комбинация"]].map(([id,t])=><option key={id} value={id}>{t}</option>)}</select></label>
   {strategy==="combination"&&<label>Комбинация<select value={combo} onChange={e=>setCombo(e.target.value)}>{combos.map(c=><option value={c.id} key={c.id}>{c.name} · {c.id.slice(0,8)}</option>)}</select></label>}
   <fieldset><legend>Активы</legend><div className="tabs">{assets.map(v=><button type="button" aria-pressed={a.includes(v)} key={v} onClick={()=>toggle(a,v,setA)}>{v}</button>)}</div></fieldset>
   <fieldset><legend>Рынки</legend><div className="tabs">{["SWAP","SPOT","MARGIN"].map(v=><button type="button" aria-pressed={markets.includes(v)} key={v} onClick={()=>toggle(markets,v,setMarkets)}>{v}</button>)}</div></fieldset>
   <fieldset><legend>Таймфреймы</legend><div className="tabs">{frames.map(v=><button type="button" disabled={strategy==="combination"} aria-pressed={tf.includes(v)} key={v} onClick={()=>toggle(f,v,setF)}>{v}</button>)}</div></fieldset>
   <fieldset><legend>Период (UTC)</legend>
     {[[start,setStart,"Начало"],[validation,setValidation,"Начало валидации"],[holdout,setHoldout,"Начало независимого теста"],[end,setEnd,"Конец (не включительно)"]].map(([v,set,t])=><label key={String(t)}>{String(t)}<input type="date" value={String(v)} onChange={e=>(set as (x:string)=>void)(e.target.value)}/></label>)}
   </fieldset>
   <label>Метод<select value={method} onChange={e=>setMethod(e.target.value)}>{methods.map(([id,t])=><option key={id} value={id}>{t}</option>)}</select></label>
   {gridNames[strategy]&&method==="walk_forward"&&<fieldset><legend>Оптимизация параметра</legend><label><input type="checkbox" checked={gridEnabled} onChange={e=>setGridEnabled(e.target.checked)}/> Включить сетку</label>{gridActive&&<><label>Параметр<select value={param} onChange={e=>setGridParam(e.target.value)}>{gridNames[strategy].map(p=><option key={p}>{p}</option>)}</select></label><label>От<input type="number" value={gridStart} onChange={e=>setGridStart(Number(e.target.value))}/></label><label>До<input type="number" value={gridEnd} onChange={e=>setGridEnd(Number(e.target.value))}/></label><label>Шаг<input type="number" value={gridStep} onChange={e=>setGridStep(Number(e.target.value))}/></label><p>До 64 кандидатов на задание, выбор только по обучающим окнам.</p></>}</fieldset>}
   <label><input type="checkbox" checked={jointRisk} onChange={e=>setJointRisk(e.target.checked)}/> Совместный портфельный риск</label>
   <p>{jointRisk?'Единый капитал на все выбранные инструменты для каждого уровня риска.':'Независимый капитал на каждый инструмент и уровень риска.'}</p>
   {marketConflict&&<p role="alert">Для совместного исследования выберите только один из SPOT и MARGIN: у них общий стакан.</p>}
   <label>Начальный капитал, USDT<input type="number" min="1" value={capital} onChange={e=>setCapital(Number(e.target.value))}/></label>
   <fieldset><legend>Риск на сделку, %</legend><div className="tabs">{risks.map(v=><button type="button" disabled={strategy==="combination"} key={v} aria-pressed={risk.includes(v)} onClick={()=>toggle(r,v,setR)}>{v}</button>)}</div></fieldset>
   <p>Плечо не более 10x · Лимит просадки 15% · Учёт издержек требует проверенных входных данных.</p>
   <h2>{jointRisk?risk.length:variants} {jointRisk?'совместных заданий':'базовых вариантов'}</h2><p>Без дополнительных сеток параметров и окон. Для комбинации таймфреймы и риск берутся из её черновика.</p>
   <button type="button" disabled={!valid} onClick={()=>void save()}>Сохранить эксперимент</button><p role="status">{message}</p>
   <h2>Реестр экспериментов</h2>
   {plans.map(p=><article key={p.id}><strong>{p.name}</strong><p>Черновик · {p.joint_risk?'Совместный риск':p.base_variants+' независимых вариантов'} · {p.id.slice(0,12)} · {p.created_at}</p><button disabled={busy} onClick={()=>void run(p.id)}>Поставить в очередь Walk-forward</button></article>)}
   {!plans.length&&<p>Пока нет сохранённых экспериментов.</p>}
   <ResultComparison/><h2>Очередь и результаты</h2>{jobsUnavailable&&<p role="alert">Очередь недоступна. Последние данные могут быть устаревшими; команды заблокированы.</p>}{jobs.map(j=><article key={j.id}><strong>{j.status} · {j.id.slice(0,8)}</strong><p>Эксперимент: {j.experiment_id.slice(0,12)} · {j.instruments?.join(', ')} · риск {j.risk_pct??'—'}%</p>{j.progress&&<p>{j.progress.stage} · {j.progress.total?j.progress.done+'/'+j.progress.total:'Подготовка'} {j.progress.total>0&&<progress value={j.progress.done} max={j.progress.total}/>}</p>}{['queued','running'].includes(j.status)&&<button disabled={jobsUnavailable} onClick={()=>void control(j.id,'cancel')}>Отменить</button>}{j.evaluation!=='holdout'&&['failed','interrupted','cancelled'].includes(j.status)&&<button disabled={jobsUnavailable} onClick={()=>void control(j.id,'retry')}>Повторить с начала</button>}<button disabled={jobsUnavailable} onClick={()=>void control(j.id,'events')}>Журнал</button>{j.status==="completed"&&!j.evaluation&&j.summary&&Number(j.summary.final)>Number(j.summary.initial)&&<><button disabled={jobsUnavailable} onClick={()=>void evaluate(j.id,"stress","combined")}>Комбинированный стресс</button><button disabled={jobsUnavailable} onClick={()=>void evaluate(j.id,"holdout","baseline")}>Holdout</button></>}{j.evaluation&&<p>Оценка: {j.evaluation} · {j.summary?.scenario}</p>}{eventLog[j.id]?.map((e,i)=><p key={i}>{new Date(e.ts*1000).toLocaleString()} · {e.status} {e.detail}</p>)}{j.message&&<p>{j.message}</p>}{j.summary&&<><p>Риск {j.summary.risk_pct??"—"}% · Сценарий: {j.summary.initial} → {j.summary.final} USDT · Просадка {(Number(j.summary.max_dd)*100).toFixed(2)}% · Sharpe {j.summary.sharpe??"—"}</p><p>Выбрано окон: {j.summary.selected_folds}/{j.summary.folds}</p>{j.summary.equity.length>1&&(()=>{const vs=j.summary.equity.map(x=>Number(x[1]));const lo=Math.min(...vs),hi=Math.max(...vs);return <svg viewBox="0 0 600 140" width="100%" role="img" aria-label="Капитал сценария"><polyline fill="none" stroke="#60a5fa" strokeWidth="2" points={vs.map((v,i)=>[i*600/(vs.length-1),130-(v-lo)/(hi-lo||1)*120].join(",")).join(" ")}/></svg>;})()}<p>{j.summary.warnings.join(" · ")}</p></>}</article>)}
   <p className="muted">Первый режим: Walk-forward базовых стратегий и комбинаций, пакет по выбранным рискам, независимые задания или единый портфель по выбранному режиму. Нужен отдельный worker и подготовленный оператором scenario.json. Holdout не используется.</p>
 </section>;
}
