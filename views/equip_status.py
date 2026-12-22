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
from ui_style import BAR_INNER, company_bar_colors, page_header, zoom_css, zoom_toggle
from views import charger_board
from views.common import ACCENT, soft_pills
from views.entry_grid import GROUPS as BOARD, GROUP_PAIR, equip_groups, is_inner, legend_html, month_colors

# 2026-12-17 사용자: 구분 버튼을 장비 사용 등록과 똑같이 (시험(환경)/시험(충방전)/제조(오창)/제조(문백)/분석, 맨 앞 '전체'는 그대로)
CHG = "시험(충방전)"


def _gc(g: str) -> str:
    """구분 색 (장비 사용 등록 구분 버튼과 같은 색)."""
    return GROUP_PAIR.get(g, ("#3F3D38", "#EAE8E3"))[0]

# 2026-11-23 사용자: 표처럼 칸이 많고 '일정 없는 장비' 줄이 구분마다 반복돼 보기 안 좋음 → A안 (타임라인 정리형)
# 장비 이름 칸 하나 + 기간 막대 (업체는 막대 안, 날짜는 옆), 기간 1주/1달 + ‹ 오늘 ›, 일정 없는 장비는 맨 아래 한 상자.
SPANS = {"1주": 110, "1달": 30}  # 하루 최소 px
WEEKDAY = "월화수목금토일"
from ui_style import NAME_W  # 이름 칸 폭 = 장비 사용 등록 표와 같게 (2026-12-15)
ROW_H = 32  # 2026-12-17 사용자 세 번째: 같은 비율로 조금 더 (36 → 32, 약 10%). 12-15엔 40 → 36.
# 2026-12-15 사용자: 장비 사용 등록 표와 같은 줄 높이·글씨·칸 폭 (52 → 40, 배율 .97 → 1, 주말 숨기기 기본 켬).
# 장비 한 줄 높이 (2026-12-14 사용자: 주장비·세부 모두 같게, 쓴 날짜 칸은 위아래 꽉 채워 색칠)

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
  /* 2026-12-17 구분 버튼이 여섯 개(대수 포함)라 줄이 넘치면 센터·엑셀은 다음 줄 오른쪽 끝으로 */
  .st-key-es_top > div:has(.st-key-cb_center), .st-key-es_top > .st-key-cb_center {margin-left: auto;}
}
.st-key-es_head {position: relative; border-bottom: 1px solid #DCD8CE; margin-bottom: 18px; padding-bottom: 12px;}
.st-key-es_head .ph2 {border-bottom: none; margin-bottom: 0;}
.st-key-es_head .ph2::after {display: none;}
.st-key-es_head::after {content: ''; position: absolute; left: 0; bottom: -1px; width: 120px; height: 2px; background: linear-gradient(90deg, #D97757, transparent);}
@media (min-width: 641px) {
  .st-key-es_cat [data-testid="stButtonGroup"] > div:has(> button) {grid-auto-columns: 140px !important;}  /* 2026-12-17 색 점 + 대수가 붙어 92 → 140 */
}
</style>"""

# 2026-12-22 사용자: "한 칸 한 칸이 좌우로 너무 긴 것 같음, 이름 칸 말고 날짜 칸만 줄여 주세요"
# → 1달처럼 날짜가 많을 때만 날짜 칸 폭을 78px 까지로 (이름 칸은 그대로). 1주는 그대로 넓게.
# 장비 사용 등록 표와 전체 폭이 같게: 둘 다 NAME_W + 날짜 수 × 78px (entry_grid.DAY_MAX), 둘 다 zoom .92


def _cap(w0, w1) -> str:
    if len(_vdays(w0, w1)) <= 7:
        return ""
    # 2026-12-22 사용자: 표가 좁아져 가운데로 왔으니 위 버튼 줄도 표 양 끝에 맞게 (표 = .tl2 zoom 배율만큼 작게 보임)
    z = .9 if st.session_state.get("zoom_small") else .92
    w = (NAME_W + len(_vdays(w0, w1)) * 78) * z
    st.html("<style>@media (min-width:641px){.st-key-es_top,.st-key-es_chg{max-width:%.1fpx;"
            "margin-left:auto !important;margin-right:auto !important}"
            # 같은 날 사용자: 제목 줄(제목·밑줄·'주말 숨기기·작게 보기' 스위치)도 표 양 끝에
            ".st-key-es_head{max-width:%.1fpx;margin-left:auto !important;margin-right:auto !important}}</style>" % (w, w))
    return " cap"


CSS = """<style>
@media (min-width:641px){.tl2.cap {max-width: calc(var(--nw) + var(--n) * 78px); margin-left: auto; margin-right: auto;}}
.st-key-es_top {align-items: center; margin-bottom: .2rem; row-gap: 8px; flex-wrap: wrap;}
.st-key-es_nav {flex: none; width: auto !important;}
.st-key-es_nav button {min-height: 34px; padding: 0 10px;}
.st-key-es_span {flex: none; width: auto !important;}
.st-key-cb_edit {margin-top: .8rem;}
.stElementContainer:has([data-testid=stMarkdownContainer] > style:only-child) {display: none;}
.tl2 {margin-top: 0 !important;}
.tl2 {background: var(--panel); border-radius: 18px; overflow-x: auto; padding: 4px 0 10px; margin-top: .3rem;}
.tl2-in {position: relative; min-width: calc(var(--nw) + var(--n) * var(--md));}
.tl2 .cols {position: absolute; top: 0; bottom: 0; left: var(--nw); right: 0; pointer-events: none;}
.tl2 .cols i {position: absolute; top: 56px; bottom: 0;}
.tl2 .cols i.wl {top: 3px; width: 0; border-left: 1px solid #E0DCD3;}
.tl2 .cols i.dl {width: 0; border-left: 1px solid #F0EDE6;}
.tl2 .cols i.wl {border-left-color: #D8D1C4 !important;}
.tl2 .r.dv:hover {background: rgba(217,119,87,.035);}
.tl2.vis .r.dv .bar {background: var(--cb); color: var(--c); box-shadow: none; font-weight: 700;}
.tl2.vis .r.dv .bar small.pd {opacity: .92; font-weight: 600;}
.tl2.vis .r.dv .nm {box-shadow: inset 4px 0 0 var(--gc);}
.tl2.vis .r.dv.kid .nm {box-shadow: inset 4px 0 0 color-mix(in srgb, var(--gc) 35%, #FFFFFF);}
.tl2.vis .r.dv:not(.kid) {border-top: 1.5px solid #D3CCBE;}
.tl2.vis .grpw {margin-top: 0; border-top: 3px solid var(--gc); background: color-mix(in srgb, var(--gc) 10%, #FFFFFF);}
.tl2.vis .grpw.first {margin-top: 0;}
.tl2.vis .grpw .grp {font-size: 1rem; color: var(--gc); padding: 6px 20px;}
.tl2.vis .grpw .grp i {width: 12px; height: 12px; border-radius: 3px;}
.tl2.vis .grpw .grp span {color: #55514A;}
.tl2.vis .grpw .grp span em {color: var(--gc); font-weight: 750;}
.tl2.vis .r.dv:hover {background: color-mix(in srgb, var(--gc) 4%, transparent);}
.tl2.vis .r.dv .bar {border-radius: 0; padding: 0 6px; box-shadow: inset 0 0 0 1px rgba(255,255,255,.8);}
.tl2.vis .r.dv .bar {align-items: center; flex-wrap: nowrap;}
.tl2.vis .r.dv .bar em.bx {display: flex; flex-wrap: nowrap; align-content: flex-start; height: 24px; overflow: hidden; width: 100%; min-width: 0; font-style: normal;}
.tl2.vis .chx .bar em.bx {height: 20px;}
.tl2.vis .r.dv > .nm {min-height: 32px; box-sizing: border-box; padding-top: 4px; padding-bottom: 4px;}
.tl2.vis .r.dv .ln {min-height: 32px;}
@media (min-width:641px){.tl2 .nm b, .tl2 .dv.kid .nm b {font-size: 11px;} .tl2 .nm small {font-size: 10px;} .tl2 .hd .dy {font-size: 11px;} .tl2 .hd .dy small {font-size: 9px;} .tl2 .bar {font-size: 10px;} .tl2 .hd {height: 45px;} .tl2 .grpw .grp {padding: 4px 18px; font-size: .85rem;}}
.tl2.vis .chx .ln {min-height: 0;}
.tl2.vis .cols i.dl {top: 24px;}
.tl2.vis .grpw {background: color-mix(in srgb, var(--gc) 10%, transparent);}
.tl2.vis .grpw .grp {background: color-mix(in srgb, var(--gc) 10%, var(--panel)); padding-right: 16px;}
.tl2.vis .cols i.dl {border-left: 1px solid #E3DED4;}
.tl2.vis .cols i.wl {border-left: 2px solid #B8AE9C !important; margin-left: -1px;}
.tl2 .r.dv:hover .nm {background: color-mix(in srgb, #D97757 3.5%, var(--panel));}
.tl2 .cols i.off {background: rgba(120,104,72,.06);}
.tl2 .cols i.tw {top: 2px; background: rgba(217,119,87,.045); box-shadow: inset 2px 0 0 rgba(217,119,87,.38), inset -2px 0 0 rgba(217,119,87,.38);}
.tl2 .cols i.td {background: rgba(217,119,87,.13); box-shadow: inset 1px 0 0 rgba(217,119,87,.5), inset -1px 0 0 rgba(217,119,87,.5);}
.tl2 .r {display: grid; grid-template-columns: var(--nw) 1fr; position: relative;}
.tl2 .nm {position: sticky; left: 0; z-index: 2; background: var(--panel); padding: 6px 14px 6px 20px; min-width: 0;
  display: flex; flex-direction: column; justify-content: center; text-align: left;}
.tl2 .nm b {font-weight: 650; font-size: .86rem; color: var(--ink); white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
.tl2 .nm small {color: #736F66; font-size: .72rem; margin-top: 1px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
.tl2 .nm .sd {display: inline-block; width: 7px; height: 7px; border-radius: 50%; margin-right: 7px; vertical-align: 1px; background: #DCD8CE;}
.tl2 .nm .sd.d-now {background: #4A6B5D; box-shadow: 0 0 0 3px rgba(74,107,93,.18);}
.tl2 .nm .sd.d-soon {background: #D4A359;}
.tl2 .hd {height: 56px; border-bottom: 1px solid #E0DCD3;}
.tl2 .hd .nm.mo {font-size: 1.05rem; font-weight: 750; color: var(--ink); text-align: center; align-items: center; letter-spacing: -.01em;}
.tl2 .hd .nm.mo .ym {font-family: 'Nunito', 'Pretendard Variable', 'Pretendard', sans-serif; font-weight: 800; white-space: nowrap;
  display: inline-flex; align-items: baseline; justify-content: center; flex-wrap: wrap; column-gap: .3em;}
.tl2 .hd .nm.mo .yy {opacity: .55; font-size: .8em; color: var(--ink);}
.tl2 .hd .nm.mo .mm {color: var(--accent); font-size: 1.15em;}
.tl2 .hd .nm.mo .ym i {font-style: normal; opacity: .4; font-size: .8em;}
.tl2 .hd .dy small {display: block; font-size: .64rem; line-height: 1.15; font-weight: 600; color: #55514A;}
.tl2 .hd .ln {position: relative;}
.tl2 .hd .wk {position: absolute; top: 3px; font-size: .76rem; color: #2A2825; font-weight: 700; white-space: nowrap; display: flex; justify-content: center;}
.tl2 .hd .wk em {font-style: normal;}
.tl2 .hd .wk.tw span {background: #F6DED3; color: #A9472A; border-radius: 999px; padding: 1px 9px; margin-top: -2px;}
.tl2 .hd .wk.r {justify-content: flex-end; padding-right: 4px;}
.tl2 .hd .wk.l {justify-content: flex-start; padding-left: 4px;}
.tl2 .hd .dy {position: absolute; bottom: 3px; font-size: .72rem; color: #2A2825; font-weight: 600; text-align: center;}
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
.tl2 .bar {flex-wrap: nowrap; align-content: flex-start; container-type: inline-size;}
.tl2 .bar span.cn {flex: 0 1 auto; line-height: 24px;}
.tl2 .bar small.pd {flex: 0 0 auto; font-weight: 600; opacity: .9; font-size: .7rem; line-height: 24px;}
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
  .tl2 .hd .wk {font-size: .66rem; top: 3px;}
  .tl2 .hd .wk span {text-align: center; line-height: 1.15;}
  .tl2 .bar small.pd {display: none;}
  .tl2 .bar {padding: 0 4px;}
  .es-idle .ig {grid-template-columns: 1fr;}
  .es-idle .k {height: auto;}
  .es-leg {gap: 6px 12px; font-size: .68rem;}
}
</style>"""

INNER = BAR_INNER  # 내부 막대 색 (바탕, 글씨) = ui_style 한 군데에서 정함. 2026-12-15: 끝난 일정도 같은 색 (연하게 바꾸지 않음)


def comp_colors(comp: str) -> tuple[str, str]:
    """업체별 막대 색 (배경, 글자) — 장비 사용 등록 표와 같은 업체 색 (2026-12-15 사용자: 업체별로 색이 달랐으면).
    색표는 render 가 보는 달 전체 실적으로 만들어 둠 (entry_grid.month_colors, 사용 등록 표와 같은 규칙)."""
    try:
        cmap = st.session_state.get("_es_cmap")
    except Exception:  # noqa: BLE001 - 화면 밖(시험)에서 부를 때
        cmap = None
    return company_bar_colors(comp, is_inner(comp), cmap)




def _hide_we() -> bool:
    """2026-12-14 사용자: '주말 숨기기' 스위치 — 켜면 토·일 칸을 빼고 평일만 이어 붙여 보여 줌 (공휴일 칸은 그대로)."""
    return bool(st.session_state.get("es_hidewe", True))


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
    2026-12-17 사용자: 날짜는 모든 막대에 보이게 → 좁으면 업체 이름이 먼저 … 으로 줄고 날짜는 남음."""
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
    """같은 업체가 이어서 쓴 실적(사이가 비지 않거나 주말·공휴일만 끼면)은 막대 하나로 (2026-11-23: 하루짜리가 촘촘해 글자가 겹침).
    바로 앞 막대가 아니라 같은 업체의 마지막 막대와 견줌 (2026-12-22: 사이에 다른 업체 막대가 끼면 둘로 갈라졌음)."""
    out: list[dict] = []
    last: dict[tuple, int] = {}  # (업체, 구분) → out 에서 그 업체의 마지막 막대 자리
    for b in sorted(bs, key=lambda x: (x["start"], x["end"])):
        k_ = (b["company"], b.get("cat"))
        p = out[last[k_]] if k_ in last else None
        gap = [p["end"] + dt.timedelta(days=k) for k in range(1, (b["start"] - p["end"]).days)] if p else []
        if p and len(gap) <= 7 and all(status.is_off(d, hol) for d in gap):
            out[last[k_]] = {**p, "end": max(p["end"], b["end"]), "merged": p.get("merged", 1) + 1,
                             "log_ids": list(p.get("log_ids") or []) + list(b.get("log_ids") or []),
                             "skip_off": (bool(p.get("skip_off")) and bool(b.get("skip_off"))) or bool(gap),
                             "note": p.get("note") if p.get("note") == b.get("note") else ""}
        else:
            last[k_] = len(out)
            out.append(dict(b))
    return out


def _lanes(bs: list[dict], w0: dt.date, w1: dt.date, today: dt.date, hol: set, day_px: float, y0: int = 7) -> tuple[str, int]:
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
    # 2026-12-14 사용자: 둥근 막대보다 날짜 칸이 꽉 차게 색칠 → 줄 높이를 겹친 줄 수만큼 나눠 위아래 꽉 채움
    n = max(len(lanes), 1)
    html_ = "".join(re.sub(r"top:\d+px'>(.*)</div>$", f"top:calc(100% * {ln} / {n});height:calc(100% / {n})'><em class='bx'>\\1</em></div>",
                           _bar(b, w0, w1, today, hol, ln, y0), count=1)
                    for ln, xs in enumerate(lanes) for b in xs)
    return html_, max(ROW_H, 26 * n)  # 줄 높이 모두 같게


def week_no(mon: dt.date) -> int:
    """1년 중 몇 주차인지 (2026-12-09 사용자: 그 달 주차가 아니라 연 주차).
    ISO 8601 주 번호: 월요일 시작, 그 해 첫 목요일이 든 주 = 1주차 (예: 2026-12-07 = 50주차)."""
    return mon.isocalendar()[1]


def _months(w0: dt.date, w1: dt.date) -> str:
    """머리 줄 왼쪽 칸의 연·달: 사용 등록 달력 머리처럼 작은 회색 연도 + 큰 주황 달 (2026-12-17 사용자: 해가 바뀌면 연도가 보여야 함).
    '2026 12월', 달이 걸치면 '2026 11월·12월', 해가 바뀌면 '2026 12월 · 2027 1월'."""
    yy = lambda y: f"<span class='yy'>{y}</span>"  # noqa: E731
    mm = lambda m: f"<span class='mm'>{m}월</span>"  # noqa: E731
    if (w0.year, w0.month) == (w1.year, w1.month):
        body = f"{yy(w0.year)}{mm(w0.month)}"
    elif w0.year == w1.year:
        body = f"{yy(w0.year)}{mm(w0.month)}<i>·</i>{mm(w1.month)}"
    else:
        body = f"{yy(w0.year)}{mm(w0.month)}<i>·</i>{yy(w1.year)}{mm(w1.month)}"
    return f"<span class='ym'>{body}</span>"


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
        # 주 이름 'n주차' (2026-12-14 사용자: 날짜는 빼고 주차만, 달은 왼쪽 칸에 '12월'): 그 주 (보는 기간 안 부분) 가운데. 끝에 걸린 짧은 주는 오른쪽 끝에 붙임.
        # 기간 첫날이 주 중간이면 (예: 12월 1일 화) 그 앞부분 주도 3일 이상이면 이름을 붙임
        e = min(wm + dt.timedelta(days=6), w1)
        n = sum(1 for k in range((e - d).days + 1) if d + dt.timedelta(days=k) in vis)
        if d.weekday() == 0 or (first and n >= 3):
            # 주 이름은 언제나 그 주 날짜들 가운데 (2026-12-10 사용자: 달 처음·끝의 잘린 주도).
            # 2일 이하로 짧게 잘린 끝 주만 글자가 잘리지 않게 오른쪽 끝에 붙임
            pos = "c" if n >= 3 else "r"
            tw = " tw" if wm == mon else ""
            hd.append(f"<div class='wk {pos}{tw}' style='left:{pc(d):.3f}%;width:{n / span * 100:.3f}%'><span>{week_no(wm)}주차</span></div>")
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
    rws = status.rows(eq, groups, bk, w0, w1, want, center, glist=BOARD)
    if not rws:
        st.markdown("<div class='tl2' style='padding:28px;text-align:center;color:#55514A'>이 구분·센터에 장비가 없어요.</div>",
                    unsafe_allow_html=True)
        return
    by_eq: dict[int, list[dict]] = {}
    for b in (db.to_records(bk) if not bk.empty else []):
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


    def lane_html(bs: list[dict], y0: int = 7) -> tuple[str, int]:
        return _lanes(bs, w0, w1, today, hol, day_px, y0)

    def dot(bs: list[dict]) -> str:
        ss = {_state(b, today) for b in bs}
        return "now" if "now" in ss else ("soon" if "soon" in ss else "")

    out, idle = [], {}
    secs = BOARD if want == "전체" else [want]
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
        out.append(f"<div class='grpw{'' if out else ' first'}' style='--gc:{_gc(sec)}'><div class='grp'><i style='background:{_gc(sec)}'></i>{sec}"
                   f"<span>오늘 <em>{n_now}</em> · 예정 <em>{n_soon}</em> · 전체 {len(roots)}대</span></div></div>")
        for rt in busy:
            xs = fam[rt]
            head = xs[0]
            own = by_eq.get(rt, [])
            nk = n_kids.get(rt, 0)
            sub = " · ".join(x for x in (head["center"], f"세부 {nk}" if nk else "") if x)
            bars, h = lane_html(own, 14)
            out.append(f"<div class='r dv{'' if own else ' nob'}' style='--gc:{_gc(sec)}'><div class='nm' title='{html.escape(head['full'])}'>"
                       f"<b><span class='sd d-{dot(fam_bars[rt])}'></span>{html.escape(head['name'])}</b><small>{html.escape(sub)}</small></div>"
                       f"<div class='ln' style='min-height:{h}px'>{bars}</div></div>")
            for x in xs[1:]:
                bs = by_eq.get(x["id"], [])
                if not bs:  # 이 기간에 실적이 없는 세부장비는 줄을 만들지 않음 (세부 n 으로만)
                    continue
                bars, h = lane_html(bs)
                out.append(f"<div class='r dv kid' style='--gc:{_gc(sec)};--dp:{max(x['depth'] - 1, 0)}'><div class='nm' title='{html.escape(x['full'])}'>"
                           f"<b>{html.escape(x['name'])}</b></div><div class='ln' style='min-height:{h}px'>{bars}</div></div>")
    st.markdown(
        f"<div class='tl2 vis{_cap(w0, w1)}' style='--nw:{NAME_W}px;--n:{len(_vdays(w0, w1))};--md:{md}px'><div class='tl2-in'>"
        f"<div class='cols'>{''.join(cols)}</div>"
        f"<div class='r hd'><div class='nm mo'>{_months(w0, w1)}</div><div class='ln'>{''.join(hd)}</div></div>"
        + "".join(out) + "</div></div>", unsafe_allow_html=True)

    n_idle = sum(len(v) for v in idle.values())
    if n_idle:
        ig = "".join(f"<div class='k'><i style='background:{_gc(g)}'></i>{g}</div><div class='chips'>"
                     + "".join(f"<span class='chip' title='{html.escape(r['full'])}'>{html.escape(r['name'])}</span>" for r in rs)
                     + "</div>" for g, rs in idle.items() if rs)
        st.markdown(f"<details class='es-idle'><summary>이 기간 일정 없는 장비 <span>{n_idle}대</span><em></em></summary>"
                    f"<div class='ig'>{ig}</div></details>", unsafe_allow_html=True)
    _legend()


def _legend() -> None:
    """2026-12-15 사용자: 막대 색 = 내부 살구 + 외부 업체마다 다른 색 (장비 사용 등록 표와 같은 안내)."""
    leg = (legend_html() + "<span><b style='color:#C84B31;font-weight:650'>빨간 날짜</b> = 주말·공휴일 (가동률 제외)</span>")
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
    bk = chargers.all_bookings()
    stt = chargers.status(ch, bk, today)
    if center != "전체":
        stt = stt[stt["center"] == center]
    if stt.empty:
        st.markdown("<div class='tl2' style='padding:28px;text-align:center;color:#55514A'>이 센터에 충방전기가 없어요.</div>",
                    unsafe_allow_html=True)
        return
    hol, day_px, cols, hd = _frame(w0, w1, md, today)
    by_ch: dict[int, list[dict]] = {}
    for b in (db.to_records(bk) if not bk.empty else []):
        if b["end"] >= w0 and b["start"] <= w1:
            by_ch.setdefault(int(b["chamber_id"]), []).append(b)

    def as_bar(b: dict, chs: list[int]) -> dict:
        n_used, n_all = len(chargers.used_of(b["ch_part"], chs)), len(chs)
        return {**b, "cat": status.PURPOSE_CAT.get(b["purpose"], "시험"),
                "note": f"{n_used}/{n_all}ch" if 0 < n_used < n_all else ""}

    def lane_html(bs: list[dict], y0: int = 7) -> tuple[str, int]:
        return _lanes(bs, w0, w1, today, hol, day_px, y0)

    recs = db.to_records(stt)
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
        out.append(f"<div class='grpw{'' if out else ' first'}' style='--gc:{_gc(CHG)}'><div class='grp'><i style='background:{_gc(CHG)}'></i>{html.escape(cen)}"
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
                           f"<div class='ln' style='min-height:{h}px'>{bars or '<span class=free>비어 있음</span>'}</div></div>")
                if len(chs) > 1:  # ⊕ 를 누르면 채널마다 한 줄
                    for n in chs:
                        mine = [as_bar({**b, "ch_part": ""}, [n]) for b in by_ch.get(cid, [])
                                if n in chargers.used_of(b["ch_part"], chs)]
                        cb, chh = lane_html(mine, 3)
                        out.append(f"<div class='r dv kid chx g{cid}'><div class='nm'><b>ch {n}</b></div>"
                                   f"<div class='ln' style='min-height:{chh}px'>{cb}</div></div>")
    if out:
        st.markdown(
            "<style>" + "".join(show_css) + "</style>"
            f"<div class='tl2{' all' if all_open else ''} vis{_cap(w0, w1)}' style='--gc:{_gc(CHG)};--nw:{NAME_W}px;--n:{len(_vdays(w0, w1))};--md:{md}px'><div class='tl2-in'>"
            f"<div class='cols'>{''.join(cols)}</div>"
            f"<div class='r hd'><div class='nm mo'>{_months(w0, w1)}</div><div class='ln'>{''.join(hd)}</div></div>"
            + "".join(out) + "</div></div>", unsafe_allow_html=True)
    if idle:
        n_ch = sum(int(r["ch_count"] or 0) for _, _, urs in idle for r in urs)
        by_cen: dict[str, list[str]] = {}
        for cen, u, urs in idle:
            spec = charger_board._spec(urs[0].get("unit_sheet", "")) or charger_board._spec(u)
            by_cen.setdefault(cen, []).append(
                f"<span class='chip' title='{html.escape(u)}'>{html.escape(charger_board._short(u))}"
                + (f" <small>{html.escape(spec)}</small>" if spec else "") + "</span>")
        ig = "".join(f"<div class='k'><i style='background:{_gc(CHG)}'></i>{html.escape(c)}</div>"
                     f"<div class='chips'>{''.join(v)}</div>" for c, v in by_cen.items())
        st.markdown(f"<details class='es-idle'><summary>이 기간 예약 없는 충방전기 <span>{len(idle)}대 · {n_ch} ch</span><em></em>"
                    f"</summary><div class='ig'>{ig}</div></details>", unsafe_allow_html=True)
    _legend()

    mine = bk[bk["chamber_id"].isin(set(stt["id"].astype(int)))] if not bk.empty else bk
    if not mine.empty:  # 예약 고치기 (달력 입력 카드로 엶)
        name_of = dict(zip(stt["id"].astype(int), stt["chamber"]))
        opts = mine.sort_values("start").drop_duplicates("key").to_dict("records")
        ch_of: dict[str, list[str]] = {}  # 예약 → 챔버 이름들 (고르기 칸 글자마다 표를 훑지 않게)
        for k, c in zip(mine["key"], mine["chamber_id"]):
            ch_of.setdefault(k, []).append(name_of.get(int(c), "?"))
        with st.container(key="cb_edit", horizontal=True, gap="small", vertical_alignment="center"):
            pick = st.selectbox(
                "예약 고치기", range(len(opts)), index=None, placeholder="고칠 예약 고르기 (기간 · 챔버 · 업체)",
                label_visibility="collapsed", key="cb_pick", width=420,
                format_func=lambda i: " · ".join([
                    ", ".join(ch_of[opts[i]["key"]]),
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
    groups = equip_groups(eq)
    rws = status.rows(eq, groups, status.bars(logs, ys, ye), ys, ye, want, center, busy_first=False, glist=BOARD)
    title = "장비 가동 현황 · " + want + (f" · {center}" if center != "전체" else "")
    extra = charger_board.excel_bytes(center) if want in ("전체", CHG) else None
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
            st.session_state.setdefault("es_hidewe", True)  # 2026-12-15: 장비 사용 등록처럼 처음엔 켬 (칸 폭 같게)
            st.toggle("주말 숨기기", key="es_hidewe", help="토·일 칸을 빼고 평일만 보여 줘요 (가동률 계산은 그대로)")
            big = zoom_toggle("es_zoom")
    today = dt.date.today()
    eq = db.load_equipment()
    logs = db.load_logs()
    groups = equip_groups(eq)
    _w0, _w1, _ = window(today)
    st.session_state["_es_cmap"] = month_colors(logs, _w0, _w1)  # 업체 색표 (사용 등록 표와 같은 달 기준)
    cens = set(db.equip_centers(eq).values())
    order = [c for c in db.CENTER_SHORT.values() if c in cens]

    # 2026-11-21 사용자: 버튼 두 줄이 복잡 → 한 줄 (센터는 작은 선택 칸, 엑셀은 아이콘)
    # 2026-11-23 사용자: 구분 버튼은 시험(환경) / 시험(충방전) / 제조 / 분석 그대로
    with st.container(key="es_top", horizontal=True, gap="small", vertical_alignment="center"):
        # 2026-12-17 사용자: 다른 화면처럼 버튼에 대수 (= 아래 구분 제목의 '전체 n대', 고른 센터 기준)
        _bk = status.bars(logs, _w0, _w1)
        _roots: dict[str, set] = {}
        for r in status.rows(eq, groups, _bk, _w0, _w1, "전체", st.session_state.get("cb_center") or "전체", glist=BOARD):
            _roots.setdefault(r["group"], set()).add(r["root"])
        n_grp = {g: len(_roots.get(g, ())) for g in BOARD}
        n_grp["전체"] = sum(n_grp.values())
        if st.session_state.get("es_cat") not in (None, "전체", *BOARD):  # 예전 구분 이름(시험·제조 등)이 남아 있으면 전체로
            st.session_state.pop("es_cat")
        want = st.segmented_control("구분", ["전체"] + BOARD, key="es_cat",
                                    default=None if "es_cat" in st.session_state else "전체",
                                    format_func=lambda g: f"{g} {n_grp.get(g, 0)}대",
                                    label_visibility="collapsed") or "전체"
        # 2026-12-17 사용자: 장비 정보 센터 버튼과 같은 모양 (색 점 = 아래 표의 구분 색)
        soft_pills(".st-key-es_cat", [ACCENT] + [GROUP_PAIR[g] for g in BOARD], phone_cols=3)
        st.space("stretch")
        # 기간 고르기 · 넘기기 (충방전기도 같은 타임라인, 2026-11-23)
        if st.session_state.get("es_span") not in (None, *SPANS):
            st.session_state.pop("es_span")
        st.segmented_control("기간", list(SPANS), key="es_span", default=None if "es_span" in st.session_state else "1달",
                             label_visibility="collapsed", on_change=lambda: st.session_state.update(es_shift=0))
        soft_pills(".st-key-es_span", width=64)  # 같은 줄 기간 버튼도 같은 모양
        with st.container(key="es_nav", horizontal=True, gap="xsmall", width="content"):
            st.button("", icon=":material/chevron_left:", key="es_prev", on_click=_move, args=(-1,), help="앞 기간")
            st.button("오늘", key="es_today", on_click=_move, args=(0,))
            st.button("", icon=":material/chevron_right:", key="es_next", on_click=_move, args=(1,), help="다음 기간")
        # 2026-12-11 사용자: 아이콘 → '엑셀로 내려받기' 글자 버튼, 센터 칸과 같은 크기(146px, 한 줄에 들어가게)
        center = st.selectbox("센터", ["전체"] + order, key="cb_center",
                              label_visibility="collapsed", width=146) or "전체"
        tag = want.replace("(", "_").replace(")", "")
        st.download_button("엑셀로 내려받기", lambda want=want, center=center: _excel(want, center),
                           icon=":material/download:", key="es_dl", help="시험파트 가동률 파일 형식", width=146,
                           file_name=f"{today.year}_장비 가동률_{tag}_{today:%y%m%d}.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    zoom_css("es_zoom", big)
    # 확대 모드: 화면 가득 (2026-12-07 사용자: 글자가 엄청 커질 필요는 없음). 처음엔 1.08배였는데
    # 2026-12-14 사용자: "이 화면 전체 크기를 약 10%만 줄여 주세요, 너무 거대한 느낌" → 이 화면의 표만 10% 작게 (1.08 → 0.97, 작게 보기 1 → 0.9).
    # 다른 메뉴는 그대로. 휴대폰(≤640px)은 원래대로.
    # st.html(스타일만) = 화면에 빈 줄을 만들지 않음 (2026-12-14 사용자: 버튼 줄과 표 사이 빈 공간 줄이기)
    # 2026-12-22 사용자: "이것도 비율을 조금만 줄여주세요, 칸 높이가 달라지면 안 됨" → 기본 1 → 0.92 (표 전체를 같은 비율로)
    st.html("<style>@media (min-width:641px){.tl2,.es-idle,.es-leg{zoom:%s}}</style>" % (".92" if big else ".9"))

    if want == CHG:
        with st.container(key="es_chg", horizontal=True, gap="small", vertical_alignment="center"):
            all_open = st.toggle("채널 모두 펼치기", key="cb_all")
        _charger_board(center, all_open, today)
    else:
        _device_board(eq, logs, groups, want, center, today)


def render_chargers() -> None:
    """예전 주소 /chargers: 장비 가동 현황의 시험(충방전)으로."""
    from views import common
    st.session_state.es_cat = CHG
    if "status" in common.PAGES:
        st.switch_page(common.PAGES["status"])
    render()
