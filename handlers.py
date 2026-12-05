import html
import json
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command, CommandObject
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, Message, PreCheckoutQuery, WebAppInfo

from . import config, database
from .keyboards import open_app_keyboard
from .gift_parser import GiftImportError, fetch_gift

logger = logging.getLogger(__name__)


def register_handlers(dp: Dispatcher) -> None:
    dp.message.register(cmd_start, Command("start"))
    dp.message.register(cmd_help, Command("help"))
    dp.message.register(cmd_create, Command("create"))
    dp.message.register(cmd_stats, Command("stats"))
    dp.pre_checkout_query.register(on_pre_checkout_query)
    dp.message.register(on_successful_payment, F.successful_payment)


async def cmd_start(message: Message) -> None:
    user = message.from_user
    await database.get_or_create_user(user.id, user.username, user.first_name)

    text = (
        f"Добро пожаловать в <b>{config.SHOP_NAME}</b> — крупнейший NFT-маркетплейс.\n"
        "Начните торговать уже сегодня."
    )
    await message.answer(text, reply_markup=open_app_keyboard())


async def cmd_create(message: Message, command: CommandObject) -> None:
    """Admin-only import of a public Telegram collectible gift into the MRKT Mini App."""
    user = message.from_user
    if user is None or user.id not in config.ADMIN_IDS:
        await message.answer("Команда недоступна.")
        return

    raw_args = (command.args or "").strip()
    if not raw_args:
        await message.answer(
            "Формат команды:\n"
            "<code>/create https://t.me/nft/FaithAmulet-32638</code>"
        )
        return

    # A single URL is supported. Extra arguments are rejected instead of being
    # silently interpreted as a price or other listing data.
    parts = raw_args.split()
    if len(parts) != 1:
        await message.answer("Отправь одну ссылку на NFT без дополнительных параметров.")
        return

    status = await message.answer("Получаю данные NFT…")
    try:
        item = await fetch_gift(parts[0])
        created = await database.create_nft_item(item, user.id)
    except GiftImportError as exc:
        await status.edit_text(f"Не удалось создать карточку: {html.escape(str(exc))}")
        return
    except Exception:
        logger.exception("Failed to import NFT for user %s", user.id)
        await status.edit_text("Не удалось создать карточку из-за внутренней ошибки.")
        return

    if not created:
        await status.edit_text("Этот NFT уже добавлен в MRKT.")
        return

    app_url = config.WEBAPP_URL + ("&" if "?" in config.WEBAPP_URL else "?")
    app_url += "gift=" + item["gift_slug"]
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[[
            InlineKeyboardButton(
                text="Открыть карточку в MRKT",
                web_app=WebAppInfo(url=app_url),
            )
        ]]
    )

    model = item["model_name"] or "не определена"
    backdrop = item["backdrop_name"] or "не определён"
    symbol = item["symbol_name"] or "не определён"
    await status.edit_text(
        "NFT добавлен в MRKT.\n\n"
        f"<b>{html.escape(item['name'])} #{item['number']}</b>\n"
        f"Модель: {html.escape(model)}\n"
        f"Фон: {html.escape(backdrop)}\n"
        f"Символ: {html.escape(symbol)}",
        reply_markup=keyboard,
    )


async def cmd_help(message: Message) -> None:
    await message.answer(
        "ℹ️ /start — открыть магазин\n"
        "Пополнение баланса и покупки происходят прямо внутри приложения."
    )


async def cmd_stats(message: Message) -> None:
    if message.from_user.id not in config.ADMIN_IDS:
        return
    data = await database.stats()
    await message.answer(
        "📊 <b>Статистика</b>\n"
        f"Пользователей: {data['users']}\n"
        f"Пополнено звёзд (всего): {data['total_topups_stars']}\n"
        f"Покупок: {data['purchases']}"
    )


async def on_pre_checkout_query(pre_checkout_query: PreCheckoutQuery, bot: Bot) -> None:
    # Nothing to validate beyond what Telegram already guarantees for Stars payments;
    # approve immediately so the user isn't kept waiting.
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


async def on_successful_payment(message: Message) -> None:
    payment = message.successful_payment
    try:
        payload = json.loads(payment.invoice_payload)
        user_id = int(payload["user_id"])
        stars = int(payload["stars"])
    except (json.JSONDecodeError, KeyError, ValueError, TypeError):
        logger.warning("Could not parse invoice payload: %s", payment.invoice_payload)
        return

    new_balance = await database.add_balance(user_id, stars)
    await database.record_topup(user_id, stars, payment.telegram_payment_charge_id)

    await message.answer(
        f"✅ Оплата получена! Баланс пополнен на <b>{stars} ⭐</b>.\n"
        f"Текущий баланс: <b>{new_balance} ⭐</b>\n\n"
        "Вернитесь в приложение, чтобы продолжить покупки."
    )
