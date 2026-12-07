# Hackathon Alert System

An automated, zero-cost Python pipeline that monitors major hackathon platforms (**Devfolio**, **Unstop**, **MLH**, **Smart India Hackathon**, **Hack2skill**) and configurable college/university portals, normalizes and deduplicates opportunities in **SQLite**, and delivers scheduled **Telegram** alerts every 24 hours via **GitHub Actions**.

---

## Problem Statement

Engineering students frequently miss hackathons because announcements are scattered across multiple platforms and college portals, with overlapping listings and tight registration deadlines. Paid alert services or hosted automation platforms (Zapier/Make) add unnecessary cost and vendor lock-in for a task that can run cleanly on scheduled open-source infrastructure.

## Solution

Hackathon Alert System implements a modular scraping, normalization, deduplication, and notification pipeline that runs entirely on **GitHub Actions** at zero hosting cost:

1. **Platform & Portal Scrapers:** Dedicated scrapers per platform (`src/scrapers/`) plus a configurable generic scraper driven by `sources.json` for college websites.
2. **Normalization & Deduplication:** Standardizes dates, URLs, and titles (`src/services/normalizer.py`, `src/services/deduplicator.py`) so cross-posted hackathons are not alerted twice.
3. **Ephemeral-Runner Persistence:** Stores state in `data/hackathons.db` (SQLite) and exports `data/hackathons.json`, committing updated state back to the repository after each scheduled GitHub Actions run (`[skip ci]`) and uploading 30-day backup artifacts.
4. **Controlled Telegram Delivery:** Supports both daily digest mode and individual alert mode with configurable `MAX_ALERTS_PER_RUN` rate limiting.

---

## Features

- **Multi-Platform Discovery:** Built-in scrapers for `devfolio`, `unstop`, `mlh`, `sih`, `hack2skill`, and generic HTML portals configured in `sources.json`.
- **Cross-Platform Deduplication:** Detects duplicate events across platforms before persisting or sending notifications.
- **SQLite Storage + JSON Export:** Local ACID-compliant SQLite database (`data/hackathons.db`) with structured JSON snapshots (`data/hackathons.json`).
- **Telegram Digest & Dry-Run Modes:** Send a single combined digest (`--digest`), individual alerts (`--individual`), or test safely without dispatching messages (`--dry-run`).
- **Scheduled 24-Hour Automation:** Runs daily at `03:30 UTC` (`09:00 IST`) via `.github/workflows/daily.yml`, running `pytest` before every live scan.
- **Fixture-Backed Unit Tests:** 28 automated `pytest` tests covering database operations, deduplication, normalization, scrapers (using saved HTML/JSON fixtures), and Telegram delivery.

---

## Technology Stack

- **Language:** Python 3.12+
- **Scraping & HTTP:** `requests` / `beautifulsoup4` (modular scraper base class)
- **Storage:** SQLite (`sqlite3`) + JSON export
- **Notifications:** Telegram Bot API
- **Testing:** `pytest` with HTML/JSON test fixtures
- **Automation & CI:** GitHub Actions (cron schedule + manual `workflow_dispatch`)

---

## Architecture

```mermaid
flowchart TD
    Cron["GitHub Actions Cron (Daily 03:30 UTC)"] --> Tests["Run pytest Suite (28 Tests)"]
    Tests --> Scrapers["Platform Scrapers (Devfolio, Unstop, MLH, SIH, Hack2skill, Generic)"]
    Scrapers --> Norm["Normalizer & Date Parser"]
    Norm --> Dedup["Deduplicator"]
    Dedup --> DB["SQLite Database (data/hackathons.db)"]
    DB --> Export["JSON Snapshot (data/hackathons.json)"]
    DB --> TG["Telegram Bot Service (Digest / Individual Alerts)"]
    DB --> Persist["Git Commit State [skip ci] + 30-Day Artifact Backup"]
```

---

## Project Structure

```text
hackathon-alert-system/
├── .github/workflows/
│   └── daily.yml                     # Daily cron scan, pytest gate, SQLite state commit
├── data/
│   ├── hackathons.db                 # Persisted SQLite state
│   └── hackathons.json               # Structured JSON export
├── src/
│   ├── database/
│   │   ├── db.py                     # SQLite persistence & query layer
│   │   └── models.py                 # Hackathon dataclass / schema
│   ├── scrapers/
│   │   ├── base.py                   # Abstract scraper interface
│   │   ├── devfolio.py
│   │   ├── unstop.py
│   │   ├── mlh.py
│   │   ├── sih.py
│   │   ├── hack2skill.py
│   │   └── generic.py                # Configurable college/university portal scraper
│   ├── services/
│   │   ├── normalizer.py             # Field cleaning & standardization
│   │   ├── deduplicator.py           # Cross-source duplicate filtering
│   │   └── telegram.py               # Telegram Bot API client (digest & individual modes)
│   └── utils/
│       ├── date_parser.py
│       └── logger.py
├── tests/
│   ├── fixtures/                     # Sample HTML/JSON payloads per platform
│   ├── test_database.py
│   ├── test_deduplication.py
│   ├── test_normalizer.py
│   ├── test_scrapers.py
│   └── test_telegram.py
├── .env.example
├── config.py
├── main.py                           # CLI entrypoint
├── pytest.ini
├── requirements.txt
├── sources.json                      # Configurable target sources & college portals
├── LICENSE
└── README.md
```

---

## Installation

```bash
git clone https://github.com/ceccoder/hackathon-alert-system.git
cd hackathon-alert-system
python -m venv .venv
# Windows: .\.venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```

---

## Configuration

Copy `.env.example` to `.env` for local runs, or add repository secrets (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`) in GitHub Settings → Secrets and variables → Actions.

| Variable | Default | Description |
|---|---|---|
| `TELEGRAM_BOT_TOKEN` | *(required for live alerts)* | Bot token from `@BotFather` |
| `TELEGRAM_CHAT_ID` | *(required for live alerts)* | Target Telegram user, group, or channel chat ID |
| `TELEGRAM_ENABLE_NOTIFICATIONS` | `false` | Set `true` to send live messages (`false` = dry-run) |
| `TELEGRAM_DIGEST_MODE` | `true` | `true` for combined digest; `false` for per-hackathon alerts |
| `MAX_ALERTS_PER_RUN` | `10` | Caps messages dispatched per scan |
| `SCRAPE_TIMEOUT` | `25` | HTTP request timeout in seconds |
| `DATABASE_PATH` | `data/hackathons.db` | SQLite database file path |
| `LOG_LEVEL` | `INFO` | Application log level |

---

## Usage Examples

```bash
# Dry run (scrape, deduplicate, store in SQLite without sending Telegram alerts)
python main.py --dry-run

# Run a single platform scraper
python main.py --platform mlh --dry-run

# Verify Telegram bot credentials
python main.py --test-telegram

# Display database statistics
python main.py --stats

# Export stored records to data/hackathons.json
python main.py --export-json

# Run full automated test suite
python -m pytest -v
```

---

## Deployment & Automation

The workflow in `.github/workflows/daily.yml` runs automatically every day at `03:30 UTC` (`09:00 IST`) and supports manual runs via **Actions → Run workflow** with toggles for `dry_run`, `digest_mode`, and `test_send`.

**Design Trade-Off (SQLite on Ephemeral Runners):** Because GitHub Actions runners are stateless, committing `data/hackathons.db` and `data/hackathons.json` with `[skip ci]` avoids running an external cloud database while maintaining deduplication state across daily runs.

---

## Current Project Status

- **Production / Active:** Actively running daily via GitHub Actions, with all 28 unit tests passing (`pytest`).

---

## Future Improvements

- Add optional RSS/Atom feed output alongside `data/hackathons.json` for web consumption.
- Add retry/backoff telemetry and scraper health reporting when a platform changes its HTML/API structure.
- Move persistent state storage to GitHub Releases or a lightweight external store if repository commit history grows large over multi-year operation.

---

## Contributing

To add a new college/university portal, add an entry to `sources.json` and include a sample HTML fixture under `tests/fixtures/`. Run `python -m pytest` before opening a pull request.

---

## License

This project is licensed under the [MIT License](LICENSE).
