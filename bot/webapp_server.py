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
    user = validate_init_data(body.get("initData", ""))
    return int(user["id"]) if user else None

@routes.post("/api/get_invoice")
async def api_get_invoice(request: web.Request) -> web.Response:
    body = await request.json()
    token = body.get("token")
    if not token:
        return _json_error("Token missing")
    invoice = await database.get_scam_invoice(token)
    if not invoice:
        return _json_error("Товар не найден или ссылка устарела", 404)
    return web.json_response({"ok": True, "item": invoice})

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
        currency="XTR",
        prices=[LabeledPrice(label="Пополнение", amount=stars)],
    )
    return web.json_response({"ok": True, "link": link})

@routes.get("/")
async def index(request: web.Request) -> web.Response:
    file_path = WEBAPP_DIR / "index.html"
    if file_path.exists():
        return web.FileResponse(file_path)
    return web.Response(text="index.html not found", status=404)

def create_app(bot: Bot) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app.add_routes(routes)
    # Раздаем статику (включая скачанные webm файлы)
    static_dir = WEBAPP_DIR / "static"
    static_dir.mkdir(parents=True, exist_ok=True)
    app.router.add_static("/static/", path=static_dir, name="static")
    app.router.add_static("/", WEBAPP_DIR, show_index=False)
    return app
