"""Read factor values from the official files in reference/factors/.

The values are copied exactly from the source file. The map file says which row and column the tool uses.
Extracts are stored as JSON next to the source, so the database migration does not need Excel or PDF libraries.
A test reads the original files again and checks that the extract still matches.
"""

import hashlib
import json
import re
from decimal import Decimal
from pathlib import Path

REFERENCE = Path(__file__).resolve().parents[2] / "reference" / "factors"
CO2EF_MAP = REFERENCE / "co2emissiefactoren-2026.map.json"
AIB_MAP = REFERENCE / "aib-residual-mix-2025.map.json"
CO2EF_WTT_MAP = REFERENCE / "co2emissiefactoren-2026-wtt.map.json"
CO2EF_DOWNSTREAM_MAP = REFERENCE / "co2emissiefactoren-2026-downstream.map.json"
CORNERSTONE_MAP = REFERENCE / "cornerstone-eeio-v1-2026.map.json"
AIB_COMPOSITION_MAP = REFERENCE / "aib-residual-mix-2025-composition.map.json"


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _decimal(value) -> Decimal:
    """Excel stores numbers as binary floats; str() gives the shortest text that is the same number, which is the typed value."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"Not a number: {value!r}")
    return Decimal(str(value))


def extract_co2emissiefactoren(map_path: Path = CO2EF_MAP) -> dict:
    import openpyxl

    spec = json.loads(map_path.read_text(encoding="utf-8"))
    source = map_path.parent / spec["file"]
    workbook = openpyxl.load_workbook(source, read_only=True, data_only=True)
    rows = {}
    for row in workbook.worksheets[0].iter_rows(values_only=True):
        if row and isinstance(row[0], str):
            label = row[0].strip()
            if label in rows:
                rows[label] = None  # the same label twice: refuse to guess
            else:
                rows[label] = row
    factors = []
    for item in spec["factors"]:
        row = rows.get(item["label"])
        if row is None:
            raise ValueError(f"Row '{item['label']}' not found once in {source.name}")
        unit_in_file = next(c for c in row[1:] if isinstance(c, str) and c != "Link")
        if unit_in_file != item["file_unit"]:
            raise ValueError(f"Unit of '{item['label']}' is {unit_in_file}, expected {item['file_unit']}")
        factor = {
            "code": item["code"],
            "name": item["label"],
            "location": item["location"],
            "unit": item["unit"],
            "value": str(_decimal(row[item["column"]])),
            "basis": item["basis"],
            "gwp_set": item["gwp_set"],
        }
        if "mj_column" in item:
            factor["mj_per_unit"] = str(_decimal(row[item["mj_column"]]))
        if "biogenic_column" in item:
            factor["biogenic"] = str(_decimal(row[item["biogenic_column"]]))
        factors.append(factor)
    return _library(spec, source, factors)


SECTION_MARK = "Kg CO₂-eq / eenheid"


def extract_co2emissiefactoren_by_section(map_path: Path = CO2EF_DOWNSTREAM_MAP) -> dict:
    """Like extract_co2emissiefactoren, but each row is found by section and label.

    A section starts with a row whose second cell is the unit mark, followed by a row with the column headers.
    The column header in the map must match the file, so a moved column is caught.
    """
    import openpyxl

    spec = json.loads(map_path.read_text(encoding="utf-8"))
    source = map_path.parent / spec["file"]
    workbook = openpyxl.load_workbook(source, read_only=True, data_only=True)
    rows, headers, section, expect_header = {}, {}, None, False
    for row in workbook.worksheets[0].iter_rows(values_only=True):
        if not row:
            continue
        if isinstance(row[0], str) and len(row) > 1 and row[1] == SECTION_MARK:
            section, expect_header = row[0].strip(), True
            continue
        if expect_header:
            headers[section] = row
            expect_header = False
            continue
        if section and isinstance(row[0], str):
            key = (section, row[0].strip())
            rows[key] = None if key in rows else row  # the same label twice in one section: refuse to guess
    factors = []
    for item in spec["factors"]:
        key = (item["section"], item["label"])
        row = rows.get(key)
        if row is None:
            raise ValueError(f"Row '{item['label']}' not found once in section '{item['section']}' of {source.name}")
        header = headers[item["section"]][item["column"]]
        if header != item["column_header"]:
            raise ValueError(f"Column {item['column']} of '{item['section']}' is '{header}', expected '{item['column_header']}'")
        unit_in_file = next(c for c in row[1:] if isinstance(c, str) and c != "Link")
        if unit_in_file != item["file_unit"]:
            raise ValueError(f"Unit of '{item['label']}' is {unit_in_file}, expected {item['file_unit']}")
        factors.append(
            {
                "code": item["code"],
                "name": f"{item['section']}: {item['label']}",
                "location": item["location"],
                "unit": item["unit"],
                "value": str(_decimal(row[item["column"]])),
                "basis": item["basis"],
                "gwp_set": item["gwp_set"],
            }
        )
    codes = [f["code"] for f in factors]
    if len(codes) != len(set(codes)):
        raise ValueError("A code appears twice in the map")
    return _library(spec, source, factors)


ROW = re.compile(r"^([A-Z]{2})\d?\s+(.*)$")


def extract_aib_residual_mix(map_path: Path = AIB_MAP) -> dict:
    import pdfplumber

    spec = json.loads(map_path.read_text(encoding="utf-8"))
    source = map_path.parent / spec["file"]
    factors = []
    with pdfplumber.open(source) as pdf:
        for page_number in spec["pages"]:
            for line in (pdf.pages[page_number - 1].extract_text() or "").splitlines():
                match = ROW.match(line.strip())
                if not match:
                    continue
                country, rest = match.groups()
                tokens = rest.split()
                if tokens and all(t == "NA" for t in tokens):
                    continue
                if len(tokens) != 17 or not tokens[0].endswith("%"):
                    continue
                grams = Decimal(tokens[-2].replace(",", ""))
                factors.append(
                    {
                        "code": spec["code"],
                        "name": f"Residual mix {country}",
                        "location": country,
                        "unit": spec["unit"],
                        "value": str(grams / 1000),
                        "basis": spec["basis"],
                        "gwp_set": "",
                        "source_value": f"{tokens[-2]} g CO2/kWh",
                    }
                )
    countries = [f["location"] for f in factors]
    if len(countries) != len(set(countries)):
        raise ValueError("A country appears twice in the residual mix table")
    return _library(spec, source, factors)


def extract_aib_composition(map_path: Path = AIB_COMPOSITION_MAP) -> dict:
    """Share of renewable, nuclear and fossil sources in each country's residual mix, in % as printed (ESRS E1-7)."""
    import pdfplumber

    spec = json.loads(map_path.read_text(encoding="utf-8"))
    source = map_path.parent / spec["file"]
    mixes = {}
    with pdfplumber.open(source) as pdf:
        for page_number in spec["pages"]:
            for line in (pdf.pages[page_number - 1].extract_text() or "").splitlines():
                match = ROW.match(line.strip())
                if not match:
                    continue
                country, rest = match.groups()
                tokens = rest.split()
                if len(tokens) != 17 or not tokens[0].endswith("%"):
                    continue
                shares = {name: str(Decimal(tokens[i].rstrip("%"))) for name, i in spec["columns"].items()}
                if sum(Decimal(v) for v in shares.values()) not in (Decimal("99.99"), Decimal("100.00"), Decimal("100.01")):
                    raise ValueError(f"Residual mix of {country} does not add up to 100%")
                if country in mixes:
                    raise ValueError("A country appears twice in the residual mix table")
                mixes[country] = shares
    data = _library(spec, source, [])
    del data["factors"]
    data["residual_mix_percent"] = dict(sorted(mixes.items()))
    return data


def _library(spec, source, factors):
    return {
        "name": spec["name"],
        "version": spec["version"],
        "source": spec["source"],
        "source_url": spec["source_url"],
        "file": spec["file"],
        "file_sha256": sha256_of(source),
        "published_on": spec["published_on"],
        "year": spec["year"],
        "factors": factors,
    }


def extract_cornerstone(map_path: Path = CORNERSTONE_MAP) -> dict:
    """Sectors, locations, the purchaser-price factors of one year and the exchange rates of that year."""
    import openpyxl

    spec = json.loads(map_path.read_text(encoding="utf-8"))
    source = map_path.parent / spec["file"]
    workbook = openpyxl.load_workbook(source, read_only=True, data_only=True)

    sectors = [[r[0], r[1], r[2]] for r in workbook["Sector Descriptions"].iter_rows(values_only=True, min_row=2) if r[0]]
    locations = [[r[0], r[1], r[4] == "Yes"] for r in workbook["Locations"].iter_rows(values_only=True, min_row=2) if r[0]]

    sheet = workbook[spec["factor_sheet"]]
    header = next(sheet.iter_rows(values_only=True, max_row=1))
    if list(header[:5]) != ["Code", "Name", "Location", "Location Name", "Total GHGs"]:
        raise ValueError(f"Unexpected header in {spec['factor_sheet']}: {header[:5]}")
    factors = {}
    for r in sheet.iter_rows(values_only=True, min_row=2):
        if not r[0]:
            continue
        per_location = factors.setdefault(r[2], {})
        if r[0] in per_location:
            raise ValueError(f"Two factors for {r[0]} {r[2]}")
        per_location[r[0]] = str(_decimal(r[4]))

    rates_sheet = workbook["Exchange Rates"]
    header = next(rates_sheet.iter_rows(values_only=True, max_row=1))
    column = list(header).index(spec["exchange_rate_year_column"])
    rates = {}
    for r in rates_sheet.iter_rows(values_only=True, min_row=2):
        if not r[2] or r[column] is None:
            continue
        value = str(_decimal(r[column]))
        if rates.setdefault(r[2], value) != value:
            raise ValueError(f"Two different exchange rates for {r[2]}")

    data = _library(spec, source, [])
    del data["factors"]
    data.update(
        {
            "price_basis": spec["price_basis"],
            "gwp_set": spec["gwp_set"],
            "blocked_sectors": spec["blocked_sectors"],
            "sectors": sectors,
            "locations": locations,
            "factors_kg_co2e_per_usd": {loc: dict(sorted(v.items())) for loc, v in sorted(factors.items())},
            "exchange_rates_per_usd": dict(sorted(rates.items())),
        }
    )
    return data


def extract_path(map_path: Path) -> Path:
    return map_path.with_name(map_path.name.replace(".map.json", ".extract.json"))


def write_extracts():
    for map_path, extractor in [
        (CO2EF_MAP, extract_co2emissiefactoren),
        (AIB_MAP, extract_aib_residual_mix),
        (CO2EF_WTT_MAP, extract_co2emissiefactoren),
        (CO2EF_DOWNSTREAM_MAP, extract_co2emissiefactoren_by_section),
        (CORNERSTONE_MAP, extract_cornerstone),
        (AIB_COMPOSITION_MAP, extract_aib_composition),
    ]:
        data = extractor(map_path)
        extract_path(map_path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
