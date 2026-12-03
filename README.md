# Süper Lig Portalı

School database project: a web portal for Trendyol Süper Lig teams, players and
matches. Logged-in users see today's matches, the league table and the weekly
fixtures, and can search teams and players. Admins manage users and fix wrong data.

This repository currently contains the **data scraper**. The database (PostgreSQL)
and the website come next. This README describes **what data we have**, so the
frontend can be designed around it.

---

## What the scraper collects

Data is for the current season (2026–2027): 18 clubs, 34 weeks, 306 matches,
roughly 800 players. Each item below becomes a database table.

### Teams (18)

| Field | Example | Notes |
|---|---|---|
| name | `GALATASARAY A.Ş.` | official name, upper case |
| logo_url | `https://fys.tff.org/.../000162_120x120.png` | 120×120 PNG club crest |
| city, region | `İSTANBUL`, `İST./MARMARA` | |
| address, phone, fax | | |
| president | `DURSUN AYDIN ÖZBEK` | |
| website | `http://www.galatasaray.org` | |
| stadium | `ALİ SAMİ YEN SPOR KOMPLEKSİ RAMS PARK`, 53,387 seats | home stadium with capacity, pitch size, surface |

### Players (~800)

| Field | Example | Notes |
|---|---|---|
| name | `BARIŞ ALPER YILMAZ` | full legal name, upper case |
| team | Galatasaray | current club |
| jersey_number | `53` | from the latest match sheet |
| position | `FW` | `GK` / `DF` / `MF` / `FW` (goalkeeper, defender, midfielder, forward) |
| birth_date, birth_place | `2000-05-23`, `RİZE` | age can be calculated |
| nationality | `TUR` | 3-letter code; flags can be shown from this |
| contract_start / contract_end | `2026-06-01` / `2027-05-31` | |
| license_no | `1732358` | TFF licence number |

About 90% of players have a position. Youth and reserve players who are not on
Wikipedia have none, so the design should allow an empty position.

### Matches (306: every match of the season)

| Field | Example | Notes |
|---|---|---|
| week | `13` | 1–34 (weeks 1–17 first half, 18–34 second half) |
| kickoff | `2026-11-30 21:00` | Turkish local time |
| home / away team | Beşiktaş – Galatasaray | |
| score | `1 – 1` | empty until the match is played |
| status | `played` / `scheduled` | |
| stadium | `BEŞİKTAŞ PARK`, İstanbul | |
| head coaches | `VINCENZO ITALIANO` | sometimes missing on TFF |

Every played match also has the details below. Upcoming matches get their referee
team a few days before kick-off.

**Lineups.** For each team: the starting XI and the substitutes, each with shirt
number and a link to the player.

**Match events**, each with a minute (stoppage time is kept separately, e.g. `90+2'`):
- **Goals:** scorer, plus the type: foot, header, penalty or own goal.
- **Cards:** yellow, second yellow or red.
- **Substitutions:** player off and player on.

**Officials:** referee, two assistant referees, fourth official, VAR, AVAR,
observer and representatives.

### League table

Calculated from the results: position, played, won, drawn, lost, goals for,
goals against, goal difference and points. The scraper also stores TFF's official
table and checks that the two agree.

Because every result is stored, the site can also show:
- the table as it stood after any week
- home-only and away-only tables
- recent form (e.g. W W D L W)
- top scorers and most cards

---

## What the screens can show

| Screen (from the project brief) | Data available |
|---|---|
| **Home: today's matches** | kickoff time, teams with logos, live/final score, stadium |
| **Home: league table** | full table with logos; top/bottom places can be highlighted |
| **Home: weekly fixtures** | all 9 matches of a week; previous/next week navigation |
| **Match detail** | score, goal scorers with minutes, cards, substitutions, both lineups with shirt numbers, referees, stadium, coaches |
| **Team page** | crest, club info, stadium, squad grouped by position, the team's fixtures and results, position in the table |
| **Player page** | name, club, number, position, age, birthplace, nationality, contract; goals, cards and appearances counted from match data |
| **Search** | search by team or player name. Match without Turkish letters, so "besiktas" finds "BEŞİKTAŞ" |
| **Admin** | every field above can be corrected by an admin; user accounts |

### Not available, so don't design for these

- **Player photos.** Use an initials avatar or a shirt-number badge instead.
- **Player height, weight, preferred foot, market value.**
- **Half-time score and attendance.**
- **Match statistics** (possession, shots, etc.) and live minute-by-minute commentary.
- **News articles.**

### Design notes

- TFF writes names in **UPPER CASE with Turkish letters** (`ÇAYKUR RİZESPOR A.Ş.`).
  The site can convert to title case (`Çaykur Rizespor`). Use a font with full
  Turkish character support (ç, ğ, ı, İ, ö, ş, ü).
- Official club names are long (`GAZİANTEP FUTBOL KULÜBÜ A.Ş.`). Plan for long
  names in tables, or for a short display name (`Gaziantep FK`) that admins can set.
- **Credits are required.** TFF allows non-commercial use only with the source
  credited, and Wikipedia content (positions) is CC BY-SA. The footer should say
  something like: *"Kaynak: Türkiye Futbol Federasyonu (tff.org) · Mevki bilgileri: Wikipedia (CC BY-SA)"*.

---

## Sample data

Real records from the scraper output (JSON):

```json
// matches.json
{"tff_match_id": 317899, "week": 13, "kickoff": "2026-11-30T21:00:00",
 "home_team_id": 3590, "home_team_name": "BEŞİKTAŞ A.Ş.",
 "away_team_id": 3604, "away_team_name": "GALATASARAY A.Ş.",
 "home_score": 1, "away_score": 1, "status": "played", "tff_stadium_id": 6097}

// match_events.json
{"tff_match_id": 317899, "tff_team_id": 3604, "type": "goal", "detail": "foot",
 "tff_player_id": 1462850, "player_name": "BARIŞ ALPER YILMAZ", "minute": 17, "extra_minute": null}
{"tff_match_id": 317899, "tff_team_id": 3590, "type": "substitution",
 "tff_player_id": 2820847, "player_name": "ISHOLA JUNIOR OLAITAN",
 "tff_player_out_id": 2820920, "player_out_name": "ONYINYE WILFRED NDIDI", "minute": 46}

// players.json
{"tff_player_id": 1136213, "name": "UĞURCAN ÇAKIR", "current_team_id": 3604,
 "jersey_number": 1, "position": "GK", "nationality_code": "TUR",
 "birth_date": "1996-04-05", "birth_place": "ANTALYA",
 "contract_start": "2025-09-01", "contract_end": "2030-06-30"}

// lineups.json
{"tff_match_id": 317899, "tff_team_id": 3590, "tff_player_id": 2935071,
 "player_name": "ALEXANDER NÜBEL", "jersey_number": 1, "is_starter": true}
```

---

## For developers: running the scraper

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

python -m scraper                  # full season: ~1,100 requests, ~30 min the first time
python -m scraper --weeks 13,14 --clubs 3604 --max-players 10   # small test run
python -m scraper --offline        # rebuild the output from the cache only
python -m scraper --help
```

Output goes to `data/output/`, one JSON file per table: `teams`, `stadiums`,
`players`, `matches`, `lineups`, `match_events`, `match_officials`, `coaches`,
`standings_tff`, `season`. A `report.json` lists counts, errors, players without
a position, and the standings check.

Pages are cached in `data/cache/`. Later runs only download what changed: new
results and fixture changes every 6 hours, players and clubs weekly.

**Sources:** [tff.org](https://www.tff.org) supplies fixtures, results, standings,
lineups, events, officials, clubs, squads and player details. English Wikipedia
squad lists supply positions and nationality codes. The scraper waits 1.5 s
between TFF requests and 1 s between Wikipedia requests; please keep it polite.

**Tests:**

```bash
pytest                 # offline tests on saved pages in tests/fixtures/
pytest --live -k live  # a few real requests, to notice if TFF changes its HTML
```

Code layout: `scraper/tff/` (TFF parsers and client), `scraper/wikipedia.py`,
`scraper/matching.py` (links TFF players to Wikipedia entries),
`scraper/pipeline.py` (full run), `scraper/http.py` (cache and rate limiting).
