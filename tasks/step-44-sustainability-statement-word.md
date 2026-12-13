# Step 44: draft sustainability statement (Word)

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.7 and 5.12). Plan approved by the owner on 13 December 2026.
**Goal:** the group downloads one Word file with everything the tool holds, in ESRS order, as the start of the report.

## In scope
1. *Download sustainability statement (Word)*: a .docx made with python-docx. ESRS 2 basis first, then only the material topics, in ESRS order.
2. Per disclosure requirement: the group's answers word for word, the policies, actions and targets, the group's numbers from the fact layer as a table, and a line per datapoint left out by phase-in. A missing answer shows "Not provided".
3. "DRAFT" on every page while the period is not approved.
4. Group admin, group reviewer and auditor only (server side); each download in the audit trail.

## Not in scope
- Text written by the tool or by AI; XBRL tagging; previous-year columns.

## Done-criteria
- [ ] The file opens and holds the topics, answers, items and numbers of the fixture.
- [ ] Entity users get 403; the download is logged.
- [ ] DRAFT only before approval.
- [ ] All texts in the language file. Full test suite passes.
