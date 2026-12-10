import { useEffect, useState } from "react";
type Combo = {id:string;name:string;components:{timeframe:string}[];risk_pct:number};
type Plan = {id:string;name:string;status:string;base_variants:number;created_at:string;strategy:string};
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
 const [a,setA]=useState(assets);
 const [f,setF]=useState(frames);
 const [markets,setMarkets]=useState(["SWAP","SPOT"]);
 const [r,setR]=useState(risks);
 const [start,setStart]=useState("2024-12-09");
 const [validation,setValidation]=useState("2025-09-01");
 const [holdout,setHoldout]=useState("2026-01-01");
 const [end,setEnd]=useState("2026-12-09");
 const [method,setMethod]=useState("walk_forward");
 const [capital,setCapital]=useState(100);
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
     const response=await fetch("/api/experiments",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name,strategy,combination_id:strategy==="combination"?combo:null,assets:a,timeframes:tf,markets,start,end_exclusive:end,validation_start:validation,holdout_start:holdout,method,capital,risks_pct:risk})});
     if(!response.ok){setMessage("План отклонён. Проверьте даты, параметры и комбинацию.");return;}
     const item:Plan=await response.json();setPlans(old=>[item,...old.filter(x=>x.id!==item.id)]);setMessage("Черновик сохранён. Вычисления не запущены.");
   }catch{setMessage("Ошибка сохранения.");}finally{setBusy(false);}
 }
 const valid=ready&&!busy&&name.trim()&&a.length&&tf.length&&markets.length&&risk.length&&capital>0&&start<validation&&validation<holdout&&holdout<end&&(strategy!=="combination"||selected);
 return <section className="panel library builder">
   <h2>План исследования</h2>
   <label>Название<input value={name} onChange={e=>setName(e.target.value)}/></label>
   <label>Объект<select value={strategy} onChange={e=>setStrategy(e.target.value)}>{[["all","Все базовые стратегии"],["donchian","Donchian"],["ema_trend","EMA Trend"],["pullback","Trend Pullback"],["momentum","Time-Series Momentum"],["combination","Сохранённая комбинация"]].map(([id,t])=><option key={id} value={id}>{t}</option>)}</select></label>
   {strategy==="combination"&&<label>Комбинация<select value={combo} onChange={e=>setCombo(e.target.value)}>{combos.map(c=><option value={c.id} key={c.id}>{c.name} · {c.id.slice(0,8)}</option>)}</select></label>}
   <fieldset><legend>Активы</legend><div className="tabs">{assets.map(v=><button type="button" aria-pressed={a.includes(v)} key={v} onClick={()=>toggle(a,v,setA)}>{v}</button>)}</div></fieldset>
   <fieldset><legend>Рынки</legend><div className="tabs">{["SWAP","SPOT"].map(v=><button type="button" aria-pressed={markets.includes(v)} key={v} onClick={()=>toggle(markets,v,setMarkets)}>{v}</button>)}</div></fieldset>
   <fieldset><legend>Таймфреймы</legend><div className="tabs">{frames.map(v=><button type="button" disabled={strategy==="combination"} aria-pressed={tf.includes(v)} key={v} onClick={()=>toggle(f,v,setF)}>{v}</button>)}</div></fieldset>
   <fieldset><legend>Период (UTC)</legend>
     {[[start,setStart,"Начало"],[validation,setValidation,"Начало валидации"],[holdout,setHoldout,"Начало независимого теста"],[end,setEnd,"Конец (не включительно)"]].map(([v,set,t])=><label key={String(t)}>{String(t)}<input type="date" value={String(v)} onChange={e=>(set as (x:string)=>void)(e.target.value)}/></label>)}
   </fieldset>
   <label>Метод<select value={method} onChange={e=>setMethod(e.target.value)}>{methods.map(([id,t])=><option key={id} value={id}>{t}</option>)}</select></label>
   <label>Начальный капитал, USDT<input type="number" min="1" value={capital} onChange={e=>setCapital(Number(e.target.value))}/></label>
   <fieldset><legend>Риск на сделку, %</legend><div className="tabs">{risks.map(v=><button type="button" disabled={strategy==="combination"} key={v} aria-pressed={risk.includes(v)} onClick={()=>toggle(r,v,setR)}>{v}</button>)}</div></fieldset>
   <p>Плечо не более 10x · Лимит просадки 15% · Учёт издержек требует проверенных входных данных.</p>
   <h2>{variants} базовых вариантов</h2><p>Без дополнительных сеток параметров и окон. Для комбинации таймфреймы и риск берутся из её черновика.</p>
   <button type="button" disabled={!valid} onClick={()=>void save()}>Сохранить эксперимент</button><p role="status">{message}</p>
   <h2>Реестр экспериментов</h2>
   {plans.map(p=><article key={p.id}><strong>{p.name}</strong><p>Черновик · {p.base_variants} вариантов · {p.id.slice(0,12)} · {p.created_at}</p><p>Результаты отсутствуют.</p></article>)}
   {!plans.length&&<p>Пока нет сохранённых экспериментов.</p>}
   <p className="muted">Очередь вычислений, проверка входных данных, результаты и запуск бэктестера ещё не подключены.</p>
 </section>;
}
