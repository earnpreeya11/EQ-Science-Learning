"""
WSGI config for eq_science_lms project.
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "eq_science_lms.settings")

application = get_wsgi_application()
