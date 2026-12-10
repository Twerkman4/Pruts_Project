"""Builds reference/esrs-datapoints-2026-1563.json: every datapoint of ESRS 2, E1 to E5, S1 to S4 and G1.

Usage: pdftotext -layout <regulation.pdf> reg.txt
       python -I build_esrs_catalogue.py reg.txt <datapoints.xlsx> <regulation.pdf> <out.json>

Datapoint IDs, names, data types and phase-ins come from the EFRAG draft list (non-authoritative). The paragraph text is
copied from the official regulation by its number; the tool never writes regulatory text itself. The build stops when a
datapoint has no paragraph text, so a gap is never filled from memory.
"""
import hashlib
import json
import re
import sys

import openpyxl

TXT, XLSX, PDF, OUT = sys.argv[1:5]
lines = open(TXT, encoding="utf-8").read().split("\n")

# Standard -> (sheet in the EFRAG list, heading in the regulation text)
STANDARDS = [
    ("ESRS 2", "ESRS 2", "ESRS 2 – GENERAL DISCLOSURES"),
    ("E1", "ESRS E1", "ESRS E1 – CLIMATE CHANGE"),
    ("E2", "ESRS E2", "ESRS E2 – POLLUTION"),
    ("E3", "ESRS E3", "ESRS E3 – WATER"),
    ("E4", "ESRS E4", "ESRS E4 – BIODIVERSITY AND ECOSYSTEMS"),
    ("E5", "ESRS E5", "ESRS E5 – RESOURCE USE AND CIRCULAR ECONOMY"),
    ("S1", "ESRS S1", "ESRS S1 – OWN WORKFORCE"),
    ("S2", "ESRS S2", "ESRS S2 – WORKERS IN THE VALUE CHAIN"),
    ("S3", "ESRS S3", "ESRS S3 – AFFECTED COMMUNITIES"),
    ("S4", "ESRS S4", "ESRS S4 – CONSUMERS AND END-USERS"),
    ("G1", "ESRS G1", "ESRS G1 – BUSINESS CONDUCT"),
]
TITLES = {
    "ESRS 2": "General disclosures", "E1": "Climate change", "E2": "Pollution", "E3": "Water",
    "E4": "Biodiversity and ecosystems", "E5": "Resource use and circular economy", "S1": "Own workforce",
    "S2": "Workers in the value chain", "S3": "Affected communities", "S4": "Consumers and end-users", "G1": "Business conduct",
}

NOISE = [
    re.compile(r"^ELI: http"),
    re.compile(r"^\d+/163$"),
    re.compile(r"^(EN|OJ L, 21\.9\.2026)(\s+(EN|OJ L, 21\.9\.2026))?$"),
    re.compile(r"ELI: http://data\.europa\.eu/eli/reg_del/2026/1563/oj\s+\d+/163$"),
    re.compile(r"^\d+/163\s+ELI"),
]


def start_line(heading, after=0):
    for i in range(after, len(lines)):
        if lines[i].strip() == heading:
            return i
    raise SystemExit(f"heading not found: {heading}")


def clean(block):
    keep = [s.strip() for s in block if s.strip() and not any(p.search(s.strip()) for p in NOISE)]
    text = ""
    for s in keep:
        text += s if (text.endswith("-") and text[-2:-1].isalpha()) or not text else " " + s
    return re.sub(r"\s+", " ", text).strip()


PARA = re.compile(r"^\s{0,12}(\d{1,3})\.\s{2,}\S")
STOP = re.compile(r"^\s*(Disclosure Requirement\s|Appendix\s|APPENDIX\s|APPLICATION REQUIREMENTS|AR \d+\s|ESRS [ESG]\d – |ESRS 2 – )")
FOOTNOTE = re.compile(r"^\s*\(\d+\)\s+[A-Z‘’'“]")
HEADINGS = {"Governance", "Strategy", "Impact, risk and opportunity management", "Metrics and targets", "Metrics",
            "Basis for preparation", "Objective", "Interaction with other ESRS", "Disclosure Requirements", "Policies, actions and targets"}
FOOTER = re.compile(r"eli/reg_del/2026/1563/oj|^\s*\d+/163\b|^\s*OJ L, 21\.9\.2026")


def paragraphs(a, b):
    """Numbered paragraphs of one standard's main text (lines a to b). The application requirements are skipped.
    Numbers must follow each other (n, n+1 or n+2), so table cells and dates are not taken for paragraphs."""
    out, current, start, block = {}, 0, None, None
    in_footnote = False

    def close():
        if block is not None and current:
            out[current] = (start, clean(block))

    for i in range(a + 1, b):
        line = lines[i]
        if re.match(r"^\s*(Appendix|APPENDIX)\b", line) and current:  # before paragraph 1 it is the table of contents
            break
        if in_footnote:  # page footnotes run to the page footer; the paragraph goes on after it
            in_footnote = not FOOTER.search(line)
            continue
        if FOOTNOTE.match(line):
            in_footnote = True
            continue
        m = PARA.match(line)
        if m and current < int(m.group(1)) <= current + 2:
            close()
            current, start, block = int(m.group(1)), i + 1, [re.sub(r"^\s*\d{1,3}\.\s+", "", line)]
            continue
        if STOP.match(line) or line.strip() in HEADINGS:
            close()
            block = None  # a heading ends the paragraph; text up to the next number belongs to no paragraph
            continue
        if block is not None:
            block.append(line)
    close()
    return out


def titles_of(a, b):
    found = {}
    for i in range(a, b):
        m = re.match(r"^\s*Disclosure Requirement ([A-Z0-9]+-\d+|[A-Z]+-\d+) [–-] (.+)$", lines[i].strip())
        if m and m.group(1) not in found:
            title = m.group(2).strip()
            nxt = lines[i + 1].strip()
            if nxt[:1].islower():  # the title goes on on the next line
                title += " " + nxt
            found[m.group(1)] = re.sub(r"\s+", " ", title)
        g = re.match(r"^\s*(General Disclosure Requirement for .+) [–-] (GDR-[A-Z])$", lines[i])
        if g and g.group(2) not in found:
            found[g.group(2)] = g.group(1)
    if any(re.match(r"^\s*GDR\s+General Disclosure Requirement$", l) for l in lines):
        found.setdefault("GDR", "General Disclosure Requirement")
    return found


def norm(v):
    return re.sub(r"\s+", " ", str(v)).strip() if v not in (None, "") else ""


wb = openpyxl.load_workbook(XLSX, read_only=True)
starts = []
pos = 0
for code, sheet, heading in STANDARDS:
    pos = start_line(heading, pos)
    starts.append(pos)
starts.append(len(lines))

topics, datapoints, texts = [], [], {}
for n, (code, sheet, heading) in enumerate(STANDARDS):
    a, b = starts[n], starts[n + 1]
    paras = paragraphs(a, b)
    titles = titles_of(a, b)
    drs = []
    rows_ = list(wb[sheet].iter_rows(values_only=True))[2:]
    if code == "ESRS 2":  # general requirements for policies, actions and targets (paragraphs 39 to 52)
        rows_ += list(wb["ESRS 2 GDR"].iter_rows(values_only=True))[2:]
    for r in rows_:
        if not (r[0] and str(r[0]).startswith("ESRS26")):
            continue
        para = norm(r[3])
        num = int(re.match(r"\d+", para).group(0))
        if num not in paras or not paras[num][1]:
            raise SystemExit(f"no paragraph text for {r[0]} ({code} {para})")
        key = f"{code.replace(' ', '')}.{num}"
        texts[key] = {"standard": f"ESRS {code}" if code != "ESRS 2" else code, "paragraph": str(num), "line": paras[num][0],
                      "text": paras[num][1]}
        dr = norm(r[2])
        if dr not in drs:
            drs.append(dr)
        datapoints.append({
            "id": norm(r[0]),
            "topic": code.replace(" ", ""),
            "dr": dr,
            "paragraph": para,
            "paragraph_key": key,
            "related_guidance": norm(r[4]),
            "name": norm(r[5]),
            "disaggregation": norm(r[6]),
            "data_type": norm(r[7]),
            "conditional": norm(r[8]),
            "phase_in": {k: v for k, v in {"wave_one_large": norm(r[11]), "wave_one_other": norm(r[12]),
                                           "other_undertakings": norm(r[13])}.items() if v},
        })
    topics.append({
        "code": code.replace(" ", ""),
        "standard": f"ESRS {code}" if code != "ESRS 2" else code,
        "title": TITLES[code],
        "disclosure_requirements": [{"code": d, "title": titles.get(d, "")} for d in drs],
    })

data = {
    "_comment": "Paragraph texts are copied from the official regulation by paragraph number (line breaks joined; page footnotes "
                "may be included). Datapoint IDs, names, data types and phase-ins come from the EFRAG draft list, which is "
                "non-authoritative; the paragraph text is leading.",
    "name": "ESRS datapoints: ESRS 2, E1 to E5, S1 to S4, G1",
    "esrs_version": "Delegated Regulation (EU) 2026/1563",
    "source": "Commission Delegated Regulation (EU) 2026/1563 of 3 July 2026 (OJ L, 21.9.2026), Annex I",
    "source_url": "http://data.europa.eu/eli/reg_del/2026/1563/oj",
    "source_file": {"name": "ESRS - Simplified EU Delegated Regulation 2026.1563.pdf", "sha256": hashlib.sha256(open(PDF, "rb").read()).hexdigest()},
    "datapoint_list": {
        "name": "EFRAG Secretariat, Revised ESRS - EC Delegated Act 3 July 2026 - Draft List of Datapoints, version 28 August 2026",
        "file": "Draft List of Datapoints Effective From 2026 - Revised ESRS Delegated Act 3 July 2026 - Clean Version_1.xlsx",
        "sha256": hashlib.sha256(open(XLSX, "rb").read()).hexdigest(),
        "status": "non-authoritative supporting material",
    },
    "phase_in_columns": {
        "wave_one_large": "Wave-one undertakings exceeding 450 millions of net turnover and average number of 1000 employees (ESRS 1 paragraph 125)",
        "wave_one_other": "Wave-one undertakings NOT exceeding 450 millions of net turnover and average number of 1000 employees (ESRS 1 paragraph 126)",
        "other_undertakings": "Other undertakings (ESRS 1 paragraph 127)",
    },
    "topics": topics,
    "paragraphs": texts,
    "datapoints": datapoints,
}
json.dump(data, open(OUT, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
print(len(datapoints), "datapoints,", len(texts), "paragraphs")
