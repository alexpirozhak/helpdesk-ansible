#!/usr/bin/env python3
"""Знімки екрана веб-інтерфейсів системи для пояснювальної записки (Playwright + Google Chrome).

Використання:
    python scripts/screenshots.py OUT_DIR name=URL [name=URL ...] [--grafana-password PASS]

Для адрес Grafana (порт 3000) скрипт спершу виконує вхід під admin.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from playwright.sync_api import sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("out_dir")
    parser.add_argument("shots", nargs="+", help="name=URL")
    parser.add_argument("--grafana-url", default="http://127.0.0.1:3000")
    parser.add_argument("--grafana-user", default="admin")
    parser.add_argument("--grafana-password", default="")
    parser.add_argument("--width", type=int, default=1600)
    parser.add_argument("--height", type=int, default=1000)
    parser.add_argument("--wait", type=float, default=4.0, help="пауза для промальовування графіків, с")
    parser.add_argument("--full-page", action="store_true")
    args = parser.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": args.width, "height": args.height}, locale="uk-UA",
                                  device_scale_factor=1.5)
        page = ctx.new_page()
        if any(":3000" in s for s in args.shots) and args.grafana_password:
            page.goto(f"{args.grafana_url}/login")
            page.fill("input[name=user]", args.grafana_user)
            page.fill("input[name=password]", args.grafana_password)
            page.click("button[type=submit]")
            page.wait_for_url("**/*", timeout=15000)
            time.sleep(2)
        for item in args.shots:
            name, url = item.split("=", 1)
            page.goto(url, wait_until="networkidle", timeout=60000)
            time.sleep(args.wait)
            path = out / f"{name}.png"
            page.screenshot(path=str(path), full_page=args.full_page)
            print(f"{path}")
        browser.close()


if __name__ == "__main__":
    main()
