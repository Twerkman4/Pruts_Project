# Step 51: calm top bar, Save and close, approval on click, My settings

**Read first:** `CLAUDE.md` and `SPEC.md` (section 8, step 51). Plan approved by the owner on 14 December 2026, with the recommended answers to the open questions. This is the first of three steps (51 to 53) of the UX plan.
**Goal:** the tool feels calm and consistent: a simple top bar, the same save buttons everywhere, English messages only, and no long list of open points before the user asks to approve.

## In scope
1. Top bar: app name, one context block (group, period with a direct choice, scenario, open entity), *Administration*, a *Help* menu and a user menu (name, email, *My settings*, number format, *Log out*). No separate *Apply* buttons.
2. *My settings*: profile and roles (read only), number format, entities in the menu, change own password, two-step status, new recovery codes after the current password, start the tour again. Every change in the audit trail.
3. *Save* and *Save and close* on every edit screen (DMA item, disclosure requirement, policy/action/target, regions, other E1 disclosures, entity, sub-consolidation, group settings, input grid, scope 3 grid). One helper on the server (`core/saving.py`). A warning when leaving a form with unsaved changes.
4. No browser validation (`novalidate` on every form); the server message in English from the language file.
5. Topic pages: one row per disclosure requirement (E5-1 and E5-5 no longer twice), and general texts instead of climate texts for E2 to G1.
6. Approve (DMA, topic, period) and submit (theme): the button is active; open points appear only after a click, grouped per page with *Go to*.
7. Entity and group forms: label next to field; country and currency as drop-down lists.

## Not in scope
- The flow per topic, the phase-in order and the DMA and disclosure layout (step 52).
- E1-7/E1-8 explanation, drilldown, admin input for entities and drag and drop in the structure (step 53).
- Any change in rights, locking, calculation or the rules for approval.

## Done-criteria
- [x] The top bar has no *Apply* button and fits on one line at 1280 px.
- [x] *My settings* works for every role; new recovery codes need the current password and are logged.
- [x] Every edit screen has *Save* and *Save and close*; tests check both redirects.
- [x] Every `<form>` in the templates has `novalidate` (test).
- [x] No disclosure requirement code shows twice on a topic page (test).
- [x] Open points show only after a click on *Approve* (tests for DMA, topic and period).
- [x] Country and currency are drop-down lists; an unknown code is refused.
- [x] All texts in the language file; full test suite passes.
