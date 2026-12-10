# Step 11: menu in ESRS order and entities on request

**Read first:** `CLAUDE.md` and `SPEC.md` (section 8).
**Goal:** the menu follows the simplified ESRS, so a user sees where each screen belongs; group roles see the entities only when they ask for them.

Owner decisions of 10 December 2026: follow the order of the simplified ESRS; scope 3 and emissions are part of Climate change (E1); show for double materiality where it belongs (ESRS 2); entities in the menu are a choice (switch, off by default).

## In scope
1. SPEC v0.14 (section 8).
2. Menu sections: General disclosures (ESRS 2), Climate change (E1), Approval, Entities, Administration. Step bar, breadcrumbs and page titles with the same ESRS references.
3. Show/Hide switch for group roles, saved per user and logged; an open entity always shows.
4. Entity menu: Fill in (E1), Scope 3 amounts, Emissions, Review.

## Out of scope
- Other topics (E2–G1), phase-in switches, changes to rights or calculations.

## Done-criteria
- [x] Menu order follows the ESRS (test).
- [x] Group roles see no entities until they switch; entity users always see only their own entities.
- [x] The switch accepts only POST from a logged-in user and redirects only inside the tool.
- [x] All texts English in the language file; full test suite passes.
