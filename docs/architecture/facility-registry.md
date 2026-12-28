# SMARTCARE Facility Registry

## Scope

The registry is the canonical source for facility profiles and the services
recorded against each facility. MVP records must be synthetic or approved
public information. Do not enter identifiable patient or clinical records.

## Publication and visibility

- A newly created facility is unverified and unpublished.
- Public directory endpoints return only active, published, verified facilities.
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

## API surface

### Public

- `GET /api/v1/facilities?search=`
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
- Public directory listing is currently capped at 100 facilities and the active
  service catalogue at 200 services. Add pagination before scaling beyond the
  pilot dataset.
- The current service verification timestamp records the time an authorised
  facility manager or registry administrator attested to the status. It is not
  an external source freshness guarantee.
