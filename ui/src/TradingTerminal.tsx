import {useEffect,useState} from "react";
type Snapshot={state:string;timestamp:number|null;age_seconds:number|null;account:Record<string,string>|null;positions:{instrument:string;quantity:string}[]|null;audit:{order_id:string;reason:string}[]|null;fills:{order_id:string;instrument:string;side:number;quantity:string;price:string;fee:string;timestamp_ms:number}[]|null;equity_history:{timestamp:number;equity:string;peak:string}[]|null;halted:boolean|null;error_present:boolean|null;checkpoint_state:string};
const labels:Record<string,string>={equity:"Капитал",free_margin:"Свободная маржа",used_margin:"Занятая маржа",realized:"Реализованный PnL",unrealized:"Нереализованный PnL",fees:"Комиссии",cash_adjustments:"Корректировки",capital:"Начальный капитал",margin:"Маржа"};
export function TradingTerminal(){
 const [s,setS]=useState<Snapshot|null>(null);
 const [failed,setFailed]=useState(false);
 useEffect(()=>{
  let stopped=false;let timer:ReturnType<typeof setTimeout>;let c:AbortController;
  async function poll(){
   c=new AbortController();const timeout=setTimeout(()=>c.abort(),5000);
   try{const r=await fetch("/api/terminal",{signal:c.signal,cache:"no-store"});if(!r.ok)throw Error("api");const v:Snapshot=await r.json();if(!stopped){setS(v);setFailed(false);}}
   catch{if(!stopped){setS(null);setFailed(true);}}
   finally{clearTimeout(timeout);if(!stopped)timer=setTimeout(poll,10000);}
  }
  void poll();return()=>{stopped=true;clearTimeout(timer);c?.abort();};
 },[]);
 const state=s?.state??"unknown";
 const history=s?.equity_history??[];
 const values=history.map(x=>Number(x.equity));
 const lo=Math.min(...values),hi=Math.max(...values);
 const chart=values.length>1&&values.every(Number.isFinite);
 return <section className="panel terminal">
  <h2>Paper · Только чтение</h2>
  <p role="status">{failed?"API недоступен":({fresh:"Свежий отчёт (не подтверждает работу процесса)",stale:"Устаревший отчёт",invalid:"Некорректный отчёт",unknown:"Нет подтверждённых данных"} as Record<string,string>)[state]??"Неизвестно"}</p>
  <p>Последний отчёт: {s?.timestamp?new Date(s.timestamp).toLocaleString("ru-RU"):"—"} · {s?.age_seconds==null?"—":Math.round(s.age_seconds)+" с назад"}</p>
  <p>Остановка по риску в отчёте: {s?.halted==null?"Неизвестно":s.halted?"Да":"Нет"} · Пауза входов: неизвестно · Ошибка: {s?.error_present==null?"Неизвестно":s.error_present?"Да":"Нет"}</p>
  <h2>Счёт (USDT)</h2>{s?.account?<dl>{Object.entries(s.account).map(([k,v])=><div className="param" key={k}><dt>{labels[k]??k}</dt><dd>{v}</dd></div>)}</dl>:<p>Нет данных</p>}
  <h2>История капитала</h2>{chart?<><svg viewBox="0 0 600 140" role="img" aria-label="История капитала paper-счёта"><polyline fill="none" stroke="#60a5fa" strokeWidth="2" points={values.map((v,i)=>[i*600/(values.length-1),130-(v-lo)/(hi-lo||1)*120].join(",")).join(" ")}/></svg><p>{lo.toFixed(2)} – {hi.toFixed(2)} USDT · {values.length} наблюдений</p></>:<p>Недостаточно наблюдений</p>}
  <h2>Позиции из отчёта</h2>{s?.positions?<div className="table-scroll"><table><thead><tr><th>Инструмент</th><th>Количество (базовый актив)</th></tr></thead><tbody>{s.positions.map(p=><tr key={p.instrument}><td>{p.instrument}</td><td>{p.quantity}</td></tr>)}</tbody></table>{!s.positions.length&&<p>В отчёте нет открытых позиций</p>}</div>:<p>Неизвестно</p>}
  <h2>Исполнения из контрольной точки</h2><p>Контрольная точка: {s?.checkpoint_state==="checksum_ok"?"Контрольная сумма верна":s?.checkpoint_state==="invalid"?"Повреждена":"Недоступна"}. Снимок независим от отчёта.</p>
  {s?.fills?<div className="table-scroll"><table><thead><tr>{["Время","Инструмент","Сторона","Количество","Цена","Комиссия"].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{[...s.fills].reverse().map(f=><tr key={f.order_id+":"+f.timestamp_ms}><td>{new Date(f.timestamp_ms).toLocaleString("ru-RU")}</td><td>{f.instrument}</td><td>{f.side===1?"Покупка":"Продажа"}</td><td>{f.quantity}</td><td>{f.price}</td><td>{f.fee}</td></tr>)}</tbody></table>{!s.fills.length&&<p>Нет исполнений в контрольной точке</p>}</div>:<p>Неизвестно</p>}
  <h2>Журнал решений сканера</h2>{s?.audit?<div className="table-scroll"><table><thead><tr><th>Идентификатор</th><th>Причина</th></tr></thead><tbody>{[...s.audit].reverse().map((a,i)=><tr key={i}><td>{a.order_id}</td><td>{a.reason}</td></tr>)}</tbody></table>{!s.audit.length&&<p>Нет записей в отчёте</p>}</div>:<p>Неизвестно</p>}
  <p>Demo и Live не подключены. Управление ордерами, входами и остановкой через этот интерфейс отсутствует.</p>
 </section>;
}
