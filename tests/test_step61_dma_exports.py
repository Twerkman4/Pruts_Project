"""DMA results as a management table, exports to Excel and Word, IRO information popover, Word tables in the
sustainability statement (SPEC 5.2 and 5.12, tasks/step-61-dma-results-and-word-tables.md)."""

import io

import pytest
from django.urls import reverse
from docx import Document
from openpyxl import load_workbook

from audit.models import AuditAction, AuditLogEntry
from materiality import report
from materiality import services as dma_services
from tests.test_datarequests import approved_dma


@pytest.fixture
def period(fx):
    return fx.periods[("northwind", "fy2026")]


@pytest.fixture
def dma(fx, period):
    """E1.1 material on impact (4/1), S1.1 material on both sides (after a rescore), the rest not material."""
    admin = fx.users["admin"]
    assessment = dma_services.start_assessment(admin, period.group, period)
    for item in assessment.items.select_related("sub_topic"):
        scores = {"E1.1": (4, 1), "S1.1": (3, 5)}.get(item.code, (1, 2))
        dma_services.assess_item(admin, item, *scores, "Workshop with the management team, 12 Nov 2026.")
    e11 = assessment.items.get(sub_topic__code="E1.1")
    dma_services.add_iro(admin, e11, description="GHG emissions from our plants", iro_type="impact", actuality="actual",
                         effect="negative", value_chain_location="own_operations", time_horizon="short")
    dma_services.add_iro(admin, e11, description="Carbon price raises energy cost", iro_type="risk",
                         value_chain_location="own_operations", time_horizon="medium")
    return dma_services.approve(admin, assessment)


def test_rows_give_the_side_and_the_conclusion(fx, dma):
    rows = {r.code: r for r in report.rows(dma)}
    assert (rows["E1.1"].side, rows["E1.1"].conclusion) == ("impact", "material")
    assert (rows["S1.1"].side, rows["S1.1"].conclusion) == ("both", "material")
    assert (rows["E1.2"].side, rows["E1.2"].conclusion) == ("none", "not_material")
    assert (rows["E1.1"].count_impact, rows["E1.1"].count_risk, rows["E1.1"].count_opportunity) == (1, 1, 0)
    # the conclusion is the rule of SPEC 5.2, never something else
    for r in rows.values():
        assert (r.conclusion == "material") == bool(dma_services.item_is_material(r.item, dma))


def test_result_page_keeps_the_matrix_and_shows_the_table(fx, client_for, period, dma):
    page = client_for(fx.users["admin"]).get(reverse("materiality:result", args=[period.group.id, period.id])).content.decode()
    assert 'class="matrix"' in page and "Results per sub-topic" in page
    assert "Threshold reached on" in page and "Impact and financial" in page
    assert reverse("materiality:result_xlsx", args=[period.group.id, period.id]) in page


def test_excel_export(fx, client_for, period, dma):
    response = client_for(fx.users["reviewer"]).get(reverse("materiality:result_xlsx", args=[period.group.id, period.id]))
    assert response.status_code == 200 and response["Content-Type"].startswith("application/vnd.openxmlformats-officedocument.spreadsheetml")
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["Summary", "Results", "Matrix", "IROs"]
    results = list(book["Results"].values)
    assert results[0][:7] == ("Topic", "Code", "Sub-topic", "Impact", "Financial", "Threshold reached on", "Conclusion")
    e11 = next(r for r in results if r[1] == "E1.1")
    assert e11[3] == 4 and e11[4] == 1 and e11[6] == "Material"  # scores stay numbers
    matrix = list(book["Matrix"].values)
    assert matrix[1][0] == 5 and "E1.1" in matrix[2][1]  # impact 4, financial 1
    iros = list(book["IROs"].values)
    assert [r[3] for r in iros[1:]] == ["Impact (Actual, Negative)", "Risk"]
    assert AuditLogEntry.objects.filter(action=AuditAction.EXPORT, new_value__export="dma_result_xlsx").count() == 1


def test_word_export_has_tables_and_bold_iro_labels(fx, client_for, period, dma):
    response = client_for(fx.users["auditor"]).get(reverse("materiality:result_docx", args=[period.group.id, period.id]))
    assert response.status_code == 200
    doc = Document(io.BytesIO(response.content))
    assert len(doc.tables) == 2  # the results table and the matrix
    assert doc.tables[0].rows[0].cells[0].text == "Topic"
    assert doc.tables[1].rows[0].cells[0].text == "Impact score"
    labels = [(r.text, r.bold) for p in doc.paragraphs for r in p.runs if r.text.startswith(("Impact (", "Risk:"))]
    assert ("Impact (Actual, Negative): ", True) in labels and ("Risk: ", True) in labels
    assert doc.sections[0].header.paragraphs[0].text == ""  # approved: no DRAFT
    assert AuditLogEntry.objects.filter(action=AuditAction.EXPORT, new_value__export="dma_result_docx").count() == 1


@pytest.mark.parametrize("role", ["user_a", "manager_a", "other_admin"])
def test_entities_and_other_tenants_cannot_download(fx, client_for, period, dma, role):
    for name in ("materiality:result_xlsx", "materiality:result_docx", "materiality:result"):
        assert client_for(fx.users[role]).get(reverse(name, args=[period.group.id, period.id])).status_code in (403, 404)
    assert not AuditLogEntry.objects.filter(action=AuditAction.EXPORT).exists()


def test_iro_explanation_is_in_a_popover(fx, client_for, period, dma):
    item = dma.items.get(sub_topic__code="E1.1")
    page = client_for(fx.users["admin"]).get(reverse("materiality:item_detail", args=[period.group.id, item.id])).content.decode()
    assert 'class="info-tip"' in page and "Three types of IRO" in page
    assert "<strong>Impact:</strong> GHG emissions" in page and "<strong>Risk:</strong> Carbon price" in page
    # the long help texts no longer stand under the fields
    assert page.count("Impacts only. Actual:") == 1  # once, inside the popover


def test_statement_numbers_are_word_tables_with_aligned_figures(fx, period):
    from core.docx_tables import add_table

    doc = Document()
    table = add_table(doc, ["Breakdown", "Unit", "Value"], [["Total", "tCO2e", "12,5"]], numeric=(2,))
    header = table.rows[0]
    assert header._tr.trPr is not None and header._tr.trPr.xml.count("tblHeader") == 1  # repeats on each page
    assert table.rows[1].cells[2].paragraphs[0].alignment == 2  # right
    assert header.cells[0].paragraphs[0].runs[0].bold
