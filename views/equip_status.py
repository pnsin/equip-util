"""현황 › 장비 가동 현황 (2026-11-21): 어느 장비가 언제 돌고 있는지 한눈에.

예전 '충방전기 현황'을 넓힘. 구분 전체 / 시험(환경) / 시험(충방전) / 제조 / 분석.
시험(충방전)은 예전 화면 그대로 챔버 · 채널까지, 나머지는 장비마다 한 줄 + 실적 막대.
등록(장비 사용 등록 달력)은 입력만 단순하게, 지금 무엇이 도는지는 여기서 봄.
"""
from __future__ import annotations

import bisect
import datetime as dt
import html
import re

import pandas as pd
import streamlit as st

from core import calc, db, status
from core.status import CHARGER, GROUP_LABEL, GROUPS
from ui_style import page_header, zoom_css, zoom_toggle
from views import charger_board
from views.calendar_entry import CATS
from views.entry_grid import _BG as COMP_BG, company_color, is_inner

# 2026-11-23 사용자: 표처럼 칸이 많고 '일정 없는 장비' 줄이 구분마다 반복돼 보기 안 좋음 → A안 (타임라인 정리형)
# 장비 이름 칸 하나 + 기간 막대 (업체는 막대 안, 날짜는 옆), 기간 1주/1달 + ‹ 오늘 ›, 일정 없는 장비는 맨 아래 한 상자.
SPANS = {"1주": 110, "1달": 30}  # 하루 최소 px
WEEKDAY = "월화수목금토일"
NAME_W = 300
LOOK = ""  # 2026-12-14: 막대 모양은 지금 그대로 (A/B 두 줄 막대 시안은 쓰지 않음)
TAGS = False
VIEW = "막대"  # '표' = 현황표 시안
VIS = True  # 2026-12-14 사용자: 지금 모습 그대로, 눈에 더 잘 보이게 = 막대 색은 구분 색(진하게), 구분 띠·왼쪽 색 줄로 나눔
ROW_H = 52  # 칸 채우기: 장비 한 줄 높이 (주장비·세부 모두 같게)
LNH = "min-height" if VIS else "height"  # 막대 줄 높이: 칸 채우기면 이름 칸 높이까지 늘어남

# 2026-12-11 사용자: 1주·1달 · 이동 버튼 좌우로 넉넉하게, 엑셀로 내려받기 글자 버튼
WIDE_CSS = """<style>
/* 2026-12-11 user: span and nav buttons wider */
@media (min-width: 641px) {
  .st-key-es_span [data-testid="stButtonGroup"] button {min-width: 64px; padding: 0 18px !important;}
  .st-key-es_nav button {min-width: 44px; height: 40px;}
  .st-key-es_nav .st-key-es_today button {min-width: 72px; padding: 0 18px;}
  .st-key-es_dl button {height: 40px; font-weight: 700; padding: 0 8px;}
  .st-key-es_nav {flex-wrap: nowrap !important; width: auto !important;}
  .st-key-es_top {gap: 10px !important;}
}
.st-key-es_head {position: relative; border-bottom: 1px solid #DCD8CE; margin-bottom: 18px; padding-bottom: 12px;}
.st-key-es_head .ph2 {border-bottom: none; margin-bottom: 0;}
.st-key-es_head .ph2::after {display: none;}
.st-key-es_head::after {content: ''; position: absolute; left: 0; bottom: -1px; width: 120px; height: 2px; background: linear-gradient(90deg, #D97757, transparent);}
@media (min-width: 641px) {
  .st-key-es_cat [data-testid="stButtonGroup"] > div:has(> button) {grid-auto-columns: 92px !important;}
  .st-key-es_cat [data-testid="stButtonGroup"] button {padding: 0 4px !important;}
  .st-key-es_cat [data-testid="stButtonGroup"] button p {font-size: .82rem;}
}
</style>"""

CSS = """<style>
.st-key-es_top {align-items: center; margin-bottom: .2rem; row-gap: 8px; flex-wrap: wrap;}
.st-key-es_nav {flex: none; width: auto !important;}
.st-key-es_nav button {min-height: 34px; padding: 0 10px;}
.st-key-es_span {flex: none; width: auto !important;}
.st-key-cb_edit {margin-top: .8rem;}
.tl2 {background: var(--panel); border-radius: 18px; overflow-x: auto; padding: 4px 0 10px; margin-top: .3rem;}
.tl2-in {position: relative; min-width: calc(var(--nw) + var(--n) * var(--md));}
.tl2 .cols {position: absolute; top: 0; bottom: 0; left: var(--nw); right: 0; pointer-events: none;}
.tl2 .cols i {position: absolute; top: 72px; bottom: 0;}
.tl2 .cols i.wl {top: 6px; width: 0; border-left: 1px solid #E0DCD3;}
.tl2 .cols i.dl {width: 0; border-left: 1px solid #F0EDE6;}
.tl2 .cols i.wl {border-left-color: #D8D1C4 !important;}
.tl2 .bar.b2 {height: 36px; flex-direction: column; flex-wrap: nowrap; align-items: flex-start; justify-content: center; padding: 0 8px; border-radius: 8px;}
.tl2 .bar.b2 span.cn {line-height: 16px; font-size: .76rem; font-weight: 700; max-width: 100%;}
.tl2 .bar.b2 small.pd {flex: none; line-height: 15px; font-size: .7rem; font-weight: 650; max-width: 100%; opacity: .85; font-variant-numeric: tabular-nums;}
.tl2 .bar.b1 {height: 26px; border-radius: 7px;}
.tl2 .bar.b1 span.cn {line-height: 26px; font-weight: 700;}
.tl2 .bar.b1 small.pd {line-height: 26px; font-variant-numeric: tabular-nums;}
.tl2 .nm em.tg {font-style: normal; font-size: .66rem; font-weight: 700; border-radius: 999px; padding: 1px 7px; margin-left: 6px; white-space: nowrap;}
.tl2 .dv.kid .nm small em.tg {margin-left: 0;}
.tl2 .nm em.tg-now {background: #EBF2EE; color: #3E5D50;}
.tl2 .nm em.tg-soon {background: #FBF1DE; color: #8A5A12;}
.tl2 .bar span.cs, .tl2 .bar small.ph {display: none;}
.tl2 .bar.b1, .tl2 .bar.b2 {padding: 0 1px;}
.tl2 .bar.b1 span.cn, .tl2 .bar.b2 span.cn, .tl2 .bar.b2 small.pd {padding-left: 7px;}
.tl2 .bar.b1 span.cs {line-height: 26px;}
.tl2 .bar.b2 span.cs {line-height: 16px;}
.tl2 .bar span.cs, .tl2 .bar small.ph {flex: none; white-space: nowrap; overflow: hidden; padding: 0; margin: 0;}
.tl2 .bar small.ph {height: 15px;}
@container (max-width: 92px) {
  .tl2 .bar.b1 span.cn, .tl2 .bar.b2 span.cn, .tl2 .bar.b1 small.pd, .tl2 .bar.b2 small.pd {display: none;}
  .tl2 .bar.b1 span.cs, .tl2 .bar.b2 span.cs {display: block; width: 100%; text-align: center; text-overflow: clip; font-size: .64rem; letter-spacing: -.5px; font-weight: 700;}
  .tl2 .bar.b2 small.ph {display: block; width: 100%; text-align: center; font-size: .76rem; font-weight: 800; line-height: 15px; font-variant-numeric: tabular-nums;}
}
.tl2 .r.dv:hover {background: rgba(217,119,87,.035);}
.tl2.vis .r.dv .bar {background: var(--gc); color: #FFFFFF; box-shadow: none; font-weight: 700;}
.tl2.vis .r.dv .bar small.pd {opacity: .92; font-weight: 600;}
.tl2.vis .r.dv .bar.bdone {background: color-mix(in srgb, var(--gc) 17%, #FFFFFF); color: color-mix(in srgb, var(--gc) 88%, #000000);
  box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--gc) 22%, transparent);}
.tl2.vis .r.dv .nm {box-shadow: inset 4px 0 0 var(--gc);}
.tl2.vis .r.dv.kid .nm {box-shadow: inset 4px 0 0 color-mix(in srgb, var(--gc) 35%, #FFFFFF);}
.tl2.vis .r.dv:not(.kid) {border-top: 1.5px solid #D3CCBE;}
.tl2.vis .grpw {margin-top: 0; border-top: 3px solid var(--gc); background: color-mix(in srgb, var(--gc) 10%, #FFFFFF);}
.tl2.vis .grpw.first {margin-top: 0;}
.tl2.vis .grpw .grp {font-size: 1rem; color: var(--gc); padding: 11px 20px;}
.tl2.vis .grpw .grp i {width: 12px; height: 12px; border-radius: 3px;}
.tl2.vis .grpw .grp span {color: #55514A;}
.tl2.vis .grpw .grp span em {color: var(--gc); font-weight: 750;}
.tl2.vis .r.dv:hover {background: color-mix(in srgb, var(--gc) 4%, transparent);}
.tl2.vis .r.dv .bar {border-radius: 0; padding: 0 6px; box-shadow: inset 0 0 0 1px rgba(255,255,255,.55);}
.tl2.vis .r.dv .bar.bdone {box-shadow: inset 0 0 0 1px rgba(255,255,255,.8);}
.tl2.vis .r.dv .bar {align-items: center; flex-wrap: nowrap;}
.tl2.vis .r.dv .bar em.bx {display: flex; flex-wrap: wrap; align-content: flex-start; height: 24px; overflow: hidden; width: 100%; min-width: 0; font-style: normal;}
.tl2.vis .chx .bar em.bx {height: 20px;}
.tl2.vis .r.dv > .nm {min-height: 52px; box-sizing: border-box; padding-top: 4px; padding-bottom: 4px;}
.tl2.vis .r.dv .ln {min-height: 52px;}
.tl2.vis .chx .ln {min-height: 0;}
.tl2.vis .cols i.dl {top: 40px;}
.tl2.vis .grpw {background: color-mix(in srgb, var(--gc) 10%, transparent);}
.tl2.vis .grpw .grp {background: color-mix(in srgb, var(--gc) 10%, var(--panel)); padding-right: 16px;}
.tl2.vis .cols i.dl {border-left: 1px solid #E3DED4;}
.tl2.vis .cols i.wl {border-left: 2px solid #B8AE9C !important; margin-left: -1px;}
.tl2 .r.dv:hover .nm {background: color-mix(in srgb, #D97757 3.5%, var(--panel));}
.tl2 .cols i.off {background: rgba(120,104,72,.06);}
.tl2 .cols i.tw {top: 4px; background: rgba(217,119,87,.045); box-shadow: inset 2px 0 0 rgba(217,119,87,.38), inset -2px 0 0 rgba(217,119,87,.38);}
.tl2 .cols i.td {background: rgba(217,119,87,.13); box-shadow: inset 1px 0 0 rgba(217,119,87,.5), inset -1px 0 0 rgba(217,119,87,.5);}
.tl2 .r {display: grid; grid-template-columns: var(--nw) 1fr; position: relative;}
.tl2 .nm {position: sticky; left: 0; z-index: 2; background: var(--panel); padding: 6px 14px 6px 20px; min-width: 0;
  display: flex; flex-direction: column; justify-content: center; text-align: left;}
.tl2 .nm b {font-weight: 650; font-size: .86rem; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
.tl2 .nm small {color: #736F66; font-size: .72rem; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
.tl2 .nm .sd {display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 7px; vertical-align: 1px; background: #DCD8CE;}
.tl2 .nm .sd.d-now {background: #4A6B5D; box-shadow: 0 0 0 3px rgba(74,107,93,.18);}
.tl2 .nm .sd.d-soon {background: #D4A359;}
.tl2 .hd {height: 72px; border-bottom: 1px solid #E0DCD3;}
.tl2 .hd .dy small {display: block; font-size: .64rem; line-height: 1.15; font-weight: 600; color: #55514A;}
.tl2 .hd .ln {position: relative;}
.tl2 .hd .wk {position: absolute; top: 6px; font-size: .76rem; color: #2A2825; font-weight: 700; white-space: nowrap; display: flex; justify-content: center;}
.tl2 .hd .wk em {font-style: normal;}
.tl2 .hd .wk.tw span {background: #F6DED3; color: #A9472A; border-radius: 999px; padding: 1px 9px; margin-top: -2px;}
.tl2 .hd .wk.r {justify-content: flex-end; padding-right: 4px;}
.tl2 .hd .wk.l {justify-content: flex-start; padding-left: 4px;}
.tl2 .hd .dy {position: absolute; bottom: 7px; font-size: .72rem; color: #2A2825; font-weight: 600; text-align: center;}
.tl2 .hd .dy.off, .tl2 .hd .dy.off small {color: #B23A22; font-weight: 700;}
.tl2 .hd .dy.td small {color: #fff;}
.tl2 .hd .dy.td b {display: block; margin: 0 2px; border-radius: 6px; padding: 1px 0; background: #D97757; color: #fff; font-weight: 700;}
.tl2 .grpw {position: relative; z-index: 3; margin-top: 18px; border-top: 2px solid var(--gc); background: color-mix(in srgb, var(--gc) 5%, #FFFFFF);}
.tl2 .grpw.first {margin-top: 0;}
.tl2 .grpw .grp {padding: 9px 20px;}
.tl2 .grp {display: flex; align-items: center; gap: 10px; padding: 16px 20px 8px; font-size: .84rem; font-weight: 700;
  color: var(--ink); position: sticky; left: 0; width: max-content;}
.tl2 .grp i {width: 8px; height: 8px; border-radius: 50%;}
.tl2 .grpw .grp {font-size: .92rem;}
.tl2 .grpw .grp i {width: 10px; height: 10px;}
.tl2 .grp span {color: #55514A; font-weight: 500; font-size: .75rem;}
.tl2 .grp span em {font-style: normal; color: var(--ink); font-weight: 650;}
.tl2 .dv {border-top: 1px solid #E0DCD3;}
.tl2 .dv.kid {border-top: 1px dashed #E0DCD3;}
.tl2 .dv.kid .nm {padding-left: calc(38px + var(--dp, 0) * 14px);}
.tl2 .dv.kid .nm b {font-weight: 500; color: #3A3833; font-size: .8rem;}
.tl2 .ln {position: relative; overflow: hidden; min-height: 38px;}
.tl2 .bar {position: absolute; height: 24px; border-radius: 7px; display: flex; align-items: center; padding: 0 7px;
  font-size: .75rem; font-weight: 650; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  background: var(--cb); color: var(--c); box-shadow: inset 0 0 0 1px color-mix(in srgb, var(--c) 18%, transparent); box-sizing: border-box;}
.tl2 .bar.bdone {background: color-mix(in srgb, var(--cb) 45%, #F6F4EF); box-shadow: none;
  color: color-mix(in srgb, var(--c) 70%, #6B6860); font-weight: 650;}
.tl2 .bar.cl {border-top-left-radius: 0; border-bottom-left-radius: 0;}
.tl2 .bar.cr {border-top-right-radius: 0; border-bottom-right-radius: 0;}
.tl2 .bar span, .tl2 .bar small.pd {position: relative; z-index: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;}
.tl2 .bar {flex-wrap: wrap; align-content: flex-start; container-type: inline-size;}
.tl2 .bar span.cn {flex: 0 1 auto; line-height: 24px;}
.tl2 .bar small.pd {flex: 1 1 3.4em; font-weight: 600; opacity: .9; font-size: .7rem; line-height: 24px;}
.tl2 .chx .bar span.cn, .tl2 .chx .bar small.pd {line-height: 20px;}
@container (max-width: 14px) {.tl2 .bar span.cn {display: none;}}
.tl2 .chx {display: none;} .tl2.all .chx {display: grid;}
.tl2 .chx .nm b {font-size: .74rem; color: #55514A; font-weight: 600; padding-left: 22px;}
.tl2 .chx .ln {min-height: 26px;}
.tl2 .chx .nm {padding-top: 2px; padding-bottom: 2px;}
.tl2 .chx .bar {height: 20px; font-size: .7rem;}
.tl2 .dv.cb .nm small {padding-left: 0;}
.tl2 .free {position: absolute; left: 10px; top: 50%; transform: translateY(-50%); font-size: .72rem; color: #736F66;}
.tl2 label.es-ck {display: flex; align-items: center; gap: 7px; cursor: pointer; min-width: 0;}
.tl2 label.es-ck input {display: none;}
.tl2 label.es-ck i {font-style: normal; flex: none; width: 15px; height: 15px; border-radius: 50%; border: 1.5px solid #D97757;
  color: #C26344; font-size: 12px; line-height: 12px; text-align: center; font-weight: 700;}
.tl2 label.es-ck:has(input:checked) i {background: #D97757; color: #fff; border-color: #D97757;}
.es-idle .chip small {color: #736F66; font-size: .7rem; margin-left: 2px;}
.es-idle {background: var(--panel); border-radius: 18px; padding: 14px 20px; margin-top: 12px;}
.es-idle summary {list-style: none; cursor: pointer; display: flex; align-items: center; gap: 8px; font-size: .86rem; font-weight: 700;
  color: var(--ink);}
.es-idle summary::-webkit-details-marker {display: none;}
.es-idle summary span {color: #55514A; font-weight: 500; font-size: .76rem;}
.es-idle summary em {margin-left: auto; font-style: normal; font-size: .76rem; color: #C26344; font-weight: 600;}
.es-idle summary em:before {content: "펼치기 ▾";} .es-idle[open] summary em:before {content: "접기 ▴";}
.es-idle .ig {display: grid; grid-template-columns: 110px 1fr; gap: 10px 12px; margin-top: 12px; text-align: left;}
.es-idle .k {font-size: .76rem; color: #55514A; display: flex; gap: 6px; align-items: center; height: 26px;}
.es-idle .k i {width: 7px; height: 7px; border-radius: 50%;}
.es-idle .chips {display: flex; flex-wrap: wrap; gap: 6px;}
.es-idle .chip {font-size: .76rem; color: #3A3833; background: #F2EFE9; border-radius: 999px; padding: 4px 11px;}
.es-leg {display: flex; flex-wrap: wrap; gap: 8px 16px; justify-content: center; font-size: .74rem; color: #55514A; margin-top: 12px;}
.es-leg span {display: flex; align-items: center; gap: 6px;}
.es-leg i {width: 16px; height: 10px; border-radius: 3px; display: inline-block;}
@media (max-width: 640px) {
  .st-key-es_top {gap: 6px !important;}
  .st-key-es_top > div:has(.st-key-cb_center), .st-key-es_top > div:has(.st-key-es_dl), .st-key-cb_center, .st-key-es_dl {flex: 1 1 calc(50% - 3px) !important; width: auto !important; min-width: 0 !important; max-width: none !important;}
  .st-key-cb_center [data-testid="stSelectbox"], .st-key-es_dl .stDownloadButton, .st-key-es_dl button {width: 100% !important; max-width: none !important;}
  .st-key-es_top > div:has(.st-key-es_cat), .st-key-es_cat {flex: 1 0 100% !important; width: 100% !important;}
  .st-key-es_cat [data-testid="stButtonGroup"] > div {flex-wrap: nowrap !important; gap: 3px !important;}
  .st-key-es_cat [data-testid="stButtonGroup"] button {padding: 0 8px !important;}
  .st-key-es_cat [data-testid="stButtonGroup"] button p {font-size: .78rem;}
  .st-key-es_span [data-testid="stButtonGroup"] button {padding: 0 9px !important;}
  .st-key-es_top > div:nth-child(2):not([class*="st-key"]) {display: none;}
  .tl2 {--nw: 92px !important; --md: 16px !important;}
  .tl2 .dv:not(.kid) .nm {display: contents;}
  .tl2 .dv:not(.kid) .nm b {grid-column: 1 / -1; grid-row: 1; padding: 9px 14px 2px; white-space: normal; line-height: 1.3;
    position: sticky; left: 0; z-index: 3; background: var(--panel);}
  .tl2 .dv:not(.kid) .nm small {grid-column: 1; grid-row: 2; padding: 0 6px 0 14px; align-self: center; position: sticky; left: 0;
    background: var(--panel); z-index: 2;}
  .tl2 .dv:not(.kid) .ln {grid-column: 2; grid-row: 2; margin: -8px 0 -4px;}
  .tl2 .dv.nob .ln, .tl2 .dv.nob .nm small {display: none;}
  .tl2 .dv.kid .nm {padding-left: 14px;}
  .tl2 .dv.kid .nm b {font-size: .72rem; white-space: normal; line-height: 1.2; display: -webkit-box; -webkit-line-clamp: 2;
    -webkit-box-orient: vertical; word-break: break-all;}
  .tl2 .nm {padding-left: 14px;}
  .tl2 .grp {padding-left: 14px;}
  .tl2 .grp span {font-size: .7rem;}
  .tl2 .hd .wk {font-size: .66rem; top: 4px;}
  .tl2 .hd .wk span {text-align: center; line-height: 1.15;}
  .tl2 .hd .wk em {display: block; font-size: .6rem;}  /* 휴대폰: (n주차)는 아래 줄 */
  .tl2 .bar small.pd {display: none;}
  .tl2 .nm em.tg {display: none;}
  .tl2 .bar {padding: 0 4px;}
  .es-idle .ig {grid-template-columns: 1fr;}
  .es-idle .k {height: auto;}
  .es-leg {gap: 6px 12px; font-size: .68rem;}
}
</style>"""

INNER = ("#EAE8E3", "#3F3D38")  # 내부 사용 막대 색 (배경, 글자) = 장비 사용 등록 표의 내부 색


def comp_colors(comp: str) -> tuple[str, str]:
    """업체별 막대 색 (배경, 글자) — 장비 사용 등록 표와 같은 업체 색 (2026-12-09 사용자: 업체마다 조금씩 다른 차분한 색)."""
    c = company_color(comp)
    return COMP_BG.get(c, INNER[0]), c




def _hide_we() -> bool:
    """2026-12-14 사용자: '주말 숨기기' 스위치 — 켜면 토·일 칸을 빼고 평일만 이어 붙여 보여 줌 (공휴일 칸은 그대로)."""
    return bool(st.session_state.get("es_hidewe", False))


def _vdays(w0: dt.date, w1: dt.date) -> list[dt.date]:
    """화면에 칸이 있는 날들 (주말 숨기기면 평일만)."""
    ds = [w0 + dt.timedelta(days=k) for k in range((w1 - w0).days + 1)]
    return [d for d in ds if d.weekday() < 5] or ds if _hide_we() else ds


def _xspan(a: dt.date, z: dt.date, w0: dt.date, w1: dt.date) -> tuple[float, float] | None:
    """a~z 가 차지하는 칸의 (왼쪽 %, 너비 %). 보이는 칸이 하나도 없으면 None (주말만 쓴 실적 + 주말 숨기기)."""
    vd = _vdays(w0, w1)
    n = len(vd)
    i0 = bisect.bisect_left(vd, a)
    i1 = bisect.bisect_right(vd, z)
    if i1 <= i0:
        return None
    return i0 / n * 100, (i1 - i0) / n * 100


def window(today: dt.date) -> tuple[dt.date, dt.date, int]:
    """보는 기간: 1주 = 이번 주 월~일, 1달 = 이번 달 1일~말일 (기본). ‹ › 는 한 주 / 한 달씩."""
    span = st.session_state.get("es_span") or "1달"
    k = int(st.session_state.get("es_shift", 0))
    if span == "1주":
        w0 = today - dt.timedelta(days=today.weekday()) + dt.timedelta(weeks=k)
        return w0, w0 + dt.timedelta(days=6), SPANS[span]
    m = today.year * 12 + today.month - 1 + k
    w0 = dt.date(m // 12, m % 12 + 1, 1)
    w1 = dt.date((m + 1) // 12, (m + 1) % 12 + 1, 1) - dt.timedelta(days=1)
    return w0, w1, SPANS["1달"]


def _move(step: int) -> None:
    st.session_state.es_shift = 0 if step == 0 else int(st.session_state.get("es_shift", 0)) + step


def _state(b: dict, today: dt.date) -> str:
    return "done" if b["end"] < today else ("soon" if b["start"] > today else "now")


def _bar(b: dict, w0: dt.date, w1: dt.date, today: dt.date, hol: set, lane: int, y0: int) -> str:
    """막대 하나. 업체 · 기간은 늘 막대 안 (2026-12-09 사용자: 다 안에 넣고, 너무 짧으면 … 으로). 전체는 말풍선.
    짧은 막대는 기간이 먼저 줄고(…) 그다음 업체 이름이 … (CSS: 기간이 다 안 들어가면 '12.0…'까지 줄고, 그보다 좁으면 다음 줄로 숨김)."""
    span = (w1 - w0).days + 1
    a, z = max(b["start"], w0), min(b["end"], w1)
    if z < a:
        return ""
    n = (z - a).days + 1
    xs = _xspan(a, z, w0, w1)
    if xs is None:
        return ""
    left, width = xs
    stt = _state(b, today)
    comp = b["company"]
    cbg, color = comp_colors(comp)
    cls = "bar " + {"now": "", "soon": "", "done": "bdone"}[stt] + (" cl" if b["start"] < w0 else "") + (" cr" if b["end"] > w1 else "")
    when = status_span(b, today).replace(" ", "") + (f" · {b['note']}" if b.get("note") else "")
    tip = f"{comp} · {b['start']:%Y-%m-%d} ~ {b['end']:%Y-%m-%d}" + (f" · {b['cat']}" if b.get("cat") else "") \
        + (f" · {b['staff']}" if b.get("staff") else "")
    if b.get("merged", 1) > 1:
        tip += f" · 실적 {b['merged']}건 이어짐"
    if b.get("note"):
        tip += f" · {b['note']}"
    if b.get("skip_off") and any(status.is_off(a + dt.timedelta(days=k), hol) for k in range(n)):
        tip += " · 주말·공휴일은 가동률에서 빠져요"
    return (f"<div class='{cls}' title='{html.escape(tip)}' style='--c:{color};--cb:{cbg};left:{left:.3f}%;width:{width:.3f}%;"
            f"top:{y0 + lane * 30}px'><span class='cn'>{html.escape(bar_name(comp))}</span><small class='pd'>\u2002{html.escape(when)}</small></div>")


def _merge(bs: list[dict], hol: set) -> list[dict]:
    """같은 업체가 이어서 쓴 실적(사이가 비지 않거나 주말·공휴일만 끼면)은 막대 하나로 (2026-11-23: 하루짜리가 촘촘해 글자가 겹침)."""
    out: list[dict] = []
    for b in sorted(bs, key=lambda x: (x["start"], x["end"])):
        p = out[-1] if out else None
        gap = [p["end"] + dt.timedelta(days=k) for k in range(1, (b["start"] - p["end"]).days)] if p else []
        if p and p["company"] == b["company"] and p.get("cat") == b.get("cat") and len(gap) <= 7 \
                and all(status.is_off(d, hol) for d in gap):
            out[-1] = {**p, "end": max(p["end"], b["end"]), "merged": p.get("merged", 1) + 1,
                       "log_ids": list(p.get("log_ids") or []) + list(b.get("log_ids") or []),
                       "skip_off": (bool(p.get("skip_off")) and bool(b.get("skip_off"))) or bool(gap),
                       "note": p.get("note") if p.get("note") == b.get("note") else ""}
        else:
            out.append(dict(b))
    return out


def _lanes(bs: list[dict], w0: dt.date, w1: dt.date, today: dt.date, hol: set, day_px: float, y0: int = 7,
           hrs: dict | None = None) -> tuple[str, int]:
    """막대들 → 겹치면 아래 줄로. 글자가 모두 막대 안이라 막대끼리만 안 겹치면 됨."""
    lanes: list[list[dict]] = []
    for b in _merge(bs, hol):
        a, z = max(b["start"], w0), min(b["end"], w1)
        if z < a or _xspan(a, z, w0, w1) is None:
            continue
        ln = next((j for j, xs in enumerate(lanes) if min(xs[-1]["end"], w1) < a), None)
        if ln is None:
            lanes.append([b])
        else:
            lanes[ln].append(b)
    if hrs is not None:  # 하루 몇 시간인지도 보이게 (2026-12-11 사용자: 사용 등록 표의 장점)
        pitch, bh = (42, 36) if LOOK == "B" else (32, 26)
        html_ = "".join(_bar2(b, w0, w1, today, hol, ln, y0, hrs, day_px, pitch) for ln, xs in enumerate(lanes) for b in xs)
        return html_, 2 * y0 + bh + pitch * max(len(lanes) - 1, 0)
    if VIS:  # 2026-12-14 사용자: 둥근 막대보다 날짜 칸이 꽉 차게 색칠 → 줄 높이를 줄 수(겹침)만큼 나눠 위아래 꽉 채움
        L = max(len(lanes), 1)
        html_ = "".join(re.sub(r"top:\d+px'>(.*)</div>$", f"top:calc(100% * {ln} / {L});height:calc(100% / {L})'><em class='bx'>\\1</em></div>",
                               _bar(b, w0, w1, today, hol, ln, y0), count=1)
                        for ln, xs in enumerate(lanes) for b in xs)
        return html_, max(ROW_H, 26 * L)  # 줄 높이 모두 같게 (2026-12-14 사용자)
    html_ = "".join(_bar(b, w0, w1, today, hol, ln, y0) for ln, xs in enumerate(lanes) for b in xs)
    return html_, 2 * y0 + 24 + 30 * max(len(lanes) - 1, 0)


def _per_day(b: dict, hol: set, hrs: dict) -> float:
    """막대의 하루 평균 시간 = 실적 시간 합 ÷ 쓴 날 수 (주말·공휴일 제외 실적이면 평일만 셈)."""
    tot = sum(hrs.get(int(i), 0.0) for i in (b.get("log_ids") or []))
    n = (b["end"] - b["start"]).days + 1
    days = [b["start"] + dt.timedelta(days=k) for k in range(n)]
    if b.get("skip_off"):
        days = [d for d in days if not status.is_off(d, hol)] or days
    return tot / len(days) if days else 0.0


def _bar2(b: dict, w0: dt.date, w1: dt.date, today: dt.date, hol: set, lane: int, y0: int, hrs: dict, day_px: float,
          pitch: int = 42) -> str:
    """막대 + 하루 시간. B = 두 줄(윗줄 업체, 아랫줄 기간 · 하루 시간), A = 한 줄. 좁은 막대는 업체 앞 네 글자 (… 대신)."""
    out = _bar(b, w0, w1, today, hol, lane, y0)
    if not out:
        return ""
    pdh = _per_day(b, hol, hrs)
    hl = f"{round(pdh, 1):g}h" if pdh else ""
    one = b["start"] == b["end"]
    name = bar_name(b["company"])
    sname = name.replace(" ", "")[:4]
    when = status_span(b, today).replace(" ", "")
    sub = (f"{hl} · " if one and hl else (f"하루 {hl} · " if hl else "")) + when  # 시간 먼저 (좁으면 날짜가 줄어듦)
    hsub = hl if one or not hl else f"{hl}/일"
    out = out.replace("class='bar ", "class='bar " + ("b2" if LOOK == "B" else "b1") + " ", 1)
    out = re.sub(r"top:\d+px'", f"top:{y0 + lane * pitch}px'", out, count=1)
    # 막대 폭에 따라 CSS가 고름 (넓으면 전체 이름 + 기간·하루 시간, 좁으면 업체 앞 네 글자 + 시간): '에…' 대신
    sp = "\u2002" if LOOK != "B" else ""
    out = re.sub(r"<span class='cn'>.*</div>$",
                 f"<span class='cn'>{html.escape(name)}</span><span class='cs'>{html.escape(sname)}</span>"
                 f"<small class='pd'>{sp}{html.escape(sub)}</small><small class='ph'>{html.escape(hsub)}</small></div>", out)
    return out


def _today_tag(bs: list[dict], today: dt.date) -> str:
    """이름 칸 오른쪽 오늘 상태 (2026-12-14 시안 C): 사용 중 / 다음 m.d / 없음."""
    if not bs:
        return ""
    if any(b["start"] <= today <= b["end"] for b in bs):
        return "<em class='tg tg-now'>사용 중</em>"
    nxt = [b["start"] for b in bs if b["start"] > today]
    return f"<em class='tg tg-soon'>다음 {min(nxt).month}.{min(nxt).day}</em>" if nxt else ""


def week_no(mon: dt.date) -> int:
    """1년 중 몇 주차인지 (2026-12-09 사용자: 그 달 주차가 아니라 연 주차).
    ISO 8601 주 번호: 월요일 시작, 그 해 첫 목요일이 든 주 = 1주차 (예: 2026-12-07 = 50주차)."""
    return mon.isocalendar()[1]


def _frame(w0: dt.date, w1: dt.date, md: int, today: dt.date) -> tuple[set, float, list[str], list[str]]:
    """타임라인 바탕: 주말·공휴일 · 오늘 열 색, 위쪽 날짜 줄."""
    hol = calc.kr_holidays({w0.year, w1.year})
    days = _vdays(w0, w1)  # 주말 숨기기면 평일만
    span = len(days)
    day_px = max(md, 980 / span)  # 하루 너비 (대략, 좁은 화면 기준으로 조금 작게)
    idx = {d: k for k, d in enumerate(days)}
    pc = lambda d: idx[d] / span * 100  # noqa: E731
    vis = set(days)
    cols, hd = [], []
    mon = today - dt.timedelta(days=today.weekday())  # 이번 주 (월~일): 보는 기간 안 부분에 옅은 띠
    t0, t1 = max(mon, w0), min(mon + dt.timedelta(days=6), w1)
    if span > 7 and t0 <= t1:
        tws = [d for d in days if t0 <= d <= t1]
        if tws:
            cols.append(f"<i class='tw' style='left:{pc(tws[0]):.3f}%;width:{len(tws) / span * 100:.3f}%'></i>")
    for d in days:
        off = status.is_off(d, hol)
        if off:
            cols.append(f"<i class='off' style='left:{pc(d):.3f}%;width:{100 / span:.3f}%'></i>")
        if d == today:
            cols.append(f"<i class='td' style='left:{pc(d):.3f}%;width:{100 / span:.3f}%'></i>")
        first = d == days[0]
        if d.weekday() == 0 and not first:  # 주 구분 선
            cols.append(f"<i class='wl' style='left:{pc(d):.3f}%'></i>")
        elif not first:  # 날짜 칸 선 (2026-12-11 사용자: 사용 등록 표처럼 막대가 며칠인지 맞춰 보기 쉽게, 아주 옅게)
            cols.append(f"<i class='dl' style='left:{pc(d):.3f}%'></i>")
        wm = d - dt.timedelta(days=d.weekday())  # 이 날이 든 주의 월요일
        # 주 이름 'n월 n일 (n주차)': 그 주 (보는 기간 안 부분) 가운데. 끝에 걸린 짧은 주는 오른쪽 끝에 붙임.
        # 기간 첫날이 주 중간이면 (예: 12월 1일 화) 그 앞부분 주도 3일 이상이면 이름을 붙임
        e = min(wm + dt.timedelta(days=6), w1)
        n = sum(1 for k in range((e - d).days + 1) if d + dt.timedelta(days=k) in vis)
        if d.weekday() == 0 or (first and n >= 3):
            # 주 이름은 언제나 그 주 날짜들 가운데 (2026-12-10 사용자: 달 처음·끝의 잘린 주도).
            # 2일 이하로 짧게 잘린 끝 주만 글자가 잘리지 않게 오른쪽 끝에 붙임
            pos = "c" if n >= 3 else "r"
            tw = " tw" if wm == mon else ""
            hd.append(f"<div class='wk {pos}{tw}' style='left:{pc(d):.3f}%;width:{n / span * 100:.3f}%'><span>{d.month}월 {d.day}일<em> ({week_no(wm)}주차)</em></span></div>")
        if span <= 35:  # 날짜 줄 (1주는 요일도)
            lab = f"{d.day} {WEEKDAY[d.weekday()]}" if span <= 7 else f"{d.day}<small>{WEEKDAY[d.weekday()]}</small>"
            lab = f"<b>{lab}</b>" if d == today else lab
            hd.append(f"<div class='dy{' off' if off else ''}{' td' if d == today else ''}' "
                      f"style='left:{pc(d):.3f}%;width:{100 / span:.3f}%'>{lab}</div>")

    return hol, day_px, cols, hd


def _device_board(eq: pd.DataFrame, logs: pd.DataFrame, groups: dict, want: str, center: str, today: dt.date) -> None:
    w0, w1, md = window(today)
    span = (w1 - w0).days + 1
    bk = status.bars(logs, w0, w1)
    rws = status.rows(eq, groups, bk, w0, w1, want, center)
    if not rws:
        st.markdown("<div class='tl2' style='padding:28px;text-align:center;color:#55514A'>이 구분·센터에 장비가 없어요.</div>",
                    unsafe_allow_html=True)
        return
    by_eq: dict[int, list[dict]] = {}
    for b in (bk.to_dict("records") if not bk.empty else []):
        by_eq.setdefault(int(b["equip_id"]), []).append(b)
    fam: dict[int, list[dict]] = {}  # 주장비 → 묶음 줄 (자신 먼저)
    for r in rws:
        fam.setdefault(r["root"], []).append(r)
    fam_bars = {rt: [b for x in xs for b in by_eq.get(x["id"], [])] for rt, xs in fam.items()}
    n_kids = {}
    for i, p in zip(eq["id"], eq["parent_id"]):
        if pd.notna(p):
            n_kids[int(p)] = n_kids.get(int(p), 0) + 1

    hol, day_px, cols, hd = _frame(w0, w1, md, today)

    hrs = dict(zip(pd.to_numeric(logs["id"], errors="coerce").fillna(-1).astype(int),
                   pd.to_numeric(logs["hours"], errors="coerce").fillna(0.0))) if not logs.empty else {}

    def lane_html(bs: list[dict], y0: int = 7) -> tuple[str, int]:
        return _lanes(bs, w0, w1, today, hol, day_px, y0, hrs if LOOK else None)

    def dot(bs: list[dict]) -> str:
        ss = {_state(b, today) for b in bs}
        return "now" if "now" in ss else ("soon" if "soon" in ss else "")

    out, idle = [], {}
    secs = GROUPS if want == "전체" else [want]
    for sec in secs:
        roots = [rt for rt, xs in fam.items() if xs[0]["group"] == sec]
        if not roots:
            continue
        busy = [rt for rt in roots if fam_bars[rt]]
        idle[sec] = [fam[rt][0] for rt in roots if not fam_bars[rt]]
        if not busy:  # 이 기간에 쓰는 장비가 없는 구분은 제목도 없이 아래 '일정 없는 장비'에만
            continue
        n_now = sum(1 for rt in roots if dot(fam_bars[rt]) == "now")
        n_soon = sum(1 for rt in roots if dot(fam_bars[rt]) == "soon")
        out.append(f"<div class='grpw{'' if out else ' first'}' style='--gc:{CATS[sec][1]}'><div class='grp'><i style='background:{CATS[sec][1]}'></i>{GROUP_LABEL[sec]}"
                   f"<span>오늘 <em>{n_now}</em> · 예정 <em>{n_soon}</em> · 전체 {len(roots)}대</span></div></div>")
        for rt in busy:
            xs = fam[rt]
            head = xs[0]
            own = by_eq.get(rt, [])
            nk = n_kids.get(rt, 0)
            sub = " · ".join(x for x in (head["center"], f"세부 {nk}" if nk else "") if x)
            bars, h = lane_html(own, 14)
            tag = _today_tag(own, today) if TAGS else ""
            out.append(f"<div class='r dv{'' if own else ' nob'}' style='--gc:{CATS[sec][1]}'><div class='nm' title='{html.escape(head['full'])}'>"
                       f"<b><span class='sd d-{dot(fam_bars[rt])}'></span>{html.escape(head['name'])}</b><small>{html.escape(sub)}{tag}</small></div>"
                       f"<div class='ln' style='{LNH}:{h}px'>{bars}</div></div>")
            for x in xs[1:]:
                bs = by_eq.get(x["id"], [])
                if not bs:  # 이 기간에 실적이 없는 세부장비는 줄을 만들지 않음 (세부 n 으로만)
                    continue
                bars, h = lane_html(bs)
                tag = _today_tag(bs, today) if TAGS else ""
                out.append(f"<div class='r dv kid' style='--gc:{CATS[sec][1]};--dp:{max(x['depth'] - 1, 0)}'><div class='nm' title='{html.escape(x['full'])}'>"
                           f"<b>{html.escape(x['name'])}</b>{f'<small>{tag}</small>' if tag else ''}</div><div class='ln' style='{LNH}:{h}px'>{bars}</div></div>")
    st.markdown(
        f"<div class='tl2{' vis' if VIS else ''}' style='--nw:{NAME_W}px;--n:{len(_vdays(w0, w1))};--md:{md}px'><div class='tl2-in'>"
        f"<div class='cols'>{''.join(cols)}</div>"
        f"<div class='r hd'><div class='nm'></div><div class='ln'>{''.join(hd)}</div></div>"
        + "".join(out) + "</div></div>", unsafe_allow_html=True)

    n_idle = sum(len(v) for v in idle.values())
    if n_idle:
        ig = "".join(f"<div class='k'><i style='background:{CATS[g][1]}'></i>{GROUP_LABEL[g]}</div><div class='chips'>"
                     + "".join(f"<span class='chip' title='{html.escape(r['full'])}'>{html.escape(r['name'])}</span>" for r in rs)
                     + "</div>" for g, rs in idle.items() if rs)
        st.markdown(f"<details class='es-idle'><summary>이 기간 일정 없는 장비 <span>{n_idle}대</span><em></em></summary>"
                    f"<div class='ig'>{ig}</div></details>", unsafe_allow_html=True)
    _legend()


ST_COL = {"now": ("#E3EFE8", "#2F5D4A", "사용 중"), "soon": ("#FBF0DA", "#8A5A12", "예약"),
          "idle": ("#F1EFEA", "#736F66", "비어 있음")}
ST_CSS = """<style>
.sx-tiles {display: grid; grid-template-columns: repeat(var(--nt), 1fr); gap: 12px; margin: .4rem 0 14px;}
.sx-tile {background: #fff; border-radius: 14px; box-shadow: 0 2px 10px rgba(25,25,24,.04); padding: 12px 16px 12px; text-align: center;
  border-top: 4px solid var(--gc);}
.sx-tile .t {font-size: .82rem; font-weight: 700; color: #3A3833;}
.sx-tile .n {font-size: 1.75rem; font-weight: 800; color: #191918; line-height: 1.2; margin-top: 2px; font-variant-numeric: tabular-nums;}
.sx-tile .n small {font-size: .9rem; color: #736F66; font-weight: 600;}
.sx-tile .s {font-size: .72rem; color: #55514A; margin-top: 2px;}
.sx-tile .s b {color: #8A5A12;}
.sx {background: #fff; border-radius: 14px; box-shadow: 0 2px 10px rgba(25,25,24,.04); overflow-x: auto;}
.sx table {width: 100%; border-collapse: separate; border-spacing: 0; color: #191918; min-width: 1100px; table-layout: fixed;}
.sx th {position: sticky; top: 0; z-index: 2; background: #F2EFE9; color: #3A3833; font-weight: 700; font-size: .76rem; padding: 6px 6px;
  text-align: center; border-bottom: 1px solid #DCD8CE;}
.sx td {padding: 5px 6px; border-bottom: 1px solid #ECE9E2; text-align: center; vertical-align: middle;}
.sx tr.gh td {background: color-mix(in srgb, var(--gc) 8%, #fff); border-top: 2px solid var(--gc); text-align: left; padding: 8px 14px;
  font-weight: 800; font-size: .86rem;}
.sx tr.gh td span {font-weight: 600; font-size: .74rem; color: #55514A; margin-left: 10px;}
.sx tr.gh td span b {color: #191918;}
.sx tr.hd td {background: #FAF9F5; padding-top: 6px; padding-bottom: 6px;}
.sx td.nm {text-align: left; padding-left: 14px; overflow: hidden;}
.sx td.nm b {display: block; font-size: .8rem; font-weight: 650; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
.sx tr.hd td.nm b {font-weight: 800; color: #3A3833;}
.sx tr.kid td.nm {padding-left: 28px;}
.sx tr.kid td.nm b {font-weight: 500; color: #2A2825;}
.sx td.nm small {display: flex; align-items: center; gap: 6px; margin-top: 3px; font-size: .68rem; color: #736F66; white-space: nowrap; overflow: hidden;}
.sx .bd {display: inline-block; border-radius: 999px; padding: 1px 8px; font-weight: 700; font-size: .66rem; flex: none;}
.sx .dg, .sx th.dh .dg {display: grid; grid-template-columns: repeat(var(--nd), minmax(0, 1fr)); gap: 3px;}
.sx .dg i {height: 30px; border-radius: 6px; background: #F4F2ED; font-style: normal; font-size: .72rem; font-weight: 800;
  display: flex; align-items: center; justify-content: center; font-variant-numeric: tabular-nums; letter-spacing: -.3px; overflow: hidden;}
.sx .dg i.o {background: #FAF9F6; box-shadow: inset 0 0 0 1px #EFECE6;}
.sx .dg i.u {background: #4A6B5D; color: #fff;}
.sx .dg i.b {background: #EED6A4; color: #6B4510;}
.sx .dg i.t {outline: 2.5px solid #D97757; outline-offset: 1px;}
.sx .dg i.w, .sx th.dh .dg em.w {margin-left: 5px;}
.sx th.dh .dg em {font-style: normal; font-size: .72rem; line-height: 1.1; color: #2A2825;}
.sx th.dh .dg em small {display: block; font-size: .6rem; color: #736F66; font-weight: 600;}
.sx th.dh .dg em.o, .sx th.dh .dg em.o small {color: #C84B31;}
.sx th.dh .dg em.t {background: #D97757; color: #fff; border-radius: 6px;} .sx th.dh .dg em.t small {color: #FDF2EE;}
.sx td.days {font-weight: 800; font-size: .84rem; font-variant-numeric: tabular-nums;}
.sx td.days small {display: block; font-weight: 600; color: #736F66; font-size: .68rem;}
.sx tr.qt td {background: #FBFAF7;}
.sx tr.qt .chips {display: flex; flex-wrap: wrap; gap: 6px; align-items: center;}
.sx tr.qt .chips b {font-size: .74rem; color: #55514A; margin-right: 4px;}
.sx tr.qt .chips span {font-size: .72rem; background: #F1EFEA; color: #3A3833; border-radius: 999px; padding: 3px 10px;}
.sx tbody tr td:first-child {box-shadow: inset 5px 0 0 var(--gc, transparent);}
.sx tr.gh td {box-shadow: inset 5px 0 0 var(--gc);}
.sx .dg i.u {background: color-mix(in srgb, var(--gc) 82%, #fff);}
.sx .dg i.b {background: color-mix(in srgb, var(--gc) 16%, #fff); color: var(--gc); box-shadow: inset 0 0 0 1.5px color-mix(in srgb, var(--gc) 45%, #fff);}
.sx tr.hd td {border-top: 2px solid #E2DDD2;}
.sx tr.gh + tr.hd td {border-top: none;}
.sx tr.hd td.nm b::before {content: ""; display: inline-block; width: 8px; height: 8px; border-radius: 2px; background: var(--gc); margin-right: 7px; vertical-align: 1px;}
.sx tr.gh td {font-size: .95rem; padding: 10px 16px; color: var(--gc);}
.sx tr.gh td span {color: #55514A;}
.sx-leg {display: flex; gap: 16px; justify-content: center; font-size: .74rem; color: #55514A; margin-top: 10px; flex-wrap: wrap;}
.sx-leg i {display: inline-block; width: 12px; height: 12px; border-radius: 3px; vertical-align: -2px; margin-right: 5px;}
</style>"""


def _status_table(eq: pd.DataFrame, logs: pd.DataFrame, groups: dict, want: str, center: str, today: dt.date) -> None:
    """현황표 (2026-12-14 사용자: 막대 그림은 '추상적인 그림' 같음 → 한눈에 들어오는 표, 색은 상태 뜻. 날짜 칸이 가장 중요).
    위 = 구분별 '오늘 사용 중' 타일, 아래 = 장비마다 날짜 칸 (쓴 날 초록 · 예약 노랑, 칸 안에 그날 시간)."""
    w0, w1, _md = window(today)
    hol = calc.kr_holidays({w0.year, w1.year, today.year})
    far = max(w1, today) + dt.timedelta(days=120)
    bk_all = status.bars(logs, min(w0, today), far)
    bk = status.bars(logs, w0, w1)
    rws = status.rows(eq, groups, bk, w0, w1, want, center)
    by_all: dict[int, list[dict]] = {}
    for b in (bk_all.to_dict("records") if not bk_all.empty else []):
        by_all.setdefault(int(b["equip_id"]), []).append(b)
    days = [w0 + dt.timedelta(days=k) for k in range((w1 - w0).days + 1)]
    # 날짜별 시간 = 실적 시간을 날짜에 나눈 값 (장비 사용 등록 표와 같은 calc.expand_daily)
    near = logs[(logs["start_date"] <= pd.Timestamp(w1)) & (logs["end_date"].fillna(logs["start_date"]) >= pd.Timestamp(w0))] \
        if not logs.empty else logs
    dh: dict[tuple[int, dt.date], float] = {}
    who: dict[tuple[int, dt.date], list[str]] = {}
    if not near.empty:
        comp = dict(zip(near["id"].astype(int), near["company"]))
        ex = calc.expand_daily(near.assign(end_date=near["end_date"].fillna(near["start_date"])),
                               db.get_settings().get("alloc_mode", "spread"))
        for r in ex.itertuples(index=False):
            k = (int(r.equip_id), r.day.date() if hasattr(r.day, "date") else r.day)
            if r.hours > 0:
                dh[k] = dh.get(k, 0.0) + float(r.hours)
                nm = bar_name(comp.get(int(r.log_id), ""))
                if nm not in who.setdefault(k, []):
                    who[k].append(nm)
    secs = GROUPS if want == "전체" else [want]

    def state(bs: list[dict]) -> str:
        if any(b["start"] <= today <= b["end"] for b in bs):
            return "now"
        return "soon" if any(today < b["start"] <= today + dt.timedelta(days=7) for b in bs) else "idle"

    mon = {d for d in days if d.weekday() == 0 and d > w0}
    head_days = "".join(
        f"<em class='{'t' if d == today else ('o' if status.is_off(d, hol) else '')}{' w' if d in mon else ''}'>{d.day}"
        f"<small>{WEEKDAY[d.weekday()]}</small></em>" for d in days)
    tiles, body = [], []
    for sec in secs:
        rs = [r for r in rws if r["group"] == sec]
        if not rs:
            continue
        gc = CATS[sec][1]
        units = [r for r in rs if not r["head"] or r["own"]]
        sts = {r["id"]: state(by_all.get(r["id"], [])) for r in units}
        n_now = sum(1 for v in sts.values() if v == "now")
        n_soon = sum(1 for v in sts.values() if v == "soon")
        n = len(units)
        tiles.append(f"<div class='sx-tile' style='--gc:{gc}'><div class='t'>{GROUP_LABEL[sec]}</div>"
                     f"<div class='n'>{n_now}<small> / {n}</small></div><div class='s'>오늘 사용 중 · 7일 안 예약 <b>{n_soon}</b></div></div>")
        body.append(f"<tr class='gh' style='--gc:{gc}'><td colspan='3'>{GROUP_LABEL[sec]}"
                    f"<span>사용 중 <b>{n_now}</b> · 예약 <b>{n_soon}</b> · 비어 있음 <b>{n - n_now - n_soon}</b></span></td></tr>")
        win_ids = {i for (i, _d) in dh} | (set(bk["equip_id"].astype(int)) if not bk.empty else set())
        busy = {r["root"] for r in units if r["id"] in win_ids or sts[r["id"]] != "idle"}
        quiet = [r for r in rs if r["root"] not in busy and r["id"] == r["root"]]
        for r in rs:
            if r["root"] not in busy:
                continue
            kid = r["id"] != r["root"]
            nm = html.escape(r["name"])
            if r["head"] and not r["own"]:
                body.append(f"<tr class='hd' style='--gc:{gc}'><td class='nm' title='{html.escape(r['full'])}'><b>{nm}</b>"
                            f"<small>{html.escape(r['center'])}</small></td><td></td><td></td></tr>")
                continue
            bs = by_all.get(r["id"], [])
            stt = sts[r["id"]]
            bg, fg, lab = ST_COL[stt]
            cells, nu, hu, pl = [], 0, 0.0, 0
            for d in days:
                h = dh.get((r["id"], d), 0.0)
                off = status.is_off(d, hol)
                cls = ("u" if d <= today else "b") if h > 0 else ("o" if off else "")
                if h > 0 and d <= today:
                    nu, hu = nu + 1, hu + h
                elif h > 0:
                    pl += 1
                tip = f"{d:%m/%d} · {', '.join(who.get((r['id'], d), []))} · {round(h, 1):g}h" if h > 0 else f"{d:%m/%d}"
                cells.append(f"<i class='{cls}{' t' if d == today else ''}{' w' if d in mon else ''}' title='{html.escape(tip)}'>"
                             f"{f'{round(h, 1):g}' if h > 0 else ''}</i>")
            nxt = sorted((b for b in bs if b["start"] > today), key=lambda b: b["start"])
            cur = [b for b in bs if b["start"] <= today <= b["end"]]
            note = (f"{html.escape(bar_name(cur[0]['company']))} ~{cur[0]['end']:%m.%d}" if cur else
                    (f"다음 {nxt[0]['start']:%m.%d} {html.escape(bar_name(nxt[0]['company']))}" if nxt else ""))
            sub = html.escape(r["center"]) if not kid else ""
            body.append(f"<tr class='{'kid' if kid else ''}' style='--gc:{gc}'><td class='nm' title='{html.escape(r['full'])}'><b>{nm}</b>"
                        f"<small><span class='bd' style='background:{bg};color:{fg}'>{lab}</span>{note or sub}</small></td>"
                        f"<td><div class='dg' style='--nd:{len(days)}'>{''.join(cells)}</div></td>"
                        f"<td class='days'>{nu}일<small>{round(hu, 1):g}h{f' · 예약 {pl}일' if pl else ''}</small></td></tr>")
        if quiet:
            chips = "".join(f"<span title='{html.escape(r['full'])}'>{html.escape(r['name'])}</span>" for r in quiet)
            body.append(f"<tr class='qt' style='--gc:{gc}'><td colspan='3'><div class='chips'><b>이 기간 안 쓴 장비 {len(quiet)}대</b>{chips}</div></td></tr>")
    st.markdown(ST_CSS, unsafe_allow_html=True)
    st.markdown(f"<div class='sx-tiles' style='--nt:{len(tiles)}'>{''.join(tiles)}</div>", unsafe_allow_html=True)
    per = f"{w0.month}월" if (w1 - w0).days > 7 else "이번 주"
    st.markdown(
        f"<div class='sx'><table><colgroup><col style='width:280px'><col><col style='width:92px'></colgroup>"
        f"<thead><tr><th>장비</th><th class='dh'><div class='dg' style='--nd:{len(days)}'>{head_days}</div></th><th>{per} 사용</th></tr></thead>"
        f"<tbody>{''.join(body)}</tbody></table></div>", unsafe_allow_html=True)
    st.markdown("<div class='sx-leg'><span><i style='background:#7A766E'></i>쓴 날 (진한 색, 숫자 = 그날 시간)</span>"
                "<span><i style='background:#F1EFEA;box-shadow:inset 0 0 0 1.5px #B9B4AA'></i>예약된 날 (옅은 색)</span>"
                "<span>색 = 구분 (시험(환경)·시험(충방전)·제조·분석)</span>"
                "<span><i style='background:#FAF9F6;box-shadow:inset 0 0 0 1px #EFECE6'></i>주말·공휴일</span>"
                "<span><i style='outline:2px solid #D97757;outline-offset:-2px'></i>오늘</span></div>", unsafe_allow_html=True)


def _legend() -> None:
    """막대 색 = 업체 (2026-12-09 사용자). 구분(시험·제조·분석)은 묶음 제목 띠의 색으로."""
    bg, fg = INNER
    leg = ("<span>막대 색 = 업체 (같은 업체는 늘 같은 색)</span>"
           f"<span><i style='background:{bg};box-shadow:inset 0 0 0 1.5px {fg}'></i>내부 (충북테크노파크)</span>"
           "<span style='margin-left:10px'><i style='background:color-mix(in srgb,#E6F2EC 45%,#F6F4EF)'></i>끝남 (흐린 색)</span>"
           "<span><b style='color:#C84B31;font-weight:650'>빨간 날짜</b> = 주말·공휴일 (가동률 제외)</span>")
    st.markdown(f"<div class='es-leg'>{leg}</div>", unsafe_allow_html=True)


def _charger_board(center: str, all_open: bool, today: dt.date) -> None:
    """시험(충방전) (2026-11-23 사용자: 충방전도 새 디자인으로): 충방전기 → 챔버 줄 + 기간 막대, ⊕ 로 채널 줄.
    센터마다 제목 줄에 오늘 사용 채널 (예전 큰 숫자 상자 대신). 이 기간 예약이 없는 충방전기는 맨 아래 한 상자."""
    from core import chargers
    ch = db.load_channels()
    if ch.empty:
        st.info("챔버 구성이 아직 없어요. 챔버 구성은 관리자에게 문의해 주세요.")
        charger_board._config_editor(ch, db.load_equipment())
        return
    w0, w1, md = window(today)
    span = (w1 - w0).days + 1
    bk = chargers.bookings(db.load_logs())
    stt = chargers.status(ch, bk, today)
    if center != "전체":
        stt = stt[stt["center"] == center]
    if stt.empty:
        st.markdown("<div class='tl2' style='padding:28px;text-align:center;color:#55514A'>이 센터에 충방전기가 없어요.</div>",
                    unsafe_allow_html=True)
        return
    hol, day_px, cols, hd = _frame(w0, w1, md, today)
    by_ch: dict[int, list[dict]] = {}
    for b in (bk.to_dict("records") if not bk.empty else []):
        if b["end"] >= w0 and b["start"] <= w1:
            by_ch.setdefault(int(b["chamber_id"]), []).append(b)

    def as_bar(b: dict, chs: list[int]) -> dict:
        n_used, n_all = len(chargers.used_of(b["ch_part"], chs)), len(chs)
        return {**b, "cat": status.PURPOSE_CAT.get(b["purpose"], "시험"),
                "note": f"{n_used}/{n_all}ch" if 0 < n_used < n_all else ""}

    def lane_html(bs: list[dict], y0: int = 7) -> tuple[str, int]:
        return _lanes(bs, w0, w1, today, hol, day_px, y0)

    recs = stt.to_dict("records")
    out, show_css, idle = [], [], []
    for cen in dict.fromkeys(r["center"] for r in recs):
        rs = [r for r in recs if r["center"] == cen]
        units = list(dict.fromkeys(r["unit"] for r in rs))
        busy = [u for u in units if any(by_ch.get(int(r["id"])) for r in rs if r["unit"] == u)]
        idle += [(cen, u, [r for r in rs if r["unit"] == u]) for u in units if u not in busy]
        if not busy:
            continue
        total = int(sum(int(r["ch_count"] or 0) for r in rs))
        used = int(sum(int(r["used"] or 0) for r in rs))
        pct = f" · {used / total:.0%}" if total else ""
        out.append(f"<div class='grpw{'' if out else ' first'}' style='--gc:{CATS[CHARGER][1]}'><div class='grp'><i style='background:{CATS[CHARGER][1]}'></i>{html.escape(cen)}"
                   f"<span>오늘 사용 <em>{used}</em> / {total} ch{pct}</span></div></div>")
        for u in busy:
            urs = [r for r in rs if r["unit"] == u]
            spec = charger_board._spec(urs[0].get("unit_sheet", "")) or charger_board._spec(u) or f"{sum(int(r['ch_count'] or 0) for r in urs)}ch"
            u_used = sum(int(r["used"] or 0) for r in urs)
            u_all = sum(int(r["ch_count"] or 0) for r in urs)
            on = any(r["now"] for r in urs)
            soon = any(r["next"] for r in urs)
            sd = "now" if on else ("soon" if soon else "")
            sub = spec + (f" · 오늘 {u_used}/{u_all}ch" if on else "")
            out.append(f"<div class='r dv nob'><div class='nm' title='{html.escape(u)}'><b><span class='sd d-{sd}'></span>"
                       f"{html.escape(charger_board._short(u))}</b><small>{html.escape(sub)}</small></div>"
                       f"<div class='ln' style='height:38px'></div></div>")
            for r in urs:
                cid = int(r["id"])
                chs = chargers.chamber_chs(r["channels"], r["ch_count"])
                bs = [as_bar(b, chs) for b in by_ch.get(cid, [])]
                bars, h = lane_html(bs, 14)
                name = r["chamber"] or r["cycler"] or "전체"
                rng = html.escape(str(r["channels"]).replace("-", "~"))
                cyc = html.escape(r["cycler"]) + " · " if r["chamber"] and r["cycler"] else ""
                if len(chs) > 1:
                    tog = (f"<label class='es-ck'><input type='checkbox' id='ck{cid}'><i>+</i>"
                           f"<b>{html.escape(name)}</b></label>")
                    show_css.append(f".tl2-in:has(#ck{cid}:checked) .g{cid}{{display:grid;}}")
                else:
                    tog = f"<b>{html.escape(name)}</b>"
                out.append(f"<div class='r dv kid cb'><div class='nm'>{tog}<small>{cyc}ch {rng}</small></div>"
                           f"<div class='ln' style='{LNH}:{h}px'>{bars or '<span class=free>비어 있음</span>'}</div></div>")
                if len(chs) > 1:  # ⊕ 를 누르면 채널마다 한 줄
                    for n in chs:
                        mine = [as_bar({**b, "ch_part": ""}, [n]) for b in by_ch.get(cid, [])
                                if n in chargers.used_of(b["ch_part"], chs)]
                        cb, chh = lane_html(mine, 3)
                        out.append(f"<div class='r dv kid chx g{cid}'><div class='nm'><b>ch {n}</b></div>"
                                   f"<div class='ln' style='{LNH}:{chh}px'>{cb}</div></div>")
    if out:
        st.markdown(
            "<style>" + "".join(show_css) + "</style>"
            f"<div class='tl2{' all' if all_open else ''}{' vis' if VIS else ''}' style='--gc:{CATS[CHARGER][1]};--nw:{NAME_W}px;--n:{len(_vdays(w0, w1))};--md:{md}px'><div class='tl2-in'>"
            f"<div class='cols'>{''.join(cols)}</div>"
            f"<div class='r hd'><div class='nm'></div><div class='ln'>{''.join(hd)}</div></div>"
            + "".join(out) + "</div></div>", unsafe_allow_html=True)
    if idle:
        n_ch = sum(int(r["ch_count"] or 0) for _, _, urs in idle for r in urs)
        by_cen: dict[str, list[str]] = {}
        for cen, u, urs in idle:
            spec = charger_board._spec(urs[0].get("unit_sheet", "")) or charger_board._spec(u)
            by_cen.setdefault(cen, []).append(
                f"<span class='chip' title='{html.escape(u)}'>{html.escape(charger_board._short(u))}"
                + (f" <small>{html.escape(spec)}</small>" if spec else "") + "</span>")
        ig = "".join(f"<div class='k'><i style='background:{CATS[CHARGER][1]}'></i>{html.escape(c)}</div>"
                     f"<div class='chips'>{''.join(v)}</div>" for c, v in by_cen.items())
        st.markdown(f"<details class='es-idle'><summary>이 기간 예약 없는 충방전기 <span>{len(idle)}대 · {n_ch} ch</span><em></em>"
                    f"</summary><div class='ig'>{ig}</div></details>", unsafe_allow_html=True)
    _legend()

    mine = bk[bk["chamber_id"].isin(set(stt["id"].astype(int)))] if not bk.empty else bk
    if not mine.empty:  # 예약 고치기 (달력 입력 카드로 엶)
        name_of = dict(zip(stt["id"].astype(int), stt["chamber"]))
        opts = mine.sort_values("start").drop_duplicates("key").to_dict("records")
        with st.container(key="cb_edit", horizontal=True, gap="small", vertical_alignment="center"):
            pick = st.selectbox(
                "예약 고치기", range(len(opts)), index=None, placeholder="고칠 예약 고르기 (기간 · 챔버 · 업체)",
                label_visibility="collapsed", key="cb_pick", width=420,
                format_func=lambda i: " · ".join([
                    ", ".join(name_of.get(int(c), "?") for c in mine.loc[mine["key"] == opts[i]["key"], "chamber_id"]),
                    opts[i]["company"], chargers.span_text(opts[i]["start"], opts[i]["end"], today)]))
            st.button("고치기", icon=":material/edit:", key="cb_edit_go", disabled=pick is None,
                      on_click=charger_board._edit, args=(opts[pick] if pick is not None else {},))


def status_span(b: dict, today: dt.date) -> str:
    from core import chargers
    if b["start"] == b["end"]:  # 하루짜리는 날짜 하나만
        return f"{b['start']:%m.%d}" if b["start"].year == today.year else f"'{b['start']:%y.%m.%d}"
    return chargers.span_text(b["start"], b["end"], today)


def bar_name(c: str) -> str:
    """막대에 쓰는 이름: 충북테크노파크(우리 기관) 사용은 '내부' (2026-12-09 사용자: 내부 = 충북테크노파크)."""
    return "내부" if is_inner(c) else short_comp(c)


def short_comp(c: str) -> str:
    """막대에 쓸 짧은 업체 이름: 주식회사·(주)·(재) 같은 말은 뺌 (말풍선엔 전체 이름)."""
    t = re.sub(r"\(주\)|\(재\)|㈜|주식회사", "", str(c)).strip()
    return re.sub(r"\s+", " ", t) or str(c)


def _excel(want: str, center: str) -> bytes:
    """시험파트 '참고_시험평가장비 가동률' 파일과 같은 형식: 총괄 + 장비마다 하루 한 줄 (올해 1/1 ~ 12/31)."""
    today = dt.date.today()
    ys, ye = dt.date(today.year, 1, 1), dt.date(today.year, 12, 31)
    eq, logs = db.load_equipment(), db.load_logs()
    groups = status.device_group(eq, db.load_channels())
    rws = status.rows(eq, groups, status.bars(logs, ys, ye), ys, ye, want, center, busy_first=False)
    title = "장비 가동 현황 · " + GROUP_LABEL.get(want, "전체") + (f" · {center}" if center != "전체" else "")
    extra = charger_board.excel_bytes(center) if want in ("전체", CHARGER) else None
    return status.to_excel(rws, logs, eq, today.year, today, db.get_settings(), title, extra)


def render() -> None:
    from views import common
    if st.session_state.pop("cb_go_input", False) and "input" in common.PAGES:
        st.switch_page(common.PAGES["input"])  # 예약·고치기는 장비 사용 등록 달력 카드에서
    st.markdown(charger_board.CSS + CSS, unsafe_allow_html=True)
    st.html(WIDE_CSS)
    # 2026-12-11 사용자: 버튼 줄을 넉넉하게 → '작게 보기' 스위치는 제목 줄 오른쪽 끝으로 (유지보수 연도처럼)
    with st.container(key="es_head"):
        hl, hr = st.columns([1, 1], vertical_alignment="center")
        with hl:
            page_header("장비 가동 현황", "현황")
        with hr, st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
            st.toggle("주말 숨기기", key="es_hidewe", help="토·일 칸을 빼고 평일만 보여 줘요 (가동률 계산은 그대로)")
            big = zoom_toggle("es_zoom")
    today = dt.date.today()
    eq = db.load_equipment()
    logs = db.load_logs()
    groups = status.device_group(eq, db.load_channels())
    cens = set(db.equip_centers(eq).values())
    order = [c for c in db.CENTER_SHORT.values() if c in cens]

    # 2026-11-21 사용자: 버튼 두 줄이 복잡 → 한 줄 (센터는 작은 선택 칸, 엑셀은 아이콘)
    # 2026-11-23 사용자: 구분 버튼은 시험(환경) / 시험(충방전) / 제조 / 분석 그대로
    with st.container(key="es_top", horizontal=True, gap="small", vertical_alignment="center"):
        want = st.segmented_control("구분", ["전체"] + GROUPS, key="es_cat",
                                    default=None if "es_cat" in st.session_state else "전체",
                                    format_func=lambda g: GROUP_LABEL.get(g, g), label_visibility="collapsed") or "전체"
        st.space("stretch")
        # 기간 고르기 · 넘기기 (충방전기도 같은 타임라인, 2026-11-23)
        if st.session_state.get("es_span") not in (None, *SPANS):
            st.session_state.pop("es_span")
        st.segmented_control("기간", list(SPANS), key="es_span", default=None if "es_span" in st.session_state else "1달",
                             label_visibility="collapsed", on_change=lambda: st.session_state.update(es_shift=0))
        with st.container(key="es_nav", horizontal=True, gap="xsmall", width="content"):
            st.button("", icon=":material/chevron_left:", key="es_prev", on_click=_move, args=(-1,), help="앞 기간")
            st.button("오늘", key="es_today", on_click=_move, args=(0,))
            st.button("", icon=":material/chevron_right:", key="es_next", on_click=_move, args=(1,), help="다음 기간")
        # 2026-12-11 사용자: 아이콘 → '엑셀로 내려받기' 글자 버튼, 센터 칸과 같은 크기(146px, 한 줄에 들어가게)
        center = st.selectbox("센터", ["전체"] + order, key="cb_center",
                              label_visibility="collapsed", width=146) or "전체"
        tag = GROUP_LABEL.get(want, "전체").replace("(", "_").replace(")", "")
        st.download_button("엑셀로 내려받기", lambda want=want, center=center: _excel(want, center),
                           icon=":material/download:", key="es_dl", help="시험파트 가동률 파일 형식", width=146,
                           file_name=f"{today.year}_장비 가동률_{tag}_{today:%y%m%d}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    zoom_css("es_zoom", big)
    if big:  # 확대 모드: 화면 가득 + 아주 조금만 크게 (2026-12-07 사용자: 글자가 엄청 커질 필요는 없음)
        st.markdown("<style>@media (min-width:641px){.tl2,.es-idle,.es-leg{zoom:1.08}}</style>", unsafe_allow_html=True)

    if want == CHARGER:
        with st.container(key="es_chg", horizontal=True, gap="small", vertical_alignment="center"):
            all_open = st.toggle("채널 모두 펼치기", key="cb_all")
        _charger_board(center, all_open, today)
    else:
        (_status_table if VIEW == "표" else _device_board)(eq, logs, groups, want, center, today)


def render_chargers() -> None:
    """예전 주소 /chargers: 장비 가동 현황의 시험(충방전)으로."""
    from views import common
    st.session_state.es_cat = CHARGER
    if "status" in common.PAGES:
        st.switch_page(common.PAGES["status"])
    render()
