"""Crowd sentiment per asset from AssetFeed: how public posts read.

Optional (ASSETFEED_API_KEY). Shown in the digest as information only; it does
not feed the composite sentiment score, the LLM context or any signal.
"""

import os

import requests

from src.utils.logging_config import get_logger

logger = get_logger("assetfeed")

URL = "https://api.assetfeed.com/api/v2/get_market_index"
DEFAULT_SYMBOLS = "etf:SPY,etf:QQQ,crypto:BTC"


class AssetFeedFetcher:
    def __init__(self, api_key: str, symbols: str | None = None):
        self.api_key = api_key
        symbols = symbols or os.getenv("ASSETFEED_SYMBOLS") or DEFAULT_SYMBOLS
        self.symbols = [tuple(item.strip().split(":", 1)) for item in symbols.split(",") if ":" in item]

    def get_crowd_sentiment(self) -> tuple[list[dict], str | None]:
        """Return (rows, note). Assets without data are left out; never raises."""
        rows = []
        for asset_class, symbol in self.symbols:
            try:
                resp = requests.get(
                    URL,
                    params={"class": asset_class, "identifier": symbol, "days": 7},
                    headers={"Authorization": f"Bearer {self.api_key}"},
                    timeout=10,
                    allow_redirects=False,
                )
                if resp.status_code in (401, 403):
                    return rows, "AssetFeed API key rejected"
                if resp.status_code in (402, 429):
                    return rows, "AssetFeed request limit used up"
                if resp.status_code != 200:
                    continue
                data = resp.json()["data"]
                if data.get("insufficient_data") or not data.get("current"):
                    continue
                rows.append({
                    "symbol": symbol,
                    "value": round(float(data["current"]["value"])),
                    "label": str(data["current"]["label"]),
                    "as_of": str(data.get("as_of") or ""),
                })
            except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as e:
                logger.warning(f"Crowd sentiment for {symbol} failed: {type(e).__name__}")
        return rows, None
