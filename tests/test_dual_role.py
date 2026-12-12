"""One user: entity manager in A and entity user in B. Each entity gives exactly its own rights."""

from django.urls import reverse

from access.policy import Action, decide


def test_dual_user_rights_per_entity(fx):
    dual, a, b = fx.users["dual"], fx.entities["A"], fx.entities["B"]
    assert decide(dual, Action.VIEW_ENTITY_DATA, a)
    assert decide(dual, Action.EDIT_ENTITY_DATA, a)
    assert decide(dual, Action.SUBMIT_ENTITY, a)
    assert decide(dual, Action.VIEW_ENTITY_DATA, b)
    assert decide(dual, Action.EDIT_ENTITY_DATA, b)
    assert not decide(dual, Action.SUBMIT_ENTITY, b)
    for action in [Action.VIEW_GROUP, Action.MANAGE_USERS, Action.VIEW_AUDIT_LOG]:
        assert not decide(dual, action, fx.groups["northwind"])


def test_dual_user_over_http(fx, client_for):
    client = client_for(fx.users["dual"])
    assert client.post(reverse("submissions:submit", args=[fx.entities["B"].id, "E1"])).status_code == 403
    assert client.post(reverse("datarequests:site_add", args=[fx.entities["B"].id]), {"name": "Plant X", "site_type": "office", "country": "NL"}).status_code == 302
    assert client.post(reverse("submissions:submit", args=[fx.entities["A"].id, "E1"])).status_code == 302
