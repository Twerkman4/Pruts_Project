# Security audit: tenant isolation and session lifetime (13 December 2026)

Scope: can one paying customer (tenant) see, change, export or infer data of another tenant; are entities and
sub-consolidations inside a tenant separated; must every user log in again within 12 hours. Only the code in this
repository and a local PostgreSQL 16 with the fictional fixture were examined. No production system exists yet.
No existing code was changed. New files: `tests/test_security_tenants.py`, `tests/test_security_sessions.py`, this
document.

## Status update (14 December 2026)

Fixed, and their tests no longer xfail: **F1** (login on every page and the check comes first in every export), **F2**
(no names of another tenant in the audit log), **F7** (user management only inside the own group) and **S1** (fixed
end 8 hours after login; SPEC 8 v0.60). Details in `docs/decisions.md`. Line numbers below are those of 13 December.
Second round, also 14 December: **F3, F4, F5, F8, S2, S3, L4** are fixed (see `docs/decisions.md`).
Still open: D1 to D3 (database roles and RLS, separate task), B1 to B3 (depend on hosting).

## 1. What the tool looks like today

| Part | Finding |
|---|---|
| Stack | Python 3.13, Django 5.2, PostgreSQL 16, server-rendered pages. No JSON API, no SPA, no background workers, no cache server, no e-mail, no AI service. |
| Data model | `Tenant` → `ReportingGroup` → `ConsolidationUnit` (sub-consolidation tree) and `Entity` → all business data. Only four tables have a `tenant_id`: `tenancy_reportinggroup`, `accounts_user`, `attachments_attachment`, `audit_auditlogentry`. Every other table reaches the tenant through `group` or `entity` (2 to 5 joins). Reference tables (factors, ESRS catalogue, question catalogue) are global and read-only. |
| Login | Email + password (Argon2) → forced password change → TOTP (django-otp) with recovery codes. Django database sessions, cookie `sessionid`, HttpOnly, Secure when `DEBUG` is off. `SESSION_COOKIE_AGE` = 8 h. No "remember me", no access or refresh tokens, no SSO. |
| Separation | Application level only. One function decides every right: `access.policy.decide` (`src/access/policy.py:185`). It first compares `group.tenant_id` with `user.tenant_id` (line 195) and then the role. Views load the object by id, walk to its group or entity and call `require(...)`. The tenant is never read from browser input. |

## 2. Results per point

Severity: **High** = data of another tenant or a takeover is possible; **Medium** = weakens isolation or a control
does not work as intended; **Low** = small information leak or defence in depth.

### 2.1 Database

| # | Check | Result | Evidence | Severity | Proposed fix |
|---|---|---|---|---|---|
| D1 | `tenant_id` on every table with customer data | **Unsafe (design)** | Only 4 tables have it (see section 1). Example: `datarequests_answer` has only `entity_id`. | Medium | Add `tenant_id` (not null, indexed) to every customer table, filled from the parent, with composite foreign keys `(tenant_id, group_id)` so a row can never point to a parent of another tenant. Needed before RLS. |
| D2 | Row-level security | **Unsafe** | No `ENABLE ROW LEVEL SECURITY` or `CREATE POLICY` anywhere in `src/*/migrations`. Test: `test_database_has_no_row_level_security`. | Medium (High once there are real customers) | Enable RLS with `FORCE ROW LEVEL SECURITY` on every customer table, policy `tenant_id = current_setting('app.tenant_id')::bigint`. |
| D3 | Can the app user bypass it | **Unsafe in dev/CI, not checkable for hosting** | `docker-compose.yml` and `.github/workflows` connect as `POSTGRES_USER` = superuser and table owner. `docs/decisions.md` (audit trail) already lists a separate role as a TODO. Test: `test_database_user_of_the_tests_can_bypass_everything`. | High for hosting if not done | Three roles: `csrd_owner` (migrations), `csrd_app` (NOSUPERUSER, NOBYPASSRLS, not owner, only DML; on the audit table only INSERT and SELECT), `csrd_readonly` (support). |
| D4 | Tenant context leaking through connection pooling | **Safe today** | No tenant context is stored in the connection; `CONN_MAX_AGE = 60` (`src/config/settings.py:99`) only reuses connections. The period choice uses a `ContextVar` that is reset after each request (`src/core/middleware.py:33`). | – | When RLS comes: set the tenant with `SET LOCAL` / `set_config(..., true)` inside the request transaction (`ATOMIC_REQUESTS`), never a session-wide `SET`, and test with PgBouncer in transaction mode. |
| D5 | Cross-tenant links inside the database | **Unsafe (defence in depth)** | Nothing in the database stops for example an `Answer` of entity X (tenant 2) pointing to a `RequestedQuestion` of tenant 1; only the views check it (for example `src/datarequests/views.py:163`). | Low | Solved by the composite keys of D1. |

### 2.2 API (every endpoint)

| # | Check | Result | Evidence | Severity | Proposed fix |
|---|---|---|---|---|---|
| A1 | Server checks tenant and role on every endpoint | **Safe, with one exception (F1)** | `test_customer_a_cannot_read_change_or_delete_anything_of_customer_b` calls all 145 urls that carry an id (154 minus the 9 own-account urls) with the ids of the other tenant, GET and POST, with and without query parameters: every answer is 403/404/405, no name of the other tenant appears, and a full snapshot of every business table is unchanged afterwards. Same in the other direction and without login. | – | Keep the sweep test: it fails for every new url that is not protected. |
| A2 | Tenant never taken from browser input | **Safe** | Groups, entities and users are always looked up from the url id and then checked. A planted `tenant` or `group` field is ignored. Tests: `test_the_tenant_is_never_taken_from_the_browser`, `test_new_users_always_get_the_tenant_of_the_group_admin`. | – | – |
| **F1** | Exports without login | **Unsafe** | `src/facts/views.py:23-34` and `:50-61`: `group_export`, `entity_export`, `group_export_xlsx` and `entity_export_xlsx` only call `services.facts()` (the access check) when the group has a current period. When every period is closed (normal after year end) they skip the check and return 200, also **without login**, with the group or entity name in the file name (for example `northwind-industrial-group-facts.xlsx`). Ids are sequential, so anyone can list the names of all groups and entities of all tenants. The view also writes an `EXPORT` entry. Test: `test_exports_refuse_other_customer_when_no_period_is_open` (xfail). | **High** | Call `require(user, VIEW_GROUP / VIEW_ENTITY_DATA, ...)` as the first line of every export view, before `current_period`. Add `login_required` (or a global login middleware) so no view depends on a later check. |
| F3 | Existence of other tenants' ids | **Unsafe (inference)** | Every view does `get_object_or_404` first and the tenant check second, so an existing id of another tenant gives 403 ("belongs to another customer") and a free id 404. Test: `test_other_customer_ids_cannot_be_told_apart_from_free_ids` (xfail). | Low | Answer 404 for `access.other_tenant`; or look up with a tenant filter (`Entity.objects.filter(group__tenant=request.user.tenant)`). Long term: random public ids (UUID) instead of sequential ids in urls. |

### 2.3 Rights inside one tenant

| # | Check | Result | Evidence | Severity | Proposed fix |
|---|---|---|---|---|---|
| R1 | Entity user sees only own entities, also in totals and consolidations | **Safe** | Group totals, exports, comparison, account tree, data quality, statement and every group page need a group role (`src/facts/services.py:485-490`, `src/access/policy.py:212`). Test: `test_entity_user_gets_no_totals_or_consolidation_of_the_group` (also with `?scope=` and `?unit=`). Existing tests: `tests/test_isolation.py`, `tests/test_permissions_matrix.py`. | – | – |
| R2 | Sub-consolidations with their own rights | **Not applicable** | `ConsolidationUnit` has no roles. Rights exist per group and per entity only (`src/accounts/models.py:46`, SPEC section 4). A "sub-consolidation manager" who sees only one unit is not possible today. | – | If needed, it is a SPEC change (new role with a unit scope). |
| **F7** | Group admin of group 2 can take over users of group 1 (same tenant) | **Unsafe** | `src/tenancy/views.py:146,180,188` look up the user with `tenant=group.tenant`, and `src/accounts/services.py:143` only compares tenants. A group admin of any group can reset the password (and sees the new one) and the 2FA of any user of the tenant, including the group admin of another group, and can then log in as that person. Test: `test_group_admin_cannot_take_over_a_user_of_another_group` (xfail). | **High** (once a tenant has more than one group) | Only allow these actions on users who have a role in that group and no group role in any other group; else require a tenant-level admin. |
| F8 | Audit log per group | **Unsafe** | `src/audit/views.py:17,25` filter by tenant: the group admin and the external auditor of one group read every change of every other group of the tenant, with old and new values. Test: `test_audit_log_shows_only_the_own_group` (xfail). | Medium | Store `group_id` on each audit entry and filter by it. |

### 2.4 Other leaks

| # | Check | Result | Evidence | Severity | Proposed fix |
|---|---|---|---|---|---|
| **F2** | Audit log of the attacker | **Unsafe** | A refused attempt is logged under the actor's tenant with `object_label=str(target)` (`src/access/policy.py:351-356`, `src/audit/services.py:66,75`). So a group admin of tenant A who tries `/groups/<id>/entities/` for ids of tenant B then reads the names of B's groups and entities in A's own audit log and CSV export. Test: `test_audit_log_of_customer_a_never_shows_names_of_customer_b` (xfail). | **High** | For `ACCESS_DENIED` on another tenant's object store only type and id, never the label; keep the full detail in an operator-only security log. |
| F4 | Audit chain counter | **Unsafe (small)** | `src/audit/views.py:19` runs `verify_chain()` over the whole table (all tenants) and shows the count, so each tenant sees the activity of all others. Also slow as the table grows. Test: `test_audit_page_counts_only_own_entries` (xfail). | Low | One hash chain per tenant (previous hash of the same tenant). Also makes deleting one tenant possible (section 2.6). |
| L1 | Evidence files and download links | **Safe** | Files are stored under `tenant-<id>/entity-<id>/...` (`src/attachments/services.py:31`) and the tool has no download url at all. Test: `test_evidence_files_are_stored_per_tenant_and_have_no_public_link`. | – | When downloads come: stream through a view with `require(...)`, never a public bucket url; signed urls max 5 minutes. |
| L2 | Exports and reports | **Safe except F1** | CSV, Excel, Word and audit exports check the rights in `services.facts` / `statement.build` and are logged. | – | See F1. |
| L3 | Search, cache, background tasks, e-mail | **Not present** | No search function, no shared cache (only a per-request cache that is emptied each request, `src/core/request_cache.py:34`; `lru_cache` only on reference files), no background jobs, no e-mail. | – | When added: tenant id in every cache key, job argument and index. |
| L4 | Error messages | **Unsafe by default** | `DEBUG` defaults to `true` when `CSRD_DEBUG` is not set (`src/config/settings.py:19`). With debug on, any error shows a full trace with settings, SQL and data of any tenant. The 403 page itself only shows a reason text (`src/templates/403.html`). | High if deployed like this | Default `DEBUG` to false; fail start-up if debug is on outside local development. |
| L5 | Logs | **Not checkable** | No `LOGGING` configuration; logs go to stdout of the host. Hosting is not chosen. | – | Do not log request bodies; include tenant id; EU log storage. |

### 2.5 AI features

**Not present.** No AI library or service is called anywhere in `src/` (SPEC section 7 describes AI only as a later
feature). When added: one index per tenant (or a mandatory tenant filter that the AI layer cannot remove), build the
prompt only from data the user may see through `access.policy`, no shared conversation memory, EU processing.

### 2.6 Administration

| # | Check | Result | Evidence | Severity | Proposed fix |
|---|---|---|---|---|---|
| B1 | Who of our staff can reach customer data | **Not checkable / unsafe by design** | There is no Django admin and no staff role in the app. Access is therefore only by database access or `manage.py shell`, which is not logged by the tool. Who has that access depends on the hosting, which is not chosen. | Medium | Named personal database accounts, read-only by default, `pgaudit` on, break-glass procedure with approval, access logged outside the database. |
| B2 | Restore one customer | **Not possible today** | Back-ups are not set up yet. Data of all tenants is in the same tables, so a restore restores everyone. | Medium | Per-tenant export/import script (all rows by tenant id, plus `tenant-<id>/` files), tested; or a database per tenant (section 3). |
| B3 | Fully delete one customer | **Not possible today** | Every foreign key is `on_delete=PROTECT`; the audit table refuses DELETE (`src/audit/migrations/0002_append_only_trigger.py`); and the one global hash chain would break for every other tenant. Personal data (emails in `actor_label`) can then never be erased. | Medium | Per-tenant hash chain (F4), a reviewed delete procedure run by the owner role, deletion of the `tenant-<id>/` folder and of back-ups after the retention period. |
| F5 | Blocking a whole customer | **Unsafe** | `Tenant.is_active` exists (`src/tenancy/models.py:14`) but is never checked. Test: `test_deactivated_customer_is_locked_out` (xfail). | Medium | Check `user.tenant.is_active` in `decide()` and in the login form. |

### 2.7 Sessions

| # | Check | Result | Evidence | Severity | Proposed fix |
|---|---|---|---|---|---|
| **S1** | Re-login at the latest 12 h after login, also when active | **Unsafe** | Django sets a new expiry (now + 8 h) every time the session is changed. Choosing a period in the top bar changes it (`src/core/views.py:54`). A user who does that every few hours is never logged out. The server stores no login time. Tests: `test_active_session_is_refused_12_hours_after_login`, `test_server_stores_the_login_time_in_the_session` (xfail). Without session changes it is safe: `test_session_without_activity_is_refused_after_12_hours`, `test_session_with_page_views_is_refused_after_12_hours`. | **High** (it is a stated requirement) | Store `login_at` in the session at login; a middleware logs out (`logout()`) when `now - login_at > 12 h`, independent of activity; also cap the expiry with `request.session.set_expiry()` to the remaining time so the cookie and the database row never outlive it. |
| S0 | Enforced by the server, not only the browser | **Safe** | The tests keep the cookie and move only the server clock; the database session expires (`django_session.expire_date`). | – | – |
| S4 | Session cookie, access token, refresh token, remember me, SSO | **Safe / not present** | Only `sessionid` and `csrftoken` are set; HttpOnly; max-age 8 h. No token, refresh, remember-me or SSO code. Tests: `test_login_sets_only_the_session_and_csrf_cookie`, `test_remember_me_field_does_not_extend_the_session`, `test_there_is_no_token_refresh_or_sso_endpoint` (fails as soon as one is added). | – | When SSO comes: send `prompt=login` and `max_age=43200`, check `auth_time` in the ID token, never refresh silently. |
| S5 | Logout ends the session | **Safe** | `logout()` deletes the server session; a copied cookie is refused. Test: `test_logout_ends_the_session_on_the_server`. | – | – |
| S6 | Password change ends other sessions | **Safe** | Django ties the session to the password hash. Tests: `test_own_password_change_ends_other_sessions`, `test_password_reset_by_group_admin_ends_sessions_of_the_user`. | – | – |
| S7 | Blocking a user ends sessions | **Safe in the data model** | `is_active=False` and removing a role work at once. Tests: `test_blocked_user_is_refused_at_once`, `test_removed_role_takes_effect_at_once`. There is no "block user" button yet. | – | – |
| **S2** | 2FA reset ends sessions | **Unsafe** | `reset_two_factor` (`src/accounts/services.py:91`) deletes the devices but not the sessions; the open session is sent to the 2FA set-up page (`src/accounts/middleware.py:34`) and can register a new authenticator app without knowing the password. Test: `test_two_factor_reset_ends_existing_sessions` (xfail). | Medium | Delete all sessions of the user on 2FA reset, password reset, block and tenant block. |
| S3 | End all sessions of a user | **Missing** | No "log out everywhere" and no list of sessions per user. Test: `test_a_user_can_end_all_own_sessions` (xfail). | Low | Keep a user-to-session table (or `django-user-sessions`), add "log out everywhere" for the user and for the group admin. |

## 3. Advice: shared database, schema per customer or database per customer

**Recommendation: keep one shared database, but make the separation hold in the database itself (tenant_id on every
customer table, composite foreign keys, RLS with FORCE, a non-owner app role), and keep the option of a separate
database for a large customer who asks for it.**

| | Shared tables + RLS | Schema per customer | Database per customer |
|---|---|---|---|
| Isolation | Good, if RLS is forced and the app role cannot bypass it | Better, but one wrong `search_path` on a pooled connection leaks | Best |
| Fits this code | Yes: one migration set, one connection | Django has no built-in support; every migration runs N times; global reference tables need a shared schema | Needs a router per request and N migrations |
| Restore or delete one customer | Needs a script (B2, B3) | `pg_dump -n` / `DROP SCHEMA` | `pg_dump` / `DROP DATABASE` |
| Operations for 50 users and tens of customers | Simple | Medium | Heavy |

Why: the tool expects tens of customers, not thousands; the whole code base uses one Django connection and global
reference data; and the leaks found (F1, F2, F7, S1) are application bugs that a schema or database per customer
would not have prevented for F7 and S1. The database layer is the second line of defence that is missing today (D1
to D3). Order of work: fix F1, F2, F7 and S1 first (small code changes), then D3 (roles, before the first hosted
environment), then D1, D2 and F4 together.

## 4. Not checked

- Production or any hosted environment, back-ups, network, object storage, log storage, database roles in hosting:
  none of them exists yet.
- Who of our staff has access in practice (B1): depends on hosting.
- Load or timing attacks; brute force beyond the existing django-otp throttling and login logging.
- Third-party packages (Django, django-otp, openpyxl, python-docx) were not reviewed for known vulnerabilities.
- CSV/Excel formula injection in exports (text that starts with `=`): out of scope of tenant isolation, worth a
  separate check.
- Templates were checked only through the sweep test (names of the other tenant in the response), not line by line.

## 5. How to run

```
python -m pytest tests/test_security_tenants.py tests/test_security_sessions.py -rxX
```

Expected on 13 December: 23 passed, 12 xfailed. After all fixes of 14 December: no xfail left. Each xfail is one finding above. After a fix the test passes, pytest reports
XPASS(strict) as a failure, and the `xfail` marker must be removed in the same commit.
