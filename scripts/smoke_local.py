"""Exercise the clean-clone path with a temporary, synthetic SQLite database."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import django
from django.conf import settings
from django.core.management import call_command
from django.test import Client


def main():
    project = Path(__file__).resolve().parents[1] / "gamezone"
    sys.path.insert(0, str(project))
    for key in ("DATABASE_URL", "SECRET_KEY", "VERCEL", "RAILWAY_ENVIRONMENT", "RAILWAY_PUBLIC_DOMAIN"):
        os.environ.pop(key, None)
    os.environ.update(
        DJANGO_SETTINGS_MODULE="gamezone.settings",
        DEBUG="True",
        ALLOWED_HOSTS="testserver",
        SECURE_SSL_REDIRECT="False",
    )
    with TemporaryDirectory(prefix="demon-zone-smoke-") as directory:
        database = settings.DATABASES["default"]
        if database["ENGINE"] != "django.db.backends.sqlite3":
            raise RuntimeError("The local smoke test requires SQLite.")
        database["NAME"] = str(Path(directory) / "smoke.sqlite3")
        django.setup()
        from django.db import connections
        from core.models import GamingStation

        try:
            call_command("migrate", interactive=False, verbosity=0)
            GamingStation.objects.create(name="Demo Station 01", station_type="PC")
            client = Client()
            health = client.get("/health/")
            stations = client.get("/stations/")
            if health.status_code != 200 or health.json() != {"status": "ok"}:
                raise RuntimeError(f"Health check failed: HTTP {health.status_code}")
            if stations.status_code != 200 or b"Demo Station 01" not in stations.content:
                raise RuntimeError(f"Seeded station did not render: HTTP {stations.status_code}")
            print("PASS: migrated a temporary SQLite database and rendered the seeded station.")
        finally:
            connections.close_all()


if __name__ == "__main__":
    main()
