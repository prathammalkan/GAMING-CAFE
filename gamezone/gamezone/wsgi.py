"""
WSGI config for gamezone project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.0/howto/deployment/wsgi/
"""

import os
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'gamezone.settings')

if os.getenv("VERCEL") == "1":
    try:
        import django
        django.setup()
        from django.core.management import call_command
        
        static_root = BASE_DIR / "staticfiles"
        if not static_root.exists() or not any(static_root.iterdir()):
            print("Vercel Startup: staticfiles empty or missing. Running collectstatic...")
            call_command("collectstatic", interactive=False, clear=True)
            
        print("Vercel Startup: Running database migrations...")
        call_command("migrate", interactive=False)
    except Exception as e:
        print(f"Vercel Startup Initialization error: {e}", file=sys.stderr)

from django.core.wsgi import get_wsgi_application

application = get_wsgi_application()
app = application
