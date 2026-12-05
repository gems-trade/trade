import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _get_int_list(raw: str) -> list[int]:
    if not raw:
        return []
    return [int(x.strip()) for x in raw.split(",") if x.strip()]


BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
if not BOT_TOKEN:
    raise RuntimeError(
        "BOT_TOKEN is not set. Copy .env.example to .env and fill in your bot token."
    )

# Public base URL of the Mini App (must be HTTPS in production, e.g. behind nginx/Caddy).
# For local testing you can use a tunneling tool (ngrok, cloudflared) and paste the https URL here.
WEBAPP_URL: str = os.getenv("WEBAPP_URL", "https://trade-production-eb8a18cb.up.railway.app")

# Host/port the built-in aiohttp server binds to (put behind a reverse proxy with TLS on a VPS).
# Platforms like Railway/Render inject a PORT env var and expect the app to listen on it,
# so PORT takes priority over WEB_SERVER_PORT when both are present.
WEB_SERVER_HOST: str = os.getenv("WEB_SERVER_HOST", "0.0.0.0")
WEB_SERVER_PORT: int = int(os.getenv("PORT", os.getenv("WEB_SERVER_PORT", "8080")))

DB_PATH: str = os.getenv("DB_PATH", str(BASE_DIR / "data" / "tunnel_market.db"))

ADMIN_IDS: list[int] = _get_int_list(os.getenv("ADMIN_IDS", ""))

# Shop / brand name shown in bot messages
SHOP_NAME: str = os.getenv("SHOP_NAME", "MRKT")

# Optional: link to a Telegram channel/chat, shown as a second button under /start
COMMUNITY_URL: str = os.getenv("COMMUNITY_URL", "")
