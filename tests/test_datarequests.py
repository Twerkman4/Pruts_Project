"""Data request linked to the DMA (SPEC 5.3, tasks/step-04-data-request.md)."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import DatabaseError, IntegrityError, transaction
from django.urls import reverse

from access.policy import AccessDenied
from attachments.services import store_attachment
from audit.models import AuditAction, AuditLogEntry
from datarequests import services
from datarequests.keys import current_key
from datarequests.models import Answer, Question, QuestionCatalogue, RequestedQuestion, Site
from materiality import services as dma_services
from submissions.services import IncompleteSubmission, submit_entity

DEADLINE = date(2027, 3, 31)
ALL_KEYS = ["P1", "P2", "E1_1", "E1_2", "E1_3", "E1_4", "E1_5", "E1_6", "E1_7", "E1_8", "E1_9"]
# Catalogue v12 (step 57): E1_12 (country of the guarantees of origin) and E1_9 follow E1_2; E1_10 (cooling) follows E1_5;
# E1_11 (non-renewable own production, E1.3 only) follows E1_6.
# Catalogue v14 (step 64): E1_13 (fed into the grid) follows E1_6.
V12_E1_1 = ["P1", "P2", "E1_1", "E1_2", "E1_12", "E1_9", "E1_3", "E1_4", "E1_5", "E1_10", "E1_7", "E1_8"]
V12_E1_3 = ["P1", "P2", "E1_1", "E1_2", "E1_12", "E1_9", "E1_3", "E1_4", "E1_5", "E1_10", "E1_6", "E1_13", "E1_11", "E1_7"]
V12_BOTH = ["P1", "P2", "E1_1", "E1_2", "E1_12", "E1_9", "E1_3", "E1_4", "E1_5", "E1_10", "E1_6", "E1_13", "E1_11", "E1_7", "E1_8"]


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def media(tmp_path, settings):
    settings.STORAGES = {**settings.STORAGES, "default": {"BACKEND": "django.core.files.storage.FileSystemStorage", "OPTIONS": {"location": str(tmp_path)}}}


def approved_dma(fx, period, material=()):
    """Approve a DMA where exactly the given sub-topic codes are material (impact score 4, threshold 3)."""
    admin = fx.users["admin"]
    dma = dma_services.start_assessment(admin, fx.groups["northwind"], period)
    for item in dma.items.select_related("sub_topic"):
        impact = 4 if item.code in material else 1
        dma_services.assess_item(admin, item, impact, 1, "Workshop with the management team, 12 Nov 2026.")
    return dma_services.approve(admin, dma)


def start(fx, period, material=("E1.1", "E1.3")):
    approved_dma(fx, period, material)
    return services.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)


def keys(request, required=True):
    return [rq.question.key for rq in request.requested_questions.filter(is_required=required).select_related("question")]


def rq(request, key):
    return request.requested_questions.get(question__key=key)


def invoice(name="invoice-2026.pdf"):
    return SimpleUploadedFile(name, b"%PDF fictional invoice")


# Catalogue ---------------------------------------------------------------------------------------

OLD_KEYS = ["P1", "P2", "E1", "E2", "E3", "E4", "E5", "E6", "E7", "E8", "E9"]


def test_catalogues_load_10_11_and_11_questions(db):
    v1, v2, v3 = (QuestionCatalogue.objects.get(version=v) for v in ("v1", "v2", "v3"))
    assert v1.status == v2.status == v3.status == "released"
    assert list(v1.questions.values_list("key", flat=True)) == OLD_KEYS[:10]
    assert list(v2.questions.values_list("key", flat=True)) == OLD_KEYS
    assert list(v3.questions.values_list("key", flat=True)) == ALL_KEYS
    assert len(v1.file_sha256) == 64 and services.current_catalogue().version == "v14"  # v14 supplier factor source and exported own electricity (step 64), v13 coal (step 58), v12 energy (step 57), v11 substances (30b), v10 pollution (30a), v4 water (step 23), v5 waste (step 24), v6 key materials (24b), v7 own workforce (27), v8 own workforce part 2 (27b), v9 business conduct (28b)


def test_v3_keys_follow_the_simplified_esrs(db):
    """Owner decision 10 Dec 2026: topic questions are <topic>_<number>; v3 asks exactly what v2 asked."""
    v2, v3 = (QuestionCatalogue.objects.get(version=v) for v in ("v2", "v3"))
    fields = ["order", "level", "answer_type", "unit", "text_required", "evidence_required", "always_required",
              "sub_topic_codes", "esrs_references", "kinds"]
    for old, new in zip(v2.questions.all(), v3.questions.all()):
        assert new.key == current_key(old.key)
        assert [getattr(old, f) for f in fields] == [getattr(new, f) for f in fields]
    for q in v3.questions.exclude(key__in=["P1", "P2"]):
        topic, number = q.key.split("_")
        assert topic == q.esrs_references[0].split("-")[0] and number.isdigit()


def test_released_catalogue_is_read_only(db):
    catalogue = QuestionCatalogue.objects.get(version="v3")
    question = catalogue.questions.get(key="E1_1")
    for change in [
        lambda: Question.objects.filter(pk=question.pk).update(unit="MWh"),
        lambda: Question.objects.filter(pk=question.pk).delete(),
        lambda: QuestionCatalogue.objects.filter(pk=catalogue.pk).update(version="v9"),
        lambda: Question.objects.create(catalogue=catalogue, key="X1", order=99, level="entity", answer_type="number"),
    ]:
        with pytest.raises(DatabaseError), transaction.atomic():
            change()


# Which questions: hand-made cases -----------------------------------------------------------------

@pytest.mark.parametrize(
    "material, expected",
    [
        ((), ["P1", "P2"]),
        (("E1.2",), ["P1", "P2"]),
        (("S1.1", "G1.1"), ["P1", "P2", "S1_1", "S1_2", "S1_3", "S1_4", "S1_5", "S1_8", "S1_19", "G1_1", "G1_2"]),  # S1-5 for every S1 sub-topic (step 27); S1.1 (step 27b); G1.1 (step 28b)
        (("E1.1",), V12_E1_1),
        (("E1.3",), V12_E1_3),
        (("E1.1", "E1.3"), V12_BOTH),
    ],
)
def test_required_questions_per_dma_outcome(db, material, expected):
    questions = services.current_catalogue().questions.all()
    assert [q.key for q in questions if services.required_reasons(q, material)] == expected


def test_reasons_are_stored(fx, period):
    request = start(fx, period, material=("E1.1",))
    assert rq(request, "P1").reason_codes == ["always"]
    assert rq(request, "E1_1").reason_codes == ["E1.1"]
    assert request.material_sub_topics == ["E1.1"]
    assert keys(request) == V12_E1_1


def test_material_codes_come_from_the_approval_record(fx, period):
    dma = approved_dma(fx, period, material=("E1.3", "S1.1"))
    assert services.material_codes_of(dma) == ["E1.3", "S1.1"]


# Start and update ---------------------------------------------------------------------------------

def test_no_start_without_dma(fx, period):
    with pytest.raises(services.DataRequestError, match="dma_not_approved"):
        services.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)


def test_no_start_with_draft_dma(fx, period):
    dma_services.start_assessment(fx.users["admin"], fx.groups["northwind"], period)
    with pytest.raises(services.DataRequestError, match="dma_not_approved"):
        services.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)


@pytest.mark.parametrize("role", ["reviewer", "auditor", "manager_a", "user_a", "dual", "other_admin"])
def test_only_group_admin_starts(fx, period, role):
    approved_dma(fx, period, ("E1.1",))
    with pytest.raises(AccessDenied):
        services.start_request(fx.users[role], fx.groups["northwind"], period, DEADLINE)


def test_start_once_and_deadline_required(fx, period):
    approved_dma(fx, period, ("E1.1",))
    with pytest.raises(services.DataRequestError, match="deadline_required"):
        services.start_request(fx.users["admin"], fx.groups["northwind"], period, None)
    services.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)
    with pytest.raises(services.DataRequestError, match="already_started"):
        services.start_request(fx.users["admin"], fx.groups["northwind"], period, DEADLINE)


def test_update_after_reopened_dma_removes_nothing(fx, period, media):
    admin = fx.users["admin"]
    request = start(fx, period, material=("E1.1",))
    site = services.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")
    answer = services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request, "E1_8"), kind="r410a", value="3.5")
    store_attachment(fx.users["user_a"], fx.entities["A"], invoice(), linked=answer)
    assert not services.needs_update(request)

    dma = request.assessment
    dma_services.reopen(admin, dma, "New insight from the management team")
    for code, impact in [("E1.1", 1), ("E1.3", 4)]:
        dma_services.assess_item(admin, dma.items.get(sub_topic__code=code), impact, 1, "Changed after review.")
    dma_services.approve(admin, dma)
    request.refresh_from_db()
    assert services.needs_update(request)
    with pytest.raises(AccessDenied):
        services.update_request(fx.users["reviewer"], request)

    services.update_request(admin, request)
    request.refresh_from_db()
    assert keys(request) == V12_E1_3
    assert keys(request, required=False) == ["E1_8"]
    e8 = rq(request, "E1_8")
    assert e8.no_longer_required_at is not None and e8.reason_codes == ["E1.1"]
    assert Answer.objects.filter(pk=answer.pk).exists() and Site.objects.filter(pk=site.pk).exists()
    assert request.material_sub_topics == ["E1.3"]
    assert not services.needs_update(request)
    with pytest.raises(services.DataRequestError, match="not_required"):
        services.save_answer(fx.users["user_a"], fx.entities["A"], e8, kind="r32", value="1")
    entry = AuditLogEntry.objects.filter(action=AuditAction.UPDATE, object_type="datarequests.DataRequest").last()
    assert entry.old_value["required"] != entry.new_value["required"]


# Sites ---------------------------------------------------------------------------------------------

def test_site_rules(fx, period):
    user = fx.users["user_a"]
    site = services.add_site(user, fx.entities["A"], " Plant A1 ", "production", "nl")
    assert (site.name, site.country) == ("Plant A1", "NL")
    for args, error in [
        (("", "office", "NL"), "name_required"),
        (("X", "castle", "NL"), "type"),
        (("X", "office", "Netherlands"), "country"),
        (("Plant A1", "office", "NL"), "duplicate"),
    ]:
        with pytest.raises(services.DataRequestError, match=error):
            services.add_site(user, fx.entities["A"], *args)
    with pytest.raises(AccessDenied):
        services.add_site(fx.users["user_b"], fx.entities["A"], "Intruder", "office", "NL")
    with pytest.raises(AccessDenied):
        services.add_site(fx.users["reviewer"], fx.entities["A"], "Reviewer site", "office", "NL")
    with pytest.raises(AccessDenied):
        services.update_site(fx.users["manager_b"], site, name="Changed")


# Answers -------------------------------------------------------------------------------------------

@pytest.fixture
def request_a(fx, period):
    return start(fx, period)


@pytest.fixture
def site_a(fx, request_a):
    return services.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")


def test_value_is_exact_decimal_with_fixed_unit(fx, request_a, site_a):
    answer = services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request_a, "E1_1"), site=site_a, value="412350.125")
    answer.refresh_from_db()
    assert answer.value == Decimal("412350.125") and answer.unit == "kWh"
    fuel = services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request_a, "E1_7"), kind="ev_electricity", value="8200")
    assert fuel.unit == "kWh"
    fuel = services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request_a, "E1_7"), kind="diesel", value="14300")
    assert fuel.unit == "litre"


@pytest.mark.parametrize(
    "value, error",
    [(0.1, "value_number"), ("abc", "value_number"), ("-1", "value_number"), ("NaN", "value_number"), ("1.1234567", "value_decimals"), ("", "value_required")],
)
def test_bad_values_refused(fx, request_a, site_a, value, error):
    with pytest.raises(services.DataRequestError, match=error):
        services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request_a, "E1_1"), site=site_a, value=value)


def test_estimated_and_not_applicable_need_reason(fx, request_a, site_a):
    user, entity = fx.users["user_a"], fx.entities["A"]
    for label in ["estimated", "not_applicable"]:
        with pytest.raises(services.DataRequestError, match="reason_required"):
            services.save_answer(user, entity, rq(request_a, "E1_3"), site=site_a, value="10", label=label, reason=" ")
    answer = services.save_answer(user, entity, rq(request_a, "E1_3"), site=site_a, value="10", label="estimated", reason="Meter broken in March")
    assert answer.reason == "Meter broken in March"
    with transaction.atomic(), pytest.raises(IntegrityError):
        Answer.objects.filter(pk=answer.pk).update(reason="")


def test_not_applicable_is_exclusive(fx, request_a, site_a):
    user, entity = fx.users["user_a"], fx.entities["A"]
    q = rq(request_a, "E1_4")
    services.save_answer(user, entity, q, site=site_a, kind="lpg", value="1200")
    with pytest.raises(services.DataRequestError, match="remove_values_first"):
        services.save_answer(user, entity, q, site=site_a, label="not_applicable", reason="No other fuel")
    services.delete_answer(user, Answer.objects.get(requested_question=q))
    na = services.save_answer(user, entity, q, site=site_a, kind="lpg", value="5", label="not_applicable", reason="No other fuel")
    assert na.value is None and na.kind == ""
    with pytest.raises(services.DataRequestError, match="remove_not_applicable_first"):
        services.save_answer(user, entity, q, site=site_a, kind="lpg", value="1200")


def test_level_kind_text_and_nace_rules(fx, request_a, site_a):
    user, entity = fx.users["user_a"], fx.entities["A"]
    with pytest.raises(services.DataRequestError, match="site_required"):
        services.save_answer(user, entity, rq(request_a, "E1_1"), value="1")
    with pytest.raises(services.DataRequestError, match="no_site"):
        services.save_answer(user, entity, rq(request_a, "E1_7"), site=site_a, kind="diesel", value="1")
    with pytest.raises(services.DataRequestError, match="kind_required"):
        services.save_answer(user, entity, rq(request_a, "E1_8"), kind="water", value="1")
    with pytest.raises(services.DataRequestError, match="text_required"):
        services.save_answer(user, entity, rq(request_a, "E1_2"), site=site_a, value="300000")
    with pytest.raises(services.DataRequestError, match="use_sites"):
        services.save_answer(user, entity, rq(request_a, "P1"), value="1")
    with pytest.raises(services.DataRequestError, match="nace"):
        services.save_answer(user, entity, rq(request_a, "P2"), site=site_a, text="metal")
    assert services.save_answer(user, entity, rq(request_a, "P2"), site=site_a, text="c25.62").text == "C25.62"
    site_b = services.add_site(fx.users["user_b"], fx.entities["B"], "Plant B1", "production", "DE")
    with pytest.raises(services.DataRequestError, match="site_required"):
        services.save_answer(user, entity, rq(request_a, "E1_1"), site=site_b, value="1")


def test_saving_again_replaces_and_logs_old_and_new(fx, request_a, site_a):
    user, entity = fx.users["user_a"], fx.entities["A"]
    services.save_answer(user, entity, rq(request_a, "E1_3"), site=site_a, value="100")
    services.save_answer(user, entity, rq(request_a, "E1_3"), site=site_a, value="120.5")
    assert Answer.objects.filter(requested_question__question__key="E1_3").count() == 1
    entry = AuditLogEntry.objects.filter(action=AuditAction.UPDATE, object_type="datarequests.Answer").last()
    assert entry.old_value["value"] == "100.000000" and entry.new_value["value"] == "120.500000"


@pytest.mark.parametrize("role", ["user_b", "manager_b", "reviewer", "auditor", "other_admin"])
def test_others_cannot_answer_for_entity_a(fx, request_a, site_a, role):
    with pytest.raises(AccessDenied):
        services.save_answer(fx.users[role], fx.entities["A"], rq(request_a, "E1_3"), site=site_a, value="1")


def test_cannot_delete_answer_with_evidence(fx, request_a, site_a, media):
    user = fx.users["user_a"]
    answer = services.save_answer(user, fx.entities["A"], rq(request_a, "E1_3"), site=site_a, value="1")
    store_attachment(user, fx.entities["A"], invoice(), linked=answer)
    with pytest.raises(services.DataRequestError, match="remove_evidence_first"):
        services.delete_answer(user, answer)


# Completeness and submit --------------------------------------------------------------------------

def answer_everything(fx, request, entity, user, site, media_ok=True):
    """Answer all questions for one site, with evidence where required."""
    for status in services.entity_status(request, entity):
        q = status.question
        if q.answer_type == "sites":
            continue
        kwargs = {"site": site} if q.level == "site" else {}
        if q.answer_type == "text":
            kwargs["text"] = "25.62"
            if q.key == "E1_12":  # country of the guarantees of origin (step 57)
                kwargs["text"] = "NL"
        else:
            kwargs["text"] = "Example Energy" if q.text_required else ""
        # Every kind needs its own answer; 0 for a kind that is not used (empty is never read as 0).
        for i, kind in enumerate(services.kind_keys_of(q, request) if q.answer_type != "text" and q.kinds else [""]):
            if q.answer_type != "text":
                kwargs.update(value="10" if i == 0 else "0", kind=kind)
            answer = services.save_answer(user, entity, status.requested_question, **kwargs)
            if q.evidence_required and media_ok:
                store_attachment(user, entity, invoice(), linked=answer)


def test_no_submit_without_sites_or_answers(fx, request_a):
    with pytest.raises(IncompleteSubmission):
        submit_entity(fx.users["manager_a"], fx.entities["A"], "E1")
    statuses = services.entity_status(request_a, fx.entities["A"])
    assert all(s.blocked for s in statuses if s.question.level == "site")


def test_no_submit_with_missing_evidence_then_submit_works(fx, request_a, site_a, media):
    entity, user = fx.entities["A"], fx.users["user_a"]
    answer_everything(fx, request_a, entity, user, site_a, media_ok=False)
    with pytest.raises(IncompleteSubmission):
        submit_entity(fx.users["manager_a"], entity, "E1")
    statuses = {s.question.key: s for s in services.entity_status(request_a, entity)}
    assert statuses["E1_6"].complete and not statuses["E1_1"].complete and statuses["E1_1"].evidence_missing == 1
    for answer in Answer.objects.filter(entity=entity, requested_question__question__evidence_required=True):
        store_attachment(user, entity, invoice(), linked=answer)
    assert services.is_complete(request_a, entity)
    submit_entity(fx.users["manager_a"], entity, "E1")
    with pytest.raises(AccessDenied):
        services.save_answer(user, entity, rq(request_a, "E1_3"), site=site_a, value="99")


def test_not_applicable_needs_no_evidence(fx, request_a, site_a, media):
    entity, user = fx.entities["A"], fx.users["user_a"]
    answer_everything(fx, request_a, entity, user, site_a)
    e3 = Answer.objects.get(entity=entity, requested_question__question__key="E1_3")
    from attachments.services import attachments_for, delete_attachment

    for attachment in attachments_for(e3):
        delete_attachment(user, attachment)
    services.delete_answer(user, e3)
    services.save_answer(user, entity, rq(request_a, "E1_3"), site=site_a, label="not_applicable", reason="No gas connection")
    assert services.is_complete(request_a, entity)


def test_new_site_reopens_site_questions(fx, request_a, site_a, media):
    entity, user = fx.entities["A"], fx.users["user_a"]
    answer_everything(fx, request_a, entity, user, site_a)
    assert services.is_complete(request_a, entity)
    site2 = services.add_site(user, entity, "Office A2", "office", "NL")
    assert not services.is_complete(request_a, entity)
    services.update_site(user, site2, is_active=False)
    assert services.is_complete(request_a, entity)


# Screens and isolation -----------------------------------------------------------------------------

@pytest.fixture
def data_b(fx, request_a, media):
    site = services.add_site(fx.users["user_b"], fx.entities["B"], "Plant B1", "production", "DE")
    answer = services.save_answer(fx.users["user_b"], fx.entities["B"], rq(request_a, "E1_3"), site=site, value="5")
    attachment = store_attachment(fx.users["user_b"], fx.entities["B"], invoice(), linked=answer)
    return site, answer, attachment


def entity_b_endpoints(fx, request, data_b):
    site, answer, attachment = data_b
    b = fx.entities["B"].id
    return [
        ("get", reverse("datarequests:question", args=[b, rq(request, "P1").id]), {}),
        ("get", reverse("datarequests:question", args=[b, rq(request, "E1_7").id]), {}),
        ("get", reverse("datarequests:question_site", args=[b, rq(request, "E1_3").id, site.id]), {}),
        ("post", reverse("datarequests:question_site", args=[b, rq(request, "E1_3").id, site.id]), {"value": "1", "label": "measured"}),
        ("post", reverse("datarequests:site_add", args=[b]), {"name": "X", "site_type": "office", "country": "NL"}),
        ("post", reverse("datarequests:site_toggle", args=[site.id]), {}),
        ("post", reverse("datarequests:answer_delete", args=[answer.id]), {}),
        ("post", reverse("datarequests:evidence_add", args=[answer.id]), {"file": invoice()}),
        ("post", reverse("datarequests:evidence_delete", args=[attachment.id]), {}),
    ]


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
@pytest.mark.parametrize("index", range(9))
def test_entity_a_refused_on_entity_b(fx, client_for, request_a, data_b, role, index):
    method, url, data = entity_b_endpoints(fx, request_a, data_b)[index]
    response = getattr(client_for(fx.users[role]), method)(url, data)
    assert response.status_code in (403, 404)
    site, answer, attachment = data_b
    answer.refresh_from_db()
    assert answer.value == Decimal("5") and Site.objects.filter(entity=fx.entities["B"]).count() == 1


@pytest.mark.parametrize("role", ["reviewer", "auditor"])  # step 53: the group admin may fill in (test_step53_entity_input)
@pytest.mark.parametrize("index", range(9))
def test_group_roles_read_but_do_not_write(fx, client_for, request_a, data_b, role, index):
    method, url, data = entity_b_endpoints(fx, request_a, data_b)[index]
    response = getattr(client_for(fx.users[role]), method)(url, data)
    assert response.status_code == (200 if method == "get" else 403)


GROUP_ENDPOINTS = [("get", "datarequests:overview", {}), ("post", "datarequests:start", {"deadline": "2027-03-31"}), ("post", "datarequests:update", {})]


@pytest.mark.parametrize("role", ["user_a", "manager_a", "dual", "other_admin"])
@pytest.mark.parametrize("index", range(3))
def test_entity_roles_refused_on_group_screens(fx, client_for, period, role, index):
    approved_dma(fx, period, ("E1.1",))
    method, name, data = GROUP_ENDPOINTS[index]
    response = getattr(client_for(fx.users[role]), method)(reverse(name, args=[fx.groups["northwind"].id]), data)
    assert response.status_code in (403, 404)


@pytest.mark.parametrize("role", ["reviewer", "auditor"])
def test_readers_see_progress_but_cannot_start(fx, client_for, period, role):
    approved_dma(fx, period, ("E1.1",))
    client = client_for(fx.users[role])
    group_id = fx.groups["northwind"].id
    assert client.get(reverse("datarequests:overview", args=[group_id])).status_code == 200
    assert client.post(reverse("datarequests:start", args=[group_id]), {"deadline": "2027-03-31"}).status_code == 403
    assert not RequestedQuestion.objects.exists()


def test_full_flow_over_http(fx, client_for, period, media):
    approved_dma(fx, period, ("E1.1", "E1.3"))
    group_id = fx.groups["northwind"].id
    admin = client_for(fx.users["admin"])
    assert admin.post(reverse("datarequests:start", args=[group_id]), {"deadline": "2027-03-31"}).status_code == 302
    request = services.current_request(fx.groups["northwind"])
    assert request.deadline == DEADLINE and keys(request) == V12_BOTH

    entity = fx.entities["A"]
    user = client_for(fx.users["user_a"])
    page = user.get(reverse("submissions:entity_detail", args=[entity.id])).content.decode()
    assert "Sites of this entity" in page and "31 Mar 2027" in page
    user.post(reverse("datarequests:site_add", args=[entity.id]), {"name": "Plant A1", "site_type": "production", "country": "NL"})
    site = entity.sites.get()
    url = reverse("datarequests:question_site", args=[entity.id, rq(request, "E1_1").id, site.id])
    page = user.get(url).content.decode()
    for heading in ["What are we asking?", "Why do we ask this?", "Where can you find it?", "Example", "E1-7"]:
        assert heading in page
    response = user.post(url, {"value": "412.350,5", "label": "measured"})  # default notation 1.234,56 (SPEC 5.7)
    assert response.status_code == 302
    answer = Answer.objects.get(site=site)
    assert answer.value == Decimal("412350.5")
    bad = user.post(url, {"value": "412350.5", "label": "measured"})
    assert bad.status_code == 200 and "in your number format" in bad.content.decode()
    user.post(reverse("datarequests:evidence_add", args=[answer.id]), {"file": invoice()})
    assert services.entity_status(request, entity)[2].complete

    manager = client_for(fx.users["manager_a"])
    manager.post(reverse("submissions:submit", args=[entity.id, "E1"]))
    assert not entity.submissions.filter(status="submitted").exists()

    overview = admin.get(reverse("datarequests:overview", args=[group_id])).content.decode()
    assert "Progress per entity" in overview and entity.name in overview


def test_every_change_is_logged(fx, request_a, site_a, media):
    before = AuditLogEntry.objects.count()
    user, entity = fx.users["user_a"], fx.entities["A"]
    answer = services.save_answer(user, entity, rq(request_a, "E1_3"), site=site_a, value="1")
    services.save_answer(user, entity, rq(request_a, "E1_3"), site=site_a, value="2")
    services.delete_answer(user, answer.__class__.objects.get(pk=answer.pk))
    services.update_site(user, site_a, name="Plant A1 North")
    logged = list(AuditLogEntry.objects.order_by("id")[before:].values_list("action", flat=True))
    assert logged == [AuditAction.CREATE, AuditAction.UPDATE, AuditAction.DELETE, AuditAction.UPDATE]
    assert AuditLogEntry.objects.filter(action=AuditAction.CREATE, object_type="datarequests.DataRequest").exists()


def test_update_moves_to_new_catalogue_and_keeps_answers(fx, period, monkeypatch):
    v1 = QuestionCatalogue.objects.get(version="v1")
    monkeypatch.setattr(services, "current_catalogue", lambda: v1)
    request = start(fx, period, material=("E1.1",))
    site = services.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")
    answer = services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request, "E1"), site=site, value="100")
    monkeypatch.undo()
    assert request.catalogue == v1 and "E9" not in keys(request) and services.needs_update(request)

    services.update_request(fx.users["admin"], request)
    request.refresh_from_db()
    assert request.catalogue.version == "v14" and not services.needs_update(request)
    assert keys(request) == V12_E1_1
    assert all(r.question.catalogue.version == "v14" for r in request.requested_questions.select_related("question__catalogue"))
    answer.refresh_from_db()
    assert answer.requested_question == rq(request, "E1_1") and answer.value == Decimal("100")
    entry = AuditLogEntry.objects.filter(action=AuditAction.UPDATE, object_type="datarequests.DataRequest").last()
    assert entry.old_value["catalogue"] == "v1" and entry.new_value["catalogue"] == "v14"


def test_migration_moves_a_v2_request_to_v3_with_its_answers(fx, period, monkeypatch):
    import importlib
    import json

    from django.apps import apps

    migration = importlib.import_module("datarequests.migrations.0007_load_question_catalogue_v3")
    v2, v3 = (QuestionCatalogue.objects.get(version=v) for v in ("v2", "v3"))
    monkeypatch.setattr(services, "current_catalogue", lambda: v2)
    request = start(fx, period, material=("E1.1",))
    site = services.add_site(fx.users["user_a"], fx.entities["A"], "Plant A1", "production", "NL")
    answer = services.save_answer(fx.users["user_a"], fx.entities["A"], rq(request, "E9"), site=site, value="0.312")
    monkeypatch.undo()

    migration.move_requests(apps, v3, json.loads(migration.FILE.read_text("utf-8")))
    request.refresh_from_db()
    answer.refresh_from_db()
    assert request.catalogue == v3 and keys(request) == ["P1", "P2", "E1_1", "E1_2", "E1_3", "E1_4", "E1_5", "E1_7", "E1_8", "E1_9"]
    assert answer.requested_question == rq(request, "E1_9") and answer.value == Decimal("0.312")


def test_a_kind_left_empty_is_not_delivered_and_0_is(fx, request_a, site_a, media):
    """Owner decision 10 Dec 2026: every kind needs a value; 0 is a valid answer, an empty field is not."""
    entity, user = fx.entities["A"], fx.users["user_a"]
    e8 = rq(request_a, "E1_8")
    services.save_answer(user, entity, e8, kind="r32", value="1.2")
    status = next(s for s in services.entity_status(request_a, entity) if s.question.key == "E1_8")
    assert not status.complete and "r410a" in status.slots[0].missing_kinds
    for kind in status.question.kind_keys:
        if kind != "r32":
            answer = services.save_answer(user, entity, e8, kind=kind, value="0")
            store_attachment(user, entity, invoice(), linked=answer)
    store_attachment(user, entity, invoice(), linked=Answer.objects.get(entity=entity, kind="r32"))
    status = next(s for s in services.entity_status(request_a, entity) if s.question.key == "E1_8")
    assert status.complete and Answer.objects.get(entity=entity, kind="r410a").value == 0


def test_not_applicable_closes_a_question_with_kinds(fx, request_a, site_a):
    entity, user = fx.entities["A"], fx.users["user_a"]
    services.save_answer(user, entity, rq(request_a, "E1_8"), label="not_applicable", reason="No cooling installations")
    status = next(s for s in services.entity_status(request_a, entity) if s.question.key == "E1_8")
    assert status.slots[0].answered and status.slots[0].missing_kinds == []
