import pytest

from backend.app.identity.security import (
    generate_token,
    hash_password,
    hash_token,
    needs_rehash,
    verify_password,
)


def test_password_hash_is_argon2id_and_verifies() -> None:
    password = "Correct Horse Battery Staple 2026"
    password_hash = hash_password(password)

    assert password_hash.startswith("$argon2id$")
    assert password_hash != password
    assert verify_password(password, password_hash)
    assert not verify_password("incorrect password", password_hash)


@pytest.mark.parametrize("password", ["short", "x" * 129])
def test_password_length_is_enforced(password: str) -> None:
    with pytest.raises(ValueError):
        hash_password(password)


def test_password_hash_does_not_need_rehash_immediately() -> None:
    password_hash = hash_password("Correct Horse Battery Staple 2026")

    assert not needs_rehash(password_hash)


def test_generated_tokens_are_random_and_only_hashes_are_persisted() -> None:
    first_token = generate_token()
    second_token = generate_token()

    assert first_token != second_token
    assert len(hash_token(first_token)) == 32
    assert hash_token(first_token) != hash_token(second_token)
