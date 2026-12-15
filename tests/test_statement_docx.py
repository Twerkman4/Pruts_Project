"""Draft sustainability statement in Word (step 44, SPEC 5.12). ESRS 2 first, then the material topics in ESRS order;
the group's answers word for word, items, numbers from the fact layer, phase-in lines and "Not provided"; DRAFT until
the period is approved; group roles only; every download in the audit trail."""

import io
from types import SimpleNamespace
import json
from decimal import Decimal
from pathlib import Path

import pytest
from django.urls import reverse
from docx import Document

from access.policy import AccessDenied
from audit.models import AuditAction, AuditLogEntry
from core.numbers import parse
from disclosures import services as disclosures
from disclosures.models import Policy
from esrs import services as esrs
from facts import statement
from tests.test_calculations import answered, period, request_, run  # noqa: F401 (shared scenario)

EMISSIONS = json.loads((Path(__file__).parent / "fixtures" / "step05_emissions.json").read_text(encoding="utf-8"))


@pytest.fixture
def group(fx):
    return fx.groups["northwind"]


@pytest.fixture
def filled(fx, group, period, run):  # noqa: F811
    admin = fx.users["admin"]
    esrs.set_group_column(admin, period, "other_undertakings")
    general = disclosures.start_section(admin, group, period, "ESRS2")
    disclosures.save_answer(admin, general, "ESRS26_GOV-3_01", text="Fictional due diligence mapping of the group.")
    disclosures.save_answer(admin, general, "ESRS26_GOV-1_01", amount=Decimal("37.5"))
    climate = disclosures.start_section(admin, group, period, "E1")
    disclosures.save_item(admin, climate, Policy, {"name": "Fictional energy policy", "key_contents": "Use less gas.",
                                                   "scope": "All sites."}, {"iros": [], "sub_topics": []})
    return general, climate


def _doc(content):
    return Document(io.BytesIO(content))


def _text(doc):
    """Paragraphs, header and table cells: policies, actions and targets are label and value tables since step 61."""
    cells = "\n".join(c.text for table in doc.tables for row in table.rows for c in row.cells)
    return "\n".join(p.text for p in doc.paragraphs) + "\n".join(p.text for p in doc.sections[0].header.paragraphs) + "\n" + cells


def test_order_answers_items_and_not_provided(fx, group, period, filled):
    doc = _doc(statement.build(fx.users["admin"], group, period))
    headings = [p.text for p in doc.paragraphs if p.style.name == "Heading 1"]
    assert headings[0].startswith("ESRS 2") and headings[1].startswith("ESRS E1")
    assert len(headings) == 2  # only E1 is material in the scenario
    text = _text(doc)
    assert "Fictional due diligence mapping of the group." in text
    assert "37.5" in text or "37,5" in text  # in the notation of the user
    assert "Fictional energy policy" in text and "Use less gas." in text
    assert "Not provided." in text
    assert "Consolidated: one sustainability statement" in text  # derived BP-1_01
    assert "SBM-1" not in [p.text.split(" ")[0] for p in doc.paragraphs if p.style.name == "Heading 2"]  # not in the tool (SPEC 9)


def test_scope_1_total_matches_the_hand_calculation(fx, group, period, filled):
    doc = _doc(statement.build(fx.users["admin"], group, period))
    expected = sum(Decimal(EMISSIONS["expected_totals_tonnes"][e]["scope1"]) for e in ("A", "B"))
    # the table directly after the heading of E1-8_01 holds the group's scope 1 by breakdown
    body = doc.element.body
    tables = {id(t._tbl): t for t in doc.tables}
    found = None
    for i, el in enumerate(body):
        if el.tag.endswith("}p") and "ESRS26_E1-8_01" in "".join(el.itertext()):
            nxt = body[i + 1]
            found = tables.get(id(nxt)) or next(t for t in doc.tables if t._tbl is nxt)
            break
    assert found is not None
    total = sum(parse(r.cells[2].text) for r in found.rows[1:] if r.cells[1].text == "tCO2e")
    assert total == expected


def test_omitted_line_and_draft_mark(fx, group, period, filled):
    admin = fx.users["admin"]
    esrs.set_omitted(admin, period, "ESRS26_E1-11_03", True, "First years (ESRS 1 par. 127).")
    doc = _doc(statement.build(admin, group, period))
    assert "Omitted (phase-in)." in _text(doc)
    assert doc.sections[0].header.paragraphs[0].text == "DRAFT"


def test_no_draft_mark_after_approval(fx, group, period, filled, monkeypatch):
    monkeypatch.setattr("review.services.live_approval", lambda p: SimpleNamespace(run_id=None))
    doc = _doc(statement.build(fx.users["admin"], group, period))
    assert doc.sections[0].header.paragraphs[0].text == ""
    assert "The period is approved in the tool." in _text(doc)


def test_group_roles_only_and_logged(fx, client_for, group, period, filled):
    url = reverse("facts:statement_docx", args=[group.id])
    for user in ("admin", "reviewer", "auditor"):
        response = client_for(fx.users[user]).get(url)
        assert response.status_code == 200
        assert response["Content-Type"].startswith("application/vnd.openxmlformats-officedocument.wordprocessingml")
    for user in ("user_a", "manager_a", "other_admin"):
        assert client_for(fx.users[user]).get(url).status_code in (403, 404)
        with pytest.raises(AccessDenied):
            statement.build(fx.users[user], group, period)
    logged = AuditLogEntry.objects.filter(action=AuditAction.EXPORT, new_value__export="statement_docx")
    assert logged.count() == 3
    page = client_for(fx.users["admin"]).get(reverse("esrs:overview", args=[group.id])).content.decode()
    assert url in page
