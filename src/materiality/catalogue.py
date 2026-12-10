"""Loads the ESRS 1 Appendix A topic list from the official reference file. Never from memory."""

import hashlib
import json
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import CatalogueStatus, SubTopic, Topic, TopicCatalogue

DEFAULT_FILE = Path(settings.REPO_DIR) / "reference" / "esrs1-appendix-a-2026-1563.json"


@transaction.atomic
def load_catalogue(path=None, release=True) -> TopicCatalogue:
    path = Path(path or DEFAULT_FILE)
    raw = path.read_bytes()
    data = json.loads(raw.decode("utf-8"))
    existing = TopicCatalogue.objects.filter(esrs_version=data["esrs_version"]).first()
    if existing is not None:
        return existing
    catalogue = TopicCatalogue.objects.create(
        name=data["name"],
        esrs_version=data["esrs_version"],
        source=data["source"],
        source_url=data.get("source_url", ""),
        file_sha256=hashlib.sha256(raw).hexdigest(),
    )
    for t_order, t in enumerate(data["topics"], start=1):
        topic = Topic.objects.create(
            catalogue=catalogue, code=t["code"], name=t["name"], source_label=t["source_label"], note=t.get("note", ""), order=t_order
        )
        SubTopic.objects.bulk_create(
            [
                SubTopic(topic=topic, code=s["code"], name=s["name"], note=s.get("note", ""), order=s_order)
                for s_order, s in enumerate(t["sub_topics"], start=1)
            ]
        )
    if release:
        catalogue.status = CatalogueStatus.RELEASED
        catalogue.released_at = timezone.now()
        catalogue.save(update_fields=["status", "released_at"])
    return catalogue


def catalogue_for(period):
    return TopicCatalogue.objects.filter(esrs_version=period.esrs_version, status=CatalogueStatus.RELEASED).first()
