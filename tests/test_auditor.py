"""The external auditor reads the whole group and the audit log, changes nothing, and loses access after the end date."""

from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from access.policy import Action, decide


def test_auditor_reads_everything_changes_nothing(fx, client_for):
    client = client_for(fx.users["auditor"])
    for key in ["A", "B"]:
        assert client.get(reverse("submissions:entity_detail", args=[fx.entities[key].id])).status_code == 200
        assert client.post(reverse("datarequests:site_add", args=[fx.entities[key].id]), {"name": "Plant X", "site_type": "office", "country": "NL"}).status_code == 403
    assert client.get(reverse("audit:audit_log", args=[fx.groups["northwind"].id])).status_code == 200


def test_auditor_loses_access_after_end_date(fx, client_for):
    assignment = fx.users["auditor"].role_assignments.get()
    assignment.valid_until = timezone.localdate() - timedelta(days=1)
    assignment.save()
    assert not decide(fx.users["auditor"], Action.VIEW_ENTITY_DATA, fx.entities["A"])
    assert not decide(fx.users["auditor"], Action.VIEW_AUDIT_LOG, fx.groups["northwind"])
    client = client_for(fx.users["auditor"])
    assert client.get(reverse("submissions:entity_detail", args=[fx.entities["A"].id])).status_code == 403
    assert client.get(reverse("audit:audit_log", args=[fx.groups["northwind"].id])).status_code == 403


def test_auditor_has_access_on_last_day(fx):
    assignment = fx.users["auditor"].role_assignments.get()
    assignment.valid_until = timezone.localdate()
    assignment.save()
    assert decide(fx.users["auditor"], Action.VIEW_ENTITY_DATA, fx.entities["A"])


def test_auditor_role_without_end_date_is_refused(fx):
    import pytest
    from django.core.exceptions import ValidationError

    from accounts.services import assign_role

    with pytest.raises(ValidationError):
        assign_role(fx.users["admin"], fx.users["reviewer"], "auditor", fx.groups["northwind"])
