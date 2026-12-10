# UI.01–07 — оболочка, каталог и конструктор
Русскоязычный интерфейс React + TypeScript и FastAPI. Отдельный Compose-проект, без доступа к торговым ключам, базе или Docker socket.
Состояние независимых компонентов неизвестно до интеграции. Каталог четырёх стратегий читает параметры и SHA-256 исходника из strategies.py. Конструктор сохраняет неизменяемые исследовательские черновики в отдельный Docker volume ui_state. Исполнение базовых комбинаций подключено; вложенные правила и фильтры ещё нет. Лаборатория сохраняет неизменяемые планы экспериментов, связанные с версиями стратегий и комбинаций. Walk-forward и сохранение результатов подключены. Портфели сохраняют распределение капитала и резерв, привязанные к снимкам стратегий и комбинаций; оптимизация и проверка совокупного риска ещё не подключены. Терминал читает report.json, state.json и equity_history.json из paper_state только для наблюдения. Отчёт старше 120 секунд помечается устаревшим; состояние процесса и пауза входов не выводятся из файлов. Контрольные точки проверяются по SHA-256, не восстанавливаются.
На Mac mini из корня репозитория:
```sh
mkdir -p workspace/paper_state workspace/data/history_2y workspace/research_inputs
docker compose -f ui/compose.yaml --profile ui build
docker compose -f ui/compose.yaml --profile ui up -d ui
curl http://127.0.0.1:8766/api/status
```
Доступ: http://127.0.0.1:8766. Для удалённого доступа использовать SSH-туннель, не публиковать порт в интернет.
Локальные тесты backend (после установки требований и httpx): PYTHONPATH=.:ui python -m unittest discover -s ui -v.
Frontend: npm install && npm run build. Lockfile предстоит зафиксировать после установки зависимостей.
Мониторинг читает контрольные точки истории 14 инструментов в режиме SQLite read-only и показывает наблюдаемые строки, отдельно от факта завершения по отчёту качества. Состояние процессов, Telegram и ИИ не подтверждается. Существующий Compose-проект не изменён. UI не исполняет сделки.

Для Mac M1: `OKX_UI_PLATFORM=linux/arm64 docker compose -f ui/compose.yaml --profile ui build` и аналогично `up -d ui`. CI проверяет ядро, API, TypeScript и отдельные контейнеры AMD64/ARM64 без торговли.

## Offline research worker
Create workspace/research_inputs before starting UI. Place scenario.json with instruments mapping (same item schema as research_cli.py manifest: spec, candles, funding/calendar or borrow_per_bar). All paths must be relative to that directory. Candles must contain exactly the pre-holdout range, not the full two-year dataset. No default fees or borrow. Start worker explicitly: docker compose -f ui/compose.yaml --profile ui --profile worker up -d ui worker. Worker has no network; one instrument and one risk per queued job. First out-of-sample fold begins at validation_start; 30-day complete folds only. Results stored in ui_state. A crash marks running job interrupted on worker restart. AND/OR/weighted combinations run offline. Batch submission creates one independent job per risk, maximum 140 pending/running/cancelling jobs. Each job selects among strategy/timeframe candidates within training folds; it is not an exhaustive independent parameter-grid comparison. HOLD preserves previous target and stop distance on unresolved directional conflict, not a guarantee of maintaining a filled position after stops.

Parameter grids: optional parameter_grid maps strategy to parameter axes {start,end,step}; Cartesian expansion is capped at 64 candidates/job, rejects invalid relationships, uses training folds only. UI edits one axis for a selected strategy; API supports multiple axes. E2E synthetic flat prices test all three modes, five risk jobs and a three-candidate grid. No profitability claim.

R.04–05: submit instrument × risk jobs (14×5=70), sequential worker, progress at candidate/fold boundaries, cancel queued immediately or running cooperatively at next checkpoint. Retry creates a new job with the same manifest, starts from scratch. Recovery marks interrupted jobs; no checkpoint resume. Per-job event history. Separate instrument simulations do not measure joint portfolio risk. Real-data throughput unbenchmarked.

R.06: from repository root run python history_import.py --archive workspace/data/history_2y --instrument BTC-USDT --start 2024-12-09 --end 2026-01-01 --out workspace/research_inputs/BTC-USDT_preholdout.csv. Repeat for selected instruments. CSV must already exist; export checks exact requested coverage and does not modify archive. Reference exported file in scenario.json; funding/calendar and cost specifications remain explicit operator inputs. R.07: comparison groups require matching instrument, input hashes, settings, costs, code and period; risk can differ. Rank only positive, non-halted scenarios with trades and within drawdown limit; this is validation, not holdout. Older results lacking metrics require rerun.
