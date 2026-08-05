"""ASGI config for Granveo Core."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "granveo_core.settings.dev")
application = get_asgi_application()
