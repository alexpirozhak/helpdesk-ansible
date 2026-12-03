#!/usr/bin/env python3
"""Генератор навантаження для HelpDesk (лише стандартна бібліотека Python).

Імітує роботу користувачів: перегляд списку заявок, створення заявок,
зміну статусів, коментарі, звернення до неіснуючих сторінок. Використовується
для демонстрації дашбордів Grafana та перевірки відсутності простою під час
rolling update.

Приклади:
    python3 scripts/load_test.py --duration 60 --workers 4
    python3 scripts/load_test.py --url http://127.0.0.1:8080 --duration 0   # до Ctrl+C
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

TITLES = [
    "Не працює принтер",
    "Немає доступу до мережі",
    "Встановити програмне забезпечення",
    "Скинути пароль",
    "Повільно працює комп'ютер",
    "Не відкривається поштова скринька",
]
CATEGORIES = ["hardware", "software", "network", "access", "other"]
PRIORITIES = ["low", "medium", "medium", "high", "critical"]


class Stats:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.codes: Counter[str] = Counter()
        self.served_by: Counter[str] = Counter()
        self.latencies: list[float] = []
        self.errors: list[str] = []

    def record(self, code: str, latency: float, served_by: str | None) -> None:
        with self.lock:
            self.codes[code] += 1
            self.latencies.append(latency)
            if served_by:
                self.served_by[served_by] += 1


def request(base: str, method: str, path: str, stats: Stats, body: dict | None = None) -> dict | None:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = resp.read()
            stats.record(str(resp.status), time.perf_counter() - started, resp.headers.get("X-Served-By"))
            if resp.headers.get("Content-Type", "").startswith("application/json") and payload:
                return json.loads(payload)
    except urllib.error.HTTPError as exc:
        stats.record(str(exc.code), time.perf_counter() - started, exc.headers.get("X-Served-By"))
        if exc.code >= 500:
            with stats.lock:
                stats.errors.append(f"{method} {path} -> {exc.code}")
    except Exception as exc:  # мережеві помилки, таймаути
        stats.record("conn_error", time.perf_counter() - started, None)
        with stats.lock:
            stats.errors.append(f"{method} {path} -> {exc}")
    return None


def worker(base: str, deadline: float, stats: Stats, stop: threading.Event, pause: float) -> None:
    rng = random.Random()
    my_tickets: list[int] = []
    while not stop.is_set() and (deadline == 0 or time.time() < deadline):
        roll = rng.random()
        if roll < 0.30:
            request(base, "GET", "/", stats)
        elif roll < 0.50:
            request(base, "GET", "/api/tickets?limit=20", stats)
        elif roll < 0.62:
            created = request(
                base,
                "POST",
                "/api/tickets",
                stats,
                {
                    "title": rng.choice(TITLES),
                    "requester": "Навантажувальний тест",
                    "category": rng.choice(CATEGORIES),
                    "priority": rng.choice(PRIORITIES),
                },
            )
            if created:
                my_tickets.append(created["id"])
        elif roll < 0.74 and my_tickets:
            tid = rng.choice(my_tickets)
            request(base, "PATCH", f"/api/tickets/{tid}", stats, {"status": rng.choice(["in_progress", "resolved"])})
        elif roll < 0.82 and my_tickets:
            request(base, "GET", f"/tickets/{rng.choice(my_tickets)}", stats)
        elif roll < 0.88 and my_tickets:
            tid = rng.choice(my_tickets)
            request(base, "POST", f"/api/tickets/{tid}/comments", stats, {"author": "Тестер", "body": "Коментар"})
        elif roll < 0.95:
            request(base, "GET", "/api/stats", stats)
        else:
            request(base, "GET", "/no-such-page", stats)  # 404 для статистики помилок клієнта
        time.sleep(pause * rng.uniform(0.5, 1.5))


def main() -> int:
    parser = argparse.ArgumentParser(description="Генератор навантаження HelpDesk")
    parser.add_argument("--url", default="http://127.0.0.1:8080")
    parser.add_argument("--duration", type=int, default=60, help="секунд; 0 — до Ctrl+C")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--pause", type=float, default=0.1, help="середня пауза між запитами, с")
    parser.add_argument("--json", help="зберегти підсумок у JSON-файл")
    args = parser.parse_args()

    stats = Stats()
    stop = threading.Event()
    deadline = time.time() + args.duration if args.duration else 0
    threads = [
        threading.Thread(target=worker, args=(args.url, deadline, stats, stop, args.pause), daemon=True)
        for _ in range(args.workers)
    ]
    started = time.time()
    print(f"Навантаження на {args.url}: {args.workers} потоків, тривалість {args.duration or '∞'} с")
    for t in threads:
        t.start()
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(1)
    except KeyboardInterrupt:
        stop.set()
        for t in threads:
            t.join(timeout=5)
    elapsed = time.time() - started

    total = sum(stats.codes.values())
    lat = sorted(stats.latencies) or [0.0]
    failures = sum(n for code, n in stats.codes.items() if code.startswith("5") or code == "conn_error")
    summary = {
        "duration_s": round(elapsed, 1),
        "requests": total,
        "rps": round(total / elapsed, 1) if elapsed else 0,
        "status_codes": dict(sorted(stats.codes.items())),
        "served_by": dict(sorted(stats.served_by.items())),
        "failed_requests": failures,
        "availability_percent": round(100 * (1 - failures / total), 3) if total else 0,
        "latency_ms": {
            "avg": round(statistics.mean(lat) * 1000, 1),
            "p50": round(lat[int(len(lat) * 0.50)] * 1000, 1),
            "p95": round(lat[min(len(lat) - 1, int(len(lat) * 0.95))] * 1000, 1),
            "p99": round(lat[min(len(lat) - 1, int(len(lat) * 0.99))] * 1000, 1),
            "max": round(lat[-1] * 1000, 1),
        },
        "first_errors": stats.errors[:10],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, ensure_ascii=False, indent=2)
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
