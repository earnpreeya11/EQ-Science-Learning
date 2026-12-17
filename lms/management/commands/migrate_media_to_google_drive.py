from django.conf import settings
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError

from lms.models import Course, Period, StudentProfile


MEDIA_FIELDS = (
    (Course, "poster"),
    (Period, "material_file"),
    (StudentProfile, "photo"),
)


class Command(BaseCommand):
    help = "Move existing local LMS uploads into the configured Google Drive folder."

    def handle(self, *args, **options):
        if not settings.GOOGLE_DRIVE_FOLDER_ID:
            raise CommandError("Set GOOGLE_DRIVE_FOLDER_ID before migrating media.")

        moved = 0
        failures = []
        for model, field_name in MEDIA_FIELDS:
            for instance in model.objects.exclude(**{f"{field_name}": ""}).iterator():
                field_file = getattr(instance, field_name)
                if not field_file or field_file.name.startswith("drive/"):
                    continue
                old_name = field_file.name
                try:
                    with default_storage.open(old_name, "rb") as source:
                        field_file.save(old_name, source, save=False)
                    instance.save(update_fields=[field_name])
                except Exception as error:
                    failures.append(f"{model.__name__} {instance.pk} ({old_name}): {error}")
                else:
                    moved += 1

        self.stdout.write(f"Migrated {moved} media files to Google Drive.")
        if failures:
            raise CommandError("Some files could not be migrated:\n" + "\n".join(failures))
