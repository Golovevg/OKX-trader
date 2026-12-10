import {useEffect,useState} from "react";
type History={start:string;end_exclusive:string;bar:string;observed_rows:number;expected_rows:number;known_instruments:number;reported_complete:number;items:{instrument:string;rows:number|null;expected:number;state:string}[]};
type Status={observed_at:number;ui:string;paper_report:string;paper_timestamp:number|null;paper_halted:boolean|null;paper_paused?:boolean|null;paper_error_present:boolean|null;checkpoint:string;history:History;registry:Record<string,number>|null;engine:string;exchange:string;telegram:string;ai:string;worker:string;research_queue?:{counts:Record<string,number>;heartbeat_age_seconds:number|null;failures:{id:string;message:string;updated:number}[]}};
const labels:Record<string,string>={ok:"Доступен",recent_report:"Свежий согласованный отчёт (процесс не проверен)",unverified_report:"Согласованность отчёта не подтверждена",checkpoint_unavailable:"Контрольная точка недоступна",checkpoint_mismatch:"Отчёт не соответствует контрольной точке",paused:"Пауза по отчёту",halted:"Остановлен по отчёту",error_reported:"Ошибка по отчёту",unknown:"Неизвестно",fresh:"Свежий отчёт",stale:"Устарел",invalid:"Некорректен",unavailable:"Недоступен",checkpoint:"Контрольная точка",reported:"Отчёт качества",complete_reported:"Завершён по отчёту",checksum_ok:"Контрольная сумма верна",not_integrated:"Не подключено",recent_heartbeat:"Недавний heartbeat"};
const fmt=(n:number)=>n.toLocaleString("ru-RU");
export function SystemMonitor({dataOnly=false,version}:{dataOnly?:boolean;version?:string}){
 const [s,setS]=useState<Status|null>(null);
 const [failed,setFailed]=useState(false);
 useEffect(()=>{
  let stopped=false;let timer:ReturnType<typeof setTimeout>;let c:AbortController;
  async function poll(){
   c=new AbortController();const timeout=setTimeout(()=>c.abort(),15000);
   try{const r=await fetch("/api/monitor",{signal:c.signal,cache:"no-store"});if(!r.ok)throw Error("api");const v:Status=await r.json();if(!stopped){setS(v);setFailed(false);}}
   catch{if(!stopped){setS(null);setFailed(true);}}
   finally{clearTimeout(timeout);if(!stopped)timer=setTimeout(poll,30000);}
  }
  void poll();return()=>{stopped=true;clearTimeout(timer);c?.abort();};
 },[]);
 if(!s)return <p role="status">{failed?"Мониторинг недоступен":"Получение состояния…"}</p>;
 const h=s.history;
 return <section className="panel terminal">
  {!dataOnly&&<><h2>Компоненты</h2><dl>{[["UI",s.ui],["Состояние paper по отчёту",s.engine],["Связь с OKX",s.exchange],["Отчёт paper",s.paper_report],["Контрольная точка",s.checkpoint],["Вычислительный worker",s.worker],["Telegram",s.telegram],["ИИ",s.ai]].map(([k,v])=><div className="param" key={k}><dt>{k}</dt><dd>{labels[v]??v}</dd></div>)}</dl>
  <p>Версия UI: {version??"—"} · Последнее наблюдение: {new Date(s.observed_at).toLocaleString("ru-RU")}</p>
  <p>Paper: {s.paper_timestamp?new Date(s.paper_timestamp).toLocaleString("ru-RU"):"нет отчёта"} · Остановка по риску: {s.paper_halted==null?"неизвестно":s.paper_halted?"да":"нет"} · Пауза: {s.paper_paused==null?"неизвестно":s.paper_paused?"да":"нет"} · Ошибка: {s.paper_error_present==null?"неизвестно":s.paper_error_present?"да":"нет"}</p>
  <h2>Очередь исследований</h2>{s.research_queue&&<><p>{Object.entries(s.research_queue.counts).map(([k,v])=>k+": "+v).join(" · ")||"Нет заданий"}</p><p>Возраст heartbeat: {s.research_queue.heartbeat_age_seconds?.toFixed(0)??"—"} с. Долгий расчёт может не обновлять heartbeat.</p>{s.research_queue.failures.map(f=><p key={f.id}>{f.id.slice(0,8)} · {f.message}</p>)}</>}<h2>Реестры</h2>{s.registry?<dl>{Object.entries(s.registry).map(([k,v])=><div className="param" key={k}><dt>{({combinations:"Комбинации",experiments:"Эксперименты",portfolios:"Портфели"} as Record<string,string>)[k]??k}</dt><dd>{v}</dd></div>)}</dl>:<p>Недоступны</p>}</>}
  <h2>Исторические данные · {h.bar}</h2><p>{h.start} — {h.end_exclusive} (конец не включён, UTC)</p>
  <progress max={h.expected_rows} value={h.observed_rows}/><p>{fmt(h.observed_rows)} / {fmt(h.expected_rows)} · {(100*h.observed_rows/h.expected_rows).toFixed(2)}% подтверждённого наблюдения</p>
  <p>Известно инструментов: {h.known_instruments}/14 · Завершено по отчётам: {h.reported_complete}/14. Неизвестные строки не считаются нулевой загрузкой.</p>
  <div className="table-scroll"><table><thead><tr><th>Инструмент</th><th>Свечи</th><th>Доля</th><th>Состояние</th></tr></thead><tbody>{h.items.map(x=><tr key={x.instrument}><td>{x.instrument}</td><td>{x.rows==null?"—":fmt(x.rows)}</td><td>{x.rows==null?"—":(100*x.rows/x.expected).toFixed(2)+"%"}</td><td>{labels[x.state]??x.state}</td></tr>)}</tbody></table></div>
  <p>Состояние процесса загрузки неизвестно. Наличие отчёта качества не заменяет повторную проверку содержимого CSV. Логи контейнеров и активные проверки OKX не подключены.</p>
 </section>;
}
