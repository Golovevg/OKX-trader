# UI.01–02 — оболочка и каталог
Русскоязычный интерфейс React + TypeScript и FastAPI. Отдельный Compose-проект, без доступа к торговым ключам, базе или Docker socket.
Состояние независимых компонентов неизвестно до интеграции. Каталог четырёх стратегий читает параметры и SHA-256 исходника из strategies.py. Остальные разделы, кроме статуса, пока заглушки.
На Mac mini из корня репозитория:
```sh
docker compose -f ui/compose.yaml --profile ui build
docker compose -f ui/compose.yaml --profile ui up -d ui
curl http://127.0.0.1:8766/api/status
```
Доступ: http://127.0.0.1:8766. Для удалённого доступа использовать SSH-туннель, не публиковать порт в интернет.
Локальные тесты backend (после установки требований и httpx): PYTHONPATH=.:ui python -m unittest discover -s ui -v.
Frontend: npm install && npm run build. Lockfile предстоит зафиксировать после установки зависимостей.
Существующий Compose-проект не изменён. UI не исполняет сделки.
