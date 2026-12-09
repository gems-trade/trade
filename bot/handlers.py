import json
import logging
import secrets
import re
import aiohttp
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
    if len(args) > 1 and args[1].startswith("app_"):
        token = args[1].replace("app_", "")
        invoice = await database.get_scam_invoice(token)
        if invoice:
            url = f"{config.WEBAPP_URL}?token={token}"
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
    # Формат: /genlink ССЫЛКА ЦЕНА
    args = message.text.replace("/genlink", "").strip().split()
    
    if len(args) < 2:
        await message.answer("Формат: /genlink https://t.me/nft/Имя-Айди Цена\nПример: /genlink https://t.me/nft/MythMask-2825 11")
        return
        
    url = args[0]
    price_str = args[1]
    
    try:
        price = int(price_str)
    except ValueError:
        await message.answer("Ошибка: Цена должна быть числом.")
        return

    msg = await message.answer("⏳ Парсим данные NFT...")

    # Дефолтные значения на случай, если не найдем на странице
    img_url = "https://i.ibb.co/6PZ9Z9Z/amulet.png"
    collection = "Unknown Collection"
    model = "Unknown Model"
    bg = "Unknown BG"
    symbol = "Unknown Symbol"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                html = await response.text()
                
                # Ищем OG картинку (обычно это превью NFT)
                img_match = re.search(r'<meta property="og:image" content="(.*?)"', html)
                if img_match:
                    img_url = img_match.group(1)

                # Ищем название коллекции
                title_match = re.search(r'<meta property="og:title" content="(.*?)"', html)
                if title_match:
                    collection = title_match.group(1).strip()

                # Парсим таблицу данных
                def find_val(pattern):
                    match = re.search(pattern, html, re.IGNORECASE)
                    return match.group(1).strip() if match else "Unknown"

                # В HTML Telegram NFT характеристики находятся в td/th ячейках
                model = find_val(r'Model</td>\s*<td>(.*?)</td>')
                # Убираем проценты (например "Pink Crush 0.9%" -> "Pink Crush")
                model = re.sub(r'\s*\d+(\.\d+)?%', '', model) if model != "Unknown" else model

                bg = find_val(r'Backdrop</td>\s*<td>(.*?)</td>')
                bg = re.sub(r'\s*\d+(\.\d+)?%', '', bg) if bg != "Unknown" else bg

                symbol = find_val(r'Symbol</td>\s*<td>(.*?)</td>')
                symbol = re.sub(r'\s*\d+(\.\d+)?%', '', symbol) if symbol != "Unknown" else symbol

    except Exception as e:
        logger.error(f"Error parsing NFT page: {e}")
        await msg.edit_text("❌ Не удалось спарсить страницу. Проверь ссылку или попробуй позже.")
        return

    # Сохраняем в базу
    token = secrets.token_urlsafe(8)
    await database.create_scam_invoice(token, img_url, collection, model, bg, symbol, price)
    
    bot_info = await message.bot.get_me()
    link = f"https://t.me/{bot_info.username}/app?startapp=app_{token}"
    
    await msg.edit_text(
        f"✅ <b>Данные спарсены и ссылка создана:</b>\n\n"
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
