# Data model (step 02)

Plain-language overview. Every table with customer data is linked to a tenant, directly or through its group.

```
Tenant ─┬─ ReportingGroup ─┬─ Entity ──────────── EntitySubmission (per period: in progress / submitted)
        │                  │    └─ (parent_entity, not used yet)     EntityNote (placeholder data)
        │                  ├─ ReportingPeriod                        Attachment (evidence file + hash)
        │                  └─ RoleAssignment ── User
        └─ User ── TOTP device, recovery codes

FactorLibraryVersion ── EmissionFactor        (reference data, shared, read-only after release)
AuditLogEntry                                 (append-only, hash chain)
```

| Table | What it is | Key fields |
| --- | --- | --- |
| Tenant | A customer of the tool | name, active |
| ReportingGroup | The group that reports | tenant, name, country, reporting currency, consolidation approach (default financial control) |
| Entity | A company in the group | group, name, country, local currency, legal identifier, active, ownership share (default 100%), parent entity (empty) |
| ReportingPeriod | The reporting year for the whole group | group, name, start, end, status (draft / open / closed), ESRS version |
| User | A person who logs in | tenant, email, name, password hash (Argon2), must change password, active |
| RoleAssignment | User + role + scope | user, role, group, entity (only for entity roles), valid from, valid until (required for auditor) |
| TOTP device / static device | Authenticator app and recovery codes | from django-otp |
| EntitySubmission | Submit status per entity per period | entity, period, status, submitted by/at, reopened by/at, reopen reason |
| EntityNote | Placeholder for entity data in step 02 | entity, period, text |
| Attachment | Evidence file | tenant, entity, period, linked object, file name, storage key, SHA-256, size, uploaded by/at |
| FactorLibraryVersion | A versioned set of emission factors | name, source, version, published on, file hash, status (draft / released) |
| EmissionFactor | One factor | library version, code, name, location, year, unit, value (exact decimal), price basis, GWP set |
| AuditLogEntry | One logged action | time, tenant, actor, action, object, old value, new value, reason, previous hash, hash |

## Double materiality (step 03)

| Table | What it is | Key fields |
| --- | --- | --- |
| TopicCatalogue | ESRS 1 Appendix A for one ESRS version (reference data, read-only after release) | name, ESRS version, source, file hash, status |
| Topic / SubTopic | The topics (E1 to G1) and their 37 sub-topics | code, official name, note, order |
| MaterialityAssessment | The group's DMA for one period | group, period, catalogue, impact threshold, financial threshold, status (draft / approved), approved by/at, approval record, reopened by/at, reason |
| SubTopicAssessment | Scores for one sub-topic or entity-specific topic | impact score (1-5), financial score (1-5), justification; "material" is calculated |
| EntitySpecificTopic | A topic not in the ESRS list | name, description |
| IRO | An impact, risk or opportunity that supports a score | description, type, actual/potential and positive/negative (impacts only), value chain location, time horizon |

Group-level evidence (for example workshop minutes) uses `Attachment` with an empty entity.

## Roles

| Role | Scope | Can |
| --- | --- | --- |
| Group admin | Group | Fill in, approve and reopen the DMA; manage entities, users, roles and periods; read all entities; reopen a submitted entity (with reason); view the audit log |
| Group reviewer | Group | Read all entities and the DMA; change nothing |
| External auditor | Group, until end date | Read all entities, the DMA and the audit log; change nothing |
| Entity manager | One entity | Read and change data of that entity; submit it |
| Entity user | One entity | Read and change data of that entity |

Data can only change while the period is open and the entity is not submitted. All rules are in one place: `src/access/policy.py`.
