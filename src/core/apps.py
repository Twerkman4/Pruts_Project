from django.apps import AppConfig


class CoreConfig(AppConfig):
    name = "core"

    def ready(self):
        from django.db.models.signals import post_delete, post_save

        from core import request_cache
        from disclosures.models import DisclosureSection
        from esrs.models import PhaseInChoice

        # The start questions that switch questions on live on the section (datarequests.conditions), and the left-out
        # datapoints that switch questions off (step 60).
        for signal in (post_save, post_delete):
            signal.connect(request_cache.clear, sender=DisclosureSection, dispatch_uid=f"request_cache_{signal}")
            signal.connect(request_cache.clear, sender=PhaseInChoice, dispatch_uid=f"request_cache_phase_in_{signal}")
