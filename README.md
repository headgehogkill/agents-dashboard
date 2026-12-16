# Agents Dashboard

Локальная модульная панель для запуска агентов и просмотра результатов. Первый адаптер запускает PowerShell-сценарий `scripts/digest.ps1`, формирующий утренние и вечерние сводки Todoist.

## Возможности

- запуск утренней или вечерней сводки через браузер;
- очередь и статусы `queued`, `running`, `completed`, `failed`, `cancelled`;
- история последних 50 запусков в SQLite;
- просмотр Markdown и скачивание файлов результата;
- типизированные блоки для таблиц, изображений, файлов, метрик и специализированных представлений;
- JSON Schema результата для подключения новых агентов;
- завершение дерева процессов агента через Windows Job Object;
- защита локального API по Host, Origin и Sec-Fetch-Site.

## Технологии

- Backend: Python 3.12+, FastAPI, SQLite.
- Frontend: React, TypeScript, Vite.
- Агент: Windows PowerShell 5.1+, Todoist API.

## Быстрый запуск

Требуются Windows, Python 3.12+, Node.js 20+ и Windows PowerShell.

1. Создайте локальную конфигурацию:

```bat
copy conf.env.example conf.env
```

2. Заполните `TODOIST_API_TOKEN` в `conf.env`. Файл содержит секреты и не должен попадать в Git.

3. Установите зависимости и соберите интерфейс:

```bat
cd dashboard
setup.cmd
```

4. Запустите сервер:

```bat
start.cmd
```

Откройте http://127.0.0.1:8000.

Без заполненного Todoist-токена сайт и API доступны, но запуск сводки завершится с понятной ошибкой конфигурации.

## Проверки

```bat
cd dashboard\backend
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest
cd ..\..
npm.cmd --prefix dashboard\frontend run build
```

## Структура

```text
dashboard/
├── backend/app/          # API, SQLite, очередь и запуск процессов
├── backend/tests/        # Автоматические проверки
├── contracts/            # JSON Schema результата агента
├── docs/                 # Архитектура и контракт
└── frontend/src/         # React-интерфейс и рендереры результатов
scripts/
├── digest.ps1            # Существующий агент сводок Todoist
└── lib/                  # Конфигурация, HTTP и Todoist API
```

Дополнительные сведения:

- `dashboard/README.md` — запуск и режим разработки;
- `dashboard/docs/architecture.md` — архитектура, безопасность и добавление агентов;
- `dashboard/docs/result-contract.md` — формат результатов.

## Безопасность данных

В репозиторий не включаются:

- `conf.env` и любые API-токены;
- локальная база `dashboard/data`;
- отчёты и личные данные;
- `node_modules`, Python virtualenv и собранный frontend.

Текущая версия предназначена только для `127.0.0.1`. Публикация сайта в интернет требует отдельной реализации авторизации, HTTPS, CSRF-защиты, аудита, ограничений запросов, выделенного worker и PostgreSQL.
