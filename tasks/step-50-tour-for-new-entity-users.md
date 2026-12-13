# Step 49: short tour for new entity users

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 1, 4 and 8). Plan approved by the owner on 13 December 2026, with the three open questions answered as proposed.
**Goal:** someone without CSRD knowledge knows in one minute where to start, how the grid works, what evidence and the data quality label mean, and that submitting locks the data.

## In scope
1. A tour of five cards with *Next*, *Back* and *Skip*: the tool and your part, the entity start page, the input grid, evidence and data quality, submit and lock. Card 5 differs for an entity manager and an entity user.
2. Shown once, after the first login (own password and two-factor done), to entity managers and entity users. Group roles do not get it automatically.
3. A *Tour* link in the top bar opens it again for every user.
4. Finishing or skipping is stored on the user and recorded in the audit trail.

## Not in scope
- An overlay that points at the real buttons.
- Showing the tour again for a new period.
- Any change in rights, locking or calculation. The cards show no data.

## Done-criteria
- [x] The tour appears once, only for entity roles, and not before password change and two-factor.
- [x] Skip and finish are stored and logged; reopening works and does not log again.
- [x] Card 5 text matches the role.
- [x] All texts in the language file.
- [x] Full test suite passes.
