import {useEffect,useState} from "react";
const markets=["SPOT","MARGIN","SWAP","FUTURES"] as const;
type Market=typeof markets[number];
type Row={enabled:boolean;weight_pct:string|null;leverage:string|null};
type Draft={revision:number;mode:"paper"|"demo"|"live"|null;capital:string|null;reserve_pct:string|null;risk_pct:string|null;drawdown_pct:string|null;markets:Record<Market,Row>};
type Result={draft:Draft;allocation_complete:boolean;approved:boolean;trading_enabled:boolean};
const names={SPOT:"Спот без плеча",MARGIN:"Маржинальный спот",SWAP:"Бессрочные фьючерсы",FUTURES:"Срочные фьючерсы"};
export function TradingSettings(){
 const [draft,setDraft]=useState<Draft|null>(null);
 const [saved,setSaved]=useState<Result|null>(null);
 const [busy,setBusy]=useState(false);
 const [message,setMessage]=useState("");
 const [dirty,setDirty]=useState(false);
 async function load(){setBusy(true);try{const r=await fetch("/api/trading/config",{cache:"no-store"});if(!r.ok)throw Error();const v:Result=await r.json();setDraft(v.draft);setSaved(v);setDirty(false);setMessage("");}catch{setMessage("Не удалось загрузить настройки.");}finally{setBusy(false);}}
 useEffect(()=>{void load();},[]);
 async function save(){if(!draft)return;setBusy(true);try{const r=await fetch("/api/trading/config",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(draft)});if(!r.ok){setMessage(r.status===409?"Конфигурация изменилась. Перезагрузите её.":"Проверьте значения и распределение.");return;}const v:Result=await r.json();setDraft(v.draft);setSaved(v);setDirty(false);setMessage("Черновик сохранён. Торговля заблокирована.");}catch{setMessage("Ошибка сохранения.");}finally{setBusy(false);}}
 if(!draft)return <section className="panel"><h2>Торговая конфигурация</h2><p>{message||"Загрузка..."}</p><button disabled={busy} onClick={()=>void load()}>Повторить</button></section>;
 function update<K extends keyof Draft>(k:K,v:Draft[K]){setDraft(d=>d?{...d,[k]:v}:d);setDirty(true);}
 function row(m:Market,v:Partial<Row>){setDraft(d=>d?{...d,markets:{...d.markets,[m]:{...d.markets[m],...v}}}:d);setDirty(true);}
 const total=markets.reduce((a,m)=>a+Number(draft.markets[m].weight_pct||0),Number(draft.reserve_pct||0));
 return <section className="panel library builder">
 <h2>Торговая конфигурация</h2><p>Только черновик. Сохранение не запускает двигатель и не разрешает сделки.</p>
 <p>Ревизия {draft.revision} · {dirty?"Несохранённые изменения":saved?.allocation_complete?"Распределение заполнено":"Распределение не утверждено"} · Исполнение заблокировано</p>
 <label>Целевой режим<select disabled={busy} value={draft.mode??""} onChange={e=>update("mode",(e.target.value||null) as Draft["mode"])}><option value="">Не выбран</option><option value="paper">Paper</option><option value="demo">Demo</option><option value="live">Live (только черновик)</option></select></label>
 {([["capital","Капитал, USDT"],["reserve_pct","Резерв, %"],["risk_pct","Риск на сделку, %"],["drawdown_pct","Предельная просадка, %"]] as const).map(([k,label])=><label key={k}>{label}<input disabled={busy} type="number" step="any" min="0" value={draft[k]??""} onChange={e=>update(k,e.target.value||null)}/></label>)}
 {markets.map(m=><fieldset key={m}><legend>{m} — {names[m]}</legend><label><input disabled={busy} type="checkbox" checked={draft.markets[m].enabled} onChange={e=>row(m,e.target.checked?{enabled:true}:{enabled:false,weight_pct:null,leverage:null})}/> Планируется использование</label><label>Доля капитала, %<input disabled={busy||!draft.markets[m].enabled} type="number" min="0" max="100" step="0.0001" value={draft.markets[m].weight_pct??""} onChange={e=>row(m,{weight_pct:e.target.value||null})}/></label>{!draft.markets[m].enabled&&<button disabled={busy} onClick={()=>row(m,{weight_pct:"0"})}>Явно исключить (0%)</button>}<label>Плечо<input disabled={busy||!draft.markets[m].enabled} type="number" min="1" max={m==="SPOT"?1:10} step="any" value={draft.markets[m].leverage??""} onChange={e=>row(m,{leverage:e.target.value||null})}/></label></fieldset>)}
 <p>Введено с резервом: {total.toFixed(4)}% · {total>100?"Превышение лимита":"Полная конфигурация требует ровно 100%"}</p>
 <button disabled={busy||!dirty||total>100} onClick={()=>void save()}>Сохранить черновик</button><button disabled={busy} onClick={()=>void load()}>Перезагрузить сохранённое</button><p role="status">{message}</p>
 </section>;
}
