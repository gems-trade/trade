from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo,
)

from . import config


def open_app_keyboard() -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=f"Откройте {config.SHOP_NAME}",
                web_app=WebAppInfo(url=config.WEBAPP_URL),
            )
        ]
    ]
    rows.append(
        [
            InlineKeyboardButton(
                text="Вступайте в сообщество MRKT",
                url="https://t.me/official_mrkt",
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)
