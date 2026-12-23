"""쉬어가기 › 오늘의 점심: 오창 맛집 추천과 팀 투표 (2026-12-23 노신).

팀이 앱에 더 자주 들어오게 하려고 만든 재미 기능이라, 장비·실적 데이터와 완전히 따로 둡니다.
- 데이터: 구글 시트 탭 2개만 씀 (점심맛집, 점심투표). 다른 탭은 읽지도 쓰지도 않음.
- 빼고 싶으면: 설정 '오늘의 점심 보이기'를 끄면 메뉴와 접속 화면 한 줄이 사라짐.
  코드까지 지우려면 이 파일, views/lunch.py, static/lunch/, app.py 의 lunch 줄, db.TABLES 의 두 탭만 지우면 됨.

추천 규칙 (하루 동안은 모든 팀원에게 같은 3곳 → 투표가 모임):
- 날씨가 먼저(오창, Open-Meteo 무료·열쇠 없음): 비·눈·추운 날은 국물, 더운 날은 시원한 메뉴에 가중치.
  눈 오거나 추운 날(낮 최고 12도 이하)은 초밥·회·냉면·막국수 같은 찬 음식을 아예 뺌 (2026-12-23 노신).
- 요일(날씨가 평범한 날만): 월요일 든든, 금요일 조금 특별.
- 값: 1인 1만~1만5천원 위주. 그보다 비싼 곳(3만원까지)은 '가끔' 표시를 붙여 드물게만.
- 최근 7일 안에 '간 곳'(그날 투표 1등)은 빼고, 2주 넘게 안 간 곳은 조금 더 자주.
- 팀 '추천해요'가 많을수록 조금 더 자주.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import os
import random
import re
import threading
import time
import urllib.request

import pandas as pd
import streamlit as st

from core import db

PLACES, VOTES = "lunch_places", "lunch_votes"
CATS = ["국밥·탕", "면", "한식", "일식", "고기", "기타"]
CAT_COLOR = {  # (글자색, 바탕색)
    "국밥·탕": ("#9A3412", "#FDE8E4"), "면": ("#2C5470", "#E3EEF5"), "한식": ("#92400E", "#FEF3C7"),
    "일식": ("#4C3575", "#EFEBF8"), "고기": ("#1E4D3B", "#E6F2EC"), "기타": ("#8A2E5A", "#F6E3EC"),
}
TAGS = ["국물", "시원", "든든", "특별", "가끔"]
COLD_MAX, HOT_MAX = 12, 28  # 낮 최고기온이 이 이하면 추운 날 / 이 이상이면 더운 날
COLD_WORDS = ("초밥", "스시", "횟집", "모둠회", "물회", "회덮밥", "사시미", "냉면", "밀면", "막국수", "콩국수", "냉모밀")
STATUS = ("추천", "후보", "닫음")  # 후보 = 매달 조사로 들어온 곳 (추천해요 3개면 추천으로)
LIKE_TO_JOIN = 3

# 오창 과학산업단지 근처
LAT, LON = 36.717, 127.43
_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "lunch")

# 메뉴 글자 → 그림 (Twemoji, static/lunch/LICENSE.txt)
ICON_WORDS = [
    ("국밥 곰탕 설렁탕 해장 순대 감자탕 갈비탕 매운탕 삼계탕 찌개 전골 짜글이", "1f372"),
    ("국수 우동 라멘 라면 냉면 밀면 짬뽕 짜장 소바", "1f35c"), ("만두 딤섬", "1f95f"), ("초밥 스시", "1f363"),
    ("횟집 모둠회 회덮밥 생선 물회", "1f41f"), ("오리", "1f986"), ("삼겹 목살 고기 갈비 곱창 막창 스테이크", "1f969"),
    ("치킨 닭", "1f357"), ("쌈밥 보쌈", "1f96c"), ("카레", "1f35b"), ("파스타 스파게티", "1f35d"), ("버거", "1f354"),
    ("피자", "1f355"), ("샐러드", "1f957"), ("도시락 돈까스 돈가스", "1f371"), ("백반 제육 정식 비빔밥 덮밥", "1f35a"),
]
CAT_ICON = {"국밥·탕": "1f372", "면": "1f35c", "한식": "1f35a", "일식": "1f363", "고기": "1f969", "기타": "1f37d"}

# 처음 목록: 2026-12-23 웹 조사 (다이닝코드, 뽈레, 오토리저브)과 노신 추천 3곳. 주소 = 청주시 청원구 오창읍
# 고른 기준: 송대리에서 가까운 오창 중심상가·구오창·2산단 (먼 외곽은 뺌), 평일 점심에 여는 곳, 1인 1만~1만5천원 위주 (3만원까지는 '가끔'), 여럿이 가기 좋은 곳
# (이름, 분류, 대표 메뉴, 동네, 주소, 어울리는 날, 쉬는 요일)
SEED = [
    ("명장국밥 오창본점", "국밥·탕", "수육국밥 · 짬뽕순대국밥", "오창 중심상가", "중심상업로 52-5", "국물,든든", ""),
    ("우미솥 오창본점", "국밥·탕", "한우 소국밥 12,000원 · 설렁탕 10,000원", "오창 2산단", "2산단1로 14", "국물,든든", ""),
    ("장이네해물칼국수", "면", "해물칼국수", "오창 중심상가", "중심상업로 52-5", "국물", ""),
    ("한신우동 오창점", "면", "즉석우동 8,000원 · 왕돈까스 12,000원", "오창 중심상가", "중심상업로 31-10", "국물", ""),
    ("무이안 오창본점", "면", "소고기 쌀국수 10,500원 · 왕갈비 쌀국수 12,500원", "오창 중심상가", "중심상업로 66-18", "국물", ""),
    ("쿄우노식당 오창호수공원본점", "일식", "돈코츠라멘 10,000원 · 돈까스덮밥 15,000원", "호수공원", "양청택지로 121", "국물", "월"),
    ("풍차두루치기", "한식", "제육쌈밥정식 14,000원 · 김치찌개 9,000원", "오창 중심상가", "중심상업2로 9-50", "든든", ""),
    ("우뜸해장국 오창본점", "국밥·탕", "뼈해장국 12,000원 · 선지해장국 11,000원", "오창 중심상가", "중심상업로 63", "국물,든든", "화"),
    ("소보양본가 오창점", "국밥·탕", "소보양탕 10,000원 · 얼큰소고기탕 9,000원", "양청리", "양청리 816-4", "국물,든든", ""),
    ("표가네명품순두부", "한식", "해물순두부 11,000원 · 떡갈비 12,000원", "구오창", "두릉유리로 1118", "국물", ""),
    ("해물화짬뽕", "면", "화짬뽕 12,000원 · 유니짜장 8,000원", "오창 중심상가", "양청리 800-1", "국물", "월"),
    ("권가제면소 오창점", "일식", "수제 돈카츠 12,000원 · 유부우동 9,000원", "오창 중심상가", "양청리 798-7", "국물", "월"),
    ("동서식당", "국밥·탕", "소머리국밥 10,000원 · 순대국밥 9,000원", "구오창", "장대로", "국물,든든", "금"),
    ("이정옥칼국수 청주오창점", "면", "닭칼국수 8,000원 · 칼만두국 9,000원", "팔결로", "팔결로 713-7", "국물", ""),
    ("생극해장국 오창점", "국밥·탕", "선지해장국", "구오창", "공항로 1025", "국물,든든", ""),
    ("순대국가불족발", "국밥·탕", "순대국밥 9,000원", "구오창", "창리1길 7-1", "국물,든든", ""),
    ("진교동짬뽕 오창본점", "면", "짬뽕", "구오창", "두릉유리로 1100", "국물", ""),
    ("가온초밥", "일식", "모둠초밥 13,500원", "양청리", "양청2안길 27", "시원,특별", ""),
]
WD = "월화수목금토일"


# ---------- 그림 ----------
@st.cache_resource(show_spinner=False)
def _svg(code: str) -> str:
    path = os.path.join(_DIR, f"{code}.svg")
    if not os.path.exists(path):
        return ""
    with open(path, "rb") as f:
        return "data:image/svg+xml;base64," + base64.b64encode(f.read()).decode()


def img(code: str, size: str = "1.1em", cls: str = "lz-e") -> str:
    uri = _svg(code)
    return f'<img class="{cls}" src="{uri}" style="width:{size};height:{size}" alt="">' if uri else ""


def icon_of(name: str, cat: str, menu: str) -> str:
    """메뉴(없으면 가게 이름)에서 가장 먼저 나온 음식 말로 그림을 고름."""
    for text in (str(menu), str(name)):
        if text.split()[:1] == ["회"]:
            return "1f41f"
        hits = [(text.index(w), -len(w), code) for words, code in ICON_WORDS for w in words.split() if w in text]
        if hits:
            return min(hits)[2]
    return CAT_ICON.get(cat, "1f37d")


# ---------- 날씨 ----------
def _kind(code: int | None) -> str:
    if code is None:
        return ""
    if code in (71, 73, 75, 77, 85, 86):
        return "눈"
    if code in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99):
        return "비"
    if code in (0, 1):
        return "맑음"
    if code == 2:
        return "구름 조금"
    return "흐림"


WX_ICON = {"눈": "2744", "비": "2614", "맑음": "2600", "구름 조금": "26c5", "흐림": "2601"}


@st.cache_data(ttl=600, show_spinner=False)
def _fetch_weather(day: str) -> dict:
    url = ("https://api.open-meteo.com/v1/forecast?"
           f"latitude={LAT}&longitude={LON}&current=temperature_2m,weather_code"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
           "&timezone=Asia%2FSeoul&forecast_days=1")
    req = urllib.request.Request(url, headers={"User-Agent": "equip-util-lunch"})
    with urllib.request.urlopen(req, timeout=3) as r:  # noqa: S310 - 고정 주소
        return json.loads(r.read().decode())


def parse_weather(raw: dict) -> dict:
    cur, daily = raw.get("current") or {}, raw.get("daily") or {}

    def first(k):
        v = daily.get(k)
        return v[0] if isinstance(v, list) and v else None

    code_day, code_now = first("weather_code"), cur.get("weather_code")
    rain_p = first("precipitation_probability_max")
    kind = now = _kind(code_now)
    day_kind = _kind(code_day)
    if kind not in ("비", "눈") and day_kind in ("비", "눈") and (rain_p is None or rain_p >= 50):
        kind = day_kind  # 지금은 안 와도 오늘 비·눈 예보
    temp, tmax = cur.get("temperature_2m"), first("temperature_2m_max")
    return {"kind": kind, "now": now, "temp": temp, "max": tmax, "min": first("temperature_2m_min")}


_WX_RETRY = globals().get("_WX_RETRY") or [0.0]


def weather(today: dt.date | None = None) -> dict:
    """오늘 오창 날씨. 받아오지 못하면 빈 dict (그래도 화면은 그대로 나옴)."""
    today = today or dt.date.today()
    if time.monotonic() < _WX_RETRY[0]:
        return {}
    try:
        return parse_weather(_fetch_weather(today.isoformat()))
    except Exception:  # noqa: BLE001 - 날씨는 덤. 5분 동안은 다시 묻지 않음 (화면마다 3초씩 기다리지 않게)
        _WX_RETRY[0] = time.monotonic() + 300
        return {}


def mood(wx: dict, day: dt.date) -> str:
    """오늘의 분위기: 비 / 눈 / 추움 / 더움 / '' (날씨 우선, 그다음 요일)."""
    kind, t = wx.get("kind", ""), wx.get("max")
    if t is None:
        t = wx.get("temp")
    if kind in ("비", "눈"):
        return kind
    if t is not None and t <= COLD_MAX:
        return "추움"
    if t is not None and t >= HOT_MAX:
        return "더움"
    return ""


def is_cold(wx: dict, day: dt.date) -> bool:
    """찬 음식을 뺄 날: 눈이 오거나 낮 최고 12도 이하 (비 오는 겨울날 포함). 기온을 모르면 11~3월."""
    t = wx.get("max") if wx.get("max") is not None else wx.get("temp")
    if wx.get("kind") == "눈":
        return True
    return t <= COLD_MAX if t is not None else day.month in (11, 12, 1, 2, 3)


def cold_food(r) -> bool:
    """초밥·회·냉면·막국수처럼 찬 음식이 대표인 곳. 이름이 냉면집이면 따뜻한 메뉴가 있어도 찬 음식으로 봄."""
    tags, name, menu = str(r["tags"]).split(","), str(r["name"]), str(r["menu"])
    if "시원" in tags or any(w in name for w in COLD_WORDS):
        return True
    return "국물" not in tags and (menu.split()[:1] == ["회"] or any(w in menu for w in COLD_WORDS))


def briefing(wx: dict, day: dt.date) -> tuple[str, str]:
    """(날씨 부분, 한마디) — 접속 화면 한 줄과 점심 화면 말풍선."""
    # 날씨를 못 받아온 날은 날짜로
    soon = " 소식" if wx.get("kind") in ("비", "눈") and wx.get("now", wx["kind"]) != wx["kind"] else ""  # 예보만 있고 아직 안 옴
    head = f"오창 {wx['kind']}{soon}" if wx.get("kind") else f"{day.month}월 {day.day}일 {WD[day.weekday()]}요일"
    if wx.get("temp") is not None:
        head += f" · {round(wx['temp'])}°C"
    m, wd = mood(wx, day), day.weekday()
    if m == "비":
        say = "뜨끈한 국물 생각나는 날이에요"
    elif m == "눈":
        say = "눈 오는 날엔 따끈한 국물이죠"
    elif m == "추움":
        say = "쌀쌀한 날엔 든든한 국밥이 최고예요"
    elif m == "더움":
        say = "더운 날엔 시원한 한 그릇 어때요"
    elif wd == 0:
        say = "한 주 시작은 든든하게 가요"
    elif wd == 4:
        say = "금요일엔 조금 특별하게 가 볼까요"
    elif wd >= 5:
        say = "주말엔 푹 쉬세요"
    else:
        say = "오늘 점심도 맛있게 드세요"
    return head, say


def short_say(wx: dict, day: dt.date) -> str:
    """접속 화면 한 줄용 짧은 말 (뒤에 '○○ 어때요?'가 붙음. 휴대폰에서도 한 줄에 들어가게)."""
    by_mood = {"비": "뜨끈한 국물 생각나는 날", "눈": "눈 오는 날엔 따끈하게", "추움": "쌀쌀한 날엔 든든하게", "더움": "더운 날엔 시원하게"}
    by_day = {0: "한 주 시작은 든든하게", 4: "금요일엔 조금 특별하게"}
    return by_mood.get(mood(wx, day)) or by_day.get(day.weekday(), "오늘 점심은")


def wx_icon(wx: dict, day: dt.date) -> str:
    if wx.get("kind"):
        return WX_ICON.get(wx["kind"], "26c5")
    return "1f37d"


# ---------- 데이터 ----------
def _cols(t: str) -> list[str]:
    return db.cols(t)


@st.cache_data(ttl=60, show_spinner=False)
def _read(t: str, ver: int) -> pd.DataFrame:
    df = db.get_store().read(t)
    for c in _cols(t):
        if c not in df.columns:
            df[c] = ""
    return df[_cols(t)].astype(str)


_VER = globals().get("_VER") or [0]


def _bump() -> None:
    _VER[0] += 1


def _row(t: str, rec: dict) -> list:
    return [str(rec.get(c, "") if rec.get(c) is not None else "") for c in _cols(t)]


def _now() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat(sep=" ")


def _new_id(prefix: str, *parts: str) -> str:
    return prefix + hashlib.md5("|".join(parts + (_now(), str(random.random()))).encode()).hexdigest()[:8]


_SEED_LOCK = globals().get("_SEED_LOCK") or threading.Lock()


def places(include_closed: bool = False) -> pd.DataFrame:
    df = _read(PLACES, _VER[0]).copy()
    df = df[df["id"].str.strip() != ""]
    if df.empty:  # 처음 한 번: 조사한 맛집을 넣음 (가게는 지우지 않고 '닫음'으로만 숨기므로 다시 들어가지 않음)
        with _SEED_LOCK:
            if db.get_store().read(PLACES)["id"].astype(str).str.strip().ne("").sum() == 0:
                seed()
        df = _read(PLACES, _VER[0]).copy()
        df = df[df["id"].str.strip() != ""]
    df["status"] = df["status"].where(df["status"].isin(STATUS), "추천")
    df["cat"] = df["cat"].where(df["cat"].isin(CATS), "기타")
    df["like_list"] = df["likes"].map(lambda s: [x for x in str(s).split(",") if x.strip()])
    df["like_n"] = df["like_list"].map(len)
    df["icon"] = [i if i and os.path.exists(os.path.join(_DIR, f"{i}.svg")) else icon_of(n, c, m)
                  for i, n, c, m in zip(df["icon"], df["name"], df["cat"], df["menu"])]
    if not include_closed:
        df = df[df["status"] != "닫음"]
    return df.reset_index(drop=True)


def seed() -> None:
    now = _now()
    rows = []
    for i, (name, cat, menu, area, addr, tags, off) in enumerate(SEED, start=1):
        rows.append(_row(PLACES, dict(id=f"L{i:03d}", name=name, cat=cat, menu=menu, area=area, addr=addr, tags=tags,
                                      icon=icon_of(name, cat, menu), status="추천", likes="", added_by="처음 목록",
                                      created_at=now, note=f"휴무:{off}" if off else "")))
    db.get_store().append(PLACES, rows)
    _read.clear()
    _bump()


def votes(day: dt.date | None = None) -> pd.DataFrame:
    df = _read(VOTES, _VER[0]).copy()
    df = df[df["id"].str.strip() != ""]
    if day is not None:
        df = df[df["date"] == day.isoformat()]
    return df.reset_index(drop=True)


def vote(day: dt.date, who: str, place_id: str) -> None:
    """한 사람이 하루에 한 곳. 같은 곳을 다시 누르면 취소, 다른 곳을 누르면 옮김."""
    who = who.strip()
    if not who:
        return
    store = db.get_store()
    rid = f"{day.isoformat()}|{who}"
    cur = votes(day)
    mine = cur[cur["who"] == who]
    if not mine.empty and mine.iloc[0]["place_id"] == place_id:
        store.delete_ids(VOTES, [rid])
    elif not mine.empty:
        store.update_rows(VOTES, {rid: _row(VOTES, dict(id=rid, date=day.isoformat(), place_id=place_id, who=who,
                                                        at=_now()))})
    else:
        store.append(VOTES, [_row(VOTES, dict(id=rid, date=day.isoformat(), place_id=place_id, who=who, at=_now()))])
    _read.clear()
    _bump()


def add_place(name: str, cat: str, menu: str, area: str, tags: list[str], who: str, status: str = "추천") -> str:
    rid = _new_id("L", name)
    db.get_store().append(PLACES, [_row(PLACES, dict(
        id=rid, name=name.strip(), cat=cat, menu=menu.strip(), area=area.strip(), addr="",
        tags=",".join(t for t in tags if t in TAGS), icon=icon_of(name, cat, menu), status=status, likes="",
        added_by=who.strip() or "팀원", created_at=_now(), note=""))])
    _read.clear()
    _bump()
    return rid


def _update_place(pid: str, **kv) -> None:
    df = places(include_closed=True)
    hit = df[df["id"] == pid]
    if hit.empty:
        return
    rec = hit.iloc[0].to_dict()
    rec.update(kv)
    db.get_store().update_rows(PLACES, {pid: _row(PLACES, rec)})
    _read.clear()
    _bump()


def like(pid: str, who: str) -> None:
    """추천해요 (한 사람 한 번, 다시 누르면 취소). 후보는 3개가 모이면 추천 목록으로."""
    who = who.strip() or "팀원"
    df = places(include_closed=True)
    hit = df[df["id"] == pid]
    if hit.empty:
        return
    likes = list(hit.iloc[0]["like_list"])
    likes = [x for x in likes if x != who] if who in likes else likes + [who]
    status = hit.iloc[0]["status"]
    if status == "후보" and len(likes) >= LIKE_TO_JOIN:
        status = "추천"
    _update_place(pid, likes=",".join(likes), status=status)


def close_place(pid: str) -> None:
    _update_place(pid, status="닫음")


# ---------- 추천 ----------
def visited(all_votes: pd.DataFrame, before: dt.date) -> dict[str, dt.date]:
    """그날 투표 1등 = 그날 간 곳. {가게 ID: 마지막으로 간 날}."""
    out: dict[str, dt.date] = {}
    if all_votes.empty:
        return out
    for d, g in all_votes.groupby("date"):
        try:
            day = dt.date.fromisoformat(str(d))
        except ValueError:
            continue
        if day >= before:
            continue
        top = g["place_id"].value_counts()
        pid = top.index[0]
        if pid not in out or out[pid] < day:
            out[pid] = day
    return out


def _weights(df: pd.DataFrame, m: str, day: dt.date, last: dict[str, dt.date]) -> tuple[list[float], list[str]]:
    ws, why = [], []
    wd = day.weekday()
    for _, r in df.iterrows():
        tags = set(str(r["tags"]).split(","))
        w, reason = 1.0, ""
        if m in ("비", "눈") and "국물" in tags:
            w, reason = w * 3.0, f"{m} 오는 날 국물"
        elif m == "추움" and ("국물" in tags or r["cat"] == "국밥·탕"):
            w, reason = w * 3.0, "추운 날 따끈하게"
        elif m == "더움" and "시원" in tags:
            w, reason = w * 3.0, "더운 날 시원하게"
        if "가끔" in tags:
            w *= 0.2
        if m:
            pass  # 비·눈·추위·더위가 있는 날은 요일보다 날씨가 먼저
        elif wd == 0 and "든든" in tags:
            w *= 1.8
            reason = reason or "월요일은 든든하게"
        elif wd == 4 and "특별" in tags:
            w *= 2.0
            reason = reason or "금요일은 특별하게"
        gone = last.get(r["id"])
        if gone is not None and (day - gone).days < 7:
            w = 0.0  # 1주일 안에 간 곳은 뺌
        elif gone is not None and (day - gone).days >= 14:
            w *= 1.4
            reason = reason or "2주 넘게 안 간 곳"
        w *= 1 + 0.15 * min(int(r["like_n"]), 6)
        if not reason and int(r["like_n"]) >= 2:
            reason = f"팀 추천 {int(r['like_n'])}"
        ws.append(w)
        why.append(reason or "오늘의 뽑기")
    return ws, why


_DAY: dict = globals().get("_DAY") or {}  # {(날짜, roll): [(가게 ID, 이유)]} 하루 동안 고정


def picks(day: dt.date, wx: dict, n: int = 3, roll: int = 0) -> list[dict]:
    """오늘의 추천 n곳. 같은 날 같은 roll 이면 누가 봐도 같은 결과.
    낮에 날씨가 바뀌거나 '추천해요'가 늘어도 기본 추천(roll 0)은 그날 처음 정한 대로 둠 (투표가 흩어지지 않게)."""
    df = places()
    df = df[df["status"] == "추천"].reset_index(drop=True)
    if not df.empty:  # 비고에 '휴무:월' 처럼 적힌 쉬는 요일
        off = df["note"].map(lambda t: "".join(re.findall(r"휴무:([월화수목금토일,]+)", str(t))))
        df = df[~off.map(lambda t: WD[day.weekday()] in t)].reset_index(drop=True)
    if not df.empty and is_cold(wx, day):
        df = df[~df.apply(cold_food, axis=1)].reset_index(drop=True)
    if df.empty:
        return []
    last = visited(votes(), day)
    by_id = {r["id"]: r for r in df.to_dict("records")}
    pin = _DAY.get(day) if roll == 0 else None
    if not pin or any(i not in by_id for i, _ in pin):
        ws, why = _weights(df, mood(wx, day), day, last)
        if sum(w > 0 for w in ws) < 3:  # 갈 만한 곳이 3곳도 안 남으면 최근에 간 곳도 다시
            ws = [w or 0.05 for w in ws]
        rng = random.Random(f"lunch-{day.isoformat()}-{roll}")
        pool, pin = list(range(len(df))), []
        while pool and len(pin) < 3:
            k = rng.choices(range(len(pool)), weights=[ws[i] for i in pool], k=1)[0]
            i = pool.pop(k)
            pin.append((df.at[i, "id"], why[i]))
        if roll == 0 and wx:
            _DAY.clear()
            _DAY[day] = pin
    return [{**by_id[i], "why": y, "last": last.get(i)} for i, y in pin[:n]]


def tally(day: dt.date) -> list[tuple[str, int, list[str]]]:
    """[(가게 ID, 표 수, 누른 사람들)] 많은 순."""
    v = votes(day)
    if v.empty:
        return []
    out = [(pid, len(g), list(g["who"])) for pid, g in v.groupby("place_id")]
    return sorted(out, key=lambda x: (-x[1], x[0]))


def login_sky() -> str:
    """접속 화면 배경에 내릴 것: 지금 오창에 실제로 오고 있으면 '비' / '눈', 아니면 ''. (예보만 있으면 안 내림)"""
    if not db.get_settings().get("lunch_on", True):
        return ""
    now = weather().get("now", "")
    return now if now in ("비", "눈") else ""


def login_line(day: dt.date | None = None) -> dict | None:
    """접속 화면 한 줄에 쓸 값: 날씨 + 오늘의 1순위 (투표 1등이 있으면 그것)."""
    day = day or dt.date.today()
    if not db.get_settings().get("lunch_on", True) or day.weekday() >= 5:
        return None
    wx = weather(day)
    head = briefing(wx, day)[0]
    name = ""
    t = tally(day)
    if t:
        df = places()
        hit = df[df["id"] == t[0][0]]
        name = hit.iloc[0]["name"] if not hit.empty else ""
    if not name:
        p = picks(day, wx, n=1)
        name = p[0]["name"] if p else ""
    return {"icon": wx_icon(wx, day), "head": head, "say": short_say(wx, day), "name": short_name(name)}


def short_name(name: str) -> str:
    """'명장국밥 오창본점' → '명장국밥' (한 줄에 짧게)."""
    parts = str(name).split()
    if len(parts) > 1 and any(w in parts[-1] for w in ("점", "본점", "지점")):
        return " ".join(parts[:-1])
    return str(name)
