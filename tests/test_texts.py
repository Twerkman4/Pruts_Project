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
        keys |= set(re.findall(r'"((?:access|period\.error|submission\.error|attachment\.error)\.[a-z0-9_]+)"', content))
    return keys, prefixes


def test_every_used_key_exists():
    keys, _ = used_keys()
    missing = sorted(k for k in keys if k not in TEXTS)
    assert not missing, missing


def test_dynamic_prefixes_cover_all_choices():
    from accounts.models import Role
    from audit.models import AuditAction
    from tenancy.models import PeriodStatus

    for prefix, choices in [("role.", Role), ("audit_action.", AuditAction), ("period_status.", PeriodStatus)]:
        for value in choices.values:
            assert f"{prefix}{value}" in TEXTS


def test_form_labels_exist(db):
    from accounts.forms import CodeForm, LoginForm, PasswordChangeForm
    from core.forms import ReasonForm
    from submissions.forms import NoteForm
    from tenancy.forms import EntityForm, PeriodForm, PeriodStatusForm, UserCreateForm

    for form in [CodeForm(), LoginForm(), ReasonForm(), NoteForm(), EntityForm(), PeriodForm(), PeriodStatusForm(), UserCreateForm()]:
        for field in form.fields.values():
            assert field.label
    PasswordChangeForm(user=None)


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
