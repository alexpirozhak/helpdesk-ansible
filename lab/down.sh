#!/usr/bin/env bash
# Зупиняє та видаляє лабораторний стенд (усі дані серверів буде втрачено).
set -euo pipefail
cd "$(dirname "$0")"
docker compose down --remove-orphans "$@"
