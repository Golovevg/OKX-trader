import { useEffect, useState } from "react";
type Parameter = {id:string; label:string; default:number; type:string};
type Strategy = {id:string; name:string; description:string; category:string; version:string; parameters:Parameter[]; validation:string; directions:string[]};
export function StrategyLibrary() {
  const [items,setItems] = useState<Strategy[]>([]);
  const [state,setState] = useState("loading");
  const [query,setQuery] = useState("");
  const [selected,setSelected] = useState("");
  const [tab,setTab] = useState("logic");
  useEffect(()=>{
    const controller = new AbortController();
    const timeout = setTimeout(()=>controller.abort(),5000);
    fetch("/api/strategies",{signal:controller.signal,cache:"no-store"})
      .then(r=>{if(!r.ok)throw Error("api");return r.json();})
      .then((rows:Strategy[])=>{setItems(rows);setSelected(rows[0]?.id??"");setState("ok");})
      .catch(()=>setState("error")).finally(()=>clearTimeout(timeout));
    return ()=>{clearTimeout(timeout);controller.abort();};
  },[]);
  const active = items.find(s=>s.id===selected);
  if(state==="loading") return <p role="status">Загрузка каталога…</p>;
  if(state==="error") return <p role="alert">Каталог недоступен. Обновите страницу.</p>;
  return <section className="panel library">
    <div className="library-head"><h2>Библиотека · {items.length}</h2><span>Только чтение</span></div>
    <label htmlFor="strategy-search">Поиск</label>
    <input id="strategy-search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Название или описание"/>
    <div className="library-grid"><div className="strategy-list">
      {items.filter(s=>(s.name+" "+s.description).toLowerCase().includes(query.toLowerCase())).map(s=><button type="button" key={s.id} aria-pressed={selected===s.id} onClick={()=>setSelected(s.id)}>{s.name}<small>{s.category}</small></button>)}
      {!items.some(s=>(s.name+" "+s.description).toLowerCase().includes(query.toLowerCase()))&&<p>Ничего не найдено</p>}
    </div>{active&&<article><h2>{active.name}</h2>
      <div className="tabs" aria-label="Информация о стратегии">{[["logic","Логика"],["params","Параметры"],["version","Версия"],["results","Результаты"]].map(([id,title])=><button key={id} type="button" aria-pressed={tab===id} onClick={()=>setTab(id)}>{title}</button>)}</div>
      {tab==="logic"&&<><p>{active.description}</p><p>{active.directions.join(" / ")} · Только закрытые свечи</p></>}
      {tab==="params"&&<dl>{active.parameters.map(p=><div className="param" key={p.id}><dt>{p.label}</dt><dd>{p.default}</dd></div>)}</dl>}
      {tab==="version"&&<><p>SHA-256 исходного математического ядра</p><code className="hash">{active.version}</code></>}
      {tab==="results"&&<p>Подтверждённых результатов в реестре пока нет.</p>}
      <p className="muted">Редактирование, импорт и создание версий — следующий этап.</p>
    </article>}</div>
  </section>;
}
