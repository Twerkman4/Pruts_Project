# Step 06: scope 3 by manual entry of amounts

**Read first:** `CLAUDE.md` and `SPEC.md` (especially sections 6.1, 6.2 and 6.3).
**Goal:** calculate scope 3 from yearly amounts that entities enter per spend category (no ledger upload), and category 3 from the energy answers.

Plan approved by the owner on 9 December 2026 (document "Step 06: scope 3 met handmatige invoer van bedragen", including the answers to the open questions and the proposed short list).

## In scope
1. Cornerstone EEIO v1-2026 from `reference/factors/`: sheet 2026PUR (purchaser price), sector descriptions, locations and 2026 exchange rates. Map file, extract checked against the source by a test, read-only after release. Well-to-tank factors of CO2emissiefactoren.nl 2026 for category 3.
2. The 15 scope 3 categories per period with a status (relevant, not relevant with reason, not calculated yet). Spend-based: 1, 2, 4, 5, 6, 7, 8. Category 3 from the energy answers. 9 to 13: status only. 14 and 15: outside the tool, status only.
3. The group's short list of spend categories (one scope 3 category and one Cornerstone sector each), with the proposed list for a manufacturing company. Energy and fuel sectors are blocked.
4. Amounts per entity: spend category, amount without VAT, currency, supplier country, description, label and reason. Clear third-party rules on the screen.
5. Separate scope 3 submission by the entity manager, with a logged confirmation of the third-party rules. Only the group admin reopens, with a reason.
6. Scope 3 in the same calculation run and screens as scope 1 and 2, with origin per line and totals per category.

## Out of scope
- Ledger upload and AI suggestions for the mapping.
- Attachments for an amount.
- A method for categories 9 to 13; categories 14 and 15.
- Region factors for countries without own factors; well-to-tank factors outside NL.

## Done-criteria
- [x] Spec v0.8 with sections 6.2 and 6.3 rewritten.
- [x] Extract matches the Cornerstone file; released factors, sectors, locations and rates cannot change.
- [x] Hand-calculated values in `tests/fixtures/step06_scope3.json` (EUR, CNY, TRY and USD; suppliers in NL, CN, DE, US, TR and AW) match to the last decimal, also per category and per entity.
- [x] Energy and fuel sectors cannot be chosen; every amount gives exactly one result; scope 1 and 2 unchanged.
- [x] Country without factor or currency without rate: no result, a message.
- [x] All 15 categories have a status; "not relevant" needs a reason.
- [x] Rights per role and entity isolation on every new screen (403); lock after submission, separate from the energy lock.
- [x] Every change in the audit trail; all texts English in the language file; full test suite passes.
