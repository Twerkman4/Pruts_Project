"""Choice lists for country and currency fields (step 51). Names come from pycountry (ISO 3166 and ISO 4217), so
nobody types a code by hand. Currencies are the ones with a Cornerstone exchange rate (SPEC 12, question 3)."""

from functools import lru_cache

import pycountry


@lru_cache(maxsize=1)
def country_choices():
    return sorted(((c.alpha_2, f"{c.name} ({c.alpha_2})") for c in pycountry.countries), key=lambda pair: pair[1])


@lru_cache(maxsize=1)
def country_codes():
    return frozenset(c.alpha_2 for c in pycountry.countries)


def country_name(code):
    """'Netherlands' for 'NL'; the code itself when it is not in ISO 3166-1."""
    country = pycountry.countries.get(alpha_2=code or "")
    return country.name if country else (code or "")


def currency_choices(current=""):
    """Currencies with an exchange rate in the factor libraries, plus the value that is saved now (never lost)."""
    from factors.models import ExchangeRate

    codes = set(ExchangeRate.objects.values_list("currency", flat=True).distinct()) | {"EUR"}
    if current:
        codes.add(current)
    out = []
    for code in sorted(codes):
        currency = pycountry.currencies.get(alpha_3=code)
        out.append((code, f"{code} – {currency.name}" if currency else code))
    return out


def with_empty(choices, label):
    return [("", label), *choices]
