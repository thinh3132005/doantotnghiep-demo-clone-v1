"""Private on-disk QC evidence, never exposed through MEDIA_URL or static files."""

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateQCStorage(FileSystemStorage):
    def __init__(self):
        super().__init__(location=settings.QC_PRIVATE_ROOT, base_url=None)

    def url(self, name):
        raise ValueError("QC evidence has no public URL")
