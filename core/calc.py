"""가동률 계산.

- 가용시간 = 연간 기준시간 × (기간 일수 / 해당 연도 일수). 도입일 이전·불용일 이후는 제외.
- 사용시간은 실적의 사용기간에 하루 단위로 고르게 나눠 담습니다. 휴무일자포함이 'N'이면
  주말·공휴일을 빼고 나눕니다. 그래서 월을 걸친 실적도 주·월 단위로 정확히 잘립니다.
"""
from __future__ import annotations

import calendar
import functools
import datetime as dt
import math

import pandas as pd
import streamlit as st

from core.db import day_caps, get_settings, load_logs, snap_cached, to_date, to_num

try:
    import holidays as _holidays
except ImportError:  # 패키지가 없으면 주말만 제외
    _holidays = None

PERIOD_KINDS = ["주", "월", "분기", "반기", "연"]
TREND_COUNT = {"주": 12, "월": 12, "분기": 8, "반기": 6, "연": 5}


def _month_end(y: int, m: int) -> dt.date:
    return dt.date(y, m, calendar.monthrange(y, m)[1])


def period_bounds(kind: str, ref: dt.date) -> tuple[dt.date, dt.date, str]:
    y, m = ref.year, ref.month
    if kind == "주":
        s = ref - dt.timedelta(days=ref.weekday())
        e = s + dt.timedelta(days=6)
        iso = ref.isocalendar()
        return s, e, f"{iso[0]}년 {iso[1]}주 ({s:%m/%d}~{e:%m/%d})"
    if kind == "월":
        return dt.date(y, m, 1), _month_end(y, m), f"{y}년 {m}월"
    if kind == "분기":
        q = (m - 1) // 3
        return dt.date(y, q * 3 + 1, 1), _month_end(y, q * 3 + 3), f"{y}년 {q + 1}분기"
    if kind == "반기":
        h = 0 if m <= 6 else 1
        return dt.date(y, h * 6 + 1, 1), _month_end(y, h * 6 + 6), f"{y}년 {'상' if h == 0 else '하'}반기"
    return dt.date(y, 1, 1), dt.date(y, 12, 31), f"{y}년"


def short_label(kind: str, s: dt.date) -> str:
    if kind == "주":
        return f"{s:%m/%d}주"
    if kind == "월":
        return f"{s:%y}.{s.month:02d}"
    if kind == "분기":
        return f"{s:%y}년 {(s.month - 1) // 3 + 1}Q"
    if kind == "반기":
        return f"{s:%y}년 {'상' if s.month <= 6 else '하'}반기"
    return f"{s.year}년"


def year_fraction(s: dt.date, e: dt.date) -> float:
    """s~e(양 끝 포함)가 몇 '년'에 해당하는지. 윤년은 366일로 나눔."""
    total, cur = 0.0, s
    while cur <= e:
        seg_end = min(e, dt.date(cur.year, 12, 31))
        days_in_year = 366 if calendar.isleap(cur.year) else 365
        total += ((seg_end - cur).days + 1) / days_in_year
        cur = seg_end + dt.timedelta(days=1)
    return total


def kr_holidays(years) -> set[dt.date]:
    if _holidays is None:
        return set()
    try:
        # 2026-12-17 속도: 같은 해의 공휴일은 한 번만 만듦 (i-Tube 제출 화면은 실적 줄마다 불러 0.07초씩 쓰였음).
        # 돌려줄 때는 새 set 으로 복사 (받은 쪽이 고쳐도 기억해 둔 값은 그대로)
        return set(_kr_holidays_of(tuple(sorted({int(y) for y in years}))))
    except Exception:
        return set()


@functools.lru_cache(maxsize=64)
def _kr_holidays_of(years: tuple[int, ...]) -> frozenset[dt.date]:
    return frozenset(_holidays.country_holidays("KR", years=list(years)).keys())


def expand_daily_raw(logs: pd.DataFrame, mode: str = "spread", caps: dict | None = None) -> pd.DataFrame:
    """실적을 날짜별 시간으로 나눕니다.

    caps = {장비ID: 하루 최대 시간 또는 (하루 최대 시간, 묶음ID)} 이면 (2026-12-17부터 모든 장비, db.day_caps) 세부장비·챔버·채널이 여러 개 돌아도
    하루 합계를 그 시간까지만 세고 (같은 묶음ID = 같은 주장비 아래 충방전기는 합쳐서),
    주말·공휴일 몫은 세지 않습니다. 실적(사용시간) 자체는 그대로이고 가동률 계산에만 씁니다.
    caps 를 넘기면(빈 dict 포함 = 가동률 계산) 모든 장비의 주말·공휴일 몫을 0으로 (2026-11-23).
    """
    cols = ["log_id", "equip_id", "day", "hours", "fee"]
    if logs.empty:
        return pd.DataFrame(columns=cols + ["own_hours"]).astype(
            {"day": "datetime64[ns]", "hours": float, "fee": float, "own_hours": float})
    years = set()
    for s, e in zip(logs["start_date"].dropna(), logs["end_date"].dropna()):
        years.update(range(s.year, e.year + 1))
    hol = kr_holidays(years)
    recs = []
    for r in logs.itertuples(index=False):
        s, e = to_date(r.start_date), to_date(r.end_date)
        if s is None:
            continue
        if e is None or e < s:
            e = s
        if mode == "start":
            days = [s]
        else:
            days = [s + dt.timedelta(days=i) for i in range((e - s).days + 1)]
            if r.include_holidays == "N":
                work = [d for d in days if d.weekday() < 5 and d not in hol]
                if work:
                    days = work
        n = len(days)
        h, f = to_num(r.hours, 0.0), to_num(r.fee, 0.0)
        for d in days:
            recs.append((r.id, r.equip_id, d, h / n, f / n))
    df = pd.DataFrame(recs, columns=cols)
    if caps is not None and not df.empty:
        # 2026-11-23 사용자: 가동률에서 주말·공휴일은 뺌. 주말 포함(Y) 실적도 주말·공휴일 몫은 세지 않음.
        # (caps 를 넘기는 곳 = 가동률 계산. 달력의 날짜별 표시는 caps 없이 불러서 그대로)
        dd = pd.to_datetime(df["day"])
        off = (dd.dt.weekday >= 5) | dd.dt.date.isin(hol)
        df.loc[off, "hours"] = 0.0
    if caps and not df.empty:
        df = cap_daily(df, caps, hol)
    if "own_hours" not in df:
        df["own_hours"] = df["hours"]
    df["day"] = pd.to_datetime(df["day"])
    return df


# 실적 전체처럼 큰 표는 캐시 (같은 표면 다시 나누지 않음). 실적 한두 건은 캐시 열쇠를 만드는 게 더 오래 걸려
# (2026-12-14 측정: 한 건 8ms vs 바로 계산 1ms 안쪽) 화면에서 한 건씩 나눌 때는 expand_daily_raw 를 씀. 결과는 같음.
expand_daily = st.cache_data(ttl=3600, max_entries=16, show_spinner=False)(expand_daily_raw)


@snap_cached(max_entries=2)
def daily_all() -> pd.DataFrame:
    """가동률(KPI) 계산의 날짜별 몫, 실적 전체 (2026-12-22 속도: 실적·장비·설정이 바뀔 때만 다시 나눔).
    = expand_daily(전체 실적, 설정의 나누는 방식, db.day_caps())"""
    return expand_daily_raw(load_logs(), get_settings().get("alloc_mode", "spread"), day_caps())


def cap_daily(df: pd.DataFrame, caps: dict, hol: set | None = None) -> pd.DataFrame:
    """caps 장비의 날짜별 시간을 하루 최대 시간으로 줄이고 주말·공휴일은 0으로 (실적 행 비율대로 나눔).

    caps 값 = 하루 최대 | (하루 최대, 묶음ID) | (하루 최대, 묶음ID, 장비 한 대의 하루 최대).
    - hours: 묶음(주장비) 합계가 하루 최대를 넘지 않게 나눈 몫 → 가동률·KPI 는 이 값.
    - own_hours: 장비 한 대만 보고 하루 최대까지 (2026-12-17 사용자: "각 장비들이 보이는건 8시간으로 하고 실제로는
      8시간만 반영") → 세부장비 줄에 보여 주는 값. 주장비 가동률에는 쓰지 않음.
    """
    df = df.copy()
    norm = {}
    for k, v in caps.items():
        t = v if isinstance(v, tuple) else (v, k)
        norm[int(k)] = (t[0], t[1], t[2] if len(t) > 2 else t[0])
    look = lambda j: df["equip_id"].map(lambda e: norm[int(e)][j] if pd.notna(e) and int(e) in norm else None)  # noqa: E731
    lim, grp, own_lim = look(0), look(1).fillna(-1), look(2)
    hit = lim.notna()
    if not hit.any():
        return df
    days = pd.to_datetime(df["day"])
    if hol is None:
        hol = kr_holidays(set(days.dt.year))
    off = hit & ((days.dt.weekday >= 5) | days.dt.date.isin(hol))
    df.loc[off, "hours"] = 0.0
    dev = df.groupby([df["equip_id"], days])["hours"].transform("sum")
    over_d = hit & (dev > own_lim.astype(float))
    df["own_hours"] = df["hours"]
    df.loc[over_d, "own_hours"] = df.loc[over_d, "hours"] * own_lim[over_d].astype(float) / dev[over_d]
    tot = df.groupby([grp, days])["hours"].transform("sum")
    over = hit & (tot > lim.astype(float))
    df.loc[over, "hours"] = df.loc[over, "hours"] * lim[over].astype(float) / tot[over]
    return df


def window(daily: pd.DataFrame, s: dt.date, e: dt.date) -> pd.DataFrame:
    return daily[(daily["day"] >= pd.Timestamp(s)) & (daily["day"] <= pd.Timestamp(e))]


def effective_end(s: dt.date, e: dt.date, cutoff: dt.date | None) -> dt.date:
    """진행 중인 기간이면 오늘까지만 계산."""
    if cutoff and s <= cutoff < e:
        return cutoff
    return e


def same_progress_end(s: dt.date, e_eff: dt.date, e: dt.date, ps: dt.date, pe: dt.date) -> dt.date:
    """진행 중인 기간(s~e 중 e_eff까지)과 같은 만큼 진행된 직전 기간의 끝날.

    예: 4분기를 11/02까지 봤다면 3분기는 08/02까지 (기간 시작부터 같은 날수, 직전 기간 길이를 넘지 않음).
    """
    if e_eff >= e:
        return pe
    return min(pe, ps + (e_eff - s))


def shift_year(d: dt.date, n: int) -> dt.date:
    """n년 앞/뒤 같은 날 (2/29는 2/28로)."""
    try:
        return d.replace(year=d.year + n)
    except ValueError:
        return d.replace(year=d.year + n, day=28)


def compare_period(kind: str, s: dt.date, e: dt.date, e_eff: dt.date, mode: str = "직전") -> tuple[dt.date, dt.date, str]:
    """비교할 기간 (시작, 끝, 이름). mode: '직전' = 바로 앞 기간, '전년' = 1년 전 같은 기간.

    진행 중인 기간이면 비교 기간도 같은 만큼만 자릅니다 (4분기 11/02까지 ↔ 3분기 08/02까지).
    """
    if mode == "전년":
        ps, pe = shift_year(s, -1), shift_year(e_eff, -1)
        return ps, pe, f"전년 같은 기간({ps:%y.%m.%d}~{pe:%m/%d})"
    ps, pe, label = period_bounds(kind if kind in PERIOD_KINDS else "월", s - dt.timedelta(days=1))
    if kind not in PERIOD_KINDS:  # 직접 지정: 같은 길이만큼 바로 앞
        length = e - s
        ps, pe = s - length - dt.timedelta(days=1), s - dt.timedelta(days=1)
        label = f"{ps:%m/%d}~{pe:%m/%d}"
    pe_eff = same_progress_end(s, e_eff, e, ps, pe)
    if pe_eff < pe:
        label = f"{label} 같은 기간({ps:%m/%d}~{pe_eff:%m/%d})"
    return ps, pe_eff, label


def group_util(summary: pd.DataFrame, by: str) -> pd.DataFrame:
    """센터·용도 같은 묶음별 사용시간·가용시간·가동률 (산정 대상 장비만)."""
    k = summary[summary["KPI"]] if not summary.empty else summary
    if k.empty:
        return pd.DataFrame(columns=[by, "사용시간", "가용시간", "가동률", "사용료", "대수"])
    g = k.groupby(by).agg(사용시간=("사용시간", "sum"), 가용시간=("가용시간", "sum"), 사용료=("사용료", "sum"),
                          대수=("equip_id", "count")).reset_index()
    g["가동률"] = g["사용시간"] / g["가용시간"].where(g["가용시간"] > 0) * 100
    return g.sort_values("가동률", ascending=False)


@st.cache_data(ttl=3600, max_entries=32, show_spinner=False)  # 같은 데이터·조건이면 다시 계산하지 않음
def monthly_matrix(daily: pd.DataFrame, equip: pd.DataFrame, end: dt.date, n: int, default_annual: float,
                   cutoff: dt.date | None, tree: pd.DataFrame | None = None) -> pd.DataFrame:
    """장비 × 최근 n개월 가동률 표 (행: equip_id, 열: 'yy.mm')."""
    months = []
    cur = dt.date(end.year, end.month, 1)
    for _ in range(n):
        months.append(cur)
        cur = (cur - dt.timedelta(days=1)).replace(day=1)
    out = {}
    for m in reversed(months):
        ms, me, _ = period_bounds("월", m)
        if cutoff and ms > cutoff:
            continue
        me = effective_end(ms, me, cutoff)
        sm = equipment_summary(daily, equip, ms, me, default_annual, tree)
        out[short_label("월", ms)] = sm.set_index("equip_id")["가동률"]
    return pd.DataFrame(out)


def available_hours(eq_row, s: dt.date, e: dt.date, default_annual: float) -> float:
    a, r = to_date(eq_row.acquired_on), to_date(eq_row.retired_on)
    s2 = max(s, a) if a else s
    e2 = min(e, r) if r else e
    if s2 > e2:
        return 0.0
    # 2026-12-16 사용자: 주장비 1대당 설정 값(기본 2,000시간). 주장비 여러 대를 묶은 줄은 그 대수만큼 (db unit_n)
    n = getattr(eq_row, "unit_n", 1)
    n = 1 if n is None or pd.isna(n) else max(1, int(n))
    return default_annual * n * year_fraction(s2, e2)


# 2026-11-17: 캐시를 뺌. 표 세 개를 비교해 열쇠를 만드는 데(약 16ms) 그냥 계산하는 것(약 12ms)보다 더 걸렸음.
# 여러 번 부르는 추이·월별 표(trend, monthly_matrix)는 그대로 캐시함.
def equipment_summary(daily: pd.DataFrame, equip: pd.DataFrame, s: dt.date, e: dt.date,
                      default_annual: float, tree: pd.DataFrame | None = None) -> pd.DataFrame:
    """장비별 사용시간·가용시간·가동률.

    세부장비의 사용시간은 상위 장비에 더해집니다 (상위 장비 = 자신 + 모든 하위 장비의 합).
    산정 대상(KPI)은 상위 장비가 이미 대상이면 하위 장비는 빼서 전체 합계에서 두 번 세지 않게 합니다.
    tree 는 전체 장비 목록 (equip 이 일부만 넘어올 때 하위 장비를 찾기 위해).
    """
    from core.db import descendants
    tree = equip if tree is None else tree
    d = window(daily, s, e)
    desc = descendants(tree)
    # 장비별 '자신 + 모든 상위 장비' 로 실적을 펼쳐 한 번에 묶음 (장비마다 표 전체를 훑지 않도록)
    anc: dict[int, list[int]] = {}
    for top, ids_ in desc.items():
        for i in ids_:
            anc.setdefault(i, []).append(top)
    used_of, own_of, fee_of, n_of = {}, {}, {}, {}
    if len(d):
        # 2026-12-22 속도: 표를 펼쳐 묶는 대신 장비마다 모은 값을 위 장비에 이어 붙여 더함 (fsum = 소수점 오차 없는 합)
        mine_of: dict[int, tuple[list, list, list, list]] = {}
        own_h = d["own_hours"] if "own_hours" in d else d["hours"]
        for i, h, o, f, g in zip(d["equip_id"].tolist(), d["hours"].tolist(), own_h.tolist(), d["fee"].tolist(),
                                 d["log_id"].tolist()):
            m = mine_of.get(i)
            if m is None:
                m = mine_of[i] = ([], [], [], [])
            m[0].append(h)
            m[1].append(o)
            m[2].append(f)
            m[3].append(g)
        up: dict[int, list[int]] = {}
        for i in mine_of:
            for top in anc.get(int(i), [int(i)]):
                up.setdefault(top, []).append(i)
        for top, kids in up.items():
            used_of[top], own_of[top], fee_of[top] = (
                math.fsum(v for k in kids for v in mine_of[k][j] if v == v) for j in range(3))
            n_of[top] = len({g for k in kids for g in mine_of[k][3]})
    # 2026-12-17 사용자: 세부장비 줄은 자기 시간(장비 한 대 하루 8시간까지)으로 보여 줌. 가동률·KPI 는 주장비(부장비)만,
    # 주장비는 세부장비가 여럿 돌아도 하루 8시간까지 (db.day_caps). 세부장비는 산정 대상이 아니라 KPI 합계에 안 들어감.
    kind_of = dict(zip(tree["id"].astype(int), tree["kind"].astype(str))) if "kind" in tree else {}
    parent = ({int(i): (int(p) if pd.notna(p) else None) for i, p in zip(tree["id"], tree["parent_id"])}
              if "parent_id" in tree else {})
    kpi = dict(zip(tree["id"].astype(int), tree["in_kpi"].astype(bool))) if not tree.empty else {}

    def ancestor_in_kpi(i: int) -> bool:
        seen, cur = {i}, parent.get(i)
        while cur is not None and cur not in seen:
            if kpi.get(cur):
                return True
            seen.add(cur)
            cur = parent.get(cur)
        return False

    rows = []
    for r in equip.itertuples(index=False):
        avail = available_hours(r, s, e, default_annual)
        rid = int(r.id)
        if rid in desc:
            used, fee, cnt = float(used_of.get(rid, 0.0)), float(fee_of.get(rid, 0.0)), int(n_of.get(rid, 0))
            if kind_of.get(rid) == "세부장비" and not bool(getattr(r, "in_kpi", False)):
                used = float(own_of.get(rid, 0.0))
        else:  # 전체 목록에 없는 장비: 자기 실적만
            mine = d[d["equip_id"] == rid] if len(d) else d
            used, fee = float(mine["hours"].sum()) if len(mine) else 0.0, float(mine["fee"].sum()) if len(mine) else 0.0
            cnt = int(mine["log_id"].nunique()) if len(mine) else 0
        if avail == 0 and used == 0:
            continue  # 해당 기간에 보유하지 않은 장비
        rows.append({
            "equip_id": r.id,
            "장비명": r.name,
            "장비번호": r.code,
            "센터": getattr(r, "location", "") or "(미입력)",
            "용도": getattr(r, "use", "") or "(미입력)",
            "구분": r.kind,
            "담당자": r.manager,
            "사용시간": used,
            "가용시간": avail,
            "가동률": used / avail * 100 if avail else None,
            "사용료": fee,
            "건수": cnt,
            "KPI": bool(r.in_kpi) and not ancestor_in_kpi(int(r.id)),
            "최상위": parent.get(int(r.id)) is None,
        })
    cols = ["equip_id", "장비명", "장비번호", "센터", "용도", "구분", "담당자", "사용시간", "가용시간", "가동률", "사용료", "건수",
            "KPI", "최상위"]
    return pd.DataFrame(rows, columns=cols)


def totals(summary: pd.DataFrame) -> dict:
    k = summary[summary["KPI"]] if not summary.empty else summary
    used = float(k["사용시간"].sum()) if not k.empty else 0.0
    avail = float(k["가용시간"].sum()) if not k.empty else 0.0
    return {
        "used": used,
        "avail": avail,
        "util": used / avail * 100 if avail else 0.0,
        # 세부장비 사용료는 상위 장비에 이미 더해져 있으므로 최상위 장비만 합산
        "fee": float(summary.loc[summary["최상위"], "사용료"].sum() if "최상위" in summary else summary["사용료"].sum())
        if not summary.empty else 0.0,
        "equip_count": int(len(k)),
        "idle_count": int((k["사용시간"] <= 0).sum()) if not k.empty else 0,
    }


@st.cache_data(ttl=3600, max_entries=32, show_spinner=False)  # 같은 데이터·조건이면 다시 계산하지 않음
def trend(daily: pd.DataFrame, equip: pd.DataFrame, kind: str, ref: dt.date, n: int,
          default_annual: float, cutoff: dt.date | None, tree: pd.DataFrame | None = None) -> pd.DataFrame:
    out = []
    s, e, label = period_bounds(kind, ref)
    for _ in range(n):
        e_eff = effective_end(s, e, cutoff)
        if cutoff is None or s <= cutoff:
            t = totals(equipment_summary(daily, equip, s, e_eff, default_annual, tree))
            out.append({"기간": short_label(kind, s), "기간명": label, "시작": s,
                        "사용시간": t["used"], "가용시간": t["avail"], "가동률": t["util"], "사용료": t["fee"]})
        s, e, label = period_bounds(kind, s - dt.timedelta(days=1))
    return pd.DataFrame(out[::-1])


def breakdown(daily: pd.DataFrame, logs: pd.DataFrame, s: dt.date, e: dt.date, by: str) -> pd.DataFrame:
    d = window(daily, s, e).merge(logs[["id", by]], left_on="log_id", right_on="id", how="left")
    if d.empty:
        return pd.DataFrame(columns=[by, "사용시간", "사용료", "건수"])
    d[by] = d[by].replace("", "(미입력)").fillna("(미입력)")
    return (d.groupby(by)
             .agg(사용시간=("hours", "sum"), 사용료=("fee", "sum"), 건수=("log_id", "nunique"))
             .reset_index()
             .sort_values("사용시간", ascending=False))
