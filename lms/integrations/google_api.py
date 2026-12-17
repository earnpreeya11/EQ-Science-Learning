from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build


GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
)


def build_google_service(api_name, version):
    credential_file = getattr(settings, "GOOGLE_SERVICE_ACCOUNT_FILE", None)
    if not credential_file:
        raise ImproperlyConfigured(
            "Set GOOGLE_SERVICE_ACCOUNT_FILE to enable Google integrations."
        )
    credentials = Credentials.from_service_account_file(
        credential_file,
        scopes=GOOGLE_SCOPES,
    )
    return build(api_name, version, credentials=credentials, cache_discovery=False)
