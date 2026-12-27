# SMARTCARE

A unified healthcare navigation and coordination platform for an initial demonstration using synthetic data across public healthcare facilities in Ekurhuleni, South Africa.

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

## Safety boundary

The initial demonstration uses synthetic data only. SMARTCARE does not diagnose, prescribe, autonomously triage, approve referrals or determine clinical eligibility. Operational observations must display their source and freshness.

## Status

Project foundation is being established. See `docs/` for architecture and implementation decisions as they are added.
