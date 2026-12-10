"""견적서 발급대장 엑셀 올리기 (2026-12-08): 팀 엑셀 양식·앱 양식 읽기, 견적번호로 맞추기, 저장·되돌리기.
(저장소가 공개라 실제 업체·금액이 아닌 만든 값으로 시험)"""
import io

import openpyxl
import pandas as pd
import pytest

from core import db
from core import quote_import as qi


def _team_xlsx(rows):
    """팀이 쓰던 발급대장 모양: 1·2행 제목, 16·17행 두 줄 제목(합친 칸), 18행부터 표, 진행여부 P · 발행자 AE · 기타 AF."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "견적서발급대장"
    ws["A1"], ws["A2"] = "재 단 법 인 충 북 테 크 노 파 크", "차세대전지팀 견적서 발급대장(2026)"
    ws["P4"], ws["P5"], ws["AE4"], ws["AE5"] = "진행여부", "시험의뢰", "발행자", "홍길동"  # 목록 칸 (표 아님)
    top = {"A": "No.", "B": "구분", "C": "발급일자", "F": "견적번호", "I": "업체명", "J": "기기명", "K": "모델명",
           "L": "의뢰자", "M": "광역/도", "N": "시험비용", "P": "비고"}
    sub = {"C": "연", "D": "월", "E": "일", "F": "년", "G": "월", "H": "No.", "N": "계(VAT별도)", "O": "계(부가세 포함)",
           "P": "진행여부", "Q": "항온항습", "AE": "발행자", "AF": "기타"}
    for c, v in top.items():
        ws[f"{c}16"] = v
    for c, v in sub.items():
        ws[f"{c}17"] = v
    for rng in ("C16:E16", "F16:H16", "N16:O16", "P16:AF16"):
        ws.merge_cells(rng)
    cols = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N", "O", "P", "AE", "AF"]
    for i, r in enumerate(rows, start=18):
        for c, v in zip(cols, r):
            if v is not None:
                ws[f"{c}{i}"] = v
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


ROWS = [
    # No, 구분, 연, 월, 일, 년, 월, No., 업체, 기기, 모델, 의뢰자, 지역, 공급가, 부가세포함, 진행여부, 발행자, 기타
    [1, "RAT", 2026, 1, 8, 26, 1, 1, "가나전지", "파우치셀", "-", "김가나", "충북", 822000, 904200.0000000001, "기진행", "홍길동", None],
    [2, "RAT", 2026, None, None, 26, 0, 2, "다라대학교", "입회시험", "-", "이다라", "충북", 722000, 794200, "재견적", "홍길동", None],
    [3, "RAT", 2026, 9, 17, 26, 9, 3, "마바테크", "결로", None, "박마바", "서울", 490000, 539000, "예상견적", "홍길동", "열충격"],
    [4, "RAT", 2026, 9, 22, 26, 9, 3, "사아연구원", "결로장비", None, "최사아", "대전", 4650000, 5115000, "예상견적", "홍길동", None],
    [5, "RAT", 2026, 10, 1, 26, "10", "5-1", "자차에너지", "충방전기", None, "정자차", "대전", 100, 110, "재견적", "홍길동", None],
    [6, "RAT", 2026, None, None, 26, None, 6, None, None, None, None, None, None, 0, None, None, None],  # 번호만 적어 둔 빈 줄
]


def test_read_team_format():
    rows = qi.read_ledger(_team_xlsx(ROWS))
    assert [r["no"] for r in rows] == ["RAT-2601-001", "", "RAT-2609-003", "RAT-2609-004", "RAT-2610-5-1"]
    a = rows[0]
    assert (a["issued_on"], a["company"], a["model"], a["amount"], a["amount_vat"], a["status"], a["writer"]) == \
        ("2026-01-08", "가나전지", "", "822000", "904200", "기진행", "홍길동")
    assert rows[1]["issued_on"] == "" and rows[1]["seq"] == "2"  # 날짜·월 없는 줄은 번호 없이 No. 로
    assert rows[2]["note"] == "열충격"  # '비고' 묶음 아래 '기타' 칸
    assert rows[3]["seq"] == "4"  # No. 칸을 위 줄과 똑같이 잘못 적으면 맨 앞 No. 로 번호
    assert rows[4]["seq"] == "5-1"


def _existing():
    return pd.DataFrame([
        {"id": "10", "seq": "1", "no": "RAT-2601-001", "issued_on": "2026-01-08", "company": "가나전지", "equip_text": "파우치셀",
         "model": "", "requester": "김가나", "region": "충북", "amount": 822000, "amount_vat": 904200, "status": "예상견적",
         "writer": "홍길동", "note": "앱에서 쓴 비고", "data": ""},
        {"id": "11", "seq": "2", "no": "", "issued_on": "", "company": "다라대학교", "equip_text": "입회시험", "model": "",
         "requester": "이다라", "region": "충북", "amount": 722000, "amount_vat": 794200, "status": "재견적", "writer": "홍길동",
         "note": "", "data": ""},
        # 앱에서 발급한 견적서인데 엑셀의 같은 번호는 다른 업체 (엑셀에서 따로 번호를 씀)
        {"id": "12", "seq": "3", "no": "RAT-2609-003", "issued_on": "2026-09-17", "company": "주식회사 다른업체",
         "equip_text": "믹서", "model": "", "requester": "", "region": "", "amount": 5, "amount_vat": 5.5, "status": "예상견적",
         "writer": "홍길동", "note": "", "data": "{\"lines\": []}"},
        # 앱에서 발급, 업체 표기만 다름 → 진행여부와 빈 칸만 엑셀로
        {"id": "13", "seq": "5-1", "no": "RAT-2610-5-1", "issued_on": "2026-10-01", "company": "(주)자차에너지",
         "equip_text": "앱 기기명", "model": "", "requester": "정자차", "region": "", "amount": 999, "amount_vat": 1099,
         "status": "예상견적", "writer": "홍길동", "note": "", "data": "{\"lines\": []}"},
    ])


def test_plan_matches_by_number():
    p = qi.plan(_existing(), qi.read_ledger(_team_xlsx(ROWS)))
    ups = {rid: diff for rid, diff, _ in p["update"]}
    # 1: 진행여부만 바뀜, 엑셀 비고가 비어 있어도 앱 비고는 그대로
    assert ups["10"] == {"status": "기진행"}
    assert p["same"] == 1  # No.2 (번호 없음, No.+업체로 맞춤)
    assert [a["company"] for a, _ in p["conflict"]] == ["마바테크"]
    assert [r["no"] for r in p["add"]] == ["RAT-2609-004"]
    # 앱에서 발급한 견적서: 금액·기기명은 견적서 내용 그대로, 진행여부와 빈 지역만
    assert ups["13"] == {"status": "재견적", "region": "대전"}


def test_app_download_roundtrip():
    from views.quote import _ledger_xlsx
    df = _existing().drop(index=2).reset_index(drop=True)
    df["issued_on"] = pd.to_datetime(df["issued_on"], errors="coerce")
    rows = qi.read_ledger(_ledger_xlsx(df, 2026))
    p = qi.plan(_existing(), rows)
    assert not p["add"] and not p["update"] and not p["conflict"] and p["same"] == 3


@pytest.fixture
def store(tmp_path, monkeypatch):
    s = db.CsvStore(str(tmp_path))
    monkeypatch.setattr(db, "get_store", lambda: s)
    db.clear_caches()
    s.rewrite("quotes", db._rows("quotes", _existing().to_dict("records")))
    yield s
    db.clear_caches()


def test_import_saves_and_undo(store):
    rows = qi.read_ledger(_team_xlsx(ROWS))
    p = db.import_quotes(rows)
    assert len(p["add"]) == 1 and len(p["update"]) == 2
    df = db.load_quotes()
    assert len(df) == 5
    one = df[df["no"] == "RAT-2601-001"].iloc[0]
    assert one["status"] == "기진행" and one["note"] == "앱에서 쓴 비고"
    assert df[df["id"] == "12"].iloc[0]["company"] == "주식회사 다른업체"  # 번호 겹침 줄은 그대로
    # 화면은 load_quotes(날짜·금액이 바뀐 꼴, 빈 날짜 NaT)로 맞춰 봄 → 저장 뒤엔 바뀔 것 없음
    view = qi.plan(df, rows)
    assert not view["add"] and not view["update"]
    # 다시 올려도 겹쳐 들어가지 않음
    again = db.import_quotes(rows)
    assert not again["add"] and not again["update"] and len(db.load_quotes()) == 5
    assert db.undo_last().startswith("발급대장 엑셀 올리기")  # 바뀐 게 없던 두 번째는 되돌리기에 안 남음
    df = db.load_quotes()
    assert len(df) == 4 and df[df["no"] == "RAT-2601-001"].iloc[0]["status"] == "예상견적"


def test_has_content():
    from core import quotes
    assert not quotes.has_content("")
    assert not quotes.has_content('{"lines": []}')
    assert not quotes.has_content('{"lines": [{"name": "", "qty": 0}]}')
    assert quotes.has_content('{"lines": [{"name": "슬리터", "qty": 3, "price": 101000}]}')


def test_number_added_later_fills_blank_row():
    """처음엔 월을 안 적어 번호 없이 들어간 줄에, 나중에 엑셀에 번호를 적어 다시 올리면 새 줄이 아니라 그 줄을 채움."""
    rows = [[7, "RAT", 2026, None, None, 26, None, 7, "카타전지", "5Ah급", None, "김카타", "대구", 387000, 425700,
             "기진행", "홍길동", None]]
    first = qi.plan(pd.DataFrame(columns=_existing().columns), qi.read_ledger(_team_xlsx(rows)))
    assert [r["no"] for r in first["add"]] == [""]
    have = pd.DataFrame([{**first["add"][0], "id": "20", "data": ""}])
    rows[0][3:5], rows[0][6] = [12, 7], 12
    p = qi.plan(have, qi.read_ledger(_team_xlsx(rows)))
    assert not p["add"] and p["update"][0][1] == {"no": "RAT-2612-007", "issued_on": "2026-12-07"}
