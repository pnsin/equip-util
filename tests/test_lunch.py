"""오늘의 점심 (core/lunch.py): 날씨 해석, 추천, 투표."""
import datetime as dt

import pytest

from core import db, lunch as L

WED = dt.date(2026, 12, 23)
RAIN = {"kind": "비", "temp": 3.0, "max": 6.0, "min": 0.0}


@pytest.fixture
def app(tmp_path, monkeypatch):
    store = db.CsvStore(str(tmp_path))
    monkeypatch.setattr(db, "get_store", lambda: store)
    L._read.clear()
    L._DAY.clear()
    yield store
    L._read.clear()
    L._DAY.clear()


def test_weather_words():
    raw = {"current": {"temperature_2m": 3.4, "weather_code": 3},
           "daily": {"weather_code": [61], "temperature_2m_max": [6], "temperature_2m_min": [0],
                     "precipitation_probability_max": [80]}}
    wx = L.parse_weather(raw)
    assert wx["kind"] == "비" and L.mood(wx, WED) == "비"
    assert wx["now"] == "흐림" and L.briefing(wx, WED)[0] == "오창 비 소식 · 3°C"  # 예보만
    raw["current"]["weather_code"] = 61
    assert L.briefing(L.parse_weather(raw), WED)[0] == "오창 비 · 3°C"
    assert L.mood({"kind": "맑음", "max": 1.0}, WED) == "추움"
    assert L.mood({"kind": "맑음", "max": 31.0}, WED) == "더움"
    assert L.briefing({}, WED)[0] == "12월 23일 수요일"  # 날씨를 못 받아온 날


def test_weather_down_is_quiet(monkeypatch):
    calls = []

    def boom(day):
        calls.append(day)
        raise OSError

    monkeypatch.setattr(L, "_fetch_weather", boom)
    monkeypatch.setattr(L, "_WX_RETRY", [0.0])
    assert L.weather(WED) == {} and L.weather(WED) == {}
    assert len(calls) == 1  # 5분 동안은 다시 묻지 않음


def test_seed_once_and_icons(app):
    df = L.places()
    assert len(df) == len(L.SEED) == len(app.read("lunch_places"))
    L.close_place("L001")
    assert len(L.places()) == len(L.SEED) - 1
    icon = dict(zip(df["name"], df["icon"]))
    assert icon["명장국밥 오창본점"] == "1f372" and icon["해물화짬뽕"] == "1f35c" and icon["가온초밥"] == "1f363"
    assert all(L._svg(c) for c in df["icon"])


def test_picks_same_all_day_and_differ_by_day(app):
    a = [p["id"] for p in L.picks(WED, RAIN)]
    L.like("L009", "가")
    assert [p["id"] for p in L.picks(WED, {"kind": "맑음", "max": 10.0})] == a  # 낮에 날씨·추천이 바뀌어도 그대로
    days = {tuple(p["id"] for p in L.picks(WED + dt.timedelta(days=i), RAIN)) for i in range(10)}
    assert len(days) >= 8


def test_rain_prefers_soup_and_recent_is_out(app):
    soup = total = 0
    for i in range(60):
        for p in L.picks(WED, RAIN, roll=i + 1):
            total += 1
            soup += "국물" in p["tags"]
    assert soup / total > .6
    L.vote(WED - dt.timedelta(days=1), "가", "L001")
    assert all(p["id"] != "L001" for i in range(60) for p in L.picks(WED, RAIN, roll=i + 1))


def test_cold_day_has_no_cold_food_and_weather_beats_weekday(app):
    chilly = {"kind": "맑음", "now": "맑음", "temp": 8.0, "max": 9.0}
    assert L.mood(chilly, WED) == "추움"
    seen = {p["name"] for i in range(200) for p in L.picks(WED, chilly, roll=i + 1)}
    assert "가온초밥" not in seen and len(seen) >= 12
    winter = {p["name"] for i in range(200) for p in L.picks(WED, {}, roll=i + 1)}  # 날씨를 못 받아온 겨울날도
    assert "가온초밥" not in winter
    L.add_place("새 냉면집", "면", "물냉면", "", [], "")
    assert all(p["name"] != "새 냉면집" for i in range(100) for p in L.picks(WED, {"kind": "비", "max": 6.0}, roll=i + 1))
    fri = dt.date(2026, 12, 25)
    assert not any("금요일" in p["why"] for i in range(50) for p in L.picks(fri, chilly, roll=i + 1))
    hot = {p["name"] for i in range(200) for p in L.picks(dt.date(2027, 7, 21), {"kind": "맑음", "max": 32.0}, roll=i + 1)}
    assert "가온초밥" in hot


def test_closed_weekday_is_out(app):
    mild, mon = {"kind": "맑음", "max": 20.0}, dt.date(2027, 4, 12)
    seen = {p["name"] for i in range(200) for p in L.picks(mon, mild, roll=i + 1)}
    assert "해물화짬뽕" not in seen and "풍차두루치기" in seen


def test_pricey_is_rare(app):
    mild = {"kind": "맑음", "max": 20.0}
    L.places()  # 처음 목록을 먼저 넣음
    L.add_place("비싼집", "한식", "정식 28,000원", "", ["가끔"], "")
    names = [p["name"] for i in range(400) for p in L.picks(dt.date(2027, 4, 14), mild, roll=i + 1)]
    assert 0 < names.count("비싼집") < names.count("풍차두루치기") * .5


def test_vote_move_cancel(app):
    L.vote(WED, "가", "L001")
    L.vote(WED, "나", "L001")
    L.vote(WED, "가", "L002")  # 옮김
    assert {(p, n) for p, n, _ in L.tally(WED)} == {("L001", 1), ("L002", 1)}
    L.vote(WED, "가", "L002")  # 취소
    assert L.tally(WED) == [("L001", 1, ["나"])]


def test_candidate_joins_after_three(app):
    pid = L.add_place("새집", "한식", "백반", "", [], "", status="후보")
    status = lambda: L.places().set_index("id").at[pid, "status"]  # noqa: E731
    for w in "가나":
        L.like(pid, w)
    assert status() == "후보"
    L.like(pid, "다")
    assert status() == "추천"


def test_sky_only_when_falling_now(monkeypatch):
    monkeypatch.setattr(db, "get_settings", lambda: {"lunch_on": True})
    for wx, want in [({"kind": "비", "now": "비"}, "비"), ({"kind": "눈", "now": "눈"}, "눈"),
                     ({"kind": "비", "now": "흐림"}, ""), ({"kind": "맑음", "now": "맑음"}, ""), ({}, "")]:
        monkeypatch.setattr(L, "weather", lambda day=None, wx=wx: wx)
        assert L.login_sky() == want


def test_login_line(app, monkeypatch):
    monkeypatch.setattr(L, "weather", lambda day=None: RAIN)
    monkeypatch.setattr(db, "get_settings", lambda: {"lunch_on": True})
    L.vote(WED, "가", "L001")
    info = L.login_line(WED)
    assert info["head"] == "오창 비 · 3°C" and info["name"] == "명장국밥"
    assert L.login_line(dt.date(2026, 12, 26)) is None  # 주말
    monkeypatch.setattr(db, "get_settings", lambda: {"lunch_on": False})
    assert L.login_line(WED) is None
