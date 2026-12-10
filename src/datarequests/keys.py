"""Question keys follow the simplified ESRS as <topic>_<number> (catalogue v3; owner decision, 10 December 2026).

Calculation runs, approvals and the audit log made before v3 keep the old keys, because they cannot change. This map
reads an old key as its v3 key, for example to show the question title of an old calculation line."""

LEGACY_KEYS = {f"E{n}": f"E1_{n}" for n in range(1, 10)}


def current_key(key: str) -> str:
    return LEGACY_KEYS.get(key, key)
