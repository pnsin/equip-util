"""견적서: 금액 계산, 직접 입력 금액 유지, 단가표 합치기, 원래 양식 칸 채우기."""
import datetime as dt
import io

import openpyxl
import pandas as pd

from core import quote_doc as Q
from core import quotes


def _mfg(**kw):
    q = {"form": "제조", "no": "RAT-2611-143", "date": "2026-11-03", "company": "주식회사 아모그린텍",
         "contact": "유 정우 대리님", "phone": "010-2551-3570", "title": "전극 장비 사용", "writer": "박노신",
         "writer_title": "선임연구원", "email": "pnsin@cbtp.or.kr",
         "lines": [{"name": "슬리터", "spec": "400m", "note": "양극 집전체", "qty": 3, "unit": "hr", "price": 101000}],
         "extras": []}
    q.update(kw)
    return q


def test_totals_match_sample_quote():
    # RAT-2610-143: 3hr × 101,000 = 303,000 → 부가세 포함 333,300
    t = Q.totals(_mfg())
    assert t["eq"] == 303000 and t["final"] == 303000 and t["vat"] == 333300


def test_test_form_totals_match_sample():
    # RAT-2601-005: 1 × 500h × 15,000 × 1.0 = 7,500,000, 할인 20%, 기술료 122,000
    q = {"form": "시험", "lines": [{"spec": "리드탭", "name": "온도사이클시험", "count": 1, "qty": 500,
                                   "price": 15000, "difficulty": 1}],
         "disc1": 20, "extras": [{"name": "시험데이터", "qty": 1, "price": 100000},
                                 {"name": "엔지니어지원비", "qty": 1, "price": 22000}]}
    t = Q.totals(q)
    assert (t["eq"], t["d1"], t["after"], t["extras"], t["final"], t["vat"]) == \
        (7500000, 1500000, 6000000, 122000, 6122000, 6734200)


def test_manual_amount_and_rounddown():
    q = _mfg(lines=[{"name": "드라이룸", "qty": 1, "unit": "day", "amount": 500500}], disc1=10)
    t = Q.totals(q)
    assert t["eq"] == 500500 and t["d1"] == 50050 and t["final"] == 450000


def test_fill_writes_values_into_original_cells():
    wb = openpyxl.load_workbook(io.BytesIO(Q.fill_xlsx(_mfg())))
    ws = wb.active
    assert ws["C9"].value == "NO.  : RAT-2611-143"
    assert ws["H9"].value.endswith("2026.11.03.")
    assert ws["C19"].value == "슬리터" and ws["I19"].value == 303000 and ws["J49"].value == 333300
    assert not any(isinstance(c.value, str) and c.value.startswith("=") for row in ws.iter_rows() for c in row)


def test_fill_test_form_customer_page_only():
    q = {"form": "시험", "no": "RAT-2601-005", "date": dt.date(2026, 1, 14), "company": "네패스야하드",
         "lines": [{"spec": "리드탭", "name": "온도사이클시험", "count": 1, "qty": 500, "price": 15000,
                    "difficulty": 1}], "extras": []}
    ws = openpyxl.load_workbook(io.BytesIO(Q.fill_xlsx(q, "customer"))).active
    assert "$A$55" in ws.print_area and ws["C63"].value == "NO.  : RAT-2601-005"
    assert ws["G74"].value == 7500000 and ws["I9"].value.endswith("2026. 1. 14.")


def test_line_edits_fill_price_and_keep_manual():
    opts = {"슬리터 · 오창": {"equip_id": 74, "name": "슬리터", "spec": "50Ah", "unit": "hr",
                            "price_req": 101000, "price_self": 45000}}
    prev = [quotes.new_line("제조")]
    e = dict(prev[0], pick="슬리터 · 오창", qty=3)
    out = quotes.apply_line_edits("제조", prev, [e], opts)[0]
    assert out["name"] == "슬리터" and out["price"] == 101000 and out["amount"] == 303000 and not out["manual"]
    # 직접 사용으로 바꾸면 직접 단가
    out2 = quotes.apply_line_edits("제조", [out], [dict(out, mode="직접")], opts)[0]
    assert out2["price"] == 45000 and out2["amount"] == 135000
    # 금액을 직접 고치면 그대로, 사용량을 바꿔도 그대로
    out3 = quotes.apply_line_edits("제조", [out2], [dict(out2, amount=100000)], opts)[0]
    assert out3["manual"] and out3["amount"] == 100000
    out4 = quotes.apply_line_edits("제조", [out3], [dict(out3, qty=10)], opts)[0]
    assert out4["amount"] == 100000
    # '직접'을 끄면 다시 계산
    out5 = quotes.apply_line_edits("제조", [out4], [dict(out4, manual=False)], opts)[0]
    assert not out5["manual"] and out5["amount"] == 450000


def test_pasted_row_with_amount_is_manual():
    out = quotes.apply_line_edits("제조", [], [{"name": "클린룸", "qty": 1, "price": None, "amount": 300000}], {})[0]
    assert out["manual"] and out["amount"] == 300000 and out["key"]


def test_rate_table_skips_side_variants_and_shows_missing():
    eq = pd.DataFrame([
        {"id": 49, "name": "슬리터", "parent_id": pd.NA, "short": "슬리터", "group": "5Ah 생산", "retired_on": pd.NaT},
        {"id": 50, "name": "슬리터(양극)", "parent_id": 49, "short": "슬리터(양극)", "group": "5Ah 생산",
         "retired_on": pd.NaT},
        {"id": 52, "name": "바인더믹서", "parent_id": pd.NA, "short": "바인더믹서", "group": "5Ah 생산",
         "retired_on": pd.NaT}])
    rates = pd.DataFrame([{"id": 1, "equip_id": 49, "name": "", "spec": "", "unit": "hr", "price_req": 84000,
                           "price_self": 42000, "note": "", "order": 1},
                          {"id": 2, "equip_id": None, "name": "클린룸 (5Ah)", "spec": "", "unit": "hr",
                           "price_req": 117000, "price_self": None, "note": "", "order": 2}])
    dev, ex = quotes.rate_table(eq, rates)
    assert list(dev["equip_id"]) == [49, 52]
    assert not quotes.is_missing(dev.iloc[0].to_dict()) and quotes.is_missing(dev.iloc[1].to_dict())
    assert list(ex["name"]) == ["클린룸 (5Ah)"]
    opts = quotes.pick_options(dev, ex)
    assert quotes.option_price(opts["클린룸 (5Ah)"], "직접") == 117000


def test_numbering():
    assert Q.make_no(dt.date(2026, 11, 4), 145) == "RAT-2611-145"
    assert Q.next_seq(["144", "126-1", "9"]) == 145
    assert quotes.seq_of("RAT-2610-126-1") == "126-1" and quotes.seq_of("RAT-2611-045") == "45"
    assert quotes.requester_of("유 정우 대리님") == "유정우"


def test_quote_save_and_undo(tmp_path, monkeypatch):
    from core import db
    store = db.CsvStore(str(tmp_path))
    monkeypatch.setattr(db, "get_store", lambda: store)
    rid = db.save_quote({"no": "RAT-2611-145", "seq": "145", "issued_on": "2026-11-04", "company": "A"})
    assert list(db.load_quotes()["no"]) == ["RAT-2611-145"]
    db.save_quote({"id": rid, "no": "RAT-2611-145", "seq": "145", "issued_on": "2026-11-04", "company": "B"})
    assert list(db.load_quotes()["company"]) == ["B"]
    db.undo_last()
    assert list(db.load_quotes()["company"]) == ["A"]


def test_quote_name_drops_chamber_part():
    from core import quotes
    assert quotes.quote_name("활성화 충방전기(10A, 120ch)+챔버 3대(문백#1~#3)") == "활성화 충방전기(10A, 120ch)"
    assert quotes.quote_name("배터리 완제품 활성화 장비(50A, 192ch)+챔버6") == "배터리 완제품 활성화 장비(50A, 192ch)"
    assert quotes.quote_name("방폭챔버") == "방폭챔버"


def test_direct_line_without_device():
    """'직접 입력' 줄: 장비 없이 품목·1식·단가를 쓰고, 장비에서 바꾸면 장비 값은 비움 (2026-12-01)."""
    opts = {"믹서": {"equip_id": 1, "name": "5L 믹서", "spec": "5L", "unit": "hr", "price_req": 50000, "price_self": None}}
    ln = quotes.new_line("제조")
    out = quotes.apply_line_edits("제조", [ln], [dict(ln, pick=quotes.DIRECT)], opts)[0]
    assert out["unit"] == "식" and out["qty"] == 1 and out["amount"] is None
    typed = dict(out, name="배터리연구지원센터 10월 장비사용료", price=3500000)
    out2 = quotes.apply_line_edits("제조", [out], [typed], opts)[0]
    assert out2["amount"] == 3500000 and out2["name"].startswith("배터리연구지원센터")
    dev = quotes.apply_line_edits("제조", [ln], [dict(ln, pick="믹서", qty=3)], opts)[0]
    assert dev["price"] == 50000 and dev["amount"] == 150000
    sw = quotes.apply_line_edits("제조", [dev], [dict(dev, pick=quotes.DIRECT)], opts)[0]
    assert sw["name"] is None and sw["price"] is None and sw["unit"] == "식" and sw["qty"] == 3
    t = quotes.apply_line_edits("시험", [quotes.new_line("시험")], [dict(quotes.new_line("시험"), pick=quotes.DIRECT)], {})[0]
    assert t["qty"] == 1 and t["count"] == 1


def test_quote_picker_hides_unpriced_kids_of_priced_parent():
    """SMT처럼 묶음 주장비에 단가가 있으면 단가 없는 세부장비는 고르기에서 빼고, 단가 없는 묶음 주장비는 '장비 #'로 안 보임."""
    par = {1: None, 2: 1, 100: None, 101: 100, 102: 100}
    eq = pd.DataFrame([{"id": i, "name": f"n{i}", "parent_id": p, "retired_on": None, "group": "", "short": ""}
                       for i, p in par.items()])
    rates = pd.DataFrame([{"id": k, "equip_id": k, "name": "", "spec": "", "unit": "hr",
                           "price_req": 1000 if k in (2, 100) else None, "price_self": None, "note": "", "retired": ""}
                          for k in par])
    dev, ex = quotes.rate_table(eq, rates)
    assert ex.empty
    assert set(quotes.pick_options(dev, ex)) == {"n2", "n100"}


def test_recent_contacts_keeps_latest_four_per_company():
    import json
    def q(day, comp, contact, phone="", data=True):
        return {"company": comp, "issued_on": day, "updated_at": "", "requester": quotes.requester_of(contact),
                "data": json.dumps({"contact": contact, "phone": phone}) if data else ""}
    df = pd.DataFrame([q("2026-01-01", "A", "김일 대리님", "010-1"), q("2026-02-01", "A", "이이 과장님", "010-2"),
                       q("2026-03-01", "A", "박삼 팀장님", "010-3"), q("2026-04-01", "A", "최사 님", "010-4"),
                       q("2026-05-01", "A", "정오 책임님", "010-5"), q("2026-05-02", "A", "이이 과장님", ""),
                       q("2026-06-01", "B", "남남 대리님", "010-9"), q("2026-01-05", "A", "구육", data=False)])
    got = quotes.recent_contacts("A", df, {"contact": "한칠", "phone": "010-7"})
    assert [g["contact"] for g in got] == ["이이 과장님", "정오 책임님", "최사 님", "박삼 팀장님"]
    assert got[0]["phone"] == "010-2"  # 최근 견적에 전화번호가 비면 예전 번호를 씀
    assert quotes.recent_contacts("C", df, {"contact": "한칠", "phone": "010-7"}) == [{"contact": "한칠님", "phone": "010-7"}]


def test_split_and_join_contact():
    assert quotes.split_contact("이대용 팀장님") == ("이대용", "팀장")
    assert quotes.split_contact("김철수 책임연구원님") == ("김철수", "책임연구원")
    assert quotes.split_contact("홍길동님") == ("홍길동", "")
    assert quotes.join_contact("이대용", "팀장") == "이대용 팀장님" and quotes.join_contact("이재원", "") == "이재원님"
    assert quotes.join_contact("", "대리") == ""


def test_last_region_from_ledger():
    df = pd.DataFrame([{"company": "A", "issued_on": "2026-01-01", "region": "충북"},
                       {"company": "A", "issued_on": "2026-03-01", "region": "경기"},
                       {"company": "A", "issued_on": "2026-04-01", "region": ""},
                       {"company": "B", "issued_on": "2026-05-01", "region": "서울"}])
    assert quotes.last_region("A", df) == "경기" and quotes.last_region("C", df) == ""
