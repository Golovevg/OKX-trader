import React, { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { modules, route } from "./modules";
import "./style.css";
import { StrategyLibrary } from "./StrategyLibrary";
import { CombinationBuilder } from "./CombinationBuilder";
import { ExperimentLab } from "./ExperimentLab";
import { PortfolioLab } from "./PortfolioLab";
import { TradingTerminal } from "./TradingTerminal";

type Status = { ui: {state: string}; engine: {state: string}; exchange: {state: string}; data: {state: string}; trading_enabled: boolean; mode: string; version: string };

function App() {
  const [page, setPage] = useState(() => route(location.hash));
  const [status, setStatus] = useState<Status | null>(null);
  const [connected, setConnected] = useState(false);
  useEffect(() => {
    const change = () => setPage(route(location.hash));
    window.addEventListener("hashchange", change);
    return () => window.removeEventListener("hashchange", change);
  }, []);
  useEffect(() => {
    let stopped = false;
    let timer: ReturnType<typeof setTimeout>;
    let controller: AbortController;
    async function refresh() {
      controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 5000);
      try {
        const response = await fetch("/api/status", {cache: "no-store", signal: controller.signal});
        if (!response.ok) throw new Error("status");
        const value = await response.json() as Status;
        if (!stopped) { setStatus(value); setConnected(true); }
      } catch {
        if (!stopped) setConnected(false);
      } finally {
        clearTimeout(timeout);
        if (!stopped) timer = setTimeout(refresh, 10000);
      }
    }
    void refresh();
    return () => { stopped = true; clearTimeout(timer); controller?.abort(); };
  }, []);
  const selected = modules.find(m => m.id === page)!;
  return <div className="shell">
    <header><strong>OKX-trader</strong><span>Исследовательская лаборатория</span><small role="status">{connected ? "API доступен" : "Нет актуальной связи"}</small></header>
    <nav aria-label="Разделы">{modules.map(m => <a key={m.id} href={"#/" + m.id} aria-current={page === m.id ? "page" : undefined}>{m.title}</a>)}</nav>
    <main>
      <h1>{selected.title}</h1><p>{selected.description}</p>
      {page === "research" ? <ExperimentLab/> :
        page === "strategies" ? <StrategyLibrary/> :
        page === "builder" ? <CombinationBuilder/> :
        page === "portfolio" ? <PortfolioLab/> :
        page === "trading" ? <TradingTerminal/> :
        page === "system" ? <section className="panel"><h2>Состояние компонентов</h2><dl>{[["Веб-API", connected && status?.ui.state === "ok" ? "Доступен" : "Неизвестно"],["Торговое ядро","Неизвестно"],["OKX","Неизвестно"],["Данные","Неизвестно"],["Версия интерфейса",connected ? status?.version ?? "—" : "—"]].map(([key,value]) => <React.Fragment key={key}><dt>{key}</dt><dd>{value}</dd></React.Fragment>)}</dl></section> :
        <section className="panel"><h2>Модуль в разработке</h2><p>Функциональный API этого раздела ещё не подключён.</p></section>}
    </main>
    <footer>Режим исследования · Торговые команды отсутствуют · UI.06</footer>
  </div>;
}
createRoot(document.getElementById("root")!).render(<App/>);
