import logging
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import Chat, Message, Update, User
from telegram_bot.__main__ import ProviderLogFilter, launch_keyboard, launch_router

from tests.signing import BOT_TOKEN


def test_launch_keyboard_contains_only_configured_https_app_link() -> None:
    markup = launch_keyboard("https://miniapp.example/")
    button = markup.inline_keyboard[0][0]
    assert button.text == "Open 3DPS"
    assert button.web_app is not None
    assert button.web_app.url == "https://miniapp.example/app"
    assert button.callback_data is None
    assert BOT_TOKEN not in markup.model_dump_json()


@pytest.mark.parametrize(
    "origin",
    [
        "http://miniapp.example",
        "javascript:alert(1)",
        "https://username:password@miniapp.example",
        "https://miniapp.example/private-path",
        "https://miniapp.example?token=secret",
        "https://miniapp.example#fragment",
    ],
)
def test_launch_rejects_unsafe_or_credential_bearing_origins(origin: str) -> None:
    with pytest.raises(ValueError):
        launch_keyboard(origin)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "chat_type,registration,expected_replies",
    [("private", "public", 1), ("group", "public", 0), ("private", "9001", 0),
     ("private", "9001,1001", 1)],
)
async def test_start_launch_button_is_private_chat_only(
    chat_type: str, registration: str, expected_replies: int
) -> None:
    from tests.conftest import make_settings

    settings = make_settings(
        "postgresql+asyncpg://localhost/3dps_test_menu",
        app_env="staging", simulation_testers=registration,
    )
    session = AsyncMock()
    bot = Bot(BOT_TOKEN, session=session)
    dispatcher = Dispatcher()
    dispatcher.include_router(launch_router("https://miniapp.example", settings))
    update = Update(
        update_id=1,
        message=Message(
            message_id=1,
            date=datetime.now(UTC),
            chat=Chat(id=1001, type=chat_type),
            from_user=User(id=1001, first_name="Synthetic", is_bot=False),
            text="/start",
        ),
    )
    await dispatcher.feed_update(bot, update)
    assert session.await_count == expected_replies
    if expected_replies:
        method = session.call_args.args[1]
        assert method.chat_id == 1001
        assert method.reply_markup.inline_keyboard[0][0].web_app.url == "https://miniapp.example/app"


def test_provider_error_log_filter_drops_urls_arguments_and_tracebacks() -> None:
    marker = "DO_NOT_LOG_PROVIDER_SECRET"
    record = logging.LogRecord("aiohttp.client", logging.ERROR, "synthetic", 1, marker, (marker,), None)
    record.exc_text = marker
    assert ProviderLogFilter().filter(record)
    assert marker not in record.getMessage()
    assert record.getMessage() == "telegram_provider_error"
    assert record.args == () and record.exc_info is None and record.exc_text is None


def test_application_event_logs_keep_sanitized_event_codes() -> None:
    record = logging.LogRecord("3dps.telegram", logging.ERROR, "synthetic", 1, "telegram_launch_failed", (), None)
    assert ProviderLogFilter().filter(record)
    assert record.getMessage() == "telegram_launch_failed"


@pytest.mark.asyncio
@pytest.mark.parametrize("confirmed", [True, False])
async def test_funnel_menu_requires_exact_telegram_readback(
    confirmed: bool, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from aiogram.types import MenuButtonWebApp, WebAppInfo
    from telegram_bot import __main__ as launcher

    origin = "https://printer.example.ts.net"
    monkeypatch.setenv("BOT_TOKEN", BOT_TOKEN)
    monkeypatch.setenv("PUBLIC_BASE_URL", origin)
    monkeypatch.setenv("SESSION_SECRET", "a" * 64)
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://localhost/3dps_test_menu")
    monkeypatch.setenv("OWNER_TELEGRAM_IDS", "123")
    monkeypatch.setenv("SIMULATION_TESTERS", "123")
    monkeypatch.setenv("APP_ENV", "staging")
    bot = AsyncMock()
    bot.__aenter__.return_value = bot
    bot.get_webhook_info.return_value.url = ""
    url = origin + "/app" if confirmed else "https://old.example.ts.net/app"
    bot.get_chat_menu_button.return_value = MenuButtonWebApp(
        text="Open 3DPS", web_app=WebAppInfo(url=url)
    )
    monkeypatch.setattr(launcher, "Bot", lambda **kwargs: bot)

    def stop_before_polling(*args: object) -> None:
        raise RuntimeError("ready to poll")

    monkeypatch.setattr(launcher, "build_database", stop_before_polling)
    with pytest.raises(RuntimeError, match="ready to poll" if confirmed else "did not confirm"):
        await launcher.run()
    menu = bot.set_chat_menu_button.await_args.kwargs["menu_button"]
    assert menu.web_app.url == origin + "/app"
    assert ("simulation_menu_verified" in capsys.readouterr().out) == confirmed
