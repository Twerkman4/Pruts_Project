"""Step 74: factors for scope 3 category 9 (freight per tonne-km) and 12 (waste treatment per tonne), SPEC 6.2 and 6.7."""

import json
from decimal import Decimal

import pytest

from core.texts import t
from factors.extract import CO2EF_DOWNSTREAM_MAP, extract_co2emissiefactoren_by_section, extract_path
from factors.models import EmissionFactor, FactorLibraryVersion
from scope3.models import method_for

LIBRARY = ("CO2emissiefactoren.nl (freight and waste)", "2026 (downloaded 2026-12-09)")


def test_extract_matches_the_official_file():
    stored = json.loads(extract_path(CO2EF_DOWNSTREAM_MAP).read_text(encoding="utf-8"))
    assert extract_co2emissiefactoren_by_section(CO2EF_DOWNSTREAM_MAP) == stored


def test_a_wrong_column_header_is_refused(tmp_path):
    spec = json.loads(CO2EF_DOWNSTREAM_MAP.read_text(encoding="utf-8"))
    spec["factors"][0]["column"] = 2  # TTW instead of WTW
    moved = tmp_path / "moved.map.json"
    moved.write_text(json.dumps(spec), encoding="utf-8")
    (tmp_path / spec["file"]).symlink_to(CO2EF_DOWNSTREAM_MAP.parent / spec["file"])
    with pytest.raises(ValueError, match="Totaal \\(WTW\\)"):
        extract_co2emissiefactoren_by_section(moved)


def _factor(code):
    return EmissionFactor.objects.get(library_version__name=LIBRARY[0], library_version__version=LIBRARY[1], code=code)


# Values copied by hand from the source file (rows as shown in Excel).
@pytest.mark.parametrize(
    "code, value, unit, location",
    [
        ("freight.road.bulk.tractor_semitrailer", "0.088", "tonne-km", ""),
        ("freight.road.bulk.truck_lzv", "0.085", "tonne-km", ""),  # same name as the container row: found by section
        ("freight.road.container.truck_lzv", "0.109", "tonne-km", ""),
        ("freight.water.bulk.sea_deep_sea", "0.007", "tonne-km", ""),
        ("freight.water.container.sea_deep_sea", "0.012", "tonne-km", ""),
        ("freight.rail.bulk.electric", "0.009", "tonne-km", ""),  # WTW: not 0 for electric rail
        ("freight.air.bulk.long_haul", "0.55", "tonne-km", ""),
        ("waste.recycling.plastics_pp", "51", "tonne", "NL"),
        ("waste.wte.residual", "38", "tonne", "NL"),
        ("waste.wte.hazardous", "38", "tonne", "NL"),
        ("waste.incineration.hazardous", "2420", "tonne", "NL"),
    ],
)
def test_factor_values_units_and_location(db, code, value, unit, location):
    factor = _factor(code)
    assert factor.value == Decimal(value) and factor.unit == unit and factor.location == location
    assert factor.year == 2026


def test_library_is_released_with_source_and_hash(db):
    library = FactorLibraryVersion.objects.get(name=LIBRARY[0], version=LIBRARY[1])
    assert library.is_released and library.file_name == "co2emissiefactoren-2026-downloaded-2026-12-09.xlsx"
    assert len(library.file_sha256) == 64
    factors = EmissionFactor.objects.filter(library_version=library)
    assert factors.filter(code__startswith="freight.").count() == 30
    assert factors.filter(code__startswith="waste.").count() == 26
    # Avoided emissions are never loaded: no waste factor is negative.
    assert not factors.filter(value__lt=0).exists()


def test_hand_calculated_examples(db):
    """The examples of the plan (SPEC 6.7): tonnes × km × factor and tonnes × factor."""
    assert Decimal("20") * Decimal("350") * _factor("freight.road.bulk.tractor_semitrailer").value == Decimal("616")
    assert Decimal("12") * _factor("waste.recycling.plastics_pp").value == Decimal("612")
    assert Decimal("5") * _factor("waste.wte.residual").value == Decimal("190")
    assert Decimal("1") * _factor("waste.incineration.hazardous").value == Decimal("2420")


def test_every_category_9_to_15_has_a_method_text():
    for number in range(9, 16):
        method = method_for(number)
        assert method != "none"
        assert t(f"scope3.method.{method}") != f"scope3.method.{method}"
