"""Draft sustainability statement in Word (step 44, SPEC 5.12). A read model: it stores nothing and writes no text of
its own. ESRS 2 basis first, then the material topics, in ESRS order. Per disclosure requirement: the group's answers
word for word, the policies, actions and targets, the group's numbers from the fact layer and a line per datapoint
left out by phase-in. A missing answer shows "Not provided". "DRAFT" on every page while the period is not approved.

Numbers are sums of exact decimals from the fact layer (the same columns as the comparison, step 42)."""

from decimal import Decimal
from io import BytesIO

from docx import Document

from access.policy import Action, require
from core.numbers import format_number
from core.texts import t
from disclosures import structure
from disclosures.models import DisclosureSection
from esrs import catalogue

from . import services
from .compare import _totals

ITEM_FIELDS = {"policies": structure.POLICY_FIELDS, "actions": structure.ACTION_FIELDS, "targets": structure.TARGET_FIELDS}
KIND_OF_GDR = {v: k for k, v in structure.GDR.items()}  # "GDR-P" -> "policies"
ANSWER_LINES = ("NAR-", "GRA-")  # the group's own answers are shown as answers, not in the number tables


def _value_text(value):
    if isinstance(value, bool):
        return t("disclosures.answer.yes") if value else t("disclosures.answer.no")
    if isinstance(value, Decimal):
        return format_number(value)
    if value in ("yes", "no"):
        return t(f"disclosures.answer.{value}")
    return str(value)


def _part_label(part):
    """The label of a part (a fuel, a time horizon, a gender); a country code stays as it is."""
    from core.texts import MissingText

    try:
        return t(f"disclosures.part.{part}")
    except MissingText:
        return part


class Statement:
    def __init__(self, actor, group, period):
        require(actor, Action.VIEW_GROUP, group)  # group roles only; entity users never see the group's answers
        from esrs.services import omitted_ids
        from review.services import live_approval

        from disclosures.esrs2 import derived, material_topics

        self.group, self.period = group, period
        self.catalogue = catalogue.load()
        self.omitted = omitted_ids(period)
        self.draft = live_approval(period) is None
        self.topics = [structure.GENERAL] + material_topics(period)
        self.sections = {s.topic_code: s for s in DisclosureSection.objects.filter(period=period)}
        self.derived = {d.datapoint_id: d.value for d in derived(period)}
        self.answers = {}
        for section in self.sections.values():
            for a in section.answers.order_by("datapoint_id", "part"):
                self.answers.setdefault(a.datapoint_id, []).append(a)
        from esrs.models import DatapointAnswer

        for a in DatapointAnswer.objects.filter(period=period).order_by("datapoint_id", "part"):
            self.answers.setdefault(a.datapoint_id, []).append(a)
        facts = [f for f in services.facts(actor, group, period) if not f.line.startswith(ANSWER_LINES)]
        self.numbers = {}
        for (datapoint, dims, unit), amount in sorted(_totals(facts).items()):
            self.numbers.setdefault(datapoint, []).append((dims, unit, amount))
        self.asks = {a.datapoint_id: (topic, a) for topic in structure.SECTION_TOPICS
                     for r in structure.narrative_for(topic).values() for a in r.asks}

    # What one datapoint shows ------------------------------------------------------------------------------------

    def _applies(self, datapoint_id):
        topic, ask = self.asks.get(datapoint_id, (None, None))
        section = self.sections.get(topic)
        return ask is None or section is None or structure.applies(ask, section)

    def _answer_lines(self, datapoint_id):
        lines = []
        for a in self.answers.get(datapoint_id, []):
            prefix = f"{_part_label(a.part)}: " if a.part else ""
            if a.not_applicable:
                lines.append(prefix + t("statement.not_applicable", reason=getattr(a, "not_applicable_reason", None) or getattr(a, "reason", "")))
                continue
            value = getattr(a, "amount", None)
            if value is None:
                value = getattr(a, "value", None)
            parts = [_value_text(v) for v in (value, getattr(a, "year", None)) if v is not None]
            if a.text.strip():
                parts.append(_value_text(a.text.strip()))
            if parts:
                lines.append(prefix + " · ".join(parts))
        return lines

    def items(self, topic, kind):
        section = self.sections.get(topic)
        if section is None:
            return [], ""
        return list(getattr(section, kind).all()), getattr(section, f"no_{kind}_reason")

    # The document -----------------------------------------------------------------------------------------------

    def build(self) -> bytes:
        doc = Document()
        if self.draft:
            doc.sections[0].header.paragraphs[0].text = t("statement.draft")
        doc.add_heading(t("statement.title"), level=0)
        doc.add_paragraph(t("statement.subtitle", group=self.group.name, period=self.period.name,
                            start=self.period.start_date.isoformat(), end=self.period.end_date.isoformat()))
        doc.add_paragraph(t("statement.draft_note") if self.draft else t("statement.approved_note"))
        doc.add_paragraph(t("statement.how_made"))
        topics = {tp["code"]: tp for tp in self.catalogue.topics}
        for code in self.topics:
            topic = topics[code]
            doc.add_heading(f'{topic["standard"]} {topic["title"]}', level=1)
            for dr in topic["disclosure_requirements"]:
                if code == structure.GENERAL and dr["code"] not in structure.ESRS2_DRS:
                    continue
                datapoints = [d for d in self.catalogue.datapoints if d["topic"] == code and d["dr"] == dr["code"]]
                if not datapoints:
                    continue
                doc.add_heading(f'{dr["code"]} {dr["title"]}', level=2)
                for d in datapoints:
                    self._datapoint(doc, code, d)
        out = BytesIO()
        doc.save(out)
        return out.getvalue()

    def _datapoint(self, doc, topic, d):
        datapoint_id = d["id"]
        if ".GDR-" in datapoint_id:
            return self._items(doc, topic, KIND_OF_GDR[datapoint_id.split(".")[1]], d)
        if not self._applies(datapoint_id):
            return
        heading = doc.add_paragraph()
        heading.add_run(d["name"]).bold = True
        heading.add_run(f"  ({datapoint_id} · {services.reference(datapoint_id)})")
        if datapoint_id in self.omitted:
            doc.add_paragraph(t("statement.omitted"))
        elif datapoint_id in self.derived:
            for line in self.derived[datapoint_id].split("\n"):
                doc.add_paragraph(line)
        elif datapoint_id in self.answers:
            for line in self._answer_lines(datapoint_id) or [t("statement.not_provided")]:
                doc.add_paragraph(line)
        elif datapoint_id in self.numbers:
            table = doc.add_table(rows=1, cols=3)
            table.style = "Table Grid"
            for cell, key in zip(table.rows[0].cells, ("statement.col.breakdown", "statement.col.unit", "statement.col.value")):
                cell.text = t(key)
            for dims, unit, amount in self.numbers[datapoint_id]:
                row = table.add_row().cells
                row[0].text, row[1].text, row[2].text = " · ".join(dims) or t("statement.total"), unit, format_number(amount)
        else:
            doc.add_paragraph(t("statement.not_provided"))

    def _items(self, doc, topic, kind, d):
        heading = doc.add_paragraph()
        heading.add_run(d["name"]).bold = True
        if f"ESRS26_{topic}.{structure.GDR[kind]}" in self.omitted:
            doc.add_paragraph(t("statement.omitted"))
            return
        items, reason = self.items(topic, kind)
        if not items:
            doc.add_paragraph(reason.strip() or t("statement.not_provided"))
            return
        for item in items:
            doc.add_heading(item.name, level=3)
            for field, field_dp in ITEM_FIELDS[kind].items():
                value = getattr(item, field, None)
                if value in (None, "") or (field == "related_to_water_stress" and topic != "E3"):
                    continue
                p = doc.add_paragraph()
                p.add_run(f"{self.catalogue.datapoint(field_dp)['name']}: ").bold = True
                p.add_run(_value_text(value))
            if kind == "targets":
                for v in item.values.order_by("kind", "year"):
                    doc.add_paragraph(t("statement.target_value", kind=t(f"disclosures.value_kind.{v.kind}"), year=v.year,
                                        value=format_number(v.value), unit=item.unit))


def build(actor, group, period) -> bytes:
    return Statement(actor, group, period).build()
