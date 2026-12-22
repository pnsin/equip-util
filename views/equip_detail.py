"""장비 한 대의 가동 현황: 기본 정보, 기간 지표, 월별 추이, 주요 업체, 실적 목록."""
import datetime as dt
import html

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from core import calc, db, report, seed
from core.terms import w
from ui_style import CHART_CONFIG, T, chart_layout, nice_step, empty_state, page_header, section_bar
from views.common import period_picker

CFG = CHART_CONFIG


_EMPTY = {"", "-", "nan", "none", "모델없음", "없음"}



def _pick_labels(eq, ids: list[int]) -> dict[int, str]:
    """장비 고르기 칸 이름: '장비명 · 장비위치' (2026-12-16 사용자: 이름만 깔끔하게, 위치를 함께).

    i-Tube 번호·#ID 는 붙이지 않음. 이름과 위치가 모두 같을 때만 장비용도(시험/제조/분석)를,
    그래도 같으면 1호기·2호기를 붙임. 위치가 비면 소속 장비의 위치를 따름.
    """
    row = {int(i): r for i, r in zip(eq["id"].astype(int), db.to_records(eq))}
    parent = {i: int(r["parent_id"]) for i, r in row.items() if pd.notna(r.get("parent_id"))}

    def loc(i):
        n = 0
        while not db.to_str(row[i].get("location")) and i in parent and parent[i] in row and n < 10:
            i, n = parent[i], n + 1
        return db.to_str(row[i].get("location"))

    out = {}
    for i in ids:
        nm, lc = db.to_str(row[i].get("name")), loc(i)
        out[i] = f"{nm} · {lc}" if lc else nm
    for extra in ("use", None):
        cnt: dict[str, list[int]] = {}
        for i in ids:
            cnt.setdefault(out[i], []).append(i)
        for lb, same in cnt.items():
            if len(same) < 2:
                continue
            vals = [db.to_str(row[i].get(extra)) for i in same] if extra else []
            if extra and all(vals) and len(set(vals)) == len(same):
                for i, v in zip(same, vals):
                    out[i] = f"{lb} · {v}"
            elif not extra:
                for no, i in enumerate(same, start=1):
                    out[i] = f"{lb} · {no}호기"
    return out

def _val(v) -> str:
    t = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v).strip()
    return "" if t.lower() in _EMPTY else t


_USE_CLS = {"시험": "u-test", "제조": "u-mfg", "분석": "u-ana"}  # 사용목적 색과 같음 (warm light 테마)


def _info_html(r: dict, annual: float) -> str:
    """장비 정보 카드 (2026-12-10 A안): 위에 분류 칩, 아래 3칸 × 2줄 '이름 값'. 빈 값('모델없음' 등)은 숨김."""
    e = html.escape
    use = _val(r.get("use"))
    chips = [("grp", _val(r.get("group"))), ("loc", _val(r.get("location"))), (_USE_CLS.get(use, "loc"), use),
             ("loc", _val(r.get("kind"))), ("loc", _val(r.get("model")))]
    sp = _val(r.get("species"))
    if sp and sp != _val(r.get("name")):
        chips.insert(1, ("loc", sp))
    chip_html = "".join(f"<span class='eqc {c}' title='{e(v)}'>{e(v)}</span>" for c, v in chips if v)
    n = r.get("unit_n")
    hours = annual * (1 if n is None or pd.isna(n) else max(1, int(n)))  # 2026-12-16 주장비 1대당 설정 값 × 묶음 대수
    cols = [[("관리자", _val(r.get("manager"))),
             ("연간 기준시간", f"{hours:,.0f} h")],
            [("i-Tube", _val(r.get("code"))), ("국가연구시설장비", _val(r.get("nfec")))],
            [("자산번호", _val(r.get("asset_no"))), ("제조사", _val(r.get("maker")))]]
    items = [(k, v) for c in cols for k, v in c if v]  # 빈 칸을 빼고 다시 고르게 나눔 (2줄씩, 최대 3칸)
    n_col = min(3, max(1, -(-len(items) // 2)))
    per = -(-len(items) // n_col) if items else 0
    cols = [items[i:i + per] for i in range(0, len(items), per)] if items else []
    body = "".join("<div class='eqkv'>" + "".join(f"<span>{e(k)}</span><b title='{e(v)}'>{e(v)}</b>" for k, v in c)
                   + "</div>" for c in cols)
    return (f"<div class='eqp-info'>{f'<div class=eqchips>{chip_html}</div>' if chip_html else ''}"
            f"<div class='eqkvs' style='--n:{max(len(cols), 1)}'>{body}</div></div>")


def _ago(d: dt.date, today: dt.date) -> str:
    n = (today - d).days
    return "오늘" if n == 0 else (f"{n}일 전" if n > 0 else f"{-n}일 뒤")


def _sub_breakdown(eq: pd.DataFrame, family: list[int], daily: pd.DataFrame, s, e, annual: float,
                   target: float, top: int) -> None:
    """세부장비별 가동률 + 위 장비 합계. 세부장비 시간은 위 장비에 더해지고 위 장비는 하루 8시간까지 (db.day_caps)."""
    fam = eq[eq["id"].isin(family)]  # 장비 목록 순서 = 위 장비 바로 아래 세부장비
    sm = calc.equipment_summary(daily, fam, s, e, annual, eq).set_index("equip_id")
    base = int(fam.loc[fam["id"] == top, "depth"].iloc[0])
    top_used = float(sm.at[top, "사용시간"]) if top in sm.index else 0.0
    rows = []
    for r in fam.itertuples(index=False):
        i = int(r.id)
        u = float(sm.at[i, "사용시간"]) if i in sm.index else 0.0
        a = float(sm.at[i, "가용시간"]) if i in sm.index else 0.0
        util = u / a * 100 if a else 0.0
        d = int(r.depth) - base
        share = u / top_used * 100 if top_used else 0.0
        cls = "top" if i == top else ("leaf" if r.leaf else "mid")
        hit = " hit" if target and util >= target else ""
        name = html.escape(r.name if i == top else r.short)
        note = "합계" if i == top else (f"{share:.0f}%" if top_used else "")
        rows.append(
            f"<div class='sb-r {cls}' style='--d:{d}'><div class='sb-n'>{'' if i == top else '<i></i>'}{name}</div>"
            f"<div class='sb-bar'><b class='{hit}' style='width:{min(util, 100):.1f}%'></b></div>"
            f"<div class='sb-v'>{util:.1f}%</div><div class='sb-h'>{u:,.0f} h</div>"
            f"<div class='sb-s'>{note}</div></div>")
    win = calc.window(daily, s, e)
    own = float(win.loc[win["equip_id"].isin(fam.loc[~fam["leaf"], "id"]), "hours"].sum())
    if own > 0:  # 세부장비가 생기기 전에 위 장비에 바로 넣은 실적
        rows.append(f"<div class='sb-r leaf' style='--d:1'><div class='sb-n'><i></i>(위 장비에 바로 입력)</div>"
                    f"<div class='sb-bar'></div><div class='sb-v'></div><div class='sb-h'>{own:,.0f} h</div>"
                    f"<div class='sb-s'>{own / top_used * 100 if top_used else 0:.0f}%</div></div>")
    section_bar(w("세부장비별 가동률"), sub="세부장비 시간은 위 장비에 더해지지만 위 장비는 하루 8시간까지만 셉니다 · 오른쪽 %는 위 장비 시간 대비")
    head = ("<div class='sb-r sb-head'><div class='sb-n'>장비</div><div class='sb-bar'></div>"
            f"<div class='sb-v'>{html.escape(w('가동률'))}</div><div class='sb-h'>사용시간</div><div class='sb-s'>몫</div></div>")
    st.markdown(f"<div class='sb'>{head}{''.join(rows)}</div>", unsafe_allow_html=True)


@db.snap_cached(max_entries=60)
def _numbers(eid: int, kind: str, s: dt.date, e: dt.date, cutoff: dt.date):
    """이 장비의 날짜별 몫 · 이번 기간 · 직전 기간 · 12개월 추이 (2026-12-22 속도: 데이터가 바뀔 때만 다시 계산)."""
    cfg = db.get_settings()
    eq = db.load_equipment()
    annual = float(cfg.get("annual_hours") or 2000)
    e_eff = calc.effective_end(s, e, cutoff)
    one = eq[eq["id"] == eid]
    family = db.descendants(eq).get(int(eid), [int(eid)])  # 세부장비 실적도 함께
    logs = db.load_logs()
    daily = calc.expand_daily_raw(logs[logs["equip_id"].isin(family)], cfg.get("alloc_mode", "spread"), db.day_caps())
    sm = calc.equipment_summary(daily, one, s, e_eff, annual, eq)
    ps, pe, plabel = calc.compare_period(kind, s, e, e_eff, "직전")
    pv = calc.equipment_summary(daily, one, ps, pe, annual, eq)
    return daily, sm, pv, plabel, calc.trend(daily, one, "월", e_eff, 12, annual, cutoff, eq)


def render() -> None:
    st.markdown("""<style>
    .st-key-detail_sel {max-width: 640px; margin: 0 auto 6px; width: 100%;}
    .st-key-detail_sel [data-baseweb="select"] > div {font-size: .98rem; font-weight: 600; min-height: 44px;}
    .eqp {margin: .2rem 0 1rem; container-type: inline-size;}
    .eqp-row1 {display: grid; grid-template-columns: 2.1fr 1fr; gap: 14px; margin-bottom: 14px;}
    .eqp-row2 {display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 14px;}
    .eqp-info, .eqp-util, .eqt {background: var(--panel); border: 1px solid var(--line); border-radius: 16px;
      box-shadow: var(--card-shadow); min-width: 0;}
    .eqp-info {padding: 1.1rem 1.4rem; display: flex; flex-direction: column; justify-content: center; gap: 1rem;}
    .eqchips {display: flex; flex-wrap: wrap; gap: 6px; justify-content: center;}
    .eqc {padding: 4px 12px; border-radius: 999px; font-size: .8rem; font-weight: 600; background: var(--panel2);
      color: #3F3D38; max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;}
    .eqc.grp {background: var(--panel); color: var(--ink); box-shadow: inset 0 0 0 1px var(--line); font-weight: 700;}
    .eqc.u-test {background: #FDE8E4; color: #9A3412;} .eqc.u-mfg {background: #E6F2EC; color: #1E4D3B;}
    .eqc.u-ana {background: #EFEBF8; color: #4C3575;}
    .eqkvs {display: grid; grid-template-columns: repeat(var(--n), minmax(0, 1fr));}
    .eqkv {display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.3fr); gap: .8rem .8rem; align-items: baseline;
      padding: .1rem 1rem; border-left: 1px solid var(--line);}
    .eqkv:first-child {border-left: none;}
    .eqkv span {text-align: right; font-size: .78rem; color: var(--dim); white-space: nowrap;}
    .eqkv b {font-size: .9rem; font-weight: 600; color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
      font-variant-numeric: tabular-nums;}
    .eqp-util {padding: 1.1rem 1.5rem; text-align: center; display: flex; flex-direction: column; justify-content: center; gap: .45rem;
      background: linear-gradient(180deg, var(--panel) 0%, var(--accent-bg) 140%);
      border-color: color-mix(in srgb, var(--accent) 28%, var(--line));}
    .eqp-util .l, .eqt .l {font-size: .8rem; color: var(--muted);}
    .eqp-util .big {font-size: 2.7rem; font-weight: 800; color: var(--accent-hi); letter-spacing: -.02em; line-height: 1.1;
      font-variant-numeric: tabular-nums;}
    .eqbar {position: relative; height: 8px; border-radius: 99px; background: var(--panel2); margin-top: .2rem;}
    .eqbar i {display: block; height: 100%; border-radius: 99px; background: var(--accent);}
    .eqbar u {position: absolute; top: -4px; width: 2px; height: 16px; margin-left: -1px; border-radius: 2px; background: var(--ink);}
    .eqgoal {display: flex; justify-content: space-between; font-size: .76rem; color: var(--dim);}
    .eqgoal b {font-weight: 700;} .eqgoal b.ok {color: var(--ok);} .eqgoal b.ng {color: var(--accent-hi);}
    .eqcmp {font-size: .74rem; color: var(--dim);}
    .eqcmp.up {color: var(--ok);} .eqcmp.dn {color: var(--accent-hi);}
    .eqt {padding: 1rem .8rem; text-align: center; display: flex; flex-direction: column; justify-content: center; gap: .3rem;
      min-height: 6.6rem; transition: all .25s ease;}
    .eqt:hover {transform: translateY(-2px); box-shadow: var(--shadow);}
    .eqt .v {font-size: 1.6rem; font-weight: 700; color: var(--ink); font-variant-numeric: tabular-nums; white-space: nowrap;}
    .eqt .v small {font-size: .95rem; font-weight: 600; color: var(--muted); margin-left: 3px;}
    .eqt .v .none {font-size: 1.1rem; color: var(--dim); font-weight: 600;}
    .eqt .s {font-size: .76rem; color: var(--dim);}
    @container (max-width: 1180px) {.eqp-row1 {grid-template-columns: 1fr;} .eqp-util {padding: 1rem 2rem;}}  /* 좁으면 정보 카드를 위아래로 */
    @media (max-width: 640px) {  /* 휴대폰: 정보는 세로로 묶음마다 선, 지표 카드는 2칸씩 */
      .st-key-detail_sel {max-width: none;}
      /* 장비 고르기: '이름 · 위치'가 길어 휴대폰에서는 글자를 조금 작게 (목록 줄 높이는 Streamlit 고정이라 두 줄은 안 됨) */
      .st-key-detail_sel [data-baseweb="select"] > div, [role="option"] [data-item-hl] {font-size: .84rem;}
      .eqp-row1, .eqp-row2 {gap: 10px;} .eqp-row1 {margin-bottom: 10px;}
      .eqp-row2 {grid-template-columns: repeat(2, minmax(0, 1fr));}
      .eqp-info {padding: .9rem .8rem;}
      .eqkvs {grid-template-columns: 1fr; gap: .7rem;}
      .eqkv {border-left: none; border-top: 1px solid var(--line); padding: .7rem 0 0; gap: .6rem .7rem;}
      .eqkv:first-child {border-top: none; padding-top: 0;}
      .eqkv b {white-space: normal; overflow-wrap: anywhere; word-break: keep-all; font-size: .85rem;}
      .eqp-util .big {font-size: 2.3rem;}
      .eqt {min-height: 5.6rem; padding: .8rem .5rem;} .eqt .v {font-size: 1.25rem;} .eqt .v small {font-size: .8rem;}
    }
    .sb {background: var(--panel); border: 1px solid var(--line); border-radius: 16px; padding: .5rem .9rem; margin-bottom: .6rem;}
    .sb-r {display: grid; grid-template-columns: minmax(150px, 1.6fr) minmax(90px, 2fr) 64px 76px 48px; gap: .7rem;
      align-items: center; padding: .42rem 0; border-bottom: 1px dashed var(--line); font-size: .88rem;}
    .sb-r:last-child {border-bottom: none;}
    .sb-head {font-size: .72rem; color: var(--muted); padding: .2rem 0 .35rem;}
    .sb-n {padding-left: calc(var(--d, 0) * 18px - 18px); min-width: 0; overflow: hidden; text-overflow: ellipsis;
      white-space: nowrap; color: var(--ink); display: flex; align-items: center; gap: 6px;}
    .sb-r.top .sb-n {padding-left: 0; font-weight: 800;}
    .sb-r.mid .sb-n {font-weight: 700;}
    .sb-n i {flex: none; width: 7px; height: 7px; border-radius: 50%; background: var(--accent);
      opacity: .35;}
    .sb-r.leaf .sb-n i {opacity: .8; background: var(--accent-hi);}
    .sb-bar {height: 9px; border-radius: 999px; background: var(--accent-bg); overflow: hidden;}
    .sb-head .sb-bar {background: none;}
    .sb-bar b {display: block; height: 100%; border-radius: 999px; background: color-mix(in srgb, var(--accent) 55%, #fff);}
    .sb-r.top .sb-bar b {background: var(--accent);}
    .sb-bar b.hit {background: var(--accent);}
    .sb-v {text-align: right; font-weight: 700; color: var(--ink); font-variant-numeric: tabular-nums;}
    .sb-h, .sb-s {text-align: right; color: var(--muted); font-size: .8rem; font-variant-numeric: tabular-nums;}
    @media (max-width: 640px) {.sb-r {grid-template-columns: minmax(110px, 1.4fr) 1fr 56px; } .sb-h, .sb-s {display: none;}}
    </style>""", unsafe_allow_html=True)
    cfg = db.get_settings()
    eq = db.load_equipment()
    logs_all = db.load_logs()
    annual = float(cfg.get("annual_hours") or 2000)
    target = float(report.kpi(cfg, dt.date.today().year)["util_total"] or 0)  # 2026-11-19 설정 › KPI 목표
    if eq.empty:
        empty_state("등록된 장비가 없습니다", "'정보 › 장비'에서 먼저 장비를 추가하세요.")
        return

    top_ids = set(eq.loc[eq["parent_id"].isna(), "id"].astype(int)) if "parent_id" in eq else set()
    ids = [i for i in eq["id"].astype(int) if not top_ids or i in top_ids]  # 주장비만 고름 (세부장비는 아래 표로)
    label_of = dict(zip(eq["id"].astype(int), eq["label"]))
    pick_of = _pick_labels(eq, ids)
    want = st.session_state.pop("detail_equip", None)
    if want in label_of:  # 세부장비로 들어오면 그 주장비를 보여 줌
        fam = db.descendants(eq)
        st.session_state.detail_sel = next((t for t in ids if int(want) in fam.get(t, [t])), int(want))
    if st.session_state.get("detail_sel") not in ids:
        st.session_state.detail_sel = ids[0]
    years = sorted({d.year for d in logs_all["start_date"].dropna()}) if not logs_all.empty else []
    h1, h2, h3 = st.columns([0.8, 1.45, 0.95], vertical_alignment="center")  # 2026-12-10 사용자: 장비 칸은 제목줄 가운데, 알맞은 폭
    with h1:
        page_header("장비별 가동률", "현황")
    with h3:
        s, e, label, kind = period_picker("detail", ["월", "분기", "연"], "연", years=years, align="right",
                                       labels=False)  # 2026-12-11 사용자: 제목 줄에는 칸 이름 없이  # 2026-11-19 사용자: 월·분기·연만
    with h2:
        eid = st.selectbox("장비", ids, format_func=pick_of.get, key="detail_sel", label_visibility="collapsed",
                           placeholder="장비 검색")
    r = eq[eq["id"] == eid].iloc[0].to_dict()

    cutoff = dt.date.today()
    e_eff = calc.effective_end(s, e, cutoff)
    family = db.descendants(eq).get(int(eid), [int(eid)])  # 세부장비 실적도 함께
    logs = logs_all[logs_all["equip_id"].isin(family)]
    daily, sm, pv, plabel, tr = _numbers(int(eid), kind, s, e, cutoff)
    row = sm.iloc[0] if not sm.empty else None
    prev_util = float(pv.iloc[0]["가동률"] or 0) if not pv.empty else 0.0
    prev_n = int(pv.iloc[0]["건수"] or 0) if not pv.empty else 0

    # 2026-12-10 A안: 왼쪽 장비 정보 + 오른쪽 가동률(목표 막대), 아래 같은 크기 카드 4개. 숫자는 KPI 계산 그대로.
    E = html.escape
    util = float(row["가동률"] or 0) if row is not None else 0.0
    used = float(row["사용시간"] or 0) if row is not None else 0.0
    avail = float(row["가용시간"] or 0) if row is not None else 0.0
    fee = float(row["사용료"] or 0) if row is not None else 0.0
    cnt = int(row["건수"] or 0) if row is not None else 0
    goal = ""
    if target:
        gap = util - target
        msg = f"목표 달성 +{gap:.1f}%p" if gap >= 0 else f"목표까지 {-gap:.1f}%p"
        goal = (f"<div class='eqbar'><i style='width:{min(util, 100):.1f}%'></i><u style='left:{min(target, 100):.1f}%'></u></div>"
                f"<div class='eqgoal'><span>목표 {target:g}%</span><b class='{'ok' if gap >= 0 else 'ng'}'>{E(msg)}</b></div>")
    who = {"연": "작년", "분기": "전 분기", "월": "전월"}.get(kind, "직전 기간")
    if prev_n == 0:
        cmp_txt = f"<span class='eqcmp'>{who} 같은 기간 기록 없음</span>"
    else:
        d = util - prev_util
        arrow = "▲" if d > 0 else ("▼" if d < 0 else "")
        cmp_txt = (f"<span class='eqcmp {'up' if d > 0 else ('dn' if d < 0 else '')}' title='{E(plabel)} {prev_util:.1f}%'>"
                   f"{who} 같은 기간보다 {arrow} {abs(d):.1f}%p</span>")
    upto = f" · {e_eff:%m/%d}까지" if e_eff < e else ""
    past = logs[logs["start_date"] <= pd.Timestamp(cutoff)]
    last = past["end_date"].max() if not past.empty else None
    if last is not None and pd.notna(last):
        ld = min(last.date(), cutoff)
        wd = "월화수목금토일"[ld.weekday()]
        last_v = (f"{ld.month}.{ld.day}<small>({wd})</small>" if ld.year == cutoff.year
                  else f"{ld:%Y.%m.%d}")
        last_s = _ago(ld, cutoff)
    else:
        last_v, last_s = "<span class='none'>기록 없음</span>", ""

    def tile(lbl, val, sub=""):
        return (f"<div class='eqt'><div class='l'>{E(lbl)}</div><div class='v'>{val}</div>"
                f"<div class='s'>{sub or '&nbsp;'}</div></div>")

    st.markdown(
        "<div class='eqp'>"
        f"<div class='eqp-row1'>{_info_html(r, annual)}"
        f"<div class='eqp-util'><div class='l'>{E(label)} {E(w('가동률'))}{E(upto)}</div>"
        f"<div class='big'>{util:.1f}%</div>{goal}{cmp_txt}</div></div>"
        "<div class='eqp-row2'>"
        + tile("사용시간", f"{used:,.0f}<small>h</small>", f"가용 {avail:,.0f} h 중")
        + tile("수수료", f"{fee:,.0f}<small>원</small>")
        + tile("실적", f"{cnt:,}<small>건</small>")
        + tile("최근 사용일", last_v, last_s)
        + "</div></div>", unsafe_allow_html=True)

    if len(family) > 1:
        _sub_breakdown(eq, family, daily, s, e_eff, annual, target, int(eid))

    # 월별 추이 (최근 12개월)
    section_bar("월별 추이", sub="최근 12개월")
    if not tr.empty:
        fig = go.Figure()
        fig.add_bar(x=tr["기간"], y=tr["사용시간"], name="사용시간(h)", marker_color=T["accent"], opacity=0.9,
                    hovertemplate="%{x}<br>%{y:,.0f} h<extra></extra>")
        fig.add_scatter(x=tr["기간"], y=tr["가동률"], name=w("가동률(%)"), yaxis="y2", mode="lines+markers",
                        line=dict(color=T["ok"], width=2.5), hovertemplate=w("%{x}<br>가동률 %{y:.1f}%<extra></extra>"))
        if target:
            fig.add_scatter(x=tr["기간"], y=[target] * len(tr), name=f"목표 {target:.0f}%", yaxis="y2", mode="lines",
                            line=dict(color=T["muted"], width=1, dash="dot"), hoverinfo="skip")
        top = max([target] + [v for v in tr["가동률"] if pd.notna(v)] + [10]) * 1.15
        fig.update_layout(xaxis=dict(type="category"), yaxis=dict(title="사용시간(h)", rangemode="tozero"),
                          yaxis2=dict(title=w("가동률(%)"), overlaying="y", side="right", range=[0, top],
                                      tickmode="linear", tick0=0, dtick=nice_step(top), ticksuffix="%",
                                      showgrid=False))
        st.plotly_chart(chart_layout(fig, 300), width="stretch", config=CFG)

    rows = logs[(logs["start_date"] <= pd.Timestamp(e_eff)) & (logs["end_date"] >= pd.Timestamp(s))]
    tbl_h = min(420, 38 + 35 * len(rows))  # 2026-11-19 사용자: 주요 업체 그래프를 옆 '이 기간 실적' 표와 같은 길이로
    c1, c2 = st.columns([1, 1.6])
    with c1:
        section_bar("주요 업체")
        b = calc.breakdown(daily, logs, s, e_eff, "company").head(8)
        if b.empty:
            st.caption("이 기간에 실적이 없습니다.")
        else:
            b = b.iloc[::-1]
            fig = go.Figure(go.Bar(x=b["사용시간"], y=b["company"], orientation="h", marker_color=T["accent"],
                                   hovertemplate="%{y}<br>%{x:,.0f} h<extra></extra>"))
            chart_layout(fig, max(180, tbl_h), legend=False).update_layout(bargap=0.45, margin=dict(t=4, b=4))
            st.plotly_chart(fig, width="stretch", config=CFG)
    with c2:
        section_bar("이 기간 실적", sub="최근 순")
        if rows.empty:
            st.caption("이 기간에 실적이 없습니다.")
        else:
            rows = rows.assign(purpose=rows["purpose"].map(seed.purpose_label))  # 2026-12-11 사용자: 저장값 '생산' → 화면은 '제조'
            st.dataframe(rows[["start_date", "end_date", "company", "purpose", "hours", "fee", "created_by"]].rename(
                columns={"start_date": "시작일", "end_date": "종료일", "company": "업체", "purpose": "목적",
                         "hours": "시간(h)", "fee": "수수료", "created_by": "담당자"}),
                hide_index=True, width="stretch", height=tbl_h,
                column_config={"시작일": st.column_config.DateColumn(format="YYYY-MM-DD"),
                               "종료일": st.column_config.DateColumn(format="YYYY-MM-DD"),
                               "수수료": st.column_config.NumberColumn(format="%d")})
