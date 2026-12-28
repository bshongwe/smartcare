# SMARTCARE Facility Registry

## Scope

The registry is SMARTCARE's canonical store for facility profiles and the services
recorded against each facility. User-facing directory content must be based on real,
attributable information from approved sources. Synthetic records are permitted only
as isolated automated test fixtures; they must never be exposed as user-facing
directory content.

Do not enter identifiable patient or clinical records into the facility registry.

## Data provenance and source onboarding

Facility source ingestion is governed by
[Authoritative Facility Data Ingestion](authoritative-facility-ingestion.md).

- Register and review a source's permissions and terms before enabling ingestion.
- Import source records into staging; do not write directly to public facility data.
- Retain source identifiers, source URLs, retrieval timestamps and source versions.
- Exclude patient data and staff personal contact information.
- Do not invent missing facility details or silently merge possible duplicates.
- Require authorised human review before linking source records to facilities.
- Source-record approval does not itself verify or publish a facility.
- Preserve existing SMARTCARE facility UUIDs when linking external records.

## Publication and visibility

- A newly created facility is unverified and unpublished.
- Public directory endpoints return only active, published, verified facilities.
- A registry administrator must explicitly verify and publish a facility.
- Deactivating a facility automatically removes it from the public directory.
- Reactivating a facility does not automatically republish it.
- Public facility details include service availability status and its verification
  timestamp. A status is not a live guarantee; clients must display the timestamp
  and must not imply real-time availability.
- Missing, stale or disputed values must not be presented as current.

## Access rules

| Role | Registry permissions |
| --- | --- |
| Public / patient | Read published facilities and active service catalogue |
| Facility manager | Update facilities and service associations only when assigned |
| Regional administrator | Manage the Ekurhuleni pilot registry |
| Platform administrator | Manage registry records; this does not grant clinical-record access |
| Nurse, clinician, clinic clerk | No registry write permission by role alone |

Facility manager assignments are stored in
`registry.facility_user_access`. The selected user must already be active and
hold the `facility_manager` role. Role provisioning is an operator-controlled
identity administration task in this milestone.

The regional administrator permission is intentionally limited to the single
Ekurhuleni pilot registry. Before SMARTCARE expands to multiple regions, add
explicit region membership and enforce it in every regional administrator query
and mutation.

## Public discovery API

`GET /api/v1/facilities/search` supports:
- `search`: partial facility-name or address match.
- `facility_type`: exact facility-type filter.
- `area`: partial address match.
- `service_code`: only facilities associated with an active catalogue service.
- `latitude` and `longitude`: supplied together to enable nearby search.
- `radius_m`: radius in metres, 100–50,000; defaults to 5,000 metres.
- `limit` and `offset`: bounded pagination (1–100 results per page).

The response contains `items`, `total`, `limit`, and `offset`. When nearby
search is requested, items include `distance_meters` and are ordered by distance.
Search uses PostGIS geography distance calculations and excludes facilities
without coordinates from radius-based results.

The existing `GET /api/v1/facilities` list endpoint remains available for
backward compatibility. Both public endpoints enforce the same active,
published, verified visibility rules. Search results do not treat service
availability as a live guarantee; clients must show its verification timestamp.

## API surface

### Public

- `GET /api/v1/facilities?search=`
- `GET /api/v1/facilities/search`
- `GET /api/v1/facilities/{facility_id}`
- `GET /api/v1/services`

### Registry administration

- `GET /api/v1/admin/facilities`
- `POST /api/v1/facilities`
- `PUT /api/v1/facilities/{facility_id}`
- `PATCH /api/v1/facilities/{facility_id}/verification`
- `PATCH /api/v1/facilities/{facility_id}/status`
- `POST /api/v1/services`
- `POST /api/v1/facilities/{facility_id}/managers`

### Facility-scoped management

- `PUT /api/v1/facilities/{facility_id}/services/{service_id}`
- `DELETE /api/v1/facilities/{facility_id}/services/{service_id}`

All successful administrative mutations write an `audit.events` record in the
same database transaction as the change.

## Operational notes

- Facility coordinates are stored as PostGIS geography points; API coordinates
  are latitude and longitude.
- The public service catalogue is currently capped at 200 services.
- The current service verification timestamp records the time an authorised
  facility manager or registry administrator attested to the status. It is not
  an external source freshness guarantee.
- The current facility-level `source_name` and `source_verified_at` fields are
  legacy summary metadata, not a complete multi-source provenance model. The
  ingestion design introduces separate source records, versions and facility links.

## Test data

Synthetic records may be created only inside isolated automated tests, using
clearly labelled fixtures and deterministic cleanup. They must not be loaded into
shared development, staging, pilot or production directory datasets. Integration
tests must target a dedicated non-production database and remove their fixtures
when complete.

Do not seed synthetic facilities, expose demo directory endpoints, or mark
synthetic records verified or published.
