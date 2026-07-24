# New Token Risk Dashboard

A web application that tracks newly listed tokens from DEX Screener and combines
their market data with GoPlus Security's smart-contract security data to produce
an explainable, rule-based **technical risk score** for each token.

> This application does **not** provide financial advice, and it never labels a
> token "safe to buy". It only classifies tokens into technical risk levels
> based on predefined rules: **Low / Medium / High / Critical Technical Risk**.

## Project Overview

New listings on decentralized exchanges are one of the riskiest corners of
crypto trading: contracts can be honeypots, taxes can be extreme, and a handful
of wallets can hold most of the supply. This project pulls real market and
security data for newly listed tokens and turns it into a single, explainable
risk score with clear reasons behind every point - so a user can understand
*why* a token looks risky instead of trusting a black-box number.

## Features

- Pulls newly listed tokens / trading pairs from the DEX Screener API
- Enriches each token with GoPlus Security smart-contract security data
- Calculates a transparent, rule-based risk score (Contract / Market / Distribution)
- Stores every market snapshot and security check in a relational SQLite database
- Dashboard with summary stats, filters, search and sorting
- Token detail page with the full data breakdown and risk reasons
- Analysis history page that keeps every past check for every token
- Built-in sample data mode for demos without live API access
- Graceful error handling - missing API fields never crash the app

## Technologies

- Python 3
- Flask (routing and templates)
- SQLite (database)
- Raw SQL executed directly through Python's `sqlite3` module (no ORM)
- HTML + CSS (server-rendered Jinja templates)
- A small amount of vanilla JavaScript (no frameworks)
- `requests` for HTTP calls to external APIs

## Project Architecture

The application follows a simple, flat script architecture instead of a
framework-heavy structure - it is intentionally easy to read top to bottom:

```
Browser  -->  Flask routes (app.py)  -->  database.py  -->  SQLite
                     |
                     +--> api_services.py  --> DEX Screener / GoPlus APIs
                     |
                     +--> risk_calculator.py (pure functions, no I/O)
```

- `app.py` only handles HTTP requests/responses and page rendering.
- `api_services.py` only talks to external APIs and normalizes their responses.
- `risk_calculator.py` only takes data in and returns a score out - no side effects.
- `database.py` is the single place where SQL is written and executed.

## Folder Structure

```
new-token-risk-dashboard/
│
├── app.py                 # Flask routes and the refresh pipeline
├── database.py             # All SQL queries (parameterized)
├── api_services.py         # DEX Screener + GoPlus API calls, sample data
├── risk_calculator.py      # Rule-based risk scoring functions
├── config.py                # URLs, thresholds and app settings
├── schema.sql               # Database table definitions
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
│
├── templates/
│   ├── base.html
│   ├── dashboard.html
│   ├── token_detail.html
│   ├── history.html
│   ├── about.html
│   └── error.html
│
└── static/
    ├── css/
    │   └── style.css
    └── js/
        └── dashboard.js
```

## Data Sources

| Source | Used for |
|---|---|
| [DEX Screener API](https://docs.dexscreener.com/api/reference) | New token profiles, trading pairs, price, liquidity, volume, buy/sell counts |
| [GoPlus Security API](https://docs.gopluslabs.io/) | Honeypot detection, taxes, mint/pause/blacklist flags, ownership and holder data |

Both are free public APIs. GoPlus supports an optional API key for higher rate
limits (see [Environment Variables](#environment-variables)); DEX Screener
requires no key.

## Database Schema

SQLite database with 5 tables and proper foreign key relationships:

**tokens** - one row per unique token/pair (`UNIQUE(chain_id, token_address)`)
| Column | Type |
|---|---|
| id | INTEGER PRIMARY KEY |
| chain_id | TEXT |
| token_address | TEXT |
| pair_address | TEXT |
| name | TEXT |
| symbol | TEXT |
| first_seen_at | TEXT |
| created_at | TEXT |

**market_snapshots** - one row per price/liquidity snapshot (FK -> tokens)
| Column | Type |
|---|---|
| id, token_id | INTEGER |
| price_usd, liquidity_usd, volume_24h | REAL |
| buys_24h, sells_24h | INTEGER |
| price_change_24h | REAL |
| token_age_minutes | INTEGER |
| recorded_at | TEXT |

**security_checks** - one row per risk analysis run (FK -> tokens)
| Column | Type |
|---|---|
| id, token_id | INTEGER |
| contract_risk, market_risk, distribution_risk, total_risk_score | INTEGER |
| risk_level | TEXT |
| checked_at | TEXT |

**risk_flags** - one row per triggered risk reason (FK -> security_checks)
| Column | Type |
|---|---|
| id, security_check_id | INTEGER |
| category, flag_name, description | TEXT |
| score_effect | INTEGER |

**security_data** - raw GoPlus fields used for a check (FK -> security_checks)
| Column | Type |
|---|---|
| id, security_check_id | INTEGER |
| is_honeypot, is_mintable, is_transfer_pausable, is_blacklisted, hidden_owner, is_open_source, is_proxy | TEXT |
| buy_tax, sell_tax, creator_percent, top_holders_percent | REAL |
| holder_count | INTEGER |
| owner_address, trading_restrictions | TEXT |

See [`schema.sql`](schema.sql) for the exact `CREATE TABLE` statements.

## SQL Concepts Used

This project intentionally uses raw SQL (via `sqlite3`, no ORM) to demonstrate:

- `CREATE TABLE` with `PRIMARY KEY`, `FOREIGN KEY` and `UNIQUE` constraints
- `INSERT`, `UPDATE`, `DELETE`
- `SELECT` with `WHERE`, `ORDER BY`, `LIMIT`
- `GROUP BY` with `COUNT`, `AVG`, `MAX`, `MIN`
- `INNER JOIN` and `LEFT JOIN`
- `DISTINCT`
- Date filtering with `DATE()`
- Parameterized queries (`?` placeholders) everywhere user input is involved, to prevent SQL injection

Examples can be found throughout [`database.py`](database.py), for instance
`get_dashboard_tokens()` (multi-table `INNER JOIN` with subqueries),
`get_dashboard_stats()` (`GROUP BY` + `COUNT`), and `get_history_summary()`
(`AVG` / `MAX` / `MIN`).

## Risk Scoring Methodology

The risk engine is entirely rule-based (no machine learning). Three
independent sub-scores are added together into a total score from 0 to 100.

**Contract Risk - max 50 points**
| Rule | Points |
|---|---|
| Honeypot detected | +40 |
| Token is mintable | +10 |
| Sell tax above 10% | +10 |
| Buy tax above 10% | +5 |
| Trading can be paused | +10 |
| Blacklist functionality exists | +10 |
| Hidden owner detected | +10 |
| Source code is not open source | +5 |
| Proxy contract detected | +5 |

**Market Risk - max 30 points**
| Rule | Points |
|---|---|
| Liquidity below $5,000 | +20 |
| Liquidity between $5,000 and $20,000 | +10 |
| Token age below 30 minutes | +5 |
| 24h volume is extremely low | +5 |
| Price increase above 300% | +5 |
| Sell count significantly higher than buy count | +5 |

**Distribution Risk - max 20 points**
| Rule | Points |
|---|---|
| Creator owns more than 20% of supply | +15 |
| Top holders own more than 70% of supply | +15 |
| Holder count below 50 | +5 |

**Risk levels**
| Score | Level |
|---|---|
| 0-24 | Low Technical Risk |
| 25-49 | Medium Technical Risk |
| 50-74 | High Technical Risk |
| 75-100 | Critical Technical Risk |

Every score is stored together with the list of reasons that produced it
(`risk_flags` table), so the UI can always show *why* a token got its score.

## Installation

1. Clone or download this repository, then move into the project folder:

```bash
cd new-token-risk-dashboard
```

2. Create and activate a virtual environment:

```bash
python -m venv venv
venv\Scripts\activate
```

3. Install dependencies:

```bash
pip install -r requirements.txt
```

## Environment Variables

Copy `.env.example` to `.env` and fill in the values you need:

```bash
copy .env.example .env
```

| Variable | Required | Description |
|---|---|---|
| `GOPLUS_API_KEY` | No | Optional GoPlus Security API key for higher rate limits. The app works without it. |
| `FLASK_SECRET_KEY` | Recommended | Secret key used for Flask's flash messages. Any random string works. |
| `FLASK_DEBUG` | No | `True`/`False`. Defaults to `True`. |
| `USE_SAMPLE_DATA` | No | Set to `True` to run the app on a built-in demo dataset instead of live APIs. |

## Running the Application

Initialize the database and start the development server:

```bash
python app.py
```

The app will be available at `http://127.0.0.1:5000`.

The database (`risk_dashboard.db`) and its tables are created automatically
the first time the app starts.

### Running in demo / sample data mode

If you want to demo the app without depending on live third-party APIs
(for example during an interview), set `USE_SAMPLE_DATA=True` in your `.env`
file, or run:

```bash
set USE_SAMPLE_DATA=True
python app.py
```

Then open the dashboard and click **Refresh Data** - it will load 10 built-in
demo tokens covering every risk level instead of calling the real APIs.

## Usage

1. Open the dashboard and click **Refresh Data** to pull the latest tokens.
2. Use the filters (network, risk level, minimum liquidity, search) and the
   sort dropdown to narrow down the token list.
3. Click **View Details** on any token to see its full market data, security
   data, risk breakdown and the list of triggered risk factors.
4. Visit **Analysis History** to see every past check for every token, with
   its own filters and summary statistics.
5. Visit **About & Methodology** to read the full scoring rules and disclaimer.

## Screenshots

Screenshots are not included in this repository yet. To add your own before
publishing to GitHub:

1. Run the app locally with `USE_SAMPLE_DATA=True` (see
   [Running in demo / sample data mode](#running-in-demo--sample-data-mode))
   so the tables are populated without needing live API access.
2. Click **Refresh Data**, then take a screenshot of each page below.
3. Save the images into the `docs/` folder using the exact filenames listed
   under each screenshot (the folder already exists with a placeholder file).
4. The images below will render automatically on GitHub once the files exist
   at those paths - no other changes needed.

**Dashboard** - summary stats, filters and the token table
`docs/dashboard.png`
![Dashboard screenshot](docs/dashboard.png)

**Token Detail** - full market data, security data and risk breakdown for one token
`docs/token_detail.png`
![Token detail screenshot](docs/token_detail.png)

**Analysis History** - past risk checks with filters and summary stats
`docs/history.png`
![Analysis history screenshot](docs/history.png)

**About & Methodology** - risk scoring rules and disclaimer
`docs/about.png`
![About page screenshot](docs/about.png)

## Limitations

- Risk scores are based on predefined rules and third-party API data; they
  are a technical heuristic, not a guarantee.
- GoPlus Security does not cover every blockchain network, so security data
  may be unavailable for some tokens.
- There is no scheduled background refresh in this version - data is only
  refreshed when the **Refresh Data** button is clicked.
- The app is designed for demonstration and learning purposes, not for
  production-scale token monitoring.

## Disclaimer

This application provides a technical risk classification based on
third-party API data and predefined rules. It does not provide financial
advice and cannot guarantee that a token is safe. It never labels a token as
"safe to buy" - only as **Low**, **Medium**, **High**, or **Critical
Technical Risk**. Always do your own research before making any financial
decision.

## Future Improvements

- Scheduled background refresh (e.g. a periodic job instead of a manual button)
- Price history charts on the token detail page
- Exporting analysis history to CSV
- Pagination for the dashboard and history tables
- Additional risk rules (e.g. LP lock status, contract verification age)

## Interview Explanation

> I developed a token risk monitoring dashboard using Python, Flask and SQL.
> The application collects newly listed token data from DEX Screener and
> combines it with smart-contract security indicators from GoPlus Security.
> It stores market snapshots and security checks in a relational SQLite
> database. The system calculates an explainable technical risk score using
> predefined contract, market and token-distribution rules. It does not
> execute trades or provide financial advice.
