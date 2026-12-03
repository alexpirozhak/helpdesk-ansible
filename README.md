# HelpDesk + Ansible: розгортання Python-ІС без простою

[![CI/CD](https://github.com/alexpirozhak/helpdesk-ansible/actions/workflows/ci.yml/badge.svg)](https://github.com/alexpirozhak/helpdesk-ansible/actions/workflows/ci.yml)

Курсова робота з дисципліни «Розгортання інформаційних систем»
(НУ «Львівська політехніка», група РІ-41, Пірожак Олександр).
Тема: **«Розгортання інформаційної системи створеної засобами Python з використанням інструменту Ansible»**.

Що всередині:

| Каталог | Вміст |
|---|---|
| `app/` | Python-застосунок «HelpDesk» (FastAPI, SQLAlchemy, PostgreSQL) і 27 тестів |
| `ansible/` | Інвентар, 7 ролей, сценарії `site.yml`, `deploy.yml`, `rollback.yml`, `verify.yml` |
| `lab/` | Тестовий стенд: 5 серверів Ubuntu 24.04 у Docker (systemd + SSH) |
| `scripts/` | Генератор навантаження, генератор дашбордів Grafana, знімки екрана |
| `.github/workflows/ci.yml` | Конвеєр CI/CD (тести → збірка → перевірка Ansible → інтеграційне розгортання → CD) |
| `docs/` | Пояснювальна записка (.docx) та інструкція для захисту |

```
            ┌────────────┐      ┌──────────┐
 браузер ──►│ lb (Nginx) │──┬──►│  app1    │──┐
            └────────────┘  │   └──────────┘  ├──► db (PostgreSQL 16)
                            └──►┌──────────┐  │
                                │  app2    │──┘
                                └──────────┘
 mon: Prometheus + Grafana опитують усі сервери;  Ansible керує всім через SSH
```

## Швидкий старт

Потрібно: Docker Desktop, Python 3.10+, Git, make.

```bash
git clone https://github.com/alexpirozhak/helpdesk-ansible.git && cd helpdesk-ansible
make setup && source .venv/bin/activate   # Ansible, ansible-lint, колекції, пароль Vault
make lab-up                               # 5 серверів у Docker
make deploy-all                           # повне розгортання (2–4 хв)
make verify                               # smoke-тести
```

| Сервіс | Адреса | Доступ |
|---|---|---|
| Застосунок | http://127.0.0.1:8080 | — |
| API (Swagger) | http://127.0.0.1:8080/docs | — |
| Grafana | http://127.0.0.1:3000 | admin / Ris41-Grafana-2026 |
| Prometheus | http://127.0.0.1:9090 | — |

Сторінки працюють лише поки стенд запущений на вашому комп'ютері (127.0.0.1 — це локальна адреса).
Призупинити / запустити стенд без втрати даних: `make lab-stop` / `make lab-start`.

Інші команди: `make help`. Оновлення без простою: `make deploy`, відкат: `make rollback`,
навантаження для графіків: `make load`, перевірка ідемпотентності: `make idempotency`.

Детальна інструкція (у тому числі сценарій демонстрації на захисті) — [docs/ІНСТРУКЦІЯ_ЗАХИСТ.md](docs/ІНСТРУКЦІЯ_ЗАХИСТ.md).

> Пароль Ansible Vault `helpdesk-lab-2026` і паролі в `vault.yml` призначені лише для лабораторного стенда.
