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
    assert caps[45] == (8.0, 45) and caps[46] == (8.0, 45) and 50 not in caps

    day = pd.Timestamp(dt.date(2026, 4, 1))  # 수요일
    logs = pd.DataFrame([
        dict(id=1, equip_id=45, start_date=day, end_date=day, include_holidays="N", hours=6, fee=0),
        dict(id=2, equip_id=45, start_date=day, end_date=day, include_holidays="N", hours=8, fee=0),
        dict(id=3, equip_id=46, start_date=day, end_date=day, include_holidays="N", hours=2, fee=0),
    ])
    out = calc.expand_daily(logs, "spread", caps)
    assert abs(out["hours"].sum() - 8.0) < 1e-9
