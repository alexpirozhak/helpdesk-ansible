"""Адміністративні команди: helpdesk-admin init-db | seed | check-db."""

from __future__ import annotations

import argparse
import random
import sys

from .config import Settings
from .db import check_db, init_db, make_engine, make_session_factory
from .models import Category, Priority
from .schemas import TicketCreate

DEMO_TITLES = [
    ("Не вмикається монітор у ауд. 312", "hardware"),
    ("Немає доступу до Wi-Fi LPNU", "network"),
    ("Потрібно встановити MATLAB", "software"),
    ("Скинути пароль до пошти", "access"),
    ("Принтер на 2 поверсі друкує смуги", "hardware"),
    ("VPN не підключається з дому", "network"),
    ("Оновити антивірус на ПК лабораторії", "software"),
    ("Надати доступ до репозиторію GitLab", "access"),
    ("Не працює проєктор у лекційній", "hardware"),
    ("Повільний інтернет у гуртожитку №5", "network"),
    ("Помилка ліцензії Microsoft Office", "software"),
    ("Створити обліковий запис для нового викладача", "access"),
    ("Замінити клавіатуру", "hardware"),
    ("Налаштувати поштовий клієнт", "software"),
    ("Інше: консультація щодо резервного копіювання", "other"),
]
DEMO_PEOPLE = ["Іван Петренко", "Олена Коваль", "Андрій Шевчук", "Марія Бондар", "Тарас Мельник"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="helpdesk-admin", description="Адміністрування HelpDesk")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("init-db", help="створити таблиці бази даних (ідемпотентно)")
    sub.add_parser("check-db", help="перевірити з'єднання з базою даних")
    seed = sub.add_parser("seed", help="заповнити БД демонстраційними заявками")
    seed.add_argument("--count", type=int, default=25)
    seed.add_argument("--if-empty", action="store_true", help="лише якщо таблиця заявок порожня")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    engine = make_engine(settings.database_url)

    if args.command == "check-db":
        ok = check_db(engine)
        print("database: ok" if ok else "database: unavailable")
        return 0 if ok else 1

    if args.command == "init-db":
        init_db(engine)
        print("database schema: ok")
        return 0

    if args.command == "seed":
        from sqlalchemy import func, select

        from . import services
        from .models import Ticket

        init_db(engine)
        factory = make_session_factory(engine)
        with factory() as session:
            existing = session.scalar(select(func.count()).select_from(Ticket)) or 0
            if args.if_empty and existing:
                print(f"seed: skipped ({existing} tickets already exist)")
                return 0
            rng = random.Random(42)
            for i in range(args.count):
                title, category = DEMO_TITLES[i % len(DEMO_TITLES)]
                ticket = services.create_ticket(
                    session,
                    TicketCreate(
                        title=title,
                        description="Демонстраційна заявка, створена командою seed.",
                        requester=rng.choice(DEMO_PEOPLE),
                        category=Category(category),
                        priority=rng.choice(list(Priority)),
                    ),
                )
                roll = rng.random()
                if roll > 0.4:
                    services.change_status(session, ticket, "in_progress")
                if roll > 0.7:
                    services.change_status(session, ticket, "resolved")
                if roll > 0.9:
                    services.change_status(session, ticket, "closed")
        print(f"seed: created {args.count} tickets")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
