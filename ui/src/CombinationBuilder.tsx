import { useEffect, useState } from "react";
type Spec = {id:string;name:string;parameters:{id:string;label:string;default:number}[]};
type Item = {strategy:string;timeframe:string;weight:number;parameters:Record<string,number>};
type Saved = {id:string;name:string;mode:string;created_at:string;status:string};
const frames = ["5m","15m","1H","4H","1Dutc"];
export function CombinationBuilder(){
 const [catalog,setCatalog]=useState<Spec[]>([]);
 const [saved,setSaved]=useState<Saved[]>([]);
 const [name,setName]=useState("Комбинация №1");
 const [mode,setMode]=useState("AND");
 const [rows,setRows]=useState<Item[]>([]);
 const [threshold,setThreshold]=useState(.6);
 const [conflict,setConflict]=useState("flat");
 const [risk,setRisk]=useState(.5);
 const [message,setMessage]=useState("");
 const [busy,setBusy]=useState(false);
 const [loaded,setLoaded]=useState(false);
 useEffect(()=>{
   const c=new AbortController();
   const get=async <T,>(url:string):Promise<T>=>{
     const r=await fetch(url,{signal:c.signal,cache:"no-store"});if(!r.ok)throw Error("api");return r.json();
   };
   Promise.all([get<Spec[]>("/api/strategies"),get<Saved[]>("/api/combinations")]).then(([specs,records]:[Spec[],Saved[]])=>{
     setCatalog(specs);setSaved(records);
     if(specs.length)setRows([{strategy:specs[0].id,timeframe:"15m",weight:1,parameters:{}}]);
     setLoaded(true);
   }).catch(()=>{if(!c.signal.aborted)setMessage("Не удалось загрузить каталог или сохранённые комбинации.");});
   return ()=>c.abort();
 },[]);
 const update=(i:number,patch:Partial<Item>)=>setRows(old=>old.map((r,j)=>i===j?{...r,...patch}:r));
 async function save(){
   setBusy(true);setMessage("");
   try{
     const r=await fetch("/api/combinations",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({name,mode,components:rows,threshold,conflict,risk_pct:risk})});
     if(!r.ok){setMessage("Конфигурация отклонена: проверьте параметры, веса и дубликаты.");return;}
     const item:Saved=await r.json();
     setSaved(old=>[item,...old.filter(x=>x.id!==item.id)]);
     setMessage("Конфигурация сохранена. Доступна для исследования.");
   }catch{setMessage("Ошибка сохранения.");}finally{setBusy(false);}
 }
 return <section className="panel library builder">
   <h2>Новая комбинация</h2>
   <label>Название<input value={name} onChange={e=>setName(e.target.value)}/></label>
   <label>Правило объединения<select value={mode} onChange={e=>setMode(e.target.value)}><option value="AND">И — согласие всех</option><option value="OR">ИЛИ — любой сигнал</option><option value="weighted">Взвешенное голосование</option></select></label>
   {rows.map((r,i)=><fieldset key={i}><legend>Компонент {i+1}</legend>
     <label>Стратегия<select value={r.strategy} onChange={e=>update(i,{strategy:e.target.value,parameters:{}})}>{catalog.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
     <label>Таймфрейм<select value={r.timeframe} onChange={e=>update(i,{timeframe:e.target.value})}>{frames.map(t=><option key={t} value={t}>{t}</option>)}</select></label>
     {mode==="weighted"&&<label>Вес<input type="number" min=".01" max="100" step=".1" value={r.weight} onChange={e=>update(i,{weight:Number(e.target.value)})}/></label>}
     {catalog.find(s=>s.id===r.strategy)?.parameters.map(p=><label key={p.id}>{p.label}<input type="number" min="0.001" max="100000" step="any" value={r.parameters[p.id]??p.default} onChange={e=>update(i,{parameters:{...r.parameters,[p.id]:Number(e.target.value)}})}/></label>)}
     <button type="button" onClick={()=>setRows(old=>old.filter((_,j)=>j!==i))}>Удалить</button>
   </fieldset>)}
   <button type="button" disabled={!loaded||rows.length>=32} onClick={()=>setRows(old=>[...old,{strategy:catalog[0].id,timeframe:"1H",weight:1,parameters:{}}])}>Добавить компонент</button>
   {mode==="weighted"&&<label>Порог голосования<input type="number" min=".5" max="1" step=".05" value={threshold} onChange={e=>setThreshold(Number(e.target.value))}/></label>}
   <label>Конфликт сигналов<select value={conflict} onChange={e=>setConflict(e.target.value)}><option value="flat">Целевая позиция — ноль</option><option value="hold">Не открывать новую позицию</option></select></label>
   <label>Риск на сделку, %<select value={risk} onChange={e=>setRisk(Number(e.target.value))}>{[.25,.5,1,1.5,2].map(n=><option key={n}>{n}</option>)}</select></label>
   <p>Предел плеча 10x и просадки 15% относятся к будущей проверке риск-движком.</p>
   <button type="button" disabled={!loaded||busy||!name.trim()||!rows.length} onClick={()=>void save()}>Сохранить черновик</button>
   <p role="status">{message}</p>
   <h2>Сохранённые конфигурации</h2>
   {saved.map(s=><div key={s.id}><strong>{s.name}</strong><p>{s.mode} · {s.created_at} · Черновик · {s.id.slice(0,12)}</p></div>)}
   {!saved.length&&<p>Пока нет конфигураций.</p>}
   <p className="muted">AND, OR и Weighted исполняются в исследовании. Вложенные условия, рыночные фильтры и отдельные выходы пока не реализованы.</p>
 </section>;
}
