"""All user-facing text comes from language files in src/locale/<language>.json.

Keys are dotted names, for example "login.title". Code and templates never contain user-facing English.
"""

import json
from functools import lru_cache

from django.conf import settings


class MissingText(KeyError):
    pass


@lru_cache(maxsize=8)
def load_texts(language: str) -> dict[str, str]:
    path = settings.TEXTS_DIR / f"{language}.json"
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def t(key: str, **values) -> str:
    texts = load_texts(settings.TEXTS_LANGUAGE)
    try:
        text = texts[key]
    except KeyError as exc:
        raise MissingText(f"No text for key '{key}' in language file '{settings.TEXTS_LANGUAGE}'.") from exc
    return text.format(**values) if values else text
