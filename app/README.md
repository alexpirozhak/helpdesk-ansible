# helpdesk — Python-застосунок

Інформаційна система обліку заявок технічної підтримки (FastAPI + SQLAlchemy + PostgreSQL).

Локальний запуск для розробки (SQLite):

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
helpdesk-admin init-db && helpdesk-admin seed --count 20
uvicorn helpdesk.main:app --reload
```

Тести та лінтер:

```bash
pytest --cov
ruff check .
```

Конфігурація — через змінні середовища: `HELPDESK_DATABASE_URL`, `HELPDESK_ENV`,
`HELPDESK_GIT_SHA`, `HELPDESK_INSTANCE`.
