"""Double materiality assessment (SPEC 5.2, tasks/step-03-dma.md)."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, transaction
from django.urls import reverse

from access.policy import AccessDenied, Action, decide
from attachments.services import attachments_for, delete_attachment, store_group_attachment
from audit.models import AuditAction, AuditLogEntry
from materiality import services
from materiality.models import SubTopic, Topic, TopicCatalogue

ROLES = ["admin", "reviewer", "auditor", "manager_a", "user_a", "manager_b", "user_b", "dual"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def dma(fx, period):
    return services.start_assessment(fx.users["admin"], fx.groups["northwind"], period)


def complete(fx, dma, impact=2, financial=2):
    for item in dma.items.all():
        services.assess_item(fx.users["admin"], item, impact, financial, "Workshop with the management team, 12 Nov 2026.")


def item(dma, code):
    return dma.items.get(sub_topic__code=code)


# Catalogue ---------------------------------------------------------------------------------------

def test_catalogue_has_10_topics_and_37_sub_topics(db):
    catalogue = TopicCatalogue.objects.get(esrs_version="Delegated Regulation (EU) 2026/1563")
    assert catalogue.status == "released"
    assert [t.code for t in catalogue.topics.all()] == ["E1", "E2", "E3", "E4", "E5", "S1", "S2", "S3", "S4", "G1"]
    counts = {t.code: t.sub_topics.count() for t in catalogue.topics.all()}
    assert counts == {"E1": 3, "E2": 5, "E3": 1, "E4": 4, "E5": 3, "S1": 6, "S2": 6, "S3": 3, "S4": 3, "G1": 3}
    assert SubTopic.objects.get(code="E1.1").name == "Climate change mitigation"
    assert len(catalogue.file_sha256) == 64


def test_released_catalogue_is_read_only(db):
    topic = Topic.objects.get(code="E1")
    topic.name = "Changed"
    with pytest.raises(DatabaseError), transaction.atomic():
        topic.save()
    with pytest.raises(DatabaseError), transaction.atomic():
        SubTopic.objects.filter(code="E1.1").update(name="Changed")
    with pytest.raises(DatabaseError), transaction.atomic():
        SubTopic.objects.create(topic=topic, code="E1.9", name="Invented", order=9)
    with pytest.raises(DatabaseError), transaction.atomic():
        TopicCatalogue.objects.update(name="Changed")


# Rights ------------------------------------------------------------------------------------------

DRAFT = {
    Action.VIEW_DMA: {"admin", "reviewer", "auditor"},
    Action.EDIT_DMA: {"admin"},
    Action.APPROVE_DMA: {"admin"},
    Action.REOPEN_DMA: set(),
}
APPROVED = {
    Action.VIEW_DMA: {"admin", "reviewer", "auditor"},
    Action.EDIT_DMA: set(),
    Action.APPROVE_DMA: set(),
    Action.REOPEN_DMA: {"admin"},
}


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("action", list(DRAFT))
def test_rights_draft(fx, period, dma, role, action):
    assert bool(decide(fx.users[role], action, fx.groups["northwind"], period)) == (role in DRAFT[action])


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("action", list(APPROVED))
def test_rights_approved(fx, period, dma, role, action):
    complete(fx, dma)
    services.approve(fx.users["admin"], dma)
    assert bool(decide(fx.users[role], action, fx.groups["northwind"], period)) == (role in APPROVED[action])


@pytest.mark.parametrize("action", list(DRAFT))
def test_other_tenant_refused(fx, period, dma, action):
    assert not decide(fx.users["other_admin"], action, fx.groups["northwind"], period)


def test_closed_period_cannot_be_edited(fx, period, dma):
    period.status = "closed"
    period.save()
    with pytest.raises(AccessDenied):
        services.assess_item(fx.users["admin"], item(dma, "E1.1"), 3, 3, "x")


def test_reviewer_cannot_change_anything(fx, dma):
    with pytest.raises(AccessDenied):
        services.assess_item(fx.users["reviewer"], item(dma, "E1.1"), 3, 3, "x")
    with pytest.raises(AccessDenied):
        services.set_thresholds(fx.users["reviewer"], dma, 2, 2)


# Calculation (hand-made cases) -------------------------------------------------------------------

@pytest.mark.parametrize(
    "impact, financial, t_impact, t_financial, expected",
    [
        (1, 1, 3, 3, False),
        (2, 2, 3, 3, False),
        (3, 1, 3, 3, True),   # impact exactly at threshold
        (1, 3, 3, 3, True),   # financial exactly at threshold
        (2, 3, 3, 3, True),
        (5, 5, 3, 3, True),
        (3, 3, 4, 4, False),  # higher thresholds
        (4, 1, 4, 5, True),
        (1, 4, 4, 5, False),
        (5, 4, 5, 5, True),
        (None, 3, 3, 3, None),
    ],
)
def test_is_material(impact, financial, t_impact, t_financial, expected):
    assert services.is_material(impact, financial, t_impact, t_financial) is expected


def test_material_follows_threshold_change(fx, dma):
    e1 = services.assess_item(fx.users["admin"], item(dma, "E1.1"), 3, 2, "Energy use in production.")
    assert services.item_is_material(e1, dma) is True
    services.set_thresholds(fx.users["admin"], dma, 4, 4)
    dma.refresh_from_db()
    assert services.item_is_material(e1, dma) is False


def test_topic_is_material_when_one_sub_topic_is(fx, dma):
    complete(fx, dma)
    services.assess_item(fx.users["admin"], item(dma, "E5.3"), 4, 2, "Metal scrap and packaging waste.")
    result = {topic.code: topic.is_material for topic in services.results(dma)}
    assert result["E5"] is True
    assert result["E1"] is False


@pytest.mark.parametrize("bad", [0, 6, -1, 2.5, "3", None, True])
def test_scores_outside_1_to_5_refused(fx, dma, bad):
    with pytest.raises(services.DMARuleError):
        services.assess_item(fx.users["admin"], item(dma, "E1.1"), bad, 3, "x")


def test_justification_required(fx, dma):
    with pytest.raises(services.DMARuleError):
        services.assess_item(fx.users["admin"], item(dma, "E1.1"), 3, 3, "   ")


def test_database_refuses_out_of_range_scores(fx, dma):
    with pytest.raises(DatabaseError), transaction.atomic():
        dma.items.filter(sub_topic__code="E1.1").update(impact_score=7)


def test_matrix_places_codes(fx, dma):
    services.assess_item(fx.users["admin"], item(dma, "E1.1"), 5, 2, "x")
    grid = services.matrix(dma)
    top_row = grid[0]
    assert top_row["impact"] == 5
    assert "E1.1" in top_row["cells"][1]["codes"]
    assert grid[4]["cells"][0]["material"] is False  # impact 1, financial 1


# Start, entity-specific topics, IROs ---------------------------------------------------------------

def test_start_creates_37_items_once(fx, period, dma):
    assert dma.items.count() == 37
    again = services.start_assessment(fx.users["admin"], fx.groups["northwind"], period)
    assert again.pk == dma.pk and again.items.count() == 37


def test_entity_specific_topic_is_assessed_like_sub_topic(fx, dma):
    es = services.add_entity_specific_topic(fx.users["admin"], dma, "Product quality", "Defects in machined parts")
    services.assess_item(fx.users["admin"], es, 2, 4, "Customer claims.")
    codes = [r["code"] for topic in services.results(dma) for r in topic.items if r["material"]]
    assert es.code in codes


def test_iro_rules(fx, dma):
    e1 = item(dma, "E1.1")
    services.add_iro(fx.users["admin"], e1, description="Gas use in furnaces", iro_type="impact", actuality="actual",
                     effect="negative", value_chain_location="own_operations", time_horizon="short")
    services.add_iro(fx.users["admin"], e1, description="Carbon price increase", iro_type="risk", actuality="", effect="",
                     value_chain_location="own_operations", time_horizon="medium")
    with pytest.raises(services.DMARuleError):
        services.add_iro(fx.users["admin"], e1, description="Impact without fields", iro_type="impact", actuality="",
                         effect="", value_chain_location="upstream", time_horizon="long")
    with pytest.raises(services.DMARuleError):
        services.add_iro(fx.users["admin"], e1, description="Risk with impact fields", iro_type="risk", actuality="actual",
                         effect="negative", value_chain_location="upstream", time_horizon="long")
    assert e1.iros.count() == 2


# Approval and lock -------------------------------------------------------------------------------

def test_approve_requires_complete(fx, dma):
    with pytest.raises(services.DMARuleError):
        services.approve(fx.users["admin"], dma)


def test_approve_locks_and_stores_record(fx, dma):
    complete(fx, dma)
    approved = services.approve(fx.users["admin"], dma)
    assert approved.is_approved
    record = approved.approval_record
    assert record["impact_threshold"] == 3 and len(record["results"]) == 37
    assert record["scale"]["impact"]["5"].startswith("Very high")
    with pytest.raises(AccessDenied):
        services.assess_item(fx.users["admin"], item(dma, "E1.1"), 5, 5, "late change")
    with pytest.raises(AccessDenied):
        services.set_thresholds(fx.users["admin"], dma, 1, 1)
    with pytest.raises(AccessDenied):
        services.add_entity_specific_topic(fx.users["admin"], dma, "X", "Y")


def test_reopen_needs_reason_and_is_logged(fx, dma):
    complete(fx, dma)
    services.approve(fx.users["admin"], dma)
    with pytest.raises(services.DMARuleError):
        services.reopen(fx.users["admin"], dma, " ")
    with pytest.raises(AccessDenied):
        services.reopen(fx.users["reviewer"], dma, "reason")
    services.reopen(fx.users["admin"], dma, "New information from a supplier audit")
    entry = AuditLogEntry.objects.filter(action=AuditAction.REOPEN, object_type="materiality.MaterialityAssessment").get()
    assert entry.reason == "New information from a supplier audit"
    services.assess_item(fx.users["admin"], item(dma, "E1.1"), 4, 4, "Updated after reopen.")


# Audit trail -------------------------------------------------------------------------------------

def test_every_change_is_logged_with_old_and_new(fx, dma):
    admin = fx.users["admin"]
    services.assess_item(admin, item(dma, "E1.1"), 3, 2, "First")
    services.assess_item(admin, item(dma, "E1.1"), 4, 2, "Second")
    entry = AuditLogEntry.objects.filter(object_type="materiality.SubTopicAssessment").order_by("-id").first()
    assert entry.old_value == {"impact_score": 3, "financial_score": 2, "justification": "First"}
    assert entry.new_value == {"impact_score": 4, "financial_score": 2, "justification": "Second"}
    services.set_thresholds(admin, dma, 4, 3)
    th = AuditLogEntry.objects.filter(object_type="materiality.MaterialityAssessment", action=AuditAction.UPDATE).get()
    assert th.old_value == {"impact_threshold": 3, "financial_threshold": 3}
    iro = services.add_iro(admin, item(dma, "E1.1"), description="x", iro_type="opportunity", actuality="", effect="",
                           value_chain_location="downstream", time_horizon="long")
    services.delete_iro(admin, iro)
    actions = list(AuditLogEntry.objects.filter(object_type="materiality.IRO").values_list("action", flat=True))
    assert actions == [AuditAction.CREATE, AuditAction.DELETE]
    complete(fx, dma)
    services.approve(admin, dma)
    assert AuditLogEntry.objects.filter(action=AuditAction.APPROVE).exists()


# Evidence ----------------------------------------------------------------------------------------

@pytest.fixture
def media(tmp_path, settings):
    settings.STORAGES = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": str(tmp_path)}}}


def minutes():
    return SimpleUploadedFile("dma-workshop-minutes.pdf", b"%PDF fictional minutes")


def test_evidence_only_by_admin_and_stays_after_approval(fx, period, dma, media):
    with pytest.raises(AccessDenied):
        store_group_attachment(fx.users["reviewer"], fx.groups["northwind"], period, minutes(), dma)
    with pytest.raises(AccessDenied):
        store_group_attachment(fx.users["manager_a"], fx.groups["northwind"], period, minutes(), dma)
    attachment = store_group_attachment(fx.users["admin"], fx.groups["northwind"], period, minutes(), dma)
    assert attachment.entity is None and list(attachments_for(dma)) == [attachment]
    complete(fx, dma)
    services.approve(fx.users["admin"], dma)
    with pytest.raises(AccessDenied):
        delete_attachment(fx.users["admin"], attachment)


# HTTP: every endpoint refuses entity roles and other tenants ---------------------------------------

def endpoints(fx, dma):
    g, p = fx.groups["northwind"].id, dma.period.id
    it = item(dma, "E1.1")
    iro = services.add_iro(fx.users["admin"], it, description="x", iro_type="risk", actuality="", effect="",
                           value_chain_location="upstream", time_horizon="short")
    return [
        ("get", reverse("materiality:overview", args=[g]), {}),
        ("post", reverse("materiality:start", args=[g, p]), {}),
        ("post", reverse("materiality:thresholds", args=[g, p]), {"impact_threshold": 1, "financial_threshold": 1}),
        ("post", reverse("materiality:entity_specific_add", args=[g, p]), {"name": "x", "description": "y"}),
        ("post", reverse("materiality:evidence_add", args=[g, p]), {}),
        ("get", reverse("materiality:result", args=[g, p]), {}),
        ("post", reverse("materiality:approve", args=[g, p]), {}),
        ("post", reverse("materiality:reopen", args=[g, p]), {"reason": "x"}),
        ("get", reverse("materiality:item_detail", args=[g, it.id]), {}),
        ("post", reverse("materiality:item_detail", args=[g, it.id]), {"impact_score": 5, "financial_score": 5, "justification": "x"}),
        ("post", reverse("materiality:iro_add", args=[g, it.id]), {"description": "x", "iro_type": "risk", "value_chain_location": "upstream", "time_horizon": "short"}),
        ("post", reverse("materiality:iro_delete", args=[g, iro.id]), {}),
    ]


@pytest.mark.parametrize("role", ["user_a", "manager_a", "dual", "other_admin"])
@pytest.mark.parametrize("index", range(12))
def test_entity_roles_and_other_tenant_refused(fx, dma, client_for, role, index):
    method, url, data = endpoints(fx, dma)[index]
    response = getattr(client_for(fx.users[role]), method)(url, data)
    assert response.status_code in (403, 404)
    assert item(dma, "E1.1").impact_score is None


@pytest.mark.parametrize("role", ["reviewer", "auditor"])
@pytest.mark.parametrize("index", range(12))
def test_readers_can_read_but_not_write(fx, dma, client_for, role, index):
    method, url, data = endpoints(fx, dma)[index]
    response = getattr(client_for(fx.users[role]), method)(url, data)
    assert response.status_code == (200 if method == "get" else 403)


def test_admin_full_flow_over_http(fx, period, client_for, media):
    client, g = client_for(fx.users["admin"]), fx.groups["northwind"]
    assert client.get(reverse("materiality:overview", args=[g.id])).status_code == 200
    client.post(reverse("materiality:start", args=[g.id, period.id]))
    dma = period.materiality_assessment
    it = item(dma, "S1.3")
    page = client.get(reverse("materiality:item_detail", args=[g.id, it.id])).content.decode()
    assert "Health and safety" in page and "What the scores mean" in page
    r = client.post(reverse("materiality:item_detail", args=[g.id, it.id]), {"impact_score": 4, "financial_score": 3, "justification": "Machining accidents."})
    assert r.status_code == 302
    it.refresh_from_db()
    assert (it.impact_score, it.financial_score) == (4, 3)
    client.post(reverse("materiality:evidence_add", args=[g.id, period.id]), {"file": minutes()})
    assert attachments_for(dma).count() == 1
    result = client.get(reverse("materiality:result", args=[g.id, period.id])).content.decode()
    assert "S1.3" in result
    home = client.get(reverse("core:home")).content.decode()
    assert "Double materiality" in home


def test_dma_explains_the_outcome_and_the_iro_fields(fx, dma, client_for):
    """The DMA page explains the steps and what the outcome means; each IRO field says what to choose (ESRS 1)."""
    g = fx.groups["northwind"]
    client = client_for(fx.users["admin"])
    page = client.get(reverse("materiality:overview", args=[g.id])).content.decode()
    assert "How this assessment works" in page and "What the outcome means" in page
    item = dma.items.first()
    page = client.get(reverse("materiality:item_detail", args=[g.id, item.id])).content.decode()
    for text in ["ESRS 1 par. 39", "Short term: the period of the financial statements", "more than 5 years",
                 "Upstream: suppliers", "irremediable character"]:
        assert text in page, text
