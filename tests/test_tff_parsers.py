from scraper.tff import parsers as p


def test_week_page_played(fixture_bytes):
    result = p.parse_week(fixture_bytes("tff_week13.html"))
    assert result["week"] == 13
    assert result["season"] == "2026-2027"
    assert len(result["matches"]) == 9
    derby = next(m for m in result["matches"] if m["tff_match_id"] == 317899)
    assert derby == {
        "tff_match_id": 317899, "week": 13, "date": "2026-11-30", "time": "21:00",
        "kickoff": "2026-11-30T21:00:00",
        "home_team_id": 3590, "home_team_name": "BEŞİKTAŞ A.Ş.",
        "away_team_id": 3604, "away_team_name": "GALATASARAY A.Ş.",
        "home_score": 1, "away_score": 1, "status": "played",
    }
    assert all(m["status"] == "played" for m in result["matches"])


def test_week_page_scheduled(fixture_bytes):
    result = p.parse_week(fixture_bytes("tff_week14.html"))
    assert result["week"] == 14
    assert len(result["matches"]) == 9
    first = result["matches"][0]
    assert first["tff_match_id"] == 317907
    assert first["kickoff"] == "2026-12-04T20:00:00"
    assert first["home_score"] is None and first["status"] == "scheduled"
    # every match has both teams and an id
    for m in result["matches"]:
        assert m["tff_match_id"] and m["home_team_id"] and m["away_team_id"]


def test_standings(fixture_bytes):
    rows = p.parse_standings(fixture_bytes("tff_week13.html"))
    assert len(rows) == 18
    assert [r["rank"] for r in rows] == list(range(1, 19))
    top = rows[0]
    assert top["tff_team_id"] == 3604 and top["team_name"] == "GALATASARAY A.Ş."
    assert (top["played"], top["won"], top["drawn"], top["lost"]) == (13, 10, 2, 1)
    assert (top["goals_for"], top["goals_against"], top["goal_difference"], top["points"]) == (30, 17, 13, 32)
    for r in rows:  # internal consistency
        assert r["won"] + r["drawn"] + r["lost"] == r["played"]
        assert r["goals_for"] - r["goals_against"] == r["goal_difference"]
        assert 3 * r["won"] + r["drawn"] == r["points"]


def test_played_match(fixture_bytes):
    m = p.parse_match(fixture_bytes("tff_match_317899_played.html"), 317899)
    assert (m["home_team_id"], m["away_team_id"]) == (3590, 3604)
    assert (m["home_score"], m["away_score"], m["status"]) == (1, 1, "played")
    assert m["kickoff"] == "2026-11-30T21:00:00"
    assert m["match_code"] == 1116
    assert (m["tff_stadium_id"], m["stadium_name"], m["stadium_city"]) == (6097, "BEŞİKTAŞ PARK", "İSTANBUL")
    assert m["home_logo_url"].endswith("000148_120x120.png")

    starters = [l for l in m["lineups"] if l["is_starter"]]
    assert len(starters) == 22
    assert len(m["lineups"]) == 42
    vlahovic = next(l for l in m["lineups"] if l["tff_player_id"] == 2935333)
    assert vlahovic == {"tff_team_id": 3590, "tff_player_id": 2935333, "player_name": "DUSAN VLAHOVIC",
                        "jersey_number": 28, "is_starter": True}

    goals = [e for e in m["events"] if e["type"] == "goal"]
    assert [(g["tff_player_id"], g["minute"], g["tff_team_id"], g["detail"]) for g in goals] == [
        (1462850, 17, 3604, "foot"), (2935333, 31, 3590, "foot")]
    cards = [e for e in m["events"] if e["type"] == "card"]
    assert len(cards) == 5 and all(c["detail"] == "yellow" for c in cards)
    subs = [e for e in m["events"] if e["type"] == "substitution"]
    assert len(subs) == 9
    stoppage = next(s for s in subs if s["extra_minute"])
    assert (stoppage["minute"], stoppage["extra_minute"]) == (90, 2)
    assert stoppage["player_out_name"] == "LEANDRO TROSSARD"
    assert stoppage["player_name"] == "İLHAN FAKILI"
    assert all(s["tff_player_id"] and s["tff_player_out_id"] for s in subs)

    referee = m["officials"][0]
    assert referee == {"tff_referee_id": 1148175, "name": "OĞUZHAN ÇAKIR", "role": "Hakem"}
    assert any(o["role"] == "VAR" for o in m["officials"])
    assert m["coaches"][3590]["name"] == "VINCENZO ITALIANO"


def test_scheduled_match(fixture_bytes):
    m = p.parse_match(fixture_bytes("tff_match_317907_scheduled.html"), 317907)
    assert m["status"] == "scheduled"
    assert m["home_score"] is None and m["away_score"] is None
    assert m["kickoff"] == "2026-12-04T20:00:00"
    assert m["lineups"] == [] and m["events"] == []
    assert m["officials"], "referees are announced before the match"


def test_player(fixture_bytes):
    assert p.parse_player(fixture_bytes("tff_player_1462850.html"), 1462850) == {
        "tff_player_id": 1462850, "name": "BARIŞ ALPER YILMAZ", "birth_place": "RİZE",
        "birth_date": "2000-05-23", "nationality_tff": "TC", "license_no": "1732358",
        "club_name": "GALATASARAY A.Ş.", "contract_start": "2026-06-01", "contract_end": "2027-05-31",
    }


def test_club(fixture_bytes):
    c = p.parse_club(fixture_bytes("tff_club_3604.html"), 3604)
    assert c["name"] == "GALATASARAY A.Ş."
    assert c["club_code"] == "000162"
    assert c["city"] == "İSTANBUL"
    assert c["website"] == "http://www.galatasaray.org"
    assert c["stadium"]["name"] == "ALİ SAMİ YEN SPOR KOMPLEKSİ RAMS PARK"
    assert c["stadium"]["capacity"] == 53387


def test_squad_form_and_result(fixture_bytes):
    action, data = p.squad_form(fixture_bytes("tff_club_3604.html"))
    assert "__VIEWSTATE" in data
    assert any(k.endswith("$btnAra") for k in data)
    assert p.parse_squad(fixture_bytes("tff_club_3604.html")) == []  # empty before submitting
    squad = p.parse_squad(fixture_bytes("tff_squad_3604.html"))
    assert len(squad) == 47
    assert {"tff_player_id": 1462850, "name": "BARIŞ ALPER YILMAZ"} in squad


def test_helpers():
    assert p.parse_tr_date("1 Haziran 2026") == "2026-06-01"
    assert p.parse_tr_date("31 Aralık 1999") == "1999-12-31"
    assert p.parse_tr_date("04.12.2026") == "2026-12-04"
    assert p.parse_tr_date("") is None
    assert p.parse_minute("90+2.dk") == (90, 2)
    assert p.parse_minute("45.dk") == (45, None)
    assert p.query_int("Default.aspx?pageId=28&amp;kulupID=3604", "kulupId") == 3604
