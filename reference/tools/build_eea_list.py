"""Builds reference/lists/eea-countries-2026-12-11.json from the owner's Excel file
reference/lists/csrd-referentielijsten-2026-12-11.xlsx (sheet Landen_EER), unchanged in the repository.

The owner supplied this list on 11 December 2026 instead of an external link. The tool uses ISO_alpha2 as key, as the
file's read-me says. Run: python reference/tools/build_eea_list.py"""

import hashlib
import json
from pathlib import Path

import openpyxl

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "lists" / "csrd-referentielijsten-2026-12-11.xlsx"
TARGET = ROOT / "lists" / "eea-countries-2026-12-11.json"
COLUMNS = ["Land_ID", "ISO_alpha2", "ISO_alpha3", "ISO_numeriek", "Eurostat_code", "Naam_NL", "Naam_EN", "EU_lid", "EER_lid"]


def build():
    rows = list(openpyxl.load_workbook(SOURCE, read_only=True, data_only=True)["Landen_EER"].iter_rows(values_only=True))
    header = list(rows[0])
    if header[: len(COLUMNS)] != COLUMNS:
        raise SystemExit(f"Unexpected columns in Landen_EER: {header}")
    countries = []
    for row in rows[1:]:
        record = dict(zip(header, row))
        if not record["ISO_alpha2"]:
            continue
        if record["EER_lid"] != "Ja":
            raise SystemExit(f"Not an EEA member in the EEA sheet: {record}")
        countries.append({"iso_alpha2": record["ISO_alpha2"], "iso_alpha3": record["ISO_alpha3"], "name": record["Naam_EN"],
                          "eu_member": record["EU_lid"] == "Ja"})
    return {
        "_comment": "EEA countries (EU-27, Iceland, Liechtenstein, Norway). Extract of the owner's file; do not edit by hand.",
        "name": "EEA countries",
        "source_file": SOURCE.name,
        "source_sha256": hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
        "as_of": "2026-12-11",
        "countries": countries,
    }


if __name__ == "__main__":
    TARGET.write_text(json.dumps(build(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{TARGET.name}: {len(build()['countries'])} countries")
