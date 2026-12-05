"""
aiohttp application that:
  1. Serves the static Mini App (webapp/ directory).
  2. Exposes a small JSON API the Mini App's JS talks to, authenticated via
     Telegram WebApp `initData` on every request.
"""

import json
import logging
from pathlib import Path

from aiogram import Bot
from aiogram.types import LabeledPrice
from aiohttp import web

from . import config, database
from .validate import validate_init_data

logger = logging.getLogger(__name__)

WEBAPP_DIR = Path(__file__).resolve().parent.parent / "webapp"

routes = web.RouteTableDef()


def _json_error(message: str, status: int = 400) -> web.Response:
    return web.json_response({"ok": False, "error": message}, status=status)


async def _authed_user(request: web.Request, body: dict) -> int | None:
    init_data = body.get("initData", "")
    user = validate_init_data(init_data)
    if user is None:
        return None
    return int(user["id"])


@routes.post("/api/auth")
async def api_auth(request: web.Request) -> web.Response:
    body = await request.json()
    init_data = body.get("initData", "")
    tg_user = validate_init_data(init_data)
    if tg_user is None:
        return _json_error("Недействительные данные Telegram WebApp", 401)

    user = await database.get_or_create_user(
        tg_user["id"], tg_user.get("username"), tg_user.get("first_name")
    )
    return web.json_response({"ok": True, "user": user})


@routes.get("/api/catalog")
async def api_catalog(request: web.Request) -> web.Response:
    items = await database.get_catalog()
    return web.json_response({"ok": True, "items": items})


@routes.get("/api/nfts")
async def api_nfts(request: web.Request) -> web.Response:
    gift_slug = (request.query.get("gift") or "").strip()
    if gift_slug:
        item = await database.get_nft_item(gift_slug)
    else:
        item = await database.get_latest_nft_item()
    return web.json_response({"ok": True, "nft": item})


@routes.post("/api/profile")
async def api_profile(request: web.Request) -> web.Response:
    body = await request.json()
    user_id = await _authed_user(request, body)
    if user_id is None:
        return _json_error("Недействительные данные Telegram WebApp", 401)

    user = await database.get_user(user_id)
    purchases = await database.get_purchases(user_id)
    return web.json_response({"ok": True, "user": user, "purchases": purchases})


@routes.post("/api/buy")
async def api_buy(request: web.Request) -> web.Response:
    body = await request.json()
    user_id = await _authed_user(request, body)
    if user_id is None:
        return _json_error("Недействительные данные Telegram WebApp", 401)

    item_id = body.get("item_id")
    if not isinstance(item_id, int):
        return _json_error("item_id обязателен")

    item = await database.get_item(item_id)
    if item is None or not item["is_active"]:
        return _json_error("Товар не найден", 404)
    if item["stock"] == 0:
        return _json_error("Товар закончился", 409)

    user = await database.get_user(user_id)
    if user is None:
        return _json_error("Пользователь не найден", 404)
    if user["balance"] < item["price"]:
        return _json_error("Недостаточно средств на балансе", 402)

    new_balance = await database.add_balance(user_id, -item["price"])
    await database.record_purchase(user_id, item)

    return web.json_response({"ok": True, "balance": new_balance, "item": item})


@routes.get("/")
async def index(request: web.Request) -> web.Response:
    return web.FileResponse(WEBAPP_DIR / "index.html")


@routes.post("/api/topup")
async def api_topup(request: web.Request) -> web.Response:
    body = await request.json()
    user_id = await _authed_user(request, body)
    if user_id is None:
        return _json_error("Недействительные данные Telegram WebApp", 401)

    stars = body.get("stars")
    if not isinstance(stars, int) or stars <= 0 or stars > 100000:
        return _json_error("Некорректная сумма")

    bot: Bot = request.app["bot"]
    payload = json.dumps({"user_id": user_id, "stars": stars})

    link = await bot.create_invoice_link(
        title=f"Пополнение баланса на {stars} ⭐",
        description=f"Пополнение внутреннего баланса {config.SHOP_NAME} на {stars} звёзд.",
        payload=payload,
        currency="XTR",  # Telegram Stars
        prices=[LabeledPrice(label="Пополнение", amount=stars)],
    )
    return web.json_response({"ok": True, "link": link})


def create_app(bot: Bot) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app.add_routes(routes)
    # Static Mini App files (index.html, css/, js/) served last so /api/* takes priority.
    app.router.add_static("/", WEBAPP_DIR, show_index=False, follow_symlinks=True)
    return app
