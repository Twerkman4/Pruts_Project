# Decisions

Each decision has a date, the choice, and the reason. The owner approved all decisions below on 9 December 2026.

## 2026-12-09 · Technology stack: Django and PostgreSQL

- **Choice:** Python 3.13, Django 5.2 (LTS), PostgreSQL 16, server-rendered pages. Tests with pytest. CI with GitHub Actions.
- **Alternatives:** TypeScript with Next.js and Prisma.
- **Reason:** login, permissions, exact decimals (`Decimal`) and testing are built in. Python is also the best fit for reading ledger exports and the Cornerstone Excel file in later steps.

## 2026-12-09 · Language files: JSON with keys

- **Choice:** all user-facing text is in `src/locale/en.json`, with dotted keys (for example `login.title`). Templates use `{% t "key" %}`, Python uses `t("key")`.
- **Reason:** no compile step, easy to review, and a test checks that every key exists and that templates contain no loose English text. Another language is a second JSON file.
- **Deviation from the plan:** the plan mentioned Django's gettext `.po` files. JSON is simpler and meets the same rule.

## 2026-12-09 · Login: temporary password and required two-step login

- The group admin creates a user. The tool shows a temporary password once.
- At the first login, the user must choose a new password (minimum 12 characters) and set up an authenticator app (TOTP).
- The user gets 10 one-time recovery codes. The group admin can reset the password or the two-step login. Both are logged.
- After a wrong code, django-otp slows down the next attempts (throttling).
- Passwords are stored as Argon2 hashes. "Forgot password" by email is not built yet (email is out of scope in step 02).

## 2026-12-09 · Structure and consolidation

- Flat structure: group and entities. `Entity.parent_entity` exists but is not used yet.
- Consolidation: financial control. Every entity is 100% under financial control (`ReportingGroup.consolidation_approach`, `Entity.ownership_share`). The fields allow other set-ups for later customers.
- One reporting period for the whole group. Only one period can be open at a time.
- The external auditor can read the whole group and the audit log, and always has an end date.

## 2026-12-09 · Tenants

- Every customer is a tenant. Groups and users belong to one tenant. The access policy refuses everything across tenants.
- Today there is one tenant (our own company). This prepares the later market roll-out without a rebuild.

## 2026-12-09 · Audit trail: append-only with a hash chain

- Every create, update, delete, login, failed login, logout, role change, submit, reopen, password and two-step action, and every refused access, is logged with who, what, when, old value, new value and reason.
- A PostgreSQL trigger refuses UPDATE, DELETE and TRUNCATE on the log table.
- Each entry stores the SHA-256 hash of the previous entry. The audit log screen checks the whole chain.
- **For hosting:** the table owner can switch triggers off. Therefore the application must connect with a separate database role that only has `INSERT` and `SELECT` on `audit_auditlogentry` and does not own the tables. Migrations run with the owner role. To do before the first hosted environment.

## 2026-12-09 · Evidence files and factor versions

- Evidence files (`Attachment`) store a SHA-256 hash. After an entity is submitted, its files cannot be deleted or added.
- Emission factors belong to a `FactorLibraryVersion`. After release, the database refuses any change to the version and its factors.
- Loading the Cornerstone file comes in a later step.

## Open · Hosting

- EU only. Not needed for step 02 (everything runs locally and in CI). Proposal: Scaleway (Amsterdam or Paris), with managed PostgreSQL and S3-compatible object storage for evidence files. Decide before the first test environment.
