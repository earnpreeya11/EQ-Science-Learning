import mimetypes
import re
from tempfile import SpooledTemporaryFile
from urllib.parse import quote

from django.conf import settings
from django.core.files import File
from django.core.files.storage import Storage
from django.core.exceptions import ImproperlyConfigured
from django.core.files.storage import FileSystemStorage
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseDownload, MediaIoBaseUpload

from .google_api import build_google_service


_DRIVE_NAME = re.compile(r"^drive/([^/]+)/(.+)$")


class GoogleDriveStorage(Storage):
    """Private Drive storage. Files are served through Django's permission-checked media view."""

    def __init__(self, options=None):
        self.folder_id = getattr(settings, "GOOGLE_DRIVE_FOLDER_ID", None)
        if not self.folder_id:
            raise ImproperlyConfigured(
                "Set GOOGLE_DRIVE_FOLDER_ID to store uploaded files in Google Drive."
            )
        self.options = options or {}
        self.legacy_storage = FileSystemStorage(location=settings.MEDIA_ROOT)

    def get_available_name(self, name, max_length=None):
        return name

    def _save(self, name, content):
        upload = getattr(content, "file", content)
        if hasattr(upload, "seek"):
            upload.seek(0)
        mime_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
        service = build_google_service("drive", "v3")
        uploaded = (
            service.files()
            .create(
                body={"name": name.rsplit("/", 1)[-1], "parents": [self.folder_id]},
                media_body=MediaIoBaseUpload(upload, mimetype=mime_type, resumable=True),
                fields="id",
                supportsAllDrives=True,
            )
            .execute()
        )
        return f"drive/{uploaded['id']}/{name.rsplit('/', 1)[-1]}"

    def _open(self, name, mode="rb"):
        if mode not in ("rb", "r"):
            raise ValueError("Google Drive files can only be opened for reading.")
        if not _DRIVE_NAME.match(name):
            return self.legacy_storage.open(name, mode)
        file_id = self._file_id(name)
        request = build_google_service("drive", "v3").files().get_media(
            fileId=file_id,
            supportsAllDrives=True,
        )
        content = SpooledTemporaryFile(max_size=10 * 1024 * 1024, mode="w+b")
        downloader = MediaIoBaseDownload(content, request)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        content.seek(0)
        return File(content, name=name.rsplit("/", 1)[-1])

    def _delete(self, name):
        if not _DRIVE_NAME.match(name):
            self.legacy_storage.delete(name)
            return
        service = build_google_service("drive", "v3")
        service.files().delete(fileId=self._file_id(name), supportsAllDrives=True).execute()

    def exists(self, name):
        match = _DRIVE_NAME.match(name)
        if not match:
            return self.legacy_storage.exists(name)
        try:
            build_google_service("drive", "v3").files().get(
                fileId=match.group(1),
                fields="id",
                supportsAllDrives=True,
            ).execute()
        except HttpError as error:
            if getattr(getattr(error, "resp", None), "status", None) == 404:
                return False
            raise
        return True

    def url(self, name):
        path = f"{settings.MEDIA_URL.rstrip('/')}/{quote(name, safe='/')}"
        return f"{settings.SITE_BASE_URL}{path}"

    @staticmethod
    def _file_id(name):
        match = _DRIVE_NAME.match(name)
        if not match:
            raise ValueError("Invalid Google Drive storage name.")
        return match.group(1)
