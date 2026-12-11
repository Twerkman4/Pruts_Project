"""Builds the E2 reference lists in reference/ from the owner's Excel files (11 December 2026), unchanged in content.

Usage: python -I build_e2_lists.py <E2_IEPR_Annex_II_DRAFT.xlsx> <E2_SVHC_hazard_classes.xlsx> <out_dir>

Both files say themselves that they are not yet checked against EUR-Lex / ECHA. The JSON keeps that status and the
check notes, so the tool can show it. Nothing is added or corrected here: a value that is not in the file is not in
the JSON. Media: the Annex II column 'Land' is soil in ESRS E2."""
import hashlib
import json
import sys
from pathlib import Path

import openpyxl

IEPR, SVHC, OUT = sys.argv[1:4]


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def readme(wb):
    return [str(r[0]) for r in wb["Readme"].iter_rows(values_only=True) if r and r[0]]


wb = openpyxl.load_workbook(IEPR, data_only=True)
rows = list(wb["IEPR_AnnexII_DRAFT"].iter_rows(values_only=True))
head = rows[0]
assert head[:9] == ("Row_no", "CAS_as_printed", "Pollutant", "Footnote_ref", "Air_kg_yr", "Water_kg_yr", "Land_kg_yr",
                    "Check_note", "Verified"), head
pollutants = []
for r in rows[1:]:
    if r[0] is None:
        continue
    media = {m: (None if v is None else str(v)) for m, v in zip(("air", "water", "soil"), r[4:7])}
    pollutants.append({"row": int(r[0]), "cas": r[1] or "", "name": r[2], "footnote": str(r[3] or ""),
                       "thresholds_kg_per_year": media, "media": [m for m, v in media.items() if v is not None],
                       "check_note": r[7] or "", "verified": r[8] == "YES"})
iepr = {"name": "Regulation (EU) 2024/1244 (IEPR), Annex II: pollutants", "source_file": Path(IEPR).name,
        "source_sha256": sha(IEPR), "status": "draft_unverified" if not all(p["verified"] for p in pollutants) else "verified",
        "readme": readme(wb), "pollutants": pollutants}
(Path(OUT) / "e2-iepr-annex-ii.json").write_text(json.dumps(iepr, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

wb = openpyxl.load_workbook(SVHC, data_only=True)
rows = list(wb["SVHC_hazard_classes"].iter_rows(values_only=True))
assert rows[0][:6] == ("SVHC_ID", "REACH_Art57_point", "Hazard_class", "Category", "Regulation_basis", "Source_note"), rows[0]
classes = [{"id": r[0], "reach_art57_point": r[1], "hazard_class": r[2], "category": r[3] or "", "basis": r[4] or "",
            "source_note": r[5] or ""} for r in rows[1:] if r[0]]
svhc = {"name": "SVHC hazard classes (REACH Art. 57)", "source_file": Path(SVHC).name, "source_sha256": sha(SVHC),
        "status": "draft_unverified", "readme": readme(wb), "hazard_classes": classes}
(Path(OUT) / "e2-svhc-hazard-classes.json").write_text(json.dumps(svhc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(pollutants), "pollutants,", len(classes), "hazard classes")
