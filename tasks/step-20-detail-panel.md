# Step 20: history in the side panel, audit log CSV, no inline styles

**Read first:** `CLAUDE.md` and `SPEC.md` (sections 5.7 and 8). Step 5 of the refactor plan from the architecture audit.
**Goal:** on the detail page of a question, the side panel shows the history of what is on the page; the audit log can be downloaded; all styling lives in one stylesheet.

## In scope
1. History panel on the question page: action, line, who, when, old and new value, from the audit log. Only for group admin and auditor.
2. *Download CSV* on the audit log page (SPEC 5.7). Same file rules as the fact export. The download is logged.
3. The remaining inline styles move to `app.css`.

## Done-criteria
- [x] Group admin and auditor see the history; entity users and the group reviewer do not.
- [x] The panel shows no entries of another entity.
- [x] The audit log CSV is refused without the right and for another group; each download is logged.
- [x] No template holds `style="`.
- [x] Full test suite passes.
