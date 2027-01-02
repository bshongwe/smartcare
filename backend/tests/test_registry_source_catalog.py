from datetime import UTC, datetime

import pytest

from backend.app.registry.source_catalog import (
    SourceRegistration,
    validate_source_registration,
)


def registration(**overrides) -> SourceRegistration:
    values = {
        "code": "ekurhuleni_clinics",
        "name": "City of Ekurhuleni clinic directory",
        "owner": "City of Ekurhuleni",
        "landing_url": "https://www.ekurhuleni.gov.za/health/",
        "access_method": "manual",
        "permission_status": "pending",
        "permission_evidence_uri": None,
        "terms_reviewed_at": None,
        "allowed_fields": frozenset({"name", "address"}),
        "prohibited_fields": frozenset({"staff_email", "staff_mobile"}),
        "attribution_text": None,
        "permitted_use": None,
        "refresh_expectation": None,
    }
    values.update(overrides)
    return SourceRegistration(**values)


def test_pending_source_can_be_registered_but_not_enabled():
    validate_source_registration(registration())

    with pytest.raises(ValueError, match="Only approved"):
        validate_source_registration(registration(is_enabled=True))


def test_approved_source_requires_evidence_and_reviewer():
    with pytest.raises(ValueError, match="requires permission evidence"):
        validate_source_registration(registration(permission_status="approved"))

    approved = registration(
        permission_status="approved",
        permission_evidence_uri="https://example.org/permission",
        terms_reviewed_at=datetime(2026, 12, 1, tzinfo=UTC),
        reviewed_by="registry-admin",
    )
    validate_source_registration(approved)


@pytest.mark.parametrize("reviewed_by", ["", " ", "   "])
def test_approved_source_requires_nonblank_reviewer(reviewed_by):
    with pytest.raises(ValueError, match="terms review and reviewer"):
        validate_source_registration(
            registration(
                permission_status="approved",
                permission_evidence_uri="https://example.org/permission",
                terms_reviewed_at=datetime(2026, 12, 1, tzinfo=UTC),
                reviewed_by=reviewed_by,
            )
        )


def test_enabled_source_requires_complete_operational_configuration():
    approved = {
        "permission_status": "approved",
        "permission_evidence_uri": "https://example.org/permission",
        "terms_reviewed_at": datetime(2026, 12, 1, tzinfo=UTC),
        "reviewed_by": "registry-admin",
        "is_enabled": True,
    }
    with pytest.raises(ValueError, match="attribution"):
        validate_source_registration(registration(**approved))

    validate_source_registration(
        registration(
            **approved,
            attribution_text="Source: City of Ekurhuleni",
            permitted_use="Public facility directory display",
            refresh_expectation="Review quarterly",
        )
    )


def test_field_allowlist_and_prohibited_fields_cannot_overlap():
    with pytest.raises(ValueError, match="conflicting fields"):
        validate_source_registration(
            registration(
                allowed_fields=frozenset({"name", "staff_email"}),
                prohibited_fields=frozenset({"staff_email"}),
            )
        )


@pytest.mark.parametrize(
    "landing_url",
    [
        "javascript:alert(1)",
        "https://user:password@example.org/source",
        "not-a-url",
        "https://example.org:bogus/source",
        "https://example.org:99999/source",
        "https:///missing-host",
        "https://example.org/source?api_key=secret",
        "https://example.org/source?api-key=secret",
        "https://example.org/source?access_token=secret",
        "https://example.org/source?X-API-Key=secret",
        "https://example.org/source?password=secret",
    ],
)
def test_source_urls_must_be_http_urls_without_embedded_credentials(landing_url):
    with pytest.raises(ValueError, match="HTTP"):
        validate_source_registration(registration(landing_url=landing_url))


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://example.org/api?token=secret",
        "https://example.org/api?client_secret=secret",
        "https://example.org:invalid/api",
    ],
)
def test_source_endpoint_rejects_credentials_and_invalid_ports(endpoint):
    with pytest.raises(ValueError, match="HTTP"):
        validate_source_registration(registration(endpoint=endpoint))


@pytest.mark.parametrize(
    "credential_secret_ref",
    ["", "https://vault.example/token", "password=plaintext"],
)
def test_credential_reference_cannot_contain_secret_values(credential_secret_ref):
    with pytest.raises(ValueError, match="secret name"):
        validate_source_registration(
            registration(credential_secret_ref=credential_secret_ref)
        )


def test_source_code_must_be_stable_lowercase_identifier():
    with pytest.raises(ValueError, match="stable lowercase"):
        validate_source_registration(registration(code="Ekurhuleni Clinics"))
