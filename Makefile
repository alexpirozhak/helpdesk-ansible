# Основні команди проєкту. Виконувати з кореня репозиторію.
# Довідка: make help

SHELL := /bin/bash
ANSIBLE_DIR := ansible
VENV := .venv
PY := $(VENV)/bin/python
LAB_VAULT_PASSWORD := helpdesk-lab-2026

.PHONY: help setup vault-pass lab-up lab-down lab-stop lab-start ping deploy-all deploy rollback verify \
        idempotency load lint test ci dashboards status logs clean

help: ## Показати список команд
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-14s\033[0m %s\n", $$1, $$2}'

setup: vault-pass ## Встановити Ansible, лінтери та залежності застосунку у .venv
	python3 -m venv $(VENV)
	$(VENV)/bin/pip install -q --upgrade pip
	$(VENV)/bin/pip install -q "ansible-core>=2.16" ansible-lint certifi -e "app[dev]"
	# SSL_CERT_FILE: Python з python.org на macOS не має кореневих сертифікатів за замовчуванням
	SSL_CERT_FILE="$$($(PY) -m certifi)" $(VENV)/bin/ansible-galaxy collection install -r $(ANSIBLE_DIR)/requirements.yml
	@echo "Готово. Активуйте середовище: source $(VENV)/bin/activate"

vault-pass: ## Створити файл пароля Ansible Vault для лабораторного середовища
	@test -f $(ANSIBLE_DIR)/.vault_pass || (echo "$(LAB_VAULT_PASSWORD)" > $(ANSIBLE_DIR)/.vault_pass && chmod 600 $(ANSIBLE_DIR)/.vault_pass && echo "Створено $(ANSIBLE_DIR)/.vault_pass")

lab-up: ## Підняти лабораторний стенд (5 серверів у Docker)
	./lab/up.sh

lab-stop: ## Призупинити стенд без втрати даних (можна вимикати комп'ютер)
	cd lab && docker compose stop

lab-start: ## Запустити призупинений стенд (усі сервіси піднімаються самі)
	cd lab && docker compose start

lab-down: ## ВИДАЛИТИ стенд разом з усіма даними (БД, метрики); потім потрібні lab-up і deploy-all
	./lab/down.sh

ping: vault-pass ## Перевірити SSH-доступ Ansible до всіх серверів
	cd $(ANSIBLE_DIR) && ansible all -m ping

deploy-all: vault-pass ## Повне розгортання інфраструктури та застосунку (site.yml)
	cd $(ANSIBLE_DIR) && ansible-playbook site.yml

deploy: vault-pass ## Оновити лише застосунок (rolling update, deploy.yml)
	cd $(ANSIBLE_DIR) && ansible-playbook deploy.yml

rollback: vault-pass ## Відкотити застосунок на попередній реліз
	cd $(ANSIBLE_DIR) && ansible-playbook rollback.yml

verify: vault-pass ## Smoke-тести розгорнутої системи
	cd $(ANSIBLE_DIR) && ansible-playbook verify.yml

idempotency: vault-pass ## Перевірити ідемпотентність (повторний запуск без змін на серверах)
	cd $(ANSIBLE_DIR) && ansible-playbook site.yml | tee /tmp/helpdesk-idempotency.log
	@sed 's/\x1b\[[0-9;]*m//g' /tmp/helpdesk-idempotency.log | grep -E '^(lb|app[0-9]|db|mon) ' | grep -v 'changed=0' \
	  && (echo "НЕ ідемпотентно: є зміни на серверах"; exit 1) || echo "OK: changed=0 на всіх серверах"

load: ## Згенерувати навантаження на 120 с (для графіків Grafana)
	python3 scripts/load_test.py --duration 120 --workers 4

lint: ## Статичний аналіз: ruff (Python) + ansible-lint + syntax-check
	cd app && ruff check . && ruff format --check .
	cd $(ANSIBLE_DIR) && ansible-playbook site.yml rollback.yml verify.yml --syntax-check && ansible-lint

test: ## Модульні та інтеграційні тести застосунку з покриттям
	cd app && pytest --cov --cov-report=term-missing

ci: lint test ## Локальний аналог CI-конвеєра (lint + test)

dashboards: ## Перегенерувати JSON-дашборди Grafana
	python3 scripts/gen_dashboards.py

status: ## Стан сервісів на серверах
	cd $(ANSIBLE_DIR) && ansible app -m command -a "systemctl is-active helpdesk" && \
	  ansible all -m command -a "readlink -f /opt/helpdesk/current" --limit app

logs: ## Останні журнали застосунку з усіх серверів застосунку
	cd $(ANSIBLE_DIR) && ansible app -m command -a "journalctl -u helpdesk -n 20 --no-pager"

clean: ## Видалити артефакти збірки
	rm -rf dist app/build app/*.egg-info .pytest_cache app/.pytest_cache
