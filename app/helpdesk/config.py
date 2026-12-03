"""Конфігурація застосунку через змінні середовища (принцип 12-factor app)."""

from __future__ import annotations

import os
import socket
from dataclasses import dataclass

from . import __version__


@dataclass(frozen=True)
class Settings:
    database_url: str
    environment: str
    version: str
    git_sha: str
    instance: str

    @classmethod
    def from_env(cls, database_url: str | None = None) -> Settings:
        return cls(
            database_url=database_url or os.getenv("HELPDESK_DATABASE_URL", "sqlite:///./helpdesk.db"),
            environment=os.getenv("HELPDESK_ENV", "development"),
            version=__version__,
            git_sha=os.getenv("HELPDESK_GIT_SHA", "dev"),
            instance=os.getenv("HELPDESK_INSTANCE", socket.gethostname()),
        )
