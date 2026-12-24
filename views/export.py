import base64
import datetime as dt
from pathlib import Path

import pandas as pd
import streamlit as st

from core import calc, db, itube, report, rules, seed
from views.common import period_picker
from ui_style import empty_state, page_header, section_bar
from core.terms import w

UTIL_PCT = w("가동률(%)")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


NO_CODE = "-"  # i-Tube 번호가 없는 장비의 장비번호 칸
TEMPLATE_PATH = Path(__file__).resolve().parent.parent / "assets" / "itube_template.xlsx"


def itube_template(cfg: dict) -> bytes | None:
    """설정에서 올린 공식 양식, 없으면 앱에 들어 있는 i-Tube 양식(equip_log_template)."""
    if cfg.get("template_b64"):
        return base64.b64decode(cfg["template_b64"])
    return TEMPLATE_PATH.read_bytes() if TEMPLATE_PATH.exists() else None


def itube_selection(logs: pd.DataFrame, s: dt.date, e: dt.date, *, start_only: bool = True,
                    types: list[str] | None = None, labels: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """i-Tube 양식에 넣을 실적과, ITUBE번호가 없어 뺀 실적.

    start_only: 사용시작일이 기간 안에 있는 실적만 (아니면 기간과 겹치는 실적 모두).
    세부장비 실적은 ITUBE번호가 있는 상위 장비 이름으로 올립니다.
    """
    if logs.empty:
        return logs, logs
    if start_only:
        sel = logs[(logs["start_date"] >= pd.Timestamp(s)) & (logs["start_date"] <= pd.Timestamp(e))]
    else:
        sel = logs[(logs["start_date"] <= pd.Timestamp(e)) & (logs["end_date"] >= pd.Timestamp(s))]
    # 2026-11-24 사용자: 아직 오지 않은 날짜의 실적은 빼기 (미리 넣어 둔 일정이 실적으로 오해될 수 있어서).
    # 끝나는 날이 오늘 뒤인 실적(진행 중인 기간 실적 포함)은 끝난 뒤에 나옴.
    today = pd.Timestamp(dt.date.today())
    sel = sel[sel["end_date"].fillna(sel["start_date"]) <= today]
    if types:
        sel = sel[sel["usage_type"].isin(types)]
    if labels:
        sel = sel[sel["purpose"].map(seed.purpose_label).isin(labels)]
    sel = sel.sort_values(["start_date", "equip_name", "id"]).copy()
    no_code = sel[sel["itube_code"] == ""]
    sel = sel.copy()
    has = sel["itube_code"] != ""
    sel.loc[has, "equip_name"] = sel.loc[has, "itube_name"]
    sel.loc[has, "equip_code"] = sel.loc[has, "itube_code"]
    if (~has).any():
        # 2026-11-23: i-Tube에 등록이 안 되는 시설(드라이룸 등)도 기록용으로 넣음.
        # 장비명 = 맨 위 장비 이름 (사용자: 세부장비 이름 말고 상위 이름), 장비번호 '-'
        eq = db.load_equipment()
        root = dict(zip(eq["id"], eq["root_id"])) if "root_id" in eq else {}
        name = dict(zip(eq["id"], eq["name"]))
        top = sel.loc[~has, "equip_id"].map(lambda v: root.get(int(v), int(v)) if pd.notna(v) else v)
        sel.loc[~has, "equip_name"] = [name.get(t) or n for t, n in zip(top, sel.loc[~has, "equip_name"])]
        sel.loc[~has, "equip_code"] = NO_CODE
    # 2026-11-23 사용자: 가동률 시트에는 모두 '주장비' (부장비로 등록된 장비도)
    sel["equip_kind"] = "주장비"
    # 2026-12-17: i-Tube 한 줄 단위(ITUBE번호 장비, 없으면 맨 위 장비)의 하루 최대 = 8시간 × 묶인 대수 (itube.split_days)
    eq_all = db.load_equipment()
    caps = db.day_caps(eq_all)
    unit = dict(zip(eq_all["id"].astype(int), eq_all["itube_id"])) if "itube_id" in eq_all else {}
    top_of = dict(zip(eq_all["id"].astype(int), eq_all["root_id"])) if "root_id" in eq_all else {}

    def _limit(v):
        if pd.isna(v):
            return None
        u = unit.get(int(v))
        u = int(u) if u is not None and pd.notna(u) else int(top_of.get(int(v), v))
        return caps.get(u, (None,))[0]
    sel["day_limit"] = sel["equip_id"].map(_limit)
    # 2026-12-24 사용자: 날짜순이면 한 장비 줄이 흩어져 '장비 사용 등록'과 맞춰 보기 어려움 →
    # 엑셀 줄 순서 = 장비 목록 순서(i-Tube 한 줄 단위) → 날짜 (itube.prepare)
    pos = {int(i): k for k, i in enumerate(eq_all["id"])}

    def _order(v):
        if pd.isna(v):
            return len(pos)
        u = unit.get(int(v))
        u = int(u) if u is not None and pd.notna(u) and int(u) else int(top_of.get(int(v), v))
        return pos.get(u, len(pos))
    sel["equip_order"] = sel["equip_id"].map(_order)
    sel = fill_dept_from_staff(sel, db.staff_depts())
    return fill_from_companies(sel, db.load_companies()), no_code


def kpi_daily(logs: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """가동률(KPI)과 같은 날짜별 몫: 주장비 하루 최대 8시간·주말·공휴일 0 (i-Tube 줄 시간에 씀, 2026-12-17)."""
    return calc.expand_daily(logs, cfg.get("alloc_mode", "spread"), db.day_caps())


@db.snap_cached
def _ready(s: dt.date, e: dt.date, picked: tuple[str, ...], today: dt.date) -> tuple[list[dict], list[dict]]:
    """i-Tube 엑셀에 들어갈 줄과 빠지는 실적 (2026-12-22 속도: 같은 기간·분야면 실적이 바뀔 때만 다시 만듦)."""
    logs = db.load_logs()
    sel = _in_fields(itube_selection(logs, s, e, start_only=True)[0], picked)
    records, daily = db.to_records(sel), calc.daily_all()
    return itube.prepare(records, _history(logs), daily) if records else [], itube.left_out(records, daily)


def _in_fields(sel: pd.DataFrame, picked) -> pd.DataFrame:
    """고른 분야의 실적만 (안 고르면 전체)."""
    if not picked:
        return sel
    field_of = equip_fields(db.load_equipment())
    return sel[sel["equip_id"].map(lambda v: field_of.get(int(v), "기타")).isin(picked)]


def _history(logs: pd.DataFrame) -> list[dict]:
    """빈 지원개요·제품명을 채울 때 참고할 전체 실적 (업체·i-Tube 장비·내용만)."""
    cols = [c for c in ("id", "start_date", "itube_code", "company", "dept", "purpose", "detail", "product") if c in logs]
    return db.to_records(logs[cols]) if not logs.empty else []


def fill_dept_from_staff(sel: pd.DataFrame, depts: dict[str, str]) -> pd.DataFrame:
    """내부부서명 = 실적 담당자의 부서 (팀원 정보). 담당자 부서를 모르면 실적에 적힌 값 그대로 (2026-12-14)."""
    if sel.empty or "created_by" not in sel or not depts:
        return sel
    sel = sel.copy()
    staff = sel["created_by"].map(lambda v: depts.get(db.to_str(v), ""))
    sel["dept"] = staff.where(staff != "", sel.get("dept", ""))
    return sel


def fill_from_companies(sel: pd.DataFrame, comp: pd.DataFrame) -> pd.DataFrame:
    """실적에 비어 있는 사업자등록번호·업종·품목을 업체 목록(같은 이름)에서 채움.

    실적을 먼저 넣고 업체 번호를 나중에 알게 된 경우에도 i-Tube 파일에 번호가 들어가게 (2026-11-20).
    """
    if sel.empty or comp.empty:
        return sel
    by_name = {db.to_str(r["name"]): r for r in comp.to_dict("records") if db.to_str(r.get("name"))}
    sel = sel.copy()
    for col in ("brn", "industry", "item", "sub_item"):
        if col not in sel or col not in comp:
            continue
        cur = sel[col].map(db.to_str)
        sel[col] = [c if c else db.to_str(by_name.get(db.to_str(n), {}).get(col))
                    for c, n in zip(cur, sel["company"])]
    return sel


def _itube_filename(cfg: dict, s: dt.date, e: dt.date) -> str:
    months = f"{s.month:02d}" if (s.year, s.month) == (e.year, e.month) else f"{s.month:02d}~{e.month:02d}"
    name = f"equip_log_template_{cfg.get('org_name', '')}_{s:%y}.{months}월 장비실적"
    if cfg.get("org_suffix"):
        name += f"_{cfg['org_suffix']}"
    return name + ".xlsx"


BTN_W = 320  # 2026-12-10 사용자: 내려받기 버튼이 좌우로 너무 길어 보기 좋은 폭으로 가운데에 둠


def _btn_row(key: str):
    """내려받기 버튼을 가운데에 두는 줄."""
    return st.container(horizontal=True, horizontal_alignment="center", key=f"{key}_dlrow")


def _common(title: str, key: str):
    page_header(title, "실적")
    cfg = db.get_settings()
    logs = db.load_logs()
    eq = db.load_equipment()
    years = sorted({d.year for d in logs["start_date"].dropna()}) if not logs.empty else []

    s, e, label, _ = period_picker(key, ["직접 지정", "월", "분기", "반기", "연"], "직접 지정",
                                   completed=True, years=years)
    section_bar(label, sub=f"{s:%Y-%m-%d} ~ {e:%Y-%m-%d}", first=True)
    return cfg, logs, eq, s, e, label


def render_itube() -> None:
    cfg, logs, eq, s, e, label = _common("i-Tube 장비일지", "itube")
    c1, c2 = st.columns(2)
    basis = c1.radio("포함 기준", ["사용시작일이 기간 안에 있는 실적", "기간과 겹치는 실적 모두"], horizontal=False)
    types = c2.multiselect("활용유형", sorted(t for t in logs["usage_type"].unique() if t), placeholder="전체")
    sel, no_code = itube_selection(logs, s, e, start_only=basis.startswith("사용시작일"), types=types)
    m1, m2, m3 = st.columns(3)
    m1.metric("건수", f"{len(sel):,}")
    daily = kpi_daily(logs, cfg)
    rows = itube.prepare(sel.to_dict("records"), _history(logs), daily) if not sel.empty else []
    m2.metric("사용시간", f"{sum(itube._cell_value('hours', r) or 0 for r in rows):,.0f} h")
    m3.metric("수수료", f"{sel['fee'].sum():,.0f} 원")

    if not no_code.empty:
        names = ", ".join(sorted(set(no_code["equip_name"])))
        st.caption(f"ITUBE번호가 없는 장비 실적 {len(no_code)}건은 장비번호 '-'로 들어가요: {names}")
    records = sel.to_dict("records")
    issues = []
    for r in records:
        for msg in rules.validate(r):
            issues.append({"시작일": r["start_date"].date(), "장비": r["equip_name"], "기관": r["company"], "문제": msg})
    if len(records) > 1000:
        st.warning("i-Tube는 한 번에 1000건까지만 올릴 수 있습니다. 기간을 나눠서 내려받으세요.")
    if issues:
        st.warning(f"i-Tube 규칙에 맞지 않는 항목 {len(issues)}개",
                   icon=":material/warning:")
        st.dataframe(pd.DataFrame(issues), hide_index=True, width="stretch")
    elif records:
        st.success("i-Tube 업로드 규칙 통과", icon=":material/verified:")

    fname = st.text_input("파일 이름", value=_itube_filename(cfg, s, e))
    template = itube_template(cfg)
    if records:
        pairs = [(n, c) for n, c in zip(eq["name"], eq["code"]) if c]
        hist = _history(logs)
        data = lambda records=records, pairs=pairs, template=template, hist=hist, daily=daily: itube.make_itube_file(  # noqa: E731
            records, pairs, template, hist, daily)
        with _btn_row("itube"):
            st.download_button("i-Tube 장비일지 내려받기", data=data, file_name=fname, mime=XLSX,
                               type="primary", width=BTN_W, icon=":material/download:")
        with st.expander("미리보기"):
            st.dataframe(sel[["purpose", "usage_type", "company", "equip_name", "equip_code", "start_date",
                              "end_date", "hours", "fee"]].rename(columns={
                "purpose": "사용목적", "usage_type": "활용유형", "company": "기업명", "equip_name": "장비명",
                "equip_code": "장비번호", "start_date": "시작일", "end_date": "종료일", "hours": "사용시간",
                "fee": "수수료"}), hide_index=True, width="stretch",
                column_config={"시작일": st.column_config.DateColumn(format="YYYY-MM-DD"),
                               "종료일": st.column_config.DateColumn(format="YYYY-MM-DD")})
    else:
        empty_state("이 기간에 실적이 없습니다")


def render_report() -> None:
    cfg, logs, eq, s, e, label = _common(w("가동률 분석 보고서"), "report")
    annual = float(cfg.get("annual_hours") or 2000)
    target = float(report.kpi(cfg, s.year)["util_total"] or 0)  # 2026-11-19 설정 › KPI 목표
    cutoff = dt.date.today()
    daily = calc.expand_daily(logs, cfg.get("alloc_mode", "spread"), db.day_caps())
    e_eff = calc.effective_end(s, e, cutoff)
    summary = calc.equipment_summary(daily, eq, s, e_eff, annual)
    tot = calc.totals(summary)

    months = []
    cur = dt.date(s.year, s.month, 1)
    while cur <= e_eff:
        _, me, _ = calc.period_bounds("월", cur)
        t = calc.totals(calc.equipment_summary(daily, eq, max(cur, s), min(me, e_eff), annual))
        months.append({"월": f"{cur:%Y-%m}", "사용시간": t["used"], "가용시간": t["avail"],
                       UTIL_PCT: t["util"], "수수료": t["fee"]})
        cur = me + dt.timedelta(days=1)
    monthly = pd.DataFrame(months)
    in_period = logs[(logs["start_date"] <= pd.Timestamp(e)) & (logs["end_date"] >= pd.Timestamp(s))]
    by_purpose = calc.breakdown(daily, logs, s, e_eff, "purpose").rename(columns={"purpose": "사용목적"})
    by_type = calc.breakdown(daily, logs, s, e_eff, "usage_type").rename(columns={"usage_type": "활용유형"})

    m1, m2, m3, m4 = st.columns(4)
    m1.metric(w("평균 가동률"), f"{tot['util']:.1f}%")
    m2.metric("사용시간", f"{tot['used']:,.0f} h")
    m3.metric("가용시간", f"{tot['avail']:,.0f} h")
    m4.metric("수수료", f"{tot['fee']:,.0f} 원")
    if e_eff < e:
        st.caption(f"{cutoff:%m/%d}까지 집계")
    st.dataframe(monthly, hide_index=True, width="stretch",
                 column_config={UTIL_PCT: st.column_config.NumberColumn(format="%.1f"),
                                "사용시간": st.column_config.NumberColumn(format="%.1f"),
                                "가용시간": st.column_config.NumberColumn(format="%.1f"),
                                "수수료": st.column_config.NumberColumn(format="%d")})
    args = (label, summary, tot, monthly, by_purpose, by_type, in_period, target, annual)
    data = lambda args=args: itube.make_report(*args)  # noqa: E731 - 누를 때만 만듦
    with _btn_row("report"):
        st.download_button(w("가동률 분석 보고서 내려받기"), data=data, mime=XLSX, type="primary",
                           icon=":material/download:", width=BTN_W,
                           file_name=w(f"장비가동률_분석_{label.replace(' ', '')}.xlsx"))


# ── 실적 내려받기 (i-Tube 업로드 양식 equip_log_template) ──────────────

LABELS = ["시험", "제조", "분석", "교육", "지원"]
# 2026-11-23 사용자: 분야를 담당자(센터)별로 나눔. 충방전기만 센터 셋으로, 제조는 오창(제조검증·MV)·문백.
# 항목이 많아 버튼 대신 목록에서 여러 개 고름.
# 2026-11-23 사용자: 이름이 눈에 잘 들어오게 "무엇 · 어디" 순서로, 어디는 정확한 센터명 "지역.센터명"으로.
_PLACE = {db.CENTERS[0]: "오창." + db.CENTERS[0], db.CENTERS[1]: "오창." + db.CENTERS[1], db.CENTERS[2]: "문백." + db.CENTERS[2]}
_KINDS = [("환경시험", "시험"), ("충방전", "충방전"), ("제조", "제조"), ("분석", "분석")]
# 2026-12-23 사용자: 목록은 시험별이 아니라 센터별로 정렬 (센터 안에서 환경시험·충방전·제조·분석 순)
FIELDS = [f"{k} · {_PLACE[c]}" for c in db.CENTERS for k, _ in _KINDS] + ["기타"]


def equip_fields(eq: pd.DataFrame) -> dict[int, str]:
    """장비 ID → 분야 '무엇 · 지역.센터명'. 구분(시험·충방전·제조·분석)은 장비 가동 현황과 같은 규칙.

    세부장비는 맨 위 장비의 구분을 따름 (예: 충방전기 시스템 아래 에이징 챔버 → 충방전, 분석기 아래 항온항습기 → 분석)."""
    from core import status
    grp = status.device_group(eq, db.load_channels())
    cen = db.equip_centers(eq)
    root = {int(i): int(r) for i, r in zip(eq["id"], eq["root_id"]) if pd.notna(r) and int(r)} if "root_id" in eq else {}
    kind = {"시험": "환경시험", status.CHARGER: "충방전", "제조": "제조", "분석": "분석"}
    out = {}
    for i in eq["id"].astype(int):
        g = grp.get(root.get(i, i), grp.get(i, "기타"))
        c = cen.get(i, "") or cen.get(root.get(i, i), "")
        out[i] = f"{kind[g]} · {_PLACE[c]}" if g in kind and c in _PLACE else "기타"
    return out


def _tidy_fields(k: str) -> None:
    """'전체'와 다른 분야를 같이 고르지 않게: 방금 고른 쪽만 남김."""
    cur = list(st.session_state.get(k) or [])
    prev = st.session_state.get(f"_{k}_prev", ["전체"])
    if "전체" in cur and len(cur) > 1:
        cur = ["전체"] if "전체" not in prev else [f for f in cur if f != "전체"]
    st.session_state[k] = cur
    st.session_state[f"_{k}_prev"] = cur


_CNT_JS = """<script>
(() => {
  const w = window.parent || window;
  w.__itubeCnt = %s;
  if (w.__itubeCntObs) { w.__itubeCntObs(); return; }
  const doc = w.document;
  const st = doc.createElement('style');
  st.textContent = `[role=option][data-cnt]{display:flex;align-items:center}
[role=option][data-cnt]::after{content:attr(data-cnt);margin-left:auto;padding-left:24px;font-size:.78rem;color:#55514A}
[role=option][data-zero]{opacity:.4}`;
  doc.head.appendChild(st);
  const hide = () => doc.querySelectorAll('[data-testid=stHtml] > script').forEach(sc => {
    if (sc.textContent.includes('__itubeCnt')) sc.closest('[data-testid=stElementContainer]').style.display = 'none';
  });
  const run = () => { hide(); doc.querySelectorAll('[role=option]').forEach(o => {
    const n = w.__itubeCnt[o.textContent.trim()];
    if (n === undefined) { o.removeAttribute('data-cnt'); o.removeAttribute('data-zero'); return; }
    o.setAttribute('data-cnt', n.toLocaleString() + '건');
    if (n) o.removeAttribute('data-zero'); else o.setAttribute('data-zero', '');
  }); };
  w.__itubeCntObs = run;
  new w.MutationObserver(run).observe(doc.body, {childList: true, subtree: true});
  run();
})();
</script>"""


def _option_counts(cnt: dict[str, int]) -> None:
    """분야 목록: 이름은 그대로, 건수는 오른쪽에 작게, 0건은 흐리게 (2026-11-23 사용자)."""
    import json
    st.html(_CNT_JS % json.dumps(cnt, ensure_ascii=False), unsafe_allow_javascript=True)


def _download_body(key: str) -> None:
    """기간을 고르면 그 기간 실적을 i-Tube 장비일지 양식에 채워 내려받습니다."""
    cfg = db.get_settings()
    logs = db.load_logs()
    eq = db.load_equipment()
    years = sorted({d.year for d in logs["start_date"].dropna()}) if not logs.empty else []
    # 2026-12-10 사용자: 분야 칸은 줄이고 기간(시작일·종료일)은 넓혀 한 줄 비율을 맞춤
    # 2026-12-11 사용자: 오른쪽 빈 공간 없이 줄 전체를 채움 (시작일·종료일 1 : 분야 1.4 비율로 늘어남)
    st.html(f"<style>@media (min-width:641px){{.st-key-{key}_pp .stElementContainer:has(.stDateInput){{flex:1 1 0 !important;"
            f"min-width:150px;max-width:none}}"
            f".st-key-{key}_pp .stElementContainer:has(.stMultiSelect){{flex:1.4 1 0 !important;min-width:240px;max-width:none}}}}</style>")
    s, e, label, _ = period_picker(key, ["직접 지정", "월", "분기", "반기", "연"], "직접 지정", years=years,
                                   date_width="stretch", default_ref=itube_default_ref(dt.date.today()))
    if e < s:
        s, e = e, s
    # 2026-11-10: 분야는 입력할 때 고른 '사용목적'이 아니라 장비의 '장비용도'(제조·시험·분석)로 나눔.
    # 장비마다 분야가 하나라 각 담당자가 자기 분야만 내려받아도 겹치거나 빠지는 실적이 없음.
    field_of = equip_fields(eq)
    all_sel, all_no_code = itube_selection(logs, s, e, start_only=True)
    cnt = all_sel["equip_id"].map(lambda v: field_of.get(int(v), "기타")).value_counts() if not all_sel.empty else {}
    used = set(field_of.values())  # 장비가 하나도 없는 조합(예: 분석 · MV센터)은 목록에 안 보임
    opts = ["전체"] + [f for f in FIELDS if f in cnt or (f != "기타" and f in used)]
    total = len(all_sel)
    from views import common as _cm
    with _cm.LAST_ROW:  # 기간 단위·연도·월과 같은 줄 (2026-11-10)
        k = f"{key}_fields"
        st.session_state[k] = [f for f in st.session_state.get(k, ["전체"]) if f in opts] or ["전체"]
        picked = st.multiselect("분야", opts, key=f"{key}_fields", placeholder="분야 고르기",
                                on_change=_tidy_fields, args=(f"{key}_fields",))
    _option_counts({f: total if f == "전체" else int(cnt.get(f, 0)) for f in opts})
    if "전체" in picked:  # 전체를 고르면 나머지는 무시
        picked = []
    sel, no_code = all_sel, all_no_code  # 2026-12-17 속도: 위와 같은 조건이라 다시 고르지 않음 (예전엔 같은 계산을 두 번)
    sel, no_code = _in_fields(sel, picked), _in_fields(no_code, picked)
    if sel.empty and no_code.empty:
        empty_state("이 기간에는 실적이 없어요", f"{s:%Y-%m-%d} ~ {e:%Y-%m-%d}", icon="🗓️")
        return
    rows, out = _ready(s, e, tuple(picked), dt.date.today())  # 엑셀에 들어갈 줄 그대로 (주장비 하루 최대 8시간, 2026-12-17)
    # 2026-12-11 사용자: 요약 숫자 칸을 다른 화면(장비별 가동률 아래 칸)과 같은 모양으로 (굵은 숫자 + 작은 단위)
    tiles = [("실적", f"{len(sel):,}", "건"), ("사용시간", f"{sum(itube._cell_value('hours', r) or 0 for r in rows):,.0f}", "h"),
             ("장비", f"{sel['equip_code'].nunique():,}", "대")]
    st.markdown(
        "<style>.itt{display:grid;grid-template-columns:repeat(3,1fr);gap:12px;margin:2px 0 6px}"
        ".itt>div{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:.9rem .6rem;text-align:center}"
        ".itt .l{font-size:.8rem;color:var(--muted)}.itt .v{font-size:1.6rem;font-weight:700;color:var(--ink);"
        "font-variant-numeric:tabular-nums;white-space:nowrap}.itt .v small{font-size:.95rem;font-weight:600;color:var(--muted);"
        "margin-left:3px}@media (max-width:640px){.itt{gap:8px}.itt .v{font-size:1.25rem}.itt .v small{font-size:.8rem}}</style>"
        "<div class='itt'>" + "".join(f"<div><div class='l'>{lb}</div><div class='v'>{v}<small>{u}</small></div></div>"
                                      for lb, v, u in tiles) + "</div>", unsafe_allow_html=True)
    if not no_code.empty:
        names = ", ".join(sorted(set(no_code["equip_name"])))
        st.caption(f"ITUBE번호가 없는 장비 실적 {len(no_code)}건은 장비번호 '-'로 들어가요: {names}")
    if len(rows) > 1000:
        st.warning("i-Tube는 한 번에 1000줄까지 올릴 수 있어요. 기간을 나눠 주세요.", icon=":material/info:")
    if sel.empty:
        return
    if out:  # 2026-12-17: 기록이 말없이 빠지지 않게 (가동률과 같이 주말·공휴일·0시간은 i-Tube 시간도 0)
        fee = sum(db.to_num(r.get("fee"), 0) or 0 for r in out)
        msg = (f"주말·공휴일에만 쓴 실적이나 0시간 실적 {len(out)}건은 가동률처럼 i-Tube 파일에서도 빠져요"
               + (f" (이 실적들의 사용료 {fee:,.0f}원은 파일에 안 들어가요)" if fee else ""))
        (st.warning if fee else st.caption)(msg)
    # 2026-11-24: 엑셀에 들어갈 줄 그대로 i-Tube 규칙 점검 (사업자번호 없는 외부 실적 등은 업로드가 안 됨)
    bad = itube.check_rows(rows)
    if bad:
        st.warning(f"i-Tube가 받아 주지 않을 줄 {len(bad)}건이 있어요. 아래 내용을 고친 뒤 내려받아 주세요.",
                   icon=":material/warning:")
        st.dataframe(pd.DataFrame(bad), hide_index=True, width="stretch",
                     column_config={"시작일": st.column_config.DateColumn(format="YYYY-MM-DD")})
    args = ([], [(n, c) for n, c in zip(eq["name"], eq["code"]) if c])
    data = lambda args=args, rows=rows: itube.make_itube_file(*args, itube_template(cfg), ready=rows)  # noqa: E731 - 누를 때만 만듦
    fname = _itube_filename(cfg, s, e)
    if picked:
        tag = "_".join(f.replace(" · ", "-") for f in picked)
        fname = fname.replace(".xlsx", f"_{tag}.xlsx")
    with _btn_row(key):
        st.download_button("엑셀로 내려받기", data=data, file_name=fname, mime=XLSX,
                           type="primary", width=BTN_W, icon=":material/download:", key=f"{key}_btn")


@st.dialog("i-Tube 제출", width="large")
def download_dialog() -> None:
    _download_body("dl")


def itube_default_ref(today: dt.date) -> dt.date | None:
    """2026-12-22 사용자: 분기 첫 달(1·4·7·10월)에는 지난 분기를 먼저 보여 줌 (그때 내는 게 지난 분기 실적).
    그 밖의 달은 None (예전처럼 이번 달 1일 ~ 오늘)."""
    if today.month % 3 != 1:
        return None
    return today.replace(day=1) - dt.timedelta(days=1)


def render_download() -> None:
    page_header("i-Tube 제출", "실적")
    _download_body("dlpage")
