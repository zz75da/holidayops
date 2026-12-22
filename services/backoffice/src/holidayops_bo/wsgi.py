import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "holidayops_bo.settings")
application = get_wsgi_application()
