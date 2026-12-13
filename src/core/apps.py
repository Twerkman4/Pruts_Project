from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"

    def ready(self):
        from django.db.models.signals import post_delete, post_save

        from core import request_cache
        from disclosures.models import DisclosureSection

        # The start questions that switch questions on live on the section (datarequests.conditions).
        for signal in (post_save, post_delete):
            signal.connect(request_cache.clear, sender=DisclosureSection, dispatch_uid=f"request_cache_{signal}")
