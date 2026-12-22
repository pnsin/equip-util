"""공통 화면 스타일 — 기본 테마 "navy": 남색 메뉴 + 밝은 본문 (2026-11-02 사용자 선택, Power BI형).

앞으로 추가하는 화면도 이 규칙을 기본으로 한다.
- 색은 아래 TOKENS만 쓴다. 화면 코드에 색 값을 직접 쓰지 말고 CSS 변수 var(--이름)이나 이 파일의 상수를 쓴다.
- 본문은 밝게, 색은 '뜻'이 있을 때만 (목표 달성·미달, 경고).
- 글꼴은 Pretendard, 숫자는 같은 폭(tabular) — .streamlit/config.toml 테마와 같은 값.
- 쪽 제목은 page_header, 영역 제목은 section_bar 또는 st.subheader (둘 다 같은 모양).
- 글자 크기 단계: 0.75 · 0.85 · 0.95 · 1.05 · 1.25 · 1.6rem.
"""
from __future__ import annotations

import functools
import hashlib
import html
import os
import re

import streamlit as st
from core.terms import w

SYSTEM_TITLE = "장비 운영 허브"
SYSTEM_TITLE_EN = "EquipHub"
SYSTEM_TAB_TITLE = f"{SYSTEM_TITLE_EN} · {SYSTEM_TITLE}"  # 2026-12-14 노신: 영어 이름을 앞에
TEAM_NAME = "배터리산업팀"

# ------------------------------------------------------------------ 테마 (색 토큰)
# 화면 코드에는 색 값을 직접 쓰지 말고 var(--이름) 이나 T["이름"] 을 쓴다.
# 'st' 는 .streamlit/config.toml [theme] 에 넣는 값 (Streamlit 기본 위젯 색).
THEMES = {
    # battery-app과 같은 다크 관제실형
    "dark": {
        "bg": "#0F141A", "panel": "#151C24", "panel2": "#1A222C", "deep": "#111820",
        "line": "#263140", "line2": "#2E3A49", "ink": "#E3E9EF", "muted": "#8B97A5", "dim": "#5F6B7A",
        "accent": "#2D8FD5", "accent-hi": "#4FB3F0", "accent-bg": "#12263A",
        "ok": "#5CCB93", "ok-bg": "#12301F", "ng": "#FF8A7A", "ng-bg": "#3A1714", "warn": "#F0B35C", "warn-bg": "#33260F",
        "bar-off": "#3A4656", "shadow": "0 24px 60px rgba(0,0,0,.45)", "card-shadow": "none",
        "side": "#0A0E13", "side-line": "#263140", "side-ink": "#E3E9EF", "side-muted": "#8B97A5", "side-dim": "#5F6B7A",
        "side-hover": "#151C24", "side-active": "#1B2633", "side-active-ink": "#4FB3F0",
        "logo": "logo_dark.png", "base": "dark",
    },
    # A. 흰 바탕 카드형 (Looker Studio · Metabase)
    "light": {
        "bg": "#F5F7FA", "panel": "#FFFFFF", "panel2": "#F1F4F8", "deep": "#F8FAFC",
        "line": "#E3E8EF", "line2": "#CBD3DD", "ink": "#1F2937", "muted": "#5B6675", "dim": "#98A2B0",
        "accent": "#1A73E8", "accent-hi": "#1A73E8", "accent-bg": "#E8F0FE",
        "ok": "#188038", "ok-bg": "#E6F4EA", "ng": "#D93025", "ng-bg": "#FCE8E6", "warn": "#B06000", "warn-bg": "#FEF3E0",
        "bar-off": "#C9D1DC", "shadow": "0 12px 40px rgba(31,41,55,.10)", "card-shadow": "0 1px 2px rgba(31,41,55,.06)",
        "side": "#FFFFFF", "side-line": "#E3E8EF", "side-ink": "#1F2937", "side-muted": "#5B6675", "side-dim": "#98A2B0",
        "side-hover": "#F1F4F8", "side-active": "#E8F0FE", "side-active-ink": "#1A73E8",
        "logo": "logo_light.png", "base": "light",
    },
    # B. 남색 메뉴 + 밝은 본문 (Power BI)
    "navy": {
        "bg": "#F2F4F7", "panel": "#FFFFFF", "panel2": "#F3F5F8", "deep": "#F7F8FA",
        "line": "#E1E5EB", "line2": "#C8D0DA", "ink": "#1B2430", "muted": "#5A6474", "dim": "#97A1AE",
        "accent": "#5B6CFF", "accent-hi": "#5B6CFF", "accent-bg": "#EEF0FF",
        "ok": "#1E8E5A", "ok-bg": "#E5F4EC", "ng": "#C9372C", "ng-bg": "#FBE9E7", "warn": "#B5650B", "warn-bg": "#FDF1E2",
        "bar-off": "#C5CDD8", "shadow": "0 12px 40px rgba(17,28,46,.14)", "card-shadow": "0 1px 3px rgba(17,28,46,.08)",
        "side": "#132036", "side-line": "#22324D", "side-ink": "#E4EAF2", "side-muted": "#9DAABD", "side-dim": "#6F7F96",
        "side-hover": "#1B2B45", "side-active": "#25395A", "side-active-ink": "#FFFFFF",
        "logo": "logo_dark.png", "base": "light",
    },
    # C. 따뜻한 회색 리포트형 (Tableau)
    "warm": {
        "bg": "#FAF9F7", "panel": "#FFFFFF", "panel2": "#F4F3F0", "deep": "#F8F7F4",
        "line": "#E7E4DE", "line2": "#D3CFC7", "ink": "#2A2A2A", "muted": "#66625B", "dim": "#A39E95",
        "accent": "#4E79A7", "accent-hi": "#3F6A99", "accent-bg": "#EAF0F6",
        "ok": "#3E8E41", "ok-bg": "#EAF4EA", "ng": "#C8454A", "ng-bg": "#FBEAEA", "warn": "#D87A16", "warn-bg": "#FDF0E1",
        "bar-off": "#D6D1C8", "shadow": "0 12px 40px rgba(42,42,42,.10)", "card-shadow": "none",
        "side": "#F1EFEB", "side-line": "#E2DED6", "side-ink": "#2A2A2A", "side-muted": "#66625B", "side-dim": "#A39E95",
        "side-hover": "#E8E5DF", "side-active": "#E1E8F0", "side-active-ink": "#3F6A99",
        "logo": "logo_light.png", "base": "light",
    },
    # D. 말랑한 업무툴 (2026-11-06 전체 디자인 통일): 흰 메뉴 + 라벤더블루 한 색 + 옅은 그림자
    "soft": {
        "bg": "#F7F8FC", "panel": "#FFFFFF", "panel2": "#F3F4FA", "deep": "#FAFBFE",
        "line": "#E6E9F2", "line2": "#D5DAE6", "ink": "#1E2433", "muted": "#8A94A6", "dim": "#A3AAB9",
        "accent": "#5B6CFF", "accent-hi": "#4B5BEA", "accent-bg": "#EEF0FF",
        "ok": "#219653", "ok-bg": "#E8F5E9", "ng": "#EB5757", "ng-bg": "#FCEAEA", "warn": "#F2994A", "warn-bg": "#FDF4E7",
        "bar-off": "#DDE1EC", "shadow": "0 20px 40px rgba(30,36,51,.08)", "card-shadow": "0 4px 16px rgba(30,36,51,.04)",
        "side": "#FFFFFF", "side-line": "#E6E9F2", "side-ink": "#1E2433", "side-muted": "#6B7385", "side-dim": "#A3AAB9",
        "side-hover": "#F3F4FA", "side-active": "#EEF0FF", "side-active-ink": "#4B5BEA",
        "logo": "logo_light.png", "base": "light",
    },
    # G. 다크 엔터프라이즈 (2026-11-06 사용자 명세서: Stripe/Datadog형)
    "slate": {
        "bg": "#0F172A", "panel": "#1E293B", "panel2": "#26334D", "deep": "#090D16",
        "line": "#64748B", "line2": "#7C8CA3", "ink": "#F8FAFC", "muted": "#B4C0D2", "dim": "#8696AD",
        "accent": "#6366F1", "accent-hi": "#818CF8", "accent-bg": "rgba(99,102,241,.15)",
        "ok": "#10B981", "ok-bg": "rgba(16,185,129,.15)", "ng": "#F87171", "ng-bg": "rgba(248,113,113,.15)", "warn": "#F59E0B", "warn-bg": "rgba(245,158,11,.15)",
        "bar-off": "#334155", "shadow": "0 16px 40px rgba(0,0,0,.45)", "card-shadow": "none",
        "side": "#090D16", "side-line": "#1E293B", "side-ink": "#E2E8F0", "side-muted": "#94A3B8", "side-dim": "#64748B",
        "side-hover": "#131B2B", "side-active": "#1E293B", "side-active-ink": "#F8FAFC",
        "logo": "logo_dark.png", "base": "dark",
    },
    # E. 깔끔형 (2026-11-06 시안): 따뜻한 흰 바탕, 얇은 선, 절제된 색
    "clean": {
        "bg": "#FAF9F7", "panel": "#FFFFFF", "panel2": "#F4F3F0", "deep": "#F7F6F3",
        "line": "#E8E6E1", "line2": "#D9D6CF", "ink": "#1F1E1C", "muted": "#6B6862", "dim": "#A8A49C",
        "accent": "#4F5BD5", "accent-hi": "#3F4BC4", "accent-bg": "#EEEFFB",
        "ok": "#2F8F5B", "ok-bg": "#E8F4EC", "ng": "#C9473F", "ng-bg": "#FAEAE8", "warn": "#B7791F", "warn-bg": "#FBF1E0",
        "bar-off": "#E2DFD9", "shadow": "0 12px 40px rgba(31,30,28,.08)", "card-shadow": "none",
        "side": "#F4F3F0", "side-line": "#E8E6E1", "side-ink": "#1F1E1C", "side-muted": "#6B6862", "side-dim": "#A8A49C",
        "side-hover": "#ECEAE5", "side-active": "#E6E4DE", "side-active-ink": "#1F1E1C",
        "logo": "logo_light.png", "base": "light",
    },
    # F. 깔끔형 어두운 모드 (2026-11-06 시안)
    "clean-dark": {
        "bg": "#262624", "panel": "#30302E", "panel2": "#2B2B29", "deep": "#232321",
        "line": "#3D3D3A", "line2": "#4A4A46", "ink": "#F2F1EC", "muted": "#B5B2AA", "dim": "#85827B",
        "accent": "#8C95FF", "accent-hi": "#A3AAFF", "accent-bg": "#34364F",
        "ok": "#6FCF97", "ok-bg": "#23382B", "ng": "#F08A80", "ng-bg": "#43292A", "warn": "#E8B25C", "warn-bg": "#3F3322",
        "bar-off": "#45453F", "shadow": "0 12px 40px rgba(0,0,0,.4)", "card-shadow": "none",
        "side": "#1F1F1D", "side-line": "#33332F", "side-ink": "#F2F1EC", "side-muted": "#B5B2AA", "side-dim": "#85827B",
        "side-hover": "#2B2B29", "side-active": "#34342F", "side-active-ink": "#F2F1EC",
        "logo": "logo_dark.png", "base": "dark",
    },
    # J. 따뜻한 종이 (2026-11-23 사용자 지시서 'Warm Editorial Light'): 종이색 바탕 · 흰 카드 · 테라코타 + 세이지
    "paper": {
        "bg": "#FAF9F5", "panel": "#FFFFFF", "panel2": "#F2EFE9", "deep": "#F7F5F0",
        "line": "#DCD8CE", "line2": "#CFCAC0", "ink": "#191918", "muted": "#55514A", "dim": "#736F66",
        "accent": "#D97757", "accent-hi": "#C26344", "accent-bg": "#FDF2EE",
        "ok": "#4A6B5D", "ok-bg": "#EBF2EE", "ng": "#C84B31", "ng-bg": "#FBEAE5", "warn": "#9C6B20", "warn-bg": "#FBF3E2",
        "bar-off": "#E0DCD3", "shadow": "0 12px 32px rgba(25,25,24,.08)", "card-shadow": "0 2px 10px rgba(25,25,24,.04)",
        "side": "#F5F3EC", "side-line": "#DCD8CE", "side-ink": "#191918", "side-muted": "#55514A", "side-dim": "#736F66",
        "side-hover": "#EDEAE2", "side-active": "#FDF2EE", "side-active-ink": "#C26344",
        "logo": "logo_light.png", "base": "light",
    },
}
THEME_NAME = os.environ.get("EQUIP_THEME", "paper")
TOKENS = {k: v for k, v in THEMES.get(THEME_NAME, THEMES["dark"]).items() if k not in ("logo", "base")}
T = TOKENS

# 그래프 색 (plotly). 2026-11-23 지시서: 축 글자 #55514A · 가이드선 #E0DCD3 · 테라코타/세이지/웜골드
CHART_FONT = dict(family="Pretendard Variable, Pretendard, Noto Sans KR, Malgun Gothic, sans-serif", color=T["ink"], size=12)
CHART_GRID = "#E0DCD3"
GOLD = "#D4A359"
SERIES = [T["accent"], T["ok"], GOLD, "#8A6F9E", "#B8865B", "#7A9A8C", T["muted"]]

_DIR = os.path.dirname(__file__)
# 로고는 static/ 폴더에서 주소로 불러옴 (브라우저가 한 번 받아 두고 다시 씀).
# 예전처럼 글자(base64)로 넣으면 화면을 다시 그릴 때마다 190KB 를 새로 보내 느려짐 (2026-11-17)
LOGO_PATH = os.path.join(_DIR, "static", THEMES.get(THEME_NAME, THEMES["dark"])["logo"])
FAVICON_PATH = os.path.join(_DIR, "assets", "favicon.png")


@functools.lru_cache(maxsize=4)
def _data_uri(path: str) -> str:
    """static/ 안의 그림 → 앱 주소 (config.toml enableStaticServing). 파일이 바뀌면 주소 끝 숫자가 바뀌어 새로 받음."""
    if not os.path.exists(path):
        return ""
    return f"app/static/{os.path.basename(path)}?v={int(os.path.getmtime(path)) % 100000}"


def favicon():
    return FAVICON_PATH if os.path.exists(FAVICON_PATH) else "📊"


_VARS = ":root { " + " ".join(f"--{k}: {v};" for k, v in TOKENS.items()) + " }"

_CSS = """
<style>
  @import url("https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable.min.css");  /* 조각(dynamic-subset) 말고 전체 파일: config.toml font 참고 */
  __VARS__
  .block-container { padding-top: 3.6rem; padding-bottom: 4rem; max-width: 1600px; }
  .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stMainBlockContainer"] { padding-left: 2.5rem !important; padding-right: 2.5rem !important; }
  /* 접속 화면: 왼쪽 메뉴 칸은 숨김 (메뉴는 접속 전에도 만들어 둬야 접속 뒤 늘 펼쳐진 채로 시작함) */
  .stApp:has(.login-bg, .login-preview-bg) [data-testid="stSidebar"], .stApp:has(.login-bg, .login-preview-bg) [data-testid="stExpandSidebarButton"],
  .stApp:has(.login-bg, .login-preview-bg) [data-testid="stSidebarCollapsedControl"] { display: none !important; }
  [data-testid="stAppViewContainer"], [data-testid="stSidebar"] { font-family: "Pretendard Variable", "Pretendard", "Noto Sans KR", "Malgun Gothic", sans-serif; }
  [data-testid="stAppViewContainer"] { background: var(--bg); }
  footer { visibility: hidden; }
  [data-testid="stHeader"] { background: color-mix(in srgb, var(--bg) 85%, transparent); backdrop-filter: blur(12px); }
  [data-testid="stSidebar"] { background: color-mix(in srgb, var(--side) 85%, transparent); backdrop-filter: blur(12px); border-right: 1px solid var(--side-line); }

  /* ---------- 쪽 머리: 작은 머리글 + 제목 + 표시 + 오른쪽 설명 ---------- */
  .ph { display: flex; align-items: flex-end; justify-content: space-between; gap: .6rem 1.5rem; flex-wrap: wrap;
        padding: 0 0 .8rem 0; margin: 0 0 1.1rem 0; border-bottom: 1px solid var(--line); }
  .ph .eb { font-size: .75rem; font-weight: 600; letter-spacing: .14em; color: var(--muted); margin-bottom: .15rem; }
  .ph .t { display: flex; align-items: center; gap: .7rem; font-size: 1.6rem; font-weight: 700; letter-spacing: -.02em;
        line-height: 1.25; color: var(--ink); }
  .ph .chip { font-size: .75rem; font-weight: 600; letter-spacing: 0; padding: .12rem .65rem; border-radius: 999px;
        color: var(--ac); border: 1px solid color-mix(in srgb, var(--ac) 45%, transparent);
        background: color-mix(in srgb, var(--ac) 14%, transparent); }
  .ph .desc { font-size: .85rem; color: var(--muted); max-width: 560px; line-height: 1.5; word-break: keep-all; text-align: right; }
  @media (max-width: 760px) { .ph .desc { text-align: left; } .ph .t { font-size: 1.35rem; } }

  /* ---------- 영역 제목: st.subheader · section_bar 모두 같은 모양 ---------- */
  [data-testid="stHeading"] h3, .sec-bar { display: flex; align-items: center; gap: .6rem;
        font-size: 1.05rem; font-weight: 700; color: var(--ink) !important; letter-spacing: 0;
        padding: 0 0 .55rem 0; margin: 1.6rem 0 .8rem 0; border-bottom: 1px solid var(--line); }
  [data-testid="stHeading"] h3 * { color: var(--ink) !important; }
  .sec-bar .no { display: inline-flex; align-items: center; justify-content: center; width: 1.5rem; height: 1.5rem;
        border-radius: 4px; background: var(--panel2); border: 1px solid var(--line2); color: var(--accent-hi);
        font-family: "IBM Plex Mono", monospace; font-size: .85rem; font-weight: 600; flex: none; }
  .sec-bar .sub { margin-left: auto; font-size: .85rem; font-weight: 400; color: var(--muted); text-align: right; }
  .sec-bar.first { margin-top: .4rem; }

  /* ---------- 버튼 (크기는 건드리지 않음: 달력 칸 버튼도 같은 primary를 씀) ---------- */
  .stButton button[kind="primary"], .stDownloadButton button[kind="primary"], .stFormSubmitButton button[kind="primary"] {
        background: var(--accent); border-color: var(--accent); color: #FFFFFF !important; font-weight: 600; transition: all 0.25s ease; }
  .stButton button[kind="primary"] p, .stDownloadButton button[kind="primary"] p, .stFormSubmitButton button[kind="primary"] p { color: #FFFFFF !important; }
  .stButton button[kind="primary"]:hover, .stDownloadButton button[kind="primary"]:hover, .stFormSubmitButton button[kind="primary"]:hover {
        background: var(--accent-hi); border-color: var(--accent-hi); transform: translateY(-2px); box-shadow: 0 4px 12px color-mix(in srgb, var(--accent) 30%, transparent); }
  .stButton button[kind="secondary"], .stDownloadButton button[kind="secondary"], .stFormSubmitButton button[kind="secondary"] { transition: all 0.25s ease; }
  .stButton button[kind="secondary"]:hover, .stDownloadButton button[kind="secondary"]:hover, .stFormSubmitButton button[kind="secondary"]:hover { transform: translateY(-2px); box-shadow: 0 4px 12px rgba(30, 36, 51, 0.05); }
  .stButton button[kind="primary"]:disabled, .stDownloadButton button[kind="primary"]:disabled, .stFormSubmitButton button[kind="primary"]:disabled {
        background: var(--panel2); border-color: var(--line2); transform: none; box-shadow: none; }
  .stButton button[kind="primary"]:disabled p { color: var(--dim) !important; }

  /* ---------- 숫자: 같은 폭 ---------- */
  [data-testid="stMetricValue"], [data-testid="stNumberInputContainer"] input, .kpi b { font-variant-numeric: tabular-nums; }

  /* ---------- 지표 카드 (Bento Grid 스타일) ---------- */
  [data-testid="stMetric"] { background: var(--panel); border: 1px solid var(--line); border-radius: 16px; padding: 1.2rem 1.4rem; min-height: 8.4rem; box-sizing: border-box; box-shadow: var(--card-shadow); transition: all 0.25s ease; }
  [data-testid="stMetric"]:hover { transform: translateY(-3px); box-shadow: var(--shadow); border-color: color-mix(in srgb, var(--accent) 30%, var(--line)); }
  [data-testid="stMetricLabel"] { color: var(--muted); font-size: .95rem; font-weight: 500; margin-bottom: 0.2rem; }
  [data-testid="stMetricValue"] { font-size: 1.8rem; font-weight: 700; color: var(--ink); }
  [data-testid="stMetricDelta"] { font-size: .9rem; margin-top: 0.2rem; }

  /* ---------- 테두리 상자 ---------- */
  [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) { border-color: var(--line); }
  .stTabs [data-baseweb="tab-list"] { gap: .4rem; border-bottom: 1px solid var(--line); }
  .stTabs [data-baseweb="tab"] p { font-size: .95rem; font-weight: 600; }
  [data-testid="stExpander"] details { border-color: var(--line); background: var(--panel); }
  [data-testid="stExpander"] summary p { font-weight: 600; }
  [data-testid="stCaptionContainer"] { color: var(--muted); }

  /* ---------- 표 (DataFrame & DataEditor) 외곽선 및 테두리 시인성 강화 ---------- */
  [data-testid="stDataFrame"], [data-testid="stDataEditor"] {
    border: 1px solid #CBD3E1 !important;
    border-radius: 12px !important;
    overflow: hidden !important;
    box-shadow: 0 4px 16px rgba(30, 45, 80, 0.05) !important;
    background: #FFFFFF !important;
  }
  
  /* ---------- 빈 화면 안내 ---------- */
  .empty { border: 1px dashed var(--line2); border-radius: 6px; background: var(--panel); padding: 1.6rem 1.4rem; text-align: center; margin: .4rem 0 1rem 0; }
  .empty .ic { font-size: 1.6rem; color: var(--dim); line-height: 1; margin-bottom: .5rem; }
  .empty .h { font-size: 1.05rem; font-weight: 700; color: var(--ink); margin-bottom: .3rem; }
  .empty .b { font-size: .85rem; color: var(--muted); line-height: 1.6; word-break: keep-all; }
  .soon { max-width: 460px; margin: 3rem auto 2rem auto; text-align: center; background: var(--panel); border: 1px solid var(--line); border-radius: 22px; box-shadow: var(--card-shadow); padding: 2.4rem 1.6rem 2rem 1.6rem; }
  .soon-ic { width: 84px; height: 84px; margin: 0 auto 1rem auto; border-radius: 50%; background: var(--accent-bg); display: flex; align-items: center; justify-content: center; font-size: 2.4rem; animation: soon-bob 2.6s ease-in-out infinite; }
  .soon-tag { display: inline-block; font-size: .72rem; font-weight: 700; letter-spacing: .08em; color: var(--accent); background: var(--accent-bg); border-radius: 999px; padding: .18rem .7rem; margin-bottom: .7rem; }
  .soon-h { font-size: 1.2rem; font-weight: 700; color: var(--ink); margin-bottom: .35rem; }
  .soon-b { font-size: .88rem; color: var(--muted); line-height: 1.6; word-break: keep-all; }
  .soon-dots { margin-top: 1.1rem; display: flex; gap: .4rem; justify-content: center; }
  .soon-dots i { width: 7px; height: 7px; border-radius: 50%; background: var(--line2); animation: soon-dot 1.4s ease-in-out infinite; }
  .soon-dots i:nth-child(2) { animation-delay: .2s; } .soon-dots i:nth-child(3) { animation-delay: .4s; }
  @keyframes soon-bob { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-5px); } }
  @keyframes soon-dot { 0%, 100% { background: var(--line2); } 50% { background: var(--accent); } }

  /* ---------- 안내 한 줄 (회색 띠) ---------- */
  .note { font-size: .85rem; color: var(--muted); background: var(--panel); border: 1px solid var(--line); border-left: 3px solid var(--line2);
        border-radius: 4px; padding: .5rem .8rem; margin: 0 0 .8rem 0; line-height: 1.6; word-break: keep-all; }
  .note b { color: var(--ink); font-weight: 600; }

  /* ---------- 목표 진행 막대 ---------- */
  .goal { background: var(--panel); border: 1px solid var(--line); border-radius: 4px; padding: .7rem .9rem .8rem .9rem; margin: .6rem 0 .4rem 0; }
  .goal .row { display: flex; justify-content: space-between; align-items: baseline; gap: 1rem; flex-wrap: wrap; font-size: .85rem; color: var(--muted); }
  .goal .row b { color: var(--ink); font-weight: 600; }
  .goal .bar { position: relative; height: 8px; border-radius: 999px; background: var(--deep); border: 1px solid var(--line); margin-top: .5rem; overflow: hidden; }
  .goal .bar > i { position: absolute; left: 0; top: 0; bottom: 0; border-radius: 999px; background: var(--c); }

  /* ---------- 왼쪽 메뉴 ---------- */
  [data-testid="stSidebar"] { background: var(--side); border-right: 1px solid var(--side-line); }
  section[data-testid="stSidebar"] { width: 260px !important; min-width: 260px !important; max-width: 260px !important; }
  [data-testid="stSidebarHeader"] { height: 2.2rem; min-height: 0; padding-bottom: 0; }
  [data-testid="stSidebarUserContent"] { padding-top: 0; }
  [data-testid="stSidebar"] .brand { padding: 0 0 .9rem 0; margin: 0 0 .2rem 0; border-bottom: 1px solid var(--side-line); }
  [data-testid="stSidebar"] .brand img { width: 140px; display: block; margin: 0 0 .7rem 0; }
  [data-testid="stSidebar"] .brand-title { font-size: 1.05rem; font-weight: 700; color: var(--side-ink); line-height: 1.3; margin: 0; white-space: nowrap; letter-spacing: -.01em; }
  [data-testid="stSidebar"] .brand-sub { font-size: .75rem; color: var(--side-muted); margin: .2rem 0 0 0; }
  [data-testid="stSidebar"] .nav-group { font-size: .75rem; font-weight: 600; letter-spacing: .12em; color: var(--side-dim); margin: 1rem 0 .2rem 0; padding: 0 .6rem; }
  [data-testid="stSidebar"] [data-testid="stElementContainer"]:has([data-testid="stPageLink"]) { margin-bottom: -0.85rem; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a { padding: .38rem .6rem; border-radius: 4px; margin: 0; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover { background: var(--side-hover); }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a span { font-size: .95rem; color: var(--side-ink); display: flex; align-items: center; gap: .6rem; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a span::before { content: ""; width: 7px; height: 7px; border-radius: 50%; background: var(--side-dim); flex: none; opacity: .6; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"],
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] { background: var(--side-active); }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] span,
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] span { color: var(--side-active-ink); font-weight: 600; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] span::before,
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] span::before { background: var(--side-active-ink); opacity: 1; }
  [data-testid="stSidebar"] .side-foot { font-size: .75rem; color: var(--side-dim); line-height: 1.6; margin-top: .2rem; }
  [data-testid="stSidebar"] .side-foot .dot { display: inline-block; width: 7px; height: 7px; border-radius: 50%; background: var(--ok); margin-right: .4rem; }
  [data-testid="stSidebar"] .side-foot .dot.off { background: var(--warn); }
  [data-testid="stSidebar"] .stButton button { color: var(--side-muted); border-color: var(--side-line); background: transparent; }
  [data-testid="stSidebar"] .stButton button p { color: var(--side-muted); }
  [data-testid="stSidebar"] hr { border-color: var(--side-line); }
  [data-testid="stSidebar"] .stButton button:hover, [data-testid="stSidebar"] .stButton button:hover p { color: var(--side-ink); border-color: var(--side-dim); }

  /* ---------- 연도 고르는 칸: 글자는 가운데 (사용자 2026-12-10) ---------- */
  [class*="st-key-"][class*="_year"] [data-testid="stSelectbox"] input { text-align: center; padding-left: 1.6rem; }

  /* ---------- 되돌리기 띠 ---------- */
  .st-key-undo_bar { background: var(--accent-bg); border: 1px solid color-mix(in srgb, var(--accent) 30%, transparent);
        border-radius: 6px; padding: .35rem .5rem .35rem .9rem; margin: 0 0 .8rem 0; }
  .st-key-undo_bar .undo-txt { font-size: .9rem; color: var(--ink); }
  .st-key-undo_bar [data-testid="stElementContainer"]:has(.undo-txt) { flex: 1; }
  [data-testid="stSidebar"] .stButton button[kind="tertiary"] { border: none; min-height: 0; padding: 0; margin-left: auto; display: block; }
  [data-testid="stSidebar"] .stButton button[kind="tertiary"] p { font-size: .8rem; text-decoration: underline; }

  /* ---------- 도움말 팝업 ---------- */
  [data-testid="stTooltipContent"] { font-size: .9rem; line-height: 1.55; max-width: 520px; }

  /* ---------- 접속 화면 (3번: 대시보드 블러 프리뷰 스타일) ---------- */
  .login-gap { height: 13vh; }
  .stApp:has(.login-preview-bg) [data-testid="stHeader"],
  .stApp:has(.login-bg, .login-preview-bg) [data-testid="stHeader"] { background: transparent; backdrop-filter: none; }
  
  .login-preview-bg {
    position: fixed; inset: 0; z-index: 0; pointer-events: none; overflow: hidden;
    background: #F2EFE9 center / cover no-repeat;
  }
  @media (max-width: 640px) { .login-preview-bg { background-position: 88% center; } }
  /* 카드 (Center Glass Card) */
  .st-key-login_card {
    position: relative; z-index: 10; max-width: 430px; margin: 0 auto; overflow: visible;
    background: rgba(255, 255, 255, 0.90);
    border: 1px solid rgba(255, 255, 255, 0.95);
    border-radius: 28px;
    padding: 38px 40px 35px 40px;
    box-shadow: 0 24px 60px rgba(24, 34, 64, 0.12), 0 2px 8px rgba(0,0,0,0.04);
  }

  /* 로고: 카드 왼쪽 위 모서리에 작게 (2026-12-11 노신: 가운데 큰 로고가 부담스럽다고 함) */

  /* 2026-12-14 노신 B안: 접속 화면도 EquipHub 크게 + 장비 운영 허브 작게 */
  .login-head .t.en-big { font-size: 2.1rem; letter-spacing: -.03em; margin-bottom: .15rem; }
  .login-head img.brand-word { display: block; width: 300px; max-width: 100%; height: auto; margin: 0 auto 1.1rem auto; }
  .login-head .sub { font-size: .82rem; font-weight: 500; color: #8A857C; margin: 0 0 1.15rem 0; line-height: 1.2; }
  .login-logo-wrap { display: flex; justify-content: center; margin: 8px 0 0 0; }
  .login-logo-center { display: block; width: 150px; transform: translateX(-8px); }
  .st-key-login_card [data-testid="stElementContainer"]:has(.login-hint) { margin: -10px 0 -2px 0; }
  .login-hint { font-size: .8rem; color: #8A857C; text-align: center; margin: 0; line-height: 1.2; font-weight: 500; word-break: keep-all; }
  .login-head { text-align: center; }
  .login-head .t { font-size: 1.75rem; font-weight: 700; color: var(--ink); letter-spacing: -.045em; line-height: 1.3; margin: 0 0 .5rem 0; }
  .login-head .d { font-size: 0.95rem; color: #6B7385; margin: 0 0 2rem 0; font-weight: 500; word-break: keep-all; }
  .st-key-login_card [data-testid="stForm"] { border: none; padding: 0; }
  .st-key-login_card [data-testid="stTextInputRootElement"] { border-radius: 12px; min-height: 3.4rem; background: #FFFFFF;
        border: 1px solid #D5DAE6; transition: box-shadow .2s, border-color .2s; }
  .st-key-login_card [data-testid="stTextInputRootElement"]:focus-within { border-color: var(--accent); background: #fff; box-shadow: 0 0 0 4px var(--accent-bg); }
  .st-key-login_card [data-testid="stTextInputRootElement"] > div, .st-key-login_card [data-testid="stTextInputRootElement"] input { background: transparent; }
  .st-key-login_card [data-testid="stTextInputRootElement"] input { font-size: 1.05rem; }
  .st-key-login_card [data-testid="stTextInputRootElement"] [data-testid="stTextInputIcon"],
  .st-key-login_card [data-testid="stTextInputRootElement"] span[data-testid="stIconMaterial"] { color: #55514A; font-size: 1.2rem; }
  .st-key-login_card [data-testid="stFormSubmitButton"], .st-key-login_card [data-testid="stFormSubmitButton"] button { width: 100%; }
  .st-key-login_card [data-testid="stFormSubmitButton"] button { min-height: 3.4rem; border-radius: 12px; border: none;
        background: var(--accent); box-shadow: 0 4px 12px color-mix(in srgb, var(--accent) 30%, transparent); transition: all .2s ease; margin-top: 0.5rem; }
  .st-key-login_card [data-testid="stFormSubmitButton"] button:hover { transform: translateY(-2px); background: var(--accent-hi); box-shadow: 0 8px 20px color-mix(in srgb, var(--accent) 40%, transparent); }
  .st-key-login_card [data-testid="stFormSubmitButton"] button p { font-size: 1.1rem; font-weight: 700; color: #FFFFFF; }
  .st-key-login_card [data-testid="InputInstructions"] { display: none; }
  .login-foot { text-align: center; margin-top: calc(1.5rem - 16px); }
  .login-foot span { display: inline-flex; align-items: center; justify-content: center; gap: 6px; font-size: .85rem; color: var(--ok); font-weight: 600;
        background: var(--ok-bg); padding: .4rem 1rem; border-radius: 99px; }
  .login-foot svg { width: 14px; height: 14px; }
  .login-err { font-size: .9rem; color: var(--ng); background: var(--ng-bg); border-radius: 12px; font-weight: 500;
        padding: .8rem 1rem; margin: 0; text-align: center; word-break: keep-all; }
  @media (max-width: 760px) {
    .st-key-login_card { margin: 0 20px; }
    .login-head .t { font-size: 1.5rem; }
  }
  /* 휴대폰 접속 화면 (2026-11-20): 카드를 작게, 화면 가운데에 */
  @media (max-width: 640px) {
    .stApp:has(.login-preview-bg) [data-testid="stMainBlockContainer"] {
      padding: 0 24px 72px !important; min-height: 100svh; display: flex; flex-direction: column; }
    .stApp:has(.login-preview-bg) [data-testid="stMainBlockContainer"] > [data-testid="stVerticalBlock"] { justify-content: center; }
    .login-gap { display: none; }
    .st-key-login_card { box-sizing: border-box; width: 100%; max-width: 330px; margin: 0 auto !important;
      padding: 26px 22px 29px; border-radius: 22px; }
    .login-logo-wrap { margin: 4px 0 0 0; }
    .login-logo-center { width: 124px; transform: translateX(-7px); }
    .login-hint { font-size: .74rem; }
    .st-key-login_card [data-testid="stElementContainer"]:has(.login-hint) { margin: -7px 0 1px 0; }
    .login-head .t { font-size: 1.3rem; margin-bottom: .4rem; }
    .login-head .d { font-size: .82rem; margin-bottom: 1.2rem; }
    .st-key-login_card [data-testid="stTextInputRootElement"] { min-height: 2.8rem; border-radius: 10px; }
    .st-key-login_card [data-testid="stTextInputRootElement"] input { font-size: 1rem; }
    .st-key-login_card [data-testid="stFormSubmitButton"] button { min-height: 2.8rem; border-radius: 10px; }
    .st-key-login_card [data-testid="stFormSubmitButton"] button p { font-size: 1rem; }
    .login-foot { margin-top: calc(1rem - 8px); }
    .login-foot span { font-size: .72rem; padding: .3rem .8rem; }
    .login-foot svg { width: 12px; height: 12px; }
  }
  /* 견적서 (2026-11-04) */
  .q-tile { background: var(--panel); border-radius: 14px; box-shadow: var(--card-shadow); padding: .8rem 1rem; margin-bottom: .6rem; }
  [data-testid="stElementContainer"]:has([data-testid="stPlotlyChart"]) [data-testid="stElementToolbar"] { display: none !important; }
  .q-tile, .eq-info div, .cs-stat { text-align: center; align-items: center; }
  .q-tile b { display: block; font-size: 1.6rem; line-height: 1.2; }
  .q-tile span { font-size: .85rem; color: var(--muted); }
  .q-inline { display: inline-block; min-width: 9rem; margin-right: .6rem; }
  .q-sub { font-weight: 700; font-size: 1.05rem; margin: .1rem 0 .4rem 0; }
  /* 묶음 이름표: 줄 왼쪽의 가는 세로 띠 (칸 너비를 거의 안 씀) */
  /* 묶음 이름표: 줄 왼쪽의 가는 세로 띠 (2026-12-01 노신) */
  .q-grp { writing-mode: vertical-rl; text-orientation: upright; white-space: nowrap; font-size: .64rem; font-weight: 700;
           line-height: 1.1; letter-spacing: 0; color: var(--accent, #D97757); text-align: center;
           background: color-mix(in srgb, var(--accent, #D97757) 9%, transparent); border-radius: 6px;
           padding: .35rem .22rem; margin: 0 auto; width: max-content; overflow: visible; }
  .q-grp .tcy { text-combine-upright: all; }
  /* 견적서 위 칸: 높이 줄임, 넓은 화면에선 오른쪽 합계 상자 + 발급 버튼과 높이 맞춤 (2026-12-01) */
  .st-key-q_head [data-testid="stVerticalBlock"] { gap: .55rem; }
  .st-key-q_head [data-testid="stWidgetLabel"] { margin-bottom: .1rem; min-height: 1.1rem; }
  .st-key-q_head [data-testid="stWidgetLabel"] p { font-size: .82rem; }
  @media (min-width: 900px) { .st-key-q_head { min-height: 294px; justify-content: space-evenly; } }
  @media (max-width: 640px) { .q-grp { writing-mode: horizontal-tb; min-height: 0; margin: .4rem 0 0 0; padding: .2rem .5rem; display: inline-block; } }
  .q-total { background: var(--panel); border-radius: 14px; box-shadow: var(--card-shadow); padding: 1.3rem 1.5rem; margin-bottom: .9rem; }
  .q-tr { display: flex; justify-content: space-between; font-size: 1rem; color: var(--muted); padding: .38rem 0; }
  .q-tr b { color: var(--ink); font-weight: 600; font-variant-numeric: tabular-nums; }
  .q-big { display: flex; justify-content: space-between; align-items: baseline; border-top: 1px solid var(--line); margin-top: .8rem; padding-top: 1rem; }
  .q-big span { font-size: 1rem; color: var(--muted); }
  .q-big b { font-size: 2.1rem; font-weight: 700; font-variant-numeric: tabular-nums; }
  /* ---------- 공통 모양 (2026-11-06): 카드 16px · 버튼/입력 10px · 칩 999px · 숫자 고정폭 ---------- */
  [data-testid="stAppViewContainer"], [data-testid="stSidebar"] { font-feature-settings: "tnum"; letter-spacing: -.01em; }
  .stButton button, .stDownloadButton button, .stFormSubmitButton button, [data-baseweb="input"], [data-baseweb="select"] > div,
  [data-baseweb="textarea"], [data-testid="stDateInput"] > div > div { border-radius: 10px !important; }
  [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) , [data-testid="stExpander"] details,
  [data-testid="stDataFrame"], [data-testid="stMetric"] { border-radius: 16px; }
  /* ---------- 색감 (2026-11-06): 라벤더→핑크 파스텔 + 그라데이션 포인트 ---------- */
  .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stAppViewContainer"] {
        background: radial-gradient(1200px 500px at 85% -10%, #EDEBFF 0%, transparent 60%),
                    radial-gradient(900px 420px at 10% 0%, #FDEFF6 0%, transparent 55%), var(--bg); }
  [data-testid="stHeader"] { background: transparent; backdrop-filter: none; }
  [data-testid="stSidebar"] { background: linear-gradient(180deg, #F3F1FF 0%, #F8F4FF 55%, #FDF3F8 100%); border-right: 1px solid #E9E5FA; }
  [data-testid="stSidebar"] .nav-group { color: #8B7FD9; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a { border-radius: 10px; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a span::before { background: #B9B1F5; opacity: 1; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover { background: rgba(255,255,255,.7); }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"],
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] { background: #FFFFFF; box-shadow: 0 2px 8px rgba(91,108,255,.14); }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] span::before,
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] span::before { background: linear-gradient(135deg, #D97757, #B36BFF); }
  [data-testid="stSidebar"] .brand { border-bottom-color: #E4DFFA; }
  .ph { border-bottom: 0; position: relative; }
  .ph::after { content: ""; position: absolute; left: 0; bottom: 0; width: 56px; height: 4px; border-radius: 99px;
        background: linear-gradient(90deg, #D97757, #B36BFF, #FF8FB8); }
  .ph .eb { color: #8B7FD9; }
  [data-testid="stHeading"] h3, .sec-bar { border-bottom: 0; }
  [data-testid="stHeading"] h3::before, .sec-bar::before { content: ""; width: 4px; height: 1.05em; border-radius: 99px; flex: none;
        background: linear-gradient(180deg, #D97757, #B36BFF); }
  .stButton button[kind="primary"], .stDownloadButton button[kind="primary"], .stFormSubmitButton button[kind="primary"] {
        background: linear-gradient(135deg, #D97757 0%, #8B6CFF 100%) !important; border: 0 !important; box-shadow: 0 4px 12px rgba(91,108,255,.25); }
  .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {
        background: #FFFFFF; border-color: #ECEAF8 !important; box-shadow: 0 2px 10px rgba(91,108,255,.06); }
  [data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] { background: #FBFAFF !important; }
  [data-testid="stDataFrame"] { box-shadow: 0 1px 6px rgba(91,108,255,.05); }
  /* 메뉴 아이콘: 묶음 색 둥근 타일 */
  [data-testid="stSidebar"] [data-testid="stPageLink"] a span::before { display: none; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a { padding: .3rem .5rem; gap: .65rem; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a [data-testid="stIconMaterial"] {
        width: 28px; height: 28px; border-radius: 9px; display: inline-flex; align-items: center; justify-content: center;
        font-size: 17px; color: var(--nc, #D97757) !important; background: var(--nb, #E9EBFF); flex: none; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] [data-testid="stIconMaterial"],
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] [data-testid="stIconMaterial"] {
        color: #FFFFFF !important; background: var(--nc, #D97757); box-shadow: 0 3px 8px color-mix(in srgb, var(--nc, #D97757) 35%, transparent); }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] span,
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] span { color: var(--side-ink); font-weight: 700; }
  [data-testid="stSidebar"] [data-testid="stElementContainer"]:has([data-testid="stPageLink"]) { margin-bottom: -0.95rem; }
  /* 로고와 시스템 이름 분리 · 묶음 구분 · 글자 진하게 */
  [data-testid="stSidebar"] .brand { border-bottom: 0; padding: 0 0 .4rem 0; }
  [data-testid="stSidebar"] .brand img { width: 128px; margin: .2rem 0 1.1rem .3rem; }
  [data-testid="stSidebar"] .brand-card { display: flex; align-items: center; gap: .6rem; padding: .65rem .75rem; border-radius: 14px;
        background: #FFFFFF; box-shadow: 0 2px 10px rgba(91,108,255,.10); border: 1px solid #ECE8FB; }
  [data-testid="stSidebar"] .brand-ic { width: 30px; height: 30px; border-radius: 10px; flex: none; display: inline-flex;
        align-items: center; justify-content: center; background: linear-gradient(135deg, #D97757, #B36BFF); color: #fff; }
  [data-testid="stSidebar"] .brand-ic span { font-family: "Material Symbols Rounded"; font-size: 18px; line-height: 1; }
  [data-testid="stSidebar"] .brand-title { font-size: 1.02rem; font-weight: 800; color: #1E2433; margin: 0; }
  [data-testid="stSidebar"] .nav-group { font-size: .72rem; font-weight: 700; letter-spacing: .08em; color: #7D72C9;
        margin: 1.05rem 0 .45rem 0; padding: .85rem .5rem 0; border-top: 1px dashed #DDD6F6; }
  [data-testid="stSidebar"] .brand + div .nav-group, [data-testid="stSidebar"] [data-testid="stElementContainer"]:has(.brand) + [data-testid="stElementContainer"] .nav-group { border-top: 0; padding-top: .3rem; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a span { color: #2B3245 !important; font-weight: 500; font-size: .95rem; }
</style>
""".replace("__VARS__", _VARS)


# 깔끔형(clean·clean-dark): 파스텔·그라데이션을 걷어 내고 바탕·선·글자만으로 정리
_CLEAN_CSS = """<style>
[data-testid="stFileUploaderDropzone"]{flex-direction:column;gap:6px;padding:0;background:transparent;border:none;border-radius:10px}
[data-testid="stFileUploaderDropzoneInstructions"]{display:none}
[data-testid="stFileUploaderDropzone"] button{width:100%}
[data-testid="stPopoverBody"] [data-testid="stFileUploader"] section{min-height:0;margin:0}
[data-testid="stPopoverBody"] [data-testid="stFileUploader"]{margin-bottom:0}
[data-testid="stPopoverBody"]:has([data-testid="stFileUploader"]){min-width:400px}
[data-testid="stPopoverBody"] button p{white-space:nowrap}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p{font-size:0}
[data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after{content:"파일 선택";font-size:14px}
[data-testid="stPopoverBody"] [data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after{content:"엑셀 선택"}
[class*="st-key-xlb_"] [data-testid="stFileUploaderDropzone"] button [data-testid="stMarkdownContainer"] p::after{content:"올리기";font-weight:600}
[class*="st-key-xlb_"] button{height:40px;min-height:40px;border-radius:10px}
[class*="st-key-xlb_"] .stDownloadButton button p{font-weight:600;font-size:14px}
[data-testid="stPopoverBody"]:has([class*="st-key-xlb_"]){min-width:320px}
[class*="st-key-xlb_"] [data-testid="stHorizontalBlock"]{flex-wrap:nowrap !important}
[class*="st-key-xlb_"] [data-testid="stColumn"]{flex:1 1 0 !important;width:auto !important;min-width:0 !important}
[class*="st-key-xlb_"] [data-testid="stElementContainer"],[class*="st-key-xlb_"] [data-testid="stFileUploader"],[class*="st-key-xlb_"] [data-testid="stFileUploaderDropzone"],[class*="st-key-xlb_"] .stDownloadButton{width:100% !important;min-width:0 !important;max-width:none !important}

  .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stAppViewContainer"] { background: var(--bg) !important; }
  [data-testid="stSidebar"] { background: var(--side) !important; border-right: 1px solid var(--side-line) !important; backdrop-filter: none !important; }
  [data-testid="stSidebar"] .nav-group { color: var(--side-dim) !important; border-top: 0 !important; letter-spacing: .04em; }
  [data-testid="stSidebar"] .brand-card { background: transparent !important; box-shadow: none !important; border: 0 !important; padding: .2rem .3rem !important; }
  [data-testid="stSidebar"] .brand-ic { background: var(--ink) !important; color: var(--bg) !important; }
  [data-testid="stSidebar"] .brand-title { color: var(--side-ink) !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a span { color: var(--side-ink) !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a [data-testid="stIconMaterial"] { background: transparent !important; color: var(--side-muted) !important; width: 22px !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"], [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] { background: var(--side-active) !important; box-shadow: none !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] [data-testid="stIconMaterial"], [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] [data-testid="stIconMaterial"] { color: var(--side-ink) !important; box-shadow: none !important; background: transparent !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover { background: var(--side-hover) !important; }
  .ph::after { display: none; } .ph .eb { color: var(--muted) !important; }
  [data-testid="stHeading"] h3::before, .sec-bar::before { display: none; }
  .stButton button[kind="primary"], .stDownloadButton button[kind="primary"], .stFormSubmitButton button[kind="primary"] { background: var(--ink) !important; color: var(--bg) !important; box-shadow: none !important; }
  .stButton button[kind="primary"] p, .stDownloadButton button[kind="primary"] p, .stFormSubmitButton button[kind="primary"] p { color: var(--bg) !important; }
  .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) { background: var(--panel) !important; border-color: var(--line) !important; box-shadow: none !important; }
  [data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] { background: var(--panel) !important; }
  .dst.big { background: var(--panel2) !important; box-shadow: none !important; border: 1px solid var(--line) !important; }
  .dst.big * { color: var(--ink) !important; }
</style>"""


# 배치·크기 규칙 (2026-11-06 다크로 시작). 2026-11-23 색은 따뜻한 종이(paper): 카드 #FFFFFF · 선 #DCD8CE · 테라코타 #D97757 · 세이지 #4A6B5D
_SLATE_CSS = """<style>
  .block-container { max-width: 1600px !important; }
  .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stMainBlockContainer"] { padding: 2rem 2.5rem 4rem !important; }
  /* 2026-11-20 휴대폰: 양옆 여백을 줄여 화면을 넓게 */
  @media (max-width: 640px) {
    .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stMainBlockContainer"] { padding: 3.2rem .85rem 3rem !important; }
    /* 숫자 카드(metric)만 나란한 줄은 한 줄에 2개씩 */
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"]) {
      flex-wrap: wrap !important; gap: .5rem !important; }
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(3) [data-testid="stMetric"]) > [data-testid="stColumn"] {
      flex: 0 0 calc(50% - .25rem) !important; min-width: calc(50% - .25rem) !important; max-width: calc(50% - .25rem) !important; width: auto !important; }
    [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"]:nth-child(3):last-child [data-testid="stMetric"]) > [data-testid="stColumn"] {
      flex: 0 0 calc(33.33% - .34rem) !important; min-width: calc(33.33% - .34rem) !important; max-width: calc(33.33% - .34rem) !important; }
    /* 2026-11-21 사용자: 네모칸 크기는 다 같게 (변화량 줄이 있는 칸만 커지거나 마지막 칸만 넓어지지 않게) */
    [data-testid="stMetric"] { min-height: 0 !important; height: 8rem !important; display: flex; flex-direction: column; justify-content: center; }
    /* 센터 고르기 같은 버튼 묶음: 화면 밖으로 잘리지 않게 다음 줄로 */
    [data-testid="stButtonGroup"] > div { flex-wrap: wrap !important; row-gap: 4px; }
    /* 2026-11-20 휴대폰 2차 (앱 디자이너 관점) */
    /* ① 위쪽 빈 공간: 눈에 안 보이는 스타일·스크립트 칸이 만들던 줄 간격을 없앰 (스타일은 그대로 적용됨) */
    [data-testid="stElementContainer"]:has([data-testid="stMarkdownContainer"] > style:only-child),
    [data-testid="stElementContainer"]:has(> [data-testid="stHtml"] > script:only-child) { display: none !important; }
    .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stMainBlockContainer"] { padding-top: 3.9rem !important; }
    /* ② 위 막대: 내용이 비쳐 겹쳐 보이지 않게 바탕을 칠함 */
    .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stHeader"] { background: rgba(250,249,245,.94) !important;
      backdrop-filter: blur(6px); height: 3rem; min-height: 3rem; }
    /* ③ 쪽 제목: 아이콘·글자 작게, 아래 여백 줄임 */
    .ph2 { gap: 12px !important; padding-bottom: 10px !important; margin-bottom: 12px !important; }
    .ph2 .ic { width: 38px !important; height: 38px !important; border-radius: 12px !important; }
    .ph2 .ic span { font-size: 22px !important; }
    .ph2 .t2 { font-size: 1.2rem !important; }
    .ph2 .eb2 { font-size: .64rem !important; padding: 1px 7px !important; }
    /* ④ 글자·칸 크기: 입력칸 높이와 라벨을 휴대폰에 맞게 */
    [data-testid="stWidgetLabel"] p { font-size: .82rem !important; }
    [data-testid="stVerticalBlock"] { gap: .75rem; }
  }
  [data-testid="stAppViewContainer"], [data-testid="stSidebar"] { font-family: "Pretendard Variable", "Pretendard", -apple-system, BlinkMacSystemFont, system-ui, sans-serif;
        font-variant-numeric: tabular-nums; }
  [data-testid="stSidebar"] .brand-ic { background: #D97757 !important; color: #fff !important; }
  [data-testid="stSidebar"] .brand img { width: 184px !important; margin: -1.6rem 0 1.1rem .1rem !important; }
  [data-testid="stSidebar"] .nav-group { color: #736F66 !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a span { color: #3A3833 !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"], [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] {
        background: #FFFFFF !important; box-shadow: inset 3px 0 0 #D97757 !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] span, [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] span { color: #191918 !important; font-weight: 600; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] [data-testid="stIconMaterial"], [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] [data-testid="stIconMaterial"] { color: #C26344 !important; }
  /* 2026-11-10 왼쪽 메뉴 다시: 묶음 제목 작게, 줄 간격 고르게, 고른 메뉴는 연한 남보라 알약 */
  [data-testid="stSidebar"] .nav-group { font-size: .7rem !important; font-weight: 600 !important; letter-spacing: .06em !important;
        color: #55514A !important; margin: 1.15rem 0 .45rem 0 !important; padding: 0 .7rem !important; }
  [data-testid="stSidebar"] [data-testid="stElementContainer"]:has([data-testid="stPageLink"]) { margin-bottom: -1.05rem !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a { padding: .42rem .7rem !important; border-radius: 9px !important; gap: .7rem !important;
        transition: background .15s ease; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a span { color: #55514A !important; font-size: .9rem !important; font-weight: 500 !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a [data-testid="stIconMaterial"] { color: #736F66 !important; font-size: 18px !important;
        width: 20px !important; background: transparent !important; box-shadow: none !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover { background: #F2EFE9 !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a:hover span { color: #191918 !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"], [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] {
        background: #FDF2EE !important; box-shadow: none !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] span, [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] span {
        color: #D97757 !important; font-weight: 700 !important; }
  [data-testid="stSidebar"] [data-testid="stPageLink"] a[aria-current="page"] [data-testid="stIconMaterial"], [data-testid="stSidebar"] [data-testid="stPageLink"] a[data-active="true"] [data-testid="stIconMaterial"] {
        color: #C26344 !important; }
  [data-testid="stSidebar"] .brand { border-bottom: 1px solid #DCD8CE !important; margin-bottom: .2rem !important; }
  /* 2026-11-17 왼쪽 메뉴 머리글 (칩 아이콘 + 팀 이름 + 시스템 이름) */
  [data-testid="stSidebar"] .cbtp-foot-logo { border-top: 1px solid rgba(255,255,255,.08); margin-top: .6rem; padding: 1.1rem 0 .4rem;
        display: flex; justify-content: center; }
  [data-testid="stSidebar"] .cbtp-foot-logo img { width: 150px; display: block; }
  /* 로고는 왼쪽 메뉴 맨 아래 (메뉴가 화면보다 길면 메뉴 끝에서 띄워서) */
  .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stSidebarUserContent"] { padding-bottom: 0 !important; }
  [data-testid="stSidebarUserContent"] > div > [data-testid="stVerticalBlock"] { min-height: calc(100dvh - 3.2rem); }
  [data-testid="stSidebar"] [data-testid="stElementContainer"]:has(.cbtp-foot-logo) { margin-top: auto; position: sticky; bottom: 0; z-index: 2;
        padding: 1.2rem 0 1rem; background: var(--side, #F5F3EC); }
  [data-testid="stSidebar"] .cbtp-foot-logo { margin-top: 0; padding: 1rem 0 2.6rem; }
  [data-testid="stSidebar"] .cbtp-header-equip { display: flex; align-items: center; gap: 14px; padding: 48px 4px 22px 4px; margin-bottom: 10px;
        border-bottom: 1px solid rgba(255,255,255,.08); }
  [data-testid="stSidebar"] .cbtp-icon-equip { width: 46px; height: 46px; border-radius: 12px; flex-shrink: 0; display: flex; align-items: center;
        justify-content: center; background: rgba(217,119,87,.12); border: 1px solid rgba(217,119,87,.28); }
  [data-testid="stSidebar"] .cbtp-text-group { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
  [data-testid="stSidebar"] .cbtp-sys-title { font-size: 20px; font-weight: 700; color: #191918; letter-spacing: -.02em; line-height: 1.2; white-space: nowrap; }
  /* 2026-12-14 노신 B안: EquipHub 크게 + 장비 운영 허브 작게 */
  [data-testid="stSidebar"] .cbtp-sys-title.en-big { font-size: 25px; letter-spacing: -.025em; line-height: 1.1; }
  /* 2026-12-15 노신: EquipHub 로고 그림 (글자 25px과 같은 대문자 높이) */
  [data-testid="stSidebar"] img.brand-word { display: block; width: 100%; height: auto; margin: 0; }
  [data-testid="stSidebar"] .cbtp-header-equip.logo-only { display: block; padding: 40px 6px 18px 6px; }
  [data-testid="stSidebar"] .cbtp-sys-sub { font-size: 12px; font-weight: 500; color: #8A857C; letter-spacing: 0; line-height: 1.2; }
  .ph { border-bottom: 1px solid #DCD8CE !important; } .ph .t { font-size: 24px !important; }
  .stButton button[kind="primary"], .stDownloadButton button[kind="primary"], .stFormSubmitButton button[kind="primary"] { background: #D97757 !important; color: #fff !important; }
  .stButton button[kind="primary"] p, .stDownloadButton button[kind="primary"] p, .stFormSubmitButton button[kind="primary"] p { color: #fff !important; }
  .stButton button[kind="primary"]:hover { background: #C26344 !important; }
  .stButton button[kind="primary"]:disabled, .stDownloadButton button[kind="primary"]:disabled { background: #F2EFE9 !important; border-color: #DCD8CE !important; opacity: 1 !important; }
  .stButton button[kind="primary"]:disabled p, .stButton button[kind="primary"]:disabled span { color: #736F66 !important; }
  .stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) { border-radius: 14px !important;
        box-shadow: 0 2px 10px rgba(25,25,24,.04) !important; }
  [data-baseweb="input"], [data-baseweb="select"] > div, [data-baseweb="textarea"] { background: #FFFFFF !important; border-color: #DCD8CE !important; }
  [data-testid="stDataFrame"], [data-testid="stDataEditor"] { border: 1px solid #DCD8CE !important; border-radius: 14px !important; overflow: hidden; background: #FFFFFF !important;
        box-shadow: 0 2px 10px rgba(25,25,24,.04) !important; }
  [data-testid="stAlert"] > div { background: #FFFFFF !important; border-left: 4px solid #D4A359; border-radius: 10px; color: #191918; }
  [data-testid="stAlert"] p { color: #191918 !important; }
  /* 빈 상태: 높이 48px 안쪽의 가로 배너 */
  .empty { display: flex; flex-wrap: wrap; align-items: center; gap: .3rem .7rem; text-align: left; min-height: 0; padding: .7rem 1rem !important;
        background: #FFFFFF !important; border: 0 !important; border-left: 4px solid #D97757 !important; border-radius: 8px !important; }
  .empty .ic { font-size: 1rem !important; margin: 0 !important; color: #C26344 !important; }
  .empty .h { white-space: nowrap; font-size: .92rem !important; margin: 0 !important; color: #191918 !important; }
  .empty .b { font-size: .85rem !important; color: #55514A !important; }
  /* 대시보드: 카드 12px · 위쪽 색 막대 · 숫자 크게/단위 작게 · 알약 배지 */
  [class*="st-key-dsec_"] { background: #FFFFFF !important; border: 1px solid #DCD8CE !important; border-radius: 14px !important;
        box-shadow: 0 2px 10px rgba(25,25,24,.04) !important; transform: none !important; padding: 20px 24px !important; }
  .st-key-dsec_util { border-top: 4px solid #D97757 !important; } .st-key-dsec_fee { border-top: 4px solid #4A6B5D !important; }
  .st-key-dsec_maint { border-top: 4px solid #4A6B5D !important; }
  .dst .sl, .dst.big .sl { font-size: 19px !important; font-weight: 700 !important; }
  .st-key-dsec_util .dst .sl, .st-key-dsec_util .dst.big .sl { color: #C26344 !important; } .st-key-dsec_fee .dst .sl, .st-key-dsec_fee .dst.big .sl { color: #4A6B5D !important; }
  .st-key-dsec_maint .dst .sl, .st-key-dsec_maint .dst.big .sl { color: #4A6B5D !important; }
  .dst { background: #FFFFFF !important; border: 1px solid #DCD8CE !important; border-radius: 12px !important; box-shadow: none !important; }
  .dst:hover { background: #F2EFE9 !important; transform: none !important; }
  .dst.big { background: #F2EFE9 !important; border: 1px solid #DCD8CE !important; }
  .dst.big * { color: inherit !important; } .dst.big .sl { color: #191918 !important; }
  .dst .sv, .dst.big .sv { font-size: 30px !important; font-weight: 700; color: #191918 !important; font-variant-numeric: tabular-nums; }
  .dst .sv small { font-size: 16px !important; font-weight: 500 !important; color: #55514A !important; }
  .dch { background: rgba(107,104,96,.15) !important; color: #3A3833 !important; }
  .dch.g { background: rgba(74,107,93,.15) !important; color: #4A6B5D !important; }
  .dch.r { background: rgba(200,75,49,.15) !important; color: #C84B31 !important; }
  .dh .per { background: #FFFFFF !important; border: 1px solid #DCD8CE; }
  /* 접속 화면도 같은 다크 톤 */
  .stApp:has(.login-bg, .login-preview-bg) [data-testid="stAppViewContainer"] { background: #FAF9F5 !important; }
  /* 2026-12-16 노신: 접속 카드가 배경에 묻혀 보여서 조금 더 또렷하게 (배경 살짝 어둡게, 그림자·테두리 진하게) */
  .login-preview-bg::after { content: ""; position: absolute; inset: 0; background: rgba(58,48,38,.10); }
  .st-key-login_card { background: #FFFFFF !important; border: 1px solid #E4DED3 !important; box-shadow: 0 30px 70px rgba(48,36,24,.18), 0 6px 16px rgba(48,36,24,.07) !important; }
  .st-key-login_card [data-testid="stTextInputRootElement"] { background: #FFFFFF !important; border: 1.5px solid #C9C2B5; }
  .st-key-login_card [data-testid="stTextInputRootElement"]:focus-within { background: #FFFFFF !important; border-color: var(--accent); }
  .st-key-login_card [data-testid="stTextInputRootElement"] input::placeholder { color: #6F6A61; opacity: 1; }
  .st-key-login_card [data-testid="stTextInputRootElement"] [data-testid="stTextInputIcon"],
  .st-key-login_card [data-testid="stTextInputRootElement"] span[data-testid="stIconMaterial"] { color: #3F3B35; }
  .st-key-login_card input { color: #191918 !important; }
  .st-key-login_card .stButton button, .st-key-login_card [data-testid="stFormSubmitButton"] button { background: #D97757 !important; border: 0 !important; }
  .login-head .s, .login-head p, .login-head .d { color: #55514A !important; }
  .login-head .t { color: #191918 !important; }
  .login-foot span { background: #EBF2EE !important; color: #4A6B5D !important; border-radius: 20px !important; }
  /* 2026-11-10 숫자 카드 안 글자는 모두 가운데 (st.metric · 대시보드 카드 · 충방전기 카드) */
  [data-testid="stMetric"] { text-align: center; align-items: center; }
  [data-testid="stMetric"] > div, [data-testid="stMetricLabel"], [data-testid="stMetricValue"], [data-testid="stMetricDelta"] {
    justify-content: center; text-align: center; width: 100%; }
  [data-testid="stMetricLabel"], [data-testid="stMetricLabel"] > div, [data-testid="stMetricLabel"] p { display: flex; justify-content: center; align-items: center; text-align: center; width: 100%; }
  [data-testid="stMetricDelta"] { width: auto; margin-left: auto; margin-right: auto; }
  [data-testid="stMetricValue"] { font-size: clamp(1.3rem, 1.9vw, 1.8rem); }
  [data-testid="stMetricValue"] > div { white-space: normal; overflow: visible; text-overflow: clip; }
  .dst { text-align: center; } .dst .sl, .dst .sv, .dst .dd, .dst > div { justify-content: center; text-align: center; }
  .cb-k { justify-content: center; text-align: left; }
  /* 2026-11-23 사용자: 고르기 버튼 모양 통일 (디자인 점검 2번).
     거르기·고르기(st.pills · st.segmented_control)는 모두 같은 둥근 알약, 고른 것은 남보라.
     '보기 바꾸기'(카드/목록 · 기록/장비별 · 견적서 양식)는 st.tabs 와 같은 밑줄 탭 (VIEW_KEYS). */
  [data-testid="stButtonGroup"] > div { gap: 6px !important; }
  [data-testid="stButtonGroup"] button { border-radius: 999px !important; margin: 0 !important; min-height: 34px;
        padding: 0 11px !important; background: var(--panel) !important; border: 1px solid #DCD8CE !important; box-shadow: none !important; }
  [data-testid="stButtonGroup"] button p { font-size: .88rem; font-weight: 600; color: #3A3833 !important; }
  [data-testid="stButtonGroup"] button:hover { border-color: #D97757 !important; }
  [data-testid="stButtonGroup"] button[aria-checked="true"] { background: #D97757 !important; border-color: #D97757 !important; }
  [data-testid="stButtonGroup"] button[aria-checked="true"] p { color: #FFFFFF !important; }
  .st-key-info_view [data-testid="stButtonGroup"] > div, .st-key-maint_mode [data-testid="stButtonGroup"] > div > div { gap: 18px !important; }
  .st-key-info_view [data-testid="stButtonGroup"] button, .st-key-maint_mode [data-testid="stButtonGroup"] button button { border-radius: 0 !important; background: transparent !important; border: 0 !important;
        border-bottom: 2px solid transparent !important; padding: 0 2px !important; min-height: 34px; }
  .st-key-info_view [data-testid="stButtonGroup"] button p, .st-key-maint_mode [data-testid="stButtonGroup"] button p button p { font-size: .95rem; color: #55514A !important; }
  .st-key-info_view [data-testid="stButtonGroup"] button:hover p, .st-key-maint_mode [data-testid="stButtonGroup"] button:hover p button:hover p { color: #191918 !important; }
  .st-key-info_view [data-testid="stButtonGroup"] button[aria-checked="true"], .st-key-maint_mode [data-testid="stButtonGroup"] button[aria-checked="true"] button[aria-checked="true"] { background: transparent !important; border-bottom-color: #D97757 !important; }
  .st-key-info_view [data-testid="stButtonGroup"] button[aria-checked="true"] p, .st-key-maint_mode [data-testid="stButtonGroup"] button[aria-checked="true"] p button[aria-checked="true"] p { color: #191918 !important; }
  /* 2026-12-11 사용자: 고르기 알약 묶음은 버튼 크기를 모두 같게 (가장 긴 이름에 맞춤). 넓은 화면만, 7개 이상·입력 칸 안 고르기는 제외 */
  @media (min-width: 641px) {
      [data-testid="stButtonGroup"] > div:has(> button):not(:has(> button:nth-of-type(7))) {
            display: inline-grid !important; grid-auto-flow: column; grid-auto-columns: 1fr; }
      .st-key-ep_form [data-testid="stButtonGroup"] > div:has(> button), .st-key-pk_form [data-testid="stButtonGroup"] > div:has(> button), .st-key-cs_panel [data-testid="stButtonGroup"] > div:has(> button),
      div[class*="st-key-q_dpick_"] [data-testid="stButtonGroup"] > div:has(> button), .st-key-info_view [data-testid="stButtonGroup"] > div:has(> button),
      .st-key-maint_mode [data-testid="stButtonGroup"] > div:has(> button) { display: flex !important; }
      [data-testid="stButtonGroup"] > div:has(> button) > button { justify-content: center; }
  }
  /* 2026-11-24 센터 고르기(common.center_pick): 정식 이름이라 휴대폰에서는 같은 너비 2칸 격자, 전체는 한 줄 */
  @media (max-width: 640px) {
      [data-testid="stLayoutWrapper"]:has(> [class*="st-key-cpk_"]) {flex: 1 1 100% !important; width: 100% !important;}
      [class*="st-key-cpk_"], [class*="st-key-cpk_"] [data-testid="stElementContainer"], [class*="st-key-cpk_"] [data-testid="stButtonGroup"] {width: 100% !important; flex: 1 1 100% !important; max-width: 100% !important;}
      [class*="st-key-cpk_"] [data-testid="stButtonGroup"] > div {display: grid !important; grid-template-columns: 1fr 1fr; width: 100%; max-width: 100% !important;}
      [class*="st-key-cpk_"] [data-testid="stButtonGroup"] button {width: 100%; padding: 0 6px !important;}
      [class*="st-key-cpk_"] [data-testid="stButtonGroup"] button:first-child {grid-column: 1 / -1;}
      [class*="st-key-cpk_"] [data-testid="stButtonGroup"] button p {font-size: .8rem; white-space: nowrap; letter-spacing: -.02em;}}
  /* 글자 잘 보이게 (2026-11-24 사용자 C안) */
  [data-testid="stSidebar"] [data-testid="stPageLink"] a p { font-weight: 600 !important; color: #3A3833 !important; }
  .tl2 .nm, .tl2 .nm b, .tl2 .wd, .tl2 .lg { font-weight: 600; }
  [data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] p { color: #55514A !important; font-weight: 500; }
  [data-testid="stAppViewContainer"], [data-testid="stSidebar"] { font-weight: 500; }
  [data-testid="stMarkdownContainer"] p, [data-testid="stWidgetLabel"] p { font-weight: 500; }
</style>"""


# 2026-12-11 사용자: 모든 메뉴의 도구 줄(센터 · 찾기 · ○○ 추가 · 엑셀)을 유지보수와 같은 모양으로.
# 키 이름 tb_<화면> = 도구 줄, tb_add_<화면> = 추가 버튼 자리, tb_xl_<키> = 엑셀 받기·올리기 (views.common.excel_box)
# 휴대폰에서는 추가·엑셀 두 버튼이 한 줄에 반씩 (유지보수 · CS·교육 활동도 같이)
_TOOLS_CSS = """<style>
[class*="st-key-tb_"]:not([class*="st-key-tb_add_"]):not([class*="st-key-tb_xl_"]) {align-items: center; gap: .5rem; flex-wrap: wrap;}
[class*="st-key-tb_add_"], [class*="st-key-tb_xl_"] {margin-left: 6px;}
[class*="st-key-tb_add_"] button, [class*="st-key-tb_xl_"] button {height: 40px; min-height: 40px; border-radius: 12px; font-weight: 700;
  white-space: nowrap; padding: 0 12px;}
[class*="st-key-tb_add_"] button p, [class*="st-key-tb_xl_"] button p {font-weight: 700;}
[class*="st-key-tb_xl_"] button {width: 162px; justify-content: center;}
/* 2026-12-17 센터 버튼(한 줄 정식 이름) 옆 오른쪽 도구 묶음: 한 덩어리로 오른쪽 끝, 자리가 모자라면 묶음째 다음 줄 오른쪽 */
[data-testid="stLayoutWrapper"]:has(> [class*="st-key-tools_r_"]), [class*="st-key-tools_r_"] {margin-left: auto;}
[class*="st-key-tools_r_"] {flex-wrap: nowrap; gap: .5rem; align-items: center;}
@media (min-width: 641px) {  /* 센터 버튼은 유지보수처럼 조금 작게 (한 줄에 다 들어가게) */
  [class*="st-key-tb_"] [class*="st-key-cpk_"] [data-testid="stButtonGroup"] button {padding: 0 11px !important; min-height: 36px; height: 36px;}
  [class*="st-key-tb_"] [class*="st-key-cpk_"] [data-testid="stButtonGroup"] button p {font-size: .84rem;}
  /* 2026-12-11 같은 크기 센터 버튼: 도구 줄에서는 두 줄 이름, 칸 너비 고정 */
  [class*="st-key-tb_"] [class*="st-key-cpk_"] [data-testid="stButtonGroup"] > div, .st-key-mt_tools [class*="st-key-cpk_"] [data-testid="stButtonGroup"] > div {grid-auto-columns: 104px !important;}
  [class*="st-key-tb_"] [class*="st-key-cpk_"] [data-testid="stButtonGroup"] button, .st-key-mt_tools [class*="st-key-cpk_"] [data-testid="stButtonGroup"] button {height: 40px !important; min-height: 40px !important; padding: 0 6px !important;}
  [class*="st-key-tb_"] [class*="st-key-cpk_"] [data-testid="stButtonGroup"] button p, .st-key-mt_tools [class*="st-key-cpk_"] [data-testid="stButtonGroup"] button p {font-size: .76rem !important; line-height: 1.15; white-space: normal; word-break: keep-all;}
}
@media (max-width: 640px) {  /* 휴대폰: 오른쪽 묶음은 풀어서 예전처럼 (찾기 한 줄, 추가·엑셀 반반) */
  [data-testid="stLayoutWrapper"]:has(> [class*="st-key-tools_r_"]), [class*="st-key-tools_r_"] {display: contents !important;}
}
@media (max-width: 640px) {
  [class*="st-key-tb_add_"], [class*="st-key-tb_xl_"],
  .st-key-mt_tools .st-key-mt_add, .st-key-mt_tools .st-key-maint_xlsx,
  .st-key-cs_tools .st-key-cs_new, .st-key-cs_tools .st-key-cs_xlsx {
    flex: 1 1 calc(50% - .3rem) !important; width: auto !important; min-width: 0 !important; margin-left: 0 !important;}
  [class*="st-key-tb_add_"] button, [class*="st-key-tb_xl_"] button,
  .st-key-mt_tools .st-key-mt_add button, .st-key-mt_tools .st-key-maint_xlsx button,
  .st-key-cs_tools .st-key-cs_new button, .st-key-cs_tools .st-key-cs_xlsx button {width: 100% !important;}
  [class*="st-key-tb_add_"] [data-testid="stElementContainer"], [class*="st-key-tb_add_"] .stButton {width: 100% !important;}
  /* 2026-12-11 추가·엑셀 버튼 반반 (바깥 감싸개와 팝오버 칸도 함께 늘림) */
  [data-testid="stLayoutWrapper"]:has(> [class*="st-key-tb_add_"]), [data-testid="stLayoutWrapper"]:has(> [class*="st-key-tb_xl_"]),
  div:has(> [class*="st-key-tb_add_"]):not([class*="st-key-tb_"]), div:has(> [class*="st-key-tb_xl_"]):not([class*="st-key-tb_"]) {
    flex: 1 1 calc(50% - .3rem) !important; width: auto !important; min-width: 0 !important; max-width: none !important;}
  [class*="st-key-tb_"] > [data-testid="stSpace"], [class*="st-key-tb_"] > div:has(> [data-testid="stSpace"]) {display: none !important;}
  [class*="st-key-tb_xl_"] [data-testid="stLayoutWrapper"], [class*="st-key-tb_xl_"] [data-testid="stPopover"],
  [class*="st-key-tb_xl_"] [data-testid="stPopover"] > div, [class*="st-key-tb_xl_"] [data-testid="stElementContainer"] {width: 100% !important; max-width: none !important;}
  [class*="st-key-tb_"] [data-testid="stTextInputRootElement"], .st-key-mt_tools [data-testid="stTextInputRootElement"],
  .st-key-cs_tools [data-testid="stTextInputRootElement"] {width: 100% !important;}
  [class*="st-key-tb_"] [data-testid="stElementContainer"]:has([data-testid="stTextInput"]),
  .st-key-mt_tools [data-testid="stElementContainer"]:has([data-testid="stTextInput"]),
  .st-key-cs_tools [data-testid="stElementContainer"]:has([data-testid="stTextInput"]) {flex: 1 1 100% !important; width: 100% !important;}
}
</style>"""


def apply_style():
    st.markdown(_CSS, unsafe_allow_html=True)
    st.markdown(_TOOLS_CSS, unsafe_allow_html=True)
    if THEME_NAME.startswith("clean") or THEME_NAME in ("slate", "paper"):
        st.markdown(_CLEAN_CSS, unsafe_allow_html=True)
    if THEME_NAME in ("slate", "paper"):
        st.markdown(_SLATE_CSS, unsafe_allow_html=True)


# 표 칸·숫자 칸을 처음 누를 때 Streamlit 화면은 편집기 조각(js 파일)을 그제야 내려받습니다.
# 앱이 다시 배포되는 1~2분 사이에 누르면 그 파일을 못 받아
# "Failed to fetch dynamically imported module …" 오류가 나고, 새로고침 전까지 그 표는 계속 깨져 있습니다.
# 그래서 화면을 열자마자 편집기 조각을 미리 받아 둡니다 (브라우저가 한 번 받은 조각은 다시 받지 않음).
_LAZY = ("data-grid-overlay-editor", "number-overlay-editor", "NumberInput")


@functools.lru_cache(maxsize=1)
def _lazy_chunks() -> tuple[str, ...]:
    import glob
    d = os.path.join(os.path.dirname(st.__file__), "static", "static", "js")
    return tuple(os.path.basename(f) for n in _LAZY for f in glob.glob(os.path.join(d, n + ".*.js")))


_PRELOAD_JS = """
<script>
(function () {
  const files = __FILES__;
  if (window.__edPre === files.join()) return;
  window.__edPre = files.join();
  const main = document.querySelector('script[src*="/static/js/index."]');
  if (main) {
    const base = new URL('.', main.src);
    files.forEach((f) => import(new URL(f, base).href).catch(() => { window.__edPre = ''; }));
  }
  // 그래도 못 받았으면 (미리 받기 전에 배포가 시작된 경우) 오류 아래에 새로고침 단추를 붙임
  if (window.__edWatch) return;
  window.__edWatch = new MutationObserver(() => {
    document.querySelectorAll('[data-testid="stException"], [data-testid="stAlertContainer"]').forEach((el) => {
      if (el.dataset.edFix || !/dynamically imported module/.test(el.textContent)) return;
      el.dataset.edFix = '1';
      const b = document.createElement('button');
      b.textContent = '앱이 방금 새로 바뀌었어요. 눌러서 새로고침';
      b.style.cssText = 'margin-top:.6rem;padding:.45rem .9rem;border:0;border-radius:8px;'
        + 'background:#D97757;color:#fff;font-weight:600;cursor:pointer';
      b.onclick = () => location.reload();
      el.appendChild(b);
    });
  });
  window.__edWatch.observe(document.body, {childList: true, subtree: true});
})();
</script>
"""


def preload_editors():
    """접속 화면에서도 부름: 메뉴 칸이 처음부터 있어야 접속 뒤 메뉴가 접힌 채로 시작하지 않음 (접속 화면에선 CSS로 숨김)."""
    _preload_editors()


def _preload_editors():
    files = _lazy_chunks()
    if not files:
        return
    with st.sidebar:
        st.html(_PRELOAD_JS.replace("__FILES__", repr(list(files)).replace("'", '"')), unsafe_allow_javascript=True)


# 쪽 제목 (2026-11-10 A안): 메뉴 묶음 색의 둥근 아이콘 타일 + 색 알약 + 짧은 색 밑줄
PH_ICONS = {
    "장비 KPI 현황": "space_dashboard", "장비별 가동률": "speed", "장비 가동 현황": "monitor_heart",
    "장비 사용 등록": "edit_calendar", "기간 실적 입력": "date_range", "수수료 입력": "payments", "i-Tube 제출": "upload_file",
    "장비 카드": "precision_manufacturing", "유지보수": "build", "CS·교육 활동": "handshake", "견적서 작성": "request_quote",
    "견적서 발급대장": "receipt_long", "업체 정보": "apartment", "장비 정보": "inventory_2", "장비 단가": "sell",
    "수수료 단가": "sell", "팀원 정보": "group", "설정": "settings", "가져오기 · 백업": "cloud_sync", "휴지통 · 기록": "delete", "데이터 점검": "fact_check",
}
# 2026-11-23 따뜻한 종이 테마: 묶음 색도 테라코타 · 세이지 · 웜골드 계열로
PH_COLORS = {"현황": ("#D97757", "#E8A288"), "실적": ("#C26344", "#D4A359"), "장비": ("#4A6B5D", "#7A9A8C"),
             "업체": ("#C9963F", "#E0BC7E"), "정보": ("#7E6A96", "#A792BC"), "관리": ("#625E56", "#B5B0A5")}
PH_CSS = """<style>
@import url('https://fonts.googleapis.com/css2?family=Material+Symbols+Rounded:opsz,wght,FILL,GRAD@24,500,1,0');
.ph2 {display: flex; align-items: center; gap: 16px; padding: 2px 0 14px; margin-bottom: 18px; position: relative;
  border-bottom: 1px solid #DCD8CE;}
.ph2::after {content: ''; position: absolute; left: 0; bottom: -1px; width: 120px; height: 2px; border-radius: 2px;
  background: linear-gradient(90deg, var(--c), transparent);}
.ph2 .ic {width: 52px; height: 52px; flex: none; border-radius: 16px; display: grid; place-items: center; color: #fff;
  background: linear-gradient(135deg, var(--c), var(--c2)); box-shadow: 0 8px 20px -8px var(--c);}
.ph2 .ic span {font-family: 'Material Symbols Rounded'; font-size: 28px; line-height: 1; font-variation-settings: 'FILL' 1;}
.ph2 .eb2 {display: inline-block; font-size: .72rem; font-weight: 800; color: color-mix(in srgb, var(--c) 82%, #191918); padding: 2px 9px; border-radius: 999px;
  background: color-mix(in srgb, var(--c) 16%, transparent); margin-bottom: 4px;}
.ph2 .t2 {font-size: 1.65rem; font-weight: 800; color: #191918; letter-spacing: -.01em; line-height: 1.2; display: flex; align-items: center;}
.ph2 .chip {font-size: .75rem; font-weight: 600; padding: .12rem .65rem; border-radius: 999px; margin-left: .6rem;
  background: color-mix(in srgb, var(--c) 16%, transparent); color: var(--c); vertical-align: middle;}
.ph2 .desc {margin-left: auto; font-size: .85rem; color: var(--muted); max-width: 560px; line-height: 1.5; text-align: right;}
@media (max-width: 760px) {.ph2 .ic {width: 44px; height: 44px; border-radius: 14px;} .ph2 .t2 {font-size: 1.35rem;}}
</style>"""


def page_header(title: str, eyebrow: str = "", chip: str = "", desc: str = "", accent: str | None = None,
                right_html: str = ""):
    """쪽 맨 위 제목 줄: 메뉴 묶음 색 아이콘 타일 + 묶음 알약 + 제목. right_html = 제목 줄 오른쪽 끝 (호출 쪽에서 escape)."""
    e = html.escape
    c, c2 = PH_COLORS.get(eyebrow, (accent or "#D97757", "#E8A288"))
    icon = PH_ICONS.get(title, "description")
    st.markdown(
        PH_CSS + f'<div class="ph2" style="--c:{c};--c2:{c2}"><div class="ic"><span>{icon}</span></div><div>'
        # 2026-12-11 사용자: 제목 위 작은 묶음 이름표(현황·실적…)는 모든 메뉴에서 뺌 → 아이콘과 제목이 한 줄 가운데
        + f'<div class="t2">{e(title)}{f"<span class=chip>{e(chip)}</span>" if chip else ""}</div></div>'
        + (f'<div class="desc">{e(desc)}</div>' if desc else "")
        + (f'<div style="margin-left:auto">{right_html}</div>' if right_html else "") + "</div>", unsafe_allow_html=True)


def section_bar(title: str, no: int | None = None, sub: str = "", first: bool = False):
    """영역 제목 막대 (번호 + 제목 + 오른쪽 보조 설명)."""
    chip = f'<span class="no">{no}</span>' if no else ""
    st.markdown(f'<div class="sec-bar{" first" if first else ""}">{chip}<span>{html.escape(title)}</span>'
                f'<span class="sub">{html.escape(sub)}</span></div>', unsafe_allow_html=True)


def note(text_html: str):
    """회색 안내 띠. text_html 안의 값은 호출하는 쪽에서 escape한다."""
    st.markdown(f'<div class="note">{text_html}</div>', unsafe_allow_html=True)


def empty_state(title: str, body: str = "", icon: str = "○"):
    """비어 있는 화면 안내 상자."""
    e = html.escape
    st.markdown(f'<div class="empty"><div class="ic">{e(icon)}</div><div class="h">{e(title)}</div>'
                f'{f"<div class=b>{e(body)}</div>" if body else ""}</div>', unsafe_allow_html=True)


def goal_bar(ratio: float, left_html: str, right_html: str, color: str | None = None):
    """목표 대비 진행 막대."""
    pct = max(0.0, min(ratio, 1.0)) * 100
    c = color or (T["ok"] if ratio >= 1 else T["accent-hi"])
    st.markdown(f'<div class="goal"><div class="row"><span>{left_html}</span><span>{right_html}</span></div>'
                f'<div class="bar" style="--c:{c}"><i style="width:{pct:.1f}%"></i></div></div>', unsafe_allow_html=True)


# 배터리산업팀에 맞는 충전 중 배터리 아이콘 (Lucide battery-charging, ISC)
_CHIP_SVG = ('<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="#D97757" stroke-width="2" '
             'stroke-linecap="round" stroke-linejoin="round"><path d="M15 7h1a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2h-2"/>'
             '<path d="M6 7H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h1"/><path d="m11 7-3 5h4l-3 5"/><line x1="22" x2="22" y1="11" y2="13"/></svg>')


# 2026-12-15 노신: EquipHub 로고 = 본인이 가져온 그림(EquipHub + 장비 운영 허브) 그대로. 다시 그리지 말 것.
# 흰 바탕만 투명으로, 바깥 여백만 잘라냄. 2026-12-15 주황색 로고로 다시 교체, 위 EquipHub 글자만 위아래 6.25% 늘림.
# 남색 안(원래 비율)은 static/equiphub_logo_navy.png 로 보관.
BRAND_WORD_PATH = os.path.join(_DIR, "static", "equiphub_logo.png")


def _brand_word(cls: str) -> str:
    uri = _data_uri(BRAND_WORD_PATH)
    if not uri:
        return f'<span class="{cls}">{html.escape(SYSTEM_TITLE_EN)}</span>'
    return f'<img class="brand-word {cls}" src="{uri}" alt="{html.escape(SYSTEM_TITLE_EN)}">'


def sidebar_brand():
    """왼쪽 메뉴 맨 위 머리글: 배터리 아이콘 + EquipHub(크게) + 장비 운영 허브(작게).
    2026-12-14 노신 B안: 팀 이름 줄은 뺌 (맨 아래 CBTP 로고에 배터리산업팀이 있음)."""
    # 2026-12-15 노신: 로고 그림 하나로 (그림 안에 '장비 운영 허브'가 들어 있음)
    st.markdown(f'<div class="cbtp-header-equip logo-only">{_brand_word("cbtp-sys-title")}</div>', unsafe_allow_html=True)


def sidebar_logo():
    """왼쪽 메뉴 맨 아래 가운데 CBTP 로고."""
    uri = _data_uri(LOGO_PATH)
    if uri:
        st.markdown(f'<div class="cbtp-foot-logo"><img src="{uri}" alt="CBTP 배터리산업팀"></div>', unsafe_allow_html=True)


def nav_group(name: str):
    st.markdown(f'<div class="nav-group">{html.escape(name)}</div>', unsafe_allow_html=True)


_MASCOT = """<svg class="login-mascot{cls}" viewBox="0 0 140 140" aria-hidden="true">
<defs><linearGradient id="lm-body" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#A9C8FF"/><stop offset="1" stop-color="#C9B8FF"/></linearGradient>
<linearGradient id="lm-shackle" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8FB0F2"/><stop offset="1" stop-color="#A996EE"/></linearGradient></defs>
<path d="M50 64V50a20 20 0 0 1 40 0v14" stroke="url(#lm-shackle)" stroke-width="12" fill="none" stroke-linecap="round"/>
<path d="M47 52a23 23 0 0 1 12-17" stroke="#fff" stroke-opacity=".55" stroke-width="3" fill="none" stroke-linecap="round"/>
<rect x="28" y="58" width="84" height="66" rx="32" fill="url(#lm-body)"/>
<ellipse cx="50" cy="68" rx="13" ry="5" fill="#fff" opacity=".5" transform="rotate(-18 50 68)"/>
<g class="open"><ellipse cx="56" cy="86" rx="6" ry="7" fill="#1E2433"/><ellipse cx="84" cy="86" rx="6" ry="7" fill="#1E2433"/>
<circle cx="58.3" cy="83.3" r="2.4" fill="#fff"/><circle cx="86.3" cy="83.3" r="2.4" fill="#fff"/>
<circle cx="54.5" cy="89" r="1.1" fill="#fff"/><circle cx="82.5" cy="89" r="1.1" fill="#fff"/></g>
<g class="shut" stroke="#1E2433" stroke-width="3.2" fill="none" stroke-linecap="round"><path d="M49 86q7 6 14 0"/><path d="M77 86q7 6 14 0"/></g>
<g class="peek"><path d="M49 86q7 6 14 0" stroke="#1E2433" stroke-width="3.2" fill="none" stroke-linecap="round"/>
<ellipse cx="84" cy="86" rx="6" ry="7" fill="#1E2433"/><circle cx="86.3" cy="83.3" r="2.4" fill="#fff"/></g>
<ellipse cx="46" cy="98" rx="7.5" ry="4.5" fill="#FF9FB5" opacity=".55"/><ellipse cx="94" cy="98" rx="7.5" ry="4.5" fill="#FF9FB5" opacity=".55"/>
<path class="smile" d="M63 96q3.5 4 7 0q3.5 4 7 0" stroke="#1E2433" stroke-width="2.6" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
<g class="sad" stroke="#1E2433" stroke-width="2.6" fill="none" stroke-linecap="round"><path d="M64 100q6 -5 12 0"/><path d="M49 77l8 -3"/><path d="M91 77l-8 -3"/></g>
<path d="M116 33Q116 40 123 40Q116 40 116 47Q116 40 109 40Q116 40 116 33z" fill="#FFD3C2"/><path d="M24 51Q24 56 29 56Q24 56 24 61Q24 56 19 56Q24 56 24 51z" fill="#B9A6FF"/><path d="M120 100Q120 104 124 104Q120 104 120 108Q120 104 116 104Q120 104 120 100z" fill="#C9B8FF"/></svg>"""

_SHIELD = ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" '
           'stroke-linejoin="round"><path d="M12 3l7 3v5.5c0 4.5-3 8-7 9.5-4-1.5-7-5-7-9.5V6z"/><path d="M9 12l2 2 4-4"/></svg>')



def _face(x, y, s=1.0, c="#1E2433"):
    return (f'<g transform="translate({x} {y}) scale({s})"><circle cx="-7" cy="0" r="3" fill="{c}"/><circle cx="7" cy="0" r="3" fill="{c}"/>'
            f'<circle cx="-6" cy="-1" r="1" fill="#fff"/><circle cx="8" cy="-1" r="1" fill="#fff"/>'
            f'<ellipse cx="-12" cy="5" rx="3.5" ry="2.2" fill="#FF9FB5" opacity=".6"/><ellipse cx="12" cy="5" rx="3.5" ry="2.2" fill="#FF9FB5" opacity=".6"/>'
            f'<path d="M-3 4q1.5 2 3 0q1.5 2 3 0" stroke="{c}" stroke-width="1.6" fill="none" stroke-linecap="round"/></g>')


def _spark(color):
    return (f'<svg viewBox="-10 -10 20 20"><path d="M0 -10Q0 0 10 0Q0 0 0 10Q0 0 -10 0Q0 0 0 -10z" fill="{color}"/></svg>')


_ICONS = {
    "battery": '<rect x="-14" y="-20" width="28" height="42" rx="8" fill="#9FDDBF"/><rect x="-6" y="-25" width="12" height="6" rx="2" fill="#7CC7A8"/>' + _face(0, 2, .8),
    "gear": '<g fill="#FFB49A">' + "".join(f'<rect x="-5" y="-24" width="10" height="12" rx="3" transform="rotate({a})"/>' for a in range(0, 360, 45))
            + '<circle r="17"/></g>' + _face(0, 0, .75),
    "flask": '<path d="M-6 -24h12v14l14 24a6 6 0 0 1-5 9h-30a6 6 0 0 1-5-9l14-24z" fill="#FFB3C7"/><rect x="-9" y="-27" width="18" height="5" rx="2.5" fill="#F58FAA"/>' + _face(0, 8, .7),
    "bulb": '<circle cy="-4" r="17" fill="#FFE08A"/><rect x="-8" y="11" width="16" height="10" rx="3" fill="#E9C46A"/>' + _face(0, -4, .75),
    "chart": '<rect x="-20" y="-20" width="40" height="40" rx="10" fill="#C9B8FF"/><rect x="-11" y="0" width="6" height="12" rx="2" fill="#fff"/>'
             '<rect x="-3" y="-8" width="6" height="20" rx="2" fill="#fff"/><rect x="5" y="-14" width="6" height="26" rx="2" fill="#fff"/>',
    "dot": '<circle r="16" fill="#A9C8FF"/>' + _face(0, 0, .6),
}
# (아이콘, 바탕색, 왼쪽 %, 위 %, 지름 px, 기울기, 휴대폰에서도 보임)
_BUBBLES = [("battery", "#E6F7EF", 19.5, 31, 104, -8, True), ("gear", "#FFEDE6", 80.5, 29, 96, 10, True),
            ("flask", "#FFE9EF", 15.5, 70, 92, 6, False), ("bulb", "#FFF5D6", 84.5, 70, 108, -6, False),
            ("chart", "#EFEAFF", 31, 86, 68, 8, False), ("dot", "#E6F0FF", 70, 11, 60, 0, False)]
_SPARKS = [("#FFD3C2", 29.5, 21, 16), ("#C9B8FF", 72.5, 86, 18), ("#A9C8FF", 9.5, 50, 12), ("#FFB3C7", 92, 50, 14)]


def _login_deco() -> str:
    out = []
    for i, (icon, bg, x, y, d, rot, phone) in enumerate(_BUBBLES):
        out.append(f'<div class="lb{"" if phone else " desk"}" style="left:{x}%;top:{y}%;width:{d}px;height:{d}px;--r:{rot}deg;'
                   f'animation-delay:-{i * 1.3:.1f}s"><svg viewBox="-50 -50 100 100"><circle r="50" fill="{bg}"/>'
                   f'<g transform="rotate({rot})">{_ICONS[icon]}</g></svg></div>')
    for c, x, y, d in _SPARKS:
        out.append(f'<div class="ls desk" style="left:{x}%;top:{y}%;width:{d}px;height:{d}px">{_spark(c)}</div>')
    return "".join(out)


def login_bg():
    """접속 화면 배경 (대시보드 블러 프리뷰 스타일).
    2026-11-19 속도: 예전엔 가짜 대시보드를 화면에서 흐리게(blur) 3겹으로 그려, 그래픽 성능이 낮은 PC에서
    접속 화면이 버벅였음. 같은 모습을 미리 흐리게 찍어 둔 그림(static/login_bg.jpg, 29KB)으로 바꿈."""
    uri = _data_uri(os.path.join(_DIR, "static", "login_bg.jpg"))
    style = f' style="background-image:url(\'{uri}\')"' if uri else ""
    st.markdown(f'<div class="login-preview-bg"{style}></div>', unsafe_allow_html=True)


def login_head(failed: bool = False):
    """접속 화면 위쪽: 착시 보정 로고 + 제목."""
    st.markdown(f'<div class="login-head"><div class="t en-big">{_brand_word("brand-word-login")}</div></div>', unsafe_allow_html=True)


def login_hint():
    """비밀번호 칸과 접속하기 버튼 사이 작은 안내 글씨."""
    st.markdown('<div class="login-hint">팀 비밀번호로 들어와 주세요</div>', unsafe_allow_html=True)


def login_foot():
    """접속 화면 아래쪽 가운데: CBTP 배터리산업팀 로고 (2026-12-11 노신: 보안 표시 대신)."""
    uri = _data_uri(LOGO_PATH if THEMES.get(THEME_NAME, {}).get("base") == "dark" else os.path.join(_DIR, "static", "logo_light.png"))
    if uri:
        st.markdown(f'<div class="login-logo-wrap"><img class="login-logo-center" src="{uri}" alt="CBTP 배터리산업팀 로고"></div>',
                    unsafe_allow_html=True)


# 그래프 오른쪽 위 버튼: 그림으로 저장(보고서 붙여넣기용)만 남김
CHART_CONFIG = {"displayModeBar": False, "displaylogo": False, "scrollZoom": False, "doubleClick": False, "toImageButtonOptions": {"format": "png", "scale": 2},
                "modeBarButtonsToRemove": ["zoom2d", "pan2d", "select2d", "lasso2d", "zoomIn2d", "zoomOut2d",
                                           "autoScale2d", "resetScale2d", "toggleSpikelines",
                                           "hoverClosestCartesian", "hoverCompareCartesian"]}


def nice_step(top: float) -> float:
    """보조축 눈금 간격: 4~6칸이 되도록 2·5·10·20·25·50 중에서."""
    for step in (2, 5, 10, 20, 25, 50):
        if top / step <= 6:
            return step
    return 100


def chart_layout(fig, height: int, legend: bool = True):
    """plotly 그래프를 밝은 종이 화면에 맞게 (투명 바탕 · 축 글자 #55514A · 가이드선 #E0DCD3)."""
    fig.update_layout(
        height=height, margin=dict(l=8, r=8, t=36 if legend else 12, b=8), font=CHART_FONT,
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=T["muted"])),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
        hoverlabel=dict(bgcolor=T["panel"], bordercolor=T["line2"], font=dict(color=T["ink"], family=CHART_FONT["family"])),
        showlegend=legend,
        dragmode=False,  # 2026-11-20 사용자: 휴대폰에서 그래프를 잘못 누르면 확대돼 방해 → 확대·이동 막음 (값 보기는 그대로)
    )
    fig.update_xaxes(fixedrange=True, gridcolor=CHART_GRID, zerolinecolor=CHART_GRID, linecolor=T["line"], tickfont=dict(color=T["muted"]),
                     title_font=dict(color=T["muted"], size=12))
    fig.update_yaxes(fixedrange=True, gridcolor=CHART_GRID, zerolinecolor=CHART_GRID, linecolor=T["line"], tickfont=dict(color=T["muted"]),
                     title_font=dict(color=T["muted"], size=12))
    return fig


def is_phone() -> bool:
    """휴대폰으로 들어왔는지 (브라우저가 보낸 User-Agent의 'Mobi'). 표 열 너비처럼 CSS로 못 바꾸는 것에만 씀."""
    try:
        ua = st.context.headers.get("User-Agent", "") or ""
    except Exception:
        return False
    return "Mobi" in ua


# 2026-11-06: 모든 표의 빈 칸 None 제거 및 모든 컬럼 기본 가운데 정렬(center) 적용
def _blank_none(fn):
    import functools
    import streamlit as st

    @functools.wraps(fn)
    def wrap(*a, **k):
        k.setdefault("placeholder", "")
        try:
            data = a[0] if a else k.get("data")
            if hasattr(data, "columns"):
                cfg = dict(k.get("column_config") or {})
                for col in data.columns:
                    if col in cfg:
                        target = cfg[col]
                        if target is not None:
                            if isinstance(target, dict):
                                if target.get("alignment") is None:  # 열 설정에 alignment: None 이 이미 들어 있음
                                    cfg[col] = {**target, "alignment": "center"}
                            else:
                                if hasattr(target, "_alignment"):
                                    setattr(target, "_alignment", "center")
                                if hasattr(target, "alignment"):
                                    setattr(target, "alignment", "center")
                    else:
                        cfg[col] = st.column_config.Column(alignment="center")
                if is_phone():  # 2026-11-20 휴대폰: 'large' 열 하나가 화면을 다 차지해 다른 열이 안 보임 → 보통 너비로
                    for col, target in list(cfg.items()):
                        if isinstance(target, dict) and target.get("width") == "large":
                            cfg[col] = {**target, "width": "medium"}
                k["column_config"] = cfg
        except Exception:
            pass
        return fn(*a, **k)
    return wrap


if not getattr(st.data_editor, "_blank_none", False):
    for _n in ("data_editor", "dataframe"):
        _f = _blank_none(getattr(st, _n))
        _f._blank_none = True
        setattr(st, _n, _f)


# 확대 모드 (2026-12-07 사용자): 노신의 다른 프로그램 '현장 모드'처럼 표를 화면 가득, 칸·줄을 넉넉하게 → 보거나 입력하기 편하게.
# 같은 날 사용자: 확대된 화면이 기본, 스위치는 반대로 '작게 보기' (켜면 예전 작은 화면, 처음엔 '축소 모드'였다가 사용자 요청으로 이름 바꿈).
# 장비 가동 현황 · 장비 사용 등록(표·엑셀식)에 같은 스위치. 한 화면에서 켜면 다른 화면에서도 켜진 채로 (zoom_small).
# 휴대폰(≤640px)은 원래 화면에 맞춰져 있어 스위치를 숨기고 늘 기본 배치.
def zoom_toggle(key: str) -> bool:
    """'작게 보기' 스위치를 그리고, 확대해서 보여 줄지(True)를 돌려줌."""
    wk = f"{key}_small"
    if wk not in st.session_state:
        st.session_state[wk] = bool(st.session_state.get("zoom_small"))
    small = st.toggle("작게 보기", key=wk, help="켜면 표를 예전처럼 작게 보여 줘요",
                      on_change=lambda: st.session_state.update(zoom_small=bool(st.session_state.get(wk))))
    st.session_state["zoom_small"] = bool(small)
    return not small


# 2026-12-15 사용자: 일정 막대 색은 앱 전체 한 규칙 (화면마다 진한·연한 색이 달라 헷갈림).
# 연한 바탕 + 같은 계열 진한 글씨 (왼쪽 선 없음, 2026-12-15 사용자). 내부 = 살구, 외부 업체 = 연보라 (끝난 일정도 같은 색).
# 막대 색은 여기서만 정함 — 장비 사용 등록 표·장비 가동 현황·충방전기 막대 모두 bar_colors 를 씀.
BAR_INNER = ("#FBEBE1", "#9A4A26")  # (바탕, 글씨)
BAR_OUTER = ("#F0EAF6", "#5B3F7A")
NAME_W = 245  # 2026-12-17 사용자 세 번째: 조금 더 작게 (270 → 245). 12-15: 300 → 270. 일정 표 왼쪽 이름 칸 폭: 장비 사용 등록·장비 가동 현황 같게


def bar_colors(inner: bool) -> tuple[str, str]:
    """막대 색 (바탕, 글씨·선): 내부면 살구, 외부 업체면 연보라."""
    return BAR_INNER if inner else BAR_OUTER


# 2026-12-15 사용자: "업체별로 색은 좀 다르면 좋겠는데요" — 장비 가동 현황·장비 사용 등록 표만 업체마다 다른 연한 색.
# 내부(살구)와 헷갈리지 않게 주황·살구 계열은 뺌. (바탕, 글씨) — 글씨는 같은 계열 진한 색이라 잘 읽힘.
COMPANY_PALETTE = [
    BAR_OUTER,                 # 연보라
    ("#E3EFE7", "#2F5D47"),    # 세이지
    ("#E1EDF7", "#2B5780"),    # 하늘
    ("#F7E3EA", "#8A3557"),    # 장미
    ("#F4EDCF", "#6B5512"),    # 버터
    ("#DDF0EE", "#1E625E"),    # 청록
    ("#EAEFD9", "#4F5B1E"),    # 올리브
    ("#F2E4F2", "#7A3A78"),    # 자주
    ("#E5EAEE", "#3E5160"),    # 회청
]


def _company_key(name: str) -> str:
    """같은 업체는 표기가 조금 달라도 같은 색: (주)·주식회사 등과 빈칸을 뺀 이름."""
    n = re.sub(r"\(주\)|㈜|주식회사|\(재\)|\(사\)|재단법인|사단법인|\(유\)|유한회사", "", str(name or ""))
    return re.sub(r"\s+", "", n)


def _pref_slot(key: str, order: dict) -> int:
    """업체가 원래 가지는 색 칸: 업체 정보 번호(ID) 순서 → 이웃한 업체끼리 다른 색. 목록에 없으면 이름으로."""
    if key in order:
        return int(order[key]) % len(COMPANY_PALETTE)
    return int(hashlib.md5(key.encode("utf-8")).hexdigest(), 16) % len(COMPANY_PALETTE)


def company_color_map(names, order: dict | None = None) -> dict[str, tuple[str, str]]:
    """한 달 안에 나오는 외부 업체들 → 색. 업체마다 원래 색 칸이 있고, 같은 달에 같은 칸이 겹치면 빈 칸으로 비켜 줌
    (색 10개보다 업체가 많으면 어쩔 수 없이 겹침). 두 화면 모두 '그 달 전체 실적'으로 만들어서 같은 업체 = 같은 색."""
    order = order or {}
    keys = sorted({k for k in (_company_key(n) for n in names) if k}, key=lambda k: (order.get(k, 10 ** 9), k))
    n = len(COMPANY_PALETTE)
    used: set[int] = set()
    out: dict[str, tuple[str, str]] = {}
    for k in keys:
        p = _pref_slot(k, order)
        slot = next((q % n for q in range(p, p + n) if q % n not in used), p)
        used.add(slot)
        out[k] = COMPANY_PALETTE[slot]
    return out


BUSY_NAME = "사용 중"
BAR_BUSY = ("#ECEAE5", "#8A8578")
# 2026-12-22 사용자: 외부 화면이 회색 하나라 보기 안 좋음 → '사용 중' 칸은 장비 묶음(맨 위 장비)마다 연한 색
BAR_MINE = ("#FFE066", "#5C4300")  # 2026-12-22 사용자: 외부 화면에서 NBTS가 넣은 칸 = 밝은 색
BUSY_TONES = [("#EAF0F8", "#4F6A88"), ("#F0ECF8", "#6A5C96"), ("#F8EBF0", "#8F5570"),
              ("#E9F4EE", "#4F7A64"), ("#F7F0E0", "#85693A"), ("#EDEFF1", "#5A6470")]


def company_bar_colors(name: str, inner: bool, cmap: dict | None = None) -> tuple[str, str]:
    """업체별 막대 색 (바탕, 글씨): 내부 = 살구, 외부 업체 = company_color_map 의 색 (없으면 그 업체 원래 색)."""
    if inner:
        return BAR_INNER
    if name == BUSY_NAME:  # 외부 로그인 화면: 팀이 넣은 실적은 이름 없이 회색 (core/guest.py)
        return BAR_BUSY
    k = _company_key(name)
    if not k:
        return BAR_OUTER
    return (cmap or {}).get(k) or COMPANY_PALETTE[_pref_slot(k, {})]


def zoom_css(key: str, on: bool) -> None:
    """확대 모드 화면 폭 (버튼 줄 밖에서 부름: 빈 칸이 버튼 사이에 끼지 않게)."""
    css = f"@media (max-width:640px){{.st-key-{key}_small{{display:none !important}}}}"
    if on:
        css += ("@media (min-width:641px){.block-container{max-width:none !important;"
                "padding-left:2rem !important;padding-right:2rem !important}}")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


# 2026-12-09 사용자: "칸을 위아래로 더 키워주세요. 화면도 넓은데 좁게 쓸 이유가 없어요!" (수수료 입력 표)
# 표 높이를 화면 높이에 맞춰 아래 끝까지 씀. 줄이 적으면 그 줄 수만큼만 (빈 칸 없이).
# st.data_editor(height="stretch")는 감싼 상자 높이를 따라가므로, 상자 높이를 CSS로 정함.
# (Streamlit 세로 상자는 flex 0% 라서 height만 주면 무시됨 → flex:0 0 auto 같이 줌)
def tall_table(key: str, n_rows: int, top: int = 250, phone_top: int = 150):
    """with tall_table("rec_tbl", len(df)): st.data_editor(..., height="stretch")
    top = 화면 위쪽에서 표 시작까지 대략의 높이(px). 표 아래 끝이 화면 아래 끝에 닿게."""
    rows_h = 38 + 35 * max(1, n_rows) + 3
    st.markdown(
        f"<style>.st-key-{key}{{height:min({rows_h}px, max(360px, calc(100vh - {top}px))) !important;"
        f"flex:0 0 auto !important}}"
        f"@media (max-width:640px){{.st-key-{key}{{height:min({rows_h}px, max(320px, calc(100vh - {phone_top}px))) !important}}}}"
        f".st-key-{key}>.stElementContainer{{flex:1 1 auto;min-height:0}}</style>",
        unsafe_allow_html=True)
    return st.container(key=key, gap=None)
