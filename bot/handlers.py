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

    img_url = "https://i.ibb.co/6PZ9Z9Z/amulet.png"
    collection = "Unknown Collection"
    model = "Unknown Model"
    bg = "Unknown BG"
    symbol = "Unknown Symbol"

    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(url) as response:
                html = await response.text()
                
                # Картинка / Видео
                img_match = re.search(r'<meta property="og:image" content="(.*?)"', html)
                if img_match: 
                    img_url = img_match.group(1)

                # Название коллекции из заголовка
                title_match = re.search(r'<meta property="og:title" content="(.*?)"', html)
                if title_match: 
                    collection = title_match.group(1).split('#')[0].strip()

                # Ищем атрибуты. В новом Telegram они лежат в JSON-скриптах или скрытых div'ах.
                # Используем максимально широкий поиск по ключевым словам
                def find_attr(keyword):
                    # Ищем ключевое слово, потом любые теги, потом текст
                    pattern = rf'{keyword}.*?>(.*?)<'
                    match = re.search(pattern, html, re.IGNORECASE | re.DOTALL)
                    if match:
                        val = re.sub(r'<[^>]+>', '', match.group(1)).strip()
                        val = re.sub(r'\s*\d+(\.\d+)?%', '', val) # Убираем проценты
                        if val and val.lower() != "unknown" and len(val) < 30:
                            return val
                    return "Unknown"

                model = find_attr('Model')
                bg = find_attr('Backdrop')
                symbol = find_attr('Symbol')

    except Exception as e:
        logger.error(f"Error parsing NFT page: {e}")
        await msg.edit_text("❌ Не удалось спарсить страницу.")
        return

    token = secrets.token_urlsafe(8)
    await database.create_scam_invoice(token, img_url, collection, model, bg, symbol, price)
    
    bot_info = await message.bot.get_me()
    link = f"https://t.me/{bot_info.username}/app?startapp={token}"
    
    await msg.edit_text(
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
