# Step 45: entity tree like OneStream

**Read first:** `CLAUDE.md` and `SPEC.md` (section 5.1). Approved by the owner on 13 December 2026.
**Goal:** the user sees at once whether a figure is one entity on its own or a consolidated total.

## In scope
1. Every node that adds up (the group and each sub-consolidation) is shown as "<name> (cons)"; an entity keeps its own name. The text is in the language file.
2. An entity with the same name as its sub-consolidation (the holding with its own data) is listed first under it.
3. The structure screen: tree lines, expand and collapse, bold nodes that add up, columns type, country, currency and active.
4. The same names wherever the tree appears: the results per sub-consolidation, the progress matrix filter, the Excel subtotal rows and the comparison scopes.

## Not in scope
- Any change to the data or the calculation rules.

## Done-criteria
- [ ] The names show "(cons)" on every tree page and in the Excel subtotal rows.
- [ ] The holding entity is first under its sub-consolidation.
- [ ] All texts in the language file. Full test suite passes.
