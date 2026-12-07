import pytest

from app.config import ConfigError, load_settings


def test_demo_mode_loads():
    assert load_settings({"DATA_MODE": "demo"}).data_mode == "demo"


@pytest.mark.parametrize("env", [{}, {"DATA_MODE": ""}, {"DATA_MODE": "Demo"}, {"DATA_MODE": "live"}])
def test_missing_or_invalid_mode_fails(env):
    with pytest.raises(ConfigError, match="DATA_MODE must be set"):
        load_settings(env)


def test_real_mode_without_provider_fails():
    with pytest.raises(ConfigError, match="SATELLITE_PROVIDER"):
        load_settings({"DATA_MODE": "real"})


def test_real_mode_with_unapproved_provider_fails():
    with pytest.raises(ConfigError, match="approved satellite provider"):
        load_settings({"DATA_MODE": "real", "SATELLITE_PROVIDER": "some-provider"})


def test_real_mode_accepts_google_earth_engine_snapshot_provider():
    settings = load_settings({"DATA_MODE": "real", "SATELLITE_PROVIDER": "google_earth_engine"})
    assert settings.satellite_provider == "google_earth_engine"


def test_error_message_never_echoes_values():
    with pytest.raises(ConfigError) as exc:
        load_settings({"DATA_MODE": "real", "SATELLITE_PROVIDER": "secret-ish-value"})
    assert "secret-ish-value" not in str(exc.value)
