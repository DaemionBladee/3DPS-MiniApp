import pytest
from pydantic import ValidationError

from tests.conftest import make_settings
from tests.signing import BOT_TOKEN, SESSION_SECRET

TEST_DSN = "postgresql+asyncpg://test:test@127.0.0.1:5432/3dps_test_settings"


def test_defaults_keep_real_operations_and_mock_auth_disabled() -> None:
    settings = make_settings(TEST_DSN)
    assert settings.simulation_mode
    assert settings.cookie_name.startswith("__Host-")
    assert not settings.development_auth_enabled
    assert settings.session_ttl_seconds == 3600
    assert settings.auth_max_age_seconds == 300
    assert settings.auth_future_skew_seconds == 30


@pytest.mark.parametrize(
    "override",
    [
        {"development_auth_enabled": True},
        {"binding_quotes_enabled": True},
        {"auto_quote_enabled": True},
        {"payment_policy_approved": True},
        {"live_payments_enabled": True},
        {"real_printing_enabled": True},
        {"simulation_mode": False},
    ],
)
def test_production_cannot_enable_mock_auth_or_live_operations(override: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        make_settings(TEST_DSN, app_env="production", **override)


@pytest.mark.parametrize(
    "override",
    [
        {"database_url": "sqlite+aiosqlite:///:memory:"},
        {"public_base_url": "http://public.example", "app_env": "production"},
        {"public_base_url": "https://example.test/app"},
        {"public_base_url": "https://username:password@example.test"},
        {"session_secret": "short"},
        {"bot_token": ""},
        {"owner_telegram_ids": "-1"},
        {"owner_telegram_ids": "not-a-number"},
        {"session_ttl_seconds": 0},
        {"auth_max_age_seconds": 999999},
    ],
)
def test_unsafe_configuration_fails_closed(override: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        make_settings(TEST_DSN, **override)


def test_validation_error_does_not_print_configured_credentials() -> None:
    with pytest.raises(ValidationError) as failure:
        make_settings(TEST_DSN, app_env="production", development_auth_enabled=True)
    assert BOT_TOKEN not in str(failure.value)
    assert SESSION_SECRET not in str(failure.value)


def test_owner_allowlist_is_explicit_and_empty_means_no_owner() -> None:
    assert make_settings(TEST_DSN, owner_telegram_ids="").owner_ids == frozenset()
    assert make_settings(TEST_DSN, owner_telegram_ids="12, 34").owner_ids == frozenset({12, 34})


@pytest.mark.parametrize("ids", ["", "abc", "0", "1,0", "12,", "12,12.1", "12,9223372036854775808", "13"])
def test_invalid_or_ownerless_test_invitation_list(ids):
    with pytest.raises(ValidationError):
        make_settings(TEST_DSN, owner_telegram_ids="12", simulation_testers=ids)


def test_explicit_test_invitation_list():
    settings = make_settings(TEST_DSN, owner_telegram_ids="12", simulation_testers="12,345")
    assert settings.permits_tester(12) and settings.permits_tester(345)
    assert not settings.permits_tester(34)
    assert make_settings(TEST_DSN).permits_tester(34)


async def test_invitation_checked_before_database_access():
    from app.core.errors import AuthError
    from app.core.telegram import verify_init_data
    from app.services.auth import establish_session
    from tests.signing import OWNER_ID, signed_data

    settings = make_settings(TEST_DSN, simulation_testers=str(OWNER_ID))
    verified = verify_init_data(signed_data(), BOT_TOKEN, max_age_seconds=300, future_skew_seconds=30)
    with pytest.raises(AuthError) as denied:
        await establish_session(None, settings, verified, None)
    assert denied.value.code == "tester_required"


def test_public_simulation_requires_one_owner_and_staging():
    settings = make_settings(TEST_DSN, app_env="staging", simulation_testers="public")
    assert settings.permits_tester(1234)
    assert not settings.permits_tester(0)
    for env, owners in [("production", "12"), ("staging", ""), ("staging", "12,345")]:
        with pytest.raises(ValidationError):
            make_settings(TEST_DSN, app_env=env, owner_telegram_ids=owners, simulation_testers="public")
