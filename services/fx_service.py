"""
Currency conversion helper (USD -> INR) with live exchange-rate lookup.

Uses the free public ExchangeRate-API open endpoint (`open.er-api.com`).
If the network is unavailable, safely falls back to a clearly labeled
reference rate so the application never crashes.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Tuple

import requests

from utils.config import DEFAULT_FX_FALLBACK_SOURCE, DEFAULT_USD_TO_INR_FALLBACK

logger = logging.getLogger(__name__)

FX_API_URL = "https://open.er-api.com/v6/latest/USD"


@dataclass
class ExchangeRateInfo:
    usd_to_inr: float
    source: str
    updated_at: str
    is_live: bool


def fetch_usd_to_inr(timeout: int = 8) -> ExchangeRateInfo:
    """Fetch the latest USD to INR exchange rate, or return labeled fallback."""
    now_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    try:
        resp = requests.get(FX_API_URL, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        inr = float(data.get("rates", {}).get("INR", 0))
        if inr <= 0:
            raise ValueError("Invalid INR rate in FX response.")
        api_time = data.get("time_last_update_utc", now_str)
        return ExchangeRateInfo(
            usd_to_inr=round(inr, 2),
            source="open.er-api.com (Live ExchangeRate-API)",
            updated_at=str(api_time),
            is_live=True,
        )
    except Exception as exc:
        logger.warning("FX API unavailable, using fallback rate: %s", exc)
        return ExchangeRateInfo(
            usd_to_inr=DEFAULT_USD_TO_INR_FALLBACK,
            source=DEFAULT_FX_FALLBACK_SOURCE,
            updated_at=now_str,
            is_live=False,
        )


def format_currency(amount_usd: float, currency: str, usd_to_inr: float, decimals: int = 2) -> str:
    """Format a USD amount into USD ($) or INR (₹) consistently."""
    if amount_usd is None:
        return "N/A"
    if currency == "INR":
        converted = float(amount_usd) * float(usd_to_inr)
        return f"₹{converted:,.{decimals}f}"
    return f"${float(amount_usd):,.{decimals}f}"


def convert_amount(amount_usd: float, currency: str, usd_to_inr: float) -> float:
    """Convert USD float value to selected display currency."""
    if currency == "INR":
        return float(amount_usd) * float(usd_to_inr)
    return float(amount_usd)


def currency_symbol(currency: str) -> str:
    return "₹" if currency == "INR" else "$"
