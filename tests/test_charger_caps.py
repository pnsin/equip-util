"""2026-12-14: 충방전기의 상위 장비에 넣은 실적도 하루 8시간 규칙(같은 묶음)으로 셈."""
import datetime as dt

import pandas as pd

from core import calc, db


def test_parent_of_charger_is_capped(monkeypatch):
    eq = pd.DataFrame([
        dict(id=45, name="배터리 완제품 활성화/평가 시스템", parent_id=None, root_id=45, leaf=False),
        dict(id=46, name="활성화 장비", parent_id=45, root_id=45, leaf=True),
        dict(id=50, name="분석기", parent_id=None, root_id=50, leaf=True),
    ])
    ch = pd.DataFrame([dict(id=1, equip_id=46)])
    monkeypatch.setattr(db, "load_equipment", lambda: eq)
    monkeypatch.setattr(db, "load_channels", lambda: ch)
    monkeypatch.setattr(db, "get_settings", lambda: {})
    caps = db.charger_caps()
    assert caps[45] == (8.0, 45, 8.0) and caps[46] == (8.0, 45, 8.0) and caps[50] == (8.0, 50, 8.0)

    day = pd.Timestamp(dt.date(2026, 4, 1))  # 수요일
    logs = pd.DataFrame([
        dict(id=1, equip_id=45, start_date=day, end_date=day, include_holidays="N", hours=6, fee=0),
        dict(id=2, equip_id=45, start_date=day, end_date=day, include_holidays="N", hours=8, fee=0),
        dict(id=3, equip_id=46, start_date=day, end_date=day, include_holidays="N", hours=2, fee=0),
    ])
    out = calc.expand_daily(logs, "spread", caps)
    assert abs(out["hours"].sum() - 8.0) < 1e-9


def test_every_main_device_capped_at_8h(monkeypatch):
    """2026-12-17 사용자: 모든 주장비는 세부장비가 같이 돌아도 하루 8시간까지. 묶음 줄(#81)은 대수 × 8시간."""
    eq = pd.DataFrame([
        dict(id=37, name="셀 조립 인프라", kind="주장비", parent_id=None, root_id=37, leaf=False, unit_n=1),
        dict(id=40, name="노칭기(양극)", kind="세부장비", parent_id=37, root_id=37, leaf=True, unit_n=1),
        dict(id=123, name="노칭기(음극)", kind="세부장비", parent_id=37, root_id=37, leaf=True, unit_n=1),
        dict(id=81, name="방폭챔버 묶음", kind="주장비", parent_id=None, root_id=81, leaf=False, unit_n=2),
        dict(id=82, name="방폭챔버 1호기", kind="주장비", parent_id=81, root_id=81, leaf=True, unit_n=1),
        dict(id=83, name="방폭챔버 2호기", kind="주장비", parent_id=81, root_id=81, leaf=True, unit_n=1),
    ])
    monkeypatch.setattr(db, "load_equipment", lambda: eq)
    monkeypatch.setattr(db, "load_channels", lambda: pd.DataFrame(columns=["id", "equip_id"]))
    monkeypatch.setattr(db, "get_settings", lambda: {})
    caps = db.day_caps()
    assert caps[40] == (8.0, 37, 8.0) and caps[123] == (8.0, 37, 8.0) and caps[37] == (8.0, 37, 8.0)
    assert caps[81] == (16.0, 81, 16.0) and caps[82] == (8.0, 82, 8.0) and caps[83] == (8.0, 83, 8.0)

    day = pd.Timestamp(dt.date(2026, 12, 14))  # 월요일
    logs = pd.DataFrame([
        dict(id=1, equip_id=40, start_date=day, end_date=day, include_holidays="N", hours=8, fee=0),
        dict(id=2, equip_id=123, start_date=day, end_date=day, include_holidays="N", hours=8, fee=0),
        dict(id=3, equip_id=82, start_date=day, end_date=day, include_holidays="N", hours=24, fee=0),
        dict(id=4, equip_id=83, start_date=day, end_date=day, include_holidays="N", hours=6, fee=0),
    ])
    full = calc.expand_daily_raw(logs, "spread", caps)
    out = full.set_index("log_id")["hours"]
    assert out[1] == 4.0 and out[2] == 4.0  # 양극 8 + 음극 8 → 주장비 하루 8 (비율대로 4 + 4)
    assert out[3] == 8.0 and out[4] == 6.0  # 1호기 24시간 기록도 하루 8시간, 2호기는 그대로
    own = full.set_index("log_id")["own_hours"]
    assert own[1] == 8.0 and own[2] == 8.0 and own[3] == 8.0  # 보이는 시간: 장비마다 자기 시간 (하루 8시간까지)

    # 장비별 표: 세부장비 줄은 자기 시간 8h씩, 주장비 줄은 하루 8h (가동률은 주장비만)
    eq2 = eq.assign(in_kpi=[True, False, False, False, True, True], annual_hours=None, acquired_on=pd.NaT,
                    retired_on=pd.NaT, code="", location="", use="", manager="")
    sm = calc.equipment_summary(full, eq2, dt.date(2026, 12, 14), dt.date(2026, 12, 14), 2000).set_index("equip_id")
    assert sm.at[37, "사용시간"] == 8.0 and sm.at[40, "사용시간"] == 8.0 and sm.at[123, "사용시간"] == 8.0
    assert calc.totals(sm.reset_index())["used"] == 8.0 + 8.0 + 6.0  # KPI = 37 + 82 + 83 (세부장비 빠짐)
