"""유지보수 → 기관 '유지보수 현황' 엑셀 양식 (2026-12-10)."""
import io

import pandas as pd
from openpyxl import load_workbook

from core import maint_export


def _eq():
    return pd.DataFrame([
        {"id": 28, "name": "50Ah급 셀 극판 제조 시스템", "code": "2312-C-0436", "nfec": "NFEC-2024-03-295600",
         "parent_id": None, "acquired_on": None},
        {"id": 33, "name": "전극 코터(양극)", "code": "", "nfec": "", "parent_id": 28, "acquired_on": None},
        {"id": 25, "name": "항온항습 유지시설", "code": "", "nfec": "NFEC-2023-08-289220", "parent_id": None,
         "acquired_on": pd.Timestamp("2013-07-04")},
    ])


def _staff():
    return pd.DataFrame([{"name": "구봉준", "dept": "차세대에너지센터", "team": "배터리산업팀"}])


def _df():
    return pd.DataFrame([
        {"id": 1, "year": 2026, "equip_id": 33, "equip_ref": "", "staff": "구봉준", "purpose": "배터리 전극 제조",
         "cost_k": 1782.0, "content": "배기 필터 교체", "doc": "차세대에너지센터-252"},
        {"id": 2, "year": 2026, "equip_id": 25, "equip_ref": "", "staff": "모름", "purpose": "", "cost_k": 522.5,
         "content": "", "doc": ""},
    ])


def test_rows_fill_from_equipment_list():
    a, b = maint_export.rows_for(_df(), _eq(), _staff())
    # 세부장비를 골라도 i-Tube 번호가 있는 소속 장비 이름·번호로
    assert a[:12] == [2026, 1, "50Ah급 셀 극판 제조 시스템", "2312-C-0436", "NFEC-2024-03-295600", "2023년", "2023년",
                      "미해당", "차세대에너지센터", "배터리산업팀", "구봉준", "배터리 전극 제조"]
    assert a[12] == 1782 and a[14:16] == ["배기 필터 교체", "차세대에너지센터-252"]
    # i-Tube 번호 없음 → '-', 도입일 해 사용, 10년 넘으면 노후 '해당', 담당자 표에 없으면 우리 부서·팀
    assert b[3:10] == ["-", "NFEC-2023-08-289220", "2013년", "2013년", "해당", "차세대에너지센터", "배터리산업팀"]
    assert b[12] == 522.5


def test_excel_keeps_template_layout():
    data = maint_export.to_excel(_df(), _eq(), _staff())
    ws = load_workbook(io.BytesIO(data)).active
    assert ws.title == "3. 2026 유지보수 현황"
    assert ws["D2"].value == "장비명" and ws["Q2"].value.startswith("유지보수")
    assert ws["D3"].value == "50Ah급 셀 극판 제조 시스템" and ws["N4"].value == 522.5
    assert ws["N3"].number_format == ws["N4"].number_format and "#,##0" in ws["N3"].number_format
    assert ws.freeze_panes == "J3" and ws.auto_filter.ref == "B2:X4"


def test_reportable_keeps_paid_and_finished_only():
    df = pd.DataFrame([{"cost_k": 1782.0, "done": "완료"}, {"cost_k": 7370.0, "done": ""},
                       {"cost_k": 0.0, "done": "완료"}, {"cost_k": None, "done": "완료"},
                       {"cost_k": 5000.0, "done": "미완료"}, {"cost_k": 300.0, "done": "일부 완료"}])
    assert list(maint_export.reportable(df).index) == [0, 1]
