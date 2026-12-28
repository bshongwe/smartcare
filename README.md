# SMARTCARE

A unified healthcare navigation and coordination platform for public healthcare
facilities in Ekurhuleni, South Africa.

## Product modules

- CareNavigator — healthcare navigation and facility discovery.
- SmartReferral — referral creation, verification and status tracking.
- MediReach — facility information, approved health education and CareBot.
- ChronicFlow — authorised chronic-care follow-up workflows.
- ClinicPulse — facility-level operational snapshots and alerts.

## Architecture

- Backend: Python, FastAPI.
- Database: Layerbase-managed PostgreSQL with PostGIS and pgvector.
- Clients: React Native/Expo mobile app and React/TypeScript web experience.
- Architecture: modular monolith with explicit domain boundaries.

## Data integrity

SMARTCARE's user-facing facility directory is built from real, attributable
information from authoritative sources. Synthetic fixtures are permitted only in
isolated automated tests; they must never appear as user-facing directory content.

Facility information is imported into a review workflow. Source-listed records are
not automatically verified or published. Public discovery remains restricted to
active, published and verified facilities. Source provenance and data freshness must
be retained, and missing, stale, or disputed values must not be presented as current.

See [Authoritative Facility Data Ingestion](docs/architecture/authoritative-facility-ingestion.md)
for the source onboarding, provenance, staging, reconciliation, review and publication
design.

## Safety boundary

SMARTCARE does not diagnose, prescribe, autonomously triage, approve referrals or
determine clinical eligibility. Operational observations must display their source
and freshness. Clinical decisions remain with authorised healthcare workers.

## Status

Project foundation and Facility Registry are established. Authoritative source
onboarding and ingestion are being designed; bulk imports and publication remain
gated on source permissions, data quality checks and human verification.
