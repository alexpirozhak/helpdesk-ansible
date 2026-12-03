#!/usr/bin/env python3
"""Генерує JSON-дашборди Grafana (підхід «dashboards as code»).

Результат записується в ansible/roles/grafana/files/dashboards/ і
розгортається роллю grafana через provisioning.
"""

from __future__ import annotations

import json
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "ansible/roles/grafana/files/dashboards"
DS = {"type": "prometheus", "uid": "prometheus"}


class Layout:
    def __init__(self) -> None:
        self.panels: list[dict] = []
        self.y = 0
        self.x = 0
        self.row_h = 0
        self.next_id = 1

    def add(self, panel: dict, w: int, h: int) -> None:
        if self.x + w > 24:
            self.x, self.y, self.row_h = 0, self.y + self.row_h, 0
        panel["id"] = self.next_id
        self.next_id += 1
        panel["gridPos"] = {"x": self.x, "y": self.y, "w": w, "h": h}
        panel.setdefault("datasource", DS)
        self.panels.append(panel)
        self.x += w
        self.row_h = max(self.row_h, h)

    def row(self, title: str) -> None:
        if self.x:
            self.x, self.y, self.row_h = 0, self.y + self.row_h, 0
        self.panels.append(
            {"type": "row", "title": title, "id": self.next_id, "collapsed": False,
             "gridPos": {"x": 0, "y": self.y, "w": 24, "h": 1}, "panels": []}
        )
        self.next_id += 1
        self.y += 1


def target(expr: str, legend: str = "", ref: str = "A", instant: bool = False) -> dict:
    t = {"datasource": DS, "expr": expr, "legendFormat": legend or "__auto", "refId": ref}
    if instant:
        t.update(instant=True, range=False)
    return t


def stat(title, expr, unit="short", legend="", thresholds=None, decimals=None, text_mode="auto", color="value",
         desc="", instant=False):
    steps = thresholds or [{"color": "green", "value": None}]
    p = {
        "type": "stat", "title": title, "description": desc,
        "targets": [target(expr, legend, instant=instant)],
        "fieldConfig": {"defaults": {"unit": unit, "thresholds": {"mode": "absolute", "steps": steps},
                                     "color": {"mode": "thresholds"}}, "overrides": []},
        "options": {"reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                    "colorMode": color, "graphMode": "area", "textMode": text_mode, "justifyMode": "center"},
    }
    if decimals is not None:
        p["fieldConfig"]["defaults"]["decimals"] = decimals
    return p


def ts(title, targets, unit="short", stack=False, desc="", min0=True, draw="line"):
    custom = {"drawStyle": draw, "lineWidth": 2, "fillOpacity": 15, "showPoints": "never",
              "stacking": {"mode": "normal" if stack else "none"}, "spanNulls": True}
    defaults = {"unit": unit, "custom": custom, "color": {"mode": "palette-classic"}}
    if min0:
        defaults["min"] = 0
    return {
        "type": "timeseries", "title": title, "description": desc, "targets": targets,
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {"legend": {"displayMode": "table", "placement": "bottom", "calcs": ["lastNotNull", "max"]},
                    "tooltip": {"mode": "multi", "sort": "desc"}},
    }


def timeline(title, expr, legend, desc=""):
    return {
        "type": "state-timeline", "title": title, "description": desc,
        "targets": [target(expr, legend)],
        "fieldConfig": {"defaults": {
            "color": {"mode": "thresholds"},
            "thresholds": {"mode": "absolute", "steps": [{"color": "red", "value": None}, {"color": "green", "value": 1}]},
            "mappings": [{"type": "value", "options": {"0": {"text": "DOWN", "color": "red"},
                                                      "1": {"text": "UP", "color": "green"}}}],
        }, "overrides": []},
        "options": {"showValue": "auto", "mergeValues": True, "rowHeight": 0.8, "legend": {"showLegend": False}},
    }


def bargauge(title, expr, legend, unit="short"):
    return {
        "type": "bargauge", "title": title, "targets": [target(expr, legend, instant=True)],
        "fieldConfig": {"defaults": {"unit": unit, "color": {"mode": "palette-classic"}, "min": 0}, "overrides": []},
        "options": {"orientation": "horizontal", "displayMode": "gradient", "showUnfilled": True,
                    "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False}},
    }


def dashboard(uid, title, panels, tags, desc):
    return {
        "uid": uid, "title": title, "description": desc, "tags": tags, "timezone": "browser",
        "schemaVersion": 39, "version": 1, "editable": False, "refresh": "5s",
        "time": {"from": "now-30m", "to": "now"}, "panels": panels, "templating": {"list": []},
        "annotations": {"list": []}, "links": [
            {"title": "HelpDesk", "type": "dashboards", "tags": ["helpdesk"], "asDropdown": False}
        ],
    }


RATE = "sum(rate(helpdesk_http_requests_total[1m]))"
ERR = ('100 * sum(rate(helpdesk_http_requests_total{status=~"5.."}[2m])) '
       '/ clamp_min(sum(rate(helpdesk_http_requests_total[2m])), 1e-9)')


def quantile(q: float, by: str = "le") -> str:
    return f"histogram_quantile({q}, sum by ({by}) (rate(helpdesk_http_request_duration_seconds_bucket[2m])))"


def overview() -> dict:
    lay = Layout()
    lay.row("Стан сервісу")
    lay.add(stat("Екземпляри онлайн", 'sum(up{job="helpdesk"})', legend="online",
                 thresholds=[{"color": "red", "value": None}, {"color": "orange", "value": 1},
                             {"color": "green", "value": 2}],
                 desc="Кількість екземплярів застосунку, з яких Prometheus успішно збирає метрики"), 4, 4)
    lay.add(stat("Запитів за секунду", RATE, unit="reqps", decimals=1), 4, 4)
    lay.add(stat("Помилки 5xx", ERR, unit="percent", decimals=2,
                 thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1},
                             {"color": "red", "value": 5}]), 4, 4)
    lay.add(stat("Затримка p95", quantile(0.95), unit="s", decimals=3,
                 thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 0.25},
                             {"color": "red", "value": 0.5}]), 4, 4)
    lay.add(stat("Відкриті заявки", 'sum(max by (status) (helpdesk_tickets{status=~"new|in_progress"}))',
                 thresholds=[{"color": "blue", "value": None}]), 4, 4)
    lay.add(stat("Прострочені (SLA)", "max(helpdesk_tickets_overdue)",
                 thresholds=[{"color": "green", "value": None}, {"color": "orange", "value": 1},
                             {"color": "red", "value": 10}]), 4, 4)
    lay.add(stat("Розгорнута версія", "max by (instance, version, git_sha) (helpdesk_app_info)",
                 legend="{{instance}}: v{{version}} ({{git_sha}})", text_mode="name", color="none", instant=True,
                 desc="Версія застосунку на кожному вузлі (мітки метрики helpdesk_app_info)"), 12, 4)
    lay.add(timeline("Доступність екземплярів", 'up{job="helpdesk"}', "{{instance}}",
                     desc="Історія доступності — видно перезапуски під час rolling update"), 12, 4)

    lay.row("HTTP-трафік")
    lay.add(ts("Запити за секунду по екземплярах (балансування)",
               [target("sum by (instance) (rate(helpdesk_http_requests_total[1m]))", "{{instance}}")],
               unit="reqps", stack=True,
               desc="Розподіл навантаження між серверами застосунку балансувальником Nginx"), 12, 8)
    lay.add(ts("Запити за кодами відповіді",
               [target("sum by (status) (rate(helpdesk_http_requests_total[1m]))", "HTTP {{status}}")],
               unit="reqps", stack=True), 12, 8)
    lay.add(ts("Час відповіді (перцентилі)",
               [target(quantile(0.5), "p50", "A"), target(quantile(0.95), "p95", "B"),
                target(quantile(0.99), "p99", "C")], unit="s"), 12, 8)
    lay.add(ts("Запити за ендпоінтами",
               [target("topk(8, sum by (handler) (rate(helpdesk_http_requests_total[1m])))", "{{handler}}")],
               unit="reqps"), 12, 8)

    lay.row("Бізнес-метрики: заявки")
    lay.add(bargauge("Заявки за статусом", "max by (status) (helpdesk_tickets)", "{{status}}"), 8, 8)
    lay.add(ts("Нові заявки за пріоритетом (за 5 хв)",
               [target("sum by (priority) (increase(helpdesk_tickets_created_total[5m]))", "{{priority}}")],
               stack=True), 8, 8)
    lay.add(ts("Зміни статусів (за 5 хв)",
               [target("sum by (from_status, to_status) (increase(helpdesk_ticket_status_changes_total[5m]))",
                       "{{from_status}} → {{to_status}}")]), 8, 8)
    return dashboard("helpdesk-overview", "HelpDesk — огляд застосунку", lay.panels, ["helpdesk", "app"],
                     "Технічні та бізнес-метрики Python-застосунку HelpDesk")


def infrastructure() -> dict:
    lay = Layout()
    lay.row("Цілі моніторингу")
    lay.add(timeline("Доступність усіх цілей Prometheus", "up", "{{job}} / {{instance}}"), 24, 9)

    lay.row("Сервери (Node Exporter)")
    lay.add(ts("Завантаження CPU, %",
               [target('100 - avg by (instance) (rate(node_cpu_seconds_total{mode="idle"}[1m])) * 100',
                       "{{instance}}")], unit="percent"), 12, 8)
    lay.add(ts("Мережевий трафік (вхідний)",
               [target('sum by (instance) (rate(node_network_receive_bytes_total{device!~"lo"}[1m]))',
                       "{{instance}}")], unit="Bps"), 12, 8)

    lay.row("Процеси застосунку")
    lay.add(ts("Пам'ять процесу HelpDesk (RSS)",
               [target('process_resident_memory_bytes{job="helpdesk"}', "{{instance}}")], unit="bytes"), 8, 8)
    lay.add(ts("CPU процесу HelpDesk",
               [target('rate(process_cpu_seconds_total{job="helpdesk"}[1m])', "{{instance}}")],
               unit="percentunit"), 8, 8)
    lay.add(ts("Запити в обробці",
               [target('helpdesk_http_requests_in_progress', "{{instance}}")]), 8, 8)

    lay.row("Nginx (балансувальник)")
    lay.add(ts("Запити до Nginx за секунду", [target("rate(nginx_http_requests_total[1m])", "{{instance}}")],
               unit="reqps"), 12, 8)
    lay.add(ts("З'єднання Nginx",
               [target("nginx_connections_active", "активні", "A"), target("nginx_connections_waiting", "очікують", "B")]),
            12, 8)

    lay.row("PostgreSQL")
    lay.add(stat("PostgreSQL", "pg_up", thresholds=[{"color": "red", "value": None}, {"color": "green", "value": 1}],
                 legend="pg_up"), 4, 8)
    lay.add(ts("Активні з'єднання з БД helpdesk",
               [target('pg_stat_database_numbackends{datname="helpdesk"}', "з'єднання")]), 7, 8)
    lay.add(ts("Транзакції за секунду",
               [target('rate(pg_stat_database_xact_commit{datname="helpdesk"}[1m])', "commit", "A"),
                target('rate(pg_stat_database_xact_rollback{datname="helpdesk"}[1m])', "rollback", "B")]), 7, 8)
    lay.add(stat("Розмір БД helpdesk", 'pg_database_size_bytes{datname="helpdesk"}', unit="bytes",
                 thresholds=[{"color": "blue", "value": None}]), 6, 8)
    return dashboard("helpdesk-infra", "HelpDesk — інфраструктура", lay.panels, ["helpdesk", "infra"],
                     "Стан серверів, балансувальника та бази даних")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, dash in (("helpdesk-overview.json", overview()), ("helpdesk-infrastructure.json", infrastructure())):
        (OUT / name).write_text(json.dumps(dash, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"записано {OUT / name}")


if __name__ == "__main__":
    main()
