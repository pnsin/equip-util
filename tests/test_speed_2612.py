"""2026-12-22 속도 작업: 탭별 캐시 · 미리 읽기 · 구글 요청 수 · 저장 결과."""
import datetime as dt
import time

import pandas as pd
import pytest

from core import calc, db
from tests.test_sheet_store import sheet  # noqa: F401 - 가짜 구글 시트

D = dt.date
REC = dict(equip_id=1, start_date=D(2026, 7, 1), end_date=D(2026, 7, 1), hours=2, purpose="시험", usage_type="외부",
           company="업체A", fee=100)


def _add_company(ss, i, name, note=""):
    ss.tabs["업체"].values.append([str(i), name, "", "", "", "", "", "", note])


def test_only_tables_that_read_the_changed_tab_are_rebuilt(sheet):  # noqa: F811
    n = {"eq": 0, "co": 0, "both": 0}

    @db.snap_cached
    def eq():
        n["eq"] += 1
        return len(db.load_equipment())

    @db.snap_cached
    def co():
        n["co"] += 1
        return list(db.load_companies()["name"])

    @db.snap_cached
    def both():  # 다른 표를 거쳐 읽은 탭도 봄 (이미 기억된 표를 쓸 때도)
        n["both"] += 1
        return eq(), co()

    assert both() == (1, []) and both() == (1, [])
    db.save_companies(pd.DataFrame([{"id": None, "name": "새업체"}]))
    assert both() == (1, ["새업체"])
    assert n == {"eq": 1, "co": 2, "both": 2}


def test_cached_value_is_a_fresh_copy(sheet):  # noqa: F811
    a = db.load_equipment()
    a.loc[0, "name"] = "바꿈"
    assert db.load_equipment().loc[0, "name"] == "장비A"


def test_company_save_reads_once_and_blanks_removed_rows(sheet):  # noqa: F811
    ss, _ = sheet
    for i in (1, 2, 3):
        _add_company(ss, i, f"업체{i}")
    db.clear_caches()
    df = db.load_companies()
    ss.calls.clear()
    db.save_companies(df[df["name"] != "업체3"])
    assert ss.calls == ["get_all_values", "append_rows", "update"]
    assert [r[1] for r in ss.tabs["업체"].values[1:] if r[0]] == ["업체1", "업체2"]
    assert ss.tabs["업체"].values[3] == [""] * 9  # 줄어든 줄은 비움
    assert list(db.load_companies()["name"]) == ["업체1", "업체2"]


def test_restore_many_is_one_append_per_tab(sheet):  # noqa: F811
    ss, _ = sheet
    ids = []
    db.insert_logs([dict(REC, hours=h) for h in range(1, 7)], "t", ids_out=ids)
    db.delete_logs([int(i) for i in ids])
    trash = [r[0] for r in ss.tabs["휴지통"].values[1:]]
    ss.calls.clear()
    assert db.restore_trash(trash) == {"restored": 6, "skipped": 0}
    assert ss.calls.count("append_rows") == 1 and len(ss.calls) <= 4
    assert sorted(db.load_logs()["hours"]) == [1, 2, 3, 4, 5, 6]
    assert len(ss.tabs["휴지통"].values) == 1
    db.undo_last()
    assert db.load_logs().empty


def test_precheck_read_is_reused_but_not_after_someone_else_wrote(sheet):  # noqa: F811
    ss, _ = sheet
    ids = []
    db.insert_logs([dict(REC), dict(REC, hours=5)], "t", ids_out=ids)
    a, b = (int(i) for i in ids)
    db.load_logs()
    ss.calls.clear()
    db.precheck("usage", {a: {"hours": 3}}, [b])
    db.update_logs({a: {"hours": 3}})
    db.delete_logs([b])
    assert ss.calls == ["values_batch_get", "ws.batch_update", "ss.batch_update"]
    # 같은 줄을 이어서 또 고치면 방금 고친 값 위에 고침
    db.precheck("usage", {a: {"fee": 7}})
    db.update_logs({a: {"fee": 7}})
    db.update_logs({a: {"hours": 4}})
    r = db.load_logs().iloc[0]
    assert (r["fee"], r["hours"]) == (7, 4)
    # 확인한 뒤 다른 분이 쓰면 다시 읽음
    db.precheck("usage", {a: {"hours": 6}})
    import threading
    th = threading.Thread(target=lambda: db.get_store().append("usage", db._rows("usage", [dict(REC, id="77")])))
    th.start()
    th.join()
    ss.calls.clear()
    db.update_logs({a: {"hours": 6}})
    assert ss.calls == ["values_batch_get", "ws.batch_update"]


def test_read_ahead_swaps_only_changed_tabs(sheet):  # noqa: F811
    ss, store = sheet
    db.load_equipment()
    db.load_companies()
    db._AHEAD["store"] = store
    v = db.data_version()
    assert db._read_ahead() == []  # 아직 새 묶음
    assert db._read_ahead(force=True) == [] and db.data_version() == v  # 시트가 그대로면 번호도 그대로
    _add_company(ss, 9, "시트에서추가")
    assert db._read_ahead(force=True) == ["companies"]
    assert list(db.load_companies()["name"]) == ["시트에서추가"] and db.data_version() != v


def test_read_ahead_never_undoes_a_save_made_while_reading(sheet, monkeypatch):  # noqa: F811
    _, store = sheet
    db.load_logs()
    db._AHEAD["store"] = store
    real = store.read_many

    def slow(ts):
        out = real(ts)  # 시트를 읽은 뒤, 바꿔 끼우기 전에 누가 저장
        db.insert_logs([dict(REC, hours=8)], "t")
        return out
    monkeypatch.setattr(store, "read_many", slow)
    assert "usage" not in db._read_ahead(force=True)
    monkeypatch.undo()
    assert list(db.load_logs()["hours"]) == [8]


def test_snapshot_older_than_30_min_is_read_again(sheet, monkeypatch):  # noqa: F811
    ss, _ = sheet
    db.load_companies()
    _add_company(ss, 9, "나중에추가")
    assert db.load_companies().empty
    db._SNAP_AT[0] = time.monotonic() - db.SNAP_TTL - 1
    assert list(db.load_companies()["name"]) == ["나중에추가"]


def test_info_save_does_not_reread_photos(sheet):  # noqa: F811
    ss, _ = sheet
    ss.tabs["장비사진"].values.append(["5", "1", "앞", "0", "t", "p", "", ""])
    db.load_info()
    ss.calls.clear()
    db.save_info_rows("equip_specs", 1, [{"id": "", "item": "전압", "value": "5V"}])
    info = db.load_info()
    assert list(info["equip_specs"]["value"]) == ["5V"] and len(info["equip_photos"]) == 1
    assert len(ss.calls) == 2  # 이 장비 줄 읽기 + 붙이기
    # 다른 분이 그 사이 시트에 넣은 줄은 지우지 않음
    ss.tabs["장비사양"].values.append(["900", "1", "전류", "9A", "1"])
    rows = info["equip_specs"][["id", "item", "value"]].to_dict("records")
    db.save_info_rows("equip_specs", 1, [dict(rows[0], value="6V")])
    assert [r[3] for r in ss.tabs["장비사양"].values[1:]] == ["6V", "9A"]


def test_equipment_save_does_not_read_whole_sheet_again(sheet):  # noqa: F811
    ss, _ = sheet
    df = db.load_equipment(full=True)
    df["note"] = "메모"
    ss.calls.clear()
    db.save_equipment(df)
    assert list(db.load_equipment()["note"]) == ["메모"]
    assert ss.calls == ["get_all_values", "update"]


def test_used_equipment_is_still_not_deleted(sheet):  # noqa: F811
    db.insert_logs([dict(REC)], "t")
    df = db.load_equipment(full=True)
    assert db.save_equipment(df.iloc[0:0])  # 실적이 있어 지우지 않았다는 안내
    assert list(db.load_equipment()["name"]) == ["장비A"]


def test_to_records_same_as_to_dict():
    df = pd.DataFrame({"a": [1, 2], "b": ["x", None], "c": pd.to_datetime(["2026-01-01", None]), "d": [1.5, None],
                       "e": pd.array([1, None], dtype="Int64"), "f": [True, False]})
    only = df[["e"]]
    assert db.to_records(only) == only.to_dict("records")
    a, b = db.to_records(df), df.to_dict("records")
    assert [list(r) for r in a] == [list(r) for r in b]
    for x, y in zip(a, b):
        for k in x:
            assert type(x[k]) is type(y[k]) and (x[k] == y[k] or pd.isna(x[k]) and pd.isna(y[k]))
    assert db.to_records(df.iloc[0:0]) == []


def test_daily_all_matches_expand_daily(sheet):  # noqa: F811
    db.insert_logs([dict(REC, hours=30, end_date=D(2026, 7, 3))], "t")
    pd.testing.assert_frame_equal(calc.daily_all(), calc.expand_daily_raw(db.load_logs(), "spread", db.day_caps()))
