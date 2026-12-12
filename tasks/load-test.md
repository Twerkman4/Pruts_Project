# Load test (SPEC section 8 and 10: at least 50 concurrent users)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 8 and 10). Plan "Belastingtest", approved by the owner on 12 December 2026 with the four proposals (target numbers, Locust and gunicorn, fixes in files of PR 31 only after it is merged, 25 entities and about 80 users).
**Goal:** show that the tool stays fast with 50 concurrent users, find the bottlenecks and fix them.

## In scope
1. Fictional load-test data: one group with 25 entities in 3 sub-consolidations, 3 sites each, an approved DMA, a started data request with answers and scope 3 amounts; 1 group admin, 2 group reviewers, 1 auditor, 25 entity managers and 50 entity users.
2. A Locust script with the real role mix, login with password and two-step code, think time, and the main pages and saves.
3. Runs with 50 and 100 users against gunicorn and PostgreSQL, with secure cookies (`CSRD_DEBUG=false`) as in production.
4. Fixes without a change in behaviour, each with a test; read limits per page in the normal test suite.
5. Report in `docs/load-test.md`.

## Not in scope
- Changes to screens or rules.
- Hosting (still open).
- Weaker password hashing to make login faster.

## Target numbers (approved 12 December 2026)
- 50 users: 95% of the pages within 1 second, 95% of the saves within 1.5 seconds, the calculation run for 25 entities within 10 seconds, no errors.

## Done-criteria
- [x] Load-test data and script are in the repository, with instructions.
- [x] Targets met at 50 users, measured before and after the fixes (see `docs/load-test.md`).
- [x] No errors at 100 users.
- [x] Tests for the fixes and read limits for the entity page and the grid.
- [ ] Measure again after PR 31 (progress matrix and step bars) is merged.
- [x] Full test suite passes.
