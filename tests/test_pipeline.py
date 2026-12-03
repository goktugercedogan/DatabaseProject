"""End-to-end run on saved pages, with a fake fetcher instead of the network."""
import json
import re
from datetime import datetime
from urllib.parse import parse_qs, unquote, urlparse

import pytest

from scraper.http import FetchError
from scraper.pipeline import Options, Run
from tests.conftest import read_bytes, read_text


class FixtureFetcher:
    def __init__(self):
        self.stats = {"network": 0, "cache": 0}
        self.requested = []

    def _route(self, url: str) -> bytes:
        self.requested.append(url)
        if "wikipedia.org" in url:
            page = unquote(parse_qs(urlparse(url).query)["page"][0])
            files = {"2026–27 Süper Lig": "wiki_season_2026_27.wikitext",
                     "Galatasaray S.K. (football)": "wiki_galatasaray.wikitext"}
            if page not in files:
                return json.dumps({"error": {"info": "missing"}}).encode()
            return json.dumps({"parse": {"title": page, "wikitext": read_text(files[page])}}).encode()
        q = {k.lower(): v[0] for k, v in parse_qs(urlparse(url).query).items()}
        page = q.get("pageid")
        if page == "198":
            return read_bytes("tff_week14.html" if q.get("hafta") == "14" else "tff_week13.html")
        if page == "29" and q.get("macid") in ("317899", "317907"):
            return read_bytes({"317899": "tff_match_317899_played.html",
                               "317907": "tff_match_317907_scheduled.html"}[q["macid"]])
        if page == "28" and q.get("kulupid") == "3604":
            return read_bytes("tff_club_3604.html")
        if page == "30" and q.get("kisiid") == "1462850":
            return read_bytes("tff_player_1462850.html")
        raise FetchError(f"no fixture for {url}")

    def get(self, url, *, max_age, cache_key=None):
        return self._route(url)

    def post(self, url, data, *, max_age, cache_key):
        assert "__VIEWSTATE" in data
        return read_bytes("tff_squad_3604.html")

    def is_cached(self, key, max_age):
        return False


@pytest.fixture
def run_output(tmp_path):
    opts = Options(weeks=[13, 14], clubs=[3604], out_dir=tmp_path)
    run = Run(opts, fetcher=FixtureFetcher())
    run.now = datetime(2026, 12, 3, 12, 0)
    report = run.run()
    data = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in tmp_path.glob("*.json")}
    return report, data


def test_outputs_exist(run_output):
    _, data = run_output
    assert set(data) == {"season", "teams", "stadiums", "players", "matches", "lineups",
                         "match_events", "match_officials", "coaches", "standings_tff", "report"}
    assert data["season"]["season"] == "2026-2027"


def test_matches_and_details(run_output):
    _, data = run_output
    assert len(data["matches"]) == 18  # two full weeks
    derby = next(m for m in data["matches"] if m["tff_match_id"] == 317899)
    assert derby["details_scraped"] and derby["tff_stadium_id"] == 6097
    assert derby["home_coach_id"] == 2930850
    upcoming = next(m for m in data["matches"] if m["tff_match_id"] == 317907)
    assert upcoming["details_scraped"] and upcoming["status"] == "scheduled"
    assert {e["tff_match_id"] for e in data["match_events"]} == {317899}
    assert len(data["lineups"]) == 42


def test_players_get_positions(run_output):
    _, data = run_output
    players = {p["tff_player_id"]: p for p in data["players"]}
    baris = players[1462850]
    assert baris["position"] == "FW"
    assert baris["birth_date"] == "2000-05-23"
    assert baris["jersey_number"] == 53
    assert baris["current_team_id"] == 3604 and baris["in_current_squad"]
    # Beşiktaş players appear through the lineup even though only GS was scraped
    assert players[2935333]["current_team_id"] == 3590
    assert not players[2935333]["in_current_squad"]


def test_team_and_stadium(run_output):
    _, data = run_output
    [team] = data["teams"]
    assert team["tff_team_id"] == 3604
    assert team["wikipedia_article"] == "Galatasaray S.K. (football)"
    assert team["logo_url"].endswith("000162_120x120.png")


def test_report_lists_only_expected_errors(run_output):
    report, _ = run_output
    for err in report["errors"]:
        # player pages other than the one fixture are not available offline
        assert re.match(r"player \d+", err["what"]), err


def test_standings_check():
    from scraper.pipeline import check_standings
    matches = [
        {"status": "played", "home_team_id": 1, "away_team_id": 2, "home_score": 2, "away_score": 0},
        {"status": "played", "home_team_id": 2, "away_team_id": 1, "home_score": 1, "away_score": 1},
        {"status": "scheduled", "home_team_id": 1, "away_team_id": 2, "home_score": None, "away_score": None},
    ]
    official = [
        {"tff_team_id": 1, "team_name": "A", "played": 2, "won": 1, "drawn": 1, "lost": 0,
         "goals_for": 3, "goals_against": 1, "points": 4},
        {"tff_team_id": 2, "team_name": "B", "played": 2, "won": 0, "drawn": 1, "lost": 1,
         "goals_for": 1, "goals_against": 3, "points": 1},
    ]
    assert check_standings(matches, official) == []
    official[1]["points"] = 2
    assert [d["team"] for d in check_standings(matches, official)] == ["B"]


def test_standings_taken_from_latest_played_week(run_output):
    _, data = run_output
    assert {r["after_week"] for r in data["standings_tff"]} == {13}
