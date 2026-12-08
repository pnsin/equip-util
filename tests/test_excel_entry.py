"""장비 사용 등록 › 엑셀식 입력 (views/excel_entry.py, 2026-12-07): 하루 한 줄 표 ↔ 실적."""
import datetime as dt

import pytest

from core import db
from views import excel_entry as xe

M = dt.date(2026, 9, 1)


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = db.CsvStore(str(tmp_path))
    monkeypatch.setattr(db, "get_store", lambda: s)
    db.clear_caches()
    s.rewrite("equipment", db._rows("equipment", [{"id": 92, "name": "복합진동시험기", "in_kpi": True, "use": "시험"}]))
    s.rewrite("companies", db._rows("companies", [{"id": 1, "name": "가나전지", "brn": "3018100001", "contact": "임민규"},
                                                  {"id": 2, "name": "다라셀", "brn": "3018100002"}]))
    yield s
    db.clear_caches()


def _rec(co, s, e, hours, hol="Y"):
    return {"equip_id": 92, "company": co, "usage_type": "외부", "purpose": "시험", "start_date": s, "end_date": e,
            "hours": hours, "include_holidays": hol, "purpose_detail": "진동", "product": "파우치셀", "fee": 500}


def _rows():
    cmap, _ = xe._companies()
    return xe.build_rows(xe.device_logs(db.load_logs(), db.load_equipment(), 92), M, cmap, "spread")


def _edit(rows, day, **f):
    r = next(x for x in rows if x["d"] == day)
    new = list(r["f"])
    for k, v in f.items():
        new[["ut", "co", "pp", "txt", "hr"].index(k)] = v
    return {"k": r["k"], "d": r["d"], "log": r["log"], "f": new, "o": r["f"]}


def _logs():
    return db.load_logs().sort_values("start_date")


def test_rows_one_per_day_with_auto_columns(store):
    db.insert_logs([_rec("가나전지", dt.date(2026, 9, 7), dt.date(2026, 9, 11), 40)])
    rows = _rows()
    assert len(rows) == 30
    r = next(x for x in rows if x["d"] == "2026-09-08")
    assert r["f"] == ["외부", "가나전지", "시험", "진동", "8"] and r["ro"] == ["301-81-00001", "임민규"]
    assert next(x for x in rows if x["d"] == "2026-09-05")["off"]


def test_new_rows_fold_into_one_record_per_run(store):
    rows = _rows()
    ed = [_edit(rows, f"2026-09-{d:02d}", co="가나전지", txt="진동", hr="8") for d in (14, 15, 16)]
    ed.append(_edit(rows, "2026-09-18", co="다라셀", hr="4"))
    n, err = xe.save(92, M, "시험(환경)", ed)
    assert err == "" and n == 4
    lg = _logs()
    assert len(lg) == 2
    a, b = lg.iloc[0].to_dict(), lg.iloc[1].to_dict()
    assert (db.to_date(a["start_date"]), db.to_date(a["end_date"]), float(a["hours"])) == (
        dt.date(2026, 9, 14), dt.date(2026, 9, 16), 24.0)
    assert a["usage_type"] == "외부" and a["purpose"] == "시험" and db.to_str(a["brn"]) == "3018100001"
    assert db.to_str(b["company"]) == "다라셀" and float(b["hours"]) == 4


def test_change_middle_day_splits_record_and_keeps_other_fields(store):
    db.insert_logs([_rec("가나전지", dt.date(2026, 9, 7), dt.date(2026, 9, 11), 40)])
    rows = _rows()
    n, err = xe.save(92, M, "시험(환경)", [_edit(rows, "2026-09-09", co="다라셀"),
                                          _edit(rows, "2026-09-11", ut="", co="", pp="", txt="", hr="")])
    assert err == ""
    lg = _logs()
    got = [(db.to_str(r["company"]), db.to_date(r["start_date"]).day, db.to_date(r["end_date"]).day, float(r["hours"]))
           for r in lg.to_dict("records")]
    assert got == [("가나전지", 7, 8, 16.0), ("다라셀", 9, 9, 8.0), ("가나전지", 10, 10, 8.0)]
    assert set(lg["product"].map(db.to_str)) == {"파우치셀"}  # i-Tube 항목은 원래 실적에서 그대로
    assert sum(float(x) for x in lg["fee"]) == 400  # 지운 날 몫(100)만 빠짐


def test_unchanged_record_is_untouched_and_conflict_is_caught(store):
    db.insert_logs([_rec("가나전지", dt.date(2026, 9, 7), dt.date(2026, 9, 8), 16)])
    rows = _rows()
    ed = _edit(rows, "2026-09-07", hr="6")
    ed["o"] = ["외부", "가나전지", "시험", "진동", "5"]  # 화면을 연 뒤 다른 분이 고친 경우
    n, err = xe.save(92, M, "시험(환경)", [ed])
    assert n == 0 and "다른 분" in err
    assert float(_logs().iloc[0]["hours"]) == 16


def test_bad_values_are_refused(store):
    rows = _rows()
    n, err = xe.save(92, M, "시험(환경)", [_edit(rows, "2026-09-01", ut="외붓", co="가나전지", hr="8")])
    assert n == 0 and "활용유형" in err
    n, err = xe.save(92, M, "시험(환경)", [_edit(rows, "2026-09-01", co="가나전지", hr="")])
    assert n == 0 and "사용시간" in err
    assert db.load_logs().empty


def test_weekday_record_weekend_rows_are_read_only(store):
    db.insert_logs([_rec("가나전지", dt.date(2026, 9, 4), dt.date(2026, 9, 7), 16, hol="N")])
    rows = _rows()
    sat = next(x for x in rows if x["d"] == "2026-09-05")
    assert sat["cont"] and sat["f"][4] == ""
    assert next(x for x in rows if x["d"] == "2026-09-04")["f"][4] == "8"


def test_autosave_day_by_day_joins_one_record(store):
    """자동 저장(2026-12-07): 하루씩 따로 저장돼도 앞뒤 날 같은 내용이면 한 건으로 이어 붙음 (사용료 있는 실적은 그대로)."""
    for d in (14, 15, 17, 16):  # 16일을 마지막에 → 14~15 와 17 이 한 건으로 합쳐짐
        n, err = xe.save(92, M, "시험(환경)", [_edit(_rows(), f"2026-09-{d:02d}", co="가나전지", txt="진동", hr="8")])
        assert err == "" and n == 1
    lg = _logs()
    assert len(lg) == 1
    a = lg.iloc[0].to_dict()
    assert (db.to_date(a["start_date"]).day, db.to_date(a["end_date"]).day, float(a["hours"])) == (14, 17, 32.0)
    assert db.to_str(a["include_holidays"]) == "N"
    assert xe._rec_days(a, "spread")[0] == {dt.date(2026, 9, d): (8.0, 0.0) for d in (14, 15, 16, 17)}
    # 다른 시간 · 사용료 있는 실적에는 붙지 않음
    xe.save(92, M, "시험(환경)", [_edit(_rows(), "2026-09-18", co="가나전지", txt="진동", hr="4")])
    from views.calendar_entry import DEFAULT_INDUSTRY
    db.insert_logs([_rec("다라셀", dt.date(2026, 9, 21), dt.date(2026, 9, 21), 8) | dict(zip(("industry", "item", "sub_item"), DEFAULT_INDUSTRY))])
    xe.save(92, M, "시험(환경)", [_edit(_rows(), "2026-09-22", co="다라셀", txt="진동", hr="8")])
    assert len(_logs()) == 4


def test_autosave_join_over_weekend_needs_weekday_record(store):
    """금요일 실적 + 토요일에 새로 적음 → 토요일 시간이 있어야 하므로 주말 포함(Y)으로 이어 붙음."""
    xe.save(92, M, "시험(환경)", [_edit(_rows(), "2026-09-11", co="가나전지", txt="진동", hr="8")])
    xe.save(92, M, "시험(환경)", [_edit(_rows(), "2026-09-12", co="가나전지", txt="진동", hr="8")])
    lg = _logs()
    assert len(lg) == 1 and db.to_str(lg.iloc[0]["include_holidays"]) == "Y" and float(lg.iloc[0]["hours"]) == 16
