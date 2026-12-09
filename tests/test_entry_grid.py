"""장비 사용 등록 › 장비표 (views/entry_grid.py)."""
from views import entry_grid as eg


def test_short_company():
    assert eg.short_company("주식회사 앤비티에스") == "앤비티에스"
    assert eg.short_company("(주)엘지에너지솔루션") == "엘지에너지"
    assert eg.short_company("") == "내부"
    assert eg.company_color("") == eg.INNER
    assert eg.company_color("솔리텍") == eg.company_color("솔리텍")


def test_html_has_click_targets():
    import datetime as dt
    d = [dt.date(2026, 11, 2), dt.date(2026, 11, 3), dt.date(2026, 11, 4)]
    it = {"log": 7, "s": d[0], "e": d[2], "period": True, "h": "8h/일", "co": "솔리텍", "full": "솔리텍",
          "color": "#F59E0B", "ch": "", "days": {x: 8.0 for x in d}, "vis": set(d)}
    data = {"days": d, "off": set(), "m0": d[0],
            "rows": [{"id": 5, "name": "코터", "full": "코터", "parent": "", "sec": "라인", "lanes": [[it]]},
                     {"id": 6, "name": "프레스", "full": "프레스", "parent": "", "sec": "라인", "lanes": [[]]}]}
    h = eg.to_html(data, d[1], {"log": 7})
    # 2026-11-23: 기간 실적도 칸마다 (엑셀처럼) — 날짜 칸 셋에 모두 시간·업체
    assert h.count("data-log='7'") == 3 and "picked" in h and "colspan" not in h.split("<tbody>")[1]
    assert "1주차" in h
    assert h.count("<b>8</b>") == 3 and " jl" in h and " jr" in h
    assert h.count("data-eid='6'") == 3  # 빈 줄은 날짜마다 누를 수 있는 칸


def test_only_clicked_cell_is_marked():
    import datetime as dt
    d = [dt.date(2026, 11, 2), dt.date(2026, 11, 3), dt.date(2026, 11, 4)]
    it = {"log": 7, "s": d[0], "e": d[2], "period": True, "h": "8h/일", "co": "내부", "full": "내부",
          "color": "#94A3B8", "ch": "", "days": {x: 8.0 for x in d}, "vis": set(d)}
    data = {"days": d, "off": set(), "m0": d[0],
            "rows": [{"id": 5, "name": "코터", "full": "코터", "parent": "", "sec": "라인", "lanes": [[it]]}]}
    h = eg.to_html(data, d[0], {"log": 7, "day": d[1]})
    assert h.count(" picked") == 1


# ── 2026-12-09 붙여넣기: 실적이 있는 칸에도 (그 칸만 바꿈), Ctrl+Z 한 번에 되돌림 ──
import datetime as _dt  # noqa: E402

import pytest  # noqa: E402

from core import db  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = db.CsvStore(str(tmp_path))
    monkeypatch.setattr(db, "get_store", lambda: s)
    monkeypatch.setattr(eg.st, "toast", lambda *a, **k: None)
    db.clear_caches()
    s.rewrite("equipment", db._rows("equipment", [{"id": 20, "name": "챔버 A", "in_kpi": True, "use": "시험"},
                                                  {"id": 21, "name": "챔버 B", "in_kpi": True, "use": "시험"}]))
    yield s
    db.clear_caches()


def _add(eid, co, s, e, h, hol="Y"):
    db.insert_logs([{"equip_id": eid, "company": co, "usage_type": "외부", "purpose": "시험", "start_date": s,
                     "end_date": e, "hours": h, "include_holidays": hol, "fee": 0}])
    return int(db.load_logs()["id"].max())


def _cells():
    lg = db.load_logs()
    out = {}
    for _, r in lg.iterrows():
        d = r["start_date"].date()
        while d <= r["end_date"].date():
            out.setdefault((int(r["equip_id"]), d), []).append(r["company"])
            d += _dt.timedelta(days=1)
    return out


def test_paste_onto_filled_cell_replaces_that_day_only(store):
    d7, d8, d9, d10 = (_dt.date(2026, 12, x) for x in (7, 8, 9, 10))
    src = _add(20, "가나", d7, d7, 8)
    per_id = _add(21, "다라", d8, d10, 6)  # 3일 기간 (하루 2h)
    eg._paste([{"log": src, "src": "2026-12-07", "eid": 21, "day": "2026-12-09", "over": per_id}])
    c = _cells()
    assert c[(21, d9)] == ["가나"] and c[(21, d8)] == ["다라"] and c[(21, d10)] == ["다라"]
    lg = db.load_logs()
    assert lg[lg["company"] == "다라"]["hours"].sum() == 4  # 빠진 날 몫(2h)만 줄어듦
    assert lg[(lg["company"] == "가나") & (lg["equip_id"] == 21)]["hours"].sum() == 8
    db.undo_last()  # 한 번에 원래대로
    lg = db.load_logs()
    assert len(lg) == 2 and lg[lg["id"] == per_id].iloc[0]["hours"] == 6


def test_paste_same_company_elsewhere_is_skipped_but_overwrite_same_company_ok(store):
    d7, d8 = _dt.date(2026, 12, 7), _dt.date(2026, 12, 8)
    src = _add(20, "가나", d7, d7, 8)
    tgt = _add(21, "가나", d8, d8, 2)
    eg._paste([{"log": src, "src": "2026-12-07", "eid": 21, "day": "2026-12-08", "over": tgt}])
    lg = db.load_logs()
    assert len(lg) == 2 and lg[lg["equip_id"] == 21].iloc[0]["hours"] == 8
    eg._paste([{"log": src, "src": "2026-12-07", "eid": 21, "day": "2026-12-08"}])  # 빈칸 붙여넣기인데 같은 업체 있음
    assert len(db.load_logs()) == 2
