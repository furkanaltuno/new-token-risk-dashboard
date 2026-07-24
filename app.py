"""
Flask routes for the New Token Risk Dashboard.
This file wires the database, the API services and the risk calculator
together and renders the HTML templates. No business logic lives here
beyond simple request/response handling.
"""

from datetime import datetime, timezone

from flask import Flask, flash, redirect, render_template, request, url_for

import api_services
import config
import database
import risk_calculator

app = Flask(__name__)
app.secret_key = config.FLASK_SECRET_KEY

RISK_LEVELS = [
    config.RISK_LEVEL_LOW,
    config.RISK_LEVEL_MEDIUM,
    config.RISK_LEVEL_HIGH,
    config.RISK_LEVEL_CRITICAL,
]

RISK_LEVEL_CSS_CLASSES = {
    config.RISK_LEVEL_LOW: "risk-low",
    config.RISK_LEVEL_MEDIUM: "risk-medium",
    config.RISK_LEVEL_HIGH: "risk-high",
    config.RISK_LEVEL_CRITICAL: "risk-critical",
}


def format_currency(value):
    if value is None:
        return "Not available"
    if value >= 1000:
        return f"${value:,.0f}"
    return f"${value:,.2f}"


def format_price(value):
    if value is None:
        return "Not available"
    if value == 0:
        return "$0.00"
    if value < 0.01:
        return f"${value:.8f}"
    return f"${value:,.4f}"


def format_age(minutes):
    if minutes is None:
        return "Not available"
    minutes = int(minutes)
    if minutes < 60:
        return f"{minutes} min"
    if minutes < 1440:
        hours = minutes // 60
        return f"{hours}h {minutes % 60}m"
    days = minutes // 1440
    hours = (minutes % 1440) // 60
    return f"{days}d {hours}h"


def format_percent(value):
    if value is None:
        return "Not available"
    return f"{value:.1f}%"


def risk_css_class(risk_level):
    return RISK_LEVEL_CSS_CLASSES.get(risk_level, "risk-unknown")


def format_flag_value(value):
    if value is None:
        return "Not available"
    if str(value).strip() in ("1", "true", "True"):
        return "Yes"
    if str(value).strip() in ("0", "false", "False"):
        return "No"
    return str(value)


app.jinja_env.filters["currency"] = format_currency
app.jinja_env.filters["price"] = format_price
app.jinja_env.filters["age"] = format_age
app.jinja_env.filters["percent"] = format_percent
app.jinja_env.filters["risk_class"] = risk_css_class
app.jinja_env.filters["flag_value"] = format_flag_value


@app.route("/")
def dashboard():
    network = request.args.get("network") or None
    risk_level = request.args.get("risk_level") or None
    min_liquidity = request.args.get("min_liquidity") or None
    search = request.args.get("search") or None
    sort_by = request.args.get("sort") or "newest"

    min_liquidity_value = float(min_liquidity) if min_liquidity else None

    tokens = database.get_dashboard_tokens(
        network=network,
        risk_level=risk_level,
        min_liquidity=min_liquidity_value,
        search=search,
        sort_by=sort_by,
    )
    stats = database.get_dashboard_stats()
    chains = database.get_distinct_chains()

    return render_template(
        "dashboard.html",
        tokens=tokens,
        stats=stats,
        chains=chains,
        risk_levels=RISK_LEVELS,
        selected_network=network,
        selected_risk_level=risk_level,
        selected_min_liquidity=min_liquidity,
        selected_search=search or "",
        selected_sort=sort_by,
        use_sample_data=config.USE_SAMPLE_DATA,
    )


@app.route("/refresh", methods=["POST"])
def refresh():
    try:
        processed_count, errors = refresh_all_tokens()
        if processed_count == 0 and errors:
            flash("Could not refresh token data: " + errors[0], "error")
        else:
            flash(f"Refreshed data for {processed_count} token(s).", "success")
            if errors:
                flash(f"{len(errors)} token(s) were skipped due to errors.", "error")
    except api_services.ApiError as error:
        flash(f"Data refresh failed: {error}", "error")

    return redirect(url_for("dashboard"))


@app.route("/token/<int:token_id>")
def token_detail(token_id):
    token = database.get_token_by_id(token_id)
    if token is None:
        return render_template("error.html", message="Token not found."), 404

    market_snapshot = database.get_latest_market_snapshot(token_id)
    security_check = database.get_latest_security_check(token_id)
    risk_flags = []
    security_data = None

    if security_check is not None:
        risk_flags = database.get_risk_flags(security_check["id"])
        security_data = database.get_security_data(security_check["id"])

    return render_template(
        "token_detail.html",
        token=token,
        market=market_snapshot,
        check=security_check,
        flags=risk_flags,
        security=security_data,
    )


@app.route("/history")
def history():
    token_search = request.args.get("token") or None
    risk_level = request.args.get("risk_level") or None
    date_from = request.args.get("date_from") or None
    date_to = request.args.get("date_to") or None

    rows = database.get_analysis_history(
        token_search=token_search,
        risk_level=risk_level,
        date_from=date_from,
        date_to=date_to,
    )
    summary = database.get_history_summary(
        token_search=token_search,
        risk_level=risk_level,
        date_from=date_from,
        date_to=date_to,
    )

    return render_template(
        "history.html",
        rows=rows,
        summary=summary,
        risk_levels=RISK_LEVELS,
        selected_token=token_search or "",
        selected_risk_level=risk_level,
        selected_date_from=date_from or "",
        selected_date_to=date_to or "",
    )


@app.route("/about")
def about():
    return render_template("about.html")


@app.errorhandler(404)
def handle_not_found(_error):
    return render_template("error.html", message="Page not found."), 404


@app.errorhandler(500)
def handle_server_error(_error):
    return render_template("error.html", message="An unexpected server error occurred."), 500


# ---------------------------------------------------------------------------
# Refresh pipeline: fetch data -> calculate risk -> save to database
# ---------------------------------------------------------------------------

def refresh_all_tokens():
    """Fetches token data (live or sample), scores it, and saves it. Returns (count, errors)."""
    if config.USE_SAMPLE_DATA:
        token_bundles = api_services.get_sample_tokens()
    else:
        token_bundles = fetch_live_token_bundles()

    processed_count = 0
    errors = []

    for bundle in token_bundles:
        try:
            save_token_analysis(bundle["market_data"], bundle["security_data"])
            processed_count += 1
        except Exception as error:
            errors.append(str(error))

    return processed_count, errors


def fetch_live_token_bundles():
    """Pulls newly listed tokens from DEX Screener and attaches GoPlus security data to each."""
    bundles = []
    profiles = api_services.fetch_latest_token_profiles()

    for profile in profiles[: config.MAX_TOKENS_PER_REFRESH]:
        chain_id = profile.get("chainId")
        token_address = profile.get("tokenAddress")
        if not chain_id or not token_address:
            continue

        pair = api_services.fetch_pairs_for_token(chain_id, token_address)
        if pair is None:
            continue

        market_data = api_services.extract_market_data(pair)
        security_data = api_services.fetch_security_data(chain_id, token_address)
        bundles.append({"market_data": market_data, "security_data": security_data})

    return bundles


def save_token_analysis(market_data, security_data):
    """Stores one token's market snapshot, risk score and reasons in the database."""
    first_seen_at = datetime.now(timezone.utc).isoformat()

    token_id = database.get_or_create_token(
        chain_id=market_data["chain_id"],
        token_address=market_data["token_address"],
        pair_address=market_data["pair_address"],
        name=market_data["name"],
        symbol=market_data["symbol"],
        first_seen_at=first_seen_at,
    )

    database.insert_market_snapshot(token_id, market_data)
    database.prune_old_snapshots(token_id)

    risk_result = risk_calculator.analyze_token_risk(market_data, security_data)

    check_id = database.insert_security_check(
        token_id,
        risk_result["contract_risk"],
        risk_result["market_risk"],
        risk_result["distribution_risk"],
        risk_result["total_risk_score"],
        risk_result["risk_level"],
    )

    database.insert_risk_flags(check_id, risk_result["flags"])
    database.insert_security_data(check_id, security_data)

    return token_id


if __name__ == "__main__":
    database.init_db()
    app.run(debug=config.FLASK_DEBUG, port=config.FLASK_PORT)
