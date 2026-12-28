# Authoritative Facility Data Ingestion

**Status:** Proposed design  
**Scope:** Ekurhuleni public healthcare facility directory  
**Implementation target:** First ingestion vertical slice  
**Related issue:** https://github.com/bshongwe/smartcare/issues/10

## 1. Purpose and non-negotiable rules

SMARTCARE's directory must contain real, attributable facility information. Synthetic,
mock, demonstration, or guessed facilities must never be exposed through user-facing
directory APIs. Synthetic fixtures may be used only in isolated automated tests.

The ingestion pipeline must preserve source identity and provenance; import into
staging, never directly into the public directory; retain source revisions and detect
changes idempotently; prevent fuzzy matching from silently merging facilities;
require authorised human review before a source record is linked to a facility; keep
source-listed, SMARTCARE-verified, active, and published states distinct; accept only
explicitly allowlisted facility-level public fields; exclude patient information and
staff personal contact information; represent missing, conflicting, or stale values
as unknown or requiring review; and never infer coordinates, hours, services, contact
details, or operational status.

The existing public-directory gate remains authoritative: public search exposes only
facilities that are active, published, and verified.

## 2. Source onboarding and permissions

Every source is registered before an adapter can import from it. A source record must
include its owner, official landing page, technical endpoint, source type, access
method, permission status and evidence reference, approved field allowlist,
prohibited fields, attribution requirements, permitted display/use, refresh
expectations, source-specific freshness policy, onboarding status, last-reviewed
timestamp, and responsible reviewer.

A source must not be enabled for bulk ingestion until its reuse terms and technical
access conditions have been checked and recorded.

### Initial source candidates

| Source | Intended role | Gate before ingestion |
|---|---|---|
| City of Ekurhuleni clinic directory | City-managed facility names, addresses, type, published hours and public reception contacts | Written reuse permission and any structured-data arrangement |
| Master Health Facility List (MHFL) | National facility identifiers and facility/service metadata | NHIE partner registration, facility-only API access, issued credentials and applicable terms |
| NDoH GIS facility layer | Supplementary identifiers, geography and reconciliation | Confirm exact layer, schema, coverage, freshness, access and reuse terms |

The City source must not be bulk copied or republished before written permission is
received. MHFL API credentials must be stored outside source control. Do not request
or ingest HPRS or patient-level information. NDoH GIS is supplementary until its
metadata and reuse conditions are verified.

Only facility-level public reception telephone numbers may be considered. Exclude
facility-manager names, staff direct lines, personal mobile numbers, email addresses
and all other staff personal information, even if present in a source response.

## 3. Logical data model

The following is a logical proposal, not a ready-to-run migration. The implementation
must first inspect the current registry schema and migration conventions, then
preserve compatibility with the existing Facility Registry API.

### registry.data_sources

One row per approved source definition. Key fields:

- id — internal UUID; code — stable unique source key;
- name, owner, landing_url, endpoint;
- access_method — manual, file, REST, GIS, or standards-based API;
- permission_status — pending, approved, restricted, denied, expired;
- permission_evidence_uri and terms_reviewed_at;
- allowed_fields — explicit allowlist; prohibited_fields — explicit exclusions;
- attribution_text, refresh_policy;
- credential_secret_ref — secret-manager key/name only, never a credential value;
- is_enabled, created_by, updated_by, created_at, updated_at.

The database constraint must prevent enabling a source unless its permission status
is approved and permission evidence and a terms-review timestamp are present. The
allowlist and prohibited-field lists must not overlap.

Secrets and API credentials do not belong in this table or in Git. Store them in the
runtime's secret-management facility and refer to a secret name only.

### registry.import_batches

One row per attempted source import. Key fields:

- id, source_id;
- started_at, completed_at, initiated_by;
- status — queued, running, completed, completed_with_errors, failed;
- counts for received, new, changed, unchanged, rejected and review candidates;
- a safe error summary and adapter version.

A batch is an auditable execution boundary. Its source identifier must match the
source identifier on every version recorded against that batch. Re-running the same source data must not
create duplicate source records or duplicate facilities.

### registry.source_records

One stable row per external source record, unique by (source_id, external_record_id).
Key fields:

- id, source_id, external_record_id;
- latest_version_id — pointer to the newest observed version;
- applied_version_id — nullable pointer to the exact version last applied;
- workflow_status — operational summary only; never an approval authority;
- first_seen_at, last_seen_at;
- created_at, updated_at.

A source record is not itself a public facility. Its workflow status must not grant
permission to apply a payload. Approval is recorded against an immutable version,
not against this stable parent row.

### registry.source_record_versions

Append-only snapshots of normalized, allowlisted source fields. Key fields:

- id, source_record_id, source_id, import_batch_id;
- source_url, retrieved_at, source_updated_at;
- content_hash — 32-byte SHA-256 digest of canonical normalized allowlisted content;
- normalized_payload — sanitized JSON object containing only allowed fields;
- adapter_version, created_at.

The database must enforce that the source identifier on a version matches both its
parent source record and its import batch. Version rows are append-only; database
triggers reject UPDATE and DELETE.

Do not store an unrestricted copy of the original response. Discard prohibited fields
before persistence, logging, hashing, or error reporting. Retain immutable versions
for audit and change review.

### registry.source_record_reviews

Append-only human review decisions tied to one immutable source version. Key fields:

- id, source_record_version_id;
- decision — approved, rejected, or ignored;
- reviewed_by, reviewed_at, decision_note, created_at;
- optional unique audit_event_id.

Review decisions are append-only; database triggers reject UPDATE and DELETE.
Their audit-event reference is restrictive so an audit event cannot be deleted out
from under the decision.

A review decision applies only to the referenced version. A later version must never
inherit an earlier version's approval. If a reviewer changes a decision, append a new
review decision; do not rewrite the historical decision. Determine the effective
decision deterministically from the newest decision for that version, ordered by
created_at and then id as a tie-breaker.

### registry.facility_match_candidates

A review queue for possible matches between one exact source version and existing
facilities. Key fields:

- id, source_record_version_id, candidate_facility_id;
- match_method — authoritative_id, exact_normalized_name_address,
  or manual_candidate;
- match_evidence — concise, non-sensitive explanation;
- decision_status — pending, accepted, rejected;
- reviewed_by, reviewed_at, decision_note.

An authoritative identifier match may be proposed automatically, but it still must
pass configured validation and review policy before linkage. Name/address similarity
is only a candidate signal; it must never silently merge records.

### registry.facility_source_links

An approved link between an existing SMARTCARE facility and an external source
record. Key fields:

- id, facility_id, source_record_id, source_record_version_id;
- link_status — active or revoked; linked_by, linked_at;
- revoked_by, revoked_at;
- is_primary where a source is authoritative for a defined purpose.

The version must belong to the linked source record. Enforce at most one active link
per source record, while retaining revoked link history. Allow at most one active
primary source link per facility. Multiple source records may support one facility.
Link creation and revocation must be audited.

## 4. Import and review lifecycle

1. **Source gate:** confirm the source is enabled, permission is current, and the
   adapter's requested fields are within the allowlist.
2. **Retrieve:** fetch or receive source records using the approved access method.
3. **Sanitise:** map only allowlisted facility-level fields. Reject or discard staff
   personal information and patient information before persistence.
4. **Normalise:** trim and standardise safe comparison values without overwriting
   the original source representation in the version snapshot.
5. **Fingerprint:** canonicalise normalized payload and calculate a content hash.
6. **Upsert source record:** identify it by (source_id, external_record_id).
7. **Version:** create a new immutable version only when the content hash changes.
   When a new version is created, set the parent workflow summary to
   `review_required`; do not copy or carry forward any prior decision.
8. **Classify:** report new, changed, unchanged, invalid, and potential duplicate
   records. Do not create or update a public facility at this stage.
9. **Match:** propose matches using authoritative identifiers first. Name/address
   matching may create review candidates only.
10. **Review:** an authorised registry administrator records an append-only decision
    against the exact source version being reviewed, including reviewer and time.
    Match decisions remain separately scoped to their match candidate.
11. **Apply:** in one transaction, require that the requested version is still the
    source record's `latest_version_id` and that its latest version-specific review
    decision is `approved`. Lock or otherwise protect the source record/version
    during this check and application. Apply only that version through the existing
    domain service, preserve the facility's internal UUID, attach source linkage,
    and record the exact `applied_version_id`. A newer version arriving before
    application makes the older version ineligible for application.
12. **Verify and publish:** follow the existing independent verification and
    publication workflow. Import approval alone does not publish a facility.

Every stage must be safe to retry. A failed batch must be inspectable and resumable
without duplicating records or losing prior versions.

## 5. Field provenance and conflict handling

The source version is evidence of what a source reported at a particular time; it is
not proof that the value is currently true.

Approval is version-specific. The stable source-record row's `workflow_status` is
only a queue/display summary and must never be used as the authorization check for
applying data. The apply operation must verify, transactionally, that the exact
version is still the latest observed version and has an effective `approved` review
decision. The exact version applied must be retained for audit and replay analysis.

For each imported value, retain enough provenance to answer which source supplied it,
which source record and version supplied it, when SMARTCARE retrieved it, when the
source says it was updated (if supplied), whether it was reviewed and by whom, and
whether it is stale, disputed, or superseded.

The initial persistence migration stores source-version provenance and the exact
version used for a facility link. It does not yet apply source values to facility
columns. Before implementing value application, add a field-level provenance design
so each changed facility field can be traced to its applied source version without
losing prior assertions.

Do not overwrite a verified facility value simply because a later source import
differs. Create a review item and preserve both assertions. Where sources disagree,
the field remains unresolved until an authorised reviewer applies the documented
source-priority and verification policy.

The platform must not imply that published opening hours, services, or telephone
numbers are live-confirmed. Display source attribution and a clear last-verified or
last-updated date where appropriate.

## 6. Freshness policy

Freshness is field- and source-specific; do not apply one arbitrary TTL to all data.

Before a source is activated, document expected update cadence and a maximum age for
each time-sensitive field. A scheduled or manual freshness check must mark data stale
when that policy is exceeded. Stale values must not be presented as current.

If the source provides no reliable update timestamp, record source_updated_at as
unknown; do not substitute the retrieval timestamp. Retrieval time is not evidence
that the source data itself was updated.

## 7. Security, privacy and audit

- Use least-privilege credentials and keep API keys out of Git, logs and database
  source definitions.
- Restrict import and review operations to authorised registry roles.
- Enforce Ekurhuleni regional scope for regional administrators.
- Never ingest patient identifiers, patient records, HPRS data or staff personal
  contact details.
- Validate and size-limit external payloads; protect adapters against malformed data
  and unexpected schema changes.
- Audit source registration, permission changes, imports, review decisions, links,
  facility updates, verification and publication.
- Do not log unrestricted source payloads or secrets.
- Keep source data and public facility data within the existing modular-monolith
  boundary; adapters call application services rather than writing directly to
  public tables.

## 8. API and application boundary

The first slice should be admin-only and internal to the existing FastAPI backend.
Suggested endpoints, subject to existing routing conventions:

- GET /api/v1/admin/registry/sources
- POST /api/v1/admin/registry/sources
- GET /api/v1/admin/registry/import-batches
- POST /api/v1/admin/registry/sources/{source_id}/imports
- GET /api/v1/admin/registry/import-batches/{batch_id}
- GET /api/v1/admin/registry/source-records
- GET /api/v1/admin/registry/source-records/{record_id}
- POST /api/v1/admin/registry/source-records/{record_id}/review
- POST /api/v1/admin/registry/source-records/{record_id}/matches/{match_id}/decision

These are proposed contracts, not permission to expose unreviewed data. Use the
existing authentication, role checks, pagination, audit and error response patterns.
Do not add public ingestion endpoints.

## 9. First implementation slice

Implement in small PRs:

1. Inspect and document current registry schema, role checks, audit service, migration
   conventions and API patterns.
2. Add source registry, import batch, source record, immutable version, version review,
   match candidate and facility-source link persistence.
3. Add an adapter contract and deterministic importer with field allowlisting,
   canonical hashing and idempotent upserts.
4. Add review and match-candidate workflow; enforce human approval and audit events.
5. Add unit and database integration tests for idempotency, versioning, allowlisting,
   forbidden fields, duplicate candidates, role scope and publication gates.
6. Add the City directory adapter only after written permission and field mapping
   have been confirmed.
7. Evaluate MHFL and NDoH GIS adapters independently after onboarding and terms review.

Do not combine this work with unrelated module implementation or broad refactoring.

## 10. Acceptance criteria

- An unapproved or disabled source cannot be imported.
- Import attempts are traceable to a source and batch.
- Only allowlisted fields can enter persisted source snapshots.
- Staff personal data and patient data are excluded, including from logs and errors.
- Repeated imports are idempotent.
- Changed source content creates a new immutable version and sets the parent
  workflow summary to `review_required`.
- Every version requires its own explicit review decision; approvals never transfer
  between versions.
- A version cannot be applied unless it is still the latest version and its latest
  version-specific review decision is approved.
- The exact applied version is recorded, and application is atomic with its approval
  check.
- Duplicate candidates are visible and never silently merged.
- Review and linkage actions are role-scoped and audited.
- Import approval cannot bypass facility verification or publication checks.
- Public facility search remains restricted to active, published and verified records.
- Stale or unknown data is not represented as current.
- No synthetic facilities or demo seed content are added to production data paths.

## 11. Open decisions before migration

- Confirm exact current facility and audit schema names and constraints.
- Confirm how current facility verification is represented and whether verification
  must be field-specific in a later phase.
- Confirm the existing migration naming and execution conventions.
- Confirm the permitted City field mapping after written approval.
- Confirm MHFL onboarding, API profile, credentials and reuse conditions.
- Inspect the exact NDoH GIS service metadata, fields, coverage and terms.
- Agree source-specific freshness thresholds with the relevant data owners.

Until these decisions are resolved, this document is the design baseline; it does not
authorise data ingestion or a database migration.
