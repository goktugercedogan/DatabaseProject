from scraper import matching, wikipedia
from scraper.tff import parsers


def test_season_article_name():
    assert wikipedia.season_article("2026-2027") == "2026–27 Süper Lig"


def test_season_clubs(fixture_text):
    clubs = wikipedia.parse_season_clubs(fixture_text("wiki_season_2026_27.wikitext"))
    assert len(clubs) == 18
    assert {"article": "Galatasaray S.K. (football)", "label": "Galatasaray"} in clubs


def test_wiki_squad(fixture_text):
    squad = wikipedia.parse_squad(fixture_text("wiki_galatasaray.wikitext"))
    first = squad[0]
    assert first["name"] == "Uğurcan Çakır" and first["position"] == "GK"
    assert first["jersey_number"] == 1 and first["nationality"] == "TUR"
    assert first["section"] == "Current squad"
    piped = next(p for p in squad if p["article"] == "Barış Alper Yılmaz")
    assert piped["name"] == "Barış Yılmaz" and piped["position"] == "FW"
    assert all(p["position"] in wikipedia.POSITIONS for p in squad)
    loan = next(p for p in squad if p["name"] == "Ahmed Kutucu")
    assert loan["section"] == "Out on loan" and "{{" not in (loan["other"] or "")


def test_fold():
    assert matching.fold("İSTANBUL BAŞAKŞEHİR") == "istanbul basaksehir"
    assert matching.fold("Dušan Vlahović") == "dusan vlahovic"
    assert matching.fold("Barış Alper Yılmaz") == matching.fold("BARIŞ ALPER YILMAZ")


def test_all_clubs_match(fixture_bytes, fixture_text):
    standings = parsers.parse_standings(fixture_bytes("tff_week13.html"))
    tff = {r["tff_team_id"]: r["team_name"] for r in standings}
    wiki = wikipedia.parse_season_clubs(fixture_text("wiki_season_2026_27.wikitext"))
    result = matching.match_clubs(tff, wiki)
    assert len(result) == 18 and len(set(result.values())) == 18
    assert result[3604] == "Galatasaray S.K. (football)"
    assert result[3631] == "Çaykur Rizespor"           # ÇAYKUR RİZESPOR A.Ş.
    assert result[3199] == "Çorum F.K."                # ARCA ÇORUM FK
    assert result[3678] == "Amed S.F.K."               # AMED SPORTİF FAALİYETLER
    assert result[3672] == "Gaziantep F.K."            # GAZİANTEP FUTBOL KULÜBÜ A.Ş.


def test_player_matching(fixture_bytes, fixture_text):
    squad = parsers.parse_squad(fixture_bytes("tff_squad_3604.html"))
    match = parsers.parse_match(fixture_bytes("tff_match_317899_played.html"))
    numbers = {l["tff_player_id"]: l["jersey_number"] for l in match["lineups"]}
    for p in squad:
        p["jersey_number"] = numbers.get(p["tff_player_id"])
    wiki = wikipedia.parse_squad(fixture_text("wiki_galatasaray.wikitext"))
    result = matching.match_players(squad, wiki)

    assert len(result) >= 40  # 47 registered; a few youth players are not on Wikipedia
    by_name = {p["name"]: result.get(p["tff_player_id"]) for p in squad}
    assert by_name["BARIŞ ALPER YILMAZ"]["position"] == "FW"
    assert by_name["LUCAS SEBASTIAN TORREIRA DI PASCUA"]["name"] == "Lucas Torreira"
    assert by_name["EVREN EREN ELMALI"]["name"] == "Eren Elmalı"
    assert by_name["ALEKSEI BATRAKOV"]["name"] == "Aleksey Batrakov"  # spelling differs, number agrees
    # no Wikipedia entry is used twice
    used = [(w["name"], w["section"]) for w in result.values()]
    assert len(used) == len(set(used))
    # every match agrees on the shirt number when both sides know it
    for p in squad:
        w = result.get(p["tff_player_id"])
        if w and p["jersey_number"] and w["jersey_number"]:
            assert p["jersey_number"] == w["jersey_number"], p["name"]
