#!/usr/bin/env bash
# Створює SSH-ключ (якщо його ще немає) та піднімає лабораторний стенд.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p ssh
if [[ ! -f ssh/id_ed25519 ]]; then
  ssh-keygen -t ed25519 -N "" -C "ansible@helpdesk-lab" -f ssh/id_ed25519 >/dev/null
  echo "Створено SSH-ключ lab/ssh/id_ed25519"
fi
chmod 600 ssh/id_ed25519
docker build -t helpdesk-lab-node:24.04 .
docker compose up -d
echo "Очікування запуску SSH на вузлах..."
for port in 2210 2211 2212 2220 2230; do
  for _ in $(seq 1 30); do
    if ssh -i ssh/id_ed25519 -p "$port" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
         -o ConnectTimeout=2 -o LogLevel=ERROR ansible@127.0.0.1 true 2>/dev/null; then
      echo "  127.0.0.1:$port — OK"; break
    fi
    sleep 1
  done
done
docker compose ps
