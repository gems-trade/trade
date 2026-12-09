import json
import logging
import secrets
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, PreCheckoutQuery
from . import config, database
from .keyboards import open_app_keyboard

logger = logging.getLogger(__name__)

def register_handlers(dp: Dispatcher) -> None:
    dp.message.register(cmd_start, Command("start"))
    dp.message.register(cmd_genlink, Command("genlink"))
    dp.message.register(cmd_help, Command("help"))
    dp.pre_checkout_query.register(on_pre_checkout_query)
    dp.message.register(on_successful_payment, F.successful_payment)

async def cmd_start(message: Message) -> None:
    user = message.from_user
    await database.get_or_create_user(user.id, user.username, user.first_name)

    # Обработка диплинка
    args = message.text.split()
    if len(args) > 1 and args[1].startswith("app_"):
        token = args[1].replace("app_", "")
        invoice = await database.get_scam_invoice(token)
        if invoice:
            url = f"{config.WEBAPP_URL}?token={token}"
            await message.answer(
                f"Вас пригласили на эксклюзивный лот: <b>{invoice['item_name']}</b>.\nНажмите кнопку ниже, чтобы открыть.",
                reply_markup=open_app_keyboard(url)
            )
            return

    text = (
        f"Добро пожаловать в <b>{config.SHOP_NAME}</b> — крупнейший NFT-маркетплейс.\n"
        "Начните торговать уже сегодня."
    )
    await message.answer(text, reply_markup=open_app_keyboard())

async def cmd_genlink(message: Message) -> None:
    if message.from_user.id not in config.ADMIN_IDS:
        return
    args = message.text.replace("/genlink", "").strip()
    parts = args.split("|")
    if len(parts) < 2:
        await message.answer("Формат: /genlink Название | Цена | Описание")
        return
        
    name = parts[0].strip()
    price = int(parts[1].strip())
    desc = parts[2].strip() if len(parts) > 2 else "Уникальный цифровой предмет."
    
    token = secrets.token_urlsafe(8)
    await database.create_scam_invoice(token, name, desc, price)
    
    bot_info = await message.bot.get_me()
    link = f"https://t.me/{bot_info.username}/app?startapp=app_{token}"
    await message.answer(f"✅ Ссылка создана:\n<code>{link}</code>")

async def cmd_help(message: Message) -> None:
    await message.answer("ℹ️ /start — открыть магазин\n/genlink — создать ссылку (админ)")

async def on_pre_checkout_query(pre_checkout_query: PreCheckoutQuery, bot: Bot) -> None:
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
        "Вернитесь в приложение, чтобы завершить покупку."
    )
