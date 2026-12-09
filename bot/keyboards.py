from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from . import config

def open_app_keyboard(url: str = None) -> InlineKeyboardMarkup:
    target_url = url or config.WEBAPP_URL
    rows = [
        [InlineKeyboardButton(text=f"Откройте {config.SHOP_NAME}", web_app=WebAppInfo(url=target_url))]
    ]
    rows.append([InlineKeyboardButton(text="Вступайте в сообщество MRKT", url="https://t.me/official_mrkt")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
