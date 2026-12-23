import os
from uuid import uuid4

from telegram import ReplyKeyboardMarkup, Update
from telegram.ext import CommandHandler, ContextTypes, MessageHandler, filters

from bot_runtime import build_application, relay_text, run_polling
from settings import BASE_DIR, bot_token, load_config
from ticket_store import TicketStore

CATALOG = "📦 Каталог"
SITE = "🌐 Сайт"
FAQ = "❓ Вопрос-ответ"
MANAGER = "👨‍💼 Связаться с менеджером"
KEYBOARD = ReplyKeyboardMarkup([[CATALOG, SITE], [FAQ, MANAGER]], resize_keyboard=True)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    shop = context.bot_data["config"].get("shop_name", "Наш магазин")
    await update.message.reply_text(
        f"Здравствуйте! Это бот магазина «{shop}». Напишите вопрос или выберите раздел.",
        reply_markup=KEYBOARD,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "/start — меню\n/site — сайт\n/catalog — каталог\n/manager — связаться с менеджером",
        reply_markup=KEYBOARD,
    )


async def site_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    url = context.bot_data["config"].get("site_url")
    await update.message.reply_text(url or "Ссылка на сайт пока не указана.")


async def catalog_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    config = context.bot_data["config"]
    url = config.get("catalog_url") or config.get("site_url")
    await update.message.reply_text(url or "Ссылка на каталог пока не указана.")


async def manager_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    manager_ids = context.bot_data["config"].get("manager_users", [])
    if not manager_ids:
        await update.message.reply_text("Связь с менеджером пока недоступна.")
        return

    user = update.effective_user
    ticket = context.bot_data["tickets"].get_or_create(user)
    ticket_id = ticket["id"]
    if ticket["assigned_manager_id"]:
        await update.message.reply_text(f"Заявка №{ticket_id} у менеджера. Напишите ему здесь.")
        return

    relay = context.bot_data["relay"]
    notice = f"Заявка №{ticket_id} от {user.full_name}.\nСписок заявок: /tickets"
    delivered = False
    for manager_id in dict.fromkeys(manager_ids):
        if await relay_text(relay, manager_id, notice):
            delivered = True
    message = (
        f"Заявка №{ticket_id} открыта. Напишите ваш вопрос здесь."
        if delivered
        else f"Заявка №{ticket_id} открыта. Не удалось уведомить менеджеров. Повторите /manager позже."
    )
    await update.message.reply_text(message)


def find_faq_answer(faq: list, text: str) -> str:
    text = text.casefold()
    for item in faq:
        answer = item.get("answer", "").strip()
        if answer and any(keyword and keyword.casefold() in text for keyword in item.get("keywords", [])):
            return answer
    return ""


async def handle_client_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = update.message.text.strip()
    action = {CATALOG: catalog_command, SITE: site_command, MANAGER: manager_command}.get(text)
    if action:
        await action(update, context)
        return
    if text == FAQ:
        await update.message.reply_text("Напишите вопрос о доставке, оплате или возврате.")
        return
    if not text:
        return

    user = update.effective_user
    ticket = context.bot_data["tickets"].record_client_message(user.id, text)
    if ticket:
        manager_id = ticket["assigned_manager_id"]
        if manager_id:
            relay = context.bot_data.get("relay")
            delivered = relay and await relay_text(
                relay, manager_id, f"Заявка №{ticket['id']} • {user.full_name}\n{text}"
            )
            if not delivered:
                await update.message.reply_text("Сообщение сохранено в заявке. Не удалось уведомить менеджера.")
        return

    answer = find_faq_answer(context.bot_data["config"].get("faq", []), text)
    dialogflow = context.bot_data.get("dialogflow")
    if not answer and dialogflow:
        session_id = context.user_data.setdefault("dialogflow_session", uuid4().hex)
        answer = await dialogflow.answer(session_id, text)
    fallback = "У меня нет ответа на этот вопрос. Можно написать менеджеру через /manager."
    await relay_text(context.bot, update.effective_chat.id, answer or fallback)


def main() -> None:
    config = load_config()
    token = bot_token("TELEGRAM_BOT_TOKEN")
    peer_token = bot_token("MANAGER_BOT_TOKEN", required=bool(config.get("manager_users")))
    app = build_application(token, peer_token)
    app.bot_data["config"] = config
    app.bot_data["tickets"] = TicketStore(BASE_DIR / "tickets.sqlite3", BASE_DIR / "tickets.json")

    project_id = os.getenv("DIALOGFLOW_PROJECT_ID", "").strip()
    if project_id:
        try:
            from dialogflow_client import Dialogflow
        except ModuleNotFoundError:
            raise SystemExit("Для Dialogflow установите requirements-dialogflow.txt.") from None
        app.bot_data["dialogflow"] = Dialogflow(project_id)

    for command, handler in (
        ("start", start), ("help", help_command), ("site", site_command),
        ("catalog", catalog_command), ("manager", manager_command),
    ):
        app.add_handler(CommandHandler(command, handler, filters=filters.ChatType.PRIVATE))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, handle_client_text))
    run_polling(app)


if __name__ == "__main__":
    main()
