"""Test settings - uses SQLite for speed unless POSTGRES_TEST is set."""

from __future__ import annotations

import os

from granveo_core.settings.base import *  # noqa: F401,F403

DEBUG = False
ALLOWED_HOSTS = ["*"]

if os.environ.get("POSTGRES_TEST"):
    pass  # Use Postgres from base settings
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }


# Disable migrations for faster test runs
class _DisableMigrations:
    def __contains__(self, item: str) -> bool:
        return True

    def __getitem__(self, item: str) -> None:
        return None


MIGRATION_MODULES = _DisableMigrations()

CORS_ALLOW_ALL_ORIGINS = True
