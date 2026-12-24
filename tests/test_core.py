"""핵심 계산·검사·저장 로직 테스트 (구글 시트 없이 CSV 저장소로 실행)."""
import datetime as dt
import io

import pandas as pd
import pytest

from core import calc, db, itube, rules

D = dt.date


def _log(**kw):
    base = dict(id=1, equip_id=1, start_date=pd.Timestamp("2026-07-01"), end_date=pd.Timestamp("2026-07-01"),
                include_holidays="Y", hours=10, fee=0)
    base.update(kw)
    return base


def test_year_fraction_leap_and_split():
    assert calc.year_fraction(D(2026, 1, 1), D(2026, 12, 31)) == pytest.approx(1.0)
    assert calc.year_fraction(D(2028, 1, 1), D(2028, 12, 31)) == pytest.approx(1.0)  # 윤년
    assert calc.year_fraction(D(2026, 12, 31), D(2027, 1, 1)) == pytest.approx(1 / 365 * 2)


def test_expand_daily_spreads_across_month_boundary():
    logs = pd.DataFrame([_log(start_date=pd.Timestamp("2026-07-30"), end_date=pd.Timestamp("2026-08-02"), hours=8)])
    d = calc.expand_daily(logs, "spread")
    assert len(d) == 4 and d["hours"].sum() == pytest.approx(8)
    july = calc.window(d, D(2026, 7, 1), D(2026, 7, 31))
    assert july["hours"].sum() == pytest.approx(4)


def test_expand_daily_skips_weekend_when_N():
    # 2026-08-01(토)~08-03(월): 휴무 제외면 월요일 하루에 전부
    logs = pd.DataFrame([_log(start_date=pd.Timestamp("2026-08-01"), end_date=pd.Timestamp("2026-08-03"),
                              include_holidays="N", hours=6)])
    d = calc.expand_daily(logs, "spread")
    assert list(d["day"].dt.date) == [D(2026, 8, 3)]


def test_available_hours_respects_acquired_and_retired():
    row = pd.Series({"acquired_on": pd.Timestamp("2026-07-01"), "retired_on": None, "annual_hours": None})
    h = calc.available_hours(row, D(2026, 1, 1), D(2026, 12, 31), 2000)
    assert h == pytest.approx(2000 * 184 / 365)


def _valid():
    return dict(purpose="시험", usage_type="외부", company="가나다", brn="123-45-67890",
                industry="전기전자", item="이차전지_에너지", sub_item=rules.seed.SUBITEMS["이차전지_에너지"][0],
                start_date=D(2026, 7, 1), end_date=D(2026, 7, 1), hours=5, fee=0)


def test_validate_ok_and_errors():
    assert rules.validate(_valid()) == []
    assert any("같은 해" in e for e in rules.validate(dict(_valid(), end_date=D(2027, 1, 2), start_date=D(2026, 12, 30))))
    assert any("10자리" in e for e in rules.validate(dict(_valid(), brn="12345")))
    assert any("정수" in e for e in rules.validate(dict(_valid(), hours=1.5)))
    assert any("24h" in e for e in rules.validate(dict(_valid(), hours=25)))


def test_itube_roundtrip():
    rec = dict(_valid(), equip_name="코인셀 충방전기", equip_code="NFEC-1", equip_kind="주장비", samples=2,
               disclose="N", include_holidays="Y", detail="", dept="", product="", purpose_detail="", etc="")
    data = itube.make_itube_file([rec], [("코인셀 충방전기", "NFEC-1")])
    rows, master = itube.read_itube_file(data)
    assert len(rows) == 1
    r = rows[0]
    assert (r["equip_name"], r["hours"], r["brn"], r["start_date"]) == ("코인셀 충방전기", 5, "1234567890", D(2026, 7, 1))
    assert ("코인셀 충방전기", "NFEC-1") in master


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = db.CsvStore(str(tmp_path))
    monkeypatch.setattr(db, "get_store", lambda: s)
    db.clear_caches()
    s.rewrite("equipment", db._rows("equipment", [{"id": 1, "name": "장비A", "in_kpi": True}]))
    yield s
    db.clear_caches()


def test_update_and_delete_touch_only_target_rows(store):
    rec = dict(equip_id=1, start_date=D(2026, 7, 1), end_date=D(2026, 7, 1), hours=3, purpose="시험",
               usage_type="내부", company="")
    db.insert_logs([rec, dict(rec, hours=4), dict(rec, hours=5)], "tester")
    ids = list(store.read("usage")["id"])
    assert db.update_logs({int(ids[0]): {"hours": 7}}) == 1
    assert db.delete_logs([int(ids[1])]) == 1
    df = store.read("usage").set_index("id")
    assert list(df.index) == [ids[0], ids[2]]
    assert df.loc[ids[0], "hours"] == "7" and df.loc[ids[2], "hours"] == "5"
    assert df.loc[ids[0], "created_by"] == "tester"


def test_update_missing_row_is_ignored(store):
    assert db.update_logs({999: {"hours": 1}}) == 0


class _FakeWs:
    id = 7

    def __init__(self, ids):
        self.ids = ids
        self.updates = None

    def col_values(self, n):
        return self.ids

    def batch_update(self, data, value_input_option=None):
        self.updates = data


class _FakeSs:
    def __init__(self):
        self.body = None

    def batch_update(self, body):
        self.body = body


def test_sheet_store_row_level_ops():
    s = object.__new__(db.SheetStore)
    s.ws = {"usage": _FakeWs(["ID", "100", "200", "300"])}
    s.ss = _FakeSs()
    n = len(db.cols("usage"))
    assert s.update_rows("usage", {"200": ["200"] + [""] * (n - 1), "999": ["x"] * n}) == 1
    assert s.ws["usage"].updates[0]["range"].startswith("A3:")
    assert s.delete_ids("usage", ["100", "300"]) == 2
    starts = [r["deleteDimension"]["range"]["startIndex"] for r in s.ss.body["requests"]]
    assert starts == [3, 1]  # 아래 행부터


def test_same_progress_end_clips_previous_period():
    import datetime as dt
    from core.calc import same_progress_end
    # 4분기를 11/02까지 보면 3분기는 08/02까지
    assert same_progress_end(dt.date(2026, 10, 1), dt.date(2026, 11, 2), dt.date(2026, 12, 31),
                             dt.date(2026, 7, 1), dt.date(2026, 9, 30)) == dt.date(2026, 8, 2)
    # 끝난 기간은 그대로
    assert same_progress_end(dt.date(2026, 7, 1), dt.date(2026, 9, 30), dt.date(2026, 9, 30),
                             dt.date(2026, 4, 1), dt.date(2026, 6, 30)) == dt.date(2026, 6, 30)
    # 3/31까지 본 1분기 → 직전 4분기(92일)를 넘지 않음
    assert same_progress_end(dt.date(2027, 1, 1), dt.date(2027, 1, 31), dt.date(2027, 3, 31),
                             dt.date(2026, 10, 1), dt.date(2026, 12, 31)) == dt.date(2026, 10, 31)


def _clear_undo():
    import streamlit as st
    for k in ("_undo_stack", "_undo_open"):
        st.session_state.pop(k, None)


def test_undo_insert_update_delete(store):
    _clear_undo()
    rec = dict(equip_id=1, start_date=D(2026, 7, 1), end_date=D(2026, 7, 1), hours=3, purpose="시험",
               usage_type="내부", company="")
    db.insert_logs([rec, dict(rec, hours=4)], "tester")
    ids = list(store.read("usage")["id"])
    db.update_logs({int(ids[0]): {"hours": 9}})
    db.delete_logs([int(ids[1])])
    assert len(store.read("usage")) == 1 and len(store.read("trash")) == 1
    assert db.undo_last() == "실적 1건 삭제"
    assert len(store.read("usage")) == 2 and len(store.read("trash")) == 0
    assert db.undo_last() == "실적 1건 수정"
    assert store.read("usage").set_index("id").loc[ids[0], "hours"] == "3"
    assert db.undo_last() == "실적 2건 추가"
    assert store.read("usage").empty
    assert db.undo_last() is None
    assert len(store.read("history")) >= 6


def test_undo_group_and_trash_restore(store):
    _clear_undo()
    rec = dict(equip_id=1, start_date=D(2026, 7, 1), end_date=D(2026, 7, 1), hours=3, purpose="시험",
               usage_type="내부", company="")
    with db.undo_group("묶음"):
        db.insert_logs([rec])
        db.insert_logs([rec])
    assert len(db.undo_stack()) == 1
    ids = list(store.read("usage")["id"])
    db.delete_logs([int(ids[0])])
    tid = list(store.read("trash")["id"])
    res = db.restore_trash(tid)
    assert res["restored"] == 1 and len(store.read("usage")) == 2 and store.read("trash").empty


def test_master_save_undo_and_trash(store):
    _clear_undo()
    import pandas as pd
    db.save_companies(pd.DataFrame([{"name": "가"}, {"name": "나"}]))
    db.save_companies(pd.DataFrame([{"id": 1, "name": "가"}]))  # '나' 삭제
    assert list(store.read("companies")["name"]) == ["가"]
    assert list(store.read("trash")["summary"]) == ["나"]
    assert db.undo_last() == "업체 저장"
    assert sorted(store.read("companies")["name"]) == ["가", "나"] and store.read("trash").empty


def test_set_company_brn_updates_and_adds(store):
    import pandas as pd
    db.save_companies(pd.DataFrame([{"name": "가", "brn": ""}, {"name": "나", "brn": "1112223333"}]))
    assert db.set_company_brn({"가": "123-45-67890", "다": "9998887777", "나": ""}) == 2
    got = dict(zip(store.read("companies")["name"], store.read("companies")["brn"].astype(str)))
    assert got == {"가": "1234567890", "나": "1112223333", "다": "9998887777"}
    s = db.get_settings()
    assert s["health_ok"] == {}
    db.save_settings(health_ok={"no_itube_facility": {"5": "2026-11-24"}})
    assert db.get_settings()["health_ok"] == {"no_itube_facility": {"5": "2026-11-24"}}


def test_compare_period_modes():
    import datetime as dt
    from core.calc import compare_period
    s, e, e_eff = dt.date(2026, 10, 1), dt.date(2026, 12, 31), dt.date(2026, 11, 2)
    ps, pe, label = compare_period("분기", s, e, e_eff, "직전")
    assert (ps, pe) == (dt.date(2026, 7, 1), dt.date(2026, 8, 2)) and "같은 기간" in label
    ps, pe, label = compare_period("분기", s, e, e_eff, "전년")
    assert (ps, pe) == (dt.date(2025, 10, 1), dt.date(2025, 11, 2)) and label.startswith("전년")
    # 직접 지정: 같은 길이만큼 바로 앞
    ps, pe, _ = compare_period("직접 지정", dt.date(2026, 3, 11), dt.date(2026, 3, 20), dt.date(2026, 3, 20))
    assert (ps, pe) == (dt.date(2026, 3, 1), dt.date(2026, 3, 10))


# ── 장비 › 세부장비 계층 ─────────────────────────────────────────

def _tree_store(store):
    store.rewrite("equipment", db._rows("equipment", [
        {"id": 1, "name": "시스템", "code": "2312-C-0001", "in_kpi": True, "order": 1},
        {"id": 2, "name": "믹서", "parent_id": 1, "kind": "세부장비", "in_kpi": False, "order": 2},
        {"id": 3, "name": "믹서(양극)", "parent_id": 2, "kind": "세부장비", "in_kpi": True, "order": 3},
        {"id": 4, "name": "단독장비", "in_kpi": True, "order": 4},
    ]))
    db.clear_caches()


def test_tree_order_labels_and_itube_unit(store):
    _tree_store(store)
    eq = db.load_equipment(full=True)
    assert list(eq["id"]) == [1, 2, 3, 4]
    assert list(eq["depth"]) == [0, 1, 2, 0]
    assert eq.set_index("id").at[3, "label"] == "믹서(양극) · 시스템"
    assert eq.set_index("id").at[3, "itube_id"] == 1 and pd.isna(eq.set_index("id").at[4, "itube_id"])
    assert sorted(db.descendants(eq)[1]) == [1, 2, 3]


def test_fold_name_only_middle_device(store):
    """'믹서' 아래 '믹서(양극)'뿐이면 기본 목록에서 '믹서'는 빠지고 양극이 위 장비에 바로 붙음. 믹서 실적은 위 장비로."""
    _tree_store(store)
    eq = db.load_equipment()
    assert list(eq["id"]) == [1, 3, 4]
    assert eq.set_index("id").at[3, "parent_id"] == 1
    db.insert_logs([dict(equip_id=2, start_date=D(2026, 7, 1), end_date=D(2026, 7, 1), hours=3, purpose="시험",
                         usage_type="내부", company="")], "t")
    assert list(db.load_logs()["equip_id"]) == [1]


def test_rollup_adds_child_hours_without_double_count(store):
    _tree_store(store)
    eq = db.load_equipment(full=True)
    logs = pd.DataFrame([_log(id=1, equip_id=3, hours=10), _log(id=2, equip_id=1, hours=5),
                         _log(id=3, equip_id=4, hours=2)])
    daily = calc.expand_daily(logs, "spread")
    sm = calc.equipment_summary(daily, eq, D(2026, 7, 1), D(2026, 7, 31), 2000).set_index("equip_id")
    assert sm.at[1, "사용시간"] == 15 and sm.at[2, "사용시간"] == 10 and sm.at[3, "사용시간"] == 10
    assert not sm.at[3, "KPI"]  # 상위가 대상이면 하위는 합계에서 뺌
    assert calc.totals(sm.reset_index())["used"] == 17


def test_logs_carry_itube_parent(store):
    _tree_store(store)
    db.insert_logs([dict(equip_id=3, start_date=D(2026, 7, 1), end_date=D(2026, 7, 1), hours=3, purpose="시험",
                         usage_type="내부", company="")], "t")
    r = db.load_logs().iloc[0]
    assert (r["equip_name"], r["itube_name"], r["itube_code"]) == ("믹서(양극)", "시스템", "2312-C-0001")


def test_delete_parent_reattaches_children(store):
    _tree_store(store)
    eq = db.load_equipment()
    db.save_equipment(eq[eq["id"] != 2])
    eq = db.load_equipment().set_index("id")
    assert eq.at[3, "parent_id"] == 1


def _excel(rows):
    import io
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "내부기준_test"
    head = ["대분류", "주장비(종)", "관리자", "0", "장비명(한글)", "장비구분", "ITUBE번호", "국가연구시설장비번호", "구분",
            "자산번호", "자산기준\n수량", "세부장비", "대수", "세세부장비/추후정리", "구매처", "제조사", "모델명", "장비위치",
            "시스템 구성", "장비용도", "비고"]
    ws.append(head)
    for r in rows:
        ws.append([r.get(h) for h in head])
    ws.merge_cells("E2:E4")
    ws.merge_cells("G2:G4")
    ws.merge_cells("L2:L3")
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_excel_import_builds_tree_and_keeps_ids():
    from core import equip_import as ei
    data = _excel([
        {"대분류": "5Ah", "장비명(한글)": "시스템", "장비구분": "주장비", "ITUBE번호": "2212-C-0709", "자산번호": "A1",
         "자산기준\n수량": 1, "세부장비": "5L 믹서", "대수": 1, "세세부장비/추후정리": "5L 믹서(양극)"},
        {"세세부장비/추후정리": "5L 믹서(음극)"},
        {"세부장비": "침수", "대수": 1, "세세부장비/추후정리": "침수시험기"},
        {"장비명(한글)": None, "ITUBE번호": "미등록장비", "장비구분": "주장비", "세부장비": "건조오븐", "대수": 0,
         "세세부장비/추후정리": "건조오븐", "자산번호": "B2"},
    ])
    parsed = ei.parse(data)
    names = [(p["name"], p["parent_tmp"]) for p in parsed]
    assert names == [("시스템", None), ("5L 믹서", 0), ("5L 믹서(양극)", 1), ("5L 믹서(음극)", 1),
                     ("침수시험기", 0), ("건조오븐", None)]
    existing = pd.DataFrame([{"id": 7, "name": "시스템", "code": "2212-C-0709", "in_kpi": True},
                             {"id": 9, "name": "건조오븐", "code": "", "in_kpi": True}])
    out = ei.merge_with_existing(parsed, existing)
    assert [r["id"] for r in out][:1] == [7] and out[-1]["id"] == 9
    assert out[1]["parent_id"] == 7 and out[2]["parent_id"] == out[1]["id"]


def test_performance_file_fills_old_sheet_layout(store):
    import io as _io
    from openpyxl import load_workbook
    from core import perf_export
    _tree_store(store)
    db.insert_logs([
        dict(equip_id=3, start_date=D(2026, 7, 30), end_date=D(2026, 8, 2), hours=40, purpose="생산",
             usage_type="내부", company="", dept="연구팀", include_holidays="Y", created_by="홍길동"),
        dict(equip_id=1, start_date=D(2026, 8, 1), end_date=D(2026, 8, 1), hours=5, purpose="시험",
             usage_type="외부", company="가나전지", include_holidays="Y"),
        dict(equip_id=4, start_date=D(2026, 9, 1), end_date=D(2026, 9, 1), hours=3, purpose="분석",
             usage_type="외부", company="가나전지", include_holidays="Y"),
    ], "t")
    logs, eq = db.load_logs(), db.load_equipment()
    data, info = perf_export.make_performance_file(logs, eq, None, D(2026, 8, 1), D(2026, 8, 31),
                                                   today=D(2026, 11, 4))
    assert info["count"] == 2 and info["hours"] == 25  # 7/30~8/2 40h 중 8월 몫 20h + 5h
    wb = load_workbook(_io.BytesIO(data))
    assert wb.sheetnames == ["가동데이터(2026)", "가동률_전체", "가동률_시험", "가동률_제조", "장비목록"]
    ws = wb["가동데이터(2026)"]
    assert ws["A4"].value == "접수번호" and ws["P5"].value == "장비명" and ws["S5"].value.date() == D(2026, 8, 1)
    row = {ws.cell(8 + 1, c).value for c in range(1, 19)} | {ws.cell(10, c).value for c in range(1, 19)}
    assert "연구팀" in row and "제조" in row and "믹서(양극)" in row
    allsh = wb["가동률_전체"]
    names = [allsh.cell(r, 2).value for r in range(8, 12)]
    assert names[0] == "시스템" and allsh.cell(8, 5).value == 25  # 세부장비 시간이 주장비에 더해짐
    assert allsh.cell(8, 6).value == 15  # 8/1: 세부 10 + 주장비 5
    assert "합계" in names and allsh.cell(names.index("합계") + 8, 5).value == 25
    assert perf_export.file_name(D(2026, 8, 1), D(2026, 8, 31)) == "장비실적_2026년8월.xlsx"
    assert perf_export._weeknum(D(2026, 1, 3)) == 1 and perf_export._weeknum(D(2026, 1, 4)) == 2


def test_sheet_read_many_one_request():
    """화면용 탭을 구글 API 요청 한 번으로 읽고, 빈 탭·짧은 행도 표 모양으로 맞춥니다."""
    class WS:
        def __init__(self, title):
            self.title = title

    class SS:
        calls = 0

        def values_batch_get(self, ranges):
            SS.calls += 1
            assert ranges == ["'업체'", "'담당자'"]
            return {"valueRanges": [{"values": [db.heads("companies"), ["1", "가나"], ["", ""]]}, {}]}

    store = db.SheetStore.__new__(db.SheetStore)
    store.ss, store.ws = SS(), {"companies": WS("업체"), "staff": WS("담당자")}
    out = store.read_many(["companies", "staff"])
    assert SS.calls == 1
    assert list(out["companies"].columns) == db.cols("companies") and len(out["companies"]) == 1
    assert out["companies"].iloc[0]["name"] == "가나" and out["companies"].iloc[0]["note"] == ""
    assert out["staff"].empty and list(out["staff"].columns) == db.cols("staff")


def test_summary_rolls_up_children_once():
    """세부장비 실적은 상위 장비에 더해지고, 건수는 같은 실적을 두 번 세지 않습니다."""
    eq = pd.DataFrame([
        dict(id=1, name="주", code="A", kind="", manager="", annual_hours=2000, acquired_on=None, retired_on=None,
             in_kpi=True, parent_id=None),
        dict(id=2, name="세부", code="", kind="", manager="", annual_hours=2000, acquired_on=None, retired_on=None,
             in_kpi=True, parent_id=1),
    ])
    logs = pd.DataFrame([_log(id=1, equip_id=1, hours=3), _log(id=2, equip_id=2, hours=5)])
    sm = calc.equipment_summary(calc.expand_daily(logs), eq, D(2026, 7, 1), D(2026, 7, 31), 2000).set_index("equip_id")
    assert sm.at[1, "사용시간"] == 8 and sm.at[1, "건수"] == 2
    assert sm.at[2, "사용시간"] == 5 and sm.at[2, "건수"] == 1
    assert bool(sm.at[2, "KPI"]) is False  # 상위가 이미 산정 대상


def _tree():
    rows = [  # id, name, code, parent, location
        (1, "전극제조 시스템", "2212-C-0709", None, "센터(문백)"),
        (2, "전극 코터", "", 1, "센터(문백)"),
        (3, "전극 코터(양극)", "", 2, "센터(문백)"),
        (4, "극판 제조 시스템", "2312-C-0436", None, "센터(오창)"),
        (5, "전극 코터(양극)", "", 4, "센터(오창)"),
        (6, "방폭챔버", "2406-C-0013", None, "센터(오창)"),
        (7, "방폭챔버", "2406-C-0010", None, "센터(오창)"),
    ]
    df = pd.DataFrame([{"id": i, "name": n, "code": c, "parent_id": p, "location": loc, "kind": "", "in_kpi": "Y"}
                       for i, n, c, p, loc in rows])
    return db.add_pick_labels(db._equipment_frame(df))


def test_pick_only_leaf_devices_with_short_names():
    eq = _tree()
    short = dict(zip(eq["id"], eq["short"]))
    assert sorted(db.pick_ids(eq)) == [3, 5, 6, 7]  # 세부장비가 있는 장비(1, 2, 4)는 고를 수 없음
    assert short[3] == "전극 코터(양극) · 문백" and short[5] == "전극 코터(양극) · 오창"  # 같은 이름만 구분
    assert short[2] == "전극 코터"
    assert short[6] == "방폭챔버 2호기" and short[7] == "방폭챔버 1호기"  # 센터도 같으면 장비번호 순으로 n호기
    assert db.path_text(eq, 3) == "전극 코터 › 전극제조 시스템 (2212-C-0709)"


def test_leaf_hours_roll_up_to_parent():
    eq = _tree()
    logs = pd.DataFrame([_log(id=1, equip_id=3, hours=6), _log(id=2, equip_id=5, hours=4)])
    sm = calc.equipment_summary(calc.expand_daily(logs), eq, D(2026, 7, 1), D(2026, 7, 1), 2000).set_index("equip_id")
    assert sm.at[3, "사용시간"] == 6 and sm.at[2, "사용시간"] == 6 and sm.at[1, "사용시간"] == 6
    assert sm.at[4, "사용시간"] == 4


def test_maint_save_load_and_delete(store):
    rows = pd.DataFrame([
        {"id": None, "date": D(2026, 10, 1), "equip_id": 1, "equip_ref": "", "kind": "점검", "content": "분기 점검",
         "staff": "김", "note": ""},
        {"id": None, "date": D(2026, 11, 3), "equip_id": None, "equip_ref": "", "kind": "", "content": "",
         "staff": "", "note": ""},  # 빈 줄은 버림
        {"id": None, "date": D(2026, 11, 2), "equip_id": None, "equip_ref": "옛 장비", "kind": "수리",
         "content": "보드 교체", "staff": "", "note": ""},
    ])
    assert db.save_maint(rows) == 2
    df = db.load_maint()
    # 2026-12-10: 연도(비면 날짜의 해) 최근부터, 같은 해는 등록 순서 (기관 엑셀과 같은 순서)
    assert list(df["content"]) == ["분기 점검", "보드 교체"]
    assert df.loc[0, "equip_ref"] == "장비A" and df.loc[1, "equip_ref"] == "옛 장비"
    assert list(df["year"]) == [2026, 2026]
    db.save_maint(df[df["content"] == "분기 점검"])
    assert list(db.load_maint()["content"]) == ["분기 점검"]
    assert list(store.read("trash")["table"]) == ["maint"]


def test_equip_info_rows_save_undo_and_photo_fits(store):
    db.save_info_rows("equip_specs", 4, [{"item": "용량", "value": "5 L"}, {"item": "전원", "value": "380V"}])
    db.save_info_rows("equip_specs", 9, [{"item": "해상도", "value": "1 um"}])
    sp = db.load_info()["equip_specs"]
    mine = sp[sp["equip_id"] == "4"].to_dict("records")
    assert [r["item"] for r in mine] == ["용량", "전원"]
    # 한 줄 고치고 한 줄 지우기 → 다른 장비 줄은 그대로
    db.save_info_rows("equip_specs", 4, [{"id": mine[1]["id"], "item": "전원", "value": "3상 380V"}])
    sp = db.load_info()["equip_specs"]
    assert list(sp.loc[sp["equip_id"] == "4", "value"]) == ["3상 380V"]
    assert list(sp.loc[sp["equip_id"] == "9", "item"]) == ["해상도"]
    db.undo_last()
    sp = db.load_info()["equip_specs"]
    assert sorted(sp.loc[sp["equip_id"] == "4", "value"]) == ["380V", "5 L"]
    assert db.save_info_note(4, "세척 필수", "") and not db.save_info_note(4, "세척 필수", "")


def test_photo_shrink_fits_sheet_cell():
    import io
    from PIL import Image
    from core import photos
    bio = io.BytesIO()
    Image.effect_noise((3000, 2000), 90).convert("RGB").save(bio, "PNG")
    thumb, big = photos.shrink(bio.getvalue())
    assert len(thumb) <= photos.THUMB_MAX and len(big) <= photos.PHOTO_MAX


def test_cs_activity_crud_undo_and_trash(store):
    from core import cs
    ids = cs.insert([{"date": D(2026, 11, 4), "kind": "방문", "title": "라인 견학", "company": "가나다",
                      "equip_ids": [], "status": "이상한값"}])
    df = cs.load()
    assert len(df) == 1 and df.loc[0, "status"] == "접수" and df.loc[0, "kind"] == "방문"
    assert cs.check({"date": None, "title": ""}) and not cs.check({"date": D(2026, 11, 4), "title": "x"})
    cs.update({ids[0]: {"status": "완료", "action": "회신"}})
    assert cs.load().loc[0, "status"] == "완료"
    db.undo_last()
    assert cs.load().loc[0, "status"] == "접수"
    cs.delete(ids)
    assert cs.load().empty and len(db.load_trash()) == 1
    db.undo_last()
    assert len(cs.load()) == 1
    s = cs.stats(cs.load(), D(2026, 11, 5))
    assert s["month"] == 1 and s["open"] == 1 and s["companies"] == 1
    assert cs.to_excel(cs.load())[:2] == b"PK"


def test_cs_category_edu_range_and_people(store):
    from core import cs
    cs.insert([
        {"date": D(2026, 7, 20), "end_date": D(2026, 8, 14), "category": "교육/투어", "title": "현장실습 교육",
         "company": "가나 대학", "people": "40"},
        {"date": D(2026, 3, 13), "end_date": D(2026, 3, 13), "category": "교육/투어", "title": "방문 투어",
         "company": "다라 기관", "people": 5},
        {"date": D(2026, 1, 26), "category": "", "title": "장비 문의", "company": "마바",
         "phone": "010-1234-5678", "email": "a@b.kr"},
    ])
    db.get_store().append(cs.T, db._rows(cs.T, [{"id": "9", "date": "2026-02-02", "title": "옛 이름", "category": "문의"}]))
    cs.load.clear()
    assert cs.load().set_index("title").loc["옛 이름", "category"] == "CS"  # 잠깐 쓴 '문의' = CS
    db.get_store().delete_ids(cs.T, ["9"])
    cs.load.clear()
    df = cs.load().set_index("title")
    assert df.loc["현장실습 교육", "end_date"] == pd.Timestamp(2026, 8, 14)
    assert pd.isna(df.loc["방문 투어", "end_date"])  # 하루짜리는 끝 날짜 비움
    assert df.loc["장비 문의", "category"] == "CS" and df.loc["장비 문의", "phone"] == "010-1234-5678"
    s = cs.stats(cs.load(), D(2026, 12, 10))
    assert (s["ask"], s["edu"], s["people"], s["orgs"]) == (1, 2, 45, 2)
    assert cs.check({"date": D(2026, 5, 2), "end_date": D(2026, 5, 1), "title": "x"})
    xs = pd.read_excel(io.BytesIO(cs.to_excel(cs.load())), sheet_name=None, header=3)
    assert list(xs) == ["CS", "교육·투어"]
    assert list(xs["CS"].columns[:4]) == ["순번", "날짜", "기관·업체", "지원 내용"] and len(xs["CS"]) == 1
    e = xs["교육·투어"]
    assert e["지원 날짜"].tolist()[:2] == ["2026-03-13", "2026-07-20 ~ 08-14"]  # 오래된 것부터, 기간은 ~
    assert e.iloc[-1]["순번"] == "합계" and e.iloc[-1]["인원"] == 45


def _same(a, b):
    k = lambda d: d.astype(str).sort_values("id").reset_index(drop=True)  # noqa: E731
    return k(a).equals(k(b))


def test_writes_update_snapshot_without_reread(store, monkeypatch):
    """2026-11-18: 저장·수정·삭제한 내용이 시트를 다시 읽지 않고도 화면용 묶음에 그대로 반영되는지."""
    db._snapshot()  # 화면이 한 번 읽어 둔 상태
    reads = []
    real = store.read
    monkeypatch.setattr(store, "read", lambda t: (reads.append(t), real(t))[1])
    rec = dict(equip_id=1, start_date=D(2026, 7, 1), end_date=D(2026, 7, 3), hours=2.5, purpose="시험",
               usage_type="내부", company="업체A", fee=15000)
    db.insert_logs([rec, dict(rec, hours=4)], "tester")
    assert "usage" not in db._STALE
    assert _same(db._snapshot()["usage"], real("usage"))
    ids = list(real("usage")["id"])
    db.update_logs({int(ids[0]): {"hours": 7, "company": "업체B"}})
    assert "usage" not in db._STALE and _same(db._snapshot()["usage"], real("usage"))
    db.delete_logs([int(ids[1])])
    assert "usage" not in db._STALE and _same(db._snapshot()["usage"], real("usage"))
    assert len(real("trash")) == 1
    reads.clear()
    logs = db.load_logs()
    assert "usage" not in reads  # 저장 뒤 시트를 다시 읽지 않음
    assert list(logs["hours"]) == [7]


def test_write_during_other_read_falls_back_to_reread(store):
    db._snapshot()
    tok = db._dirty("usage")
    db._tab("usage")  # 쓰는 도중에 다른 화면이 그 탭을 다시 읽음
    db._applied("usage", tok, lambda d: d.iloc[0:0])
    db.refresh_data()
    assert "usage" in db._STALE  # 겹칠 수 있으니 반영하지 않고 다음에 다시 읽음


def test_same_name_system_keeps_name_and_units_get_numbers():
    """2026-11-19 방폭챔버 4대를 한 시스템으로: 시스템은 이름 그대로, 안의 장비만 i-Tube 번호 순 n호기."""
    rows = [(10, "방폭챔버", "", None), (11, "방폭챔버", "2406-C-0013", 10), (12, "방폭챔버", "2406-C-0010", 10),
            (13, "방폭챔버", "2406-C-0012", 10), (14, "방폭챔버", "2406-C-0011", 10)]
    df = pd.DataFrame([{"id": i, "name": n, "code": c, "parent_id": p, "location": "센터(오창)", "kind": "주장비",
                        "in_kpi": "N" if i == 10 else "Y"} for i, n, c, p in rows])
    eq = db.add_pick_labels(db._equipment_frame(df))
    short = dict(zip(eq["id"], eq["short"]))
    assert short == {10: "방폭챔버", 12: "방폭챔버 1호기", 14: "방폭챔버 2호기", 13: "방폭챔버 3호기", 11: "방폭챔버 4호기"}
    assert dict(zip(eq["id"], eq["itube_id"]))[11] == 11  # 각 호기는 자기 i-Tube 번호로 올라감


def test_itube_fills_blank_detail_product_purpose():
    """예전 시트·시험파트에서 가져온 실적처럼 지원개요·제품명이 없어도 i-Tube 파일 칸이 비지 않음."""
    import io as _io
    import datetime as _dt
    from openpyxl import load_workbook as _lw
    from core import itube as _it
    d = _dt.date(2026, 9, 1)
    base = dict(samples=1, disclose="N", include_holidays="N", fee=0, hours=4, start_date=d, end_date=d,
                industry="전기전자", item="이차전지_에너지", sub_item="이차전지", equip_kind="주장비", etc="",
                usage_type="외부", brn="1", dept="", detail="", product="", purpose_detail="")
    recs = [dict(base, id=1, purpose="생산", company="A", equip_name="e", equip_code="C1"),
            dict(base, id=2, purpose="시험", company="B", equip_name="e", equip_code="C2", purpose_detail="열충격시험"),
            dict(base, id=3, purpose="생산", company="A", equip_name="e", equip_code="C3")]
    hist = [dict(id=9, itube_code="C3", company="A", dept="", purpose="생산", product="배터리 전극",
                 detail="· 지원개요 : 5Ah급 셀 개발 지원\n· 인증/인정/시험법 : -\n· 지원내용 :")]
    ws = _lw(_io.BytesIO(_it.make_itube_file(recs, [], None, hist)))["Sheet1"]
    rows = [[ws.cell(r, c).value for c in range(1, 23)] for r in range(4, 7)]
    assert all(r[8] and r[11] and r[20] for r in rows)  # 제품명 · 세부지원내용 · 사용목적(U)
    assert rows[0][11].endswith("지원내용 : 배터리 시제품 제조")
    assert "열충격시험" in rows[1][11] and rows[1][20] == "열충격시험"
    assert "5Ah급 셀 개발 지원" in rows[2][11] and rows[2][8] == "배터리 전극"


def test_itube_merges_daily_rows_into_period():
    """하루씩 나뉜 같은 내용의 실적은 기간 한 줄로 (주말 건너뛰어도 이어짐, 달이 바뀌면 나눔)."""
    import datetime as _dt
    from core import itube as _it
    D = _dt.date
    base = dict(purpose="생산", usage_type="외부", company="A", brn="1", equip_name="e", equip_code="C1",
                detail="x", product="p", purpose_detail="x", samples=1, fee=0, include_holidays="N")
    days = [D(2026, 9, 1), D(2026, 9, 1), D(2026, 9, 2), D(2026, 9, 3), D(2026, 9, 4), D(2026, 9, 7),  # 금→월
            D(2026, 9, 9),                                                            # 9/8 평일 빔 → 새 줄
            D(2026, 9, 30), D(2026, 10, 1)]                                          # 달 바뀜 → 새 줄
    recs = [dict(base, start_date=d, end_date=d, hours=4) for d in days]
    recs.append(dict(base, company="B", start_date=D(2026, 9, 2), end_date=D(2026, 9, 2), hours=4))
    out = _it.merge_periods(recs)
    got = [(r["company"], r["start_date"], r["end_date"], r["hours"]) for r in out]
    assert got == [("A", D(2026, 9, 1), D(2026, 9, 7), 24), ("B", D(2026, 9, 2), D(2026, 9, 2), 4),
                   ("A", D(2026, 9, 9), D(2026, 9, 9), 4), ("A", D(2026, 9, 30), D(2026, 9, 30), 4),
                   ("A", D(2026, 10, 1), D(2026, 10, 1), 4)]


def test_itube_holidays_always_n():
    """휴무일자포함은 모두 N, 주말 포함 실적은 평일 몫만 (2026-11-23)."""
    import io as _io
    import datetime as _dt
    from openpyxl import load_workbook as _lw
    from core import itube as _it
    d = _dt.date(2026, 9, 1)
    rec = dict(purpose="시험", usage_type="외부", company="A", brn="1", equip_name="e", equip_code="C1",
               equip_kind="주장비", start_date=d, end_date=d + _dt.timedelta(days=6), hours=148,
               include_holidays="Y", samples=1, fee=0)
    ws = _lw(_io.BytesIO(_it.make_itube_file([rec], [], None)))["Sheet1"]
    assert ws.cell(4, 18).value == "N" and ws.cell(4, 19).value == round(148 * 5 / 7)


def test_itube_borrows_only_same_purpose():
    """내부 교육 실적의 제품명이 같은 장비의 내부 생산 실적으로 번지지 않음 (2026-11-24)."""
    import io as _io
    import datetime as _dt
    from openpyxl import load_workbook as _lw
    from core import itube as _it
    d = _dt.date(2026, 10, 1)
    rec = dict(purpose="생산", usage_type="내부", company="", brn="", dept="센터", equip_name="e", equip_code="C1",
               start_date=d, end_date=d, hours=4, include_holidays="N", samples=1, fee=0, sub_item="이차전지",
               detail="", product="", purpose_detail="")
    hist = [dict(id=1, start_date=_dt.date(2026, 5, 12), itube_code="C1", company="", dept="센터", purpose="교육",
                 product="배터리 제조 교육", detail="· 지원개요 : 배터리 제조 현장 실습"),
            dict(id=2, start_date=_dt.date(2026, 4, 7), itube_code="C1", company="", dept="센터", purpose="생산",
                 product="배터리 전극", detail="· 지원개요 : 배터리 전극 제조")]
    ws = _lw(_io.BytesIO(_it.make_itube_file([rec], [], None, hist)))["Sheet1"]
    assert ws.cell(4, 9).value == "배터리 전극" and "배터리 전극 제조" in ws.cell(4, 12).value


def test_itube_dept_on_every_row():
    """2026-12-14 사용자: 내부부서명 = 담당자 부서, 외부·내부 모든 줄에."""
    from core import itube
    base = {"purpose": "시험", "start_date": "2026-03-02", "end_date": "2026-03-02", "hours": 8,
            "include_holidays": "N", "dept": "배터리연구센터"}
    for ut in ("외부", "내부", "내부 타부서", "간접지원"):
        assert itube._fill_defaults(dict(base, usage_type=ut))["dept"] == "배터리연구센터"
    assert itube._fill_defaults(dict(base, usage_type="외부", dept=""))["dept"] == "차세대에너지센터"


def test_itube_dept_from_staff():
    import pandas as pd
    from views.export import fill_dept_from_staff
    sel = pd.DataFrame([{"created_by": "박해철", "dept": ""}, {"created_by": "외부인", "dept": "옛부서"},
                        {"created_by": "구봉준", "dept": "옛부서"}])
    out = fill_dept_from_staff(sel, {"박해철": "차세대에너지센터", "구봉준": "새부서"})
    assert list(out["dept"]) == ["차세대에너지센터", "옛부서", "새부서"]


def test_apply_staff_dept_on_save():
    from core import db
    row = {"created_by": "박해철", "dept": ""}
    db._apply_staff_dept(row, {"박해철": "차세대에너지센터"})
    assert row["dept"] == "차세대에너지센터"
    row = {"created_by": "모름", "dept": "그대로"}
    db._apply_staff_dept(row, {"박해철": "차세대에너지센터"})
    assert row["dept"] == "그대로"


def test_itube_check_rows_flags_missing_brn():
    from core import itube
    rows = itube.prepare([{"purpose": "시험", "usage_type": "외부", "company": "가나", "brn": "",
                           "industry": "전기전자", "item": "이차전지_에너지", "sub_item": "이차전지",
                           "start_date": "2026-03-02", "end_date": "2026-03-02", "hours": 8,
                           "include_holidays": "N", "equip_name": "x", "equip_code": "1"}])
    assert any("사업자등록번호" in b["문제"] for b in itube.check_rows(rows))


def test_itube_selection_skips_future_rows(monkeypatch):
    import datetime as dt
    import pandas as pd
    from views import export as ex
    monkeypatch.setattr(ex.db, "load_companies", lambda: pd.DataFrame())
    t = pd.Timestamp(dt.date.today())
    logs = pd.DataFrame([
        {"id": "1", "start_date": t, "end_date": t, "itube_code": "1", "itube_name": "a", "equip_name": "a",
         "equip_code": "1", "usage_type": "외부", "purpose": "시험", "equip_id": 1},
        {"id": "2", "start_date": t, "end_date": t + pd.Timedelta(days=3), "itube_code": "1", "itube_name": "a",
         "equip_name": "a", "equip_code": "1", "usage_type": "외부", "purpose": "시험", "equip_id": 1}])
    sel, _ = ex.itube_selection(logs, dt.date.today(), dt.date.today() + dt.timedelta(days=30))
    assert list(sel["id"]) == ["1"]


def test_pole_devices_listed_anode_first(store):
    """2026-12-17 사용자: 양극 믹서·코터·프레스 → 음극 믹서·코터·프레스 (묶음 이름 줄을 뺀 목록)."""
    rows, n = [{"id": 1, "name": "전극제조 시스템", "code": "2312-C-0001", "in_kpi": True, "order": 1}], 2
    for mach in ("5L 믹서", "전극 코터", "롤프레스"):
        mid = n
        rows.append({"id": mid, "name": mach, "parent_id": 1, "kind": "세부장비", "in_kpi": False, "order": n})
        for pole in ("양극", "음극"):
            n += 1
            rows.append({"id": n, "name": f"{mach}({pole})", "parent_id": mid, "kind": "세부장비",
                         "in_kpi": True, "order": n})
        n += 1
    rows.append({"id": 50, "name": "칠러", "parent_id": 1, "kind": "세부장비", "in_kpi": True, "order": 99})
    store.rewrite("equipment", db._rows("equipment", rows))
    db.clear_caches()
    names = list(db.load_equipment()["name"])
    assert names == ["전극제조 시스템", "5L 믹서(양극)", "전극 코터(양극)", "롤프레스(양극)",
                     "5L 믹서(음극)", "전극 코터(음극)", "롤프레스(음극)", "칠러"]
    full = list(db.load_equipment(full=True)["name"])  # 장비 정보(시트 그대로)는 기계별 묶음 유지
    assert full[1:4] == ["5L 믹서", "5L 믹서(양극)", "5L 믹서(음극)"]


def test_itube_one_row_per_main_equipment_day():
    """2026-12-17 사용자: i-Tube 는 주장비가 대표라 같은 날 하루 최대 8시간 한 줄 (노칭기 양극·음극 각 8h → 8h).

    업체가 다르면 업체마다 한 줄이지만 합계는 8시간, 사용료는 그대로. 하루 24h 기록은 평일 8h."""
    import datetime as _dt
    import pandas as pd
    from core import calc, itube as _it
    D = _dt.date
    base = dict(purpose="생산", usage_type="외부", company="A", brn="1", equip_name="주장비", equip_code="C1",
                detail="x", product="p", purpose_detail="x", samples=1, include_holidays="N")
    recs = [dict(base, id=1, equip_id=2, start_date=D(2026, 12, 14), end_date=D(2026, 12, 14), hours=8, fee=100),
            dict(base, id=2, equip_id=3, start_date=D(2026, 12, 14), end_date=D(2026, 12, 14), hours=8, fee=50),
            dict(base, id=3, equip_id=2, company="B", start_date=D(2026, 12, 15), end_date=D(2026, 12, 15), hours=8, fee=0),
            dict(base, id=4, equip_id=3, start_date=D(2026, 12, 15), end_date=D(2026, 12, 15), hours=8, fee=0),
            dict(base, id=5, equip_id=9, equip_name="긴 시험", equip_code="C9", include_holidays="Y",
                 start_date=D(2026, 12, 7), end_date=D(2026, 12, 13), hours=168, fee=700)]
    logs = pd.DataFrame(recs)
    for c in ("start_date", "end_date"):
        logs[c] = pd.to_datetime(logs[c])
    caps = {1: (8.0, 1), 2: (8.0, 1), 3: (8.0, 1), 9: (8.0, 9)}
    daily = calc.expand_daily_raw(logs, "spread", caps)
    rows = _it.prepare(recs, [], daily)
    got = sorted((r["equip_code"], r["company"], r["start_date"], r["end_date"], r["hours"], round(r["fee"])) for r in rows)
    assert got == [("C1", "A", D(2026, 12, 14), D(2026, 12, 14), 8, 150),  # 양극 8h + 음극 8h → 8h 한 줄
                   ("C1", "A", D(2026, 12, 15), D(2026, 12, 15), 4, 0),  # 15일은 B와 나눠 써서 따로 (하루 시간이 다름)
                   ("C1", "B", D(2026, 12, 15), D(2026, 12, 15), 4, 0),
                   ("C9", "A", D(2026, 12, 7), D(2026, 12, 11), 40, 700)]  # 7일 168h → 평일 5일 × 8h
    assert all(r["include_holidays"] == "N" for r in rows)
    # daily 없이 부르면 예전처럼 입력한 시간 그대로
    assert sum(r["hours"] for r in _it.prepare(recs[:2], [])) == 16


def _itube_day_loads(rows):
    """i-Tube 줄을 평일에 고르게 나눠 본 장비·날짜별 시간 (i-Tube 가 보는 하루 시간)."""
    import datetime as _dt
    from core import calc, itube as _it
    hol = calc.kr_holidays({2025, 2026, 2027})
    load = {}
    for r in rows:
        a, b = r["start_date"], r["end_date"]
        days = [a + _dt.timedelta(k) for k in range((b - a).days + 1)]
        wd = [d for d in days if d.weekday() < 5 and d not in hol] or days
        for d in wd:
            k = (r["equip_code"], r["equip_name"], d)
            load[k] = load.get(k, 0) + _it._cell_value("hours", r) / len(wd)
    return load


def test_itube_never_over_8h_random_mix():
    """2026-12-17 사용자: "무조건 어떤 경우에도 주장비가 8시간을 넘으면 안됨".

    여러 업체·세부장비·주장비 자신·기간 실적(달 넘김·주말 포함·하루 24h)·0시간·공휴일·묶음 장비(4대 = 32h)를 섞어
    i-Tube 줄을 만들고: 장비·날짜마다 하루 최대 이하, 합계 = 가동률 몫, 사용료 합계 그대로, 시간이 잡힌 실적은 빠지지 않음."""
    import datetime as _dt
    import random
    import pandas as pd
    from core import calc, itube as _it
    rnd = random.Random(7)
    # 장비: 1 주장비(세부 2,3) · 9 충방전 주장비(세부 10) · 81 묶음 4대(세부 82) · 25 번호 없는 시설(세부 27)
    caps = {1: (8.0, 1), 2: (8.0, 1), 3: (8.0, 1), 9: (8.0, 9), 10: (8.0, 9), 81: (32.0, 81), 82: (32.0, 81),
            25: (8.0, 25), 27: (8.0, 25)}
    unit = {1: ("C1", "전극"), 2: ("C1", "전극"), 3: ("C1", "전극"), 9: ("C9", "충방전"), 10: ("C9", "충방전"),
            81: ("-", "방폭"), 82: ("-", "방폭"), 25: ("-", "항온항습"), 27: ("-", "항온항습")}
    recs = []
    for i in range(400):
        eid = rnd.choice(list(caps))
        s = _dt.date(2026, 1, 1) + _dt.timedelta(rnd.randrange(0, 360))
        n = rnd.choice([0, 0, 0, 1, 2, 6, 20, 45])
        e = s + _dt.timedelta(n)
        h = rnd.choice([0, 1, 3, 4.5, 5, 7, 8, 8, 12, 24]) * (n + 1)
        code, name = unit[eid]
        recs.append(dict(id=i, equip_id=eid, equip_code=code, equip_name=name, company=rnd.choice("가나다라"),
                         purpose=rnd.choice(["시험", "생산"]), usage_type="외부", brn="1", detail="x", product="p",
                         purpose_detail="x", samples=1, start_date=s, end_date=e, hours=h,
                         fee=rnd.choice([0, 0, 10000, 33333]), include_holidays=rnd.choice("NY"),
                         day_limit=caps[eid][0]))
    logs = pd.DataFrame(recs)
    for c in ("start_date", "end_date"):
        logs[c] = pd.to_datetime(logs[c])
    daily = calc.expand_daily_raw(logs, "spread", caps)
    rows = _it.prepare(recs, [], daily)
    lim = {unit[k]: caps[k][0] for k in caps}
    over = {k: v for k, v in _itube_day_loads(rows).items() if v > lim[k[:2]] + 1e-9}
    assert not over
    # 가동률(KPI) 몫과 같은 합계 (줄마다 정수라 장비마다 반올림 1시간 안쪽)
    assert abs(sum(r["hours"] for r in rows) - daily["hours"].sum()) <= len(lim)
    kept = {r["id"] for r in recs} - {r["id"] for r in _it.left_out(recs, daily)}
    assert sum(r["fee"] for r in rows) == sum(r["fee"] for r in recs if r["id"] in kept)  # 사용료 그대로
    assert {r["company"] for r in rows} <= set("가나다라") and all(isinstance(r["hours"], int) for r in rows)


def test_itube_day_limit_guard():
    """가동률 묶음과 i-Tube 장비가 어긋나도 i-Tube 장비 하루 최대(day_limit)까지만."""
    import datetime as _dt
    import pandas as pd
    from core import calc, itube as _it
    d = _dt.date(2026, 12, 16)
    base = dict(usage_type="외부", brn="1", purpose="시험", equip_code="C1", equip_name="주", detail="x", product="p",
                purpose_detail="x", samples=1, start_date=d, end_date=d, include_holidays="N", fee=0, day_limit=8.0)
    recs = [dict(base, id=1, equip_id=1, company="가", hours=8), dict(base, id=2, equip_id=2, company="나", hours=8)]
    logs = pd.DataFrame(recs)
    for c in ("start_date", "end_date"):
        logs[c] = pd.to_datetime(logs[c])
    daily = calc.expand_daily_raw(logs, "spread", {1: (8.0, 1), 2: (8.0, 2)})  # 가동률은 따로 묶음 (16h)
    assert sum(r["hours"] for r in _it.prepare(recs, [], daily)) == 8


def test_itube_merge_safe_keeps_one_line_when_safe():
    """혼자 쓴 날은 시간이 달라도 한 줄, 같이 쓴 날은 고르게 나눠 봐도 8시간 이하일 때만 합침."""
    import datetime as _dt
    from core import itube as _it
    D = _dt.date
    base = dict(usage_type="외부", brn="1", purpose="시험", equip_code="C1", equip_name="주", detail="x", product="p",
                purpose_detail="x", samples=1, include_holidays="N", fee=0, day_limit=8.0, dept="")
    rows = [dict(base, company="가", start_date=D(2026, 1, 5), end_date=D(2026, 1, 5), hours=8),
            dict(base, company="가", start_date=D(2026, 1, 6), end_date=D(2026, 1, 6), hours=4),
            dict(base, company="나", start_date=D(2026, 1, 6), end_date=D(2026, 1, 6), hours=4),
            dict(base, company="나", start_date=D(2026, 1, 7), end_date=D(2026, 1, 7), hours=8)]
    out = _it.merge_safe([dict(r) for r in rows])
    loads = _itube_day_loads(out)
    assert max(loads.values()) <= 8 and sum(r["hours"] for r in out) == 24
    # 가 5~6일을 한 줄(12h)로 하면 6일이 6+... 로 8h 를 넘으므로 나뉘어야 함
    assert len(out) == 4
    solo = [dict(base, company="가", start_date=D(2026, 1, d), end_date=D(2026, 1, d), hours=h) for d, h in ((5, 8), (6, 3), (7, 5))]
    assert [(r["start_date"], r["end_date"], r["hours"]) for r in _it.merge_safe(solo)] == [(D(2026, 1, 5), D(2026, 1, 7), 16)]


def test_itube_default_ref_first_month_of_quarter():
    import datetime as dt
    from views.export import itube_default_ref
    assert itube_default_ref(dt.date(2027, 1, 5)) == dt.date(2026, 12, 31)
    assert itube_default_ref(dt.date(2026, 10, 20)) == dt.date(2026, 9, 30)
    assert itube_default_ref(dt.date(2026, 12, 22)) is None
    assert itube_default_ref(dt.date(2026, 11, 2)) is None


def test_itube_rows_grouped_by_device_order():
    """2026-12-24: i-Tube 줄 = 장비 목록 순서 → 날짜 (날짜순이면 한 장비 줄이 흩어져 맞춰 보기 어려움)."""
    import datetime as _dt
    from core import itube as _it
    base = dict(samples=1, disclose="N", include_holidays="N", fee=0, hours=4, industry="전기전자",
                item="이차전지_에너지", sub_item="이차전지", equip_kind="주장비", etc="", usage_type="내부",
                brn="1", dept="", detail="x", product="p", purpose_detail="", purpose="시험", company="A")
    d1, d2 = _dt.date(2026, 11, 2), _dt.date(2026, 11, 10)
    recs = [dict(base, id=1, equip_name="뒤 장비", equip_code="C2", equip_order=5, start_date=d1, end_date=d1),
            dict(base, id=2, equip_name="앞 장비", equip_code="C1", equip_order=1, start_date=d2, end_date=d2),
            dict(base, id=3, equip_name="앞 장비", equip_code="C1", equip_order=1, start_date=d1, end_date=d1)]
    rows = _it.prepare(recs)
    assert [(r["equip_code"], r["start_date"]) for r in rows] == [("C1", d1), ("C1", d2), ("C2", d1)]
