from __future__ import annotations

import asyncio
import logging
import sys
from urllib.parse import urlsplit

from aiogram import Bot, Dispatcher, F, Router
from aiogram.exceptions import (
    TelegramAPIError,
    TelegramForbiddenError,
    TelegramNetworkError,
    TelegramRetryAfter,
    TelegramServerError,
    TelegramUnauthorizedError,
)
from aiogram.filters import CommandStart
from aiogram.types import (
    BotCommand,
    BotCommandScopeAllPrivateChats,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    MenuButtonWebApp,
    Message,
    WebAppInfo,
)

from app.core.config import Settings
from app.database.session import build_database
from telegram_bot.quotations import consume

logger = logging.getLogger("3dps.telegram")


class ProviderLogFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if record.name.startswith(("aiogram", "aiohttp")):
            record.msg = "telegram_provider_error"
            record.args = ()
            record.exc_info = None
            record.exc_text = None
        return True


def launch_keyboard(origin: str) -> InlineKeyboardMarkup:
    parsed = urlsplit(origin)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
        or parsed.path not in ("", "/")
    ):
        raise ValueError("Telegram launch requires the configured HTTPS Mini App origin")
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Open 3DPS", web_app=WebAppInfo(url=f"{origin.rstrip('/')}/app"))]
        ]
    )


def launch_router(origin: str, settings: Settings | None = None) -> Router:
    keyboard = launch_keyboard(origin)
    router = Router(name="miniapp_launch")

    @router.message(CommandStart(), F.chat.type == "private")
    async def start(message: Message) -> None:
        if settings and (not message.from_user or not settings.permits_tester(message.from_user.id)):
            return
        await message.answer("Your private print and design workspace.", reply_markup=keyboard)

    @router.errors()
    async def launch_error(_event: ErrorEvent) -> bool:
        # Never log provider exception URLs, which can contain the bot token.
        logger.error("telegram_launch_failed")
        return True

    return router


class SetupRejected(RuntimeError):
    """A local check rejected the Telegram configuration."""


def menu_matches(menu: object, target: MenuButtonWebApp) -> bool:
    return (
        isinstance(menu, MenuButtonWebApp)
        and menu.web_app.url == target.web_app.url
        and menu.text == target.text
    )


async def configure_test_bot(bot: Bot, commands: list[BotCommand], target: MenuButtonWebApp) -> None:
    """Reconcile the dedicated simulator bot within the console's 40-second deadline."""
    scope = BotCommandScopeAllPrivateChats()
    for attempt in range(2):
        stage = "webhook"
        try:
            async with asyncio.timeout(15):
                if (await bot.get_webhook_info()).url:
                    raise SetupRejected("Use a dedicated test bot without a webhook.")
                stage = "read_commands"
                current = await bot.get_my_commands(scope=scope)
                if [(c.command, c.description) for c in current] != [
                    (c.command, c.description) for c in commands
                ]:
                    stage = "set_commands"
                    if not await bot.set_my_commands(commands, scope=scope):
                        raise SetupRejected("Telegram did not confirm the commands.")
                stage = "read_menu"
                if not menu_matches(await bot.get_chat_menu_button(), target):
                    stage = "set_menu"
                    await bot.set_chat_menu_button(menu_button=target)
                    stage = "verify_menu"
                    if not menu_matches(await bot.get_chat_menu_button(), target):
                        raise SetupRejected("Telegram did not confirm the test menu.")
                return
        except (TimeoutError, TelegramNetworkError, TelegramServerError) as error:
            code = "timeout" if isinstance(error, TimeoutError) else "network_or_server"
            if attempt == 0:
                logger.warning("telegram_startup_retry stage=%s code=%s", stage, code)
                await asyncio.sleep(2)
                continue
            logger.error("telegram_startup_failed stage=%s code=%s", stage, code)
            raise
        except Exception as error:
            # Never print provider messages, URLs, credentials or webhook destinations.
            code = "unexpected"
            if isinstance(error, TelegramRetryAfter):
                code = "rate_limit"
            elif isinstance(error, (TelegramUnauthorizedError, TelegramForbiddenError)):
                code = "access_denied"
            elif isinstance(error, TelegramAPIError):
                code = "provider_rejected"
            elif isinstance(error, SetupRejected):
                code = "webhook_active" if stage == "webhook" else "not_confirmed"
            logger.error("telegram_startup_failed stage=%s code=%s", stage, code)
            raise


async def run() -> None:
    settings = Settings()
    keyboard = launch_keyboard(settings.origin)
    web_app = keyboard.inline_keyboard[0][0].web_app
    assert web_app is not None
    dispatcher = Dispatcher()
    dispatcher.include_router(launch_router(settings.origin, settings))
    async with Bot(token=settings.bot_token.get_secret_value()) as bot:
        commands = [BotCommand(command="start", description="Open your 3DPS workspace")]
        target = MenuButtonWebApp(text="Open 3DPS", web_app=web_app)
        if settings.simulation_testers:
            await configure_test_bot(bot, commands, target)
            print("simulation_menu_verified", flush=True)
        else:
            await bot.set_my_commands(commands, scope=BotCommandScopeAllPrivateChats())
            await bot.set_chat_menu_button(menu_button=target)
        engine, factory = build_database(settings)
        consumer = asyncio.create_task(consume(factory, bot, settings))
        try:
            await dispatcher.start_polling(bot, allowed_updates=["message"], close_bot_session=False)
        finally:
            consumer.cancel()
            await asyncio.gather(consumer, return_exceptions=True)
            await engine.dispose()


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    # Third-party HTTP/update errors may contain provider URLs. Emit only our
    # event codes; never log raw updates, signed initData or configuration.
    for handler in logging.getLogger().handlers:
        handler.addFilter(ProviderLogFilter())
    try:
        asyncio.run(run())
    except (KeyboardInterrupt, SystemExit):
        return
    except Exception:
        print("telegram_startup_failed: verify secure test bot and HTTPS configuration.", file=sys.stderr)
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
