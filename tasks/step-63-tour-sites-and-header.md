# Step 63: spotlight tour, sites page, input header without double buttons (review cluster D)

**Read first:** `CLAUDE.md`, `SPEC.md` 8. Plan approved by the owner on 15 December 2026 (review points 8, 9 and 10;
the old five-card tour of step 50 may be replaced).
**Model:** Sonnet (screens and texts; no new rules, rights or calculations).

## In scope
1. Spotlight tour (`accounts/tour.py`, `core/static/core/tour.js`): five steps on the real entity start page and input
   grid, found by `data-tour="<key>"`. *Step x of 5*, Back, Next, Skip, Escape to skip. *Take the tour* in the Help menu
   restarts. Without JavaScript or without an entity with a data request: the same steps as cards. Finish and skip are
   stored once and logged (unchanged from step 50).
2. *Sites of this entity*: form next to the table, help per field, searchable ISO 3166-1 country list that shows the
   code. The server refuses a code that is not in ISO 3166-1.
3. Input grid header: one set of save buttons (top, sticky); no theme, scope 3 or back links in the header. The entity
   start page has no theme buttons in its header.

## Done-criteria
- [x] Tests: `tests/test_step63_tour_sites_header.py`; `tests/test_tour.py` follows the new texts.
- [x] Tour checked in Chromium (all five steps, no script errors).
- [x] Texts in `src/locale/en.json`; SPEC v0.69. No migration.
