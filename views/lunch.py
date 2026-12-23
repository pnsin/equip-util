"""쉬어가기 › 오늘의 점심 화면 + 접속 화면 날씨 한 줄 (core/lunch.py).

장비 화면과 섞이지 않게 이 파일 안에서만 그립니다 (CSS 도 lz- 로 시작하는 이름만 씀).
"""
from __future__ import annotations

import base64
import datetime as dt
import html
import random

import pandas as pd
import streamlit as st

from core import db
from core import lunch as L
from ui_style import page_header
from views.common import search_box, soft_pills

E = html.escape
AV_COLORS = ["#D97757", "#4A6B5D", "#D4A359", "#8A2E5A", "#2C5470", "#4C3575", "#9A3412", "#1E4D3B"]

MASCOT = """<svg class="lz-mascot" viewBox="0 0 64 64" aria-hidden="true">
<path d="M22 14c-3 4 3 6 0 10M32 10c-3 4 3 6 0 10M42 14c-3 4 3 6 0 10" stroke="#E0B79F" stroke-width="2.6" fill="none" stroke-linecap="round"/>
<ellipse cx="32" cy="31" rx="24" ry="6" fill="#FFF7EE"/>
<path d="M8 31h48c0 15-11 25-24 25S8 46 8 31z" fill="#F08A63"/>
<path d="M8 31h48c-.3 2-1 4-1.8 6H9.8C9 35 8.3 33 8 31z" fill="#D9694A"/>
<circle cx="24" cy="43" r="2.6" fill="#3A2A22"/><circle cx="40" cy="43" r="2.6" fill="#3A2A22"/>
<circle cx="24.9" cy="42.1" r=".9" fill="#fff"/><circle cx="40.9" cy="42.1" r=".9" fill="#fff"/>
<path d="M29 47q3 3 6 0" stroke="#3A2A22" stroke-width="2" fill="none" stroke-linecap="round"/>
<ellipse cx="18.5" cy="47.5" rx="3.4" ry="2" fill="#FFB3A1"/><ellipse cx="45.5" cy="47.5" rx="3.4" ry="2" fill="#FFB3A1"/>
<rect x="24" y="55" width="16" height="4" rx="2" fill="#D9694A"/></svg>"""

CSS = """<style>
.lz-e {vertical-align: -0.16em; display: inline-block;}
.lz-chips {display: flex; gap: 8px; justify-content: flex-end; flex-wrap: wrap;}
.lz-chip {background: #fff; border: 1px solid #DCD8CE; border-radius: 999px; padding: 6px 14px; font-size: .9rem;
  font-weight: 700; display: inline-flex; align-items: center; gap: 6px; white-space: nowrap; color: #191918;}
.lz-bubble-row {display: flex; align-items: center; gap: 14px; margin: 0 0 4px;}
.lz-mascot {width: 58px; height: 58px; flex: none; animation: lz-bob 2.4s ease-in-out infinite;}
@keyframes lz-bob {50% {transform: translateY(-4px);}}
.lz-bubble {position: relative; background: #fff; border: 1px solid #ECE8DF; border-radius: 18px; padding: 11px 20px;
  font-size: 1.05rem; font-weight: 700; box-shadow: 0 2px 10px rgba(25,25,24,.04); color: #191918;}
.lz-bubble::before {content: ""; position: absolute; left: -8px; top: 50%; width: 14px; height: 14px; background: #fff;
  border-left: 1px solid #ECE8DF; border-bottom: 1px solid #ECE8DF; transform: translateY(-50%) rotate(45deg);}
.lz-bubble b {color: #C26344;}
.lz-pick {text-align: center; display: flex; flex-direction: column; align-items: center; gap: 7px; padding: 4px 2px 2px;}
.lz-face {width: 82px; height: 82px; border-radius: 50%; display: grid; place-items: center;}
.lz-tag {font-size: .74rem; font-weight: 700; padding: 3px 10px; border-radius: 999px; white-space: nowrap;}
.lz-pick .lz-nm {font-size: 1.12rem; font-weight: 800; color: #191918; word-break: keep-all; line-height: 1.3;}
.lz-menu {font-size: .88rem; color: #55514A; font-weight: 600; word-break: keep-all;}
.lz-where {font-size: .82rem; color: #736F66;}
.lz-why {background: #FEF3C7; color: #92400E;}
.lz-votes {display: flex; justify-content: center; min-height: 26px; padding-left: 6px; margin-bottom: 3px;}
.lz-av {width: 26px; height: 26px; border-radius: 50%; font-size: .62rem; font-weight: 800; display: grid; place-items: center;
  color: #fff; border: 2px solid #fff; margin-left: -6px; letter-spacing: -.04em;}
.lz-none {margin-bottom: 3px; font-size: .78rem; color: #9A958B; line-height: 26px;}
.lz-panel {padding-bottom: 12px;}
.lz-panel .lz-h {font-size: .95rem; font-weight: 800; text-align: center; margin: 0 0 10px;}
.lz-panel .lz-h small {font-size: .76rem; color: #736F66; font-weight: 600;}
.lz-vbar {display: grid; grid-template-columns: 22px 1fr 36px; align-items: center; gap: 8px; font-size: .88rem; font-weight: 700; margin: 7px 0;}
.lz-vbar .bar {height: 26px; border-radius: 8px; background: #F2EFE9; position: relative; overflow: hidden;}
.lz-vbar .bar i {position: absolute; inset: 0 auto 0 0; border-radius: 8px;}
.lz-vbar .bar span {position: relative; line-height: 26px; padding-left: 10px; font-size: .82rem; white-space: nowrap;}
.lz-lead {text-align: center; font-size: .82rem; color: #55514A; margin-top: 8px;}
.lz-lead b {color: #C2410C;}
.lz-empty {text-align: center; font-size: .85rem; color: #736F66; padding: 10px 0;}
.lz-cand {display: flex; align-items: center; gap: 10px; font-size: .88rem;}
.lz-cand .nm {font-weight: 800;} .lz-cand .sub {font-size: .76rem; color: #736F66;}
[class*="st-key-lz_card_"] {background: #fff; border: 1px solid #ECE8DF; border-radius: 14px;
  box-shadow: 0 2px 10px rgba(25,25,24,.04); padding: 14px 14px 14px !important; height: 100%;}
[class*="st-key-lz_card_"] button {width: 100%; height: 40px; border-radius: 10px; font-weight: 700;}
/* 내가 고른 곳: 연한 살구 바탕 + 진한 주황 글자 (앱 고르기 알약과 같은 색) */
.stApp [class*="st-key-lz_v_"] button[kind="primary"], .stApp [class*="st-key-lz_like_"] button[kind="primary"],
.stApp .st-key-lz_row_like button[kind="primary"] {background: #FCE7DD !important; border: 1px solid #F3C3AE !important; box-shadow: none !important;}
.stApp [class*="st-key-lz_v_"] button[kind="primary"] *, .stApp [class*="st-key-lz_like_"] button[kind="primary"] *,
.stApp .st-key-lz_row_like button[kind="primary"] * {color: #C2410C !important;}
.st-key-lz_side, .st-key-lz_list {background: #fff; border: 1px solid #ECE8DF; border-radius: 14px;
  box-shadow: 0 2px 10px rgba(25,25,24,.04); padding: 14px 16px !important;}
.st-key-lz_cand_box {background: #fff; border: 1px solid #ECE8DF; border-radius: 14px; box-shadow: 0 2px 10px rgba(25,25,24,.04); padding: 14px 16px !important;}
.st-key-lz_acts button {height: 40px; border-radius: 10px; font-weight: 700; width: 100%;}
.st-key-lz_acts .st-key-lz_add button {background: #D97757; color: #fff; border: none; box-shadow: 0 3px 10px rgba(217,119,87,.25);}
.st-key-lz_acts .st-key-lz_add button p {color: #fff;}
.st-key-lz_tools {align-items: center; gap: .5rem; flex-wrap: wrap;}
.st-key-lz_tools [data-testid="stElementContainer"]:has(.lz-ttl) {width: auto !important;}
.lz-ttl {font-size: .98rem; font-weight: 800; white-space: nowrap; margin-right: 6px;}
.st-key-lz_tools > [data-testid="stLayoutWrapper"] {flex: 0 0 auto; width: auto !important;}
.st-key-lz_tools > [data-testid="stLayoutWrapper"]:has(.st-key-lz_q) {margin-left: auto;}
.st-key-lz_tools .st-key-lz_q {width: 200px !important;}
.st-key-lz_rowacts button {height: 36px; border-radius: 10px; font-weight: 700;}
@media (max-width: 640px) {
  .lz-bubble {font-size: .92rem; padding: 9px 14px;} .lz-mascot {width: 48px; height: 48px;}
  .lz-chip.d {display: none;}
  .st-key-lz_tools > [data-testid="stLayoutWrapper"] {flex: 1 1 100%; width: 100% !important;}
  .st-key-lz_tools .st-key-lz_q {width: 100% !important;}
  .lz-face {width: 62px; height: 62px;}
}
</style>"""

BRIEF_CSS = """<style>
/* 접속 화면 아래 날씨 한 줄 (2026-12-23 노신: 로그인 카드보다 좁게, 날씨는 고정, 글씨만 동동 흘러가게) */
.lz-brief {max-width: 370px; margin: 0 auto; display: flex; align-items: center; gap: 0; position: relative; z-index: 10;
  background: rgba(255,255,255,.74); border: 1px solid rgba(255,255,255,.95); border-radius: 999px; padding: 5px 8px 5px 13px;
  box-shadow: 0 4px 14px rgba(25,25,24,.05); font-size: .74rem; color: #55514A; overflow: hidden;}
.lz-brief .wx {flex: none; font-weight: 700; color: #3A3833; white-space: nowrap; display: inline-flex; align-items: center; gap: 5px;}
.lz-brief .sep {flex: none; width: 1px; height: 12px; background: #D6D0C4; margin: 0 6px 0 8px;}
.lz-brief .mq {flex: 1; overflow: hidden; white-space: nowrap; position: relative;
  -webkit-mask-image: linear-gradient(90deg, transparent, #000 3%, #000 97%, transparent);
          mask-image: linear-gradient(90deg, transparent, #000 3%, #000 97%, transparent);}
.lz-brief .track {display: inline-flex; margin-left: 6px; animation: lz-flow 16s linear infinite;}
.lz-brief .track span {padding-right: 46px; display: inline-flex; align-items: center; gap: 4px; animation: lz-float 2.6s ease-in-out infinite;}
.lz-brief .track b {color: #C26344; font-weight: 700;}
.lz-brief:hover .track {animation-play-state: paused;}
@keyframes lz-flow {from {transform: translateX(0);} to {transform: translateX(-50%);}}
@keyframes lz-float {50% {transform: translateY(-1.5px);}}
@media (prefers-reduced-motion: reduce) {.lz-brief .track, .lz-brief .track span {animation: none;}}
@media (max-width: 640px) {.lz-brief {max-width: calc(100% - 22px); font-size: .68rem; padding: 5px 6px 5px 10px;} .lz-brief .sep {margin: 0 3px 0 6px;} .lz-brief .wx {gap: 3px;}}
</style>"""


def _initial(name: str) -> str:
    name = str(name).strip()
    return name[-2:] if len(name) >= 3 else name


def _avatars(names: list[str]) -> str:
    if not names:
        return '<span class="lz-none">아직 아무도 안 눌렀어요</span>'
    shown = names[:4]
    out = "".join(f'<span class="lz-av" style="background:{AV_COLORS[sum(map(ord, n)) % len(AV_COLORS)]}" title="{E(n)}">'
                  f'{E(_initial(n))}</span>' for n in shown)
    if len(names) > 4:
        out += f'<span class="lz-av" style="background:#B5AFA3">+{len(names) - 4}</span>'
    return f'<div class="lz-votes">{out}</div>'


def _me() -> str:
    return str(st.session_state.get("lz_me") or "").strip()


def _pick_html(p: dict, voters: list[str]) -> str:
    fg, bg = L.CAT_COLOR.get(p["cat"], ("#55514A", "#F2EFE9"))
    why_cls = "lz-tag lz-why"
    why_icon = "2614" if "비" in p["why"] else "2744" if "눈" in p["why"] else "2728"
    where = E(p.get("area") or "오창")
    return (f'<div class="lz-pick"><div class="lz-face" style="background:{bg}">{L.img(p["icon"], "46px")}</div>'
            f'<span class="lz-tag" style="background:{bg};color:{fg}">{E(p["cat"])}</span>'
            f'<div class="lz-nm" title="{E(p["name"])}">{E(L.short_name(p["name"]))}</div><div class="lz-menu">{E(p["menu"])}</div>'
            f'<div class="lz-where">📍 {where}</div>'
            f'<span class="{why_cls}">{L.img(why_icon, "1em")} {E(p["why"])}</span>{_avatars(voters)}</div>')


@st.dialog("맛집 추가")
def _add_dialog() -> None:
    name = st.text_input("가게 이름", placeholder="예: 오창 OO식당")
    cat = st.pills("분류", L.CATS, default=L.CATS[0], key="lz_new_cat")
    menu = st.text_input("대표 메뉴", placeholder="예: 김치찌개 9,000원")
    area = st.text_input("동네", placeholder="예: 오창 중심상가, 호수공원")
    tags = st.pills("어울리는 날 (여러 개 골라도 돼요)", L.TAGS, selection_mode="multi", key="lz_new_tags",
                    help="국물 = 비·눈·추운 날 먼저 / 시원 = 더운 날 먼저 / 든든 = 월요일 / 특별 = 금요일 / 가끔 = 1만5천원이 넘어 드물게만")
    if st.button("추가하기", type="primary", width="stretch", disabled=not name.strip()):
        L.add_place(name, cat or L.CATS[-1], menu, area, list(tags or []), _me())
        st.rerun()


@st.dialog("오늘은 여기!")
def _one_dialog(day: dt.date, wx: dict) -> None:
    p = L.picks(day, wx, n=1, roll=random.randint(1000, 10 ** 6))
    if not p:
        st.write("맛집이 아직 없어요.")
        return
    st.markdown(CSS + _pick_html(p[0], []), unsafe_allow_html=True)
    if st.button("여기로 투표하기", type="primary", width="stretch", disabled=not _me(),
                 help=None if _me() else "위에서 내 이름을 먼저 골라 주세요"):
        L.vote(day, _me(), p[0]["id"])
        st.rerun()


def _vote_panel(day: dt.date, tl, names: dict) -> None:
    total = sum(n for _, n, _ in tl)
    title = f'<div class="lz-panel"><div class="lz-h">{L.img("1f5f3")} 오늘의 투표 <small>· {total}명</small></div>'
    with st.container(key="lz_side"):
        if not tl:
            st.markdown(title + '<div class="lz-empty">아직 투표가 없어요. 첫 번째로 눌러 보세요!</div></div>', unsafe_allow_html=True)
            return
        top = tl[0][1]
        rows = []
        for i, (pid, n, _) in enumerate(tl[:5]):
            info = names.get(pid, {})
            fg, bg = L.CAT_COLOR.get(info.get("cat", ""), ("#55514A", "#F2EFE9"))
            rows.append(f'<div class="lz-vbar">{L.img(info.get("icon", "1f37d"), "20px")}<div class="bar">'
                        f'<i style="width:{n / top * 100:.0f}%;background:{"#FCE7DD" if i == 0 else bg}"></i>'
                        f'<span>{E(L.short_name(info.get("name", "?")))}</span></div>'
                        f'<span style="color:{"#C2410C" if i == 0 else "#3A3833"}">{n}표</span></div>')
        lead = L.short_name(names.get(tl[0][0], {}).get("name", ""))
        josa = db._josa(lead, "이가")[len(lead):]
        tie = len(tl) > 1 and tl[1][1] == top
        say = "막상막하! 한 표가 결정해요" if tie else f"지금은 <b>{E(lead)}</b>{josa} 1등!"
        st.markdown(title + "".join(rows) + f'<div class="lz-lead">{L.img("1f525")} {say}</div></div>',
                    unsafe_allow_html=True)


def _candidates(df: pd.DataFrame) -> None:
    cand = df[df["status"] == "후보"]
    with st.container(key="lz_cand_box"):
        st.markdown(f'<div class="lz-panel"><div class="lz-h">{L.img("1f195")} 새로 들어온 후보 <small>· 추천해요 {L.LIKE_TO_JOIN}개면 합류</small></div></div>',
                    unsafe_allow_html=True)
        if cand.empty:
            st.markdown('<div class="lz-empty">매달 새로 생긴 맛집이 여기 올라와요</div>', unsafe_allow_html=True)
            return
        for _, r in cand.head(4).iterrows():
            c1, c2 = st.columns([3, 1.3], vertical_alignment="center")
            c1.markdown(f'<div class="lz-cand">{L.img(r["icon"], "26px")}<div><div class="nm">{E(r["name"])}</div>'
                        f'<div class="sub">{E(r["menu"])}{" · " + E(r["area"]) if r["area"] else ""}</div></div></div>',
                        unsafe_allow_html=True)
            mine = _me() in r["like_list"]
            if c2.button(f"추천해요 {r['like_n']}", key=f"lz_like_{r['id']}", icon=":material/thumb_up:",
                         type="primary" if mine else "secondary", disabled=not _me(), width="stretch"):
                L.like(r["id"], _me())
                st.rerun()


@st.fragment(run_every=60)  # 다른 분의 투표가 1분 안에 보이게 (시트는 모두 합쳐 1분에 한 번만 읽음)
def _today(day: dt.date, wx: dict) -> None:
    roll = int(st.session_state.get("lz_roll", 0))
    ps = L.picks(day, wx, roll=roll)
    tl = L.tally(day)
    voters = {pid: who for pid, _, who in tl}
    df = L.places(include_closed=True)
    names = {r["id"]: r for _, r in df.iterrows()}
    mine = ""
    if _me():
        v = L.votes(day)
        hit = v[v["who"] == _me()]
        mine = hit.iloc[0]["place_id"] if not hit.empty else ""
    left, right = st.columns([2.3, 1], gap="medium")
    with left:
        if not ps:
            st.markdown('<div class="lz-empty">추천할 맛집이 없어요. 아래에서 맛집을 추가해 주세요.</div>', unsafe_allow_html=True)
        cols = st.columns(len(ps) or 1, gap="small")
        for c, p in zip(cols, ps):
            with c, st.container(key=f"lz_card_{p['id']}"):
                st.markdown(_pick_html(p, voters.get(p["id"], [])), unsafe_allow_html=True)
                n = len(voters.get(p["id"], []))
                if st.button(f"갈래요 {n}" if n else "갈래요", key=f"lz_v_{p['id']}", icon=":material/front_hand:",
                             type="primary" if mine == p["id"] else "secondary", disabled=not _me(), width="stretch",
                             help=None if _me() else "위에서 내 이름을 먼저 골라 주세요"):
                    L.vote(day, _me(), p["id"])
                    st.rerun(scope="fragment")
        with st.container(key="lz_acts"):
            a1, a2, a3 = st.columns(3, gap="small")
            if a1.button("다시 뽑기", key="lz_reroll", icon=":material/casino:", width="stretch", help="나한테만 다른 3곳을 보여 줘요"):
                st.session_state["lz_roll"] = roll + 1
                st.rerun(scope="fragment")
            if a2.button("아무거나 하나만!", key="lz_one", icon=":material/auto_awesome:", width="stretch"):
                _one_dialog(day, wx)
            if a3.button("맛집 추가", key="lz_add", icon=":material/add:", width="stretch"):
                _add_dialog()
    with right:
        _vote_panel(day, tl, names)
        _candidates(df)


def _list(df: pd.DataFrame) -> None:
    df = df[df["status"] == "추천"]
    with st.container(key="lz_list"):
        with st.container(key="lz_tools", horizontal=True):
            st.markdown(f'<span class="lz-ttl">{L.img("1f37d")} 오창 맛집</span>', unsafe_allow_html=True)
            counts = df["cat"].value_counts()
            opts = ["전체"] + [c for c in L.CATS if counts.get(c, 0)]
            label = {o: (f"전체 {len(df)}곳" if o == "전체" else f"{o} {counts.get(o, 0)}") for o in opts}
            with st.container(key="lz_catpick"):
                cat = st.segmented_control("분류", opts, default="전체", key="lz_cat", format_func=label.get,
                                           label_visibility="collapsed")
            with st.container(key="lz_q"):
                q = search_box("lz_qbox", "가게·메뉴 찾기", width=200)
        soft_pills(".st-key-lz_catpick", colors=[("#C2410C", "#FCE7DD")] + [L.CAT_COLOR[c] for c in opts[1:]], width=100, phone_cols=3, keep=True)
        view = df if not cat or cat == "전체" else df[df["cat"] == cat]
        if q:
            view = view[view["name"].str.contains(q, case=False, regex=False) | view["menu"].str.contains(q, case=False, regex=False)]
        last = L.visited(L.votes(), dt.date.today())
        show = pd.DataFrame({
            "가게": view["name"], "분류": view["cat"], "대표 메뉴": view["menu"], "동네": view["area"],
            "팀 추천": view["like_n"].map(lambda n: f"👍 {n}" if n else ""),
            "최근에 간 날": view["id"].map(lambda i: f"{last[i].month}월 {last[i].day}일" if i in last else ""),
        }).reset_index(drop=True)
        ev = st.dataframe(show, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                          key="lz_table", height=min(38 * (len(show) + 1) + 4, 420))
        rows = ev.selection.rows if ev and ev.selection else []
        if rows:
            r = view.iloc[rows[0]]
            with st.container(key="lz_rowacts", horizontal=True, vertical_alignment="center"):
                st.markdown(f"**{E(r['name'])}**", unsafe_allow_html=True)
                mine = _me() in r["like_list"]
                if st.button(f"추천해요 {r['like_n']}", key="lz_row_like", icon=":material/thumb_up:",
                             type="primary" if mine else "secondary", disabled=not _me()):
                    L.like(r["id"], _me())
                    st.rerun()
                with st.popover("문 닫았어요", icon=":material/door_front:"):
                    st.markdown("추천 목록에서 뺄까요?")
                    if st.button("네, 뺄게요", key="lz_row_close", type="primary"):
                        L.close_place(r["id"])
                        st.rerun()


def render() -> None:
    day = dt.date.today()
    wx = L.weather(day)
    head, say = L.briefing(wx, day)
    chips = (f'<div class="lz-chips"><span class="lz-chip">{L.img(L.wx_icon(wx, day))} {E(head)}</span>'
             f'<span class="lz-chip d">{L.img("1f4c5")} {day.month}월 {day.day}일 {L.WD[day.weekday()]}요일</span></div>')
    st.markdown(CSS, unsafe_allow_html=True)
    page_header("오늘의 점심", "쉬어가기", right_html=chips)
    a, b = st.columns([2.3, 1], gap="medium", vertical_alignment="center")
    a.markdown(f'<div class="lz-bubble-row">{MASCOT}<div class="lz-bubble">{E(say)}! {L.img("1f60b")}</div></div>',
               unsafe_allow_html=True)
    names = db.staff_names()
    me = _me()
    opts = names + ([me] if me and me not in names else [])
    b.selectbox("내 이름", opts, index=opts.index(me) if me in opts else None, key="lz_me",
                placeholder="투표하려면 내 이름 고르기", label_visibility="collapsed", accept_new_options=True)
    _today(day, wx)
    _list(L.places())
    st.caption("날씨: Open-Meteo.com · 그림: Twemoji (CC-BY 4.0)")


def nav_css() -> str:
    """왼쪽 메뉴 '오늘의 점심' 글자 뒤 작은 국수 그림."""
    return ('[data-testid="stSidebar"] a[href="lunch"] p::after {content:""; display:inline-block; width:1.05em; height:1.05em; '
            f'margin-left:6px; vertical-align:-.16em; background:url("{L._svg("1f35c")}") center/contain no-repeat;}}')


SKY_CSS = """<style>
/* 접속 화면 배경의 비·눈: 카드 뒤에서만, 누르기는 통과. 움직임은 transform 만 써서 느린 PC 에서도 가볍게 */
.lz-sky {position: fixed; inset: 0; z-index: 1; pointer-events: none; overflow: hidden;}
[data-testid="stElementContainer"]:has(.lz-sky) {position: absolute;}  /* 카드 자리가 밀리지 않게 */
.lz-sky.rain {background: linear-gradient(rgba(84,104,128,.30), rgba(84,104,128,.16));}
.lz-sky.snow {background: linear-gradient(rgba(92,112,142,.42), rgba(92,112,142,.24));}
.lz-sky i {position: absolute; left: -20%; right: -20%; top: calc(-1 * var(--t)); bottom: -10%; will-change: transform;
  background-size: var(--t) var(--t); animation: lz-fall var(--d) linear infinite;}
.lz-sky.rain .in {position: absolute; inset: -12%; transform: rotate(9deg);}
.lz-sky.snow .in {position: absolute; inset: 0; animation: lz-sway 9s ease-in-out infinite alternate;}
@keyframes lz-fall {to {transform: translate3d(0, var(--t), 0);}}
@keyframes lz-sway {from {transform: translate3d(-18px, 0, 0);} to {transform: translate3d(18px, 0, 0);}}
@media (prefers-reduced-motion: reduce) {.lz-sky i, .lz-sky .in {animation: none;}}
</style>"""


@st.cache_resource(show_spinner=False)
def _sky_html(kind: str) -> str:
    """비·눈 무늬 3겹 (먼 것은 작고 느리게, 가까운 것은 크고 빠르게). 무늬 한 칸만큼 내려오면 처음과 같아 끊김이 없음."""
    rng = random.Random(7)
    # (무늬 한 칸 px, 한 칸 내려오는 초, 개수, 크기, 진하기)
    layers = ([(380, .95, 26, 15, .34), (460, .8, 20, 24, .46), (560, .66, 12, 36, .55)] if kind == "비" else
              [(340, 17, 26, 1.5, .75), (460, 13, 18, 2.8, .9), (620, 10, 11, 4.4, .95)])
    out = []
    for t, sec, n, size, op in layers:
        body = ""
        for _ in range(n):
            x = rng.uniform(8, t - 8)
            y = rng.uniform(size + 2, t - size - 2)
            k = size * rng.uniform(.75, 1.2)
            body += (f'<line x1="{x:.0f}" y1="{y:.0f}" x2="{x:.0f}" y2="{y - k:.0f}"/>' if kind == "비" else
                     f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{k:.1f}"/>')
        paint = (f'stroke="#55789B" stroke-width="{1 + size / 30:.1f}" stroke-linecap="round"' if kind == "비" else 'fill="#fff"')
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{t}" height="{t}"><g {paint} opacity="{op}">{body}</g></svg>'
        uri = "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()
        out.append(f'<i style="--t:{t}px;--d:{sec}s;background-image:url({uri})"></i>')
    cls = "rain" if kind == "비" else "snow"
    return SKY_CSS + f'<div class="lz-sky {cls}" aria-hidden="true"><div class="in">{"".join(out)}</div></div>'


def login_sky() -> None:
    """지금 오창에 비·눈이 올 때만 접속 화면 배경에 내리게 (평소에는 아무것도 안 그림)."""
    try:
        kind = L.login_sky()
        if kind:
            st.markdown(_sky_html(kind), unsafe_allow_html=True)
    except Exception:  # noqa: BLE001 - 꾸밈 때문에 접속이 막히면 안 됨
        return


def login_brief() -> None:
    """접속 화면 로그인 카드 아래 작은 한 줄: 날씨가 주인공인 척, 맛집을 슬쩍."""
    try:
        info = L.login_line()
    except Exception:  # noqa: BLE001 - 점심 한 줄 때문에 접속이 막히면 안 됨
        return
    if not info or not info["name"]:
        return
    msg = f'{E(info["say"])} <b>{E(info["name"])}</b> 어때요? {L.img("1f60b")}'
    span = f"<span>{msg}</span>"
    st.markdown(BRIEF_CSS + f'<div class="lz-brief"><span class="wx">{L.img(info["icon"])} {E(info["head"])}</span>'
                f'<span class="sep"></span><div class="mq"><div class="track">{span}{span}</div></div></div>',
                unsafe_allow_html=True)
