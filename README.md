# 🚀 Hackathon Alert System 2.0

> An automated, ₹0/month Hackathon Discovery & Alert System designed for engineering students. It monitors top platforms (Devfolio, Unstop, MLH, Smart India Hackathon, Hack2skill) and college/university portals, stores records in an ACID-compliant SQLite database, detects duplicates across websites, and delivers alerts to your Telegram chat or channel every 24 hours via GitHub Actions.

---

## 📑 Table of Contents

1. [What This Project Does](#1-what-this-project-does)
2. [How the Architecture Works](#2-how-the-architecture-works)
3. [Project File Structure](#3-project-file-structure)
4. [Local Setup Guide (Windows PowerShell)](#4-local-setup-guide-windows-powershell)
5. [Configuring Telegram Bot (@BotFather)](#5-configuring-telegram-bot-botfather)
6. [Running Locally & CLI Commands](#6-running-locally--cli-commands)
7. [Running Automated Tests](#7-running-automated-tests)
8. [Deploying to GitHub Actions (24/7 Automated Alerts)](#8-deploying-to-github-actions-247-automated-alerts)
9. [How SQLite Persistence Works (Solving Ephemeral Runners)](#9-how-sqlite-persistence-works-solving-ephemeral-runners)
10. [How to Add Another College or University Website](#10-how-to-add-another-college-or-university-website)
11. [Platform Status & Scraper Architecture](#11-platform-status--scraper-architecture)
12. [Troubleshooting Common Errors](#12-troubleshooting-common-errors)

---

## 1. What This Project Does

As college students, finding high-quality hackathons before deadlines close is stressful. Opportunities are scattered across Devfolio, Unstop, MLH, Government portals (SIH), and individual college websites.

**Hackathon Alert System 2.0** solves this completely:
- 🔍 **Scans Multiple Platforms Daily**: Discovers hackathons from Devfolio, Unstop, MLH, SIH, Hack2skill, and configured university websites.
- 🧹 **Normalizes & Enriches Data**: Extracts clean fields (title, organizer, deadline, dates, mode, location, prize pool, eligibility).
- 🧠 **Cross-Platform Deduplication**: Detects when the same hackathon is posted on multiple sites using normalized titles, token matching, and canonical URL matching.
- 🔄 **Change Detection**: If an event extends its deadline or increases its prize pool, the database updates automatically.
- 📱 **Instant Telegram Alerts**: Delivers notifications directly to your phone via Telegram (individual alerts or daily summary digests).
- 💰 **₹0/Month Cost**: Runs entirely on free GitHub Actions with SQLite persistence and the official free Telegram Bot API. No paid servers, no paid APIs, no Meta WhatsApp setup.

---

## 2. How the Architecture Works

```
                                  ┌────────────────────────┐
                                  │   GitHub Actions Cron  │
                                  │   (Daily at 09:00 IST) │
                                  └───────────┬────────────┘
                                              │
                                              ▼
                                       ┌──────────────┐
                                       │   main.py    │
                                       └──────┬───────┘
                                              │
                    ┌─────────────────────────┴────────────────────────┐
                    ▼                                                  ▼
     ┌───────────────────────────────┐                  ┌───────────────────────────────┐
     │      Platform Scrapers        │                  │      Generic Web Scraper      │
     │  (Devfolio, Unstop, MLH,      │                  │  (College / University sites  │
     │   SIH, Hack2skill)            │                  │   via Schema.org & JSON-LD)   │
     └──────────────┬────────────────┘                  └──────────────┬────────────────┘
                    │                                                  │
                    └─────────────────────────┬────────────────────────┘
                                              ▼
                               ┌─────────────────────────────┐
                               │  Data Cleaning & Normalizer │
                               │  (Strip UTMs, dates, mode)  │
                               └──────────────┬──────────────┘
                                              ▼
                               ┌─────────────────────────────┐
                               │    Composite Deduplicator   │
                               │  (URL, Title, Token Match)  │
                               └──────────────┬──────────────┘
                                              ▼
                               ┌─────────────────────────────┐
                               │       SQLite Database       │
                               │   (data/hackathons.db)      │
                               └──────────────┬──────────────┘
                                              │ (Unnotified Items)
                                              ▼
                               ┌─────────────────────────────┐
                               │    Telegram Bot Service     │
                               │  (HTML Formatted Messages)  │
                               └──────────────┬──────────────┘
                                              ▼
                               ┌─────────────────────────────┐
                               │     Student's Telegram      │
                               │      (Chat or Channel)      │
                               └─────────────────────────────┘
```

---

## 3. Project File Structure

```
hackathon-alert-system/
│
├── main.py                     # Command-line entry point & orchestrator
├── config.py                   # Central settings, environment variables & timeouts
├── sources.json                # Monitored platforms & university portals
├── requirements.txt            # Python dependencies (requests, bs4, pytest, etc.)
├── .env.example                # Example environment configuration
├── .gitignore                  # Git ignore rules (protects .env and temporary files)
├── README.md                   # Beginner-friendly guide
│
├── src/
│   ├── database/
│   │   ├── db.py               # SQLite connection manager, WAL mode, queries
│   │   └── models.py           # Hackathon dataclass & content hashing
│   │
│   ├── scrapers/
│   │   ├── base.py             # Base scraper with exponential backoff & retries
│   │   ├── devfolio.py         # Devfolio API + SSR hydration parser
│   │   ├── unstop.py           # Unstop public search API + HTML parser
│   │   ├── mlh.py              # Major League Hacking seasons parser
│   │   ├── sih.py              # Smart India Hackathon official portal parser
│   │   ├── hack2skill.py       # Hack2skill competitions parser
│   │   └── generic.py          # Extensible college/university parser
│   │
│   ├── services/
│   │   ├── normalizer.py       # URL canonicalizer, date & text sanitizer
│   │   ├── deduplicator.py     # Cross-platform fuzzy deduplication & change detector
│   │   └── telegram.py         # Telegram Bot API client, rate limiting, digests
│   │
│   └── utils/
│       ├── logger.py           # Structured console & file logging
│       └── date_parser.py      # Multi-format date & relative time parser
│
├── tests/
│   ├── fixtures/               # Offline HTML & JSON fixtures for reliable testing
│   ├── test_scrapers.py        # Scraper unit tests & error isolation
│   ├── test_database.py        # SQLite CRUD & integrity tests
│   ├── test_deduplication.py   # Multi-platform duplicate detection tests
│   ├── test_normalizer.py      # URL sanitization & date parsing tests
│   └── test_telegram.py        # Message formatting & retry tests
│
└── .github/
    └── workflows/
        └── daily.yml           # GitHub Actions daily schedule with SQLite state persistence
```

---

## 4. Local Setup Guide (Windows PowerShell)

Follow these exact steps in Windows PowerShell to set up and run the system on your machine:

### Step 1: Open PowerShell in the Project Directory

Open Windows PowerShell and navigate to the project directory:
```powershell
cd C:\Users\LENOVO\Downloads\hackathon-alert-system\hackathon-alert-system
```

### Step 2: Create a Virtual Environment

A virtual environment keeps the project's dependencies isolated:
```powershell
python -m venv .venv
```

### Step 3: Activate the Virtual Environment

```powershell
.\.venv\Scripts\Activate.ps1
```
*(If you see an execution policy error, run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` and then run the command again).*

### Step 4: Install Dependencies

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### Step 5: Create Your `.env` File

```powershell
Copy-Item .env.example .env
```

---

## 5. Configuring Telegram Bot (@BotFather)

Telegram provides a 100% free Bot API. Setting it up takes less than 2 minutes:

### 1. Create Your Telegram Bot
1. Open Telegram on your phone or desktop.
2. Search for **`@BotFather`** (verified account with a blue checkmark).
3. Send the command: `/newbot`
4. Follow the prompt to give your bot a name (e.g., `My College Hackathon Bot`).
5. Choose a username ending in `bot` (e.g., `my_college_hack_alert_bot`).
6. BotFather will reply with your **HTTP API Token**:
   `1234567890:ABCdefGhIJKlmNoPQRsTUVwxyZ`
   Copy this token.

### 2. Find Your Telegram Chat ID
1. Search for **`@userinfobot`** on Telegram and click **Start**.
2. It will reply with your unique numeric **`Id`** (e.g., `987654321`).
3. *(Alternative for Channels)*: If you want to send alerts to a Telegram Channel or Group:
   - Create a Telegram Channel.
   - Add your bot as an **Administrator** with permission to post messages.
   - Use the channel's username (e.g., `@my_hackathons`) as your `TELEGRAM_CHAT_ID`.

### 3. Update Your `.env` File
Open `.env` in any text editor (Notepad, VS Code) and set:
```env
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGhIJKlmNoPQRsTUVwxyZ
TELEGRAM_CHAT_ID=987654321
TELEGRAM_ENABLE_NOTIFICATIONS=true
TELEGRAM_DIGEST_MODE=false
```

---

## 6. Running Locally & CLI Commands

### 1. Verify Telegram Connection
Before running a scan, test if your bot credentials work:
```powershell
python main.py --test-telegram
```
*(Your bot will send a test message to your Telegram chat).*

### 2. Safe Dry-Run (No Messages Sent)
Test the entire scraping and database storage without sending Telegram messages:
```powershell
python main.py --dry-run
```

### 3. Live Scan with Individual Alerts
Scrapes all platforms, inserts new hackathons into SQLite, and sends a separate message for each:
```powershell
python main.py
```

### 4. Daily Digest Mode
Sends a single summary message containing all newly found hackathons:
```powershell
python main.py --digest
```

### 5. Scrape a Specific Platform Only
To test or scan only one platform (e.g. Devfolio, MLH, Unstop):
```powershell
python main.py --platform devfolio
python main.py --platform mlh
python main.py --platform unstop
```

### 6. View Database Statistics
Display how many hackathons are stored in your SQLite database:
```powershell
python main.py --stats
```

### 7. Export Database to JSON
Export all SQLite records into `data/hackathons.json` for easy reading:
```powershell
python main.py --export-json
```

---

## 7. Running Automated Tests

The project includes an automated test suite with fixtures:
```powershell
pytest -v
```

Expected output:
```
tests/test_database.py::test_database_initialization PASSED
tests/test_database.py::test_upsert_new_and_duplicate PASSED
tests/test_database.py::test_notifications_tracking PASSED
tests/test_database.py::test_export_to_json PASSED
tests/test_database.py::test_log_scan PASSED
tests/test_deduplication.py::test_exact_url_and_normalized_title_match PASSED
tests/test_deduplication.py::test_cross_platform_duplicate_detection PASSED
tests/test_deduplication.py::test_in_batch_duplicate_prevention PASSED
tests/test_deduplication.py::test_change_detection_on_deadline_update PASSED
tests/test_normalizer.py::test_normalize_title PASSED
tests/test_normalizer.py::test_sanitize_url PASSED
tests/test_normalizer.py::test_detect_mode PASSED
tests/test_normalizer.py::test_clean_text PASSED
tests/test_normalizer.py::test_normalize_prize PASSED
tests/test_normalizer.py::test_parse_date PASSED
tests/test_scrapers.py::test_mlh_scraper_fixture PASSED
tests/test_scrapers.py::test_devfolio_scraper_fixture PASSED
tests/test_scrapers.py::test_unstop_scraper_fixture PASSED
tests/test_scrapers.py::test_sih_scraper_fixture PASSED
tests/test_scrapers.py::test_hack2skill_scraper_fixture PASSED
tests/test_scrapers.py::test_college_generic_scraper_fixture PASSED
tests/test_scrapers.py::test_scraper_failure_isolation PASSED
tests/test_telegram.py::test_format_hackathon_alert PASSED
tests/test_telegram.py::test_format_does_not_fabricate_missing_fields PASSED
tests/test_telegram.py::test_digest_chunking PASSED
tests/test_telegram.py::test_telegram_dry_run_dispatch PASSED
tests/test_telegram.py::test_telegram_live_send_mock PASSED
tests/test_telegram.py::test_telegram_retry_on_429 PASSED

============================= 28 passed in 2.39s ==============================
```

---

## 8. Deploying to GitHub Actions (24/7 Automated Alerts)

You can run this project completely free on GitHub Actions without keeping your computer on.

### Step 1: Create a Private GitHub Repository
1. Go to [github.com/new](https://github.com/), name your repository (e.g. `hackathon-alert-system`), choose **Private**, and click **Create repository**.
2. Push your project code:
   ```powershell
   git init
   git add .
   git commit -m "Initial commit of Hackathon Alert System 2.0"
   git branch -M main
   git remote add origin https://github.com/<your-username>/hackathon-alert-system.git
   git push -u origin main
   ```

### Step 2: Add GitHub Secrets
1. In your GitHub repository, click on **Settings** → **Secrets and variables** → **Actions**.
2. Click **New repository secret** and add:
   - Name: `TELEGRAM_BOT_TOKEN` | Value: *Your token from BotFather*
   - Name: `TELEGRAM_CHAT_ID`   | Value: *Your numeric Chat ID*
3. *(Optional)* Under **Variables**, add:
   - `TELEGRAM_ENABLE_NOTIFICATIONS`: `true`
   - `TELEGRAM_DIGEST_MODE`: `false` (or `true` if you prefer a daily digest)

### Step 3: Trigger a Manual Test Run
1. Go to the **Actions** tab in your repository.
2. Select **Daily Hackathon Discovery & Alert Scan** on the left.
3. Click **Run workflow** → **Run workflow**.
4. Watch the logs execute and check your Telegram for alerts!

The workflow will now execute automatically every 24 hours at 09:00 IST (03:30 UTC).

---

## 9. How SQLite Persistence Works (Solving Ephemeral Runners)

### The Ephemeral Runner Problem
GitHub Actions runners are temporary virtual machines created on demand and destroyed as soon as the run finishes. Any file created locally on the runner disappears.

### Evaluated Approaches:
| Approach | Cost | Reliability | Drawbacks |
| :--- | :--- | :--- | :--- |
| **GitHub Actions Cache** | ₹0 | ⚠️ Poor | Automatically evicted after 7 days of inactivity; eviction without warning causes duplicate alert spam. |
| **Workflow Artifacts** | ₹0 | ⚠️ Moderate | Maximum 90-day retention; requires REST API calls to find and download the previous run's artifact. |
| **Cloud Database (Supabase/Turso)** | Free tier | ⚠️ Moderate | Requires signing up for external third-party services, managing API tokens, and dealing with database dormancy after 7 days. |
| **Git Commit Persistence (Chosen)** | **₹0 forever** | **✅ 100% Reliable** | **State is committed back to the repository using GitHub Actions' built-in GITHUB_TOKEN. Zero external accounts, permanent history, version-controlled.** |

### How It Works in 2.0:
1. `data/hackathons.db` (SQLite) and `data/hackathons.json` are maintained in the repository.
2. When GitHub Actions executes, it loads the existing database.
3. Newly found hackathons are saved into SQLite.
4. At the end of the run, the workflow runs:
   ```bash
   git add data/hackathons.db data/hackathons.json
   git commit -m "Automated update: hackathon database state [skip ci]"
   git push
   ```
5. In addition, the workflow uploads a 30-day artifact backup as a secondary safety measure.

---

## 10. How to Add Another College or University Website

You do **not** need to write code to monitor your college or university's hackathons. Simply open `sources.json` and add a new entry:

```json
[
  {
    "name": "My College Technical Club",
    "url": "https://mycollege.edu/hackathons",
    "category": "college",
    "organizer": "Department of Computer Science",
    "description": "Annual university coding hackathon"
  }
]
```

### How the Generic College Scraper Works:
- **Schema.org / JSON-LD**: Automatically extracts `@type: Event` schema if the university website provides structured metadata.
- **Anchor Heuristic Parser**: Searches for links containing keywords (`hackathon`, `ideathon`, `coding challenge`, `hackfest`).
- **Date & Mode Detection**: Automatically parses event dates and detects whether the event is Online, Offline, or Hybrid from the page text.

---

## 11. Platform Status & Scraper Architecture

| Platform | Primary Discovery Method | Fallback Strategy | Status |
| :--- | :--- | :--- | :--- |
| **Devfolio** | Public JSON REST API (`api.devfolio.co/api/hackathons`) | Next.js `__NEXT_DATA__` state extraction from HTML | ✅ Fully Supported (API is fast & reliable) |
| **Unstop** | Public Opportunities Search API | Next.js hydration data & JSON-LD event metadata | ✅ Fully Supported (API returns structured JSON) |
| **MLH** | Semantic HTML Card Parsing (`mlh.io/seasons/2026/events`) | Fallback to previous season page (`2025`) | ✅ Fully Supported (Clean HTML structure) |
| **Smart India Hackathon** | Official Announcement Portal Parsing (`sih.gov.in`) | Problem statements & marquee table extraction | ✅ Fully Supported (Tracks Senior & Junior SIH) |
| **Hack2skill** | Competition & Challenge Box Card Parsing | Generic anchor link heuristic search | ✅ Fully Supported |
| **College Websites** | Extensible Generic Scraper (`sources.json`) | Schema.org JSON-LD + Anchor keyword heuristics | ✅ Fully Supported (Extensible without coding) |

> **Playwright Note**: Modern hackathon platforms (Devfolio, Unstop) provide public REST/search API endpoints and SSR hydration data. Direct API and HTML requests via `requests` + `BeautifulSoup` are significantly faster (sub-second execution), require 0 browser binaries, and consume negligible GitHub Actions runner minutes.

---

## 12. Troubleshooting Common Errors

### 1. `ModuleNotFoundError: No module named 'bs4'` or `requests`
**Cause**: The virtual environment is not activated or dependencies are not installed.
**Fix**:
```powershell
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. `ExecutionPolicy` Error in PowerShell when Activating `.venv`
**Cause**: Windows PowerShell restricts script execution by default.
**Fix**:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

### 3. Telegram Test Fails: `Check bot token and chat ID`
**Cause**: Missing or invalid token/chat ID in `.env`.
**Fix**:
1. Check that `TELEGRAM_BOT_TOKEN` does not contain spaces.
2. Check that you clicked **Start** in your bot chat on Telegram so the bot has permission to message you.
3. Test your credentials with: `python main.py --test-telegram`.

### 4. `sqlite3.OperationalError: database is locked`
**Cause**: Another process is holding an open transaction on SQLite.
**Fix**: System uses SQLite WAL (Write-Ahead Logging) mode and connection timeouts to prevent locks. Make sure previous runs have closed.

### 5. GitHub Actions Shows `Permission to repository denied`
**Cause**: The GitHub Actions runner needs write permissions to commit the database back to your repository.
**Fix**:
In your GitHub repository:
1. Go to **Settings** → **Actions** → **General**.
2. Scroll to **Workflow permissions**.
3. Select **Read and write permissions**.
4. Click **Save**.

---

## 📄 License & Student Usage

Created for students and developers. Free to modify, customize, and share. ₹0 monthly operating cost forever!
