"""
WSGI config for gamezone project.
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "gamezone.settings")

if os.getenv("VERCEL") == "1":
    try:
        import django

        django.setup()
        from django.core.management import call_command

        static_root = BASE_DIR / "staticfiles"
        if (not static_root.exists() or not any(static_root.iterdir())) and os.access(
            BASE_DIR, os.W_OK
        ):
            call_command("collectstatic", interactive=False, clear=True)

        call_command("migrate", interactive=False)
        if not os.getenv("DATABASE_URL", "").strip():
            call_command("seed_gamezone", "--if-empty")
    except Exception as exc:
        print(f"Vercel Startup Initialization error: {exc}", file=sys.stderr)

application = get_wsgi_application()
app = application
