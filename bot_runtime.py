import asyncio
import logging

from telegram import Bot
from telegram.constants import MessageLimit
from telegram.error import TelegramError
from telegram.ext import Application, ContextTypes

logger = logging.getLogger(__name__)


async def relay_text(bot: Bot, chat_id: int, text: str) -> bool:
    limit = MessageLimit.MAX_TEXT_LENGTH
    try:
        for start in range(0, len(text), limit):
            await bot.send_message(chat_id, text[start:start + limit])
    except TelegramError as error:
        logger.warning("Ошибка доставки сообщения: %s", type(error).__name__)
        return False
    return True


async def log_update_error(_update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.error("Ошибка обработки обновления: %s", type(context.error).__name__)


def build_application(token: str, relay_token: str) -> Application:
    builder = Application.builder().token(token)
    if relay_token:
        if token == relay_token:
            raise SystemExit("У клиентского бота и бота менеджеров должны быть разные токены.")
        relay = Bot(relay_token)

        async def open_relay(_app: Application) -> None:
            await relay.initialize()

        async def close_relay(_app: Application) -> None:
            await relay.shutdown()

        builder.post_init(open_relay).post_shutdown(close_relay)

    app = builder.build()
    if relay_token:
        app.bot_data["relay"] = relay
    app.add_error_handler(log_update_error)
    return app


def run_polling(app: Application) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    # Telegram includes the bot token in the URL logged by HTTPX.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    try:
        with asyncio.Runner() as runner:
            runner.get_loop()
            app.run_polling(
                allowed_updates=("message", "callback_query"),
                bootstrap_retries=0,
                close_loop=False,
            )
    except TelegramError as error:
        raise SystemExit(f"Не удалось запустить бота в Telegram ({type(error).__name__}).") from None
