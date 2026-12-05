"""
Validates Telegram Mini App `initData` strings per the official algorithm:
https://core.telegram.org/bots/webapps#validating-data-received-via-the-mini-app
"""

import hashlib
import hmac
import json
import time
from typing import Any, Optional
from urllib.parse import parse_qsl

from . import config

MAX_AUTH_AGE_SECONDS = 24 * 60 * 60  # reject init data older than 24h


def validate_init_data(init_data: str) -> Optional[dict[str, Any]]:
    """Returns the parsed `user` dict if init_data is authentic and fresh, else None."""
    if not init_data:
        return None

    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    except ValueError:
        return None

    data = dict(pairs)
    received_hash = data.pop("hash", None)
    if not received_hash:
        return None

    check_string = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))

    secret_key = hmac.new(b"WebAppData", config.BOT_TOKEN.encode(), hashlib.sha256).digest()
    computed_hash = hmac.new(secret_key, check_string.encode(), hashlib.sha256).hexdigest()

    if not hmac.compare_digest(computed_hash, received_hash):
        return None

    auth_date = data.get("auth_date")
    if auth_date is not None:
        try:
            if time.time() - int(auth_date) > MAX_AUTH_AGE_SECONDS:
                return None
        except ValueError:
            pass

    user_raw = data.get("user")
    if not user_raw:
        return None

    try:
        user = json.loads(user_raw)
    except json.JSONDecodeError:
        return None

    return user
