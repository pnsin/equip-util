"""달력으로 하루 단위 실적을 입력하고, 하루치 입력을 다른 날로 복사하는 화면."""
from __future__ import annotations

import calendar
import datetime as dt
import html
import json

import pandas as pd
import streamlit as st

from core import chargers as chg, db, rules, seed
from core import period as per
from core.calc import expand_daily, expand_daily_raw, kr_holidays
from ui_style import T, page_header
from core import guest
from views.common import new_company_dialog, num_input

WEEKDAYS = ["월", "화", "수", "목", "금", "토", "일"]
DEFAULT_INDUSTRY = ("전기전자", "이차전지_에너지", "이차전지")

# 표 열 이름 → 내부 키
FIELDS = {
    "장비": "equip_label", "업체": "company", "담당자": "created_by", "활용유형": "usage_type", "사용목적": "purpose",
    "사용시간": "hours", "시료수": "samples", "사용료": "fee",
    "지원개요": "overview", "지원내용": "content", "기타": "etc",
}


CELL_LINES = 3  # 달력 칸에 바로 보여 줄 실적 수 (나머지는 "+N")
CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Nunito:wght@700;800&display=swap');
/* 2026-12-01 부드럽게: 다시 그리는 동안 화면이 흐려지지 않게 하고, 오른쪽 위 'Running…' 대신
   기다림이 0.3초를 넘을 때만 맨 위에 얇은 테라코타 줄이 지나감 (연결이 끊긴 알림 등은 그대로 보임) */
[data-stale="true"] {opacity: 1 !important; transition: none !important;}
[data-testid="stStatusWidget"]:has([data-testid="stStatusWidgetRunningIcon"]) {
  position: fixed !important; top: 0 !important; left: 0 !important; right: 0 !important; width: auto !important;
  height: 3px !important; min-height: 0 !important; margin: 0 !important; padding: 0 !important; border: 0 !important;
  background: transparent !important; box-shadow: none !important; overflow: hidden !important; pointer-events: none;
  z-index: 1000005;}
[data-testid="stStatusWidget"]:has([data-testid="stStatusWidgetRunningIcon"]) > * {display: none !important;}
[data-testid="stStatusWidget"]:has([data-testid="stStatusWidgetRunningIcon"])::after {
  content: ""; position: absolute; top: 0; left: -35%; width: 35%; height: 100%; border-radius: 3px; opacity: 0;
  background: linear-gradient(90deg, rgba(217,119,87,0), #D97757 50%, rgba(217,119,87,0));
  animation: eqLoad 1.1s ease-in-out .3s infinite;}
@keyframes eqLoad {0% {left: -35%; opacity: 1;} 100% {left: 100%; opacity: 1;}}
.block-container {padding-top: 2.5rem;}
.st-key-calgrid [data-testid="stHorizontalBlock"] {gap: 0.4rem;}
/* 달 이동 줄 */
.st-key-calnav {margin-bottom: .8rem; align-items: center;}
.st-key-calnav .cal-title {font-family: 'Nunito', 'Pretendard Variable', 'Pretendard', sans-serif; font-size: 1.45rem; font-weight: 800;
  color: var(--ink); min-width: 8.5rem; text-align: center;
  line-height: 2.25rem;}
.st-key-calnav [data-testid="stElementContainer"]:has(.cal-title) {width: auto !important; flex: none;}
.st-key-calnav [data-testid="stMarkdownContainer"] {margin: 0;}
.st-key-calnav div[class*="st-key-cal_prev"] button, .st-key-calnav div[class*="st-key-cal_next"] button {
  width: 2.25rem; height: 2.25rem; min-height: 0; padding: 0; border-radius: 6px;}
.st-key-calnav div[class*="st-key-cal_today"] {margin-left: auto;}
/* 화면 폭을 넓게 쓰고, 넓은 화면에서는 달력 오른쪽에 입력 카드 */
/* 2026-12-11 입력 카드가 늘 열려 있으니 좁은 화면에서도 표를 덮지 않게: 표 옆에 고정 폭, 더 좁으면 표 아래 */
@media (max-width: 1500px) and (min-width: 901px) {
  .st-key-calwrap [data-testid="stColumn"]:not(:has(.st-key-ep_panel)):not(.st-key-calgrid [data-testid="stColumn"]):not(.st-key-ep_panel [data-testid="stColumn"]) {
    flex: 1 1 0 !important; min-width: 0 !important; width: auto !important;}
  .st-key-calwrap [data-testid="stColumn"]:has(.st-key-ep_panel) {width: 340px !important; min-width: 340px !important; flex: none !important;}
}
@media (max-width: 900px) {
  .st-key-calwrap > [data-testid="stHorizontalBlock"] {flex-direction: column !important;}
  .st-key-calwrap [data-testid="stColumn"]:not(:has(.st-key-ep_panel)):not(.st-key-calgrid [data-testid="stColumn"]):not(.st-key-ep_panel [data-testid="stColumn"]) {
    width: 100% !important; flex: 1 1 100% !important; order: 1;}
  .st-key-calwrap [data-testid="stColumn"]:has(.st-key-ep_panel) {width: 100% !important; min-width: 0 !important; flex: 1 1 100% !important; order: 2;}
}
/* 입력 카드는 화면을 내려도 따라옴 (길면 카드 안에서 스크롤) */
.st-key-calwrap > [data-testid="stHorizontalBlock"] {align-items: stretch !important;}
.st-key-calwrap [data-testid="stColumn"]:has(.st-key-ep_panel) > [data-testid="stVerticalBlock"] {height: 100%;}
.st-key-calwrap [data-testid="stColumn"]:has(.st-key-ep_panel) {min-width: 360px;}
.st-key-ep_panel {position: sticky !important; top: 4.2rem; max-height: calc(100vh - 5.2rem); overflow-y: auto !important;
  scrollbar-width: thin; animation: epIn .18s ease-out;}
@keyframes epIn {from {opacity: 0; transform: translateX(10px);} to {opacity: 1; transform: none;}}
.st-key-ep_panel {background: var(--panel); border: none; border-radius: 20px; padding: 16px 16px 14px;
  box-shadow: 0 2px 4px rgba(25,25,24,.04), 0 12px 32px rgba(25,25,24,.08); gap: .45rem;}
.st-key-ep_close {width: auto !important;}
.st-key-ep_close button {height: 38px; width: 38px; padding: 0; border-radius: 12px; border: none; background: #F2EFE9;}
.st-key-ep_form {gap: .45rem !important;}
.st-key-ep_form [data-testid="stWidgetLabel"] {margin-bottom: 0; min-height: 0;}
.st-key-ep_head {align-items: flex-start !important;}
/* 2026-11-20 카드 안을 내려도 날짜·닫기 줄은 위에 붙어 있게 (글자가 카드 끝에서 잘려 보이지 않게) */
[data-testid="stLayoutWrapper"]:has(> .st-key-ep_head), .st-key-ep_panel > [data-testid="stElementContainer"]:has(.st-key-ep_head),
.st-key-ep_head {position: sticky !important; top: -16px; z-index: 30; background: var(--panel);}
.st-key-ep_head {padding: 4px 0 8px !important; box-shadow: 0 -16px 0 var(--panel), 0 6px 10px -8px rgba(25,25,24,.5);}
[class*="st-key-ep_long_"] details , [class*="st-key-ep_day_"] details {border: none !important; background: rgba(242,239,233,.35); border-radius: 12px !important;}
[class*="st-key-ep_long_"] summary , [class*="st-key-ep_day_"] summary {padding: 8px 12px !important; min-height: 0 !important;}
[class*="st-key-ep_long_"] summary p , [class*="st-key-ep_day_"] summary p {font-size: .82rem !important; font-weight: 700; color: #3A3833;}
[class*="st-key-ep_long_"] [data-testid="stExpanderDetails"] , [class*="st-key-ep_day_"] [data-testid="stExpanderDetails"] {padding: 0 8px 8px !important;}
.ep-h {line-height: 1.25;}
.ep-d {font-family: 'Nunito', 'Pretendard Variable', 'Pretendard', sans-serif; font-size: 1.3rem; font-weight: 900; color: var(--ink);}
.ep-d em {font-style: normal; font-size: .95rem; color: #55514A; font-weight: 700; margin-left: 4px;}
.ep-n {display: block; font-size: .85rem; font-weight: 700; color: var(--accent); margin-top: 2px;}
.st-key-ep_new {width: auto !important;}
.st-key-ep_new button {border: none !important; background: var(--accent) !important; color: #fff !important; border-radius: 12px !important;
  font-weight: 700; padding: 0 14px; height: 38px; box-shadow: 0 3px 10px rgba(217,119,87, .3);}
.st-key-ep_new button p {color: #fff !important; font-weight: 700;}
div[class*="st-key-ep_list"] {gap: 6px !important;}
div[class*="st-key-ep_list"] button {justify-content: flex-start; text-align: left; padding: 8px 12px 8px 30px; border-radius: 12px;
  border: none !important; background: rgba(217,119,87,0.16); position: relative; min-height: 0;}
div[class*="st-key-ep_list"] button::before {content: ''; position: absolute; left: 12px; top: 50%; width: 10px; height: 10px; margin-top: -5px;
  border-radius: 50%; background: var(--chip-fg, #F2EFE9);}
div[class*="st-key-ep_list"] button:hover {background: rgba(217,119,87,0.16);}
div[class*="st-key-ep_list"] button div[data-testid="stMarkdownContainer"] {text-align: left; width: 100%;}
div[class*="st-key-ep_list"] button p {margin: 0; font-size: .8rem; line-height: 1.4; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; color: #55514A;}
div[class*="st-key-ep_list"] button p:first-child {font-weight: 700; font-size: .88rem; color: #191918;}
div[class*="st-key-ep_list"] button > div {justify-content: flex-start !important; width: 100%; min-width: 0;}
div[class*="st-key-ep_list"] button[data-testid="stBaseButton-primary"] {background: rgba(217,119,87,0.16) !important; box-shadow: inset 0 0 0 2px var(--accent);}
div[class*="st-key-ep_list"] button[data-testid="stBaseButton-primary"] p {color: #55514A !important;}
div[class*="st-key-ep_list"] button[data-testid="stBaseButton-primary"] p:first-child {color: #191918 !important;}
.st-key-ep_panel [data-testid="stMarkdownContainer"]:has(.ep-t, .ep-h, .ep-empty) {margin-bottom: 0 !important;}
.ep-empty {font-size: .85rem; color: #55514A; background: rgba(217,119,87,0.16); border-radius: 12px; padding: 12px; text-align: center;}
div[class*="st-key-ep_row_test_"] button {--chip-fg: #9A3412;} div[class*="st-key-ep_row_chg_"] button {--chip-fg: #8A2E5A;} div[class*="st-key-ep_row_make_"] button {--chip-fg: #1E4D3B;}
div[class*="st-key-ep_row_anal_"] button {--chip-fg: #4C3575;}
.st-key-ep_form {border-top: 1px solid #DCD8CE; padding-top: 14px; gap: .65rem;}
.ep-t {font-weight: 800; font-size: 1.05rem; color: var(--ink); display: flex; align-items: center; gap: 8px;}
.ep-t span {font-size: .72rem; font-weight: 800; padding: 2px 9px; border-radius: 999px;}
.ep-path {margin: -8px 0 8px; font-size: .74rem; color: var(--muted); line-height: 1.45;}
.ep-path span {display: inline-block; margin-right: 6px; padding: 0 8px; border-radius: 999px; font-weight: 700;
  background: var(--accent-bg); color: var(--accent);}
.st-key-ep_form [data-testid="stWidgetLabel"] p {font-size: .8rem; font-weight: 700; color: #55514A;}
.st-key-ep_form [data-baseweb="select"] > div, .st-key-ep_form [data-baseweb="input"], .st-key-ep_form [data-baseweb="textarea"],
.st-key-ep_form [data-testid="stNumberInputContainer"] {background: #F2EFE9 !important; border: 1.5px solid transparent !important; border-radius: 11px !important;}
.st-key-ep_form [data-baseweb="input"] > div, .st-key-ep_form [data-baseweb="textarea"] > div,
.st-key-ep_form [data-testid="stNumberInputContainer"] input, .st-key-ep_form [data-baseweb="input"] input,
.st-key-ep_form textarea {background: transparent !important;}
.st-key-ep_form [data-baseweb="select"] > div:focus-within, .st-key-ep_form [data-baseweb="input"]:focus-within,
.st-key-ep_form [data-baseweb="textarea"]:focus-within, .st-key-ep_form [data-testid="stNumberInputContainer"]:focus-within {
  border-color: var(--accent) !important; background: var(--panel) !important;}
.st-key-ep_form [data-testid="stNumberInputContainer"] button {background: var(--panel) !important; border-radius: 8px !important; margin: 3px;
  width: 28px; box-shadow: 0 1px 2px rgba(25,25,24,.06);}
.st-key-ep_form [data-testid="stButtonGroup"] button {border-radius: 999px !important; padding: 2px 13px; min-height: 0; height: 32px;
  border: none !important; background: #F2EFE9;}
.st-key-ep_form [data-testid="stButtonGroup"] button p {font-size: .82rem; font-weight: 600; color: #55514A;}
.st-key-ep_form [data-testid="stButtonGroup"] button[aria-checked="true"] {background: var(--accent) !important;}
.st-key-ep_form [data-testid="stButtonGroup"] button[aria-checked="true"] p {color: #fff !important;}
.st-key-ep_newcomp {margin-top: -.45rem;}
.st-key-ep_newcomp button {min-height: 0; padding: 0; color: var(--accent);} .st-key-ep_newcomp button p {font-size: .76rem; font-weight: 700;}
.st-key-ep_btns {margin-top: .5rem;}
.st-key-ep_btns > div {flex: 1 1 0 !important;}
.st-key-ep_top {flex-wrap: wrap; row-gap: 6px;}
.st-key-ep_tp {flex-wrap: wrap; row-gap: 4px;}
.st-key-ep_top .st-key-ep_del button {height: 34px !important; padding: 0 10px !important; background: rgba(200,75,49,0.14) !important; border-radius: 10px !important;}
.st-key-ep_top .st-key-ep_del button p {color: #C84B31 !important; font-weight: 700;}
.st-key-ep_asnew button {height: 46px; border-radius: 13px; font-weight: 800;}
.st-key-ep_save button {height: 46px; border-radius: 13px; font-weight: 800; box-shadow: 0 4px 12px rgba(217,119,87, .3); border: none;}
.st-key-ep_del button {height: 46px; border-radius: 13px; color: #C84B31; background: rgba(200,75,49,0.14) !important; border: none !important; padding: 0 18px; font-weight: 800;}
.st-key-ep_del button p {color: #C84B31 !important; font-weight: 800;}
.st-key-ep_btns > div {flex: 1 1 0 !important; min-width: 0;}
.st-key-ep_save button p {font-weight: 800 !important;}
.st-key-ep_del_yes button, .st-key-ep_del_no button {height: 40px !important; border-radius: 13px; border: none !important;}
.st-key-ep_del_yes button {background: #C84B31 !important;} .st-key-ep_del_yes button p {color: #fff !important; font-weight: 800;}
.st-key-ep_del_no button {background: #F3EFE7 !important;} .st-key-ep_del_no button p {color: #55514A !important; font-weight: 700;}
.ep-delq {text-align: center; font-weight: 700; color: #C84B31; font-size: .9rem; margin: 2px 0 -4px;}
.st-key-ep_del button:hover {background: rgba(200,75,49,0.22) !important; color: #B03E27;}
/* 날짜 칸 */
.st-key-calgrid div[class*="st-key-cell_"] {min-height: 230px; padding: 32px 6px 8px; overflow: visible; gap: 5px; border-radius: 10px;
  position: relative; cursor: pointer;}
/* 날짜 버튼을 칸 전체에 깔아서 칸 어디를 눌러도 되게 함 (실적 줄은 그 위에 올라옴) */
.st-key-calgrid div[class*="st-key-day_"] {position: absolute !important; inset: 0; z-index: 0; width: auto !important;}
.st-key-calgrid div[class*="st-key-day_"] div:has(button),
.st-key-calgrid div[class*="st-key-day_"] span:has(button),
.st-key-calgrid div[class*="st-key-day_"] button {width: 100% !important; height: 100% !important;}
.st-key-calgrid div[class*="st-key-day_"] button {align-items: flex-start !important; padding: 6px 8px !important;
  border-radius: 10px;}
.st-key-calgrid div[class*="st-key-day_"] button:hover {background: rgba(217,119,87, 0.05);}
.st-key-calgrid div[class*="st-key-er_"], .st-key-calgrid div[class*="st-key-more_"] {position: relative; z-index: 1;}
.st-key-calgrid div[class*="st-key-er_"] {gap: 0;}
/* 실적 줄에 마우스를 올리면 오른쪽 위에 ✕ (누르면 삭제 확인) */
.st-key-calgrid div[class*="st-key-x_"] {position: absolute !important; top: 2px; right: 2px; width: auto !important;
  z-index: 2; opacity: 0; transition: opacity .12s;}
.st-key-calgrid div[class*="st-key-er_"]:hover div[class*="st-key-x_"] {opacity: 1;}
.st-key-calgrid div[class*="st-key-x_"] button {min-height: 0; height: 20px; width: 20px; padding: 0; border-radius: 4px;
  background: var(--panel, #fff); border: 1px solid var(--line2, #DCD8CE); color: var(--muted, #55514A);}
.st-key-calgrid div[class*="st-key-x_"] button:hover {background: #C84B31; border-color: #C84B31; color: #fff;}
.st-key-calgrid div[class*="st-key-x_"] button span {font-size: 14px !important;}
/* 드래그 선택 */
.st-key-calgrid {user-select: none; -webkit-user-select: none;}
.st-key-calgrid div[class*="st-key-cell_"][data-drag] {background: rgba(217,119,87, 0.14) !important;
  border-color: var(--accent) !important;}
.st-key-cal_cmd, .st-key-cal_fast {display: none !important;}
.st-key-calgrid div[class*="st-key-cell_"][data-jspick] {background: rgba(217,119,87, 0.12) !important;
  border: 2px solid var(--accent) !important; box-shadow: 0 0 0 3px rgba(217,119,87, .18) !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"])[data-jspick] button {box-shadow: 0 0 0 2px var(--accent) !important; background: rgba(217,119,87,0.16) !important;}
@keyframes calAnts {0% {outline-color: var(--accent);} 50% {outline-color: rgba(217,119,87, .35);} 100% {outline-color: var(--accent);}}
[data-testid="stElementContainer"]:has(iframe[height="0"]) {position: absolute !important; width: 0; height: 0;}
/* 날짜 칸에 마우스를 올리면 뜨는 카드 */
.st-key-calgrid div[class*="st-key-card"] {position: absolute !important; top: auto; bottom: calc(100% + 8px); left: -2px;
  width: 320px !important; min-width: 320px !important; max-width: none !important; z-index: 60; pointer-events: none; display: none !important;
  }  /* 2026-11-10 서서히 나타나면 뒤가 비쳐 겹쳐 보여서 바로 뜨게 (display 로 켜고 끔) */
.st-key-calgrid div[class*="st-key-cardr_"] {left: auto; right: -2px;}
.st-key-calgrid:not([data-dragging]) div[class*="st-key-er_"]:hover div[class*="st-key-card"] {display: block !important;
  }
.st-key-calgrid div[class*="st-key-sec_"]:hover {z-index: 50;}
.st-key-calgrid div[class*="st-key-sec_"] div[class*="st-key-er_"]:hover {z-index: 30;}  /* 카드가 아래 실적 줄 위로 */
/* 위쪽 두 줄은 카드를 아래로 펼침 (위로 펼치면 화면 밖으로 잘림) */
.st-key-calgrid div[class*="st-key-cardv_"], .st-key-calgrid div[class*="st-key-cardrv_"] {top: calc(100% + 8px); bottom: auto;}
div[class*="st-key-cardv_"] .cal-card::after, div[class*="st-key-cardrv_"] .cal-card::after {bottom: auto; top: -7px;}
.st-key-calgrid div[class*="st-key-cell_"]:hover {z-index: 40;}
.cal-card {background: #FFFFFF; border: 1px solid #DCD8CE; border-radius: 14px;
  box-shadow: 0 14px 32px rgba(25,25,24,.12); padding: 13px 15px; color: #191918;}
.cal-card::after {content: ''; position: absolute; bottom: -7px; left: 26px; width: 12px; height: 12px;
  background: #FFFFFF; transform: rotate(45deg); border-radius: 2px;}
div[class*="st-key-cardr_"] .cal-card::after {left: auto; right: 26px;}
.cal-card .cc-h {display: flex; justify-content: space-between; align-items: baseline; margin-bottom: 8px;
  padding-bottom: 8px; border-bottom: 1px solid #E0DCD3;}
.cal-card .cc-d {font-size: 1.05rem; font-weight: 700; color: #191918;}
.cal-card .cc-sum {font-size: .85rem; color: #C26344; font-weight: 700;}
.cal-card .cc-e {padding: 7px 10px; border-left: 3px solid var(--accent, #D97757); margin: 6px 0;
  background: #FAF9F5; border-radius: 0 8px 8px 0;}
.cal-card .cc-n {font-size: .95rem; font-weight: 700; line-height: 1.35; margin-bottom: 4px; word-break: keep-all; color: #191918;}
.cal-card .cc-r {display: grid; grid-template-columns: 3.2em 1fr; gap: 2px 8px; font-size: .88rem; line-height: 1.5;}
.cal-card .cc-r span:nth-child(odd) {color: #55514A;}
.cal-card .cc-r span:nth-child(even) {color: #191918 !important;}
.cal-card .cc-sum {color: #C26344 !important;}
.cal-card .cc-h2 {font-weight: 700;}
.cal-card .cc-tag {display: inline-block; font-size: .72rem; font-weight: 700; padding: 1px 7px; border-radius: 999px;
  margin-right: 6px; vertical-align: 1px;}
/* 칸 안의 구역 (시험 / 제조 / 분석): 비어 있어도 항상 보임 */
.st-key-calgrid div[class*="st-key-sec_"] {position: relative; z-index: 1; pointer-events: none; gap: 4px !important;
  border-radius: 12px; padding: 4px 5px 6px; background: var(--sec-bg); border: none;}
.st-key-calgrid div[class*="st-key-sec_"] div[class*="st-key-er_"],
.st-key-calgrid div[class*="st-key-sec_"] div[class*="st-key-more_"] {pointer-events: auto;}
.st-key-calgrid div[class*="st-key-sec_"] [data-testid="stMarkdownContainer"] {margin-bottom: 0 !important;}
.cal-sec-h {display: flex; align-items: center; gap: 6px; font-size: .72rem; font-weight: 800; line-height: 1.6;
  color: var(--sec-fg); padding: 0 3px;}
.cal-sec-h::before {content: ''; width: 7px; height: 7px; border-radius: 50%; background: var(--sec-fg);}
.cal-sec-h b {margin-left: auto; font-weight: 700;}
/* B 스티커형: 구분 알약 + 색깔 스티커 */
.st-key-calgrid [data-testid="stMarkdownContainer"]:has(.cal-chips) {margin-bottom: 0 !important;}
[data-testid="stElementContainer"]:has(> div .cal-chips) {position: relative; z-index: 1; pointer-events: none;}
.cal-chips {display: flex; gap: 4px; margin: 0 0 4px;}
.cal-chip {flex: 1; text-align: center; font-size: .68rem; font-weight: 800; padding: 2px 0; border-radius: 999px;
  background: #F2EFE9; color: #55514A; white-space: nowrap;}
.cal-chip.on.c-test {background: #FDE8E4; color: #9A3412;} .cal-chip.on.c-make {background: #E6F2EC; color: #1E4D3B;}
.cal-chip.on.c-anal {background: #EFEBF8; color: #4C3575;} .cal-chip.on.c-etc {background: #F2EFE9; color: #55514A;}
.cal-chip.c-etc:not(.on) {display: none;}
/* 빈 구역: 색 없이 얇은 줄과 흐린 글자만 */
.st-key-calgrid div[class*="st-key-sec_"]:not(:has(div[class*="st-key-er_"])):not(:has(div[class*="st-key-cf_"])) {
  background: transparent; border-radius: 0; padding: 1px 5px 3px; border-bottom: 1px solid #DCD8CE;}
.cal-sec-h.none {opacity: .9;}
/* ✕ 누른 뒤 '삭제할까요?' */
.st-key-calgrid div[class*="st-key-cf_"] {pointer-events: auto; position: relative; z-index: 3; gap: 4px !important;
  background: rgba(200,75,49,0.16); border: 1px solid rgba(200,75,49,0.3); border-radius: 8px; padding: 5px 6px;}
.cal-cf-q {font-size: .7rem; line-height: 1.35; color: #9A3412; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
.st-key-calgrid div[class*="st-key-cf_"] button {min-height: 0; height: 24px; padding: 0 4px; border-radius: 6px;}
.st-key-calgrid div[class*="st-key-cf_"] button p {font-size: .72rem !important; font-weight: 700;}
.st-key-calgrid div[class*="st-key-cfy_"] button {background: #C84B31 !important; border-color: #C84B31 !important; color: #fff !important;}
.st-key-calgrid div[class*="st-key-sec_test_"] {--sec-bg: #FDE8E4; --sec-line: #9A341233; --sec-fg: #9A3412; --chip-fg: #9A3412;}
.st-key-calgrid div[class*="st-key-sec_chg_"] {--sec-bg: #F6E3EC; --sec-line: #8A2E5A33; --sec-fg: #8A2E5A; --chip-fg: #8A2E5A;}
.st-key-calgrid div[class*="st-key-sec_make_"] {--sec-bg: #E6F2EC; --sec-line: #1E4D3B33; --sec-fg: #1E4D3B; --chip-fg: #1E4D3B;}
.st-key-calgrid div[class*="st-key-sec_anal_"] {--sec-bg: #EFEBF8; --sec-line: #4C357533; --sec-fg: #4C3575; --chip-fg: #4C3575;}
.st-key-calgrid div[class*="st-key-sec_etc_"] {--sec-bg: #F2EFE9; --sec-line: #3F3D3833; --sec-fg: #55514A; --chip-fg: #55514A;}
/* 구분 필터 */
div[class*="st-key-cal_cats"] {margin: .1rem 0 .4rem;}
div[class*="st-key-cal_cats"] button {border-radius: 999px !important; font-weight: 600;}
/* 마우스를 올리면 뜨는 작은 설명 */
div[data-baseweb="tooltip"] [data-testid="stTooltipContent"] {max-width: 340px; padding: .55rem .75rem;
  font-size: .82rem; line-height: 1.65;}
div[data-baseweb="tooltip"] [data-testid="stTooltipContent"] hr {margin: .45rem 0; opacity: .5;}
div[data-baseweb="tooltip"] [data-testid="stTooltipContent"] p {margin: 0;}
/* 아래쪽에 떠 있는 작은 도구 막대 (선택·복사 상태) */
.st-key-cal_selbar, .st-key-cal_delbar {position: fixed !important; left: 50%; bottom: 26px; transform: translateX(-50%);
  z-index: 1000; width: auto !important; max-width: min(760px, calc(100vw - 32px)); flex-wrap: nowrap !important;
  padding: 6px 8px 6px 18px; border-radius: 999px; background: #FFFFFF; color: #191918; border: 1px solid #DCD8CE;
  box-shadow: 0 12px 30px rgba(25,25,24,.14); animation: calPop .18s ease-out;}
.st-key-cal_delbar {bottom: 84px; background: var(--panel); border: 1px solid rgba(200,75,49,0.3); box-shadow: 0 12px 30px rgba(200,75,49,.15);}
@keyframes calPop {from {opacity: 0; transform: translate(-50%, 8px);} to {opacity: 1; transform: translate(-50%, 0);}}
.st-key-cal_selbar [data-testid="stMarkdownContainer"], .st-key-cal_delbar [data-testid="stMarkdownContainer"] {margin-bottom: 0 !important;}
.st-key-cal_selbar p, .st-key-cal_delbar p {margin: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; font-size: .88rem;}
.st-key-cal_selbar p {color: #191918;} .st-key-cal_selbar p span {color: #C26344 !important;}
.st-key-cal_delbar p {color: #9A3412;}
.st-key-cal_selbar [data-testid="stElementContainer"]:has(button) {width: auto !important;}
.st-key-cal_selbar button {background: #F2EFE9 !important; border: none !important; color: #191918 !important;
  border-radius: 999px !important; min-height: 0; height: 34px; padding: 0 14px;}
.st-key-cal_selbar button:hover {background: #E0DCD3 !important;}
.st-key-cal_selbar button p {font-size: .85rem;}
.st-key-cal_delbar button {border-radius: 999px !important; min-height: 0; height: 34px; padding: 0 16px;}
.st-key-cal_sel_clear button {padding: 0 10px !important;}
.st-key-cal_del_yes button {background: #C84B31 !important; border-color: #C84B31 !important; color: #fff !important;}
.st-key-calgrid div[class*="st-key-cell_"]:hover {border-color: var(--accent);}
.st-key-calgrid div[class*="st-key-cell_"] [data-testid="stVerticalBlock"] {gap: 3px;}
.st-key-calgrid button div[data-testid="stMarkdownContainer"] {width: 100%; min-width: 0; text-align: left;}
.st-key-calgrid button div[data-testid="stMarkdownContainer"] p {
  display: block; text-align: left; margin: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
/* 날짜 머리 (누르면 그날 선택) */
.st-key-calgrid div[class*="st-key-day_"] button,
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button {justify-content: flex-start; text-align: left;}
.st-key-calgrid div[class*="st-key-day_"] button > div,
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button > div {width: 100%; min-width: 0; justify-content: flex-start;}
.st-key-calgrid div[class*="st-key-day_"] button p {font-size: 0.76rem; color: #55514A;}
.st-key-calgrid div[class*="st-key-day_"] button strong {font-family: 'Nunito', 'Pretendard Variable', 'Pretendard', sans-serif;
  font-size: 1.12rem; font-weight: 800; letter-spacing: -.01em; display: inline-flex; align-items: center;
  justify-content: center; min-width: 1.75em; height: 1.75em; border-radius: 999px; margin-right: 2px;}
.st-key-calgrid div[class*="st-key-day_"] button:hover strong {background: rgba(217,119,87, 0.12);}
/* 실적 한 줄 (누르면 이 실적 선택) */
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button {
  justify-content: flex-start; min-height: 0; padding: 4px 8px; border: none; border-radius: 8px;
  background: var(--chip-bg, #F2EFE9); border-left: none; border-radius: 12px !important;
  box-shadow: none; padding: 6px 9px !important;
  transition: transform .1s ease, box-shadow .1s ease;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button:hover {transform: translateY(-1px);
  box-shadow: 0 3px 8px rgba(25,25,24,.12); filter: saturate(1.15);}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p {font-size: 0.72rem; line-height: 1.4; color: #55514A;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p:first-child {font-weight: 700; font-size: .78rem; color: #191918;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p:first-child::before {content: var(--cat-label, ""); display: inline-block;
  font-size: .62rem; font-weight: 800; padding: 0 6px; margin-right: 5px; border-radius: 999px; line-height: 1.6;
  background: var(--chip-fg, #F2EFE9); color: #fff; vertical-align: 1px;}
/* 달력 모양: 둥근 흰 칸, 은은한 그림자, 주말은 옅은 색 */
.st-key-calgrid div[class*="st-key-cell_"] {background: var(--panel); border: 2px solid transparent !important; border-radius: 18px !important;
  box-shadow: 0 1px 2px rgba(25,25,24,.05), 0 4px 14px rgba(25,25,24,.04); transition: box-shadow .15s ease;}
.st-key-calgrid div[class*="st-key-cell_"]:hover {box-shadow: 0 2px 4px rgba(25,25,24,.06), 0 10px 24px rgba(25,25,24,.10);}
.st-key-calgrid .cal-wk {text-align: center; font-size: 1.05rem; font-weight: 800; color: #55514A; padding: 2px 0 4px;}
.st-key-calgrid .cal-wk.sat {color: #3B6EA8;} .st-key-calgrid .cal-wk.sun {color: #C84B31;}
.st-key-calgrid .cal-out {min-height: 230px; border-radius: 18px; border: none; padding: 8px 10px;
  font-family: 'Nunito', sans-serif; font-weight: 800; font-size: 1.05rem; color: #736F66; background: #F7F5F0;}
.st-key-calgrid div[class*="st-key-more_"] p {font-size: 0.7rem; color: #55514A; margin: 0 0 0 4px;}
/* 휴대폰: 7칸을 한 줄에 유지한 작은 달력 (날짜·건수만, 누르면 아래에 그날 실적) */
.cal-mobile-hint {display: none;}
.cal-mini, .cal-agenda {display: none;}
[data-testid="stElementContainer"]:has(> div .cal-mini) {display: none; pointer-events: none;}
@media (max-width: 640px) {
  .st-key-calgrid div[class*="st-key-card"] {display: none !important;}
  .st-key-calgrid [data-testid="stHorizontalBlock"] {flex-wrap: nowrap !important; gap: 3px !important;}
  .st-key-calgrid [data-testid="stColumn"] {min-width: 0 !important; width: auto !important; flex: 1 1 0 !important;}
  .st-key-calgrid div[class*="st-key-cell_"] {min-height: 54px; padding: 3px 2px; border-radius: 8px;}
  .st-key-calgrid div[class*="st-key-er_"], .st-key-calgrid div[class*="st-key-more_"],
  .st-key-calgrid [data-testid="stElementContainer"]:has(.cal-chips) {display: none !important;}
  .st-key-calgrid div[class*="st-key-day_"] button {padding: 4px 1px !important; justify-content: center !important;}
  .st-key-calgrid div[class*="st-key-day_"] button > div {justify-content: center !important;}
  .st-key-calgrid div[class*="st-key-day_"] button p {white-space: normal !important; font-size: .62rem; line-height: 1.25;
    text-align: center !important; overflow: visible;}
  .st-key-calgrid div[class*="st-key-day_"] button strong {display: block; font-size: .9rem;}
  .st-key-calgrid div[class*="st-key-day_"] button span {background: none !important; padding: 0 !important;}
  .st-key-calgrid div[class*="st-key-day_"] button div[data-testid="stMarkdownContainer"] {text-align: center;}
  .st-key-calnav .cal-title {min-width: 0; font-size: 1.05rem;}
  .cal-mobile-hint {display: block; font-size: .8rem; color: var(--muted); margin: .2rem 0 .4rem;}
  /* 칸: 날짜 아래 구분별 "제조 1건 2h" (총 건수·시간 글자는 숨김) */
  .st-key-calgrid div[class*="st-key-cell_"] {position: relative;}
  .st-key-calgrid div[class*="st-key-cell_"] div[class*="st-key-day_"] button p {font-size: 0 !important;}
  .st-key-calgrid div[class*="st-key-cell_"]:has(.cal-mini.l2) {min-height: 64px !important;}
  .st-key-calgrid div[class*="st-key-cell_"]:has(.cal-mini.l3) {min-height: 76px !important;}
  .st-key-calgrid div[class*="st-key-cell_"]:has(.cal-mini.l4) {min-height: 88px !important;}
  .st-key-calgrid div[class*="st-key-cell_"]:has(.cal-mini.l5) {min-height: 100px !important;}
  .st-key-calgrid [data-testid="stElementContainer"]:has(> div .cal-mini) {display: block !important; position: absolute !important;
    left: 0; right: 0; top: 27px; width: auto !important; z-index: 1;}
  /* 구분·건수·시간이 줄마다 같은 자리에 오게 왼쪽 정렬 표 (2026-11-20) */
  .cal-mini {display: grid; grid-template-columns: auto auto auto; justify-content: start; column-gap: 2px;
    padding: 0 3px; line-height: 1.25; font-size: .47rem; font-weight: 600; color: #3A3833; white-space: nowrap;}
  .cal-mini b, .cal-mini span {letter-spacing: -.05em;}
  .cal-mini div {display: contents;}
  .cal-mini b {font-weight: 800; text-align: left;}
  .cal-mini span {text-align: left;}
  .cal-mini span i {font-style: normal; color: #736F66;}
  /* 달력 아래 이달 실적 목록 */
  .cal-agenda {display: block; margin-top: .3rem; border-top: 1px solid var(--line, #DCD8CE); padding-top: .5rem; text-align: left;}
  .cal-agenda .ag-h {display: flex; align-items: baseline; gap: 8px; font-size: .82rem; font-weight: 800; color: #191918; margin-bottom: .35rem;}
  .cal-agenda .ag-h small {margin-left: auto; font-size: .66rem; font-weight: 600; color: #736F66;}
  .cal-agenda .ag-none {font-size: .78rem; color: #55514A; text-align: center;}
  .cal-agenda summary {list-style: none; cursor: pointer; display: flex; align-items: center; gap: 7px;}
  .cal-agenda summary::-webkit-details-marker {display: none;}
  .cal-agenda summary::after {content: '›'; margin-left: 4px; color: #736F66; font-weight: 700; transition: transform .15s;}
  .cal-agenda details[open] > summary::after {transform: rotate(90deg);}
  .cal-agenda summary span {margin-left: auto; flex: none; font-size: .72rem; font-weight: 700; color: #55514A;}
  .cal-agenda .ag-cat {margin-bottom: 6px; border-radius: 10px; background: rgba(242,239,233,.35);}
  .cal-agenda .ag-cat > summary {padding: 8px 10px; font-size: .82rem;}
  .cal-agenda .ag-cat > summary i {width: 8px; height: 8px; border-radius: 50%; background: var(--c); flex: none;}
  .cal-agenda .ag-cat > summary b {color: var(--c);}
  .cal-agenda .ag-eq {border-top: 1px solid rgba(232,230,223,.6); margin: 0 10px;}
  .cal-agenda .ag-eq > summary {padding: 7px 0; font-size: .78rem;}
  .cal-agenda .ag-eq > summary b {min-width: 0; color: #191918; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
  .cal-agenda .ag-r {display: flex; align-items: center; gap: 8px; padding: 3px 0 3px 10px; font-size: .72rem; color: #55514A;}
  .cal-agenda .ag-r:last-child {padding-bottom: 8px;}
  .cal-agenda .ag-d {flex: none; width: 72px; font-weight: 700;}
  .cal-agenda .ag-c {flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
  .cal-agenda .ag-hr {flex: none; font-weight: 700; color: #3A3833;}
}
/* ===== v3: 작은 달력 카드 + 작은 입력 카드 ===== */
.st-key-calcard {background: var(--panel); border-radius: 22px; padding: 16px 16px 14px;
  box-shadow: 0 1px 2px rgba(25,25,24,.04), 0 10px 30px rgba(25,25,24,.06); gap: .5rem;}
.st-key-calnav {margin-bottom: .2rem !important;}
.st-key-calnav .cal-title {font-size: 1.35rem; min-width: 7.5rem;}
.st-key-calnav div[class*="st-key-cal_prev"] button, .st-key-calnav div[class*="st-key-cal_next"] button,
.st-key-cal_today button {border: none !important; background: rgba(217,119,87,0.16) !important; border-radius: 10px !important;
  height: 32px; min-height: 0;}
.st-key-calnav div[class*="st-key-cal_prev"] button, .st-key-calnav div[class*="st-key-cal_next"] button {width: 32px;}
.st-key-cal_today {margin-left: 0 !important;} .st-key-cal_today button p {font-weight: 700; font-size: .82rem;}
.st-key-cal_legend {margin-left: auto;}
/* 2026-12-07 둘째 줄: 왼쪽 장비 · 가운데 달 · 오른쪽 버튼 (양쪽 같은 폭 → 달은 정가운데) */
.st-key-cal_row2 {display: grid !important; grid-template-columns: minmax(0,1fr) auto minmax(0,1fr); align-items: center; column-gap: 1rem;}
.st-key-cal_row2 > div {min-width: 0;}
.st-key-cal_row2 > div:has(.st-key-cal_r2l) {grid-column: 1;}
.st-key-cal_row2 > div:has(.st-key-cal_r2m) {grid-column: 2;}
.st-key-cal_row2 > div:has(.st-key-cal_r2r) {grid-column: 3; justify-self: end;}
@media (max-width: 640px) {.st-key-cal_row2 {grid-template-columns: 1fr; row-gap: .5rem;} .st-key-cal_row2 > div {grid-column: 1 !important; justify-self: stretch !important;}}
div[class*="st-key-cal_cats"] {margin: 0 !important;}
div[class*="st-key-cal_cats"] [data-testid="stButtonGroup"] button {min-height: 0; height: 28px; padding: 0 11px;}
.st-key-calgrid [data-testid="stHorizontalBlock"] {gap: 6px !important;}
.st-key-calgrid > [data-testid="stLayoutWrapper"], .st-key-calgrid {gap: 6px !important;}
.st-key-calgrid .cal-wk {font-size: .82rem !important; font-weight: 800; color: #55514A; padding: 0 0 2px !important;}
.st-key-calgrid .cal-wk.sat {color: #3B6EA8 !important;} .st-key-calgrid .cal-wk.sun {color: #C84B31 !important;}
.st-key-calgrid div[class*="st-key-cell_"] {min-height: 112px !important; padding: 32px 6px 7px !important; gap: 3px !important;
  background: rgba(217,119,87,0.16); border-radius: 14px !important; box-shadow: none !important; border: 1.5px solid transparent !important;}
.st-key-calgrid div[class*="st-key-cell_"]:hover {box-shadow: 0 4px 14px rgba(25,25,24,.08) !important; background: var(--panel);}
.st-key-calgrid .cal-out {min-height: 112px !important; background: transparent !important; border: none !important;
  font-size: .9rem !important; padding: 8px 10px !important; color: #55514A !important;}
.st-key-calgrid div[class*="st-key-day_"] button {padding: 5px 6px !important; border-radius: 14px !important;}
.st-key-calgrid div[class*="st-key-day_"] button strong {font-size: .9rem !important; min-width: 24px !important; height: 24px !important;}
.st-key-calgrid div[class*="st-key-day_"] button:hover strong {background: rgba(217,119,87, .10);}
[data-testid="stElementContainer"]:has(> div .cal-dh) {position: absolute !important; top: 9px; left: 36px; right: 8px;
  width: auto !important; z-index: 1; pointer-events: none;}
.st-key-calgrid [data-testid="stMarkdownContainer"]:has(.cal-dh) {margin: 0 !important;}
.cal-dh {display: flex; align-items: center; gap: 4px; height: 18px;}
.cal-dots {display: flex; gap: 2px;} .cal-dots i {width: 6px; height: 6px; border-radius: 50%; display: block;}
.cal-tot {margin-left: auto; font-size: .7rem; font-weight: 700; color: #55514A;}
.c-test {background: #9A3412;} .c-make {background: #1E4D3B;} .c-anal {background: #4C3575;}
.c-edu {background: #92400E;} .c-sup {background: #2C5470;} .c-etc {background: #F2EFE9;}
/* 스티커 한 줄: 장비 이름 ··· 시간 */
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button {background: var(--chip-bg, #F2EFE9) !important; border-radius: 8px !important;
  padding: 3px 7px 3px 12px !important; min-height: 0 !important; box-shadow: none !important; position: relative;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button::before {content: ''; position: absolute; left: 5px; top: 5px; bottom: 5px;
  width: 3px; border-radius: 3px; background: var(--chip-fg, #F2EFE9);}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button div[data-testid="stMarkdownContainer"] {display: flex; align-items: center; gap: 4px;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p {font-size: .72rem !important; line-height: 1.5 !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p:first-child {flex: 1; min-width: 0; font-weight: 700; color: #191918 !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p:first-child::before {content: none !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p:last-child {flex: none; font-weight: 800; color: var(--chip-fg) !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button:hover {transform: none; filter: brightness(.97);}
.st-key-calgrid div[class*="st-key-x_"] {top: -4px !important; right: -4px !important;}
.st-key-calgrid div[class*="st-key-x_"] button {height: 18px !important; width: 18px !important; border-radius: 50% !important;}
.st-key-calgrid div[class*="st-key-more_"] p {font-size: .68rem !important; font-weight: 700; color: #55514A; margin-left: 6px;}
.st-key-calgrid div[class*="st-key-cf_"] {padding: 4px 5px !important; gap: 3px !important;}
/* 입력 카드 */
.st-key-calwrap [data-testid="stHorizontalBlock"] {align-items: stretch !important;}
.st-key-calwrap [data-testid="stColumn"]:has(.st-key-ep_panel) > [data-testid="stVerticalBlock"] {height: 100%;}
.st-key-ep_panel {position: sticky !important; top: 4rem; max-height: calc(100vh - 5rem); overflow-y: auto !important;
  padding: 16px !important; border-radius: 22px !important; gap: .5rem !important;
  box-shadow: 0 1px 2px rgba(25,25,24,.04), 0 10px 30px rgba(25,25,24,.06) !important;}
@media (max-width: 900px) {
  .st-key-calwrap [data-testid="stColumn"]:has(.st-key-ep_panel) > [data-testid="stVerticalBlock"] {height: auto;}
  .st-key-ep_panel {position: relative !important; top: 0; max-height: none;}
}
.ep-d {font-size: 1.2rem !important;} .ep-d em {font-size: .85rem !important;}
.ep-n {font-size: .75rem !important;}
.st-key-ep_new button {height: 32px !important; padding: 0 11px !important; font-size: .8rem; border-radius: 10px !important;}
.st-key-ep_close button {height: 32px !important; width: 32px !important; border-radius: 10px !important;}
div[class*="st-key-ep_list"] {gap: 4px !important;}
div[class*="st-key-ep_list"] button {padding: 6px 10px 6px 24px !important; border-radius: 10px !important;}
div[class*="st-key-ep_list"] button::before {left: 10px !important; width: 8px !important; height: 8px !important; margin-top: -4px !important;}
div[class*="st-key-ep_list"] button div[data-testid="stMarkdownContainer"] {display: flex; align-items: center; gap: 6px;}
div[class*="st-key-ep_list"] button p {font-size: .76rem !important;}
div[class*="st-key-ep_list"] button p:first-child {flex: 1; min-width: 0; font-size: .8rem !important;}
div[class*="st-key-ep_list"] button p:last-child {flex: none;}
.ep-empty {padding: 9px !important; font-size: .8rem !important;}
.st-key-ep_form {border-top: 1px dashed #DCD8CE !important; padding-top: 10px !important; gap: .5rem !important;}
.ep-t {font-size: .92rem !important;}
.st-key-ep_form [data-testid="stWidgetLabel"] p, .num-l {font-size: .72rem !important; font-weight: 700; color: #55514A !important;}
.num-l {margin-bottom: 4px;}
.st-key-ep_form [data-baseweb="select"] > div, .st-key-ep_form [data-baseweb="input"] {min-height: 36px;}
.st-key-ep_form [data-baseweb="select"] div, .st-key-ep_form input, .st-key-ep_form textarea {font-size: .82rem !important;}
.st-key-ep_form [data-testid="stButtonGroup"] button {height: 28px !important; padding: 0 10px !important;}
.st-key-ep_form [data-testid="stButtonGroup"] button p {font-size: .76rem !important; font-weight: 700 !important;}
div[class*="st-key-ep_purp_"] [data-testid="stButtonGroup"] button, div[class*="st-key-ep_type_"] [data-testid="stButtonGroup"] button {background: transparent !important;}
div[class*="st-key-ep_purp_"] [data-testid="stButtonGroup"] button[aria-checked="true"], div[class*="st-key-ep_type_"] [data-testid="stButtonGroup"] button[aria-checked="true"] {background: #D97757 !important; border-color: #D97757 !important;}
div[class*="st-key-ep_purp_"] [data-testid="stButtonGroup"] button[aria-checked="true"] p, div[class*="st-key-ep_type_"] [data-testid="stButtonGroup"] button[aria-checked="true"] p {color: #fff !important;}
/* 숫자 칸 (−/＋) */
div[class*="st-key-num_"] {gap: 0 !important;}
div[class*="st-key-num_"] [data-testid="stMarkdownContainer"] {margin-bottom: 0 !important;}
div[class*="st-key-numr_"] {background: rgba(217,119,87,0.16); border-radius: 10px; padding: 3px; flex-wrap: nowrap !important; min-height: 36px;}
div[class*="st-key-numr_"] [data-testid="stElementContainer"]:has(button) {width: auto !important; flex: none;}
div[class*="st-key-numr_"] button {min-height: 0 !important; height: 28px; width: 28px; padding: 0 !important; border: none !important;
  background: var(--panel) !important; border-radius: 8px !important; box-shadow: 0 1px 2px rgba(25,25,24,.06);}
div[class*="st-key-numr_"] button p {font-size: .9rem !important; color: #55514A; font-weight: 700;}
div[class*="st-key-numr_"] [data-baseweb="input"] {background: transparent !important; border: none !important; min-height: 28px !important;}
div[class*="st-key-numr_"] input {text-align: center; font-weight: 700; padding: 0 2px !important;}
.st-key-ep_form [data-testid="stExpander"] details {border: none !important; background: transparent;}
.st-key-ep_form [data-testid="stExpander"] summary {padding: 0 !important; font-size: .78rem; color: var(--accent); font-weight: 700;}
.st-key-ep_save button, .st-key-ep_del button, .st-key-ep_asnew button {height: 40px !important;}
/* ===== v4: 구역형 달력 (시험/제조/분석 줄) + 시안 색 ===== */
.st-key-calgrid div[class*="st-key-cell_"] {min-height: 168px !important; padding: 34px 6px 8px !important; gap: 4px !important;}
.st-key-calgrid .cal-out {min-height: 168px !important;}
.st-key-calgrid div[class*="st-key-day_"] button p {font-size: .72rem; color: #55514A; font-weight: 700;}
.st-key-calgrid div[class*="st-key-sec_"] {background: transparent !important; padding: 0 !important; gap: 3px !important;
  border: none !important; border-radius: 0 !important;}
.st-key-calgrid div[class*="st-key-sec_"]:not(:has(div[class*="st-key-er_"])):not(:has(div[class*="st-key-cf_"])) {
  border: 1px dashed color-mix(in srgb, var(--sec-fg) 55%, transparent) !important; border-radius: 999px !important;
  padding: 0 4px !important;}
.cal-sec-h {font-size: .74rem !important; line-height: 1.55 !important; padding: 0 4px !important;}
.cal-sec-h.none {opacity: .95 !important; font-size: .74rem !important;}
.st-key-calgrid div[class*="st-key-sec_edu_"] {--sec-bg: #FEF3C7; --sec-fg: #92400E; --chip-fg: #92400E;}
.st-key-calgrid div[class*="st-key-sec_sup_"] {--sec-bg: #E3EEF5; --sec-fg: #2C5470; --chip-fg: #2C5470;}
/* 줄 이름(시험·제조·분석)을 누르면 그 구분 장비로 새 실적 — 이름 위에 투명 버튼 */
/* 2026-11-10 구역 빈 곳 어디를 눌러도 그 구분으로 (실적 줄은 그 위에 있어 따로 눌림) */
.st-key-calgrid div[class*="st-key-lane_"] {position: absolute !important; top: 0; left: 0; right: 0; bottom: 0; height: auto; width: auto !important;
  z-index: 2; pointer-events: auto; margin: 0 !important;}
.st-key-calgrid div[class*="st-key-lane_"] div, .st-key-calgrid div[class*="st-key-lane_"] span.stTooltipIcon, .st-key-calgrid div[class*="st-key-lane_"] span.stTooltipHoverTarget, .st-key-calgrid div[class*="st-key-lane_"] button {height: 100% !important; width: 100% !important;}
.st-key-calgrid div[class*="st-key-sec_"] div[class*="st-key-er_"],
.st-key-calgrid div[class*="st-key-sec_"] div[class*="st-key-more_"] {position: relative; z-index: 3;}
.st-key-calgrid div[class*="st-key-lane_"] button {width: 100%; height: 100%; min-height: 0 !important; padding: 0 !important;
  opacity: 0; cursor: pointer;}
.st-key-calgrid div[class*="st-key-sec_"]:has(div[class*="st-key-lane_"]:hover) .cal-sec-h {
  background: var(--sec-bg); border-radius: 999px; opacity: 1 !important;}
.st-key-calgrid div[class*="st-key-sec_"]:has(div[class*="st-key-lane_"]:hover) .cal-sec-h b::after {content: ' +'; font-weight: 800;}
/* 입력 카드: 장비 구분 고르기 (작은 알약) */
.st-key-ep_grp {margin-bottom: -6px;}
.st-key-ep_grp [data-testid="stButtonGroup"] button {min-height: 28px !important; padding: 0 12px !important; border-radius: 999px !important;
  font-size: .78rem !important;}
.st-key-ep_grp [data-testid="stButtonGroup"] {flex-wrap: wrap; row-gap: 4px;}
/* 입력 카드: 하루 / 기간 스위치 */
div[class*="st-key-ep_mode_"] [data-testid="stButtonGroup"] {background: #F2EFE9; border-radius: 999px; padding: 3px; width: fit-content;}
div[class*="st-key-ep_mode_"] [data-testid="stButtonGroup"] button {border: none !important; border-radius: 999px !important;
  min-height: 30px !important; padding: 0 20px !important; background: transparent !important; color: var(--muted) !important;}
div[class*="st-key-ep_mode_"] [data-testid="stButtonGroup"] button[aria-checked="true"] {background: var(--panel) !important;
  color: var(--accent) !important; box-shadow: 0 1px 4px rgba(25,25,24,.15);}
div[class*="st-key-ep_mode_"] [data-testid="stButtonGroup"] button p {font-weight: 700; font-size: .84rem; color: var(--muted) !important;}
div[class*="st-key-ep_mode_"] [data-testid="stButtonGroup"] button[aria-checked="true"] p {color: var(--accent) !important;}
/* 기간: 빠른 종료일 · 합계 상자 */
.st-key-ep_quick {gap: 4px !important; margin-top: -6px; flex-wrap: wrap;}
.st-key-ep_quick button {min-height: 24px !important; padding: 0 10px !important; border-radius: 999px !important;
  background: #F2EFE9 !important; font-size: .74rem !important;}
.st-key-ep_quick button p {font-size: .74rem !important; font-weight: 700; color: var(--muted) !important;}
.st-key-ep_quick button:hover {background: rgba(217,119,87,0.16) !important;}
.st-key-ep_quick button:hover p {color: var(--accent) !important;}
.ep-sum {background: linear-gradient(135deg, rgba(217,119,87,0.16), rgba(212,163,89,0.16)); border-radius: 14px; padding: 9px 13px; margin: 2px 0 4px;}
.ep-sum b {display: block; color: var(--accent); font-size: .98rem;}
.ep-sum span {font-size: .74rem; color: var(--muted);}
/* 충방전기 챔버 고르기 */
.ep-chlab {font-size: .875rem; color: var(--ink); margin: 8px 0 2px; line-height: 1.4;}
div[class*="st-key-ep_cbox_"] {margin-top: 4px;}
div[class*="st-key-ep_cbox_"] .ep-chlab {margin: 0; font-size: .8rem; color: var(--muted);}
div[class*="st-key-ep_cbox_"] button {min-height: 0 !important; padding: 0 4px !important;}
div[class*="st-key-ep_cbox_"] button p {font-size: .76rem !important;}
div[class*="st-key-ep_cn_"] [data-testid="stButtonGroup"] {gap: 4px;}
div[class*="st-key-ep_cn_"] [data-testid="stButtonGroup"] button {min-width: 34px; min-height: 26px !important;
  padding: 0 6px !important; border-radius: 8px !important; justify-content: center;}
div[class*="st-key-ep_cn_"] [data-testid="stButtonGroup"] button p {font-size: .74rem !important;}
div[class*="st-key-ep_cn_"] button[aria-pressed="true"] {background: #D97757 !important; border-color: #D97757 !important;}
div[class*="st-key-ep_cn_"] button[aria-pressed="true"] p {color: #fff !important; font-weight: 700;}
div[class*="st-key-ep_ch_"] [data-testid="stButtonGroup"] {flex-wrap: wrap; gap: 5px;}
div[class*="st-key-ep_ch_"] [data-testid="stButtonGroup"] button {border-radius: 10px !important; min-height: 30px !important;
  padding: 0 10px !important;}
div[class*="st-key-ep_ch_"] [data-testid="stButtonGroup"] button p {font-size: .76rem; font-weight: 700;}
div[class*="st-key-ep_ch_"] [data-testid="stButtonGroup"] button[aria-pressed="true"] {background: var(--accent) !important;
  border-color: var(--accent) !important;}
div[class*="st-key-ep_ch_"] [data-testid="stButtonGroup"] button[aria-pressed="true"] p {color: #fff !important;}
/* 스티커: 연한 구분 색 + 왼쪽 진한 막대, 1줄 장비·시간 / 2줄 업체 */
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button {padding: 5px 8px 5px 13px !important; border-radius: 9px !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button::before {top: 6px !important; bottom: 6px !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button div[data-testid="stMarkdownContainer"] {display: grid !important;
  grid-template-columns: minmax(0, 1fr) auto; column-gap: 6px; row-gap: 1px; width: 100%;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p {white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin: 0 !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p:nth-child(1) {font-size: .76rem !important; font-weight: 800; color: #191918 !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p:nth-child(2) {font-size: .74rem !important; font-weight: 800; color: var(--chip-fg) !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p:nth-child(3) {grid-column: 1 / -1; font-size: .68rem !important;
  font-weight: 500 !important; color: #55514A !important;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button > div > span {flex: 1 1 auto; min-width: 0; width: 100%;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button > div, .st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button div[data-testid="stMarkdownContainer"] {
  width: 100% !important; min-width: 0;}
.st-key-calgrid :is(div[class*="st-key-ent_"], div[class*="st-key-chg_"]) button p:nth-child(2) {text-align: right;}
.st-key-calgrid div[class*="st-key-more_"] p {margin-left: 4px !important;}
.st-key-calgrid .cal-wk {padding-bottom: 8px !important;}
.st-key-calwrap [data-testid="stHorizontalBlock"]:has(.st-key-ep_panel) {flex-wrap: nowrap !important;}
.st-key-calwrap [data-testid="stColumn"]:not(:has(.st-key-ep_panel)) {min-width: 0 !important;}
.st-key-calgrid [data-testid="stColumn"], .st-key-calgrid div[class*="st-key-cell_"] {min-width: 0 !important;}
div[class*="st-key-ep_list"]:not(:has(button)) {display: none !important;}
/* 구역을 칸 안에 고르게: 시험/제조/분석이 처음부터 같은 높이로 나뉨 */
.st-key-calgrid div[class*="st-key-cell_"] {min-height: 240px !important;}
.st-key-calgrid div[class*="st-key-cell_"] > [data-testid="stLayoutWrapper"]:has(> div[class*="st-key-sec_"]),
.st-key-calgrid div[class*="st-key-cell_"] > div[class*="st-key-sec_"] {flex: 1 1 0 !important; display: flex; flex-direction: column;}
.st-key-calgrid div[class*="st-key-sec_"] {flex: 1 1 auto !important; min-height: 44px;}
.st-key-calgrid div[class*="st-key-sec_"]:not(:has(div[class*="st-key-er_"])):not(:has(div[class*="st-key-cf_"])) {
  border-radius: 10px !important; padding: 2px 4px !important;}
.st-key-calgrid .cal-out {min-height: 240px !important;}
.st-key-calgrid div[class*="st-key-cell_"][data-unsel] {background: rgba(217,119,87,0.16) !important; border-color: transparent !important; box-shadow: none !important;}
.st-key-calgrid div[class*="st-key-ent_"][data-jsmulti="1"] button {box-shadow: 0 0 0 2px var(--accent) !important; background: rgba(217,119,87,0.16) !important;}
.st-key-calgrid div[class*="st-key-ent_"][data-jsmulti="0"] button {box-shadow: none !important; background: var(--chip-bg, #F2EFE9) !important;}
.st-key-calgrid[data-dragging] div[class*="st-key-card"] {display: none !important;}
/* 2026-11-17 숨은 카드 칸을 없앤 대신 그 칸이 만들던 줄 간격(3px)을 그대로 둠 */
.st-key-calgrid div[class*="st-key-er_"] {padding-bottom: 3px;}
[data-testid="stElementContainer"]:has(> div .cal-state), [data-testid="stMarkdown"]:has(.cal-state) {display: none !important;}
/* 2026-11-20 휴대폰: 구역·스티커는 숨기고 날짜 + 색 점 + 시간만 (누르면 입력 카드) */
@media (max-width: 640px) {
  .st-key-calcard {padding: 10px 8px 10px !important; border-radius: 16px !important;}
  .st-key-calgrid [data-testid="stHorizontalBlock"] {gap: 3px !important;}
  .st-key-calgrid div[class*="st-key-cell_"], .st-key-calgrid .cal-out {min-height: 58px !important; padding: 2px 1px 3px !important;
    border-radius: 9px !important; gap: 0 !important;}
  .st-key-calgrid .cal-out {font-size: .8rem !important; padding: 6px 0 0 !important; text-align: center;}
  .st-key-calgrid div[class*="st-key-sec_"], .st-key-calgrid div[class*="st-key-cell_"] > [data-testid="stLayoutWrapper"]:has(> div[class*="st-key-sec_"]),
  .st-key-calgrid div[class*="st-key-lane_"], .st-key-calgrid div[class*="st-key-x_"] {display: none !important;}
  .st-key-calgrid div[class*="st-key-day_"] button {padding: 3px 0 0 !important; min-height: 0 !important; border-radius: 8px !important;}
  .st-key-calgrid div[class*="st-key-day_"] button p {font-size: .55rem !important; line-height: 1.2 !important;}
  .st-key-calgrid div[class*="st-key-day_"] button strong {font-size: .82rem !important; min-width: 0 !important; height: 20px !important;}
  .st-key-calgrid [data-testid="stElementContainer"]:has(> div .cal-dh) {position: static !important; width: 100% !important;}
  .st-key-calgrid .cal-dh {justify-content: center; height: 12px; gap: 0;}
  .st-key-calgrid .cal-dots i {width: 5px; height: 5px;}
  .st-key-calgrid .cal-tot {display: none;}
  .st-key-calgrid .cal-wk {font-size: .7rem !important; padding-bottom: 2px !important;}
  .st-key-calnav .cal-title {font-size: 1.05rem !important; min-width: 0 !important;}
  /* 휴대폰: 입력 카드는 화면을 덮지 않고 표 아래에 놓임 (2026-12-11 늘 열려 있으니 표가 먼저) */
  .st-key-calwrap [data-testid="stHorizontalBlock"]:has(.st-key-ep_panel) {flex-wrap: wrap !important; gap: 12px !important;}
  .st-key-calwrap [data-testid="stColumn"]:has(.st-key-ep_panel) {position: static !important; order: 2;
    width: 100% !important; flex: 1 1 100% !important; min-width: 0 !important; z-index: auto;}
  .st-key-ep_panel {position: relative !important; top: 0 !important; max-height: none !important; overflow: visible !important;
    box-shadow: none !important; scroll-margin-top: 3.6rem;}
  .st-key-ep_head {position: static !important;}
  /* 입력 카드 목록: 장비 이름 한 줄 + 기간·업체 한 줄 (잘리지 않게) */
  div[class*="st-key-ep_list"] button div[data-testid="stMarkdownContainer"] {display: block !important;}
  div[class*="st-key-ep_list"] button p {white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
  div[class*="st-key-ep_list"] button p:last-child {font-size: .7rem !important; margin-top: 1px !important;}
}
</style>"""


def _cut(text: str, n: int) -> str:
    """n글자보다 길면 잘라서 … 를 붙임."""
    text = str(text).strip()
    return text if len(text) <= n else text[:n].rstrip() + "…"


def _md(text: str) -> str:
    """버튼 글자·툴팁이 마크다운으로 해석되지 않게."""
    for ch in "\\*_[]()#`~<>|":
        text = text.replace(ch, "\\" + ch)
    return text


def _hours(h: float) -> str:
    return f"{h:,.1f}".rstrip("0").rstrip(".") + "h"


def _shift_month(d: dt.date, n: int) -> dt.date:
    y, m = divmod(d.month - 1 + n, 12)
    return dt.date(d.year + y, m + 1, 1)


def _pick_day(day: dt.date) -> None:
    st.session_state.cal_day = day
    st.session_state.cal_month = day.replace(day=1)


def _day_rows(logs: pd.DataFrame, day: dt.date) -> pd.DataFrame:
    """그날 하루짜리 실적 (사용시작일 = 사용종료일 = day)."""
    if logs.empty:
        return logs
    ts = pd.Timestamp(day)
    return logs[(logs["start_date"] == ts) & (logs["end_date"] == ts)]


def _paste_plan(src: list[dict], targets: list[dt.date], logs: pd.DataFrame) -> tuple[list[dict], int]:
    """src 실적을 targets 날짜에 붙여 넣을 목록. 그날 같은 장비·업체가 이미 있으면 건너뜀."""
    plan, skipped = [], 0
    for d in targets:
        there = _day_rows(logs, d)
        have = set(zip(there["equip_id"].astype(int), there["company"]))
        for r in src:
            if (int(r["equip_id"]), r["company"]) in have:
                skipped += 1
                continue
            rec = {k: r.get(k) for k in db.LOG_FIELDS}
            rec.update(start_date=d, end_date=d)
            plan.append(rec)
    return plan, skipped


def _record(row: dict, base: dict, comp_by_name: dict, eq_id: dict, cfg: dict) -> dict:
    """표 한 행 + (수정이면) 원래 실적 → 저장할 실적."""
    company = db.to_str(row.get("업체"))
    master = comp_by_name.get(company)
    rec = dict(base)
    rec.update(
        equip_id=eq_id.get(row.get("장비")),
        company=company,
        usage_type=db.to_str(row.get("활용유형")),
        purpose=db.to_str(row.get("사용목적")),
        hours=db.to_num(row.get("사용시간"), 0),
        samples=db.to_num(row.get("시료수"), 0),
        fee=db.to_num(row.get("사용료"), 0),
        etc=db.to_str(row.get("기타")),
        created_by=db.to_str(row.get("담당자")),
    )
    if master is not None:  # 사업자번호·업종은 항상 업체 목록 기준
        rec["brn"] = master["brn"]
        for k in ("industry", "item", "sub_item"):
            if master[k]:
                rec[k] = master[k]
    elif not company:
        rec["brn"] = ""
    for k, v in zip(("industry", "item", "sub_item"), DEFAULT_INDUSTRY):
        rec.setdefault(k, v)
        if not rec[k]:
            rec[k] = v
    old_ov, method, _ = seed.parse_detail(base.get("detail", ""))
    overview = db.to_str(row.get("지원개요"))
    rec["detail"] = seed.compose_detail(overview, method or "-", db.to_str(row.get("지원내용")))
    if not db.to_str(base.get("purpose_detail")) or db.to_str(base.get("purpose_detail")) == old_ov:
        rec["purpose_detail"] = overview
    rec.setdefault("dept", cfg.get("dept_default", ""))
    rec.setdefault("disclose", "N")
    rec.setdefault("include_holidays", "Y")
    return rec


def _cell_entries(in_month: pd.DataFrame, logs: pd.DataFrame, eq: pd.DataFrame) -> dict[dt.date, list[dict]]:
    """날짜별로 달력 칸에 보여 줄 실적 (장비, 업체, 그날 몫의 시간, 담당자, 기간 여부)."""
    if in_month.empty:
        return {}
    name_of = dict(zip(eq["id"].astype(int), eq["name"]))
    cat_of = dict(zip(eq["id"].astype(int), (_cat_of(u) for u in eq.get("use", pd.Series([""] * len(eq))))))
    # 그달에 보이는 실적만 dict 로 (행마다 .loc 로 꺼내면 실적이 많을 때 느림)
    ids = set(in_month["log_id"])
    sub = logs[logs["id"].isin(ids)].drop_duplicates("id")
    info = dict(zip(sub["id"], sub.drop(columns=["id"]).to_dict("records")))
    span: dict[str, tuple] = {}  # 묶음ID → 전체 기간 (달마다 나눠 저장한 기간 실적)
    if "series" in logs:
        sl = logs[logs["series"].map(db.to_str) != ""]
        span = {k: (g["start_date"].min(), g["end_date"].max()) for k, g in sl.groupby("series")}
    chans = db.load_channels()
    ch_name = dict(zip(chans["id"].astype(int), chans["chamber"])) if not chans.empty else {}
    ch_all = ({int(i): chg.chamber_chs(c, n) for i, c, n in zip(chans["id"], chans["channels"], chans["ch_count"])}
              if not chans.empty else {})

    def _used_ch(lg) -> tuple[int, str]:
        """충방전기 실적이 쓰는 채널: (채널 수, '챔버 1~16, …')."""
        tot, parts = 0, []
        for cid in db.chamber_ids(lg.get("chambers")):
            u = chg.used_of(chg.part_of(lg.get("ch_part"), cid), ch_all.get(cid, []))
            tot += len(u)
            parts.append(f"{ch_name.get(cid, '')} {chg.fmt(u).replace('-', '~')}".strip())
        return tot, ", ".join(parts)
    chg_ids = db.charger_family(eq, chans)  # 상위 장비에 넣은 충방전기 실적도 충방전 구역으로
    root_of = dict(zip(eq["id"].astype(int), eq["root_id"])) if "root_id" in eq else {}
    out: dict[dt.date, list[dict]] = {}
    for r in in_month.itertuples(index=False):
        lg = info.get(r.log_id)
        if lg is None:
            continue
        a, b = span.get(db.to_str(lg.get("series")), (lg["start_date"], lg["end_date"]))
        multi = a != b
        rec = dict(lg) | {"id": int(r.log_id)}
        if multi:  # 기간 실적은 그날 몫만 하루짜리로 복사
            rec.update(hours=round(float(r.hours), 1), fee=round(float(r.fee)))
        out.setdefault(r.day.date(), []).append({
            "id": int(r.log_id), "rec": rec,
            "equip": name_of.get(int(r.equip_id), "?") + "".join(
                f" · {ch_name[i]}" for i in db.chamber_ids(lg.get("chambers"))[:2] if i in ch_name)
                + (" …" if len(db.chamber_ids(lg.get("chambers"))) > 2 else ""),
            "company": db.to_str(lg["company"]) or "내부",
            "cat": _log_cat(lg["purpose"], int(r.equip_id) in chg_ids),
            "hours": float(r.hours), "staff": db.to_str(lg["created_by"]),
            "period": f"{a:%m/%d}~{b:%m/%d}" if multi else "",
            "charger": int(r.equip_id) in chg_ids, "equip_id": int(r.equip_id),
            **(dict(zip(("ch_n", "ch_txt"), _used_ch(lg))) if int(r.equip_id) in chg_ids else {}),
            "root": int(root_of.get(int(r.equip_id), r.equip_id) or r.equip_id),
            "n_ch": max(len(db.chamber_ids(lg.get("chambers"))), 1),
        })
    for v in out.values():
        v.sort(key=lambda e: (CAT_ORDER.index(e["cat"]), e["period"] != "", -e["hours"]))
    return out


def _day_head(d: dt.date, entries: list[dict], holiday: bool, today: bool) -> tuple[str, str | None]:
    """날짜 머리 글자와, 마우스를 올렸을 때 보일 그날 실적 전체."""
    num = f"**{d.day}**"
    if holiday or d.weekday() == 6:
        num = f":red[**{d.day}**]"
    elif d.weekday() == 5:
        num = f":blue[**{d.day}**]"  # 오늘은 CSS로 동그라미 표시
    total = sum(e["hours"] for e in entries)
    head = num + (f"\u2002{len(entries)}건 · {_hours(total)}" if entries else "")
    if not entries:
        return head, None
    tip = [f"**{d:%m/%d} ({WEEKDAYS[d.weekday()]})**\u2003:gray[{len(entries)}건 · {_hours(total)}]"]
    tip += [_entry_card(e) for e in entries]
    return head, "\n\n---\n\n".join(tip)


# 장비용도(장비 정보) → 달력 구분. 색은 구분마다 고정 (배경, 진한 색)
CHARGER_GROUP = "시험(충방전기)"
# 2026-11-23 지시서: 밝은 바탕에서 글자가 선명하게 '부드러운 파스텔 배경 + 짙은 글자'
CATS = {"시험": ("#FDE8E4", "#9A3412"), CHARGER_GROUP: ("#F6E3EC", "#8A2E5A"), "제조": ("#E6F2EC", "#1E4D3B"), "분석": ("#EFEBF8", "#4C3575"),
        "교육": ("#FEF3C7", "#92400E"), "지원": ("#E3EEF5", "#2C5470"), "기타": ("#EAE8E3", "#3F3D38")}
CAT_ORDER = list(CATS)
FIXED_CATS = ["시험", CHARGER_GROUP, "제조", "분석", "교육", "지원"]
LANE_CATS = ["시험", CHARGER_GROUP, "제조", "분석"]  # 칸마다 비어 있어도 보이는 구역 (2026-11-10 시험을 환경·충방전으로 나눔)
SHOW_CALENDAR = False  # 장비 사용 등록의 '달력' 보기 (2026-11-23 사용자 요청으로 숨김)
GROUP_LABEL = {"시험": "시험(환경)", CHARGER_GROUP: "시험(충방전)"}
MINI_LABEL = {"시험": "환경", CHARGER_GROUP: "충방"}  # 휴대폰 달력 칸의 짧은 이름  # 입력 카드 구분 버튼에 보이는 이름
CARD_GROUPS = ["시험", CHARGER_GROUP, "제조", "분석"]  # 입력 카드 장비 구분 (시험 = 충방전기 뺀 시험 장비)
CAT_KEY = {"시험": "test", CHARGER_GROUP: "chg", "제조": "make", "분석": "anal", "교육": "edu", "지원": "sup", "기타": "etc"}
PURPOSE_CAT = {"시험": "시험", "생산": "제조", "분석": "분석", "계측": "분석", "교육": "교육", "기타": "지원"}
LANE_PURPOSE = {"시험": "시험", "제조": "생산", "분석": "분석", "교육": "교육", "지원": "기타",
                CHARGER_GROUP: "시험"}  # 줄을 눌러 열 때 사용목적


def _log_cat(purpose, charger: bool) -> str:
    """실적 → 달력 구역. 충방전기 시험은 '시험(충방전)' 구역에 따로."""
    c = PURPOSE_CAT.get(db.to_str(purpose), "지원")
    return CHARGER_GROUP if charger and c == "시험" else c


def _cat_of(use: str) -> str:
    u = str(use or "").strip()
    if u in ("생산", "제조"):
        return "제조"
    return u if u in CATS else "기타"


def _card_data(d: dt.date, e: dict) -> list:
    """실적 한 건의 마우스 카드 내용 (글자만). 모양은 KEYS_JS 의 cardHtml 이 _card_html 과 똑같이 만듦."""
    cells = [("업체", e["company"]), ("채널", f"{e['ch_txt']} ({e['ch_n']}ch)") if e.get("ch_n") else ("시간", _hours(e["hours"]))]
    if e["staff"]:
        cells.append(("담당", e["staff"]))
    if e["period"]:
        cells.append(("기간", e["period"]))
    amount = f"{e['ch_n']}ch" if e.get("ch_n") else _hours(e["hours"])
    bg, fg = CATS[e["cat"]]
    return [f"{d.month}월 {d.day}일 ({WEEKDAYS[d.weekday()]})", f"1건 · {amount}", bg, fg,
            GROUP_LABEL.get(e["cat"], e["cat"]), e["equip"], [str(x) for kv in cells for x in kv]]


def _card_html(d: dt.date, entries: list[dict]) -> str:
    """구역(시험·충방전·제조·분석)에 마우스를 올리면 뜨는 카드: 그 구역 실적만 (2026-11-10)."""
    e_ = html.escape
    total = sum(x["hours"] for x in entries)
    chs = sum(x.get("ch_n", 0) for x in entries)
    amount = f"{chs}ch" if entries and all(x.get("ch_n") for x in entries) else _hours(total)
    rows = []
    for x in entries:
        cells = [("업체", x["company"]), ("채널", f"{x['ch_txt']} ({x['ch_n']}ch)") if x.get("ch_n") else ("시간", _hours(x["hours"]))]
        if x["staff"]:
            cells.append(("담당", x["staff"]))
        if x["period"]:
            cells.append(("기간", x["period"]))
        grid = "".join(f"<span>{e_(k)}</span><span>{e_(str(v))}</span>" for k, v in cells)
        bg, fg = CATS[x["cat"]]
        tag = f"<span class='cc-tag' style='background:{bg};color:{fg}'>{GROUP_LABEL.get(x['cat'], x['cat'])}</span>"
        rows.append(f"<div class='cc-e' style='border-left-color:{fg}'><div class='cc-n'>{tag}{e_(x['equip'])}</div>"
                    f"<div class='cc-r'>{grid}</div></div>")
    return (f"<div class='cal-card'><div class='cc-h'><span class='cc-d'>{d.month}월 {d.day}일 "
            f"({WEEKDAYS[d.weekday()]})</span><span class='cc-sum'>{len(entries)}건 · {amount}</span></div>"
            + "".join(rows) + "</div>")


def _entry_card(e: dict) -> str:
    """마우스를 올리면 뜨는 작은 카드: 장비명 굵게, 아래 줄에 업체·시간·담당자."""
    lines = [f"**{_md(e['equip'])}**",
             f":gray[업체]\u2003{_md(e['company'])}",
             (f":gray[채널]\u2003**{_md(e['ch_txt'])} ({e['ch_n']}ch)**" if e.get("ch_n") else f":gray[시간]\u2003**{_hours(e['hours'])}**")
             + (f"\u2003\u2003:gray[담당]\u2003{_md(e['staff'])}" if e["staff"] else "")]
    if e["period"]:
        lines.append(f":gray[기간]\u2003{e['period']}")
    return "  \n".join(lines)


def _entry_text(e: dict) -> str:
    extra = " · ".join(x for x in (e["staff"], f"기간 {e['period']}" if e["period"] else "") if x)
    return (f"{_md(e['equip'])} · {_md(e['company'])} · {_hours(e['hours'])}"
            + (f" ({_md(extra)})" if extra else ""))


def _click_day(d: dt.date, clip: dict | None, logs: pd.DataFrame) -> None:
    """날짜 칸을 누름: 그날을 선택만 함 (붙여넣기는 Ctrl+V)."""
    _clear_sel()
    st.session_state.pop("cal_pick", None)
    st.session_state.pop("cal_lane", None)
    st.session_state.cal_open = True
    _pick_day(d)


def _click_lane(d: dt.date, cat: str) -> None:
    """칸 안의 '시험·제조·분석' 줄을 누름: 그날 새 실적을 열고 그 구분 장비만 보여 줌."""
    _clear_sel()
    st.session_state.pop("cal_pick", None)
    st.session_state.cal_lane = cat
    st.session_state.cal_open = True
    _pick_day(d)


def _click_entry(d: dt.date, e: dict, clip: dict | None, logs: pd.DataFrame) -> None:
    """실적 한 줄을 누름: 이 실적을 선택만 함 (복사는 Ctrl+C)."""
    _clear_sel()
    st.session_state.cal_pick = {"day": d, "id": e["id"], "rec": e["rec"], "period": bool(e["period"]),
                                 "label": f"{e['equip']} · {e['company']} · {_hours(e['hours'])}"}
    st.session_state.cal_open = True
    _pick_day(d)


def _targets() -> list[dt.date]:
    """붙여 넣을 날짜: 드래그로 고른 날들, 없으면 선택한 날 하루."""
    days = _sel_days()
    if days:
        return days
    pick = st.session_state.get("cal_pick")
    if pick:
        return [pick["day"]]
    d = st.session_state.get("cal_day")
    return [d] if d else []


def _copy() -> None:
    """Ctrl+C: Ctrl+클릭으로 고른 실적들, 선택한 실적 한 건, 또는 선택한 날(들)의 실적을 복사."""
    picks = _picks()
    if picks:  # 고른 실적들은 붙여 넣을 날에 모두 함께 들어감
        st.session_state.cal_clip = {"from": picks[0]["day"], "rows": [dict(p["rec"], _off=0) for p in picks],
                                     "label": f"실적 {len(picks)}건", "keys": [(p["day"], p["id"]) for p in picks]}
        return
    pick = st.session_state.get("cal_pick")
    if pick:
        st.session_state.cal_clip = {"from": pick["day"], "rows": [dict(pick["rec"], _off=0)],
                                     "label": pick["label"], "keys": [(pick["day"], pick["id"])]}
        st.session_state.cal_saved = f"{_cut(pick['label'], 30)} 복사했습니다. 붙여 넣을 날짜를 고르고 Ctrl+V."
        return
    days = _targets()
    if not days:
        return
    logs = db.load_logs()
    rows, keys = [], []
    for d in days:
        for r in _day_rows(logs, d).to_dict("records"):
            rows.append(dict(r, _off=(d - days[0]).days))
            keys.append((d, int(r["id"])))
    if not rows:
        st.session_state.cal_saved = "선택한 날에는 복사할 실적이 없습니다."
        return
    span = f"{days[0]:%m/%d}" + (f"~{days[-1]:%m/%d}" if len(days) > 1 else "")
    st.session_state.cal_clip = {"from": days[0], "rows": rows, "label": f"{span} 실적 {len(rows)}건", "keys": keys}
    st.session_state.cal_saved = f"{span} 실적 {len(rows)}건을 복사했습니다. 붙여 넣을 날짜를 고르고 Ctrl+V."


def _delete_ids(ids: list[int], label: str) -> int:
    if not ids:
        return 0
    with db.undo_group(label):
        n = db.delete_logs(ids)
    pick = st.session_state.get("cal_pick")
    if pick and int(pick["id"]) in set(ids):
        st.session_state.pop("cal_pick", None)
    st.session_state.cal_ver = st.session_state.get("cal_ver", 0) + 1
    return n


def _click_x(d: dt.date, e: dict) -> None:
    """✕: 그 자리에서 '삭제할까요?'를 한 번 더 물음."""
    st.session_state.cal_xconfirm = (d, e["id"])


def _cancel_x() -> None:
    st.session_state.pop("cal_xconfirm", None)


def _confirm_x(d: dt.date, e: dict) -> None:
    """삭제 확인: 이 실적 한 건을 지움 (되돌리기 가능)."""
    st.session_state.pop("cal_xconfirm", None)
    n = _delete_ids([e["id"]], f"{d:%m/%d} {_cut(e['equip'], 12)} 삭제")
    if n:
        st.session_state.cal_saved = f"{d:%m/%d} {_cut(e['equip'], 20)} 실적을 지웠습니다. 실수면 Ctrl+Z 또는 '되돌리기'."


def _sel_days() -> list[dt.date]:
    return list(st.session_state.get("cal_sel") or [])


def _delete_days(days: list[dt.date]) -> None:
    """선택한 날들의 하루짜리 실적을 지움. 여러 날에 걸친 기간 실적은 남김."""
    logs = db.load_logs()
    ids, kept = [], 0
    for d in days:
        rows = _day_rows(logs, d)
        ids += [int(i) for i in rows["id"]]
        ts = pd.Timestamp(d)
        if not logs.empty:
            kept += int(((logs["start_date"] <= ts) & (logs["end_date"] >= ts)).sum()) - len(rows)
    span = f"{days[0]:%m/%d}" + (f"~{days[-1]:%m/%d}" if len(days) > 1 else "")
    n = _delete_ids(ids, f"{span} 실적 삭제")
    msg = f"{span} 실적 {n}건을 지웠습니다. 실수면 Ctrl+Z 또는 '되돌리기'." if n else f"{span}에는 지울 실적이 없습니다."
    if kept:
        msg += f" (여러 날에 걸친 기간 실적 {kept}건은 그대로 두었습니다)"
    st.session_state.cal_saved = msg


def _paste_days(days: list[dt.date] | None = None) -> None:
    """Ctrl+V: 엑셀처럼 붙여넣기. 한 날을 복사했으면 선택한 모든 날에, 여러 날을 복사했으면 첫 날부터 같은 간격으로."""
    clip = st.session_state.get("cal_clip")
    if not clip:
        st.session_state.cal_saved = "먼저 실적이나 날짜를 고르고 Ctrl+C로 복사하세요."
        return
    days = days or _targets()
    if not days:
        return
    multi = any(r.get("_off", 0) for r in clip["rows"])
    logs = db.load_logs()
    plan, skipped, filled = [], 0, set()
    starts = days[:1] if multi else days
    for t in starts:
        for r in clip["rows"]:
            d = t + dt.timedelta(days=int(r.get("_off", 0)))
            p, sk = _paste_plan([r], [d], logs)
            plan += p
            skipped += sk
            if p:
                filled.add(d)
    span = f"{min(filled):%m/%d}" + (f"~{max(filled):%m/%d}" if len(filled) > 1 else "") if filled else ""
    with db.undo_group(f"{span} 붙여넣기"):
        added = db.insert_logs(plan) if plan else 0
    st.session_state.cal_ver = st.session_state.get("cal_ver", 0) + 1
    st.session_state.cal_saved = (f"{span}에 {added}건 붙여 넣었습니다"
                                  + (f" (같은 장비·업체가 이미 있는 {skipped}건은 건너뜀)" if skipped else "")) if added else \
        "같은 장비·업체가 이미 있어 붙여 넣지 않았습니다"


def _ask_delete(days: list[dt.date] | None = None) -> None:
    """Delete 키 / 선택 막대의 '삭제': 바로 지우지 않고 '삭제할까요?'를 먼저 띄움."""
    days = days or _sel_days()
    pick = st.session_state.get("cal_pick")
    picks = [p for p in _picks() if not p["period"]]
    if not days and picks:
        ask = {"kind": "ids", "ids": [int(p["id"]) for p in picks], "text": f"고른 실적 {len(picks)}건을 삭제할까요?"}
        st.session_state.cal_delask = ask
        return
    if days:
        ask = {"kind": "days", "days": days}
    elif pick and not pick["period"]:
        ask = {"kind": "clip", "id": int(pick["id"]), "day": pick["day"], "label": pick["label"]}
    elif st.session_state.get("cal_day"):
        ask = {"kind": "days", "days": [st.session_state.cal_day]}
    else:
        return
    if ask["kind"] == "days":
        logs = db.load_logs()
        n = sum(len(_day_rows(logs, d)) for d in ask["days"])
        if not n:
            return
        a, b = ask["days"][0], ask["days"][-1]
        span = f"{a:%m/%d}" if a == b else f"{a:%m/%d}~{b:%m/%d}"
        ask["text"] = f"{span}의 실적 {n}건을 삭제할까요?"
    else:
        ask["text"] = f"{ask['day']:%m/%d} {_cut(ask['label'], 24)}을(를) 삭제할까요?"
    st.session_state.cal_delask = ask


def _do_pending_delete() -> None:
    ask = st.session_state.pop("cal_delask", None)
    if not ask:
        return
    if ask["kind"] == "days":
        _delete_days(ask["days"])
    elif ask["kind"] == "cell":  # 장기 실적에서 그날만 (나머지 날은 남김)
        from views.entry_grid import _delete
        _delete([{"log": ask["id"], "day": ask["day"].isoformat()}])
    elif ask["kind"] == "ids":
        _delete_ids(ask["ids"], f"실적 {len(ask['ids'])}건 삭제")
        st.session_state.pop("cal_picks", None)
    else:
        n = _delete_ids([ask["id"]], f"{ask['day']:%m/%d} 실적 삭제")
        if n:
            st.session_state.cal_saved = f"{ask['day']:%m/%d} {_cut(ask['label'], 24)}을(를) 지웠습니다. 실수면 Ctrl+Z."


def _cancel_delete() -> None:
    st.session_state.pop("cal_delask", None)


def _on_cmd() -> None:
    """화면의 키보드·드래그 동작이 숨은 입력칸으로 보내는 명령을 처리."""
    raw = str(st.session_state.get("cal_cmd") or "")
    parts = raw.split("|")
    cmd = parts[0]
    if cmd == "sel" and len(parts) >= 3:
        a, b = sorted([dt.date.fromisoformat(parts[1]), dt.date.fromisoformat(parts[2])])
        st.session_state.cal_sel = [a + dt.timedelta(days=i) for i in range((b - a).days + 1)]
        st.session_state.pop("cal_pick", None)
        st.session_state.cal_day = b if b.month == st.session_state.get("cal_month", b).month else a
    elif cmd == "del":
        if st.session_state.get("cal_delask"):  # 확인창이 떠 있을 때 Delete를 한 번 더 → 삭제
            _do_pending_delete()
        else:
            _ask_delete()
    elif cmd == "copy":
        _copy()
    elif cmd == "paste":
        _paste_days()
    elif cmd == "unsel":
        _clear_sel()
    elif cmd == "undo":  # Ctrl+Z: 마지막 저장·삭제·붙여넣기를 되돌림 (최근 30번까지)
        if db.undo_last():
            for k in [k for k in st.session_state if str(k).endswith("_editor") or str(k).startswith("cal_ed_")]:
                st.session_state.pop(k, None)
            st.session_state.cal_ver = st.session_state.get("cal_ver", 0) + 1
            st.session_state.entry_ver = st.session_state.get("entry_ver", 0) + 1
            st.session_state.pop("cal_picks", None)
            st.session_state.pop("cal_pick", None)
    elif cmd == "tog" and len(parts) >= 3:
        _toggle_pick(dt.date.fromisoformat(parts[1]), int(parts[2]))
    elif cmd == "esc":
        if st.session_state.pop("cal_delask", None) or st.session_state.pop("cal_xconfirm", None):
            return
        st.session_state.pop("cal_sel", None)
        st.session_state.pop("cal_pick", None)
        st.session_state.pop("cal_picks", None)
        st.session_state.pop("cal_clip", None)


def _sel_css() -> str:
    """고른 날·고른 실적 테두리 (입력 카드가 열려 있으면 카드 쪽에서 그려, 카드만 다시 그려도 바로 바뀜)."""
    day = st.session_state.get("cal_day")
    month = st.session_state.get("cal_month")
    if not day or not month:
        return ""
    css = ""
    if not [d for d in _sel_days() if d.month == month.month]:  # 한 날만 선택해도 드래그 선택처럼 또렷하게
        css += (f" .st-key-calgrid:not([data-js]) .st-key-cell_{day} {{background: rgba(217,119,87, 0.12) !important; border: 2px solid var(--accent) !important;"
                " box-shadow: 0 0 0 3px rgba(217,119,87, .18) !important;}")
    pick = st.session_state.get("cal_pick")
    if pick and pick["day"].replace(day=1) == month:  # 선택한 실적: 파란 테두리
        css += (f" .st-key-calgrid:not([data-js]) .st-key-ent_{pick['day']}_{pick['id']} button {{box-shadow: 0 0 0 2px var(--accent) !important;"
                " background: rgba(217,119,87,0.16) !important;}")
    return css


def _on_fast() -> None:
    """2026-11-19 속도: 입력 카드가 열린 채 날짜·실적·구분 줄을 누르면 카드만 다시 그림 (달력 전체를 다시 그리지 않음).
    KEYS_JS 가 버튼 대신 카드 안 숨은 칸으로 'day|날짜', 'ent|날짜|ID', 'lane|구분|날짜' 를 보냄."""
    parts = str(st.session_state.get("cal_fast") or "").split("|")
    try:
        cmd = parts[0]
        if cmd == "day":
            _click_day(dt.date.fromisoformat(parts[1]), None, None)
        elif cmd == "lane":
            cat = {v: k for k, v in CAT_KEY.items()}[parts[1]]
            _click_lane(dt.date.fromisoformat(parts[2]), cat)
        elif cmd == "ent":
            d = dt.date.fromisoformat(parts[1])
            e = (st.session_state.get("_cal_ents") or {}).get(f"{d}_{int(parts[2])}")
            if e is None:
                raise KeyError(parts[2])
            _click_entry(d, e, None, None)
        else:
            raise ValueError(cmd)
        m = st.session_state.get("cal_month")
        if m and st.session_state.get("cal_day") and st.session_state.cal_day.replace(day=1) != m:
            raise ValueError("month")
    except Exception:  # noqa: BLE001 - 모르는 경우는 화면 전체를 다시 그림 (예전과 같게)
        st.session_state["_cal_full"] = True


def _clear_sel() -> None:
    st.session_state.pop("cal_sel", None)
    st.session_state.pop("cal_picks", None)
    st.session_state.pop("cal_preset", None)


def _picks() -> list[dict]:
    return list(st.session_state.get("cal_picks") or [])


def _toggle_pick(day: dt.date, log_id: int) -> None:
    """Ctrl+클릭: 실적을 여러 개 골라 둠 (엑셀처럼). 처음 고른 실적도 함께 들어감."""
    picks = _picks()
    if not picks and st.session_state.get("cal_pick"):
        picks = [st.session_state.cal_pick]
    if any(p["day"] == day and int(p["id"]) == log_id for p in picks):
        picks = [p for p in picks if not (p["day"] == day and int(p["id"]) == log_id)]
    else:
        logs, eq = db.load_logs(), db.load_equipment()
        row = logs[logs["id"] == log_id]
        if row.empty:
            return
        lg = row.iloc[0]
        rec = lg.to_dict() | {"id": log_id}
        multi = lg["start_date"] != lg["end_date"]
        if multi:  # 기간 실적은 그날 몫만
            daily = expand_daily_raw(row, db.get_settings().get("alloc_mode", "spread"))
            dd = daily[daily["day"] == pd.Timestamp(day)]
            if not dd.empty:
                rec.update(hours=round(float(dd["hours"].iloc[0]), 1), fee=round(float(dd["fee"].iloc[0])))
        name = dict(zip(eq["id"].astype(int), eq["name"])).get(int(lg["equip_id"]), "?")
        picks.append({"day": day, "id": log_id, "rec": rec, "period": bool(multi),
                      "label": f"{name} · {db.to_str(lg['company']) or '내부'} · {_hours(float(rec['hours']))}"})
    st.session_state.pop("cal_sel", None)
    st.session_state.cal_picks = picks
    if len(picks) == 1:
        st.session_state.cal_pick = picks[0]
        st.session_state.pop("cal_picks", None)
    elif not picks:
        st.session_state.pop("cal_pick", None)
        st.session_state.pop("cal_picks", None)
    else:
        st.session_state.pop("cal_pick", None)


def _clear_all() -> None:
    for k in ("cal_sel", "cal_pick", "cal_picks", "cal_clip"):
        st.session_state.pop(k, None)


def _drop_clip() -> None:
    st.session_state.pop("cal_clip", None)


KEYS_JS = r"""
<script>
(function () {
  const doc = window.parent.document;
  const win = window.parent;
  // 화면을 다시 그리면 이 iframe이 새로 생기므로, 예전 iframe이 단 이벤트는 떼고 새로 담
  const old = win.__calKeys || [];
  old.forEach(([t, f, o]) => doc.removeEventListener(t, f, o));
  const mine = [];
  const on = (t, f, o) => { doc.addEventListener(t, f, o); mine.push([t, f, o]); };
  win.__calKeys = mine;
  const send = (v) => {
    const inp = doc.querySelector('.st-key-cal_cmd input');
    if (!inp) return;
    const set = Object.getOwnPropertyDescriptor(win.HTMLInputElement.prototype, 'value').set;
    set.call(inp, v + '|' + Date.now());
    inp.dispatchEvent(new win.Event('input', {bubbles: true}));
    inp.dispatchEvent(new win.KeyboardEvent('keydown', {key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true}));
  };
  const sendTo = (inp, v) => {
    const set = Object.getOwnPropertyDescriptor(win.HTMLInputElement.prototype, 'value').set;
    set.call(inp, v + '|' + Date.now());
    inp.dispatchEvent(new win.Event('input', {bubbles: true}));
    inp.dispatchEvent(new win.KeyboardEvent('keydown', {key: 'Enter', code: 'Enter', keyCode: 13, bubbles: true}));
  };
  let noFast = 0;  // 끌어서 고르기·Ctrl+클릭 직후의 클릭은 건드리지 않음
  // 2026-11-19 속도: 입력 카드가 열려 있으면 날짜·실적·구분 줄 클릭을 카드 안 숨은 칸으로 보내 카드만 다시 그림
  on('click', (e) => {
    if (e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || Date.now() - noFast < 500) return;
    const t = e.target;
    if (!t || !t.closest || !t.closest('.st-key-calgrid')) return;
    const fast = doc.querySelector('.st-key-cal_fast input');
    if (!fast || doc.querySelector('.cal-state[data-multi], .cal-state[data-nofast]')) return;
    if (t.closest('div[class*="st-key-x_"], div[class*="st-key-cf_"]')) return;
    const ent = t.closest('div[class*="st-key-ent_"]');
    const lane = t.closest('div[class*="st-key-lane_"]');
    const dayb = t.closest('div[class*="st-key-day_"]');
    let m, cmd = null;
    if (ent && (m = ent.className.match(/st-key-ent_(\d{4}-\d{2}-\d{2})_(\d+)/))) cmd = 'ent|' + m[1] + '|' + m[2];
    else if (lane && (m = lane.className.match(/st-key-lane_([a-z]+)_(\d{4}-\d{2}-\d{2})/))) cmd = 'lane|' + m[1] + '|' + m[2];
    else if (dayb && (m = dayb.className.match(/st-key-day_(\d{4}-\d{2}-\d{2})/))) cmd = 'day|' + m[1];
    if (!cmd) return;
    e.preventDefault(); e.stopPropagation();
    sendTo(fast, cmd);
  }, true);
  const onCal = () => !!doc.querySelector('.st-key-calgrid');
  const typing = (el) => el && (el.closest('input, textarea, select, [contenteditable="true"]') ||
                                 el.closest('[data-testid="stDataFrame"], [data-testid="stDataEditor"], [role="dialog"]'));
  const cellOf = (el) => el && el.closest && el.closest('.st-key-calgrid div[class*="st-key-cell_"]');
  const dateOf = (cell) => { const m = cell && cell.className.match(/st-key-cell_(\d{4}-\d{2}-\d{2})/); return m ? m[1] : null; };
  let start = null, cur = null, dragging = false;
  const paint = () => {
    doc.querySelectorAll('.st-key-calgrid [data-drag]').forEach(c => c.removeAttribute('data-drag'));
    if (!dragging) return;
    const [a, b] = [start, cur].sort();
    doc.querySelectorAll('.st-key-calgrid div[class*="st-key-cell_"]').forEach(c => {
      const d = dateOf(c); if (d && d >= a && d <= b) c.setAttribute('data-drag', '1');
    });
  };
  // 바로 표시해 둔 선택을 지우고 서버가 그린 선택 표시로 돌아감
  const clearQuick = () => {
    doc.querySelectorAll('[data-jspick]').forEach(el => el.removeAttribute('data-jspick'));
    const g = doc.querySelector('.st-key-calgrid'); if (g) g.removeAttribute('data-js');
  };
  // 누르는 순간 바로 선택 표시 (서버 응답을 기다리지 않음)
  const quickPick = (t) => {
    const c = cellOf(t); if (!c || t.closest('div[class*="st-key-x_"], div[class*="st-key-cf_"]')) return;
    const g = doc.querySelector('.st-key-calgrid'); if (!g) return;
    doc.querySelectorAll('[data-jspick]').forEach(el => el.removeAttribute('data-jspick'));
    g.setAttribute('data-js', '1');
    const ent = t.closest('div[class*="st-key-ent_"]');
    c.setAttribute('data-jspick', '1');
    if (ent) ent.setAttribute('data-jspick', '1');
    // 서버가 같은 선택을 그려 주면(또는 8초가 지나면) 바로 표시를 걷어 냄
    const want = ent ? (ent.className.match(/st-key-(ent_\S+)/) || [])[1] : 'cell_' + dateOf(c);
    const t0 = Date.now();
    clearInterval(win.__calQuickT);
    win.__calQuickT = setInterval(() => {
      const done = [...doc.querySelectorAll('style')].some(st => st.textContent.includes(':not([data-js]) .st-key-' + want + ' '));
      if (done || Date.now() - t0 > 8000) { clearInterval(win.__calQuickT); clearQuick(); }
    }, 80);
  };
  // 실적 줄에 마우스를 올리면 그 줄에만 카드를 끼워 넣음 (모양·위치는 CSS 그대로)
  let cardSrc = null, cardMap = {}, cardRow = null;
  const esc = (v) => String(v).replace(/[&<>"']/g, (ch) => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#x27;'}[ch]));
  // _card_html (파이썬) 과 같은 모양: [위치, 날짜, 건수·시간, 배경색, 글자색, 구분, 장비, [이름, 값, …]]
  const cardHtml = (c) => {
    const [, day, sum, bg, fg, tag, equip, kv] = c;
    let grid = '';
    for (let i = 0; i < kv.length; i += 2) grid += '<span>' + esc(kv[i]) + '</span><span>' + esc(kv[i + 1]) + '</span>';
    return "<div class='cal-card'><div class='cc-h'><span class='cc-d'>" + day + "</span><span class='cc-sum'>" + esc(sum) +
      "</span></div><div class='cc-e' style='border-left-color:" + fg + "'><div class='cc-n'><span class='cc-tag' style='background:" +
      bg + ";color:" + fg + "'>" + tag + "</span>" + esc(equip) + "</div><div class='cc-r'>" + grid + "</div></div></div>";
  };
  const cardsNow = () => {
    const el = doc.querySelector('.cal-cards[data-cards]');
    const t = el ? el.getAttribute('data-cards') : '';
    if (t !== cardSrc) { cardSrc = t; try { cardMap = t ? JSON.parse(t) : {}; } catch (_) { cardMap = {}; } }
    return cardMap;
  };
  on('mouseover', (e) => {
    const row = e.target && e.target.closest && e.target.closest('.st-key-calgrid div[class*="st-key-er_"]');
    if (!row) { cardRow = null; return; }
    const m = row.className.match(/st-key-er_(\d{4}-\d{2}-\d{2}_\d+)/);
    const c = m && cardsNow()[m[1]];
    const have = row.querySelector(':scope > .cal-hc');
    const src = c ? JSON.stringify(c) : '';
    if (row === cardRow && have && have.getAttribute('data-src') === src) return;
    cardRow = row;
    if (have) have.remove();
    if (!c) return;
    const box = doc.createElement('div');
    box.className = 'cal-hc st-key-' + c[0] + '_' + m[1];
    box.setAttribute('data-src', src);
    box.innerHTML = '<div data-testid="stMarkdownContainer">' + cardHtml(c) + '</div>';
    row.appendChild(box);
  }, true);
  const entOf = (el) => el && el.closest && el.closest('.st-key-calgrid div[class*="st-key-ent_"]');
  const clearMulti = () => doc.querySelectorAll('[data-jsmulti]').forEach(el => el.removeAttribute('data-jsmulti'));
  on('mousedown', (e) => {
    if (e.button !== 0) return;
    if ((e.ctrlKey || e.metaKey) && entOf(e.target)) { start = null; return; }  // Ctrl+클릭은 mouseup에서 처리
    clearMulti();
    if (cellOf(e.target)) {  // 칸 안에서는 글자 선택·끌어다 놓기가 시작되지 않게 (드래그 선택이 끊기는 원인)
      e.preventDefault();
      const sel = win.getSelection && win.getSelection(); if (sel) sel.removeAllRanges();
    }
    if (!cellOf(e.target)) {
      clearQuick();  // 달력 밖(입력 카드 등)을 누르면 서버 표시를 따름
      // 여러 날을 골라 둔 상태에서 다른 곳을 누르면 선택을 풂 (엑셀처럼)
      const bar = doc.querySelector('.cal-state[data-multi]');
      const keep = e.target.closest && e.target.closest(
        '.st-key-cal_selbar, .st-key-cal_delbar, [role="dialog"], [data-testid="stSidebar"], [data-baseweb="popover"]');
      if (!keep && bar) {
        doc.querySelectorAll('.st-key-calgrid div[class*="st-key-cell_"]').forEach(c => c.setAttribute('data-unsel', '1'));
        send('unsel');
      }
    }
    const c = cellOf(e.target); start = dateOf(c); cur = start; dragging = false;
    const g = doc.querySelector('.st-key-calgrid'); if (g && start) g.setAttribute('data-dragging', '1');
  }, true);
  on('dragstart', (e) => { if (cellOf(e.target)) e.preventDefault(); }, true);
  on('mousemove', (e) => {
    if (!start) return;
    if (!(e.buttons & 1)) { start = null; dragging = false; paint(); return; }  // 버튼을 이미 뗀 경우
    // 화면 위·아래 끝으로 끌면 저절로 스크롤 (아래 주까지 이어서 고를 수 있게)
    const edge = 60, vh = win.innerHeight;
    if (e.clientY > vh - edge || e.clientY < edge) {
      const step = e.clientY > vh - edge ? 18 : -18;
      const sc = doc.querySelector('[data-testid="stMain"]');
      if (sc && sc.scrollHeight > sc.clientHeight) sc.scrollBy(0, step); else win.scrollBy(0, step);
    }
    const d = dateOf(cellOf(doc.elementFromPoint(e.clientX, e.clientY)));
    if (d && d !== cur) { cur = d; if (cur !== start) { dragging = true; clearQuick(); } paint(); }
  }, true);
  on('mouseup', (e) => {
    const ent = (e.ctrlKey || e.metaKey) && e.button === 0 && entOf(e.target);
    if (ent) {  // Ctrl+클릭: 실적을 하나씩 더하거나 뺌 (엑셀처럼)
      e.preventDefault(); e.stopPropagation();
      noFast = Date.now();
      const swallow = (ev) => { ev.stopPropagation(); ev.preventDefault(); };
      doc.addEventListener('click', swallow, {capture: true, once: true});
      setTimeout(() => doc.removeEventListener('click', swallow, true), 300);
      const m = ent.className.match(/st-key-ent_(\d{4}-\d{2}-\d{2})_(\d+)/);
      if (m) {
        const onNow = ent.getAttribute('data-jsmulti') === '1' ||
          (ent.getAttribute('data-jsmulti') !== '0' && getComputedStyle(ent.querySelector('button')).boxShadow.includes('2px'));
        ent.setAttribute('data-jsmulti', onNow ? '0' : '1');
        send('tog|' + m[1] + '|' + m[2]);
      }
      start = null; dragging = false; return;
    }
    if (start) {  // 손을 뗀 자리를 한 번 더 확인 (빠르게 끌었을 때 마지막 칸을 놓치지 않게)
      const d = dateOf(cellOf(doc.elementFromPoint(e.clientX, e.clientY)));
      if (d && d !== cur) { cur = d; if (cur !== start) dragging = true; }
    }
    if (start && dragging) {
      e.preventDefault(); e.stopPropagation();
      noFast = Date.now();
      const swallow = (ev) => { ev.stopPropagation(); ev.preventDefault(); };
      doc.addEventListener('click', swallow, {capture: true, once: true});
      setTimeout(() => doc.removeEventListener('click', swallow, true), 300);
      send('sel|' + start + '|' + cur);
    } else if (start && e.button === 0) {
      quickPick(e.target);
    }
    start = null; dragging = false;
    doc.querySelectorAll('[data-dragging]').forEach(el => el.removeAttribute('data-dragging'));
  }, true);
  on('keydown', (e) => {
    if (!onCal() || typing(e.target)) return;
    const mod = e.ctrlKey || e.metaKey;
    if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); send('del'); }
    else if (mod && (e.key === 'v' || e.key === 'V')) { e.preventDefault(); send('paste'); }
    else if (mod && (e.key === 'c' || e.key === 'C')) {
      if (String(win.getSelection ? win.getSelection() : '').trim()) return;  // 글자를 드래그해 둔 경우는 보통 복사
      e.preventDefault(); send('copy');
    }
    else if (mod && (e.key === 'z' || e.key === 'Z')) { e.preventDefault(); send('undo'); }
    else if (e.key === 'Escape') { clearQuick(); clearMulti(); send('esc'); }
  }, true);
})();
</script>
"""


def _day_cell(col, d: dt.date, entries: list[dict], *, selected: bool, holiday: bool, today: bool,
              clip: dict | None, logs: pd.DataFrame, shown_cats: list[str], cards: dict) -> None:
    cell = col.container(border=True, key=f"cell_{d}")
    head, _ = _day_head(d, entries, holiday, today)
    # 날짜 버튼은 칸 전체를 덮음 → 칸 어디를 눌러도 선택/붙여넣기 (CSS 참고)
    cell.button(head, key=f"day_{d}", type="tertiary", width="stretch",
                on_click=_click_day, args=(d, clip, logs))
    if entries:  # 휴대폰에서만 보이는 구분별 "제조 1건 2h" (2026-11-20 사용자: 색 점·총계는 알아보기 어려움)
        lines = []
        for c in CAT_ORDER:
            ents = [e for e in entries if e["cat"] == c]
            if not ents:
                continue
            if holiday or d.weekday() >= 5:  # 주말·공휴일: 실제 쓴 시간 (가동률에는 안 셈). 충방전기는 주장비마다 하루 최대
                chg = [e for e in ents if e.get("charger")]
                h = sum(e["hours"] for e in ents if not e.get("charger")) + sum(
                    min(db.CHARGER_DAY_MAX, sum(e["hours"] for e in chg if e["root"] == i)) for i in {e["root"] for e in chg})
            else:
                h = sum(e.get("kpi_h", e["hours"]) for e in ents)
            hs = _hours(h)  # 반올림하지 않음 (합계가 가동률과 맞게)
            lines.append(f"<div><b style='color:{CATS[c][1]}'>{MINI_LABEL.get(c, c)}</b><span>{len(ents)}건</span>"
                         f"<span>{hs if h else ''}</span></div>")
        cell.markdown(f"<div class='cal-mini l{len(lines)}'>{''.join(lines)}</div>", unsafe_allow_html=True)
    # 구역: 시험·제조·분석은 비어 있어도 항상, 교육·지원은 실적이 있을 때만
    cats = [c for c in shown_cats if c in LANE_CATS or any(e["cat"] == c for e in entries)]
    for c in cats:
        ents = [e for e in entries if e["cat"] == c]
        chg = [e for e in ents if e.get("charger")]  # 충방전기도 다른 실적처럼 한 건씩 (누르면 입력 카드)
        chg_h = sum(e.get("kpi_h", e["hours"]) for e in chg)  # 가동률과 같은 계산 (주장비마다 하루 최대·주말·공휴일 0)
        sec = cell.container(key=f"sec_{CAT_KEY[c]}_{d}")
        hours = _hours(sum(e["hours"] for e in ents if not e.get("charger")) + chg_h) if ents else ""
        if ents and c == CHARGER_GROUP:  # 충방전 구역은 시간 대신 쓰는 채널 수
            hours = f"{sum(e.get('ch_n', 0) for e in ents)}ch"
        sec.markdown(f"<div class='cal-sec-h{'' if ents else ' none'}'>{GROUP_LABEL.get(c, c)}<b>{hours}</b></div>",
                     unsafe_allow_html=True)
        # 줄 이름 위에 투명 버튼: 누르면 이 구분 장비만 보이는 새 실적 입력
        sec.button(GROUP_LABEL.get(c, c), key=f"lane_{CAT_KEY[c]}_{d}", type="tertiary", 
                   on_click=_click_lane, args=(d, c))
        for e in ents[:CELL_LINES]:
            short = e["equip"]  # 세부장비 이름 그대로 (양극·음극 구분이 보이게, 길면 … 처리)
            label = f"{_md(short)}\n\n{str(e['ch_n']) + 'ch' if e.get('ch_n') else _hours(e['hours'])}\n\n{_md(e['company'])}"
            if st.session_state.get("cal_xconfirm") == (d, e["id"]):
                cf = sec.container(key=f"cf_{d}_{e['id']}")
                cf.markdown(f"<div class='cal-cf-q'><b>{html.escape(_cut(short, 10))}</b> 삭제할까요?</div>",
                            unsafe_allow_html=True)
                with cf.container(horizontal=True, gap="small"):
                    st.button("삭제", key=f"cfy_{d}_{e['id']}", type="primary", width="stretch",
                              on_click=_confirm_x, args=(d, e))
                    st.button("취소", key=f"cfn_{d}_{e['id']}", width="stretch", on_click=_cancel_x)
                continue
            row = sec.container(key=f"er_{d}_{e['id']}")
            row.button(label, key=f"ent_{d}_{e['id']}", width="stretch",
                       on_click=_click_entry, args=(d, e, clip, logs))
            # 실적 줄에 마우스를 올리면 그 실적 하나만 카드로 (2026-11-10)
            side = "r" if d.weekday() >= 4 else ""  # 오른쪽 칸은 카드를 왼쪽으로 펼침
            m0 = st.session_state.get("cal_month", d.replace(day=1))
            down = "v" if (d - (m0 - dt.timedelta(days=m0.weekday()))).days // 7 < 2 else ""  # 위쪽 두 줄은 아래로
            # 카드 내용은 화면에 한 번만 보내고, 마우스를 올린 줄에만 KEYS_JS 가 끼워 넣음 (2026-11-17 속도)
            cards[f"{d}_{e['id']}"] = [f"card{side}{down}"] + _card_data(d, e)
            if not e["period"]:
                row.button("", icon=":material/close:", key=f"x_{d}_{e['id']}", help="이 실적 삭제",
                           on_click=_click_x, args=(d, e))
        if len(ents) > CELL_LINES:
            sec.container(key=f"more_{d}_{CAT_KEY[c]}").markdown(f"+{len(ents) - CELL_LINES}")


def render(header: bool = True) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    if header:
        page_header("장비 사용 등록", "실적")
    st.session_state.pop("cal_saved", None)  # 저장·삭제 알림은 띄우지 않음 (달력 칸에 바로 보임)
    _board()


@st.fragment
def _board() -> None:
    """표·달력 + 입력 카드. 2026-12-01 부드럽게: 구분 버튼·달 넘기기·칸 누르기는 이 부분만 다시 그림
    (왼쪽 메뉴·쪽 머리·꾸밈 CSS 는 그대로 두어 덜 깜빡이고 주고받는 양이 줄어듦).
    실적이 바뀐 경우(붙여넣기·지우기·되돌리기)는 메뉴의 '되돌리기'·점검 건수도 새로 보여야 해서 화면 전체를 다시 그림."""
    if st.session_state.pop("_eg_full", False):
        st.rerun()
    cfg = db.get_settings()
    eq = db.load_equipment()
    comp = db.load_companies()
    logs = db.load_logs()
    if guest.on():  # 2026-12-22 외부(위탁) 로그인: 문백 장비와 그 실적만, 달력형만
        eq, logs = guest.limit(eq, logs)
        st.session_state["cal_view2"] = "달력형"

    today = dt.date.today()
    day: dt.date = st.session_state.setdefault("cal_day", today)
    month: dt.date = st.session_state.setdefault("cal_month", day.replace(day=1))

    # 2026-12-07 사용자: 예전 엑셀처럼 적는 '엑셀식 입력' 보기 (장비표는 그대로). 엑셀식은 오른쪽 입력 카드 없이 표만
    # 2026-12-07 사용자: 이름은 달력형/엑셀형, 버튼은 구분 버튼 줄 맨 앞에 (entry_grid.group_row)
    VIEWS = ["달력형", "엑셀형"]
    old = {"장비표": "달력형", "엑셀식 입력": "엑셀형"}
    for k in ("cal_view2", "cal_view2_last"):
        if st.session_state.get(k) in old:
            st.session_state[k] = old[st.session_state[k]]
    if st.session_state.get("cal_view2") not in VIEWS:
        st.session_state["cal_view2"] = st.session_state.get("cal_view2_last", "달력형")
    excel = st.session_state.get("cal_view2") == "엑셀형"

    # ── 달력 (흰 카드 하나) + 날짜를 누르면 오른쪽에 입력 카드 ──────────────
    # 2026-12-11 사용자: 입력 카드는 칸을 누를 때만이 아니라 처음부터 늘 보이게 (달력형)
    # 2026-12-11 사용자: 닫기 버튼은 다시 둠. 닫으면 표만 넓게, 칸을 누르면 다시 열림
    # 2026-12-15 사용자: 처음 들어올 때는 입력 카드 없이 시작 (날짜·실적·장비 칸을 누르면 열림)
    is_open = not excel and st.session_state.setdefault("cal_open", False)
    if is_open:  # 입력 카드가 열릴 때만 넓게, 닫히면 다른 화면과 같은 폭
        st.markdown("<style>.block-container {max-width: 2300px !important;}</style>", unsafe_allow_html=True)
    wrap = st.container(key="calwrap")
    if is_open:
        left, right = wrap.columns([2.6, 1], gap="medium")
    else:
        left, right = wrap, None
    card = left.container(key="calcard")
    # 2026-12-07 사용자: 위쪽 정리. 첫 줄 = 무엇을 볼지 (달력형/엑셀형 · 구분 · 축소 모드, entry_grid.group_row 가 채움)
    # 둘째 줄 = 어디를 볼지: 왼쪽 장비(엑셀형) · 가운데 달 · 오른쪽 엑셀 내려받기(엑셀형) / 주말 숨기기(달력형)
    top = card.container(key="cal_toprow")
    # 양쪽 같은 폭(1fr auto 1fr 격자) → 달은 정가운데. st.columns 는 좁은 화면에서 세로로 쌓여서 격자로
    row2 = card.container(key="cal_row2")
    c_l, c_m, c_r = row2.container(key="cal_r2l"), row2.container(key="cal_r2m"), row2.container(key="cal_r2r")
    with c_m.container(key="calnav", horizontal=True, vertical_alignment="center", gap="small",
                       horizontal_alignment="center"):
        if st.button("", icon=":material/chevron_left:", key="cal_prev", help="이전 달"):
            st.session_state.cal_month = _shift_month(month, -1)
            st.rerun(scope="fragment")
        st.markdown(f"<div class='cal-title'><span style='opacity:.55;font-size:.8em'>{month.year}</span>&nbsp; "
                    f"<span style='color:var(--accent)'>{month.month}월</span></div>", unsafe_allow_html=True)
        if st.button("", icon=":material/chevron_right:", key="cal_next", help="다음 달"):
            st.session_state.cal_month = _shift_month(month, 1)
            st.rerun(scope="fragment")
    right_slot = c_r.container(key="xs_right", horizontal=True, vertical_alignment="center", gap="small",
                               horizontal_alignment="right")
    legend = right_slot.container(key="cal_legend", width="content")
    # 2026-11-23 사용자: 예전 엑셀처럼 장비(줄) × 날짜(칸) 표가 기본.
    # 같은 날 사용자: 달력은 이제 안 써도 됨 → 숨김. 다시 필요하다고 하면 SHOW_CALENDAR = True 로 (코드는 그대로 둠)
    if SHOW_CALENDAR:
        with right_slot:
            view = st.segmented_control("보기", ["표", "달력"], default=st.session_state.get("cal_view_last", "표"),
                                        key="q_form_entryview", label_visibility="collapsed") or st.session_state.get(
                                            "cal_view_last", "표")
    else:
        view = "표"
    st.session_state["cal_view_last"] = view

    if excel:
        from views import excel_entry
        excel_entry.render(card, right_slot, eq, logs, cfg, month, left_slot=c_l, top=top)
        return
    if view == "표":
        from views import entry_grid
        entry_grid.render_grid(card, eq, logs, cfg, month, top=top, right_slot=right_slot)
        if right is not None:
            with right:
                _entry_panel(day, logs, eq, comp, cfg)
        return

    weeks = calendar.Calendar(firstweekday=0).monthdatescalendar(month.year, month.month)
    hol = kr_holidays({weeks[0][0].year, weeks[-1][-1].year, today.year, today.year + 1})
    w0, w1 = pd.Timestamp(weeks[0][0]), pd.Timestamp(weeks[-1][-1])
    # 보이는 6주에 걸친 실적만 날짜별로 나눔 (1년치 전부 나누지 않게; 한 실적의 날짜별 몫은 그대로)
    near = logs[(logs["start_date"] <= w1) & (logs[["start_date", "end_date"]].max(axis=1) >= w0)
                | logs["start_date"].isna()]
    daily = _with_off_days(expand_daily(near, cfg.get("alloc_mode", "spread")), near, cfg.get("alloc_mode", "spread"))
    in_month = daily[(daily["day"] >= w0) & (daily["day"] <= w1)]
    by_day = _cell_entries(in_month, logs, eq)
    # 칸에 보이는 시간 = 가동률(장비 KPI 현황)과 같은 계산 (충방전기 하루 최대·주말·공휴일 0) (2026-11-20 정확성)
    capped = expand_daily(near, cfg.get("alloc_mode", "spread"), db.day_caps())
    # 2026-12-17 사용자: 칸에는 장비마다 자기 시간(장비 한 대 하루 8시간까지)으로 보이게. 주장비 가동률은 하루 8시간만 (KPI 계산)
    kpi_h = {(int(i), d.date()): float(h) for i, d, h in zip(capped["log_id"], capped["day"], capped["own_hours"])}
    for dd, v in by_day.items():
        for e in v:
            e["kpi_h"] = kpi_h.get((e["id"], dd), 0.0)  # 가동률에 안 세는 날(주말 표시용 줄)은 0
    present = list(FIXED_CATS)
    # 구분 버튼 숫자 = 이달 실적 건수 (기간 실적은 하루하루가 아니라 한 건으로; 2026-11-20 아래 목록 건수와 같게)
    n_rec: dict[str, int] = {}
    for c, k in {(e["cat"], db.to_str(e["rec"].get("series")) or e["id"])
                 for dd, v in by_day.items() if dd.month == month.month for e in v}:
        n_rec[c] = n_rec.get(c, 0) + 1
    shown = legend.pills("구분", present, selection_mode="multi", default=present, key=f"cal_cats2_{month}",
                     label_visibility="collapsed",
                     format_func=lambda c: f"{GROUP_LABEL.get(c, c)} {n_rec.get(c, 0)}")
    pill_css = ""
    for i, c in enumerate(present, start=1):
        bg, fg = CATS[c]
        b = f'div[class*="st-key-cal_cats"] [data-testid="stButtonGroup"] button:nth-of-type({i})'
        pill_css += (f"{b} {{border: none !important; color: {fg} !important; background: rgba(217,119,87,0.16) !important; opacity: .7;}} "
                     f"{b}[aria-checked='true'] {{background: {bg} !important; opacity: 1;}} "
                     f"{b} p {{color: {fg} !important; font-weight: 700; font-size: .78rem;}} "
                     f"{b} p::before {{content: ''; display: inline-block; width: .55em; height: .55em; border-radius: 50%; "
                     f"background: {fg}; margin-right: .4em; vertical-align: .05em;}}")
    st.markdown(f"<style>{pill_css}</style>", unsafe_allow_html=True)
    shown_cats = [c for c in present if c in (shown or [])]
    by_day = {dd: [e for e in v if e["cat"] in shown_cats] for dd, v in by_day.items()}

    # ── 복사 / 붙여넣기 ─────────────────────────────────────
    clip = st.session_state.get("cal_clip")
    if clip and "keys" not in clip:  # 예전 방식으로 복사해 둔 것은 버림
        st.session_state.pop("cal_clip", None)
        clip = None
    pick = st.session_state.get("cal_pick")
    if pick and pick["day"].replace(day=1) != month:
        pick = None
    sel_days = [d for d in _sel_days() if d.month == month.month]
    picks = _picks()
    if sel_days or len(picks) > 1:  # 여러 날·여러 실적을 골라 둔 상태 (달력 밖을 누르면 풀림)
        st.markdown("<div class='cal-state' data-multi='1'></div>", unsafe_allow_html=True)
    elif picks:  # Ctrl+클릭으로 하나 고른 상태: 카드만 다시 그리기(빠른 클릭)는 쓰지 않음
        st.markdown("<div class='cal-state' data-nofast='1'></div>", unsafe_allow_html=True)
    ask = st.session_state.get("cal_delask")
    if ask:
        with st.container(key="cal_delbar", horizontal=True, vertical_alignment="center", gap="small"):
            st.markdown(f":material/delete: **{_md(ask['text'])}**\u2003:gray[Delete 한 번 더 · Esc 취소]",
                        width="content")
            st.button("삭제", key="cal_del_yes", type="primary", on_click=_do_pending_delete)
            st.button("취소", key="cal_del_no", on_click=_cancel_delete)
    st.text_input("cmd", key="cal_cmd", on_change=_on_cmd, label_visibility="collapsed")
    import streamlit.components.v1 as components
    components.html(KEYS_JS, height=0)

    grid = card.container(key="calgrid")
    sel = ""
    for week in weeks:
        if week[5].month == month.month:
            sel += f" .st-key-cell_{week[5]} {{background: rgba(217,119,87,0.16) !important;}}"
        if week[6].month == month.month:
            sel += f" .st-key-cell_{week[6]} {{background: #FBEAE5 !important;}}"
    sel += "".join(f".st-key-cell_{d} {{background: rgba(217,119,87, 0.12) !important; border: 2px solid var(--accent) !important;}}"
                  for d in sel_days)
    sel += (f" .st-key-day_{today} button strong {{background: var(--accent) !important; color: #fff !important; "
            "box-shadow: 0 2px 6px rgba(217,119,87, .35);}")
    if not is_open:  # 카드가 열려 있으면 고른 날·실적 테두리는 카드(_entry_panel)가 그림
        sel += _sel_css()
    for dd, ents in by_day.items():  # 실적 스티커 색 (구분별)
        if dd.month != month.month:
            continue
        for e in ents:
            bg, fg = CATS[e["cat"]]
            sel += f" .st-key-er_{dd}_{e['id']} {{--chip-bg: {bg}; --chip-fg: {fg}; --cat-label: '{GROUP_LABEL.get(e['cat'], e['cat'])}';}}"
            if e.get("charger"):
                sel += f" .st-key-er_{dd}_chg{CAT_KEY[e['cat']]} {{--chip-bg: {bg}; --chip-fg: {fg};}}"
    for p in picks:  # Ctrl+클릭으로 고른 실적들
        sel += (f" .st-key-ent_{p['day']}_{p['id']}:not([data-jsmulti='0']) button {{box-shadow: 0 0 0 2px var(--accent) !important;"
                " background: rgba(217,119,87,0.16) !important;}")
    if clip:  # 복사한 실적: 엑셀처럼 움직이는 점선
        for kd, kid in clip["keys"]:
            sel += f" .st-key-ent_{kd}_{kid} button {{outline: 2px dashed var(--accent); outline-offset: 1px; animation: calAnts .9s linear infinite;}}"
    grid.markdown(f"<style>{sel}</style>", unsafe_allow_html=True)
    head = grid.columns(7)
    for i, w in enumerate(WEEKDAYS):
        cls = " sun" if i == 6 else (" sat" if i == 5 else "")
        head[i].markdown(f"<div class='cal-wk{cls}'>{w}</div>", unsafe_allow_html=True)
    # 카드만 다시 그릴 때(_on_fast) 누른 실적을 찾을 수 있게
    st.session_state["_cal_ents"] = {f"{dd}_{e['id']}": e for dd, v in by_day.items() for e in v}
    cards: dict[str, list] = {}
    for week in weeks:
        cols = grid.columns(7)
        for i, d in enumerate(week):
            if d.month != month.month:
                cols[i].markdown(f"<div class='cal-out'>{d.day}</div>", unsafe_allow_html=True)
                continue
            _day_cell(cols[i], d, by_day.get(d, []), selected=d == day, holiday=d in hol, today=d == today,
                      clip=clip, logs=logs, shown_cats=shown_cats, cards=cards)
    # 실적 줄마다 숨은 카드를 따로 그리면 요소가 몇백 개 늘어 처음 열 때 느려져, 카드 내용만 한 곳에 모아 둠
    st.markdown(f"<div class='cal-state cal-cards' data-cards=\"{html.escape(json.dumps(cards, ensure_ascii=False, separators=(",", ":")))}\"></div>",
                unsafe_allow_html=True)
    card.markdown("<div class='cal-mobile-hint'>날짜를 누르면 그날 실적을 입력할 수 있어요. 충방전기 등의 주말·공휴일 시간은 달력에만 보이고 가동률에는 세지 않아요.</div>",
                  unsafe_allow_html=True)
    card.markdown(_month_agenda(month, by_day), unsafe_allow_html=True)

    if right is not None:
        with right:
            _entry_panel(day, logs, eq, comp, cfg)


def _with_off_days(daily: pd.DataFrame, logs: pd.DataFrame, mode: str) -> pd.DataFrame:
    """'휴무일 제외' 기간 실적(충방전기 등)의 주말·공휴일도 0시간으로 달력 칸에 보이게.

    2026-11-20 사용자: 토요일 칸에 장기 충방전 시험이 안 보여 목록과 달라 보임.
    2026-11-21 사용자: 주말에도 시간은 달력에 보이고 가동률만 빠지게 → 주말 줄의 시간 = 평일 하루 몫과 같게
    (달력 표시용. 가동률(kpi_h)은 expand_daily+day_caps 로 따로 계산해 주말 0 그대로).
    """
    if mode == "start" or logs.empty or daily.empty:
        return daily
    have = set(zip(daily["log_id"], daily["day"].dt.normalize()))
    per_day = daily.groupby("log_id")["hours"].mean().to_dict()  # 평일 하루 몫
    add = []
    for r in logs.itertuples(index=False):
        if db.to_str(getattr(r, "include_holidays", "")) != "N" or pd.isna(r.start_date) or pd.isna(r.end_date):
            continue
        for d in pd.date_range(r.start_date.normalize(), r.end_date.normalize()):
            if (r.id, d) not in have:
                add.append((r.id, r.equip_id, d, float(per_day.get(r.id, 0.0)), 0.0))
    if not add:
        return daily
    extra = pd.DataFrame(add, columns=["log_id", "equip_id", "day", "hours", "fee"])
    return pd.concat([daily, extra], ignore_index=True)


def _month_agenda(month: dt.date, by_day: dict) -> str:
    """휴대폰: 달력 아래 이달 실적 (2026-11-20). 구분별로 접고, 그 안은 장비별로 묶어 길어져도 보기 쉽게.

    시간은 달력 칸과 같은 가동률 계산(kpi_h)의 이달 몫이라 구분 합계가 장비 KPI 현황과 맞음.
    """
    rows: dict = {}
    for d in sorted(by_day):
        if d.month != month.month:
            continue
        for e in by_day[d]:
            k = db.to_str(e["rec"].get("series")) or e["id"]
            r = rows.setdefault(k, {"a": d, "b": d, "h": 0.0, "e": e})
            r["b"] = d
            r["h"] += e.get("kpi_h", e["hours"])
    if not rows:
        return "<div class='cal-agenda'><div class='ag-none'>이달 실적이 없어요.</div></div>"
    e_ = html.escape
    by_cat: dict = {}
    for r in rows.values():
        name = r["e"]["equip"].split(" · ")[0].strip()  # 챔버 이름은 빼고 장비 하나로 묶음
        by_cat.setdefault(r["e"]["cat"], {}).setdefault(name, []).append(r)
    out = []
    for c in CAT_ORDER:
        if c not in by_cat:
            continue
        eqs = by_cat[c]
        recs = [r for v in eqs.values() for r in v]
        fg = CATS[c][1]
        inner = []
        for name, v in sorted(eqs.items(), key=lambda kv: (-sum(r["h"] for r in kv[1]), kv[0])):  # 많이 쓴 장비부터
            v.sort(key=lambda r: (r["a"], r["e"]["company"]))
            lines = []
            for r in v:
                e, a, b = r["e"], r["a"], r["b"]
                when = f"{a.month}/{a.day}" + (f"~{b.month}/{b.day}" if b != a else f" ({WEEKDAYS[a.weekday()]})")
                amount = (f"{e['ch_n']}ch · " if e.get("ch_n") else "") + _hours(r["h"])
                lines.append(f"<div class='ag-r'><span class='ag-d'>{when}</span><span class='ag-c'>{e_(e['company'])}</span>"
                             f"<span class='ag-hr'>{amount}</span></div>")
            inner.append(f"<details class='ag-eq'><summary><b>{e_(name)}</b><span>{len(v)}건 · {_hours(sum(r['h'] for r in v))}</span>"
                         f"</summary>{''.join(lines)}</details>")
        out.append(f"<details class='ag-cat' open><summary style='--c:{fg}'><i></i><b>{GROUP_LABEL.get(c, c)}</b>"
                   f"<span>{len(recs)}건 · {_hours(sum(r['h'] for r in recs))}</span></summary>{''.join(inner)}</details>")
    total = sum(r["h"] for r in rows.values())
    return (f"<div class='cal-agenda'><div class='ag-h'>{month.month}월 실적 {len(rows)}건 · {_hours(total)}"
            f"<small>시간은 가동률 기준 · 장비를 누르면 펼쳐져요</small></div>{''.join(out)}</div>")


def _set_end(key: str, start: dt.date, days: int) -> None:
    st.session_state[key] = start + dt.timedelta(days=days - 1)


def _busy_chambers(logs: pd.DataFrame, s: dt.date, e: dt.date, skip: set,
                   chans: pd.DataFrame | None = None) -> dict[int, dict[int, str]]:
    """s~e 에 다른 실적이 쓰는 챔버 → {채널 번호: 업체명}.

    같은 건물의 같은 챔버(예: MV chamber2)를 충방전기 여러 대가 같이 쓰므로, 다른 충방전기 예약이라도
    챔버 이름이 같으면 그 챔버 채널 전체를 쓰는 중으로 봅니다.
    """
    out: dict[int, dict[int, str]] = {}
    if logs.empty or "chambers" not in logs:
        return out
    same: dict[int, list[int]] = {}
    chs_of: dict[int, list[int]] = {}
    if chans is not None and not chans.empty:
        key = {int(i): (c, ch) for i, c, ch in zip(chans["id"], chans["center"], chans["chamber"]) if ch}
        groups: dict[tuple, list[int]] = {}
        for i, k in key.items():
            groups.setdefault(k, []).append(i)
        same = {i: groups[k] for i, k in key.items()}
        chs_of = {int(i): chg.chamber_chs(c, n) for i, c, n in zip(chans["id"], chans["channels"], chans["ch_count"])}
    hit = logs[(logs["chambers"].map(db.to_str) != "") & (logs["start_date"] <= pd.Timestamp(e))
               & (logs["end_date"] >= pd.Timestamp(s)) & ~logs["id"].isin(skip)]
    for c, part, comp_ in zip(hit["chambers"], hit.get("ch_part", [""] * len(hit)), hit["company"]):
        who = db.to_str(comp_) or "내부"
        for i in db.chamber_ids(c):
            for j in same.get(i, [i]):
                chs = chs_of.get(j, [])
                use = chg.used_of(chg.part_of(part, i), chs) if j == i else set(chs)
                for n in use:
                    out.setdefault(j, {}).setdefault(n, who)
    return out


ALL_CH = "전체"  # 채널 칩 맨 앞 '전체' (누르면 모두 고름 / 다시 누르면 모두 뺌)


def _all_chs(key: str, opts: list, on: bool) -> None:
    st.session_state[key] = ([ALL_CH] + list(opts)) if on and opts else []


def _ch_toggle(key: str, opts: list) -> None:
    new, prev = list(st.session_state.get(key) or []), st.session_state.get(key + "_prev") or []
    nums = [n for n in new if n != ALL_CH]
    if ALL_CH in new and ALL_CH not in prev:
        st.session_state[key] = [ALL_CH] + list(opts)
    elif ALL_CH in prev and ALL_CH not in new:
        st.session_state[key] = []
    else:
        st.session_state[key] = ([ALL_CH] if opts and len(nums) == len(opts) else []) + nums


def _close_panel() -> None:
    st.session_state.cal_open = False
    st.session_state.pop("cal_preset", None)
    st.session_state.pop("cal_pick", None)
    st.session_state.pop("_ep_scrolled", None)


def _new_entry() -> None:
    st.session_state.pop("cal_pick", None)
    st.session_state.pop("cal_lane", None)


def _pick_row(day: dt.date, e: dict) -> None:
    _click_entry(day, e, None, None)


@st.fragment
def _entry_panel(day: dt.date, logs: pd.DataFrame, eq: pd.DataFrame, comp: pd.DataFrame, cfg: dict) -> None:
    """달력 옆 입력 카드: 그날 실적 목록 + 세로로 놓인 입력 칸 (옆으로 넘길 일 없음).

    카드 안에서 장비·업체 등을 고를 때 달력 전체를 다시 그리지 않도록 카드만 따로 다시 그립니다 (fragment).
    달력 모양이 바뀌어야 하는 버튼(닫기·새 실적·목록 선택·삭제·저장)은 st.rerun() 으로 화면 전체를 다시 그립니다.
    """
    st.text_input("fast", key="cal_fast", on_change=_on_fast, label_visibility="collapsed")
    if st.session_state.pop("_cal_full", False):
        st.rerun()  # 카드만으로는 안 되는 경우: 화면 전체
    day = st.session_state.get("cal_day", day)  # 카드만 다시 그릴 때는 고른 날을 여기서 읽음
    st.markdown(f"<style>{_sel_css()}</style>", unsafe_allow_html=True)
    ts = pd.Timestamp(day)
    rows = _day_rows(logs, day)
    period = logs[(logs["start_date"] <= ts) & (logs["end_date"] >= ts)] if not logs.empty else logs
    period = period.drop(rows.index) if not period.empty else period

    pickable = db.pick_ids(eq, day)  # 세부장비가 없는 맨 아래 장비만 (예: 5L 믹서(양극))
    short_of = dict(zip(eq["id"], eq["short"]))
    name_of = dict(zip(eq["id"], eq["name"]))
    eq_id = {**dict(zip(eq["label"], eq["id"])), **dict(zip(eq["short"], eq["id"]))}

    chans = db.load_channels()
    if guest.on():
        chans = chans[pd.to_numeric(chans["equip_id"], errors="coerce").isin(set(eq["id"].astype(int)))]
    chargers = db.charger_ids(eq, chans)
    cat_of = dict(zip(eq["id"].astype(int), (_cat_of(u) for u in eq.get("use", pd.Series([""] * len(eq))))))
    cat_of.update({i: CHARGER_GROUP for i in chargers})  # 충방전기는 '시험(충방전기)'로 따로
    # 2026-11-17 제조: 주장비(라인 전체)도 고를 수 있게, 바로 아래에 그 세부장비들을 '└'로 붙여 보여 줌
    parent_of = {int(i): int(p) for i, p in zip(eq["id"], eq["parent_id"]) if pd.notna(p)} if "parent_id" in eq else {}
    mains: set[int] = set()
    ordered: list[int] = []
    for i in pickable:
        p = parent_of.get(i)
        if p is not None and cat_of.get(p) == "제조" and cat_of.get(i) == "제조" and p in short_of:
            if p not in mains:
                mains.add(p)
                ordered.append(p)
        ordered.append(i)
    pickable = ordered
    sub_of_main = {short_of[i] for i in pickable if parent_of.get(i) in mains}

    def eq_label(o: str) -> str:
        return f"└ {o}" if o in sub_of_main else o
    comp_by_name = {r["name"]: r for r in comp.to_dict("records")}
    staff_opts = db.staff_names(list(rows["created_by"]))
    ver = st.session_state.setdefault("cal_ver", 0)

    pick = st.session_state.get("cal_pick")
    if pick and guest.on() and not guest.can_touch([pick.get("id")]):  # 외부: 팀 실적은 열지 않음 (새 입력으로)
        st.session_state.pop("cal_pick", None)
        pick = None
    orig = {int(r["id"]): r for r in rows.to_dict("records")}
    edit_id = int(pick["id"]) if pick and pick["day"] == day and int(pick["id"]) in orig else None
    series = logs.iloc[0:0]  # 고치는 기간 실적 묶음 (달마다 한 줄)
    if pick and pick["day"] == day and not logs.empty:
        hit = logs[logs["id"] == int(pick["id"])]
        if not hit.empty and per.is_period(hit.iloc[0]):
            series = per.series_rows(logs, int(pick["id"]))
            edit_id = int(series.iloc[0]["id"])
    cur = series.iloc[0].to_dict() if not series.empty else (orig.get(edit_id) if edit_id else None)

    panel = st.container(key="ep_panel")
    # 휴대폰: 칸을 눌러 날짜를 새로 열면 카드로 스크롤 (카드가 늘 열려 있으니 처음 들어올 때는 스크롤하지 않음)
    tok = f"{day}|{st.session_state.get('cal_pv', 0)}"
    if not (st.session_state.get("cal_pick") or st.session_state.get("cal_preset")):
        st.session_state["_ep_scrolled"] = tok
    if st.session_state.get("_ep_scrolled") != tok:
        st.session_state["_ep_scrolled"] = tok
        import streamlit.components.v1 as components
        components.html("<script>/*" + tok + "*/setTimeout(function(){var d=window.parent.document;"
                        "if(window.parent.innerWidth>640)return;var p=d.querySelector('.st-key-ep_panel');"
                        "if(p)p.scrollIntoView({behavior:'smooth',block:'start'});},250);</script>", height=0)
    with panel:
        total = float(rows["hours"].sum()) if not rows.empty else 0
        with st.container(key="ep_head", horizontal=True, vertical_alignment="top"):
            st.markdown(f"<div class='ep-h'><span class='ep-d'>{day.month}월 {day.day}일"
                        f"<em>{WEEKDAYS[day.weekday()]}요일</em></span>"
                        f"<span class='ep-n'>실적 {len(rows)}건 · {_hours(total)}"
                        + (f" · 장기 {len(period)}건" if not period.empty else "") + "</span></div>",
                        unsafe_allow_html=True, width="stretch")
            if st.button("", icon=":material/close:", key="ep_close", help="닫기 (표의 칸을 누르면 다시 열림)"):
                _close_panel()
                st.rerun()
        # 2026-12-11 사용자: 그날 실적·장기 실적 목록은 둘 다 접어서 카드 맨 아래로 (입력 칸·저장이 위)
        form = st.container(key="ep_form")
        msgs = st.container()
        lists = st.container(key="ep_lists", gap="small")
        # 그날 실적 목록 (누르면 아래 칸에서 고침)
        chg_fam = db.charger_family(eq, chans)
        with lists, st.expander(f"이날 실적 {len(rows)}건", expanded=False, key=f"ep_day_{day:%Y%m%d}"), \
                st.container(key="ep_list", gap="small"):
            for r in rows.sort_values("id").to_dict("records"):
                rid = int(r["id"])
                c = _log_cat(r["purpose"], int(r["equip_id"]) in chg_fam)
                e = {"id": rid, "rec": r, "period": "", "equip": name_of.get(r["equip_id"], "?"),
                     "company": db.to_str(r["company"]) or "내부", "hours": float(r["hours"])}
                if st.button(f"{_md(e['equip'])}\n\n{_hours(e['hours'])} · {_md(e['company'])}",
                             key=f"ep_row_{CAT_KEY[c]}_{rid}", width="stretch",
                             disabled=guest.on() and e["company"] == guest.BUSY,
                             type="primary" if rid == edit_id else "secondary"):
                    _pick_row(day, e)
                    st.rerun()
        # 그날 걸쳐 있는 장기(기간) 실적은 한 줄로 접어 둠 (2026-11-20 사용자: 입력이 주가 되게)
        if not period.empty:
            # 2026-11-24 사용자: 기본값은 늘 접힘 (다른 날을 고르면 다시 접힘)
            with lists, st.expander(f"진행 중인 장기 실적 {len(period)}건", expanded=False, key=f"ep_long_{day:%Y%m%d}"):
                with st.container(key="ep_list_long", gap="small"):
                    for r in period.sort_values(["end_date", "id"]).to_dict("records"):
                        rid = int(r["id"])
                        c = _log_cat(r["purpose"], int(r["equip_id"]) in chg_fam)
                        comp_name = db.to_str(r["company"]) or "내부"
                        if st.button(f"{_md(short_of.get(r['equip_id'], '?'))}\n\n"
                                     f"{r['start_date']:%m/%d}~{r['end_date']:%m/%d} · {_md(comp_name)}",
                                     key=f"ep_row_{CAT_KEY[c]}_p{rid}", width="stretch",
                                     disabled=guest.on() and comp_name == guest.BUSY,
                                     type="primary" if not series.empty and rid in set(series["id"].astype(int)) else "secondary"):
                            st.session_state.cal_pick = {"day": day, "id": rid, "rec": r, "period": True,
                                                         "label": f"{short_of.get(r['equip_id'], '?')} · {comp_name}"}
                            st.rerun()

        st.session_state.pop("company_added", None)
        if eq.empty or not staff_opts:
            st.warning("장비와 담당자를 먼저 '정보'에서 등록하세요.")
            return

        last_staff = st.session_state.get("last_staff") or st.session_state.get("me")
        lane = st.session_state.get("cal_lane")
        groups = ["전체"] + [c for c in CARD_GROUPS if any(cat_of.get(i) == c for i in pickable)]
        # 장비표에서 빈칸을 누르면 그 장비(·끌어 고른 기간)가 미리 채워짐 (entry_grid._on_pick)
        pre = st.session_state.get("cal_preset") if cur is None else None
        pre_eq = int(pre["eq"]) if pre and int(pre["eq"]) in short_of else None
        cur_cat = cat_of.get(int(cur["equip_id"])) if cur is not None else cat_of.get(pre_eq)
        want = lane if lane in groups else (cur_cat if cur_cat in groups else "전체")
        eq_opts = [short_of[i] for i in pickable]
        if cur is not None and short_of.get(cur["equip_id"]) not in eq_opts:
            eq_opts.append(short_of.get(cur["equip_id"]))
        if pre_eq is not None and short_of[pre_eq] not in eq_opts:  # 라인 전체 등 목록 밖 장비
            eq_opts.append(short_of[pre_eq])
        comp_opts = list(comp_by_name)
        if cur is not None and db.to_str(cur["company"]) and cur["company"] not in comp_opts:
            comp_opts.append(cur["company"])
        ov, _, content = seed.parse_detail(cur["detail"]) if cur is not None else ("", "", "")
        k = f"{day}_{edit_id or 'new'}_{ver}_{st.session_state.get('cal_pv', 0)}"
        if cur is not None:  # 카드를 연 순간의 값을 기억 → 그 뒤 다른 분이 고치면 저장할 때 알림 (2026-11-24)
            db.opened("usage", [edit_id] + [i for i in series["id"].tolist() if i != edit_id], k)

        def ix(opts, v):
            return opts.index(v) if v in opts else None

        with form:
            is_series = not series.empty
            day_h, day_fee = 8.0, 0.0  # 장기 실적의 이날 시간·수수료 몫 (단기로 열면 이 값으로 시작)
            if is_series:
                dd = expand_daily_raw(series, cfg.get("alloc_mode", "spread"))
                dd = dd[dd["day"] == pd.Timestamp(day)]
                day_h = float(dd["hours"].sum()) if not dd.empty else per.per_day_of(series)
                day_fee = float(dd["fee"].sum()) if not dd.empty else 0.0
            with st.container(horizontal=True, gap="small", key="ep_top", vertical_alignment="center"):
                v_mode = st.segmented_control("입력 방식", ["하루", "기간"], key=f"ep_mode_{k}",
                                              default="기간" if pre and pre.get("mode") == "기간" else "하루",
                                              label_visibility="collapsed",
                                              format_func=lambda m: {"하루": "단기", "기간": "장기"}[m],
                                              help="장기: 며칠~몇 달 계속 도는 시험을 한 번에 입력 (달력에는 매일 표시)") or (
                                                  "하루")
                # 2026-12-11 사용자: 신규·수정 버튼은 없앰 (Ctrl+Z 가 있으니). 있는 실적을 열면 '저장' = 그 실적을 고침
            if len(groups) > 2:  # 시험·제조·분석 중 하나만 골라 목록을 짧게
                with st.container(key="ep_grp"):
                    g = st.segmented_control("장비 구분", groups, default=want, key=f"ep_grp_{k}_{lane}",
                                             format_func=lambda c: GROUP_LABEL.get(c, c),
                                             label_visibility="collapsed") or "전체"
                if g != "전체":
                    keep = short_of.get(cur["equip_id"]) if cur is not None else (short_of.get(pre_eq) if pre_eq else None)
                    in_g = [i for i in pickable if cat_of.get(i) == g]
                    if g == CHARGER_GROUP and not chans.empty:  # 충방전기: 센터를 누르면 그 센터 충방전기만
                        cen_of = {int(e): db.CENTER_SHORT.get(c, c) for e, c in zip(chans["equip_id"], chans["center"])
                                  if pd.notna(e) and c}
                        cens = [c for c in db.CENTERS if c in cen_of.values()]
                        cur_cen = cen_of.get(int(cur["equip_id"])) if cur is not None else None
                        if len(cens) > 1:
                            cen = st.pills("센터", cens, default=cur_cen if cur_cen in cens else None,
                                           key=f"ep_cen_{k}", label_visibility="collapsed")
                            if cen:
                                in_g = [i for i in in_g if cen_of.get(i) == cen]
                    eq_opts = [short_of[i] for i in in_g]
                    if keep and keep not in eq_opts:
                        eq_opts.append(keep)
            v_eq = st.selectbox("장비", eq_opts, index=ix(eq_opts, short_of.get(cur["equip_id"]) if cur is not None
                                                     else (short_of.get(pre_eq) if pre_eq else None)),
                                format_func=eq_label, placeholder="장비 이름을 입력해 찾기", key=f"ep_eq_{k}")
            where = db.path_text(eq, eq_id[v_eq]) if v_eq in eq_id else ""
            if where:  # 어느 주장비 소속인지 작게 (시간은 주장비에 합산)
                st.markdown(f"<div class='ep-path'><span>소속</span>{html.escape(where)}</div>", unsafe_allow_html=True)
            c1, c2 = st.columns(2, gap="small")
            if guest.on():  # 외부 로그인: 다른 업체 이름은 안 보이게, 위탁 업체 하나만 (2026-12-22 사용자)
                g_comp = (db.to_str(cur["company"]) if cur is not None else "") or guest.company()
                v_comp = c1.selectbox("사용 업체", [g_comp] if g_comp else [], index=0 if g_comp else None,
                                      disabled=True, key=f"ep_comp_{k}")
            else:
                v_comp = c1.selectbox("사용 업체", comp_opts,
                                      index=ix(comp_opts, db.to_str(cur["company"])) if cur is not None else None,
                                      placeholder="내부면 비워 두기", key=f"ep_comp_{k}")
            if guest.on():  # 외부 로그인: TP 담당자는 문백 담당으로 고정, 새 업체 등록은 팀이
                g_staff = db.to_str(cur["created_by"]) if cur is not None else guest.STAFF
                v_staff = c2.selectbox("TP 담당자", [g_staff], index=0, disabled=True, key=f"ep_staff_{k}")
            else:
                v_staff = c2.selectbox("TP 담당자", staff_opts,
                                       index=ix(staff_opts, db.to_str(cur["created_by"]) if cur is not None else last_staff),
                                       placeholder="담당자 선택", key=f"ep_staff_{k}")
            if not guest.on() and st.button("새 업체 등록", icon=":material/add:", key="ep_newcomp", type="tertiary"):
                new_company_dialog()
            tp = st.container(horizontal=True, gap="medium", key="ep_tp")  # 넓으면 한 줄, 좁으면 두 줄
            tp1 = tp2 = tp
            v_type = tp1.segmented_control("활용유형", seed.USAGE_TYPES, key=f"ep_type_{k}",
                                          default=db.to_str(cur["usage_type"]) if cur is not None else "외부")
            v_purp = tp2.segmented_control("사용목적", seed.purpose_choices(db.to_str(cur["purpose"]) if cur is not None else ""),
                                          format_func=seed.purpose_label, key=f"ep_purp_{k}",
                                          default=db.to_str(cur["purpose"]) if cur is not None
                                          else LANE_PURPOSE.get(lane, "생산"))
            v_eid = eq_id.get(v_eq)
            chunks: list[dict] = []
            if v_mode == "기간":
                p_start, p_end = per.series_span(series) if is_series else (
                    (pre["start"], pre["end"]) if pre and pre.get("mode") == "기간" else (day, day + dt.timedelta(days=6)))
                c1, c2 = st.columns(2, gap="small")
                v_ps = c1.date_input("시작일", value=p_start, format="YYYY-MM-DD", key=f"ep_ps_{k}")
                if f"ep_pe_{k}" not in st.session_state or st.session_state[f"ep_pe_{k}"] < v_ps:
                    st.session_state[f"ep_pe_{k}"] = max(p_end, v_ps)
                v_pe = c2.date_input("종료일", min_value=v_ps, format="YYYY-MM-DD", key=f"ep_pe_{k}",
                                     help="끝나는 날을 모르면 예상 날짜로 넣고, 나중에 바꾸면 돼요.")
                with st.container(horizontal=True, gap="small", key="ep_quick"):
                    for lab, days in (("+1주", 7), ("+2주", 14), ("+1달", 30), ("+3달", 91), ("+6달", 182)):
                        st.button(lab, key=f"ep_q{days}_{k}", on_click=_set_end, args=(f"ep_pe_{k}", v_ps, days),
                                  type="tertiary")
                c1, c2, c3 = st.columns([1, 1, 1], gap="small", vertical_alignment="bottom")
                v_pd = num_input(c1, "하루 사용시간(h)", f"ep_pd_{k}", per.per_day_of(series) if is_series else 8, 1, 1, 24)
                v_s = num_input(c2, "시료수", f"ep_s_{k}", float(cur["samples"]) if cur is not None else 1, 1, 0)
                v_skip = c3.toggle("주말 빼기", key=f"ep_skip_{k}",
                                   value=not is_series or all(db.to_str(x) == "N" for x in series["include_holidays"]),
                                   help="켜 두면 주말·공휴일을 빼고 평일만 시간에 넣어요.")
                chunks = per.split_period(v_ps, v_pe, v_pd, v_skip) if v_pe >= v_ps else []
                tot = sum(c["hours"] for c in chunks)
                v_h = tot
            else:
                v_ps = v_pe = day
                v_skip = False
            if v_mode == "하루":
                c1, c2 = st.columns(2, gap="small")
                v_h = num_input(c1, "사용시간(h)", f"ep_h_{k}",
                                (day_h if is_series else float(cur["hours"])) if cur is not None else 8, 1, 0, 24)
                v_s = num_input(c2, "시료수", f"ep_s_{k}", float(cur["samples"]) if cur is not None else 1, 1, 0)
            # 충방전기: 챔버 고르기 (그 기간에 이미 쓰는 챔버는 업체명이 붙음)
            v_ch, v_part, busy, picked, all_chs = [], "", {}, {}, {}
            mine = chans[chans["equip_id"] == v_eid] if v_eid is not None and not chans.empty else chans.iloc[0:0]
            if not mine.empty:
                skip_ids = set(series["id"].astype(int)) | ({int(edit_id)} if edit_id else set())
                used = _busy_chambers(logs, v_ps, v_pe, skip_ids, chans)
                ch_ids = [int(i) for i in mine["id"]]
                all_chs = {int(i): chg.chamber_chs(c, n) for i, c, n in zip(mine["id"], mine["channels"], mine["ch_count"])}
                # 챔버 채널이 모두 다른 실적에 잡혀 있으면 '쓰는 중' (업체명), 일부만이면 'n/m 사용'
                busy = {i: next(iter(used[i].values())) for i in ch_ids
                        if i in used and all_chs[i] and set(all_chs[i]) <= set(used[i])}
                part_busy = {i: f"{len(set(used[i]) & set(all_chs[i]))}/{len(all_chs[i])}ch 사용 중"
                             for i in ch_ids if i in used and i not in busy}
                ch_name = {int(i): " · ".join(x for x in (c, f"ch {n}" if n else "") if x) or u
                           for i, c, u, n in zip(mine["id"], mine["chamber"], mine["unit"], mine["channels"])}
                ch_cyc = dict(zip(mine["id"].astype(int), mine["cycler"]))
                # 챔버가 하나여도 여러 개인 충방전기와 똑같이 챔버 칩을 보여 줌 (쓰는 중이면 업체명) — 2026-11-10
                st.markdown("<div class='ep-chlab'>챔버</div>", unsafe_allow_html=True)
                one = ch_ids if len(ch_ids) == 1 and ch_ids[0] not in busy else None  # 하나뿐이고 비어 있으면 미리 골라 둠
                v_ch = st.pills("챔버", ch_ids, selection_mode="multi", key=f"ep_ch_{k}_{v_eid}",
                                default=[i for i in db.chamber_ids(cur.get("chambers")) if i in ch_ids] if cur is not None else one,
                                format_func=lambda i: (ch_name.get(i) or f"#{i}") + (
                                    f" · {busy[i]}" if i in busy else f" · {part_busy[i]}" if i in part_busy else ""),
                                label_visibility="collapsed",
                                help="cycler: " + ", ".join(dict.fromkeys(c for c in ch_cyc.values() if c))) or []
                pill_css = "".join(
                    f'div[class*="st-key-ep_ch_"] [data-testid="stButtonGroup"] button:nth-of-type({n}) '
                    "{background: #FDE8E4 !important; color: #9A3412 !important; border-color: #F2C4B8 !important;}"
                    for n, i in enumerate(ch_ids, start=1) if i in busy and i not in v_ch)
                if pill_css:
                    st.markdown(f"<style>{pill_css}</style>", unsafe_allow_html=True)
                # 고른 챔버마다 채널을 마우스로 (그 챔버에 있는 채널만, 다른 실적이 쓰는 채널은 빠짐)
                picked: dict[int, list[int]] = {}
                for i in v_ch:
                    chs = all_chs.get(i, [])
                    free = [n for n in chs if n not in used.get(i, {})]
                    if not chs:
                        continue
                    was = chg.part_of(cur.get("ch_part"), i) if cur is not None else ""
                    pk = f"ep_cn_{k}_{i}"
                    if pk not in st.session_state:
                        st.session_state[pk] = [n for n in (chg.nums(was) or free) if n in free]
                        if free and len(st.session_state[pk]) == len(free):
                            st.session_state[pk] = [ALL_CH] + st.session_state[pk]
                    elif any(n not in free and n != ALL_CH for n in st.session_state[pk] or []):
                        st.session_state[pk] = [n for n in st.session_state[pk] if n in free or n == ALL_CH]
                    st.session_state[pk + "_prev"] = list(st.session_state[pk] or [])
                    n_on = len([n for n in st.session_state[pk] or [] if n != ALL_CH])
                    with st.container(key=f"ep_cbox_{k}_{i}", horizontal=True, gap="small", vertical_alignment="center"):
                        st.markdown(f"<div class='ep-chlab'>{html.escape(mine.set_index('id')['chamber'].get(i, '') or ch_name.get(i, ''))} 채널 "
                                    f"<b>{n_on}</b>/{len(chs)}</div>", unsafe_allow_html=True)
                        st.space("stretch")
                        st.button("비우기", key=f"ep_cnz_{k}_{i}", type="tertiary", on_click=_all_chs, args=(pk, free, False))
                    picked[i] = [n for n in st.pills(f"채널 {i}", [ALL_CH] + free, selection_mode="multi", key=pk,
                                                     on_change=_ch_toggle, args=(pk, free),
                                                     label_visibility="collapsed") or [] if n != ALL_CH]
                # 2026-12-22: 챔버의 채널을 모두 빼면 그 챔버를 안 쓰는 것으로 (전엔 '채널을 고르세요'로 저장이 막힘)
                if any(picked.get(i) for i in v_ch):
                    v_ch = [i for i in v_ch if picked.get(i) or not all_chs.get(i)]
                    picked = {i: p for i, p in picked.items() if i in v_ch}
                part = {i: chg.fmt(p) for i, p in picked.items() if set(p) != set(all_chs.get(i, []))}
                if len(v_ch) == 1:
                    v_part = part.get(v_ch[0], "")
                else:
                    v_part = "|".join(f"{i}:{p}" for i, p in part.items())
            # 사용료는 시험이 끝난 뒤 따로 매기므로 입력 카드에서는 받지 않음 (고칠 때는 기존 값 그대로 둠)
            v_f = db.to_num(cur["fee"], 0) if cur is not None else 0
            v_ov = st.text_input("지원개요", ov, placeholder="예: 전극 코팅", key=f"ep_ov_{k}")
            v_ct, v_etc = content, (db.to_str(cur["etc"]) if cur is not None else "")  # 지원내용·기타 칸은 없앰 (2026-11-10)

            # 2026-12-09 사용자: 삭제는 맨 위가 아니라 저장 옆에, 두 버튼 같은 크기
            ask = st.session_state.get("cal_delask")
            if cur is not None and ask and st.session_state.get("cal_view_last") == "표":
                # 장비표에는 달력의 '삭제할까요?' 띠가 없어서 카드 안에서 한 번 더 물음
                pressed = False
                st.markdown(f"<div class='ep-delq'>{html.escape(ask['text'])}</div>", unsafe_allow_html=True)
                with st.container(horizontal=True, gap="small", key="ep_btns"):
                    st.button("취소", key="ep_del_no", width="stretch", on_click=_cancel_delete)
                    yes = st.button("삭제", icon=":material/delete:", key="ep_del_yes", width="stretch")
                if yes:  # 지운 뒤 표도 새로 그리게 화면 전체를 다시 그림
                    _do_pending_delete()
                    st.rerun()
            elif cur is not None:
                with st.container(horizontal=True, gap="small", key="ep_btns"):  # 2026-12-11 사용자: 저장 앞, 삭제 뒤
                    pressed = st.button("저장", icon=":material/check:", type="primary", key="ep_save", width="stretch")
                    del_pressed = st.button("삭제", icon=":material/delete:", key="ep_del", width="stretch")
                if del_pressed:
                    if is_series and v_mode == "하루":  # 단기로 연 장기 실적: 저장과 똑같이 이날만
                        st.session_state.cal_delask = {
                            "kind": "cell", "id": int(edit_id), "day": day,
                            "text": f"{day:%m/%d} 하루만 삭제할까요?"}
                    elif is_series:
                        a_, b_ = per.series_span(series)
                        st.session_state.cal_delask = {
                            "kind": "ids", "ids": [int(i) for i in series["id"]],
                            "text": f"{a_:%m/%d}~{b_:%m/%d} 기간 실적({_cut(short_of.get(cur['equip_id'], ''), 16)})을 삭제할까요?"}
                    else:
                        _ask_delete()
                    st.rerun()
            else:
                pressed = st.button("저장", icon=":material/check:", type="primary", key="ep_save", width="stretch")
        as_new = pressed and cur is None
        save = pressed and cur is not None
        edit_was = cur is not None
        if save or as_new:
            if as_new and edit_was:  # 원래 실적은 건드리지 않음
                cur, edit_id, is_series, series = None, None, False, logs.iloc[0:0]
            row = {"장비": v_eq, "업체": v_comp, "담당자": v_staff, "활용유형": v_type, "사용목적": v_purp,
                   "사용시간": v_h, "시료수": v_s, "사용료": v_f, "지원개요": v_ov, "지원내용": v_ct, "기타": v_etc}
            base = ({k_: cur.get(k_) for k_ in db.LOG_FIELDS if k_ in cur} if cur is not None else {})
            base.update(start_date=day, end_date=day, include_holidays="N" if v_skip else "Y",
                        chambers=",".join(str(i) for i in v_ch), ch_part=v_part.strip() if v_ch else "")
            errors = []
            if v_mode == "기간" and not chunks:
                errors.append("기간에 시간을 넣을 날이 없어요. 종료일이나 '주말·공휴일 빼기'를 확인하세요.")
            if not mine.empty and (not v_ch or any(not picked.get(i) for i in v_ch if all_chs.get(i))):
                errors.append("채널을 고르세요.")
            clash = [f"{ch_name.get(i, i)}({busy[i]})" for i in v_ch if i in busy] if not mine.empty else []
            if as_new and edit_was and not mine.empty and not clash:  # 열어 둔 실적의 채널도 겹치면 안 됨
                used_all = _busy_chambers(logs, v_ps, v_pe, set(), chans)
                clash = [f"{ch_name.get(i, i)}({next(iter(used_all[i].values()))})" for i in v_ch
                         if i in used_all and set(picked.get(i) or all_chs.get(i) or []) & set(used_all[i])]
            if clash:
                errors.append("그 기간에 이미 쓰는 채널이에요: " + ", ".join(clash))
            if not v_eq:
                errors.append("장비를 고르세요.")
            if not v_staff:
                errors.append("TP 담당자를 고르세요.")
            if not v_type or not v_purp:
                errors.append("활용유형과 사용목적을 고르세요.")
            rec = _record(row, base, comp_by_name, eq_id, cfg) if not errors else None
            if rec is not None and v_mode == "기간":
                for c in chunks:
                    errors += [e_ for e_ in rules.validate(rec | c) if e_ not in errors]
            elif rec is not None:
                errors += rules.validate(rec)
                same = sum(db.to_num(r["hours"], 0) for rid, r in orig.items()
                           if rid != edit_id and int(r["equip_id"]) == rec["equip_id"])
                if rec["equip_id"] not in chargers and same + db.to_num(rec["hours"], 0) > 24:
                    errors.append(f"이 장비의 하루 사용시간 합계가 {same + rec['hours']:,.0f}h로 24h를 넘습니다.")
            if errors:
                for e_ in errors:
                    msgs.error(e_)
            else:
                with db.undo_group(f"{day:%m/%d} {'수정' if cur is not None else '추가'}"):
                    if is_series and v_mode == "하루":
                        # 2026-12-22 사용자: 장기 실적의 칸을 눌러 고치면 그 칸(그날)만 바뀜.
                        # 장기 실적에서 그날만 빼고, 그날은 새 값의 하루 실적으로 (나머지 날은 복사·붙여넣기로)
                        from views.entry_grid import _cut_plan
                        full = logs.copy()
                        full["end_date"] = full["end_date"].fillna(full["start_date"])
                        upd, add, gone = _cut_plan(full, [{"log": edit_id, "day": day.isoformat()}],
                                                   cfg.get("alloc_mode", "spread"))
                        db.precheck("usage", upd, gone)
                        db.update_logs(upd)
                        db.delete_logs(gone)
                        db.insert_logs(add + [rec | {"start_date": day, "end_date": day, "series": "",
                                                     "fee": day_fee, "fee_log": ""}])
                    elif v_mode == "기간" or is_series:
                        old = series if is_series else (logs[logs["id"] == edit_id] if cur is not None else logs.iloc[0:0])
                        key = (db.to_str(cur.get("series")) if cur is not None else "") or (
                            f"S{db._new_ids(1)[0]}" if len(chunks) > 1 else "")
                        parts = chunks if v_mode == "기간" else [{"start_date": day, "end_date": day, "hours": rec["hours"]}]
                        upd, add, gone = per.plan_changes(old, parts, rec, key if v_mode == "기간" else "")
                        db.precheck("usage", upd, gone)  # 일부만 저장되는 일이 없게 먼저 한 번에 확인
                        db.update_logs(upd)
                        db.insert_logs(add)
                        db.delete_logs(gone)
                    elif cur is not None:
                        db.update_logs({edit_id: rec})
                    else:
                        db.insert_logs([rec])
                st.session_state.last_staff = rec["created_by"]
                st.session_state.cal_ver = ver + 1
                st.session_state.pop("cal_pick", None)
                st.session_state.cal_saved = (f"{day:%m/%d} {_cut(v_eq, 20)} "
                                              + ("고쳤습니다" if cur is not None else "추가했습니다"))
                st.rerun()

