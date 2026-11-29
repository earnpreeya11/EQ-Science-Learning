"""
ASGI config for eq_science_lms project.
"""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "eq_science_lms.settings")

application = get_asgi_application()
