"""장비 가동 현황 (core/status.py) 테스트."""
import datetime as dt
import io

import pandas as pd
from openpyxl import load_workbook

from core import calc, db, status

D = dt.date


def _eq():
    rows = [
        (1, "전극 라인", "제조", None), (2, "코터", "제조", 1), (3, "롤프레스", "제조", 1),
        (4, "열충격 시험기", "시험", None), (5, "SEM", "분석", None), (6, "옛 장비", "시험", None),
    ]
    df = pd.DataFrame([{"id": i, "name": n, "short": n, "use": u, "parent_id": p, "location": "제조검증",
                        "depth": 0 if p is None else 1, "acquired_on": pd.NaT, "code": f"C-{i}", "nfec": "",
                        "kind": "장비", "manager": "", "in_kpi": True, "annual_hours": 2000,
                        "retired_on": pd.Timestamp("2026-01-01") if i == 6 else pd.NaT} for i, n, u, p in rows])
    df["parent_id"] = df["parent_id"].astype("float")
    return df


def _logs():
    def lg(i, e, s, en, h, p="시험", hol="Y", series=""):
        return dict(id=i, equip_id=e, start_date=pd.Timestamp(s), end_date=pd.Timestamp(en), include_holidays=hol,
                    hours=h, fee=0, purpose=p, company=f"업체{i}", created_by="", series=series)
    return pd.DataFrame([
        lg(1, 4, "2026-11-02", "2026-11-30", 80, hol="N", series="S"),  # 달마다 나눠 저장한 기간 실적
        lg(2, 4, "2026-12-01", "2026-12-10", 64, hol="N", series="S"),
        lg(3, 3, "2026-11-20", "2026-11-20", 6, p="생산"),
        lg(4, 5, "2026-10-01", "2026-10-02", 4, p="분석"),  # 보는 기간 밖
    ])


def test_bars_join_series_and_skip_outside_window():
    w0, w1 = D(2026, 11, 1), D(2027, 1, 31)
    bk = status.bars(_logs(), w0, w1)
    assert len(bk) == 2
    s = bk[bk["equip_id"] == 4].iloc[0]
    assert (s["start"], s["end"], s["skip_off"], s["log_ids"]) == (D(2026, 11, 2), D(2026, 12, 10), True, [1, 2])
    assert bk[bk["equip_id"] == 3].iloc[0]["cat"] == "제조"


def test_rows_order_filter_and_heads(monkeypatch):
    monkeypatch.setattr(db, "charger_family", lambda eq, ch=None: set())
    eq = _eq()
    w0, w1 = D(2026, 11, 1), D(2027, 1, 31)
    groups = status.device_group(eq)
    bk = status.bars(_logs(), w0, w1)
    rws = status.rows(eq, groups, bk, w0, w1)
    ids = [r["id"] for r in rws]
    assert 6 not in ids  # 보는 기간 전에 불용
    assert ids == [4, 1, 2, 3, 5]  # 구분 순서 시험 → 제조 → 분석, 주장비 머리 줄 다음 세부장비
    assert [r["head"] for r in rws if r["id"] == 1] == [True]
    assert [r["id"] for r in status.rows(eq, groups, bk, w0, w1, want="분석")] == [5]


def test_now_next_prefers_running_then_upcoming():
    bs = [{"start": D(2026, 11, 25), "end": D(2026, 11, 26)}, {"start": D(2026, 11, 1), "end": D(2026, 11, 21)}]
    assert status.now_next(bs, D(2026, 11, 21)) == (bs[1], True)
    assert status.now_next(bs, D(2026, 11, 22)) == (bs[0], False)


def test_excel_same_format_as_test_part_file_and_hours_match_kpi(monkeypatch):
    monkeypatch.setattr(db, "day_caps", lambda eq=None: {})
    monkeypatch.setattr(db, "charger_family", lambda eq, ch=None: set())
    logs, eq = _logs(), _eq()
    ys, ye, today = D(2026, 1, 1), D(2026, 12, 31), D(2026, 11, 21)
    rws = status.rows(eq, status.device_group(eq), status.bars(logs, ys, ye), ys, ye, busy_first=False)
    wb = load_workbook(io.BytesIO(status.to_excel(rws, logs, eq, 2026, today, {"annual_hours": 2000})))
    assert wb.sheetnames[:2] == ["총괄", "1. 열충격 시험기"]
    ws = wb["1. 열충격 시험기"]
    assert [ws.cell(1, j).value for j in (1, 5, 6, 9, 14, 16, 17, 21)] == [
        "장비명", "가동No.", "사용시작일", "사용기관(기업)명", "사용시간\n(hr기준)", "월", "사용시간(hr)", "가동률"]
    rows = list(ws.iter_rows(min_row=2, max_col=14, values_only=True))
    assert len(rows) == 365  # 하루 한 줄 (그날 실적이 둘이면 줄이 늘어남)
    got = sum(r[13] or 0 for r in rows)
    daily = calc.expand_daily(logs, "spread", {})
    summ = calc.equipment_summary(daily, eq[eq["id"] == 4], ys, today, 2000, eq).iloc[0]
    assert abs(got - summ["사용시간"]) < 1e-6  # 가동률 계산과 같은 시간 (오늘까지)
    sat = next(r for r in rows if r[5].date() == D(2026, 11, 7))
    assert sat[8] == "업체1" and sat[13] == 0  # 주말에도 이어지는 시험은 업체 + 0시간
    later = next(r for r in rows if r[5].date() == D(2026, 12, 2))
    assert later[8] == "업체2" and later[13] is None  # 오늘 뒤 예약은 업체만
    assert ws["Q2"].value.startswith("=SUMIFS($N:$N") and ws["Q14"].value == "=SUM(Q2:Q13)"
    tot = wb["총괄"]
    assert tot["E6"].value == "열충격 시험기" and tot["N6"].value == "='1. 열충격 시험기'!R14"
    assert abs(tot["J6"].value - summ["가용시간"]) < 1e-9  # 반올림 없이 (평균 가동률이 KPI 현황과 똑같게)
    line = wb[next(n for n in wb.sheetnames if n.endswith("전극 라인"))]
    assert any(c.value == "전극 라인 › 롤프레스" for c in line["A"])  # 세부장비 실적은 주장비 탭에


def test_bar_label_inside_and_company_color():
    """2026-12-09: 업체·기간은 늘 막대 안, 업체별 색 (장비 사용 등록 표와 같음), 충북테크노파크 = 내부."""
    from views import entry_grid, equip_status as es
    assert entry_grid.is_inner("(재)충북테크노파크") and entry_grid.is_inner("") and not entry_grid.is_inner("앤비티에스")
    assert entry_grid.short_company("충북테크노파크") == "내부"
    b = dict(start=D(2026, 12, 7), end=D(2026, 12, 9), company="앤비티에스", cat="시험")
    h, _ = es._lanes([b], D(2026, 12, 1), D(2026, 12, 31), D(2026, 12, 9), set(), 30)
    assert "class='out" not in h and "앤비티에스</span><small class='pd'>" in h and "12.07~12.09" in h
    assert f"--c:{entry_grid.company_color('앤비티에스')}" in h
    h2, _ = es._lanes([dict(b, company="충북테크노파크")], D(2026, 12, 1), D(2026, 12, 31), D(2026, 12, 9), set(), 30)
    assert ">내부</span>" in h2 and f"--cb:{es.INNER[0]}" in h2


def _bars_reference(logs, w0, w1):
    """2026-12-17 속도 개선 전 bars (groupby) — 새 bars 와 결과가 똑같은지 비교용."""
    from core.db import to_date, to_str
    lg = logs[logs["start_date"].notna()].copy()
    lg["end_date"] = lg["end_date"].fillna(lg["start_date"])
    lg = lg[(lg["start_date"] <= pd.Timestamp(w1)) & (lg["end_date"] >= pd.Timestamp(w0))]
    lg["key"] = [to_str(s) or f"#{i}" for s, i in zip(lg["series"], lg["id"])]
    recs = []
    for (eid, key), g in lg.groupby(["equip_id", "key"], sort=False):
        g = g.sort_values("start_date")
        first = g.iloc[0]
        p = to_str(first["purpose"])
        recs.append({"equip_id": int(eid), "key": key, "start": to_date(g["start_date"].min()),
                     "end": to_date(g["end_date"].max()), "company": to_str(first["company"]) or "내부",
                     "purpose": p, "cat": status.PURPOSE_CAT.get(p, "지원"),
                     "skip_off": all(to_str(v) == "N" for v in g["include_holidays"]),
                     "staff": to_str(first.get("created_by", "")), "log_ids": [int(i) for i in g["id"]]})
    return pd.DataFrame(recs, columns=list(status.bars(logs.iloc[:0], w0, w1).columns)).sort_values(
        ["equip_id", "start"]).reset_index(drop=True)


def test_bars_same_as_before_speedup():
    import random
    rnd = random.Random(7)
    rows = []
    for i in range(1, 400):
        s = pd.Timestamp("2026-01-01") + pd.Timedelta(days=rnd.randrange(0, 360))
        rows.append(dict(id=i, equip_id=rnd.choice([1, 2, 3, 4, 5, None]), start_date=s if rnd.random() > .03 else pd.NaT,
                         end_date=(s + pd.Timedelta(days=rnd.randrange(0, 40))) if rnd.random() > .2 else pd.NaT,
                         include_holidays=rnd.choice(["Y", "N", ""]), hours=1, fee=0,
                         purpose=rnd.choice(["시험", "생산", "분석", "교육", ""]), company=rnd.choice(["", "A", "B"]),
                         created_by=rnd.choice(["", "박", "구"]), series=rnd.choice(["", "", "S1", "S2", "S3"])))
    logs = pd.DataFrame(rows)
    logs["equip_id"] = logs["equip_id"].astype("float")
    for w0, w1 in [(D(2026, 1, 1), D(2026, 12, 31)), (D(2026, 3, 1), D(2026, 5, 31)), (D(2026, 11, 1), D(2027, 1, 31))]:
        assert status.bars(logs, w0, w1).to_dict("records") == _bars_reference(logs, w0, w1).to_dict("records")


def test_merge_joins_same_company_past_another_company_bar():
    """다른 업체의 긴 막대가 사이에 끼어도 이어진 하루짜리 실적은 막대 하나 (2026-12-22)."""
    import datetime as dt
    from views.equip_status import _merge
    d = lambda n: dt.date(2026, 12, n)
    bar = lambda c, a, z: {"company": c, "cat": "시험", "start": d(a), "end": d(z)}
    days = [bar("가", n, n) for n in (1, 2, 3, 4, 7, 8)]
    out = _merge(days + [bar("나", 1, 31)], set())
    assert [(b["company"], b["start"], b["end"], b.get("merged", 1)) for b in out] == [
        ("가", d(1), d(8), 6), ("나", d(1), d(31), 1)]
    # 평일이 비면 그대로 나뉨
    out = _merge([bar("가", 1, 1), bar("나", 1, 31), bar("가", 3, 3)], set())
    assert len(out) == 3
