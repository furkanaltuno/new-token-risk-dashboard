"""
Rule-based, explainable risk scoring for the New Token Risk Dashboard.

No machine learning is used. Every function takes plain data in and
returns a plain score (and the list of reasons behind it) out, so the
whole scoring system can be read and explained line by line.
"""

import config


def _is_flag_true(value):
    """GoPlus returns flags as the strings '1'/'0', so normalize before checking."""
    if value is None:
        return False
    if isinstance(value, bool):
        return value
    return str(value).strip() == "1" or str(value).strip().lower() == "true"


def _to_number(value, default=0.0):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def calculate_contract_risk(security_data):
    """
    Contract Risk - maximum 50 points.
    security_data is a dict of raw GoPlus fields (values may be missing).
    Returns (score, flags) where flags is a list of reason dicts.
    """
    score = 0
    flags = []

    if _is_flag_true(security_data.get("is_honeypot")):
        score += 40
        flags.append(_make_flag("Contract Risk", "honeypot_detected",
                                 "Token contract is flagged as a honeypot", 40))

    if _is_flag_true(security_data.get("is_mintable")):
        score += 10
        flags.append(_make_flag("Contract Risk", "mintable",
                                 "Token contract allows new tokens to be minted", 10))

    sell_tax = _to_number(security_data.get("sell_tax")) * 100
    if sell_tax > 10:
        score += 10
        flags.append(_make_flag("Contract Risk", "high_sell_tax",
                                 f"Sell tax is above 10% ({sell_tax:.1f}%)", 10))

    buy_tax = _to_number(security_data.get("buy_tax")) * 100
    if buy_tax > 10:
        score += 5
        flags.append(_make_flag("Contract Risk", "high_buy_tax",
                                 f"Buy tax is above 10% ({buy_tax:.1f}%)", 5))

    if _is_flag_true(security_data.get("is_transfer_pausable")):
        score += 10
        flags.append(_make_flag("Contract Risk", "transfer_pausable",
                                 "Trading can be paused by the contract owner", 10))

    if _is_flag_true(security_data.get("is_blacklisted")):
        score += 10
        flags.append(_make_flag("Contract Risk", "blacklist_function",
                                 "Contract contains blacklist functionality", 10))

    if _is_flag_true(security_data.get("hidden_owner")):
        score += 10
        flags.append(_make_flag("Contract Risk", "hidden_owner",
                                 "Hidden contract owner detected", 10))

    if not _is_flag_true(security_data.get("is_open_source")) and security_data.get("is_open_source") is not None:
        score += 5
        flags.append(_make_flag("Contract Risk", "not_open_source",
                                 "Contract source code is not open source", 5))

    if _is_flag_true(security_data.get("is_proxy")):
        score += 5
        flags.append(_make_flag("Contract Risk", "proxy_contract",
                                 "Contract is a proxy contract (logic can be changed)", 5))

    score = min(score, config.MAX_CONTRACT_RISK)
    return score, flags


def calculate_market_risk(market_data):
    """
    Market Risk - maximum 30 points.
    market_data is a dict with liquidity_usd, volume_24h, token_age_minutes,
    price_change_24h, buys_24h, sells_24h.
    """
    score = 0
    flags = []

    liquidity = _to_number(market_data.get("liquidity_usd"))
    if liquidity < 5000:
        score += 20
        flags.append(_make_flag("Market Risk", "very_low_liquidity",
                                 f"Liquidity is below $5,000 (${liquidity:,.0f})", 20))
    elif liquidity < 20000:
        score += 10
        flags.append(_make_flag("Market Risk", "low_liquidity",
                                 f"Liquidity is between $5,000 and $20,000 (${liquidity:,.0f})", 10))

    token_age = _to_number(market_data.get("token_age_minutes"))
    if token_age < 30:
        score += 5
        flags.append(_make_flag("Market Risk", "very_new_token",
                                 f"Token age is below 30 minutes ({token_age:.0f} min)", 5))

    volume = _to_number(market_data.get("volume_24h"))
    if volume < 500:
        score += 5
        flags.append(_make_flag("Market Risk", "extremely_low_volume",
                                 f"24-hour trading volume is extremely low (${volume:,.0f})", 5))

    price_change = _to_number(market_data.get("price_change_24h"))
    if price_change > 300:
        score += 5
        flags.append(_make_flag("Market Risk", "extreme_price_increase",
                                 f"Price increased more than 300% ({price_change:.0f}%)", 5))

    buys = _to_number(market_data.get("buys_24h"))
    sells = _to_number(market_data.get("sells_24h"))
    if sells > 0 and buys > 0 and sells > buys * 1.5:
        score += 5
        flags.append(_make_flag("Market Risk", "sell_pressure",
                                 f"Sell count ({sells:.0f}) is significantly higher than buy count ({buys:.0f})", 5))

    score = min(score, config.MAX_MARKET_RISK)
    return score, flags


def calculate_distribution_risk(security_data):
    """
    Distribution Risk - maximum 20 points.
    Uses creator ownership %, top holder concentration % and holder count.
    """
    score = 0
    flags = []

    creator_percent = _to_number(security_data.get("creator_percent"))
    if creator_percent > 20:
        score += 15
        flags.append(_make_flag("Distribution Risk", "high_creator_ownership",
                                 f"Creator owns more than 20% of the total supply ({creator_percent:.1f}%)", 15))

    top_holders_percent = _to_number(security_data.get("top_holders_percent"))
    if top_holders_percent > 70:
        score += 15
        flags.append(_make_flag("Distribution Risk", "high_holder_concentration",
                                 f"Top holders own more than 70% of the total supply ({top_holders_percent:.1f}%)", 15))

    holder_count = _to_number(security_data.get("holder_count"))
    if 0 < holder_count < 50:
        score += 5
        flags.append(_make_flag("Distribution Risk", "low_holder_count",
                                 f"Holder count is below 50 ({holder_count:.0f})", 5))

    score = min(score, config.MAX_DISTRIBUTION_RISK)
    return score, flags


def calculate_total_risk(contract_risk, market_risk, distribution_risk):
    """Sums the three sub-scores and caps the result at MAX_TOTAL_RISK."""
    total = contract_risk + market_risk + distribution_risk
    return min(total, config.MAX_TOTAL_RISK)


def get_risk_level(total_score):
    """Maps a 0-100 score to one of the four risk level labels."""
    if total_score >= 75:
        return config.RISK_LEVEL_CRITICAL
    if total_score >= 50:
        return config.RISK_LEVEL_HIGH
    if total_score >= 25:
        return config.RISK_LEVEL_MEDIUM
    return config.RISK_LEVEL_LOW


def analyze_token_risk(market_data, security_data):
    """
    Runs the full risk pipeline for one token and returns everything the
    rest of the app needs: the three sub-scores, the total, the level and
    the list of human-readable reasons.
    """
    contract_risk, contract_flags = calculate_contract_risk(security_data)
    market_risk, market_flags = calculate_market_risk(market_data)
    distribution_risk, distribution_flags = calculate_distribution_risk(security_data)

    total_score = calculate_total_risk(contract_risk, market_risk, distribution_risk)
    risk_level = get_risk_level(total_score)
    all_flags = contract_flags + market_flags + distribution_flags

    return {
        "contract_risk": contract_risk,
        "market_risk": market_risk,
        "distribution_risk": distribution_risk,
        "total_risk_score": total_score,
        "risk_level": risk_level,
        "flags": all_flags,
    }


def _make_flag(category, flag_name, description, score_effect):
    return {
        "category": category,
        "flag_name": flag_name,
        "description": description,
        "score_effect": score_effect,
    }
