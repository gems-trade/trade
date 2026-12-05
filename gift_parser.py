"""Fetch and parse public Telegram collectible gift pages."""

import asyncio
import html
import re
from html.parser import HTMLParser
from urllib.parse import urlparse

import aiohttp


class GiftImportError(ValueError):
    pass


class _PageText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip_depth += 1
        elif tag in ("br", "p", "div", "li", "tr", "h1", "h2"):
            self.parts.append(" ")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self.skip_depth:
            self.skip_depth -= 1
        elif tag in ("p", "div", "li", "tr", "h1", "h2"):
            self.parts.append(" ")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)


def _display_name(slug: str) -> str:
    base = re.sub(r"-\d+$", "", slug)
    base = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", base)
    return re.sub(r"\s+", " ", base).strip() or "Telegram Gift"


def _meta_content(source: str, key: str) -> str:
    patterns = (
        rf'<meta[^>]+property=["\']og:{re.escape(key)}["\'][^>]+content=["\']([^"\']+)["\']',
        rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:{re.escape(key)}["\']',
    )
    for pattern in patterns:
        match = re.search(pattern, source, re.IGNORECASE)
        if match:
            return html.unescape(match.group(1)).strip()
    return ""


def _field(text: str, label: str, next_labels: str) -> str:
    match = re.search(
        rf"\b{label}\s*(?:\|\s*)?(.+?)(?=\s+(?:{next_labels})\b|$)",
        text,
        re.IGNORECASE,
    )
    return match.group(1).strip(" |:-") if match else ""


def _split_rarity(value: str) -> tuple[str, str]:
    match = re.search(r"\s+(\d+(?:\.\d+)?)\s*%\s*$", value)
    if not match:
        return value.strip(), ""
    return value[:match.start()].strip(), f"{match.group(1)}%"


def parse_gift_page(source: str, gift_slug: str, gift_url: str) -> dict:
    parser = _PageText()
    parser.feed(source)
    text = re.sub(r"\s+", " ", " ".join(parser.parts)).strip()

    number_match = re.search(r"-(\d+)$", gift_slug)
    if not number_match:
        raise GiftImportError("В ссылке не найден номер NFT.")
    number = int(number_match.group(1))

    model_raw = _field(text, "Model", r"Backdrop|Symbol|Quantity|This|Don.t|View")
    backdrop_raw = _field(text, "Backdrop", r"Symbol|Quantity|This|Don.t|View")
    symbol_raw = _field(text, "Symbol", r"Quantity|This|Don.t|View")
    owner = _field(text, "Owner", r"Model|Backdrop|Symbol|Quantity|This|Don.t|View")

    model_name, model_rarity = _split_rarity(model_raw)
    backdrop_name, backdrop_rarity = _split_rarity(backdrop_raw)
    symbol_name, symbol_rarity = _split_rarity(symbol_raw)

    image_url = _meta_content(source, "image")
    if not image_url:
        image_url = f"https://nft.fragment.com/gift/{gift_slug.lower()}.large.jpg"

    name = _display_name(gift_slug)
    og_title = _meta_content(source, "title")
    if og_title:
        cleaned = re.sub(r"^(Telegram:\s*)?", "", og_title, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*#\d+\s*$", "", cleaned).strip()
        if cleaned and not cleaned.lower().startswith("collectible"):
            name = cleaned

    if not model_name and not backdrop_name and not symbol_name:
        raise GiftImportError(
            "Telegram открыл ссылку, но не вернул атрибуты NFT. Попробуй позже."
        )

    return {
        "gift_slug": gift_slug,
        "gift_url": gift_url,
        "name": name,
        "number": number,
        "image_url": image_url,
        "owner": owner,
        "model_name": model_name,
        "model_rarity": model_rarity,
        "backdrop_name": backdrop_name,
        "backdrop_rarity": backdrop_rarity,
        "symbol_name": symbol_name,
        "symbol_rarity": symbol_rarity,
    }


def normalize_gift_url(raw_url: str) -> tuple[str, str]:
    parsed = urlparse(raw_url.strip())
    if parsed.scheme != "https" or parsed.netloc.lower() not in ("t.me", "www.t.me"):
        raise GiftImportError("Нужна публичная ссылка вида https://t.me/nft/Name-123.")
    parts = [part for part in parsed.path.split("/") if part]
    if len(parts) != 2 or parts[0].lower() != "nft":
        raise GiftImportError("Ссылка должна вести на NFT: https://t.me/nft/Name-123.")
    slug = parts[1]
    if not re.fullmatch(r"[A-Za-z0-9]+(?:[A-Za-z0-9-]*[A-Za-z0-9])?-\d+", slug):
        raise GiftImportError("Не удалось распознать название и номер NFT в ссылке.")
    canonical_url = f"https://t.me/nft/{slug}"
    return slug, canonical_url


async def fetch_gift(raw_url: str) -> dict:
    gift_slug, gift_url = normalize_gift_url(raw_url)
    timeout = aiohttp.ClientTimeout(total=15, connect=8)
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; MRKTBot/1.0)",
        "Accept": "text/html,application/xhtml+xml",
    }
    try:
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get(gift_url, allow_redirects=True) as response:
                if response.status != 200:
                    raise GiftImportError(
                        f"Telegram вернул HTTP {response.status}. Проверь ссылку."
                    )
                source = await response.text(errors="replace")
    except asyncio.TimeoutError as exc:
        raise GiftImportError("Telegram не ответил вовремя. Попробуй ещё раз.") from exc
    except aiohttp.ClientError as exc:
        raise GiftImportError("Не удалось получить страницу NFT от Telegram.") from exc

    return parse_gift_page(source, gift_slug, gift_url)
