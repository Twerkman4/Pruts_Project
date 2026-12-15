"""All user-facing text comes from the English language file, and every key that is used exists."""

import json
import re
from pathlib import Path

from django.conf import settings

SRC = Path(settings.BASE_DIR)
TEXTS = json.loads((SRC / "locale" / "en.json").read_text(encoding="utf-8"))


def used_keys():
    keys, prefixes = set(), set()
    for path in SRC.rglob("*.html"):
        content = path.read_text(encoding="utf-8")
        keys |= set(re.findall(r'{%\s*t\s+"([a-z0-9_.]+)"(?!\|)', content))
        prefixes |= set(re.findall(r'{%\s*t\s+"([a-z0-9_.]+\.)"\|add:', content))
    for path in SRC.rglob("*.py"):
        content = path.read_text(encoding="utf-8")
        keys |= set(re.findall(r'\bt\(\s*"([a-z0-9_.]+)"', content))
        keys |= set(re.findall(r'"((?:access|period\.error|submission\.error|attachment\.error|dma|datarequest\.error|site\.error|answer\.error|calc\.error|scope3\.error|review\.error|review\.problem|disclosures\.error|disclosures\.problem)\.[a-z0-9_.]+)"', content))
    return keys, prefixes


def test_every_used_key_exists():
    keys, _ = used_keys()
    # A key used as a prefix (for example "dma.iro_type" + "." + value) is fine when keys with that prefix exist.
    missing = sorted(k for k in keys if k not in TEXTS and not any(x.startswith(k.rstrip(".") + ".") for x in TEXTS))
    assert not missing, missing


def test_dynamic_prefixes_cover_all_choices():
    from accounts.models import Role
    from audit.models import AuditAction
    from tenancy.models import PeriodStatus

    from calculations.models import Method, Status
    from datarequests.models import AnswerLabel, SiteType
    from materiality.models import Actuality, Effect, IROType, TimeHorizon, ValueChainLocation
    from scope3.models import CategoryStatus, LineLabel
    from review.models import ApprovalStatus, CommentStatus, ReviewStatus
    from disclosures.models import ActionKind, MetricKind, PhaseInCategory, RiskType, Scope2Method, SectionStatus, ValueKind
    from disclosures import structure

    class SWITCHES:
        values = structure.ALL_SWITCHES

    for prefix, choices in [
        ("role.", Role),
        ("audit_action.", AuditAction),
        ("period_status.", PeriodStatus),
        ("dma.iro_type.", IROType),
        ("dma.actuality.", Actuality),
        ("dma.effect.", Effect),
        ("dma.value_chain.", ValueChainLocation),
        ("dma.time_horizon.", TimeHorizon),
        ("site.type.", SiteType),
        ("answer.label.", AnswerLabel),
        ("calc.method.", Method),
        ("grid.method_short.", Method),  # step 70
        ("calc.status.", Status),
        ("scope3.status.", CategoryStatus),
        ("scope3.label.", LineLabel),
        ("review.status.", ReviewStatus),
        ("review.comment_status.", CommentStatus),
        ("review.approval.", ApprovalStatus),
        ("disclosures.status.", SectionStatus),
        ("disclosures.risk_type.", RiskType),
        ("disclosures.action_kind.", ActionKind),
        ("disclosures.metric_kind.", MetricKind),
        ("disclosures.value_kind.", ValueKind),
        ("calc.method.", Scope2Method),
        ("disclosures.switch.", SWITCHES),
        ("disclosures.phase_in_category.", PhaseInCategory),
        ("disclosures.phase_in_column.", PhaseInCategory),
    ]:
        for value in choices.values:
            assert f"{prefix}{value}" in TEXTS
    from scope3.models import NUMBERS, method_for

    for number in NUMBERS:
        assert f"scope3.category.{number}" in TEXTS and f"scope3.method.{method_for(number)}" in TEXTS
    for item in json.loads((SRC / "scope3" / "proposed_spend_categories.json").read_text(encoding="utf-8"))["categories"]:
        assert f"scope3.proposal.{item['key']}" in TEXTS
    from datarequests.models import CatalogueStatus
    from tenancy.models import ConsolidationApproach

    for prefix, choices in [("consolidation_approach.", ConsolidationApproach), ("catalogue.status.", CatalogueStatus),
                            ("roles.may.", Role)]:
        for value in choices.values:
            assert f"{prefix}{value}" in TEXTS


def test_form_labels_exist(fx):
    from accounts.forms import CodeForm, LoginForm, PasswordChangeForm
    from core.forms import ReasonForm
    from datarequests.forms import AnswerForm, EvidenceForm as AnswerEvidenceForm, SiteForm, StartRequestForm
    from datarequests.services import current_catalogue
    from materiality.forms import EntitySpecificTopicForm, EvidenceForm, IROForm, ItemForm, ThresholdForm
    from tenancy.forms import EntityForm, GroupSettingsForm, PeriodForm, PeriodStatusForm, UserCreateForm
    from review.forms import CommentForm, ReplyForm
    from scope3.forms import CategoryStatusForm, RenameForm, SpendCategoryForm, SpendLineForm, SubmitForm

    # Only the current catalogue: data requests on older catalogues move to it (step 21).
    answer_forms = [AnswerForm(question=q) for q in current_catalogue().questions.exclude(answer_type="sites")]
    for form in answer_forms + [SiteForm(), StartRequestForm(), AnswerEvidenceForm()] + [CodeForm(), LoginForm(), ReasonForm(), EntityForm(), PeriodForm(), PeriodStatusForm(), UserCreateForm(), GroupSettingsForm(),
                 EntitySpecificTopicForm(), EvidenceForm(), IROForm(), ItemForm(), ThresholdForm(),
                 CategoryStatusForm(number=1), RenameForm(), SpendCategoryForm(), SubmitForm(),
                 SpendLineForm(group=fx.groups["northwind"]), CommentForm(targets=[("entity", "x")]), ReplyForm()]:
        for field in form.fields.values():
            assert field.label
    PasswordChangeForm(user=None)


def test_scale_has_all_scores():
    for side in ["impact", "financial"]:
        for n in range(1, 6):
            assert f"dma.scale.{side}.{n}" in TEXTS


def test_texts_are_plain_and_short():
    for key, text in TEXTS.items():
        for sentence in re.split(r"(?<=[.!?])\s+", text):
            assert len(sentence.split()) <= 30, (key, sentence)


def test_templates_have_no_untranslated_text():
    """Text between tags in templates must come from {% t %}, except data and punctuation."""
    for path in SRC.rglob("*.html"):
        content = path.read_text(encoding="utf-8")
        content = re.sub(r"<style>.*?</style>", "", content, flags=re.S)
        content = re.sub(r"{%.*?%}|{{.*?}}", "", content, flags=re.S)
        for chunk in re.findall(r">([^<]+)<", content):
            stripped = re.sub(r"[\s·:–()\-]", "", chunk)
            assert not re.search(r"[A-Za-z]{2,}", stripped), (path.name, chunk.strip())
