-- New Token Risk Dashboard - Database Schema
-- SQLite database with 5 core tables and proper foreign key relationships.

PRAGMA foreign_keys = ON;

-- Stores every distinct token/pair we have ever analyzed.
CREATE TABLE IF NOT EXISTS tokens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chain_id TEXT NOT NULL,
    token_address TEXT NOT NULL,
    pair_address TEXT,
    name TEXT,
    symbol TEXT,
    first_seen_at TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (chain_id, token_address)
);

-- Stores a market data snapshot every time a token is refreshed.
-- One token can have many snapshots over time (price history).
CREATE TABLE IF NOT EXISTS market_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_id INTEGER NOT NULL,
    price_usd REAL,
    liquidity_usd REAL,
    volume_24h REAL,
    buys_24h INTEGER,
    sells_24h INTEGER,
    price_change_24h REAL,
    token_age_minutes INTEGER,
    recorded_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (token_id) REFERENCES tokens (id)
);

-- Stores the result of one risk analysis run for a token.
CREATE TABLE IF NOT EXISTS security_checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_id INTEGER NOT NULL,
    contract_risk INTEGER NOT NULL,
    market_risk INTEGER NOT NULL,
    distribution_risk INTEGER NOT NULL,
    total_risk_score INTEGER NOT NULL,
    risk_level TEXT NOT NULL,
    checked_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (token_id) REFERENCES tokens (id)
);

-- Stores the individual reasons ("flags") that contributed to a risk score.
CREATE TABLE IF NOT EXISTS risk_flags (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    security_check_id INTEGER NOT NULL,
    category TEXT NOT NULL,
    flag_name TEXT NOT NULL,
    description TEXT NOT NULL,
    score_effect INTEGER NOT NULL,
    FOREIGN KEY (security_check_id) REFERENCES security_checks (id)
);

-- Stores the raw GoPlus Security fields used for a given check, kept
-- separate from security_checks so the scoring table stays clean.
CREATE TABLE IF NOT EXISTS security_data (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    security_check_id INTEGER NOT NULL,
    is_honeypot TEXT,
    is_mintable TEXT,
    buy_tax REAL,
    sell_tax REAL,
    is_transfer_pausable TEXT,
    is_blacklisted TEXT,
    hidden_owner TEXT,
    owner_address TEXT,
    creator_percent REAL,
    top_holders_percent REAL,
    holder_count INTEGER,
    is_open_source TEXT,
    is_proxy TEXT,
    trading_restrictions TEXT,
    FOREIGN KEY (security_check_id) REFERENCES security_checks (id)
);

CREATE INDEX IF NOT EXISTS idx_market_snapshots_token_id ON market_snapshots (token_id);
CREATE INDEX IF NOT EXISTS idx_security_checks_token_id ON security_checks (token_id);
CREATE INDEX IF NOT EXISTS idx_risk_flags_check_id ON risk_flags (security_check_id);
CREATE INDEX IF NOT EXISTS idx_security_data_check_id ON security_data (security_check_id);
