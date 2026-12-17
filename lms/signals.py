import logging

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete, post_save

from .integrations.google_sheets import SYNC_MODELS, sync_instance


logger = logging.getLogger(__name__)


def _schedule_sync(sender, instance, **kwargs):
    if not getattr(settings, "GOOGLE_SHEETS_SPREADSHEET_ID", None):
        return

    def sync_after_commit():
        try:
            sync_instance(sender, instance, deleted="created" not in kwargs)
        except Exception:
            logger.exception(
                "Google Sheets synchronization failed for %s; run "
                "'python manage.py sync_google_sheets' to retry.",
                sender.__name__,
            )

    transaction.on_commit(sync_after_commit)


for model in SYNC_MODELS:
    post_save.connect(
        _schedule_sync,
        sender=model,
        weak=False,
        dispatch_uid=f"sheets_save_{model.__name__}",
    )
    post_delete.connect(
        _schedule_sync,
        sender=model,
        weak=False,
        dispatch_uid=f"sheets_delete_{model.__name__}",
    )
