import { useEffect, useState } from "react";
type Choice={id:string;name:string;kind:"strategy"|"combination"};
type Allocation={kind:Choice["kind"];reference:string;weight:number};
type Saved={id:string;name:string;capital:string;reserve:string;available:string;details:{snapshot:{name:string};capital:string}[]};
export function PortfolioLab(){
 const [choices,setChoices]=useState<Choice[]>([]);
 const [rows,setRows]=useState<Allocation[]>([]);
 const [records,setRecords]=useState<Saved[]>([]);
 const [name,setName]=useState("Портфель №1");
 const [capital,setCapital]=useState(100);
 const [reserve,setReserve]=useState(20);
 const [method,setMethod]=useState("manual");
 const [ready,setReady]=useState(false);
 const [busy,setBusy]=useState(false);
 const [message,setMessage]=useState("");
 const available=capital*(1-reserve/100);
 const total=rows.reduce((s,r)=>s+(method==="equal"?1:r.weight),0);
 useEffect(()=>{
  const c=new AbortController();
  const get=async <T,>(url:string):Promise<T>=>{
   const r=await fetch(url,{signal:c.signal,cache:"no-store"});if(!r.ok)throw Error("api");return r.json();
  };
   Promise.all([get<{id:string;name:string}[]>("/api/strategies"),get<{id:string;name:string}[]>("/api/combinations"),get<Saved[]>("/api/portfolios")]).then(([ss,cs,ps]:[{id:string;name:string}[],{id:string;name:string}[],Saved[]])=>{
   const list:Choice[]=[...ss.map(s=>({...s,kind:"strategy" as const})),...cs.map(s=>({...s,kind:"combination" as const}))];
   setChoices(list);setRecords(ps);setRows(list.filter(s=>s.kind==="strategy").map(s=>({kind:s.kind,reference:s.id,weight:1})));setReady(true);
  }).catch(()=>{if(!c.signal.aborted)setMessage("Реестр недоступен.");});
  return ()=>c.abort();
 },[]);
 const key=(x:Allocation|Choice)=>x.kind+":"+("reference" in x?x.reference:x.id);
 const unused=choices.filter(c=>!rows.some(r=>key(r)===key(c)));
 async function save(){
  setBusy(true);setMessage("");
  try{
   const r=await fetch("/api/portfolios",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name,capital,reserve_pct:reserve,method,allocations:rows})});
   if(!r.ok){setMessage("Портфель отклонён. Проверьте конфигурацию.");return;}
   const item:Saved=await r.json();setRecords(old=>[item,...old.filter(p=>p.id!==item.id)]);setMessage("Черновик сохранён. Риск портфеля ещё не проверен.");
  }catch{setMessage("Ошибка сохранения.");}finally{setBusy(false);}
 }
 return <section className="panel library builder">
  <h2>Распределение капитала</h2>
  <label>Название<input value={name} onChange={e=>setName(e.target.value)}/></label>
  <label>Капитал, USDT<input type="number" min="0.01" value={capital} onChange={e=>setCapital(Number(e.target.value))}/></label>
  <label>Резерв, % · {reserve}<input type="range" min="0" max="50" step="1" value={reserve} onChange={e=>setReserve(Number(e.target.value))}/></label>
  <label>Метод<select value={method} onChange={e=>setMethod(e.target.value)}><option value="manual">Ручные веса</option><option value="equal">Равные веса</option></select></label>
  <p>Резерв: {(capital*reserve/100).toFixed(2)} USDT · Распределяется: {available.toFixed(2)} USDT</p>
  {rows.map((r,i)=>{
   const w=total>0?(method==="equal"?1:r.weight)/total:0;
   return <fieldset key={key(r)}><legend>{choices.find(c=>key(c)===key(r))?.name??r.reference}</legend>
    {method==="manual"&&<label>Вес<input type="number" min=".01" max="100" step=".1" value={r.weight} onChange={e=>setRows(old=>old.map((x,j)=>i===j?{...x,weight:Number(e.target.value)}:x))}/></label>}
    <progress max={1} value={Math.max(0,Math.min(1,w))}/><p>{(w*100).toFixed(1)}% · {(available*w).toFixed(2)} USDT</p>
    <button type="button" onClick={()=>setRows(old=>old.filter((_,j)=>j!==i))}>Удалить</button>
   </fieldset>;
  })}
  <label>Добавить стратегию или комбинацию<select value="" onChange={e=>{const c=unused.find(x=>key(x)===e.target.value);if(c)setRows(old=>[...old,{kind:c.kind,reference:c.id,weight:1}]);}}><option value="">Выбрать</option>{unused.map(c=><option key={key(c)} value={key(c)}>{c.name}</option>)}</select></label>
  <p>Лимиты: плечо 10x, просадка 15%. Фактическое соблюдение проверяет риск-движок, не распределение капитала.</p>
  <button type="button" disabled={!ready||busy||!name.trim()||capital<=0||!rows.length||rows.length>32||(method==="manual"&&rows.some(r=>!Number.isFinite(r.weight)||r.weight<=0||r.weight>100))} onClick={()=>void save()}>Сохранить портфель</button>
  <p role="status">{message}</p>
  <h2>Сохранённые портфели</h2>
  {records.map(p=><article key={p.id}><strong>{p.name}</strong><p>{p.capital} USDT · резерв {p.reserve} · {p.id.slice(0,12)} · Черновик</p><p>{p.details.map(d=>d.snapshot.name+": "+Number(d.capital).toFixed(2)).join(" · ")}</p></article>)}
  <h2>Анализ результатов</h2><p>Корреляции, доходность, просадка и оптимальные веса недоступны до получения результатов экспериментов.</p>
 </section>;
}
