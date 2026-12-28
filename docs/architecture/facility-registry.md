# SMARTCARE Facility Registry

## Scope

The registry is the canonical source for facility profiles and the services
recorded against each facility. MVP records must be synthetic or approved
public information. Do not enter identifiable patient or clinical records.

## Publication and visibility

- A newly created facility is unverified and unpublished.
- Public directory endpoints return only active, published, verified facilities
  whose `data_origin` is `official`.
- New facility records start with `data_origin=unclassified` and remain hidden
  from public queries until an administrator explicitly classifies and verifies
  them as official.
- Synthetic records are never eligible for verification or publication. This
  restriction is enforced by API validation and a database check constraint.
- Once classified as official or synthetic, a record's provenance is immutable.
  An unclassified record can be classified once by a registry administrator.
- A registry administrator must explicitly verify and publish a facility.
- Deactivating a facility automatically removes it from the public directory.
- Reactivating a facility does not automatically republish it.
- Public facility details include service availability status and its verification
  timestamp. A status is not a live guarantee; clients must display the timestamp
  and must not imply real-time availability.

## Access rules

| Role | Registry permissions |
| --- | --- |
| Public / patient | Read published facilities and active service catalogue |
| Facility manager | Update facilities and service associations only when assigned |
| Regional administrator | Manage the Ekurhuleni pilot registry |
| Platform administrator | Manage registry records; no automatic clinical-record access |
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
- `GET /api/v1/demo/facilities` — synthetic records only, with a mandatory
  demonstration warning.
- `GET /api/v1/demo/facilities/search` — synthetic search only, with a
  mandatory demonstration warning.
- `GET /api/v1/demo/facilities/{facility_id}` — synthetic detail only, with a
  mandatory demonstration warning.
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

## Synthetic demo data policy

The demo seed contains ten fictional facility profiles and eight service
categories. It uses no real facility names, phone numbers, street addresses,
or coordinates. Address fields explicitly state that each location is
synthetic and not a real address.

Run the idempotent seed after migrations:

```bash
python -m scripts.seed_demo_data
```

The script is disabled when `APP_ENV=production`. It creates records with
`data_origin='synthetic'`, `verification_status='unverified'`, and
`is_published=false`. All facility-service associations are also
`unverified`. It does not create coordinates or phone numbers.

The seed uses stable external identifiers. Re-running it updates only records
already classified as synthetic and refreshes their demo service associations.
If an identifier belongs to a non-synthetic record, the script aborts rather
than overwriting that record.

Synthetic facilities are available only through the separate `/api/v1/demo`
routes. Each response carries a persistent warning:
“SYNTHETIC DEMONSTRATION DATA — NOT REAL HEALTHCARE FACILITIES. Do not use for
care decisions or real-world navigation.”

The normal public directory, facility search, and public facility-detail routes
exclude synthetic and unclassified records at the database-query layer.
