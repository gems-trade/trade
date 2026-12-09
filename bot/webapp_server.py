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

# ==========================================
# ВСТРОЕННЫЙ HTML (чтобы не зависеть от папок)
# ==========================================
HTML_PAGE = """
<!DOCTYPE html>
<html lang="ru">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover, user-scalable=no" />
  <title>MRKT</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>
    :root { --bg: #0b0c10; --surface: #191b20; --surface-light: #23262d; --gold: #e4c34b; --text: #ece9e2; --muted: #8b8d94; --border: rgba(255,255,255,0.08); }
    * { box-sizing: border-box; }
    body {
      margin: 0; background: var(--bg); color: var(--text); font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      display: flex; flex-direction: column; min-height: 100vh; padding: 16px; overscroll-behavior: none;
    }
    .header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px; }
    .logo { font-size: 20px; font-weight: bold; display: flex; align-items: center; gap: 6px; }
    .logo-icon { color: var(--gold); font-size: 24px; }
    .balance-pill { background: var(--surface); padding: 6px 12px; border-radius: 20px; font-weight: bold; border: 1px solid var(--border); display: flex; align-items: center; gap: 4px; }
    .balance-pill span { color: var(--gold); }
    .catalog-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 20px; }
    .catalog-item { background: var(--surface); border-radius: 16px; padding: 12px; border: 1px solid var(--border); display: flex; flex-direction: column; cursor: pointer; transition: transform 0.1s; }
    .catalog-item:active { transform: scale(0.97); }
    .catalog-img { width: 100%; aspect-ratio: 1; background: var(--surface-light); border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 40px; margin-bottom: 10px; }
    .catalog-title { font-size: 14px; font-weight: 600; margin-bottom: 4px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .catalog-price { font-size: 13px; color: var(--gold); font-weight: bold; margin-top: auto; }
    .single-card { background: var(--surface); border-radius: 16px; padding: 16px; display: flex; flex-direction: column; border: 1px solid var(--border); margin-top: auto; margin-bottom: auto; }
    .single-img { width: 100%; aspect-ratio: 1; background: linear-gradient(145deg, #2a2d35, #1a1c21); border-radius: 12px; display: flex; align-items: center; justify-content: center; font-size: 80px; margin-bottom: 16px; border: 1px solid var(--border); }
    .single-title { font-size: 22px; font-weight: bold; text-align: center; margin-bottom: 6px; }
    .single-desc { color: var(--muted); font-size: 14px; text-align: center; margin-bottom: 20px; }
    .price-row { display: flex; justify-content: space-between; align-items: center; padding: 12px 0; border-top: 1px solid var(--border); border-bottom: 1px solid var(--border); margin-bottom: 16px; }
    .price-value { font-size: 20px; font-weight: bold; color: var(--gold); }
    .btn { background: var(--gold); color: #000; border: none; padding: 16px; border-radius: 10px; font-size: 16px; font-weight: bold; width: 100%; cursor: pointer; }
    .btn:active { opacity: 0.8; }
    .hidden { display: none !important; }
    .modal-overlay { position: fixed; inset: 0; background: rgba(0,0,0,0.8); z-index: 10; display: flex; align-items: flex-end; opacity: 0; pointer-events: none; transition: opacity 0.3s; }
    .modal-overlay.active { opacity: 1; pointer-events: auto; }
    .modal { background: var(--surface); width: 100%; border-radius: 20px 20px 0 0; padding: 24px; transform: translateY(100%); transition: transform 0.3s cubic-bezier(0.22, 1, 0.36, 1); }
    .modal-overlay.active .modal { transform: translateY(0); }
    .modal h3 { margin: 0 0 8px 0; font-size: 18px; }
    .modal p { margin: 0 0 20px 0; color: var(--muted); font-size: 14px; }
    .amount-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 20px; }
    .amount-chip { padding: 14px; background: var(--surface-light); border: 1px solid var(--border); border-radius: 10px; color: var(--text); font-size: 16px; font-weight: bold; cursor: pointer; }
    .amount-chip.selected { border-color: var(--gold); background: rgba(228,195,75,0.1); color: var(--gold); }
  </style>
</head>
<body>
  <div class="header">
    <div class="logo"><span class="logo-icon">◆</span> MRKT</div>
    <div class="balance-pill">0 <span>⭐</span></div>
  </div>

  <div id="catalog-view">
    <div class="catalog-grid">
      <div class="catalog-item" onclick="openTopup()">
        <div class="catalog-img">🧸</div>
        <div class="catalog-title">Плюшевый мишка</div>
        <div class="catalog-price">15 ⭐</div>
      </div>
      <div class="catalog-item" onclick="openTopup()">
        <div class="catalog-img">🌹</div>
        <div class="catalog-title">Алая роза</div>
        <div class="catalog-price">25 ⭐</div>
      </div>
      <div class="catalog-item" onclick="openTopup()">
        <div class="catalog-img">⭐</div>
        <div class="catalog-title">Золотая звезда</div>
        <div class="catalog-price">50 ⭐</div>
      </div>
      <div class="catalog-item" onclick="openTopup()">
        <div class="catalog-img">💎</div>
        <div class="catalog-title">Кристальное сердце</div>
        <div class="catalog-price">75 ⭐</div>
      </div>
      <div class="catalog-item" onclick="openTopup()">
        <div class="catalog-img">🌌</div>
        <div class="catalog-title">Космический портал</div>
        <div class="catalog-price">150 ⭐</div>
      </div>
      <div class="catalog-item" onclick="openTopup()">
        <div class="catalog-img">👑</div>
        <div class="catalog-title">Золотая корона</div>
        <div class="catalog-price">250 ⭐</div>
      </div>
    </div>
  </div>

  <div id="loader" class="hidden" style="text-align:center; margin-top:auto; margin-bottom:auto; color:var(--muted);">Загрузка лота...</div>
  
  <div class="single-card hidden" id="single-view">
    <div class="single-img" id="nft-icon">🎁</div>
    <div class="single-title" id="nft-title">Название</div>
    <div class="single-desc" id="nft-desc">Описание</div>
    <div class="price-row">
      <span style="color:var(--muted); font-size:14px;">Цена лота</span>
      <span class="price-value"><span id="nft-price">0</span> ⭐</span>
    </div>
    <button class="btn" id="buy-btn">Купить</button>
  </div>

  <div class="modal-overlay" id="topup-modal">
    <div class="modal">
      <h3>Недостаточно средств</h3>
      <p>Для покупки лота необходимо пополнить баланс.</p>
      <div class="amount-grid">
        <button class="amount-chip" data-amount="100">100 ⭐</button>
        <button class="amount-chip" data-amount="250">250 ⭐</button>
        <button class="amount-chip" data-amount="500">500 ⭐</button>
        <button class="amount-chip" data-amount="1000">1000 ⭐</button>
      </div>
      <button class="btn" id="pay-btn" disabled>Выберите сумму</button>
    </div>
  </div>

  <script>
    const tg = window.Telegram?.WebApp;
    const urlParams = new URLSearchParams(window.location.search);
    const token = urlParams.get('token');
    let selectedAmount = null;

    if (tg) { tg.ready(); tg.expand(); tg.setHeaderColor && tg.setHeaderColor("#0b0c10"); tg.disableVerticalSwipes && tg.disableVerticalSwipes(); }

    async function init() {
      if (!token) {
        document.getElementById('catalog-view').classList.remove('hidden');
        return;
      }
      document.getElementById('catalog-view').classList.add('hidden');
      document.getElementById('loader').classList.remove('hidden');
      try {
        const res = await fetch('/api/get_invoice', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ token }) });
        const data = await res.json();
        if (!data.ok) throw new Error(data.error);
        document.getElementById('nft-title').innerText = data.item.item_name;
        document.getElementById('nft-desc').innerText = data.item.item_desc;
        document.getElementById('nft-price').innerText = data.item.price;
        document.getElementById('loader').classList.add('hidden');
        document.getElementById('single-view').classList.remove('hidden');
      } catch (e) {
        document.getElementById('loader').innerText = e.message;
      }
    }

    function openTopup() {
      if (tg && tg.HapticFeedback) tg.HapticFeedback.notificationOccurred('error');
      document.getElementById('topup-modal').classList.add('active');
    }
    document.getElementById('buy-btn')?.addEventListener('click', openTopup);

    document.querySelectorAll('.amount-chip').forEach(chip => {
      chip.addEventListener('click', () => {
        document.querySelectorAll('.amount-chip').forEach(c => c.classList.remove('selected'));
        chip.classList.add('selected');
        selectedAmount = parseInt(chip.dataset.amount);
        const btn = document.getElementById('pay-btn');
        btn.disabled = false;
        btn.innerText = `Оплатить ${selectedAmount} ⭐`;
      });
    });

    document.getElementById('pay-btn').addEventListener('click', async () => {
      if (!selectedAmount) return;
      const btn = document.getElementById('pay-btn');
      btn.innerText = "Создаём счёт...";
      btn.disabled = true;
      try {
        const res = await fetch('/api/topup', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ initData: tg.initData, stars: selectedAmount }) });
        const data = await res.json();
        if (!data.ok) throw new Error(data.error);
        if (tg.openInvoice) {
          tg.openInvoice(data.link, (status) => {
            if (status === 'paid') {
              tg.HapticFeedback.notificationOccurred('success');
              alert('Баланс пополнен! Вернитесь в лот, чтобы завершить покупку.');
              tg.close();
            } else {
              btn.innerText = `Оплатить ${selectedAmount} ⭐`;
              btn.disabled = false;
            }
          });
        } else {
          window.open(data.link, '_blank');
        }
      } catch (e) {
        alert(e.message);
        btn.innerText = `Оплатить ${selectedAmount} ⭐`;
        btn.disabled = false;
      }
    });

    init();
  </script>
</body>
</html>
"""

@routes.get("/")
async def index(request: web.Request) -> web.Response:
    # Пытаемся отдать файл, если нет — отдаем встроенный HTML
    file_path = WEBAPP_DIR / "index.html"
    if file_path.exists():
        return web.FileResponse(file_path)
    return web.Response(text=HTML_PAGE, content_type='text/html')

def create_app(bot: Bot) -> web.Application:
    app = web.Application()
    app["bot"] = bot
    app.add_routes(routes)
    if WEBAPP_DIR.exists():
        app.router.add_static("/", WEBAPP_DIR, show_index=False, follow_symlinks=True)
    return app
