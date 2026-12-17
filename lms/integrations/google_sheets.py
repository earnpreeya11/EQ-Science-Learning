from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.contrib.auth.models import User

from .google_api import build_google_service
from ..models import (
    Course,
    CourseLevelAccess,
    Enrollment,
    LearningSession,
    Level,
    Period,
    StudentProfile,
)


SYNC_MODELS = (User, Course, Level, Period, StudentProfile, Enrollment, CourseLevelAccess, LearningSession)
SYNC_EXCLUDED_FIELDS = {
    User: {"password"},
    StudentProfile: {"national_id"},
}


def _syncable_fields(model):
    excluded = SYNC_EXCLUDED_FIELDS.get(model, set())
    return [field for field in model._meta.concrete_fields if field.name not in excluded]


def _spreadsheet_id():
    spreadsheet_id = getattr(settings, "GOOGLE_SHEETS_SPREADSHEET_ID", None)
    if not spreadsheet_id:
        raise ImproperlyConfigured(
            "Set GOOGLE_SHEETS_SPREADSHEET_ID to synchronize data to Google Sheets."
        )
    return spreadsheet_id


def _headers(model):
    return [field.name for field in _syncable_fields(model)]


def serialize_instance(instance):
    """Return a row safe for Sheets; exclude password hashes and student national IDs."""
    row = []
    for field in _syncable_fields(instance.__class__):
        value = getattr(instance, field.attname)
        if isinstance(field, models.FileField):
            if value and getattr(settings, "GOOGLE_DRIVE_FOLDER_ID", None):
                value = value.url
            else:
                value = value.name if value else ""
        elif value is None:
            value = ""
        elif hasattr(value, "isoformat"):
            value = value.isoformat()
        elif isinstance(value, bool):
            value = "TRUE" if value else "FALSE"
        row.append(str(value))
    return row


def _ensure_sheet(service, spreadsheet_id, title):
    spreadsheet = service.spreadsheets().get(
        spreadsheetId=spreadsheet_id,
        fields="sheets.properties.title",
    ).execute()
    existing = {
        sheet["properties"]["title"]
        for sheet in spreadsheet.get("sheets", [])
    }
    if title not in existing:
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={"requests": [{"addSheet": {"properties": {"title": title}}}]},
        ).execute()
    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"'{title}'!A1",
        valueInputOption="RAW",
        body={"values": [_headers(next(model for model in SYNC_MODELS if model.__name__ == title))]},
    ).execute()


def sync_instance(model, instance, deleted=False):
    """Upsert or remove one record without rewriting its entire worksheet."""
    spreadsheet_id = _spreadsheet_id()
    service = build_google_service("sheets", "v4")
    title = model.__name__
    _ensure_sheet(service, spreadsheet_id, title)
    values_api = service.spreadsheets().values()
    rows = values_api.get(
        spreadsheetId=spreadsheet_id,
        range=f"'{title}'!A:A",
    ).execute().get("values", [])
    matching_row = next(
        (
            index + 1
            for index, row in enumerate(rows)
            if row and row[0] == str(instance.pk)
        ),
        None,
    )

    if deleted:
        if matching_row is None or matching_row == 1:
            return
        spreadsheet = service.spreadsheets().get(
            spreadsheetId=spreadsheet_id,
            fields="sheets.properties",
        ).execute()
        sheet_id = next(
            sheet["properties"]["sheetId"]
            for sheet in spreadsheet.get("sheets", [])
            if sheet["properties"]["title"] == title
        )
        service.spreadsheets().batchUpdate(
            spreadsheetId=spreadsheet_id,
            body={
                "requests": [
                    {
                        "deleteDimension": {
                            "range": {
                                "sheetId": sheet_id,
                                "dimension": "ROWS",
                                "startIndex": matching_row - 1,
                                "endIndex": matching_row,
                            }
                        }
                    }
                ]
            },
        ).execute()
        return

    row = serialize_instance(instance)
    if matching_row is not None:
        values_api.update(
            spreadsheetId=spreadsheet_id,
            range=f"'{title}'!A{matching_row}",
            valueInputOption="RAW",
            body={"values": [row]},
        ).execute()
    else:
        values_api.append(
            spreadsheetId=spreadsheet_id,
            range=f"'{title}'!A1",
            insertDataOption="INSERT_ROWS",
            valueInputOption="RAW",
            body={"values": [row]},
        ).execute()


def sync_model(model):
    spreadsheet_id = _spreadsheet_id()
    service = build_google_service("sheets", "v4")
    title = model.__name__
    _ensure_sheet(service, spreadsheet_id, title)
    values_api = service.spreadsheets().values()
    values_api.clear(
        spreadsheetId=spreadsheet_id,
        range=f"'{title}'",
        body={},
    ).execute()
    rows = [_headers(model)]
    rows.extend(serialize_instance(instance) for instance in model.objects.all().order_by("pk"))
    values_api.update(
        spreadsheetId=spreadsheet_id,
        range=f"'{title}'!A1",
        valueInputOption="RAW",
        body={"values": rows},
    ).execute()
    return len(rows) - 1


def sync_all():
    return {model.__name__: sync_model(model) for model in SYNC_MODELS}
