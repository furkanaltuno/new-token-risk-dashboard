"""
All database access for the New Token Risk Dashboard lives here.
Every function runs plain, parameterized SQL against SQLite - no ORM.
"""

import sqlite3

import config


def get_connection():
    """Open a new SQLite connection with row access by column name."""
    connection = sqlite3.connect(config.DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def init_db():
    """Create all tables from schema.sql if they do not exist yet."""
    connection = get_connection()
    with open(config.SCHEMA_PATH, "r", encoding="utf-8") as schema_file:
        connection.executescript(schema_file.read())
    connection.commit()
    connection.close()


# ---------------------------------------------------------------------------
# tokens
# ---------------------------------------------------------------------------

def get_or_create_token(chain_id, token_address, pair_address, name, symbol, first_seen_at):
    """Insert a new token or return the id of an existing one (UNIQUE chain_id + token_address)."""
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT id FROM tokens WHERE chain_id = ? AND token_address = ?",
        (chain_id, token_address),
    )
    existing_row = cursor.fetchone()

    if existing_row:
        token_id = existing_row["id"]
        cursor.execute(
            "UPDATE tokens SET name = ?, symbol = ?, pair_address = ? WHERE id = ?",
            (name, symbol, pair_address, token_id),
        )
    else:
        cursor.execute(
            """INSERT INTO tokens (chain_id, token_address, pair_address, name, symbol, first_seen_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (chain_id, token_address, pair_address, name, symbol, first_seen_at),
        )
        token_id = cursor.lastrowid

    connection.commit()
    connection.close()
    return token_id


def get_token_by_id(token_id):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT * FROM tokens WHERE id = ?", (token_id,))
    row = cursor.fetchone()
    connection.close()
    return row


def get_distinct_chains():
    """Used to populate the network filter dropdown on the dashboard."""
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute("SELECT DISTINCT chain_id FROM tokens ORDER BY chain_id")
    rows = cursor.fetchall()
    connection.close()
    return [row["chain_id"] for row in rows]


# ---------------------------------------------------------------------------
# market_snapshots
# ---------------------------------------------------------------------------

def insert_market_snapshot(token_id, market_data):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        """INSERT INTO market_snapshots
           (token_id, price_usd, liquidity_usd, volume_24h, buys_24h, sells_24h,
            price_change_24h, token_age_minutes)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            token_id,
            market_data.get("price_usd"),
            market_data.get("liquidity_usd"),
            market_data.get("volume_24h"),
            market_data.get("buys_24h"),
            market_data.get("sells_24h"),
            market_data.get("price_change_24h"),
            market_data.get("token_age_minutes"),
        ),
    )
    connection.commit()
    snapshot_id = cursor.lastrowid
    connection.close()
    return snapshot_id


def prune_old_snapshots(token_id, keep_latest=20):
    """Keep only the most recent snapshots per token so the table does not grow forever."""
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        """DELETE FROM market_snapshots
           WHERE token_id = ?
           AND id NOT IN (
               SELECT id FROM market_snapshots
               WHERE token_id = ?
               ORDER BY recorded_at DESC
               LIMIT ?
           )""",
        (token_id, token_id, keep_latest),
    )
    connection.commit()
    connection.close()


def get_latest_market_snapshot(token_id):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        """SELECT * FROM market_snapshots
           WHERE token_id = ?
           ORDER BY recorded_at DESC
           LIMIT 1""",
        (token_id,),
    )
    row = cursor.fetchone()
    connection.close()
    return row


# ---------------------------------------------------------------------------
# security_checks / risk_flags / security_data
# ---------------------------------------------------------------------------

def insert_security_check(token_id, contract_risk, market_risk, distribution_risk, total_risk_score, risk_level):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        """INSERT INTO security_checks
           (token_id, contract_risk, market_risk, distribution_risk, total_risk_score, risk_level)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (token_id, contract_risk, market_risk, distribution_risk, total_risk_score, risk_level),
    )
    connection.commit()
    check_id = cursor.lastrowid
    connection.close()
    return check_id


def insert_risk_flags(security_check_id, flags):
    """flags is a list of dicts: {category, flag_name, description, score_effect}."""
    connection = get_connection()
    cursor = connection.cursor()
    for flag in flags:
        cursor.execute(
            """INSERT INTO risk_flags (security_check_id, category, flag_name, description, score_effect)
               VALUES (?, ?, ?, ?, ?)""",
            (security_check_id, flag["category"], flag["flag_name"], flag["description"], flag["score_effect"]),
        )
    connection.commit()
    connection.close()


def insert_security_data(security_check_id, raw_security):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        """INSERT INTO security_data
           (security_check_id, is_honeypot, is_mintable, buy_tax, sell_tax, is_transfer_pausable,
            is_blacklisted, hidden_owner, owner_address, creator_percent, top_holders_percent,
            holder_count, is_open_source, is_proxy, trading_restrictions)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            security_check_id,
            raw_security.get("is_honeypot"),
            raw_security.get("is_mintable"),
            raw_security.get("buy_tax"),
            raw_security.get("sell_tax"),
            raw_security.get("is_transfer_pausable"),
            raw_security.get("is_blacklisted"),
            raw_security.get("hidden_owner"),
            raw_security.get("owner_address"),
            raw_security.get("creator_percent"),
            raw_security.get("top_holders_percent"),
            raw_security.get("holder_count"),
            raw_security.get("is_open_source"),
            raw_security.get("is_proxy"),
            raw_security.get("trading_restrictions"),
        ),
    )
    connection.commit()
    connection.close()


def get_latest_security_check(token_id):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        """SELECT * FROM security_checks
           WHERE token_id = ?
           ORDER BY checked_at DESC
           LIMIT 1""",
        (token_id,),
    )
    row = cursor.fetchone()
    connection.close()
    return row


def get_risk_flags(security_check_id):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        "SELECT * FROM risk_flags WHERE security_check_id = ? ORDER BY score_effect DESC",
        (security_check_id,),
    )
    rows = cursor.fetchall()
    connection.close()
    return rows


def get_security_data(security_check_id):
    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        "SELECT * FROM security_data WHERE security_check_id = ?",
        (security_check_id,),
    )
    row = cursor.fetchone()
    connection.close()
    return row


# ---------------------------------------------------------------------------
# Dashboard queries (joins across tables)
# ---------------------------------------------------------------------------

def get_dashboard_tokens(network=None, risk_level=None, min_liquidity=None, search=None, sort_by="newest"):
    """
    Returns one row per token with its latest market snapshot and latest
    security check joined together. Uses INNER JOIN because a token only
    appears on the dashboard once it has been fully analyzed.
    """
    connection = get_connection()
    cursor = connection.cursor()

    query = """
        SELECT
            t.id AS token_id, t.chain_id, t.name, t.symbol, t.token_address,
            t.pair_address, t.first_seen_at,
            ms.price_usd, ms.liquidity_usd, ms.volume_24h, ms.buys_24h, ms.sells_24h,
            ms.price_change_24h, ms.token_age_minutes,
            sc.contract_risk, sc.market_risk, sc.distribution_risk,
            sc.total_risk_score, sc.risk_level, sc.checked_at
        FROM tokens t
        INNER JOIN (
            SELECT token_id, MAX(recorded_at) AS latest_time
            FROM market_snapshots
            GROUP BY token_id
        ) latest_snap ON latest_snap.token_id = t.id
        INNER JOIN market_snapshots ms
            ON ms.token_id = latest_snap.token_id AND ms.recorded_at = latest_snap.latest_time
        INNER JOIN (
            SELECT token_id, MAX(checked_at) AS latest_check
            FROM security_checks
            GROUP BY token_id
        ) latest_check ON latest_check.token_id = t.id
        INNER JOIN security_checks sc
            ON sc.token_id = latest_check.token_id AND sc.checked_at = latest_check.latest_check
        WHERE 1 = 1
    """
    params = []

    if network:
        query += " AND t.chain_id = ?"
        params.append(network)

    if risk_level:
        query += " AND sc.risk_level = ?"
        params.append(risk_level)

    if min_liquidity:
        query += " AND ms.liquidity_usd >= ?"
        params.append(min_liquidity)

    if search:
        query += " AND (t.name LIKE ? OR t.symbol LIKE ?)"
        search_term = f"%{search}%"
        params.extend([search_term, search_term])

    sort_options = {
        "newest": " ORDER BY t.first_seen_at DESC",
        "highest_risk": " ORDER BY sc.total_risk_score DESC",
        "lowest_risk": " ORDER BY sc.total_risk_score ASC",
        "highest_liquidity": " ORDER BY ms.liquidity_usd DESC",
        "highest_volume": " ORDER BY ms.volume_24h DESC",
    }
    query += sort_options.get(sort_by, sort_options["newest"])

    cursor.execute(query, params)
    rows = cursor.fetchall()
    connection.close()
    return rows


def get_dashboard_stats():
    """Counts tokens per risk level using GROUP BY + COUNT for the summary cards."""
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT sc.risk_level, COUNT(*) AS total
        FROM security_checks sc
        INNER JOIN (
            SELECT token_id, MAX(checked_at) AS latest_check
            FROM security_checks
            GROUP BY token_id
        ) latest_check
            ON latest_check.token_id = sc.token_id AND latest_check.latest_check = sc.checked_at
        GROUP BY sc.risk_level
        """
    )
    counts_by_level = {row["risk_level"]: row["total"] for row in cursor.fetchall()}

    cursor.execute("SELECT COUNT(*) AS total FROM tokens")
    total_tokens = cursor.fetchone()["total"]

    cursor.execute("SELECT MAX(checked_at) AS last_updated FROM security_checks")
    last_updated = cursor.fetchone()["last_updated"]

    connection.close()
    return {
        "total_tokens": total_tokens,
        "low_risk": counts_by_level.get(config.RISK_LEVEL_LOW, 0),
        "medium_risk": counts_by_level.get(config.RISK_LEVEL_MEDIUM, 0),
        "high_risk": counts_by_level.get(config.RISK_LEVEL_HIGH, 0),
        "critical_risk": counts_by_level.get(config.RISK_LEVEL_CRITICAL, 0),
        "last_updated": last_updated,
    }


def get_analysis_history(token_search=None, risk_level=None, date_from=None, date_to=None):
    """
    Returns every past security check (not just the latest) so the same
    token can appear multiple times if it was analyzed more than once.
    """
    connection = get_connection()
    cursor = connection.cursor()

    query = """
        SELECT
            t.name, t.symbol, t.chain_id, t.id AS token_id,
            sc.checked_at, sc.total_risk_score, sc.risk_level,
            ms.liquidity_usd, ms.volume_24h
        FROM security_checks sc
        INNER JOIN tokens t ON t.id = sc.token_id
        LEFT JOIN market_snapshots ms
            ON ms.token_id = sc.token_id
            AND ms.recorded_at = (
                SELECT MAX(recorded_at) FROM market_snapshots
                WHERE token_id = sc.token_id AND recorded_at <= sc.checked_at
            )
        WHERE 1 = 1
    """
    params = []

    if token_search:
        query += " AND (t.name LIKE ? OR t.symbol LIKE ?)"
        search_term = f"%{token_search}%"
        params.extend([search_term, search_term])

    if risk_level:
        query += " AND sc.risk_level = ?"
        params.append(risk_level)

    if date_from:
        query += " AND DATE(sc.checked_at) >= DATE(?)"
        params.append(date_from)

    if date_to:
        query += " AND DATE(sc.checked_at) <= DATE(?)"
        params.append(date_to)

    query += " ORDER BY sc.checked_at DESC"

    cursor.execute(query, params)
    rows = cursor.fetchall()
    connection.close()
    return rows


def get_history_summary(token_search=None, risk_level=None, date_from=None, date_to=None):
    """Aggregate stats (AVG/MAX/MIN) for the currently filtered history view."""
    connection = get_connection()
    cursor = connection.cursor()

    query = """
        SELECT
            COUNT(*) AS total_checks,
            AVG(sc.total_risk_score) AS avg_score,
            MAX(sc.total_risk_score) AS max_score,
            MIN(sc.total_risk_score) AS min_score
        FROM security_checks sc
        INNER JOIN tokens t ON t.id = sc.token_id
        WHERE 1 = 1
    """
    params = []

    if token_search:
        query += " AND (t.name LIKE ? OR t.symbol LIKE ?)"
        search_term = f"%{token_search}%"
        params.extend([search_term, search_term])

    if risk_level:
        query += " AND sc.risk_level = ?"
        params.append(risk_level)

    if date_from:
        query += " AND DATE(sc.checked_at) >= DATE(?)"
        params.append(date_from)

    if date_to:
        query += " AND DATE(sc.checked_at) <= DATE(?)"
        params.append(date_to)

    cursor.execute(query, params)
    row = cursor.fetchone()
    connection.close()
    return row
