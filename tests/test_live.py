"""Smoke tests against the real sites. Run with:  pytest --live -k live

They make a handful of requests (about 6) and use a throwaway cache, so they
always hit the network. Use them to notice when TFF changes its HTML.
"""
import pytest

from scraper import config
from scraper.http import Fetcher, HostPolicy
from scraper.tff.client import TFFClient
from scraper.wikipedia import WikipediaClient

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def fetcher(tmp_path_factory):
    return Fetcher(tmp_path_factory.mktemp("live-cache"), {
        "www.tff.org": HostPolicy(config.TFF_USER_AGENT, config.TFF_DELAY_SECONDS),
        "en.wikipedia.org": HostPolicy(config.WIKI_USER_AGENT, config.WIKI_DELAY_SECONDS),
    })


def test_live_week_standings_and_match(fetcher):
    tff = TFFClient(fetcher)
    week = tff.week(1)
    assert week["season"] and len(week["matches"]) == 9
    standings = tff.standings(1)
    assert len(standings) == 18
    # after week 1 every team has played exactly once
    assert all(r["played"] == 1 for r in standings)
    played = next(m for m in week["matches"] if m["status"] == "played")
    detail = tff.match(played["tff_match_id"], played=True)
    assert len([l for l in detail["lineups"] if l["is_starter"]]) == 22
    # Events only appear when TFF thinks we are a browser; this catches a UA problem.
    assert detail["events"], "no goals/cards/substitutions parsed; check TFF_USER_AGENT"
    assert (detail["home_score"], detail["away_score"]) == (played["home_score"], played["away_score"])


def test_live_club_squad_and_player(fetcher):
    tff = TFFClient(fetcher)
    club = tff.club(3604)
    assert club["name"] and club["stadium"]["capacity"]
    squad = tff.squad(3604)
    assert len(squad) >= 20
    player = tff.player(squad[0]["tff_player_id"])
    assert player["name"] and player["birth_date"]


def test_live_wikipedia(fetcher):
    wiki = WikipediaClient(fetcher)
    clubs = wiki.season_clubs("2026-2027")
    assert len(clubs) == 18
    squad = wiki.squad("Galatasaray S.K. (football)")
    assert sum(1 for p in squad if p["position"]) >= 20
