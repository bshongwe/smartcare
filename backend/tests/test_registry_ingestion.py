from datetime import UTC, datetime

import pytest

from backend.app.registry.ingestion import (
    SourcePolicy,
    SourceRecord,
    prepare_source_record,
    validate_source_policy,
)


def policy(**overrides) -> SourcePolicy:
    values = {
        "is_enabled": True,
        "permission_status": "approved",
        "permission_evidence_uri": "https://example.invalid/permission",
        "terms_reviewed_at": datetime(2026, 12, 1, tzinfo=UTC),
        "allowed_fields": frozenset({"name", "address"}),
        "prohibited_fields": frozenset({"staff_mobile", "staff_email"}),
    }
    values.update(overrides)
    return SourcePolicy(**values)


def test_source_policy_requires_explicit_permission_and_allowlist():
    with pytest.raises(ValueError, match="disabled"):
        validate_source_policy(policy(is_enabled=False))

    with pytest.raises(ValueError, match="not approved"):
        validate_source_policy(policy(permission_status="pending"))

    with pytest.raises(ValueError, match="allowlist is empty"):
        validate_source_policy(policy(allowed_fields=frozenset()))


def test_source_policy_rejects_overlapping_field_lists():
    with pytest.raises(ValueError, match="conflicting fields"):
        validate_source_policy(
            policy(
                allowed_fields=frozenset({"name", "staff_mobile"}),
                prohibited_fields=frozenset({"staff_mobile"}),
            )
        )


def test_preparation_discards_unapproved_and_personal_fields():
    approved_only = prepare_source_record(
        SourceRecord(
            "facility-123",
            {"name": "  Ekurhuleni Clinic  ", "address": "  Main Road  "},
        ),
        policy=policy(),
    )
    prepared = prepare_source_record(
        SourceRecord(
            external_record_id="  facility-123  ",
            fields={
                "name": "  Ekurhuleni Clinic  ",
                "address": "  Main Road  ",
                "staff_mobile": "private-number",
                "staff_email": "person@example.invalid",
                "unreviewed_field": "must-not-persist",
            },
        ),
        policy=policy(),
    )

    assert prepared.external_record_id == "facility-123"
    assert dict(prepared.source_payload) == {
        "address": "  Main Road  ",
        "name": "  Ekurhuleni Clinic  ",
    }
    assert dict(prepared.normalized_payload) == {
        "address": "Main Road",
        "name": "Ekurhuleni Clinic",
    }
    assert prepared.content_hash == approved_only.content_hash


def test_hash_is_stable_for_equivalent_field_order_and_whitespace():
    first = prepare_source_record(
        SourceRecord("facility-123", {"name": "Clinic", "address": "Main Road"}),
        policy=policy(),
    )
    second = prepare_source_record(
        SourceRecord(
            "facility-123",
            {"address": "  Main Road  ", "name": "  Clinic  "},
        ),
        policy=policy(),
    )

    assert first.content_hash == second.content_hash
    assert first.source_payload["name"] == "Clinic"
    assert second.source_payload["name"] == "  Clinic  "
    assert first.normalized_payload["name"] == "Clinic"
    assert second.normalized_payload["name"] == "Clinic"


def test_hash_changes_when_allowlisted_content_changes():
    first = prepare_source_record(
        SourceRecord("facility-123", {"name": "Clinic"}),
        policy=policy(),
    )
    second = prepare_source_record(
        SourceRecord("facility-123", {"name": "Updated Clinic"}),
        policy=policy(),
    )

    assert first.content_hash != second.content_hash


@pytest.mark.parametrize(
    "value",
    [
        {"staff_mobile": "private-number"},
        ["nested", "value"],
        ("nested", "value"),
        object(),
        float("nan"),
        float("inf"),
    ],
)
def test_non_scalar_or_non_finite_values_are_rejected(value):
    with pytest.raises(ValueError, match="unsupported non-scalar"):
        prepare_source_record(
            SourceRecord("facility-123", {"address": value}),
            policy=policy(),
        )


def test_non_mapping_fields_raise_type_error():
    with pytest.raises(TypeError, match="must be a mapping"):
        prepare_source_record(
            SourceRecord("facility-123", None),  # type: ignore[arg-type]
            policy=policy(),
        )


def test_prepared_payload_is_detached_and_immutable():
    source_fields = {"name": "Clinic"}
    prepared = prepare_source_record(
        SourceRecord("facility-123", source_fields),
        policy=policy(),
    )
    original_hash = prepared.content_hash

    source_fields["name"] = "Changed after preparation"

    assert prepared.source_payload["name"] == "Clinic"
    assert prepared.normalized_payload["name"] == "Clinic"
    assert prepared.content_hash == original_hash
    with pytest.raises(TypeError):
        prepared.source_payload["name"] = "Mutated"  # type: ignore[index]
    with pytest.raises(TypeError):
        prepared.normalized_payload["name"] = "Mutated"  # type: ignore[index]


def test_missing_external_identifier_is_rejected():
    with pytest.raises(ValueError, match="identifier is missing"):
        prepare_source_record(
            SourceRecord("  ", {"name": "Clinic"}),
            policy=policy(),
        )
