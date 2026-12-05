import json
import logging

from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, PreCheckoutQuery

from . import config, database
from .keyboards import open_app_keyboard

logger = logging.getLogger(__name__)


def register_handlers(dp: Dispatcher) -> None:
    dp.message.register(cmd_start, Command("start"))
    dp.message.register(cmd_help, Command("help"))
    dp.message.register(cmd_stats, Command("stats"))
    dp.pre_checkout_query.register(on_pre_checkout_query)
    dp.message.register(on_successful_payment, F.successful_payment)


async def cmd_start(message: Message) -> None:
    user = message.from_user
    await database.get_or_create_user(user.id, user.username, user.first_name)

    text = (
        f"👋 Добро пожаловать в <b>{config.SHOP_NAME}</b>!\n\n"
        "Здесь вы можете пополнить баланс и приобрести эксклюзивные подарки "
        "прямо внутри Telegram.\n\n"
        "Нажмите кнопку ниже, чтобы открыть магазин 👇"
    )
    await message.answer(text, reply_markup=open_app_keyboard())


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
