from django.core.management.base import BaseCommand, CommandError

from lms.integrations.google_sheets import sync_all


class Command(BaseCommand):
    help = "Synchronize all LMS and user records to their Google Sheets tabs."

    def handle(self, *args, **options):
        try:
            counts = sync_all()
        except Exception as error:
            raise CommandError(f"Google Sheets synchronization failed: {error}") from error

        for model_name, count in counts.items():
            self.stdout.write(f"{model_name}: {count} records synchronized")
