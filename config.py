"""
Central configuration for the New Token Risk Dashboard.
All constants, API URLs and thresholds live here so the rest
of the codebase never hardcodes magic values.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# --- Flask ---
FLASK_SECRET_KEY = os.environ.get("FLASK_SECRET_KEY", "dev-secret-key-change-me")
FLASK_DEBUG = os.environ.get("FLASK_DEBUG", "True") == "True"
FLASK_PORT = int(os.environ.get("FLASK_PORT", "5000"))

# --- Database ---
DATABASE_PATH = os.path.join(os.path.dirname(__file__), "risk_dashboard.db")
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")

# --- External APIs ---
DEXSCREENER_TOKEN_PROFILES_URL = "https://api.dexscreener.com/token-profiles/latest/v1"
DEXSCREENER_TOKEN_PAIRS_URL = "https://api.dexscreener.com/tokens/v1"
GOPLUS_TOKEN_SECURITY_URL = "https://api.gopluslabs.io/api/v1/token_security"
GOPLUS_API_KEY = os.environ.get("GOPLUS_API_KEY", "")

REQUEST_TIMEOUT_SECONDS = 10

# --- Demo / sample data mode ---
# When the real APIs are unavailable (rate limits, network issues, live demo),
# set USE_SAMPLE_DATA=True to run the app on a small built-in dataset.
USE_SAMPLE_DATA = os.environ.get("USE_SAMPLE_DATA", "False") == "True"

# --- Risk scoring limits ---
MAX_CONTRACT_RISK = 50
MAX_MARKET_RISK = 30
MAX_DISTRIBUTION_RISK = 20
MAX_TOTAL_RISK = 100

# --- Risk level thresholds (inclusive lower bound) ---
RISK_LEVEL_LOW = "Low Technical Risk"
RISK_LEVEL_MEDIUM = "Medium Technical Risk"
RISK_LEVEL_HIGH = "High Technical Risk"
RISK_LEVEL_CRITICAL = "Critical Technical Risk"

# --- Supported chains (mapped to DEX Screener chainId values) ---
SUPPORTED_CHAINS = ["ethereum", "bsc", "solana", "base", "polygon", "arbitrum"]

# --- GoPlus Security uses numeric chain ids for EVM chains ---
# Chains not listed here (e.g. solana) simply get "Not available" security data.
GOPLUS_CHAIN_IDS = {
    "ethereum": "1",
    "bsc": "56",
    "polygon": "137",
    "arbitrum": "42161",
    "base": "8453",
}

# --- How many newly listed tokens to pull per refresh ---
MAX_TOKENS_PER_REFRESH = 30
