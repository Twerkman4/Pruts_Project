"""Builds reference/esrs-e1-gdr-2026-1563.json from the official PDF text and the EFRAG datapoint list.

Usage: pdftotext -layout <regulation.pdf> reg.txt; python -I build_esrs_e1_gdr.py reg.txt <datapoints.xlsx> <regulation.pdf> <out.json>
Line numbers refer to pdftotext 24.02 output of the file with the sha256 stored in the JSON.
"""
import json, re, sys, hashlib
import openpyxl

TXT, XLSX, PDF, OUT = sys.argv[1:5]
lines = open(TXT, encoding="utf-8").read().split("\n")

def clean(a, b):
    keep = []
    for l in lines[a - 1:b - 1]:
        s = l.strip()
        if not s or s.startswith("ELI: http") or re.match(r"^\d+/163", s) or re.match(r"^(EN|OJ L, 21\.9\.2026)(\s+(EN|OJ L, 21\.9\.2026))?$", s):
            continue
        if re.search(r"ELI: http://data\.europa\.eu/eli/reg_del/2026/1563/oj\s+\d+/163$", s) or re.match(r"^\d+/163\s+ELI", s):
            continue
        keep.append(s)
    text = ""
    for s in keep:
        text += s if (text.endswith("-") and text[-2:-1].isalpha()) or not text else " " + s
    text = re.sub(r"\s+", " ", text).strip()
    text = re.sub(r"^\d+\.\s+", "", text)
    return text

PARAS = {
    "E1.12": ("ESRS E1", "12", 64, 4296, 4318),
    "E1.13": ("ESRS E1", "13", 64, 4318, 4322),
    "E1.15": ("ESRS E1", "15", 65, 4422, 4426),
    "E1.16": ("ESRS E1", "16", 65, 4426, 4435),
    "E1.17": ("ESRS E1", "17", 65, 4435, 4454),
    "E1.19": ("ESRS E1", "19", 66, 4484, 4503),
    "E1.20": ("ESRS E1", "20", 68, 4562, 4565),
    "E1.21": ("ESRS E1", "21", 68, 4571, 4575),
    "E1.22": ("ESRS E1", "22", 68, 4576, 4583),
    "E1.23": ("ESRS E1", "23", 68, 4590, 4593),
    "E1.24": ("ESRS E1", "24", 68, 4594, 4614),
    "ESRS2.39": ("ESRS 2", "39", 48, 3179, 3184),
    "ESRS2.42": ("ESRS 2", "42", 48, 3248, 3266),
    "ESRS2.45": ("ESRS 2", "45", 49, 3309, 3321),
    "ESRS2.46": ("ESRS 2", "46", 49, 3321, 3335),
    "ESRS2.51": ("ESRS 2", "51", 51, 3453, 3480),
    "ESRS2.52": ("ESRS 2", "52", 51, 3480, 3483),
}
paragraphs = {}
for key, (std, num, page, a, b) in PARAS.items():
    paragraphs[key] = {"standard": std, "paragraph": num, "page": page, "text": clean(a, b)}

wb = openpyxl.load_workbook(XLSX, read_only=True)
def rows(sheet):
    out = []
    for r in list(wb[sheet].iter_rows(values_only=True))[2:]:
        if not r[0]:
            continue
        out.append(r)
    return out

def norm(v):
    return re.sub(r"\s+", " ", str(v)).strip() if v not in (None, "") else ""

def dp(r, std_key):
    para = norm(r[3])
    num = re.match(r"\d+", para).group(0)
    phase = {"wave_one_large": norm(r[11]), "wave_one_other": norm(r[12]), "other_undertakings": norm(r[13])}
    return {
        "id": norm(r[0]),
        "dr": norm(r[2]),
        "paragraph": para,
        "paragraph_key": f"{std_key}.{num}",
        "related_guidance": norm(r[4]),
        "name": norm(r[5]),
        "disaggregation": norm(r[6]),
        "data_type": norm(r[7]),
        "conditional": norm(r[8]),
        "phase_in": {k: v for k, v in phase.items() if v},
    }

e1 = [dp(r, "E1") for r in rows("ESRS E1") if norm(r[2]) in {"E1-1", "E1-2", "E1-3", "E1-4", "E1-5", "E1-6"}]
gdr = [dp(r, "ESRS2") for r in rows("ESRS 2 GDR") if norm(r[2]) in {"GDR", "GDR-P", "GDR-A", "GDR-T"} and not norm(r[3]).startswith("43")]
for d in e1 + gdr:
    assert d["paragraph_key"] in paragraphs, d

titles = {}
for l in lines[4170:4190]:
    m = re.search(r"Disclosure Requirement (E1-\d+) – (.+)$", l.strip())
    if m:
        titles[m.group(1)] = m.group(2).strip()
gtitles = {"GDR-P": "General Disclosure Requirement for policies", "GDR-A": "General Disclosure Requirement for actions and resources",
           "GDR-T": "General Disclosure Requirement for targets"}
for k, v in gtitles.items():
    assert any(v in l for l in lines[2425:2440]), k

pdf_sha = hashlib.sha256(open(PDF, "rb").read()).hexdigest()
xlsx_sha = hashlib.sha256(open(XLSX, "rb").read()).hexdigest()
data = {
    "_comment": "Paragraph texts are copied verbatim from the official regulation (line breaks joined). Datapoint IDs, names, data types and phase-ins come from the EFRAG draft list, which is non-authoritative; the paragraph text is leading.",
    "name": "ESRS E1 (E1-1 to E1-6) and ESRS 2 GDR-P, GDR-A, GDR-T",
    "esrs_version": "Delegated Regulation (EU) 2026/1563",
    "source": "Commission Delegated Regulation (EU) 2026/1563 of 3 July 2026 (OJ L, 21.9.2026): Annex I ESRS 2 paragraphs 39 to 52 and ESRS E1 paragraphs 12 to 24",
    "source_url": "http://data.europa.eu/eli/reg_del/2026/1563/oj",
    "source_file": {"name": "ESRS - Simplified EU Delegated Regulation 2026.1563.pdf", "sha256": pdf_sha},
    "datapoint_list": {
        "name": "EFRAG Secretariat, Revised ESRS - EC Delegated Act 3 July 2026 - Draft List of Datapoints, version 28 August 2026",
        "file": "Draft List of Datapoints Effective From 2026 - Revised ESRS Delegated Act 3 July 2026 - Clean Version_1.xlsx",
        "sha256": xlsx_sha,
        "status": "non-authoritative supporting material",
    },
    "phase_in_columns": {
        "wave_one_large": "Wave-one undertakings exceeding 450 millions of net turnover and average number of 1000 employees (ESRS 1 paragraph 125)",
        "wave_one_other": "Wave-one undertakings NOT exceeding 450 millions of net turnover and average number of 1000 employees (ESRS 1 paragraph 126)",
        "other_undertakings": "Other undertakings (ESRS 1 paragraph 127)",
    },
    "disclosure_requirements": [{"code": c, "title": titles[c]} for c in ["E1-1", "E1-2", "E1-3", "E1-4", "E1-5", "E1-6"]],
    "general_requirements": [{"code": c, "title": t} for c, t in gtitles.items()],
    "paragraphs": paragraphs,
    "datapoints": e1 + gdr,
}
json.dump(data, open(OUT, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
print(len(e1), len(gdr))
