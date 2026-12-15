"""Step 64 (SPEC 5.3, 5.5): catalogue v14 (source and version with the supplier factor E1_9; E1_13 electricity fed into
the grid), evidence per row (open, upload, replace, source reference), the scope 1 and 2 explanation and subtotals in
the input grid. Expected values are calculated by hand in each test."""

from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from attachments.models import Attachment
from attachments.services import attachments_for, store_attachment
from audit.models import AuditAction, AuditLogEntry
from calculations import energy_mix, engine
from core.texts import t
from datarequests import grid, services
from datarequests.services import DataRequestError
from tests.conftest import logged_in_client
from tests.test_calculations import FIXTURE, answered, period, request_  # noqa: F401 (shared scenario fixtures)


def _a(i, key, value, unit="kWh", site=1):
    return engine.AnswerIn(i, 1, site, "NL", key, "", Decimal(value), unit, "measured")


def _mix(result):
    lines = [energy_mix.LineIn(e.carrier, e.mwh, e.renewable_mwh, e.status, "NL") for e in result.energy]
    return energy_mix.calculate(lines, mixes={})


# Own generation: own use and fed into the grid --------------------------------------------------------------------


def test_own_use_is_made_minus_fed_into_the_grid(db):
    # 95,000 kWh made, 30,000 kWh fed in: own use 65,000 kWh = 65 MWh; production 95 MWh.
    mix = _mix(engine.calculate([_a(1, "E1_6", "95000"), _a(2, "E1_13", "30000")], []))
    assert mix.totals["total"] == Decimal("65")
    assert mix.totals["renewable"] == Decimal("65")
    assert mix.totals["renewable_production"] == Decimal("95")


def test_without_e1_13_everything_is_own_use(db):
    mix = _mix(engine.calculate([_a(1, "E1_6", "95000")], []))
    assert mix.totals["total"] == Decimal("95") and mix.totals["renewable_production"] == Decimal("95")


def test_fed_in_more_than_made_is_flagged_and_counts_nowhere(db):
    result = engine.calculate([_a(1, "E1_6", "10000"), _a(2, "E1_13", "12000")], [])
    assert {e.status for e in result.energy} == {"exported_exceeds"}
    mix = _mix(result)
    assert mix.totals["total"] == Decimal("0") and mix.totals["renewable_production"] == Decimal("0")
    assert len(mix.open) == 2


def test_fed_in_without_made_on_site_is_flagged(db):
    result = engine.calculate([_a(2, "E1_13", "500")], [])
    assert [e.status for e in result.energy] == ["exported_exceeds"]


def test_another_site_is_not_mixed_in(db):
    mix = _mix(engine.calculate([_a(1, "E1_6", "95000", site=1), _a(2, "E1_13", "30000", site=2)], []))
    assert mix.totals["total"] == Decimal("95")  # site 2 has no production: its line is flagged, site 1 keeps 95


def test_v14_asks_e1_13_with_energy_and_needs_a_source_with_the_supplier_factor(fx, answered):
    assert answered.catalogue.version == "v14"
    keys = [rq.question.key for rq in answered.requested_questions.select_related("question")]
    assert keys.index("E1_13") == keys.index("E1_6") + 1
    rq = answered.requested_questions.get(question__key="E1_9")
    site = fx.entities["B"].sites.get(name="Plant B1")
    with pytest.raises(DataRequestError, match="answer.error.text_required"):
        services.save_answer(fx.users["user_b"], fx.entities["B"], rq, site=site, value="0.250")
    answer = services.save_answer(fx.users["user_b"], fx.entities["B"], rq, site=site, value="0.250", text="Fuel mix 2026 v2")
    assert answer.text == "Fuel mix 2026 v2"


def test_supplier_factor_is_used_and_residual_mix_stays_the_fallback(db):
    result = engine.calculate([_a(1, "E1_1", "1000"), _a(2, "E1_9", "0.3", "kg_co2e_per_kwh")], [])
    market = [line for line in result.emissions if line.method == "market_based"]
    assert market[0].factor_source == "supplier_factor" and market[0].kg_co2e == Decimal("300")  # 1,000 x 0.3
    fallback = [line for line in engine.calculate([_a(1, "E1_1", "1000")], []).emissions if line.method == "market_based"]
    assert fallback[0].factor_source != "supplier_factor"


# Evidence per row --------------------------------------------------------------------------------------------------


def _answer(fx, answered, key="E1_1"):
    site = fx.entities["A"].sites.get(name="Plant A1")
    rq = answered.requested_questions.get(question__key=key)
    return services.save_answer(fx.users["user_a"], fx.entities["A"], rq, site=site, value="1000")


def test_source_reference_is_saved_from_the_grid_and_logged(fx, answered):
    answer = _answer(fx, answered)
    client = logged_in_client(fx.users["user_a"])
    row_key = f"{answer.requested_question_id}-{answer.site_id}-_"
    url = reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"])
    client.post(url, {"action": "save", f"v-{row_key}": "1000", f"l-{row_key}": "measured", f"s-{row_key}": "Invoice 2026-114"})
    answer.refresh_from_db()
    assert answer.source == "Invoice 2026-114"
    entry = AuditLogEntry.objects.filter(object_type="datarequests.Answer", object_id=str(answer.id)).order_by("id").last()
    assert entry.new_value["source"] == "Invoice 2026-114"
    assert 'value="Invoice 2026-114"' in client.get(url).content.decode()


def test_a_source_reference_counts_as_evidence(fx, answered):
    """Step 68 (owner's decision, 15 December 2026) replaces the rule of step 64: a source reference is enough."""
    answer = _answer(fx, answered)
    services.save_answer(fx.users["user_a"], fx.entities["A"], answer.requested_question, site=answer.site, value="1000",
                         source="Invoice 2026-114")
    row = next(r for s in grid.build(answered, fx.entities["A"], "E1") for r in s.rows if r.answer and r.answer.id == answer.id)
    assert not row.evidence_missing and row.check == "done"


def test_open_and_replace_a_file_in_the_row(fx, answered):
    answer = _answer(fx, answered)
    user = fx.users["user_a"]
    old = store_attachment(user, fx.entities["A"], SimpleUploadedFile("invoice.pdf", b"old"), linked=answer)
    client = logged_in_client(user)
    page = client.get(reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"])).content.decode()
    assert reverse("datarequests:evidence_file", args=[old.id]) in page and t("grid.evidence.replace") in page
    response = client.get(reverse("datarequests:evidence_file", args=[old.id]))
    assert response.status_code == 200 and b"".join(response.streaming_content) == b"old"
    assert AuditLogEntry.objects.filter(action=AuditAction.EXPORT, object_id=str(old.id)).exists()
    client.post(reverse("datarequests:evidence_replace", args=[old.id]), {"file": SimpleUploadedFile("invoice-2.pdf", b"new")})
    files = list(attachments_for(answer))
    assert [f.original_name for f in files] == ["invoice-2.pdf"] and not Attachment.objects.filter(pk=old.id).exists()


@pytest.mark.parametrize("key", ["user_b", "manager_b", "other_admin"])
def test_another_entity_cannot_open_or_replace_a_file(fx, answered, key):
    answer = _answer(fx, answered)
    attachment = store_attachment(fx.users["user_a"], fx.entities["A"], SimpleUploadedFile("invoice.pdf", b"secret"), linked=answer)
    client = logged_in_client(fx.users[key])
    assert client.get(reverse("datarequests:evidence_file", args=[attachment.id])).status_code in (403, 404)
    response = client.post(reverse("datarequests:evidence_replace", args=[attachment.id]), {"file": SimpleUploadedFile("x.pdf", b"x")})
    assert response.status_code in (403, 404)
    assert Attachment.objects.filter(pk=attachment.id).exists()


def test_group_readers_may_open_but_not_replace(fx, answered):
    answer = _answer(fx, answered)
    attachment = store_attachment(fx.users["user_a"], fx.entities["A"], SimpleUploadedFile("invoice.pdf", b"x"), linked=answer)
    client = logged_in_client(fx.users["reviewer"])
    assert client.get(reverse("datarequests:evidence_file", args=[attachment.id])).status_code == 200
    response = client.post(reverse("datarequests:evidence_replace", args=[attachment.id]), {"file": SimpleUploadedFile("x.pdf", b"x")})
    assert response.status_code == 403
    assert Attachment.objects.filter(pk=attachment.id).exists()


# Presentation --------------------------------------------------------------------------------------------------------


def test_scope_explanation_and_subtotals_in_the_e1_grid(fx, answered):
    page = logged_in_client(fx.users["user_a"]).get(reverse("datarequests:topic", args=[fx.entities["A"].id, "E1"])).content.decode()
    assert t("grid.scope.title") in page and t("grid.scope.scope1") in page and t("grid.scope.scope2") in page
    rows = [r for s in grid.build(answered, fx.entities["A"], "E1") for r in s.rows]
    with_totals = [r for r in rows if r.subtotals]
    assert with_totals  # every question with several kinds and saved values gets one subtotal per location
    for row in with_totals:
        group = [r for r in rows if r.requested_question.id == row.requested_question.id and r.site == row.site]
        assert row is group[-1]
        expected = {}
        for r in group:
            if r.answer and r.answer.value is not None and r.answer.label != "not_applicable":
                expected[r.answer.unit] = expected.get(r.answer.unit, Decimal("0")) + r.answer.value
        assert [u for u, _ in row.subtotals] == sorted(expected)
    assert 'class="subtotal-row' in page
