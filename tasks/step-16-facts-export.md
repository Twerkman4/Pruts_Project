# Step 16: fact layer with fixed dimensions, and the CSV export

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.1 and 5.7). Step 1 of the refactor plan from the architecture audit.
**Goal:** one read model that turns every stored value of a period into a fact row with 8 fixed dimensions and UD1–UD8, and a CSV export of those rows.

## In scope
1. SPEC v0.19.
2. `src/facts/`: layout and members (`dimensions.py`), datapoint mapping (`mapping.py`), facts service (`services.py`), CSV (`export.py`).
3. Sources: answers, scope 3 amounts, emission results, energy results, the E1-7 split, group answers, E1 narrative answers.
4. *Download CSV* on the group and entity calculation pages; row 2 explains each column; the export is logged.

## Out of scope
- Targets (E1-4), policies and actions as facts; audit trail export; S1 and E2 members of UD1/UD2 (with those steps).

## Done-criteria
- [x] Every mapped datapoint exists in the official catalogue; every number question has a datapoint.
- [x] Emission facts add up to the hand-calculated totals; energy facts match the E1-7 fixture; no datapoint counted twice.
- [x] Entity users get only their own entity; other entities and other tenants get 403.
- [x] CSV: names, descriptions, notation and delimiter of the user, byte order mark.
- [x] Full test suite passes.
