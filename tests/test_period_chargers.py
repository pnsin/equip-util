"""기간 실적 나누기 · 충방전기 하루 8h 계산 · 챔버 현황 테스트."""
import datetime as dt

import pandas as pd
import pytest

from core import calc, chargers, period, rules

D = dt.date


def test_split_period_by_month_and_weekdays_only():
    parts = period.split_period(D(2026, 11, 4), D(2027, 1, 15), 8, skip_off=True)
    assert [(p["start_date"], p["end_date"]) for p in parts] == [
        (D(2026, 11, 4), D(2026, 11, 30)), (D(2026, 12, 1), D(2026, 12, 31)), (D(2027, 1, 1), D(2027, 1, 15))]
    assert parts[1]["days"] == 22  # 12월 평일 23일 - 성탄절
    assert parts[0]["hours"] == 8 * parts[0]["days"]
    for p in parts:  # 달마다 나누면 i-Tube 규칙(같은 해 · 2개월 이내)에 걸리지 않음
        rec = {"start_date": p["start_date"], "end_date": p["end_date"], "hours": p["hours"]}
        assert not [e for e in rules.validate(rec) if "규칙 7" in e or "규칙 8" in e or "사용기간" in e]


def test_split_period_keeps_weekends_when_asked():
    parts = period.split_period(D(2026, 11, 7), D(2026, 11, 8), 24, skip_off=False)  # 토·일
    assert parts == [{"start_date": D(2026, 11, 7), "end_date": D(2026, 11, 8), "hours": 48, "days": 2}]
    assert period.split_period(D(2026, 11, 7), D(2026, 11, 8), 8, skip_off=True) == []


def test_plan_changes_reuses_same_month_rows():
    old = pd.DataFrame([{"id": 1, "start_date": pd.Timestamp("2026-11-04")},
                        {"id": 2, "start_date": pd.Timestamp("2026-12-01")},
                        {"id": 3, "start_date": pd.Timestamp("2027-01-01")}])
    chunks = period.split_period(D(2026, 11, 4), D(2026, 12, 10), 8, True)  # 1월 줄은 없어짐
    upd, add, gone = period.plan_changes(old, chunks, {"equip_id": 5}, "S1")
    assert set(upd) == {1, 2} and add == [] and gone == [3]
    assert upd[2]["end_date"] == D(2026, 12, 10) and upd[2]["series"] == "S1"


def _log(i, s, e, h, eid=7, hol="N"):
    return dict(id=i, equip_id=eid, start_date=pd.Timestamp(s), end_date=pd.Timestamp(e), include_holidays=hol,
                hours=h, fee=0)


def test_charger_day_capped_at_8h_and_weekends_dropped():
    # 같은 충방전기 챔버 3개가 같은 날 8h씩 → 장비 시간은 하루 8h
    logs = pd.DataFrame([_log(i, "2026-11-02", "2026-11-02", 8) for i in (1, 2, 3)]
                        + [_log(4, "2026-11-07", "2026-11-07", 8, hol="Y")])  # 토요일
    d = calc.expand_daily(logs, "spread", {7: 8.0})
    by_day = d.groupby(d["day"].dt.date)["hours"].sum()
    assert by_day[D(2026, 11, 2)] == pytest.approx(8)
    assert by_day[D(2026, 11, 7)] == pytest.approx(0)
    # 다른 장비는 그대로 더하되, 가동률에서는 주말 몫을 세지 않음 (2026-11-23)
    other = calc.expand_daily(logs.assign(equip_id=9), "spread", {7: 8.0})
    assert other["hours"].sum() == pytest.approx(24)
    # 가동률이 아닌 곳(caps 없이)은 실적 시간 그대로
    assert calc.expand_daily(logs.assign(equip_id=9), "spread")["hours"].sum() == pytest.approx(32)


def test_kpi_drops_weekend_share_of_y_rows():
    """주말 포함(Y) 7일 148h → 가동률에는 평일 5일 몫만 (2026-11-23)."""
    logs = pd.DataFrame([_log(1, "2026-09-01", "2026-09-07", 148, eid=9, hol="Y")])
    d = calc.expand_daily(logs, "spread", {})
    assert d["hours"].sum() == pytest.approx(148 * 5 / 7)


def test_bookings_merge_series_and_status():
    logs = pd.DataFrame([
        dict(id=1, equip_id=7, start_date=pd.Timestamp("2026-11-03"), end_date=pd.Timestamp("2026-11-30"),
             chambers="5,6", series="S1", company="KBST", purpose="시험", detail="", created_by="김", ch_part=""),
        dict(id=2, equip_id=7, start_date=pd.Timestamp("2026-12-01"), end_date=pd.Timestamp("2026-12-31"),
             chambers="5,6", series="S1", company="KBST", purpose="시험", detail="", created_by="김", ch_part=""),
        dict(id=3, equip_id=7, start_date=pd.Timestamp("2026-12-10"), end_date=pd.Timestamp("2026-12-20"),
             chambers="7", series="", company="NBTS", purpose="시험", detail="", created_by="", ch_part="1-8"),
    ])
    bk = chargers.bookings(logs)
    s1 = bk[bk["key"] == "S1"]
    assert len(s1) == 2 and s1["start"].min() == D(2026, 11, 3) and s1["end"].max() == D(2026, 12, 31)
    ch = pd.DataFrame({"id": [5, 6, 7, 8], "center": "제조검증", "unit": "5V50A", "cycler": "cycler 3",
                       "chamber": ["chamber5", "chamber6", "chamber7", "chamber8"], "channels": "1-16", "ch_count": 16})
    st_ = chargers.status(ch, bk, D(2026, 11, 4))
    assert st_.loc[0, "now"]["company"] == "KBST"
    assert st_.loc[2, "now"] is None and st_.loc[2, "next"]["company"] == "NBTS"
    assert st_.loc[3, "now"] is None and st_.loc[3, "next"] is None
    assert chargers.to_excel(st_, D(2026, 11, 4))[:2] == b"PK"


def test_chargers_under_same_parent_share_8h():
    logs = pd.DataFrame([_log(1, "2026-11-02", "2026-11-02", 8, eid=82), _log(2, "2026-11-02", "2026-11-02", 8, eid=83)])
    d = calc.expand_daily(logs, "spread", {82: (8.0, 6), 83: (8.0, 6)})
    assert d["hours"].sum() == pytest.approx(8)
    assert d.loc[d["equip_id"] == 82, "hours"].sum() == pytest.approx(4)


def test_shared_chamber_busy_across_chargers():
    from views.calendar_entry import _busy_chambers
    chans = pd.DataFrame({"id": [24, 26, 1], "center": ["MV", "MV", "제조검증"],
                          "chamber": ["chamber2", "chamber2", "chamber2"],
                          "channels": ["1-4", "1-2", "1-4"], "ch_count": [4, 2, 4]})
    logs = pd.DataFrame([dict(id=9, chambers="24", company="KBST", start_date=pd.Timestamp("2026-11-01"),
                              end_date=pd.Timestamp("2026-11-30"), ch_part="1")])
    busy = _busy_chambers(logs, D(2026, 11, 10), D(2026, 11, 12), set(), chans)
    # 고른 충방전기는 그 채널만, 같은 건물 같은 챔버의 다른 충방전기는 전체, 다른 건물 chamber2 는 아님
    assert busy == {24: {1: "KBST"}, 26: {1: "KBST", 2: "KBST"}}


def test_channel_parts():
    from core import chargers
    assert chargers.nums("1~4, 7") == [1, 2, 3, 4, 7]
    assert chargers.fmt([1, 2, 3, 4, 7]) == "1-4,7"
    assert chargers.part_of("12:1-2|13:5", 13) == "5" and chargers.part_of("12:1-2", 13) == ""
    assert chargers.part_of("1-2", 13) == "1-2"
    assert chargers.used_of("", [1, 2, 3]) == {1, 2, 3} and chargers.used_of("2", [1, 2, 3]) == {2}


def test_plan_from_keeps_earlier_months():
    """장기 실적을 중간 날짜부터 고치면 그 앞 달은 그대로 (2026-12-22 사용자)."""
    import datetime as dt
    import pandas as pd
    from core import period as per
    D = dt.date
    ch = per.split_period(D(2026, 6, 19), D(2026, 12, 31), 2, True)
    old = pd.DataFrame([dict(id=i + 1, equip_id=22, start_date=pd.Timestamp(c["start_date"]),
                             end_date=pd.Timestamp(c["end_date"]), hours=c["hours"], include_holidays="N",
                             series="S1", chambers="18,19", ch_part="") for i, c in enumerate(ch)])
    # 12/1부터: 12월 줄만 바뀜
    new = per.split_period(D(2026, 12, 1), D(2026, 12, 31), 2, True)
    upd, add, gone = per.plan_from(old, D(2026, 12, 1), new, {"chambers": "18"}, "")
    assert list(upd) == [7] and upd[7]["chambers"] == "18" and not add and not gone
    # 11/15부터: 11월 줄은 11/14까지로 줄고, 11/15~는 새 줄, 12월 줄은 새 값
    new = per.split_period(D(2026, 11, 15), D(2026, 12, 31), 2, True)
    upd, add, gone = per.plan_from(old, D(2026, 11, 15), new, {"chambers": "18"}, "S9")
    assert upd[6]["end_date"] == D(2026, 11, 14) and "chambers" not in upd[6]
    assert upd[6]["hours"] == 2 * per.count_days(D(2026, 11, 1), D(2026, 11, 14), True)
    assert upd[7]["chambers"] == "18" and upd[7]["series"] == "S9"
    assert [(a["start_date"], a["series"]) for a in add] == [(D(2026, 11, 15), "S9")]
    assert not gone and set(upd) == {6, 7}
