import json
import logging
import secrets
import aiohttp
import os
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

    msg = await message.answer("⏳ Скачиваем данные NFT из Telegram...")

    # Достаем имя подарка из ссылки
    name_part = url.split('/')[-1]
    gift_slug = name_part.rsplit('-', 1)[0] # MythMask
    
    # Форматируем для API (MythMask -> myth_mask)
    import re
    api_name = re.sub(r'(?<!^)(?=[A-Z])', '_', gift_slug).lower()

    img_url = ""
    collection = gift_slug
    model = "Original"
    bg = "Default"
    symbol = "Star"

    try:
        bot: Bot = message.bot
        # 1. Ищем подарок в списке доступных
        gifts = await bot.get_available_gifts()
        
        target_gift = None
        for gift in gifts.gifts:
            # Ищем по эмодзи или названию
            if api_name in gift.sticker.emoji.lower() or gift_slug.lower() in gift.title.lower():
                target_gift = gift
                break
                
        if not target_gift:
            # Если точного совпадения нет, берем первый попавшийся для теста
            if len(gifts.gifts) > 0:
                 target_gift = gifts.gifts[0]
            else:
                await msg.edit_text("❌ Не удалось найти подарок в API Telegram.")
                return

        # 2. Скачиваем анимированный стикер (WebM)
        file_id = target_gift.sticker.file_id
        file_info = await bot.get_file(file_id)
        
        # Создаем папку static, если ее нет
        os.makedirs("webapp/static", exist_ok=True)
        local_filename = f"{secrets.token_urlsafe(6)}.webm"
        local_path = f"webapp/static/{local_filename}"
        
        # Скачиваем файл
        await bot.download_file(file_info.file_path, local_path)
        
        # Формируем ссылку на наше приложение
        img_url = f"{config.WEBAPP_URL}/static/{local_filename}"
        
    except Exception as e:
        logger.error(f"Error parsing NFT: {e}")
        await msg.edit_text(f"❌ Ошибка при скачивании: {e}")
        return

    token = secrets.token_urlsafe(8)
    await database.create_scam_invoice(token, img_url, collection, model, bg, symbol, price)
    
    bot_info = await bot.get_me()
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
