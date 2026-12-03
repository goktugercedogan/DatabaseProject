"""Settings for the scraper. Override any of them with environment variables."""
from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("SCRAPER_DATA_DIR", PROJECT_ROOT / "data"))
CACHE_DIR = DATA_DIR / "cache"
OUTPUT_DIR = DATA_DIR / "output"

# --- TFF (tff.org) -----------------------------------------------------------
TFF_BASE = "https://www.tff.org/Default.aspx"
TFF_ENCODING = "windows-1254"
# TFF leaves goals, cards and substitutions out of the match page unless the
# request looks like it comes from a normal browser, so we send a browser UA.
TFF_USER_AGENT = os.environ.get(
    "TFF_USER_AGENT",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/130.0 Safari/537.36",
)
TFF_DELAY_SECONDS = float(os.environ.get("TFF_DELAY_SECONDS", "1.5"))
SEASON_WEEKS = 34

# --- Wikipedia ---------------------------------------------------------------
WIKI_API = "https://en.wikipedia.org/w/api.php"
# Wikimedia asks for a descriptive User-Agent. Set WIKI_USER_AGENT to add
# contact details (e.g. a team e-mail) if you want to.
WIKI_USER_AGENT = os.environ.get(
    "WIKI_USER_AGENT",
    "SuperLigPortal-StudentProject/0.1 (educational, non-commercial; python-requests)",
)
WIKI_DELAY_SECONDS = float(os.environ.get("WIKI_DELAY_SECONDS", "1.0"))

# --- Cache lifetimes (seconds); None = keep forever --------------------------
HOUR = 3600
DAY = 24 * HOUR
MAX_AGE_WEEK_PAGE = 6 * HOUR
MAX_AGE_SCHEDULED_MATCH = 6 * HOUR
MAX_AGE_PLAYED_MATCH = None  # a finished match page does not change
MAX_AGE_CLUB = 7 * DAY
MAX_AGE_SQUAD = 2 * DAY
MAX_AGE_PLAYER = 7 * DAY
MAX_AGE_WIKI = 7 * DAY

# TFF club id -> English Wikipedia article, for clubs the automatic name
# matching gets wrong. Normally empty.
WIKI_CLUB_OVERRIDES: dict[int, str] = {}
