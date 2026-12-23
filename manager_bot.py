from telegram import InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, Update
from telegram.constants import ChatType
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes, MessageHandler, filters

from bot_runtime import build_application, relay_text, run_polling
from settings import BASE_DIR, bot_token, load_config
from ticket_store import TicketStore

LIST = "📥 Все тикеты"
LEAVE = "🚪 Выйти из диалога"
CLOSE = "✅ Закрыть тикет"
KEYBOARD = ReplyKeyboardMarkup([[LIST], [LEAVE, CLOSE]], resize_keyboard=True)
NO_ACTIVE_TICKET = "Выберите заявку через /tickets."
UNAVAILABLE = "Заявка недоступна или назначена другому менеджеру."


def is_manager(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    return (
        update.effective_chat is not None
        and update.effective_chat.type == ChatType.PRIVATE
        and update.effective_user.id in context.bot_data["managers"]
    )


async def require_manager(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    if is_manager(update, context):
        return True
    await update.message.reply_text("У вас нет доступа к этому боту.")
    return False


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await require_manager(update, context):
        await update.message.reply_text("Откройте /tickets, чтобы выбрать заявку.", reply_markup=KEYBOARD)


async def tickets(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_manager(update, context):
        return
    active_tickets = context.bot_data["tickets"].list_active()
    if not active_tickets:
        await update.message.reply_text("Активных заявок нет.", reply_markup=KEYBOARD)
        return

    for ticket in active_tickets:
        ticket_id = ticket["id"]
        assignee = ticket["assigned_manager_id"]
        status = f"Менеджер: {assignee}" if assignee else "Ожидает менеджера"
        text = f"Заявка №{ticket_id}\nКлиент: {ticket['user_first_name']}\n{status}"
        last_message = ticket["last_client_message"]
        if last_message:
            preview = last_message[:200] + ("…" if len(last_message) > 200 else "")
            text += f"\n\nПоследнее сообщение:\n{preview}"
        keyboard = None
        if assignee in (None, update.effective_user.id):
            label = "Открыть заявку" if assignee else "Взять заявку"
            keyboard = InlineKeyboardMarkup(
                [[InlineKeyboardButton(label, callback_data=f"take:{ticket_id}")]]
            )
        await update.message.reply_text(text, reply_markup=keyboard)


async def take_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE, ticket_id: int) -> None:
    query = update.callback_query
    ticket = None
    if 0 < ticket_id <= 2**63 - 1:
        ticket = context.bot_data["tickets"].assign(ticket_id, update.effective_user.id)
    if ticket is None:
        if query:
            await query.answer(UNAVAILABLE, show_alert=True)
        else:
            await update.message.reply_text(UNAVAILABLE)
        return

    context.user_data["active_ticket_id"] = ticket_id
    if query:
        await query.answer()
    chat_id = update.effective_chat.id
    await context.bot.send_message(
        chat_id,
        f"Заявка №{ticket_id} открыта. Сообщения из этого чата получит клиент.",
        reply_markup=KEYBOARD,
    )
    if ticket["last_client_message"]:
        await relay_text(context.bot, chat_id, f"Последнее сообщение клиента:\n{ticket['last_client_message']}")


async def take_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not await require_manager(update, context):
        return
    try:
        ticket_id = int(context.args[0])
    except (IndexError, ValueError):
        await update.message.reply_text("Укажите номер заявки. Например, /take 12.")
        return
    await take_ticket(update, context, ticket_id)


async def take_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not is_manager(update, context):
        await query.answer("У вас нет доступа к этому боту.", show_alert=True)
        return
    ticket_id = int(query.data.removeprefix("take:"))
    await take_ticket(update, context, ticket_id)


async def finish_dialog(update: Update, context: ContextTypes.DEFAULT_TYPE, *, close: bool) -> None:
    if not await require_manager(update, context):
        return
    ticket_id = context.user_data.get("active_ticket_id")
    if ticket_id is None:
        await update.message.reply_text(NO_ACTIVE_TICKET, reply_markup=KEYBOARD)
        return

    ticket = context.bot_data["tickets"].finish(ticket_id, update.effective_user.id, close=close)
    context.user_data.pop("active_ticket_id", None)
    if ticket is None:
        await update.message.reply_text(UNAVAILABLE, reply_markup=KEYBOARD)
        return

    if close:
        notice = "Консультация завершена. Для нового обращения используйте /manager."
        confirmation = f"Заявка №{ticket_id} закрыта."
    else:
        notice = "Менеджер вышел из диалога. Заявка остаётся открытой."
        confirmation = f"Вы вышли из заявки №{ticket_id}."
    if not await relay_text(context.bot_data["relay"], ticket["user_id"], notice):
        confirmation += " Не удалось уведомить клиента."
    await update.message.reply_text(confirmation, reply_markup=KEYBOARD)


async def leave(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await finish_dialog(update, context, close=False)


async def close_ticket(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await finish_dialog(update, context, close=True)


async def handle_manager_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_manager(update, context):
        return
    text = update.message.text.strip()
    action = {LIST: tickets, LEAVE: leave, CLOSE: close_ticket}.get(text)
    if action:
        await action(update, context)
        return
    if not text:
        return

    ticket_id = context.user_data.get("active_ticket_id")
    if ticket_id is None:
        await update.message.reply_text(NO_ACTIVE_TICKET, reply_markup=KEYBOARD)
        return

    manager_id = update.effective_user.id
    store = context.bot_data["tickets"]
    ticket = store.assigned_ticket(ticket_id, manager_id)
    if ticket is None:
        context.user_data.pop("active_ticket_id", None)
        await update.message.reply_text(UNAVAILABLE, reply_markup=KEYBOARD)
        return

    if await relay_text(context.bot_data["relay"], ticket["user_id"], f"Менеджер: {text}"):
        store.record_manager_message(ticket_id, manager_id, text)
        await update.message.reply_text("Сообщение отправлено.")
    else:
        await update.message.reply_text("Не удалось отправить сообщение клиенту.")


def main() -> None:
    config = load_config()
    managers = set(config.get("manager_users", []))
    if not managers:
        raise SystemExit("Добавьте Telegram ID менеджеров в manager_users в config.json.")
    app = build_application(bot_token("MANAGER_BOT_TOKEN"), bot_token("TELEGRAM_BOT_TOKEN"))
    app.bot_data["managers"] = managers
    app.bot_data["tickets"] = TicketStore(BASE_DIR / "tickets.sqlite3", BASE_DIR / "tickets.json")

    for command, handler in (
        ("start", start), ("tickets", tickets), ("take", take_command),
        ("leave", leave), ("close", close_ticket),
    ):
        app.add_handler(CommandHandler(command, handler, filters=filters.ChatType.PRIVATE))
    app.add_handler(CallbackQueryHandler(take_callback, pattern=r"^take:[0-9]{1,19}$"))
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE & filters.TEXT & ~filters.COMMAND, handle_manager_message))
    run_polling(app)


if __name__ == "__main__":
    main()
