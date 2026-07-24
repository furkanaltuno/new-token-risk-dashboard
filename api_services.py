"""
All outbound HTTP calls to DEX Screener and GoPlus Security live here.
Every call is wrapped in try/except with a timeout so a slow or broken
third-party API never crashes the whole application.
"""

from datetime import datetime, timezone

import requests

import config


class ApiError(Exception):
    """Raised when an external API call fails in a way the caller should know about."""


def fetch_latest_token_profiles():
    """
    Calls DEX Screener's latest token profiles endpoint.
    Returns a list of raw profile dicts (chainId, tokenAddress, ...).
    """
    try:
        response = requests.get(config.DEXSCREENER_TOKEN_PROFILES_URL, timeout=config.REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list):
            return []
        return data
    except requests.exceptions.RequestException as error:
        raise ApiError(f"Could not reach DEX Screener token profiles endpoint: {error}")
    except ValueError as error:
        raise ApiError(f"DEX Screener returned invalid JSON: {error}")


def fetch_pairs_for_token(chain_id, token_address):
    """
    Calls DEX Screener's pairs endpoint for one token and returns the
    trading pair with the highest liquidity (the most relevant pair).
    """
    url = f"{config.DEXSCREENER_TOKEN_PAIRS_URL}/{chain_id}/{token_address}"
    try:
        response = requests.get(url, timeout=config.REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        pairs = response.json()
        if not isinstance(pairs, list) or len(pairs) == 0:
            return None
        return max(pairs, key=lambda pair: _safe_float(pair.get("liquidity", {}).get("usd")))
    except requests.exceptions.RequestException as error:
        raise ApiError(f"Could not reach DEX Screener pairs endpoint: {error}")
    except ValueError as error:
        raise ApiError(f"DEX Screener returned invalid JSON: {error}")


def extract_market_data(pair):
    """Converts a raw DEX Screener pair object into the flat dict our app uses everywhere."""
    if not pair:
        return _empty_market_data()

    price_change = pair.get("priceChange", {}) or {}
    liquidity = pair.get("liquidity", {}) or {}
    volume = pair.get("volume", {}) or {}
    transactions = pair.get("txns", {}).get("h24", {}) or {}
    base_token = pair.get("baseToken", {}) or {}

    return {
        "name": base_token.get("name", "Unknown"),
        "symbol": base_token.get("symbol", "UNKNOWN"),
        "token_address": base_token.get("address", ""),
        "pair_address": pair.get("pairAddress", ""),
        "chain_id": pair.get("chainId", "unknown"),
        "dexscreener_url": pair.get("url", ""),
        "price_usd": _safe_float(pair.get("priceUsd")),
        "liquidity_usd": _safe_float(liquidity.get("usd")),
        "volume_24h": _safe_float(volume.get("h24")),
        "buys_24h": _safe_int(transactions.get("buys")),
        "sells_24h": _safe_int(transactions.get("sells")),
        "price_change_24h": _safe_float(price_change.get("h24")),
        "token_age_minutes": _calculate_token_age_minutes(pair.get("pairCreatedAt")),
        "pair_created_at": pair.get("pairCreatedAt"),
    }


def fetch_security_data(chain_id, token_address):
    """
    Calls GoPlus Security's token_security endpoint.
    Missing fields never raise - they simply come back as None and are
    displayed as "Not available" by the templates.
    """
    chain_numeric_id = config.GOPLUS_CHAIN_IDS.get(chain_id)
    if not chain_numeric_id:
        return _empty_security_data()

    url = f"{config.GOPLUS_TOKEN_SECURITY_URL}/{chain_numeric_id}"
    params = {"contract_addresses": token_address}
    headers = {}
    if config.GOPLUS_API_KEY:
        headers["Authorization"] = config.GOPLUS_API_KEY

    try:
        response = requests.get(url, params=params, headers=headers, timeout=config.REQUEST_TIMEOUT_SECONDS)
        response.raise_for_status()
        payload = response.json()
    except requests.exceptions.RequestException:
        return _empty_security_data()
    except ValueError:
        return _empty_security_data()

    result_map = payload.get("result", {}) or {}
    token_result = result_map.get(token_address.lower())
    if not token_result:
        return _empty_security_data()

    return _extract_security_data(token_result)


def _extract_security_data(raw):
    """Maps GoPlus raw JSON fields to the flat dict used by the risk calculator."""
    holders = raw.get("holders", []) or []
    top_holders_percent = _sum_top_holder_percent(holders)

    return {
        "is_honeypot": raw.get("is_honeypot"),
        "is_mintable": raw.get("is_mintable"),
        "buy_tax": raw.get("buy_tax"),
        "sell_tax": raw.get("sell_tax"),
        "is_transfer_pausable": raw.get("transfer_pausable"),
        "is_blacklisted": raw.get("is_blacklisted"),
        "hidden_owner": raw.get("hidden_owner"),
        "owner_address": raw.get("owner_address") or None,
        "creator_percent": _safe_float(raw.get("creator_percent")) * 100 if raw.get("creator_percent") else None,
        "top_holders_percent": top_holders_percent,
        "holder_count": _safe_int(raw.get("holder_count")),
        "is_open_source": raw.get("is_open_source"),
        "is_proxy": raw.get("is_proxy"),
        "trading_restrictions": _describe_trading_restrictions(raw),
    }


def _sum_top_holder_percent(holders):
    if not holders:
        return None
    total = 0.0
    for holder in holders:
        total += _safe_float(holder.get("percent")) * 100
    return round(total, 2)


def _describe_trading_restrictions(raw):
    restrictions = []
    if str(raw.get("cannot_sell_all")) == "1":
        restrictions.append("Cannot sell all tokens")
    if str(raw.get("trading_cooldown")) == "1":
        restrictions.append("Trading cooldown enabled")
    if str(raw.get("is_anti_whale")) == "1":
        restrictions.append("Anti-whale limits enabled")
    return ", ".join(restrictions) if restrictions else None


def _calculate_token_age_minutes(pair_created_at_ms):
    if not pair_created_at_ms:
        return None
    created_time = datetime.fromtimestamp(pair_created_at_ms / 1000, tz=timezone.utc)
    age_seconds = (datetime.now(timezone.utc) - created_time).total_seconds()
    return max(age_seconds / 60, 0)


def _safe_float(value):
    try:
        if value is None:
            return 0.0
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _safe_int(value):
    try:
        if value is None:
            return 0
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _empty_market_data():
    return {
        "name": "Unknown",
        "symbol": "UNKNOWN",
        "token_address": "",
        "pair_address": "",
        "chain_id": "unknown",
        "dexscreener_url": "",
        "price_usd": 0.0,
        "liquidity_usd": 0.0,
        "volume_24h": 0.0,
        "buys_24h": 0,
        "sells_24h": 0,
        "price_change_24h": 0.0,
        "token_age_minutes": None,
        "pair_created_at": None,
    }


def _empty_security_data():
    return {
        "is_honeypot": None,
        "is_mintable": None,
        "buy_tax": None,
        "sell_tax": None,
        "is_transfer_pausable": None,
        "is_blacklisted": None,
        "hidden_owner": None,
        "owner_address": None,
        "creator_percent": None,
        "top_holders_percent": None,
        "holder_count": None,
        "is_open_source": None,
        "is_proxy": None,
        "trading_restrictions": None,
    }


# ---------------------------------------------------------------------------
# Sample / demo data (used when config.USE_SAMPLE_DATA is True)
# ---------------------------------------------------------------------------

def get_sample_tokens():
    """
    Returns a small built-in dataset of 10 tokens covering every risk level,
    so the app can be demoed live without depending on the real APIs.
    """
    samples = [
        {"name": "SafeMoonPup", "symbol": "SMPUP", "chain_id": "ethereum", "liquidity_usd": 185000,
         "volume_24h": 92000, "buys_24h": 340, "sells_24h": 210, "price_change_24h": 12.5,
         "token_age_minutes": 4200, "price_usd": 0.0042,
         "is_honeypot": "0", "is_mintable": "0", "buy_tax": 0.01, "sell_tax": 0.01,
         "is_transfer_pausable": "0", "is_blacklisted": "0", "hidden_owner": "0",
         "creator_percent": 3.2, "top_holders_percent": 22.0, "holder_count": 1840,
         "is_open_source": "1", "is_proxy": "0"},

        {"name": "SolarDoge", "symbol": "SLRDG", "chain_id": "bsc", "liquidity_usd": 41000,
         "volume_24h": 15500, "buys_24h": 120, "sells_24h": 95, "price_change_24h": 34.0,
         "token_age_minutes": 1800, "price_usd": 0.00081,
         "is_honeypot": "0", "is_mintable": "0", "buy_tax": 0.04, "sell_tax": 0.06,
         "is_transfer_pausable": "0", "is_blacklisted": "0", "hidden_owner": "0",
         "creator_percent": 8.5, "top_holders_percent": 38.0, "holder_count": 410,
         "is_open_source": "1", "is_proxy": "0"},

        {"name": "MoonYield", "symbol": "MYLD", "chain_id": "ethereum", "liquidity_usd": 8200,
         "volume_24h": 3100, "buys_24h": 40, "sells_24h": 65, "price_change_24h": 120.0,
         "token_age_minutes": 620, "price_usd": 0.15,
         "is_honeypot": "0", "is_mintable": "1", "buy_tax": 0.03, "sell_tax": 0.12,
         "is_transfer_pausable": "0", "is_blacklisted": "0", "hidden_owner": "0",
         "creator_percent": 14.0, "top_holders_percent": 55.0, "holder_count": 95,
         "is_open_source": "1", "is_proxy": "0"},

        {"name": "QuickFlip", "symbol": "QFLP", "chain_id": "base", "liquidity_usd": 3200,
         "volume_24h": 1800, "buys_24h": 22, "sells_24h": 48, "price_change_24h": 410.0,
         "token_age_minutes": 18, "price_usd": 0.0000032,
         "is_honeypot": "0", "is_mintable": "1", "buy_tax": 0.02, "sell_tax": 0.18,
         "is_transfer_pausable": "1", "is_blacklisted": "0", "hidden_owner": "0",
         "creator_percent": 25.0, "top_holders_percent": 72.0, "holder_count": 38,
         "is_open_source": "1", "is_proxy": "0"},

        {"name": "RugFreeInu", "symbol": "RFINU", "chain_id": "bsc", "liquidity_usd": 62000,
         "volume_24h": 28000, "buys_24h": 210, "sells_24h": 180, "price_change_24h": 8.0,
         "token_age_minutes": 9600, "price_usd": 0.0000091,
         "is_honeypot": "0", "is_mintable": "0", "buy_tax": 0.05, "sell_tax": 0.05,
         "is_transfer_pausable": "0", "is_blacklisted": "0", "hidden_owner": "0",
         "creator_percent": 5.0, "top_holders_percent": 30.0, "holder_count": 2100,
         "is_open_source": "1", "is_proxy": "0"},

        {"name": "HoneyTrap", "symbol": "HTRAP", "chain_id": "ethereum", "liquidity_usd": 2100,
         "volume_24h": 400, "buys_24h": 55, "sells_24h": 2, "price_change_24h": 890.0,
         "token_age_minutes": 12, "price_usd": 0.00000012,
         "is_honeypot": "1", "is_mintable": "1", "buy_tax": 0.08, "sell_tax": 0.45,
         "is_transfer_pausable": "1", "is_blacklisted": "1", "hidden_owner": "1",
         "creator_percent": 41.0, "top_holders_percent": 88.0, "holder_count": 27,
         "is_open_source": "0", "is_proxy": "1"},

        {"name": "ArbGem", "symbol": "ARBG", "chain_id": "arbitrum", "liquidity_usd": 17500,
         "volume_24h": 9400, "buys_24h": 88, "sells_24h": 70, "price_change_24h": 22.0,
         "token_age_minutes": 2700, "price_usd": 0.033,
         "is_honeypot": "0", "is_mintable": "0", "buy_tax": 0.01, "sell_tax": 0.01,
         "is_transfer_pausable": "0", "is_blacklisted": "0", "hidden_owner": "0",
         "creator_percent": 6.5, "top_holders_percent": 41.0, "holder_count": 560,
         "is_open_source": "1", "is_proxy": "0"},

        {"name": "PolyPhantom", "symbol": "PPHT", "chain_id": "polygon", "liquidity_usd": 4400,
         "volume_24h": 2200, "buys_24h": 30, "sells_24h": 52, "price_change_24h": 65.0,
         "token_age_minutes": 240, "price_usd": 0.0071,
         "is_honeypot": "0", "is_mintable": "1", "buy_tax": 0.06, "sell_tax": 0.14,
         "is_transfer_pausable": "0", "is_blacklisted": "1", "hidden_owner": "0",
         "creator_percent": 18.0, "top_holders_percent": 60.0, "holder_count": 140,
         "is_open_source": "1", "is_proxy": "1"},

        {"name": "SolPupper", "symbol": "SPUP", "chain_id": "solana", "liquidity_usd": 95000,
         "volume_24h": 51000, "buys_24h": 400, "sells_24h": 320, "price_change_24h": 15.0,
         "token_age_minutes": 5400, "price_usd": 0.0021,
         "is_honeypot": None, "is_mintable": None, "buy_tax": None, "sell_tax": None,
         "is_transfer_pausable": None, "is_blacklisted": None, "hidden_owner": None,
         "creator_percent": None, "top_holders_percent": None, "holder_count": None,
         "is_open_source": None, "is_proxy": None},

        {"name": "DarkPool", "symbol": "DPOOL", "chain_id": "ethereum", "liquidity_usd": 1200,
         "volume_24h": 150, "buys_24h": 12, "sells_24h": 30, "price_change_24h": 340.0,
         "token_age_minutes": 9, "price_usd": 0.00000004,
         "is_honeypot": "1", "is_mintable": "1", "buy_tax": 0.10, "sell_tax": 0.30,
         "is_transfer_pausable": "1", "is_blacklisted": "1", "hidden_owner": "1",
         "creator_percent": 55.0, "top_holders_percent": 91.0, "holder_count": 14,
         "is_open_source": "0", "is_proxy": "1"},
    ]

    sample_tokens = []
    for index, sample in enumerate(samples):
        token_address = f"0xSAMPLE{index:03d}TOKEN0000000000000000000000000000"
        pair_address = f"0xSAMPLE{index:03d}PAIR00000000000000000000000000000"
        market_data = {
            "name": sample["name"],
            "symbol": sample["symbol"],
            "token_address": token_address,
            "pair_address": pair_address,
            "chain_id": sample["chain_id"],
            "dexscreener_url": f"https://dexscreener.com/{sample['chain_id']}/{pair_address}",
            "price_usd": sample["price_usd"],
            "liquidity_usd": sample["liquidity_usd"],
            "volume_24h": sample["volume_24h"],
            "buys_24h": sample["buys_24h"],
            "sells_24h": sample["sells_24h"],
            "price_change_24h": sample["price_change_24h"],
            "token_age_minutes": sample["token_age_minutes"],
            "pair_created_at": None,
        }
        security_data = {
            "is_honeypot": sample["is_honeypot"],
            "is_mintable": sample["is_mintable"],
            "buy_tax": sample["buy_tax"],
            "sell_tax": sample["sell_tax"],
            "is_transfer_pausable": sample["is_transfer_pausable"],
            "is_blacklisted": sample["is_blacklisted"],
            "hidden_owner": sample["hidden_owner"],
            "owner_address": None,
            "creator_percent": sample["creator_percent"],
            "top_holders_percent": sample["top_holders_percent"],
            "holder_count": sample["holder_count"],
            "is_open_source": sample["is_open_source"],
            "is_proxy": sample["is_proxy"],
            "trading_restrictions": None,
        }
        sample_tokens.append({"market_data": market_data, "security_data": security_data})

    return sample_tokens
