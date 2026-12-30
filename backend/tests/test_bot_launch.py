import logging
from datetime import UTC, datetime
from unittest.mock import AsyncMock

import pytest
from aiogram import Bot, Dispatcher
from aiogram.types import Chat, Message, Update, User

from telegram_bot.__main__ import ProviderLogFilter, launch_router, launch_target
from tests.signing import BOT_TOKEN


def test_launch_target_contains_only_configured_https_app_link() -> None:
    button = launch_target("https://miniapp.example/")
    assert button.text == "Open 3DPS"
    assert button.web_app is not None
    assert button.web_app.url == "https://miniapp.example/app"
    assert BOT_TOKEN not in button.model_dump_json()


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
        launch_target(origin)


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
    target = launch_target("https://miniapp.example")
    dispatcher.include_router(launch_router(target, settings))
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
        [[button]] = method.reply_markup.inline_keyboard
        assert button.callback_data is None
        assert button.text == target.text
        assert button.web_app.url == target.web_app.url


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
    from aiogram.types import MenuButtonDefault, MenuButtonWebApp, WebAppInfo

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
    bot.get_my_commands.return_value = []
    bot.get_chat_menu_button.side_effect = [
        MenuButtonDefault(),
        MenuButtonWebApp(text="Open 3DPS", web_app=WebAppInfo(url=url)),
    ]
    monkeypatch.setattr(launcher, "Bot", lambda **kwargs: bot)

    def stop_before_polling(*args: object) -> None:
        raise RuntimeError("ready to poll")

    monkeypatch.setattr(launcher, "build_database", stop_before_polling)
    with pytest.raises(RuntimeError, match="ready to poll" if confirmed else "did not confirm"):
        await launcher.run()
    menu = bot.set_chat_menu_button.await_args.kwargs["menu_button"]
    assert menu.web_app.url == origin + "/app"
    assert ("simulation_menu_verified" in capsys.readouterr().out) == confirmed

    bot.set_my_commands.assert_awaited_once()
    assert bot.get_chat_menu_button.await_count == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("case", ["match", "webhook", "timeout", "offline", "limited", "write_timeout"])
async def test_simulation_bot_reconciliation(
    case: str, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from types import SimpleNamespace

    from aiogram.exceptions import TelegramNetworkError, TelegramRetryAfter
    from aiogram.methods import GetWebhookInfo
    from aiogram.types import BotCommand, MenuButtonDefault, MenuButtonWebApp, WebAppInfo

    from telegram_bot import __main__ as launcher

    bot = AsyncMock()
    delay = AsyncMock()
    monkeypatch.setattr(launcher.asyncio, "sleep", delay)
    clear = SimpleNamespace(url="")
    bot.get_webhook_info.return_value = clear
    commands = [BotCommand(command="start", description="Open your 3DPS workspace")]
    target = MenuButtonWebApp(text="Open 3DPS", web_app=WebAppInfo(url="https://test.example/app"))
    bot.get_my_commands.return_value = commands
    bot.get_chat_menu_button.return_value = target
    if case == "webhook":
        bot.get_webhook_info.return_value = SimpleNamespace(url=BOT_TOKEN)
        with pytest.raises(launcher.SetupRejected):
            await launcher.configure_test_bot(bot, commands, target)
        bot.get_my_commands.assert_not_awaited()
        assert "stage=webhook code=webhook_active" in caplog.text
    elif case == "limited":
        bot.get_my_commands.side_effect = TelegramRetryAfter(
            method=GetWebhookInfo(), message=BOT_TOKEN, retry_after=60
        )
        with pytest.raises(TelegramRetryAfter):
            await launcher.configure_test_bot(bot, commands, target)
        assert "stage=read_commands code=rate_limit" in caplog.text
    elif case == "offline":
        bot.get_webhook_info.side_effect = TelegramNetworkError(method=GetWebhookInfo(), message=BOT_TOKEN)
        with pytest.raises(TelegramNetworkError):
            await launcher.configure_test_bot(bot, commands, target)
        assert bot.get_webhook_info.await_count == 2
        assert "telegram_startup_failed stage=webhook code=network_or_server" in caplog.text
    else:
        if case == "timeout":
            bot.get_webhook_info.side_effect = [TimeoutError(BOT_TOKEN), clear]
        elif case == "write_timeout":
            bot.get_chat_menu_button.side_effect = [MenuButtonDefault(), target]
            bot.set_chat_menu_button.side_effect = TimeoutError(BOT_TOKEN)
        await launcher.configure_test_bot(bot, commands, target)
        bot.get_chat_menu_button.assert_awaited()
    bot.set_my_commands.assert_not_awaited()
    assert bot.set_chat_menu_button.await_count == int(case == "write_timeout")
    assert delay.await_count == int(case in {"timeout", "offline", "write_timeout"})
    assert BOT_TOKEN not in caplog.text
