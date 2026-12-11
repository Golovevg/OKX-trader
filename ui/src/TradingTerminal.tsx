import {useEffect,useState,useRef} from "react";
type Snapshot={state:string;timestamp:number|null;age_seconds:number|null;account:Record<string,string>|null;positions:{instrument:string;quantity:string}[]|null;audit:{order_id:string;reason:string}[]|null;fills:{order_id:string;instrument:string;side:number;quantity:string;price:string;fee:string;timestamp_ms:number}[]|null;equity_history:{timestamp:number;equity:string;peak:string}[]|null;halted:boolean|null;paused?:boolean|null;error_present:boolean|null;checkpoint_state:string;checkpoint_match?:boolean|null};
const labels:Record<string,string>={equity:"Капитал",free_margin:"Свободная маржа",used_margin:"Занятая маржа",realized:"Реализованный PnL",unrealized:"Нереализованный PnL",fees:"Комиссии",cash_adjustments:"Корректировки",capital:"Начальный капитал",margin:"Маржа"};
type Control={paused:boolean|null;halted:boolean|null;available:boolean;flat?:boolean;worker_alive?:boolean;shutdown_requested?:boolean;launch_supported?:boolean};
function paperState(v:unknown):v is Control & {mode:"offline_paper";live_trading:false}{
 if(!v||typeof v!=="object")return false;
 const s=v as Record<string,unknown>;
 return s.mode==="offline_paper"&&s.live_trading===false&&["paused","halted","flat","worker_alive","shutdown_requested"].every(k=>typeof s[k]==="boolean");
}
function readControl(v:unknown,mode:string):Control|null{
 if(!v||typeof v!=="object")return null;
 const s=v as Record<string,unknown>;
 if(mode==="paper"&&s.available===true&&paperState(s))return s as unknown as Control;
 if(s.available===false&&s.mode===(mode==="paper"?"offline_paper":mode)&&s.live_trading===false&&s.paused===null&&s.halted===null)
  return {available:false,paused:null,halted:null,launch_supported:mode==="paper"&&s.launch_supported===true};
 return null;
}
export function TradingTerminal(){
 const [s,setS]=useState<Snapshot|null>(null);
 const [failed,setFailed]=useState(false);
 const [demo,setDemo]=useState<{total_equity_usd:string;position_records:number;pending_order_records:number;observed_at:string}|null>(null);
 const [demoBusy,setDemoBusy]=useState(false);
 async function observeDemo(){
  setDemoBusy(true);setDemo(null);
  try{const r=await fetch('/api/engine/demo/account',{headers:{'X-Paper-Control':'1'},cache:'no-store',signal:AbortSignal.timeout(25000)});if(!r.ok)throw Error();const v=await r.json();if(v.mode!=='demo'||v.read_connected!==true||v.live_trading!==false||v.execution_available!==false)throw Error();setDemo(v);}catch{setDemo(null);}finally{setDemoBusy(false);}
 }
 const [mode,setMode]=useState<'paper'|'demo'|'live'>('paper');
 const [control,setControl]=useState<Control|null>(null);
 const generation=useRef(0);
 const commandPending=useRef(false);
 const [busy,setBusy]=useState(false);
 const [message,setMessage]=useState('');
 async function command(action:string){
  if(mode!=='paper'||commandPending.current)return;
  if(!window.confirm('Paper: '+action+'? Реальные сделки не выполняются.'))return;
  commandPending.current=true;generation.current++;setBusy(true);setControl(null);
  try{const r=await fetch('/api/engine/'+mode+'/control/'+action,{method:'POST',headers:{'X-Paper-Control':'1'},signal:AbortSignal.timeout(6000)});if(!r.ok)throw Error();const result=await r.json();
   if(action==='launch'){
    if(result?.mode!=='offline_paper'||result.live_trading!==false||result.launch_requested!==true||result.available!==false)throw Error();
   }else{
    if(!paperState(result))throw Error();
    if(action==='start'&&(result.paused!==false||result.halted!==false||result.shutdown_requested!==false)
       ||action==='pause'&&result.paused!==true
       ||action==='emergency'&&(result.halted!==true||result.paused!==true)
       ||action==='shutdown'&&result.shutdown_requested!==true)throw Error();
   }
   setControl(action==='launch'?null:{...result,available:true});setMessage(action==='launch'?'Запуск запрошен. Ожидается подтверждение управляющего API.':action==='shutdown'?'Запрос завершения принят; остановка процесса ещё не подтверждена.':'Команда подтверждена движком');}catch{setMessage('Результат не подтверждён. Проверьте состояние перед повтором.');}finally{generation.current++;commandPending.current=false;setBusy(false);}
 }
 useEffect(()=>{
  let stopped=false;let timer:ReturnType<typeof setTimeout>;let c:AbortController;
  async function poll(){
   const epoch=generation.current;
   c=new AbortController();const timeout=setTimeout(()=>c.abort(),5000);
   try{if(mode==='paper'){const r=await fetch("/api/terminal",{signal:c.signal,cache:"no-store"});if(!r.ok)throw Error("api");const v:Snapshot=await r.json();if(!stopped){setS(v);setFailed(false);}}
   else if(!stopped){setS(null);setFailed(false);}
   try{const r=await fetch('/api/engine/'+mode+'/control',{cache:'no-store',signal:c.signal});const value=r.ok?readControl(await r.json(),mode):null;if(!stopped&&!commandPending.current&&epoch===generation.current)setControl(value);}catch{if(!stopped&&!commandPending.current&&epoch===generation.current)setControl(null);}}
   catch{if(!stopped){setS(null);setFailed(true);if(!commandPending.current&&epoch===generation.current)setControl(null);}}
   finally{clearTimeout(timeout);if(!stopped)timer=setTimeout(poll,10000);}
  }
  void poll();return()=>{stopped=true;clearTimeout(timer);c?.abort();};
 },[mode]);
 const state=s?.state??"unknown";
 const history=s?.equity_history??[];
 const values=history.map(x=>Number(x.equity));
 const lo=Math.min(...values),hi=Math.max(...values);
 const chart=values.length>1&&values.every(Number.isFinite);
 return <section className="panel terminal">
  <h2>Торговый контур</h2>
  <label>Режим<select value={mode} disabled={busy||demoBusy} onChange={e=>{generation.current++;setControl(null);setS(null);setDemo(null);setMessage('');setMode(e.target.value as typeof mode);}}><option value="paper">Paper</option><option value="demo">Demo</option><option value="live">Live</option></select></label>
  {mode==='demo'&&<section><button disabled={demoBusy} onClick={()=>void observeDemo()}>Обновить состояние Demo-счёта</button><p>{demoBusy?'Запрос к OKX…':demo?'Получено наблюдение; сверка и исполнение не подтверждены.':'Нет подтверждённых данных Demo'}</p>{demo&&<dl><dt>Капитал (USD)</dt><dd>{demo.total_equity_usd}</dd><dt>Записей позиций</dt><dd>{demo.position_records}</dd><dt>Записей активных ордеров</dt><dd>{demo.pending_order_records}</dd><dt>Время наблюдения</dt><dd>{new Date(demo.observed_at).toLocaleString('ru-RU')}</dd></dl>}</section>}
  {mode!=='paper'&&<p role="status">Адаптер исполнения не подключён. Команды заблокированы; данные Paper не отображаются.</p>}
  <p>{control?.available?'Связь с управляющим API подтверждена':'Управляющий API недоступен'}</p>
  <p>{control?.available?`Рабочий поток: ${control.worker_alive?'активен':'не подтверждён'} · Пауза: ${control.paused?'да':'нет'} · Остановка: ${control.halted?'да':'нет'}`:''}</p>
  <button disabled={busy||mode!=='paper'||!control?.launch_supported||control.available} onClick={()=>void command('launch')}>Запустить процесс</button>
  <button disabled={busy||mode!=='paper'||!control?.available||control.halted||!control.paused||control.shutdown_requested||!control.worker_alive} onClick={()=>void command('start')}>Разрешить входы</button> <button disabled={busy||mode!=='paper'||!control?.available} onClick={()=>void command('pause')}>Пауза</button> <button disabled={busy||mode!=='paper'||!control?.available} onClick={()=>void command('emergency')}>Аварийная остановка</button>
  <button disabled={busy||mode!=='paper'||!control?.available||!control.paused||!control.flat||control.shutdown_requested} onClick={()=>void command('shutdown')}>Завершить процесс</button>
  <p role="status">{message}</p>
  <p role="status">{failed?"API недоступен":({fresh:"Свежий отчёт (не подтверждает работу процесса)",stale:"Устаревший отчёт",invalid:"Некорректный отчёт",unknown:"Нет подтверждённых данных"} as Record<string,string>)[state]??"Неизвестно"}</p>
  <p>Последний отчёт: {s?.timestamp?new Date(s.timestamp).toLocaleString("ru-RU"):"—"} · {s?.age_seconds==null?"—":Math.round(s.age_seconds)+" с назад"}</p>
  <p>Остановка по риску в отчёте: {s?.halted==null?"Неизвестно":s.halted?"Да":"Нет"} · Пауза входов: {s?.paused==null?'неизвестно':s.paused?'да':'нет'} · Ошибка: {s?.error_present==null?"Неизвестно":s.error_present?"Да":"Нет"}</p>
  <h2>Счёт (USDT)</h2>{s?.account?<dl>{Object.entries(s.account).map(([k,v])=><div className="param" key={k}><dt>{labels[k]??k}</dt><dd>{v}</dd></div>)}</dl>:<p>Нет данных</p>}
  <h2>История капитала</h2>{chart?<><svg viewBox="0 0 600 140" role="img" aria-label="История капитала paper-счёта"><polyline fill="none" stroke="#60a5fa" strokeWidth="2" points={values.map((v,i)=>[i*600/(values.length-1),130-(v-lo)/(hi-lo||1)*120].join(",")).join(" ")}/></svg><p>{lo.toFixed(2)} – {hi.toFixed(2)} USDT · {values.length} наблюдений</p></>:<p>Недостаточно наблюдений</p>}
  <h2>Позиции из отчёта</h2>{s?.positions?<div className="table-scroll"><table><thead><tr><th>Инструмент</th><th>Количество (базовый актив)</th></tr></thead><tbody>{s.positions.map(p=><tr key={p.instrument}><td>{p.instrument}</td><td>{p.quantity}</td></tr>)}</tbody></table>{!s.positions.length&&<p>В отчёте нет открытых позиций</p>}</div>:<p>Неизвестно</p>}
  <h2>Последние исполнения</h2><p>Контрольная точка: {s?.checkpoint_state==="checksum_ok"?"Контрольная сумма верна":s?.checkpoint_state==="invalid"?"Повреждена":"Недоступна"}. Исполнения из отчёта либо из контрольной точки при отсутствии отчёта.</p>{s?.checkpoint_match===false?<p role="alert">Отчёт не соответствует текущей контрольной точке; данные могут быть устаревшими.</p>:s?.checkpoint_match===true?<p>Отчёт соответствует контрольной точке.</p>:<p>Связь отчёта с контрольной точкой не подтверждена.</p>}
  {s?.fills?<div className="table-scroll"><table><thead><tr>{["Время","Инструмент","Сторона","Количество","Цена","Комиссия"].map(x=><th key={x}>{x}</th>)}</tr></thead><tbody>{[...s.fills].reverse().map(f=><tr key={f.order_id+":"+f.timestamp_ms}><td>{new Date(f.timestamp_ms).toLocaleString("ru-RU")}</td><td>{f.instrument}</td><td>{f.side===1?"Покупка":"Продажа"}</td><td>{f.quantity}</td><td>{f.price}</td><td>{f.fee}</td></tr>)}</tbody></table>{!s.fills.length&&<p>Нет исполнений в доступном снимке</p>}</div>:<p>Неизвестно</p>}
  <h2>Журнал решений сканера</h2>{s?.audit?<div className="table-scroll"><table><thead><tr><th>Идентификатор</th><th>Причина</th></tr></thead><tbody>{[...s.audit].reverse().map((a,i)=><tr key={i}><td>{a.order_id}</td><td>{a.reason}</td></tr>)}</tbody></table>{!s.audit.length&&<p>Нет записей в отчёте</p>}</div>:<p>Неизвестно</p>}
  <p>Исполнение Demo и Live не подключено. Управление только существующим локальным paper-процессом. Запуск процесса требует предварительной настройки локального размещения оператором.</p>
 </section>;
}
