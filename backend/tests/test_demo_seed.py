import pytest

from backend.app.core.config import Settings
from scripts import seed_demo_data


def test_demo_seed_is_disabled_in_production(monkeypatch):
    monkeypatch.setattr(
        seed_demo_data,
        "get_settings",
        lambda: Settings(
            app_env="production",
            database_url="postgresql://unused",
        ),
    )

    def unexpected_connection():
        pytest.fail("Production guard must run before opening a connection.")

    monkeypatch.setattr(seed_demo_data, "open_connection", unexpected_connection)

    with pytest.raises(RuntimeError, match="disabled in production"):
        seed_demo_data.seed_demo_data()


def test_demo_seed_uses_only_fictional_unlocated_facilities():
    assert len(seed_demo_data.FACILITIES) == 10
    assert len(seed_demo_data.SERVICES) == 8

    for identifier, name, _, address, _ in seed_demo_data.FACILITIES:
        assert identifier.startswith("SMARTCARE-DEMO-FAC-")
        assert name.startswith("SMARTCARE Demo ")
        assert "not a real address" in address
