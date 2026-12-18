"""Input grid per topic (SPEC 5.3, step 10): all questions of one topic for one entity in one grid.

The grid only reads and writes through the answer service, so validation, rights, locking and the audit trail are the
same as on the screen per question. Saving is all or nothing: one wrong cell and nothing is stored.
"""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.db import transaction

from access.policy import Action, decide, require

from core import numbers
from core.texts import t

from . import groups, services
from .kinds import is_matrix_question
from .models import Answer, AnswerLabel, AnswerType, Level

PROFILE_TOPIC = "ESRS2"
ESRS_ORDER = ["ESRS2", "E1", "E2", "E3", "E4", "E5", "S1", "S2", "S3", "S4", "G1"]  # simplified ESRS (2026/1563)


def topic_order(topic):
    """Sort key: the order of the simplified ESRS (profile first, then E1 to E5, S1 to S4, G1). Step 39."""
    return (ESRS_ORDER.index(topic) if topic in ESRS_ORDER else len(ESRS_ORDER), topic)


def topic_of(question) -> str:
    """The topic of a question, from its first ESRS reference: 'E1-7' -> 'E1', 'ESRS 2 SBM-1' -> 'ESRS2'."""
    refs = question.esrs_references or []
    if not refs:
        return PROFILE_TOPIC
    first = refs[0].replace(" ", "")
    if first.startswith("ESRS2"):
        return PROFILE_TOPIC
    return first.split("-")[0]


@dataclass
class Row:
    key: str  # name of the inputs of this row: <requested question>-<site or 0>-<kind or _>
    status: object  # services.QuestionStatus
    site: object
    kind: str
    answer: Answer | None
    evidence_missing: bool = False
    value: str = ""
    text: str = ""
    label: str = ""  # step 68: empty until there is an answer; Save stores "measured" when a value has no label
    reason: str = ""
    source: str = ""  # step 64: where the number comes from, in the evidence column
    error: str = ""  # language-file key
    preview: list = field(default_factory=list)
    evidence: list = field(default_factory=list)  # attachments of the answer, shown in the help panel (step 33)
    previous: str = ""  # the answer of the previous period, read only (SPEC 5.11, step 42); empty: none
    none_group: str = ""  # step 56: rows of one question and site that the button "None of these" fills with 0
    none_first: bool = False  # the first row of that group carries the button
    mwh: str = ""  # step 56: the energy of this row in MWh, only in the preview
    warning: str = ""  # language-file key of a warning that does not block saving (step 57)
    # Step 64, presentation only: rows of one question at one location share a shade; the kinds after the first show
    # only their kind; the last kind row carries the subtotal of the saved values per unit (exact decimals).
    shade: int = 0
    repeat: bool = False
    subtotals: list = field(default_factory=list)
    subtotal_label: str = ""
    group: str = ""  # step 65: accordion group of the question (datarequests/groups.py)

    @property
    def check(self):
        """Step 68: the status of the row in the column Check: error, open, evidence (missing) or done."""
        if self.error:
            return "error"
        if self.answer is None:
            return "open"
        return "done"  # step 71: evidence is checked once per group, on the group's own line

    @property
    def data_id(self):
        """The ESRS datapoint this row feeds (facts/mapping.py), without the prefix: 'S1-5_03'. Empty when none."""
        from facts.mapping import question_datapoint

        found = question_datapoint(self.question.key, self.kind) or ""
        return found.replace("ESRS26_", "")

    @property
    def is_part(self):
        """A kind of a question with several kinds: indented under the question, with a total below (step 68)."""
        return bool(self.none_group)

    @property
    def is_open(self):
        """Still to do: no answer yet or a cell with an error (filter 'Show only open rows'). Missing evidence is shown
        once per group since step 71 (Group.evidence_missing)."""
        return self.answer is None or bool(self.error)

    @property
    def group_key(self):
        """The key of the group fields this row belongs to (step 71)."""
        return _row_group_key(self)

    @property
    def question(self):
        return self.status.question

    @property
    def requested_question(self):
        return self.status.requested_question

    @property
    def unit(self):
        return self.question.unit_for(self.kind)

    @property
    def has_value(self):
        return self.question.answer_type == AnswerType.NUMBER

    @property
    def has_text(self):
        return self.question.answer_type == AnswerType.TEXT or self.question.needs_text(self.kind)


def _exact_sum(rows):
    """The sum of the saved values of these cells, or None when one of them has no saved value (empty is not 0)."""
    total = Decimal("0")
    for row in rows:
        a = row.answer
        if a is None or a.value is None or a.label == AnswerLabel.NOT_APPLICABLE:
            return None
        total += a.value
    return total


@dataclass
class MatrixLine:
    part: str  # the member of the second axis, for example 'permanent'
    cells: list  # Row per column, in column order

    @property
    def data_id(self):
        ids = []
        for row in self.cells:
            if row.data_id and row.data_id not in ids:
                ids.append(row.data_id)
        return " / ".join(ids)

    @property
    def total(self):
        found = _exact_sum(self.cells)
        return None if found is None else _value_text(found)

    @property
    def check(self):
        states = {r.check for r in self.cells}
        for state in ("error", "open"):
            if state in states:
                return state
        return "done"

    @property
    def is_open(self):
        return any(r.is_open for r in self.cells)

    @property
    def unit(self):
        return self.cells[0].unit if self.cells else ""

    @property
    def has_text(self):
        return any(r.has_text for r in self.cells)


@dataclass
class Matrix:
    """All cells of one question at one location, as a matrix (step 69). The cells are the same rows as in the list,
    so Save, rights, locks and the audit trail do not change. Totals add the saved values only (exact decimals)."""
    rows: list

    is_matrix = True

    @property
    def span(self):
        """Number of value columns, for the cell of the block's data quality (step 75)."""
        return len(self.columns)

    @property
    def first(self):
        return self.rows[0]

    @property
    def key(self):
        return self.first.none_group

    @property
    def question(self):
        return self.first.question

    @property
    def unit(self):
        return self.first.unit

    @property
    def columns(self):
        out = []
        for row in self.rows:
            part = row.kind.split(".")[0]
            if part not in out:
                out.append(part)
        return out

    @property
    def lines(self):
        by_part = {}
        for row in self.rows:
            first, second = row.kind.split(".", 1)
            by_part.setdefault(second, {})[first] = row
        return [MatrixLine(part=p, cells=[cells[c] for c in self.columns if c in cells]) for p, cells in by_part.items()]

    @property
    def mixed_units(self):
        """Step 75: lines with different units (S1-15 gross pay and paid hours) never add up into one total."""
        return len({r.unit for r in self.rows}) > 1

    @property
    def column_totals(self):
        if self.mixed_units:
            return []
        out = []
        for column in self.columns:
            found = _exact_sum([r for r in self.rows if r.kind.split(".")[0] == column])
            out.append(None if found is None else _value_text(found))
        return out

    @property
    def total(self):
        if self.mixed_units:
            return None
        found = _exact_sum(self.rows)
        return None if found is None else _value_text(found)

    @property
    def answered(self):
        return [r for r in self.rows if r.answer is not None]

    @property
    def label(self):
        return self.answered[0].label if self.answered else ""

    @property
    def source(self):
        return self.answered[0].source if self.answered else ""

    @property
    def reason(self):
        return self.answered[0].reason if self.answered else ""

    @property
    def evidence(self):
        return [f for r in self.rows for f in r.evidence]

    @property
    def upload_row(self):
        """The cell that takes a new evidence file for the block: the first answered cell."""
        return self.answered[0] if self.answered else None

    @property
    def is_open(self):
        return any(r.is_open for r in self.rows)

    @property
    def has_text(self):
        return any(r.has_text for r in self.rows)

    @property
    def error(self):
        return next((r.error for r in self.rows if r.error), "")


@dataclass
class Group:
    """One accordion group of questions inside a tab (step 65)."""
    name: str
    rows: list = field(default_factory=list)
    topic: str = ""
    tab_id: int = 0

    @property
    def key(self):
        """Names the group fields of this group at this location: gs-<key> source, gr-<key> explanation (step 71)."""
        return group_key(self.tab_id, self.name)

    @property
    def answered(self):
        return [r for r in self.rows if r.answer is not None]

    @property
    def source(self):
        """The source shown for the group: the one every answer of the group shares, else empty (step 71). A row with
        its own source keeps it; it shows under the row's ?."""
        return _shared([r.answer.source for r in self.answered])

    @property
    def reason(self):
        return _shared([r.answer.reason for r in self.answered])

    @property
    def evidence(self):
        return [f for r in self.rows for f in r.evidence]

    @property
    def upload_row(self):
        """The answer that takes a new file of the group: the first answered row that is not 'not applicable'."""
        return next((r for r in self.answered if r.answer.label != AnswerLabel.NOT_APPLICABLE), None)

    @property
    def needs_evidence(self):
        return any(r.question.evidence_required for r in self.rows)

    @property
    def evidence_missing(self):
        return any(r.evidence_missing for r in self.rows)

    @property
    def is_tool_group(self):
        """True for a group the tool chose (E1). Other groups are one disclosure requirement, named by its code."""
        return self.name in [n for n, _ in groups.GROUPS.get(self.topic, [])]

    @property
    def codes(self):
        return groups.codes_of(self.rows) if self.is_tool_group else [self.name]

    @property
    def title(self):
        """The official title of the disclosure requirement (not for a tool group, which has a language-file name)."""
        return "" if self.is_tool_group else groups.dr_title(self.name)

    @property
    def evidence_open(self):
        """True when the group asks for evidence and has no file or source yet: one open item (step 71)."""
        return self.needs_evidence and self.evidence_missing

    @property
    def open_count(self):
        return sum(1 for r in self.rows if r.is_open) + (1 if self.evidence_open else 0)

    @property
    def items(self):
        """The rows to show: a Matrix for the cells of a two-axis question, else the Row itself (step 69)."""
        out = []
        for row in self.rows:
            if row.none_group and is_matrix_question(row.question):
                if out and isinstance(out[-1], Matrix) and out[-1].key == row.none_group:
                    out[-1].rows.append(row)
                    continue
                out.append(Matrix(rows=[row]))
                continue
            out.append(row)
        # Step 75: the column header (Data ID, Question, Value, Unit, ...) repeats right above the first row after a
        # matrix, so it sits directly above the rows it names.
        for before, item in zip(out, out[1:]):
            if not isinstance(item, Matrix):
                item.head_before = isinstance(before, Matrix)
        return out

    @property
    def done_count(self):
        return sum(1 for r in self.rows if not r.is_open)


@dataclass
class Tab:
    """The rows of one location (or the whole entity), shown as one tab (step 65)."""
    id: int  # site id, 0 for the questions of the whole entity
    site: object
    groups: list = field(default_factory=list)

    @property
    def open_count(self):
        return sum(g.open_count for g in self.groups)

    @property
    def has_error(self):
        return any(r.error for g in self.groups for r in g.rows)


@dataclass
class Section:
    topic: str
    rows: list = field(default_factory=list)
    blocked: list = field(default_factory=list)  # site-level questions while the entity has no active site
    waiting: list = field(default_factory=list)  # questions whose list the group has not made yet (key materials)
    sites_status: object = None  # the question that asks for the sites (profile)
    grouped: bool = False  # one block per location with a header row (step 56)

    @property
    def open_count(self):
        return sum(t.open_count for t in self.tabs)

    @property
    def tabs(self):
        """The rows as tabs per location, each with accordion groups. The rows are already sorted that way."""
        out = []
        for row in self.rows:
            tab_id = row.site.id if row.site else 0
            if not out or out[-1].id != tab_id:
                out.append(Tab(id=tab_id, site=row.site))
            tab = out[-1]
            if not tab.groups or tab.groups[-1].name != row.group:
                tab.groups.append(Group(name=row.group, topic=self.topic, tab_id=tab_id))
            tab.groups[-1].rows.append(row)
        return out

    editable: bool = True  # False while the section's theme is submitted (step 32); the view sets it per user


def _value_text(value):
    return numbers.format_number(value)  # in the notation of the user (SPEC 5.7)


def topics_for(request, entity) -> list[str]:
    """The topics with at least one question for this entity, profile first."""
    found = []
    for status in services.entity_status(request, entity):
        topic = topic_of(status.question)
        if topic not in found:
            found.append(topic)
    return sorted(found, key=topic_order)


def build(request, entity, topic) -> list[Section]:
    """The profile section and the section of the topic, with one row per site × question × kind."""
    from attachments.models import Attachment
    from django.contrib.contenttypes.models import ContentType

    statuses = services.entity_status(request, entity)
    answer_ids = [str(a.id) for s in statuses for slot in s.slots for a in slot.answers]
    files = {}
    for attachment in Attachment.objects.filter(linked_type=ContentType.objects.get_for_model(Answer),
                                                linked_id__in=answer_ids).order_by("uploaded_at", "id"):
        files.setdefault(attachment.linked_id, []).append(attachment)
    with_evidence = set(files)
    sections = {topic: Section(topic)}
    for status in statuses:
        section = sections.get(topic_of(status.question))
        if section is None:
            continue
        q = status.question
        if q.answer_type == AnswerType.SITES:
            section.sites_status = status
            continue
        if status.blocked:
            section.blocked.append(status)
        if status.waiting_for_group:
            section.waiting.append(status)
            continue
        for slot in status.slots:
            by_kind = {a.kind: a for a in slot.answers}
            not_applicable = next((a for a in slot.answers if a.label == AnswerLabel.NOT_APPLICABLE), None)
            keys = slot.kinds
            kinds = [""] if (not keys or not_applicable) else list(keys)
            for kind in kinds:
                answer = not_applicable or by_kind.get(kind)
                row = Row(
                    key=f"{status.requested_question.id}-{slot.site.id if slot.site else 0}-{kind or '_'}",
                    status=status,
                    site=slot.site,
                    kind=kind,
                    answer=answer,
                    evidence_missing=bool(answer and q.evidence_required and answer.label != AnswerLabel.NOT_APPLICABLE
                                          and str(answer.id) not in with_evidence and not answer.source.strip()),
                    evidence=files.get(str(answer.id), []) if answer else [],
                )
                if answer:
                    row.value, row.text, row.label, row.reason = _value_text(answer.value), answer.text, answer.label, answer.reason
                    row.source = answer.source
                    row.warning = _warning(q, answer)
                row.group = groups.group_of(topic_of(q), q)
                section.rows.append(row)
    for section in sections.values():
        _group_by_site(section)
        _evidence_per_block(section)
    # Step 65: a theme screen holds only the questions of that theme. The profile has its own screen (step 1).
    return [sections[topic]]


def _shared(values) -> str:
    """The value all these texts share, or empty when they differ or there are none (step 71)."""
    found = {(v or "").strip() for v in values}
    return found.pop() if len(found) == 1 else ""


def group_key(site_id, name) -> str:
    return f"{site_id or 0}-{name}"


def _row_group_key(row):
    return group_key(row.site.id if row.site else 0, row.group)


def _evidence_per_block(section):
    """Step 71 (was per matrix in step 69): one evidence per group at one location. A file or a source on any answer
    of the group covers every row of the group. services.entity_status uses the same rule."""
    blocks = {}
    for row in section.rows:
        blocks.setdefault(_row_group_key(row), []).append(row)
    for rows in blocks.values():
        covered = any(r.evidence or (r.answer and r.answer.source.strip()) for r in rows)
        if covered:
            for r in rows:
                r.evidence_missing = False


def _warning(question, answer):
    """Step 57: guarantees of origin from a country outside the EU or EEA are recorded, with a warning. The Scope 2
    Guidance asks for certificates from the same market; the tool records the country and does not decide."""
    from calculations.eea import is_eea

    if question.key in services.COUNTRY_QUESTIONS and answer.text and not is_eea(answer.text):
        return "grid.warning.go_outside_eea"
    return ""


def _group_by_site(section):
    """Step 56: one block per location, the questions of the whole entity last. The sort is stable, so the questions keep
    their catalogue order inside a block. A question with several kinds gets a group for the button 'None of these'."""
    section.rows.sort(key=lambda r: (r.site is None, r.site.name if r.site else "",
                                     groups.group_order(section.topic, r.group)))
    section.grouped = section.topic != PROFILE_TOPIC and any(r.site for r in section.rows)
    counts = {}
    for row in section.rows:
        if row.kind and row.has_value:
            counts[(row.requested_question.id, row.site.id if row.site else 0)] = counts.get((row.requested_question.id, row.site.id if row.site else 0), 0) + 1
    seen = set()
    for row in section.rows:
        key = (row.requested_question.id, row.site.id if row.site else 0)
        if counts.get(key, 0) > 1:
            row.none_group = f"{key[0]}-{key[1]}"
            row.none_first = key not in seen
            seen.add(key)
    _shade_and_subtotal(section, counts)


def _shade_and_subtotal(section, counts):
    """Step 64: one shade per question block, and a subtotal per unit under a question with several kinds. The
    subtotal adds the saved values only (never a typed, unsaved cell), with exact decimals; it is shown, not stored."""
    shade, previous = 1, None
    totals, last = {}, {}
    for row in section.rows:
        key = (row.requested_question.id, row.site.id if row.site else 0)
        if key != previous:
            shade = 1 - shade
        row.repeat = key == previous and bool(row.kind)
        row.shade, previous = shade, key
        if counts.get(key, 0) > 1:
            last[key] = row
            a = row.answer
            if a is not None and a.value is not None and a.label != AnswerLabel.NOT_APPLICABLE:
                per_unit = totals.setdefault(key, {})
                per_unit[a.unit] = per_unit.get(a.unit, Decimal("0")) + a.value
    for key, row in last.items():
        row.subtotals = [(unit, _value_text(total)) for unit, total in sorted(totals.get(key, {}).items())]
        row.subtotal_label = t("grid.subtotal", question=t(f"q.{row.question.key}.title"))


def add_previous(actor, entity, period, sections):
    """Put the answer of the previous period on each row (SPEC 5.11, step 42): read only, never a value of this period.
    Returns the previous period, or None when there is none or the user may not see this entity in it."""
    previous = period.previous()
    if previous is None or not decide(actor, Action.VIEW_ENTITY_DATA, entity, previous):
        return None
    shown = {}
    for a in (Answer.objects.filter(entity=entity, requested_question__request__period=previous)
              .select_related("requested_question__question")):
        if a.label == AnswerLabel.NOT_APPLICABLE:
            text = t("answer.label.not_applicable")
        elif a.value is not None:
            text = _value_text(a.value)
        else:
            text = a.text
        shown[(a.requested_question.question.key, a.site_id, a.kind)] = text
    for section in sections:
        for row in section.rows:
            site_id = row.site.id if row.site else None
            row.previous = shown.get((row.question.key, site_id, row.kind)) or shown.get((row.question.key, site_id, ""), "")
    return previous


def _changed(row) -> bool:
    a = row.answer
    if a is None:
        return bool(row.value.strip() or row.text.strip() or row.label == AnswerLabel.NOT_APPLICABLE)
    if row.label != a.label or row.reason.strip() != a.reason or row.text.strip().upper() != (a.text or "").upper():
        return True
    if row.source.strip() != a.source:
        return True
    if row.has_value and row.label != AnswerLabel.NOT_APPLICABLE:  # not applicable has no value to compare
        try:
            return numbers.parse(row.value) != a.value
        except (numbers.NumberFormatError, InvalidOperation, ValueError, TypeError):
            return True
    return False


def _is_cleared(row) -> bool:
    """An existing answer whose cells were all emptied: the user wants to remove it."""
    return (
        row.answer is not None
        and row.label != AnswerLabel.NOT_APPLICABLE
        and not row.value.strip()
        and not row.text.strip()
    )


def _apply_group_fields(rows, data):
    """Step 71: the source and explanation under a group go to every row of the group that has an answer or a value,
    unless that row has its own text (typed under ?). The group's old value is the one all its answers shared; a row
    whose text is empty or equal to that value follows the group, any other text is the row's own and stays."""
    groups = {}
    for row in rows:
        groups.setdefault(_row_group_key(row), []).append(row)
    for key, members in groups.items():
        for field_name, prefix in (("source", "gs"), ("reason", "gr")):
            new = data.get(f"{prefix}-{key}")
            if new is None:
                continue
            old = _shared([getattr(r.answer, field_name) for r in members if r.answer])
            if new.strip() == old:
                continue
            for row in members:
                if row.answer is None and not (row.value.strip() or row.text.strip()):
                    continue
                if getattr(row, field_name).strip() in ("", old):
                    setattr(row, field_name, new.strip())


class GridError(Exception):
    pass


def save(actor, entity, request, sections, data) -> int:
    """Store the changed cells of the grid. Returns the number of changed answers. Raises GridError when any row is
    wrong; the rows then carry their error and nothing is stored."""
    themes = [s.topic for s in sections if s.topic != PROFILE_TOPIC] or [PROFILE_TOPIC]
    require(actor, Action.EDIT_ENTITY_DATA, entity, request.period, theme=themes[0])  # each answer checks its own theme too
    rows = [r for s in sections for r in s.rows]
    for row in rows:
        row.value = data.get(f"v-{row.key}", row.value)  # a row that was not on the screen keeps its answer
        row.text = data.get(f"x-{row.key}", row.text)
        row.label = data.get(f"l-{row.key}", row.label) or (row.answer.label if row.answer else "")
        row.reason = data.get(f"r-{row.key}", row.reason)
        row.source = data.get(f"s-{row.key}", row.source)
        if row.none_group and is_matrix_question(row.question):  # step 69: one data quality per matrix block
            label = data.get(f"bl-{row.none_group}")
            if label is not None and (row.answer is not None or row.value.strip() or row.text.strip()):
                row.label = label or (row.answer.label if row.answer else "")
    _apply_group_fields(rows, data)
    changed = 0
    with transaction.atomic():
        # Removals first, so a slot can move from values to not applicable in one save.
        for row in rows:
            if _is_cleared(row):
                try:
                    services.delete_answer(actor, row.answer)
                    changed += 1
                except services.DataRequestError as exc:
                    row.error = str(exc)
        for row in rows:
            if row.error or _is_cleared(row) or not _changed(row):
                continue
            try:
                services.save_answer(
                    actor,
                    entity,
                    row.requested_question,
                    site=row.site if row.question.level == Level.SITE else None,
                    kind=row.kind,
                    value=row.value.strip() if row.has_value else None,
                    text=row.text,
                    label=row.label or AnswerLabel.MEASURED,  # step 68: a value without a label is measured
                    reason=row.reason,
                    source=row.source,
                )
                changed += 1
            except services.DataRequestError as exc:
                row.error = str(exc)
        if any(r.error for r in rows):
            raise GridError
    return changed
