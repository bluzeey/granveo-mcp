"""WSGI config for Granveo Core."""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "granveo_core.settings.dev")
application = get_wsgi_application()
