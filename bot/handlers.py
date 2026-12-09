import json
import logging
import secrets
import re
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message, PreCheckoutQuery
from . import config, database
from .keyboards import open_app_keyboard

logger = logging.getLogger(__name__)

def register_handlers(dp: Dispatcher) -> None:
    dp.message.register(cmd_start, Command("start"))
    dp.message.register(cmd_genlink, Command("genlink"))
    dp.pre_checkout_query.register(on_pre_checkout_query)
    dp.message.register(on_successful_payment, F.successful_payment)

async def cmd_start(message: Message) -> None:
    user = message.from_user
    await database.get_or_create_user(user.id, user.username, user.first_name)

    args = message.text.split()
    if len(args) > 1:
        token = args[1]
        invoice = await database.get_scam_invoice(token)
        if invoice:
            url = f"https://t.me/{message.bot._me.username}/app?startapp={token}"
            await message.answer(
                f"Вас пригласили на эксклюзивный лот: <b>{invoice['collection_name']}</b>.\nНажмите кнопку ниже, чтобы открыть.",
                reply_markup=open_app_keyboard(url)
            )
            return

    await message.answer(
        f"Добро пожаловать в <b>{config.SHOP_NAME}</b> — крупнейший NFT-маркетплейс.\n"
        "Начните торговать уже сегодня.",
        reply_markup=open_app_keyboard()
    )

async def cmd_genlink(message: Message) -> None:
    # Парсим строку: /genlink "URL" "Коллекция" "Модель" "Фон" "Символ" Цена
    text = message.text.replace("/genlink", "").strip()
    matches = re.findall(r'"([^"]*)"', text)
    
    if len(matches) < 5:
        await message.answer(
            'Формат: /genlink "URL_видео_или_фото" "Коллекция" "Модель" "Фон" "Символ" Цена\n'
            'Пример: /genlink "https://example.com/nft.webm" "Faith Amulet" "Morning Dew" "Ranger Green" "Dolphin" 11'
        )
        return
        
    img_url, collection, model, bg, symbol = matches[:5]
    
    # Достаем цену (все, что после последней кавычки)
    price_str = text.split(matches[4])[-1].strip()
    
    try:
        price = int(price_str)
    except ValueError:
        await message.answer("Ошибка: Цена должна быть числом.")
        return

    token = secrets.token_urlsafe(8)
    await database.create_scam_invoice(token, img_url, collection, model, bg, symbol, price)
    
    bot_info = await message.bot.get_me()
    link = f"https://t.me/{bot_info.username}/app?startapp={token}"
    
    await message.answer(
        f"✅ <b>Ссылка создана:</b>\n\n"
        f"📦 Коллекция: {collection}\n"
        f"🧬 Модель: {model}\n"
        f"🖼 Фон: {bg}\n"
        f"🐘 Символ: {symbol}\n"
        f"💰 Цена: {price} ⭐\n\n"
        f"🔗 <code>{link}</code>"
    )

async def on_pre_checkout_query(pre_checkout_query: PreCheckoutQuery, bot: Bot) -> None:
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)

async def on_successful_payment(message: Message) -> None:
    payment = message.successful_payment
    try:
        payload = json.loads(payment.invoice_payload)
        user_id = int(payload["user_id"])
        stars = int(payload["stars"])
    except Exception:
        return

    new_balance = await database.add_balance(user_id, stars)
    await database.record_topup(user_id, stars, payment.telegram_payment_charge_id)
    await message.answer(
        f"✅ Оплата получена! Баланс пополнен на <b>{stars} ⭐</b>.\n"
        f"Текущий баланс: <b>{new_balance} ⭐</b>\n\n"
        "Вернитесь в приложение, чтобы завершить покупку."
    )
