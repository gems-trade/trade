from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    WebAppInfo,
)

from . import config


def open_app_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"🛍 Открыть {config.SHOP_NAME}",
                    web_app=WebAppInfo(url=config.WEBAPP_URL),
                )
            ]
        ]
    )
