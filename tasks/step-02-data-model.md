# Step 02: data model, users and roles

**Read first:** `CLAUDE.md` and `SPEC.md` (especially sections 2, 4, 5 and 10).
**Goal:** a working foundation: the structure of a group and its entities, users with roles, server-side access control, and an audit trail. No reporting screens yet.

## How to start

1. **Do not build yet.** First write a plan and wait for approval.
2. The plan must include:
   - A proposal for the technology stack (2 options, with a recommendation and the reasons). Follow section 9 of `CLAUDE.md`.
   - The proposed data model as a simple diagram or table list.
   - The list of files you will create.
   - Risks and open questions.
3. After approval, build in small commits.

## In scope

### 1. Organisation structure
- **Group**: name, country, reporting currency.
- **Entity**: belongs to one group. Name, country, local currency, legal identifier (optional), active/inactive.
- **Reporting period**: group-level. Start date, end date, status (draft / open / closed). Stores which ESRS version applies (a field only; no ESRS content yet).
- Keep the model open for later: consolidation approach and ownership share per entity (see open questions below). Do not build logic for it now.

### 2. Users and roles
Roles are exactly as in `SPEC.md` section 4:
- Group admin
- Group reviewer
- Entity manager
- Entity user (the "entity filler" in the spec)
- External auditor (read-only, time-limited access)

Rules:
- A group role applies to the whole group. An entity role applies to **one specific entity**.
- One user can have different roles in different entities. Model this as role assignments (user + role + scope), not as a single role field on the user.
- Auditor access has an end date. After that date, access stops automatically.
- Login: simple and secure (email + password with a strong hash, or the option you recommend in the plan). Do not build "forgot password" emails yet; leave a clear placeholder. Single sign-on is out of scope.

### 3. Access control (server-side)
- One central place where permissions are decided. Not scattered over many endpoints.
- Implement the rules from `SPEC.md` section 4:
  - Entity users can never see or change data of another entity.
  - Group reviewer and auditor can read everything in the group but cannot change anything.
  - Only the group admin can manage users, entities and periods.
  - Only the entity manager can submit an entity. After submit, the entity data is **locked**. Only the group admin can reopen it, with a reason.
- Build the **lock mechanism** now, even though there is little data yet. Use a simple placeholder "entity submission" record per entity per period.

### 4. Audit trail
- Every create, update, delete, login, role change, submit and reopen is logged: who, what, when, object, old value, new value, reason (when required).
- The log is append-only. Normal users, including the group admin, cannot edit or delete log entries.
- The group admin and the auditor can view the log. Entity users cannot.

### 5. Minimal screens (English, plain, laptop)
Only what is needed to prove the foundation works:
- Login and logout.
- A simple page showing the current user, their role(s) and the entities they can access.
- Group admin: create/edit entities, invite or create users, assign roles, open/close a period.
- Entity manager: a "Submit entity" button.
- Audit log viewer (group admin and auditor).
- All texts come from language files (see `CLAUDE.md` section 2). Add a short plain-English help text on each screen.

### 6. Test fixture and seed data
Create `tests/fixtures/` with fictional data:
- 1 group, 2 entities (for example one Dutch, one German), 1 open reporting period.
- At least one user for each role, plus one user who is entity manager in entity A and entity user in entity B.
- The fixture can be loaded with one command and used by all tests.

## Out of scope (do not build)
- ESRS datapoints, questions, explanations, materiality.
- Any emission calculation, upload, Cornerstone mapping, or reporting export.
- AI features.
- Single sign-on, mobile layout, other languages than English, email sending.

## Done-criteria (all must be true)

- [ ] Plan approved by the owner before building started.
- [ ] Technology decision recorded in `docs/decisions.md`.
- [ ] Data model documented in `docs/data-model.md` (diagram or table list, plain language).
- [ ] The test fixture loads with one command.
- [ ] Tests prove, for **every role**, what is allowed and what is refused (a permissions matrix test).
- [ ] Tests prove entity isolation: a user of entity A gets a refusal (not just empty data) for every read and write on entity B.
- [ ] Tests prove the user with two different roles in two entities gets the correct rights in each.
- [ ] Tests prove the lock: after submit, entity user and entity manager cannot change data; group admin can reopen with a reason; the reopen is logged.
- [ ] Tests prove the auditor loses access after the end date.
- [ ] Tests prove the audit log is append-only and every action listed above creates a log entry.
- [ ] All user-facing text is English, comes from language files, and is plain (B1).
- [ ] No secrets in the repository. Passwords are stored as strong hashes only.
- [ ] Short report to the owner: built, tested, still open.

## Open questions for the owner (ask in the plan; do not guess)

1. Consolidation approach per entity: operational control, financial control, or equity share? Is a partial ownership percentage needed in the data model now?
2. Can an entity have a parent entity (a hierarchy inside the group), or is the structure flat: group and entities only?
3. How are users created: invited by email, or created by the group admin with a temporary password? (Email sending is out of scope for now.)
4. Does the external auditor need access to the whole group, or can it be limited to selected entities?
5. Should a reporting period be able to differ between entities (different financial year-end), or is one period for the whole group enough?
6. Which login method is wanted for this first version: email and password only, or is a second factor required from the start?
