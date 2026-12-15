"""Step 67: one table style in the whole tool. Same border on every cell, light header, section rows, components
indented, totals bold; only the fill tells what a cell is."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "src/core/static/core/app.css").read_text(encoding="utf-8")
TEMPLATES = ROOT / "src/templates"


def test_one_border_colour_for_every_cell():
    assert "--cell-line: #dcdfe4" in CSS
    assert re.search(r"^th, td \{[^}]*border-right: 1px solid var\(--cell-line\)", CSS, re.M)


def test_no_table_overrides_its_own_borders_or_stripes():
    for rule in ["table.plain", "table.report-table th, table.report-table td", "nth-child(odd)",
                 "border-top: 2px solid var(--line-strong)", "tr.shade-1"]:
        assert rule not in CSS, rule


def test_input_and_calculated_fills_are_tokens():
    assert "--cell-input: #ffffcc" in CSS and "--cell-calc: #f3f4f6" in CSS


def test_no_template_uses_a_removed_table_class():
    for path in TEMPLATES.rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r'<table class="[^"]*\bplain\b', text), path


def test_total_rows_use_the_total_class_not_bold_tags():
    for name in ["business_conduct", "materials", "_workforce_detail", "waste_group", "water_group", "pollution"]:
        text = (TEMPLATES / "calculations" / f"{name}.html").read_text(encoding="utf-8")
        assert 'class="total"' in text, name


def test_result_tables_align_figures():
    for name in ["_waste_summary", "water_entity", "_workforce_summary", "summary"]:  # step 70 moved two summaries into partials
        assert '<table class="figures">' in (TEMPLATES / "calculations" / f"{name}.html").read_text(encoding="utf-8"), name
