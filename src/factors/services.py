from django.db import transaction
from django.utils import timezone

from .models import FactorLibraryVersion, LibraryStatus


@transaction.atomic
def release_library(library: FactorLibraryVersion):
    """After release, the library and its factors are read-only (enforced in the database)."""
    library.status = LibraryStatus.RELEASED
    library.released_at = timezone.now()
    library.save(update_fields=["status", "released_at"])
    return library
