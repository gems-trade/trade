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
    if config.COMMUNITY_URL:
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"Вступайте в сообщество {config.SHOP_NAME}",
                    url=config.COMMUNITY_URL,
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)
