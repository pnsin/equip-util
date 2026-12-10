"""견적서 발급대장 엑셀 올리기 (2026-12-08).

앱과 오프라인 엑셀 발급대장을 같이 쓰는 동안, 팀원이 엑셀에 적은 견적서를 앱 발급대장에 합칩니다.
- 읽는 양식: 팀이 쓰던 '견적서 발급대장(2026)' (제목 두 줄 위 표, 발급일자 연/월/일 · 견적번호 년/월/No. 로 나뉜 칸)
  와 이 앱의 '발급대장 엑셀' 내려받기 파일 (견적번호 한 칸).
- 견적번호로 맞춤 (번호가 빈 줄은 No.+업체명). 바뀐 칸만 고치고, 없는 번호는 새로 넣음. 지우지 않음.
- 엑셀 칸이 비어 있으면 앱 값을 그대로 둠 (빈칸으로 덮지 않음).
- 앱에서 발급한 견적서(내용 JSON 있음)는 진행여부와 앱에서 빈 칸만 엑셀 값으로 채움 (금액·기기명은 견적서 내용과 맞아야 해서).
- 같은 번호인데 업체가 다르면 (엑셀에서 따로 같은 번호를 쓴 경우) 건드리지 않고 '번호 겹침'으로 알려 줌.
"""
from __future__ import annotations

import datetime as dt
import io
import re

import pandas as pd

FIELDS = {"issued_on": "발급일자", "company": "업체명", "equip_text": "기기명", "model": "모델명", "requester": "의뢰자",
          "region": "광역/도", "amount": "계(VAT별도)", "amount_vat": "계(부가세 포함)", "status": "진행여부",
          "writer": "발행자", "note": "비고"}
LABELS = {"no": "견적번호", **FIELDS}  # 미리보기에서 바뀌는 칸 이름
MONEY = ("amount", "amount_vat")
APP_MADE_OK = ("status",)  # 앱에서 발급한 견적서도 엑셀 값으로 바꾸는 칸 (나머지는 앱에서 빈 칸만 채움)


def _s(v) -> str:
    if v is None or v is pd.NaT or (isinstance(v, float) and pd.isna(v)):
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    if isinstance(v, (dt.datetime, pd.Timestamp)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, dt.date):
        return v.isoformat()
    s = str(v).strip()
    return "" if s in ("-", "nan", "NaT", "None") else s


def _int(v):
    s = _s(v)
    try:
        return int(float(s.replace(",", "")))
    except ValueError:
        return None


def _money(v) -> str:
    """금액 → '904200' (엑셀 수식의 904200.0000000001 도 반올림). 0·빈칸은 빈칸."""
    s = _s(v).replace(",", "")
    try:
        n = round(float(s))
    except ValueError:
        return ""
    return str(n) if n else ""


def _date(v) -> str:
    s = _s(v)
    if not s:
        return ""
    d = pd.to_datetime(s, errors="coerce")
    return "" if pd.isna(d) else d.strftime("%Y-%m-%d")


def norm_company(v) -> str:
    """'주식회사 앤비티에스' = '앤비티에스' = '(주)앤비티에스' (업체가 같은지 볼 때만 씀)."""
    s = re.sub(r"\s+", "", _s(v))
    for w in ("주식회사", "(주)", "㈜", "(유)", "유한회사"):
        s = s.replace(w, "")
    return s.lower()


def _norm(field: str, v) -> str:
    if field in MONEY:
        return _money(v)
    if field == "issued_on":
        return _date(v)
    return _s(v)


# ── 엑셀 읽기 ──────────────────────────────────────────────────

def _header(ws):
    """'업체명'과 '견적번호'가 있는 제목 줄 → (제목 줄 번호, 칸별 (위 제목, 아래 제목), 아래 제목 줄이 있는지)."""
    for row in ws.iter_rows(min_row=1, max_row=min(ws.max_row, 40)):
        vals = [_s(c.value) for c in row]
        if "업체명" in vals and "견적번호" in vals:
            r = row[0].row
            top = vals[:]
            for rng in ws.merged_cells.ranges:  # 합친 제목 칸(발급일자 C:E 등)은 오른쪽 칸에도 같은 제목
                if rng.min_row <= r <= rng.max_row:
                    head = _s(ws.cell(rng.min_row, rng.min_col).value)
                    for c in range(rng.min_col, rng.max_col + 1):
                        if c - 1 < len(top):
                            top[c - 1] = head
            sub = [_s(ws.cell(r + 1, c + 1).value) for c in range(len(top))]
            has_sub = any(x in sub for x in ("연", "년", "월", "계(VAT별도)", "진행여부"))
            return r, [(t, s if has_sub else "") for t, s in zip(top, sub)], has_sub
    return None


def _no(prefix, yy, mm, num) -> str:
    """'RAT', 26, 11, 148 → 'RAT-2611-148'. 월이 없거나 0이면 번호 없음 (엑셀 No.20 처럼)."""
    y, m = _int(yy), _int(mm)
    n = _s(num)
    if not (y and m and n):
        return ""
    if re.fullmatch(r"\d+", n):
        n = f"{int(n):03d}"
    return f"{_s(prefix) or 'RAT'}-{y % 100:02d}{m:02d}-{n}"


def read_ledger(data: bytes) -> list[dict]:
    """올린 발급대장 엑셀 → 줄 목록 (no, seq, issued_on, company, … 앱 '견적서' 칸 이름). 업체명이 빈 줄은 건너뜀."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    found = None
    for ws in wb.worksheets:
        h = _header(ws)
        if h:
            found = (ws, *h)
            break
    if not found:
        raise ValueError("'업체명'·'견적번호' 제목이 있는 표를 찾지 못했어요. 발급대장 엑셀을 올려 주세요.")
    ws, hr, heads, has_sub = found
    # 엑셀이 아닌 프로그램으로 저장해 수식 칸의 값이 비어 있으면 (번호·날짜가 수식) 번호를 못 읽어 겹쳐 들어감 → 멈춤
    fws = openpyxl.load_workbook(io.BytesIO(data))[ws.title]
    for frow, vrow in zip(fws.iter_rows(min_row=hr + 1, max_row=ws.max_row), ws.iter_rows(min_row=hr + 1, max_row=ws.max_row)):
        if any(isinstance(f.value, str) and f.value.startswith("=") and v.value is None for f, v in zip(frow, vrow)) \
                and any(_s(v.value) for v in vrow[:16]):
            raise ValueError("엑셀 수식 칸의 값이 비어 있어요. 엑셀에서 파일을 한 번 열고 저장한 뒤 다시 올려 주세요.")

    def col(top, sub=""):
        for i, (t, s) in enumerate(heads):
            if t == top and s == sub:
                return i
        return None

    def named(name):  # 위 제목이든 아래 제목이든 이 이름인 칸 (팀 양식은 진행여부·발행자·기타가 아래 제목)
        for i, (t, s) in enumerate(heads):
            if (s or t) == name:
                return i
        return None

    split_date = col("발급일자", "연") is not None
    split_no = col("견적번호", "년") is not None
    idx = {
        "row_no": col("No."), "prefix": col("구분"),
        "d_y": col("발급일자", "연"), "d_m": col("발급일자", "월"), "d_d": col("발급일자", "일"),
        "n_y": col("견적번호", "년"), "n_m": col("견적번호", "월"), "n_n": col("견적번호", "No."),
        "date": col("발급일자"), "no": col("견적번호"),
        "company": named("업체명"), "equip_text": named("기기명"), "model": named("모델명"), "requester": named("의뢰자"),
        "region": named("광역/도"), "amount": named("계(VAT별도)"), "amount_vat": named("계(부가세 포함)"),
        "status": named("진행여부"), "writer": named("발행자"),
        # 팀 양식은 '비고' 묶음 아래 '기타' 칸이 비고, 앱 양식은 '비고'
        "note": named("기타") if named("기타") is not None else named("비고"),
    }
    out, seen = [], set()
    for row in ws.iter_rows(min_row=hr + (2 if has_sub else 1), values_only=True):
        def g(k):
            i = idx.get(k)
            return row[i] if i is not None and i < len(row) else None
        rec = {f: _norm(f, g(f)) for f in FIELDS if f != "issued_on"}
        if not rec["company"]:
            continue  # 번호만 미리 적어 둔 빈 줄
        if split_date:
            y, m, d = _int(g("d_y")), _int(g("d_m")), _int(g("d_d"))
            try:
                rec["issued_on"] = dt.date(y, m, d).isoformat() if y and m and d else ""
            except ValueError:
                rec["issued_on"] = ""
        else:
            rec["issued_on"] = _date(g("date"))
        if split_no:
            no = _no(g("prefix"), g("n_y"), g("n_m"), g("n_n"))
            # 엑셀에서 No. 를 위 줄과 똑같이 잘못 적은 경우(No.117 칸에 116): 맨 앞 No. 로 번호를 만듦
            if no and no in seen and _s(g("row_no")) and _s(g("row_no")) != _s(g("n_n")):
                no = _no(g("prefix"), g("n_y"), g("n_m"), g("row_no"))
        else:
            no = _s(g("no"))
        seen.add(no)
        rec["no"] = no
        rec["seq"] = seq_of(no) if no else _s(g("row_no")) or _s(g("n_n"))
        out.append(rec)
    return out


def seq_of(no: str) -> str:
    parts = _s(no).split("-", 2)
    s = parts[2] if len(parts) == 3 else _s(no)
    m = re.match(r"0*(\d.*)", s)
    return m.group(1) if m else s


# ── 맞춰 보기 ──────────────────────────────────────────────────

def plan(existing: pd.DataFrame, rows: list[dict]) -> dict:
    """올린 줄을 지금 발급대장과 맞춰 봄 → {"add": [rec], "update": [(id, 바뀔 칸 dict, 원래 줄)], "same": n,
    "conflict": [(엑셀 줄, 앱 줄)], "dup": [번호]}."""
    ex = existing.to_dict("records")
    by_no, by_seq = {}, {}
    for r in ex:
        no = _s(r.get("no"))
        if no:
            by_no.setdefault(no, r)
        else:
            by_seq.setdefault((_s(r.get("seq")), norm_company(r.get("company"))), r)
    add, update, conflict, dup = [], [], [], []
    same, used = 0, set()
    for rec in rows:
        no = rec["no"]
        cur = by_no.get(no) if no else by_seq.get((rec["seq"], norm_company(rec["company"])))
        fill_no = False
        if cur is None and no:
            # 2026-12-10: 앞서 번호·날짜 없이 올라간 줄(엑셀에 월을 안 적은 줄)에 나중에 번호가 생기면 새 줄이 아니라 그 줄을 채움
            cur = by_seq.pop((rec["seq"], norm_company(rec["company"])), None)
            fill_no = cur is not None
        key = no or ("seq", rec["seq"], norm_company(rec["company"]))
        if key in used:
            dup.append(no or f"No.{rec['seq']} {rec['company']}")
            continue
        used.add(key)
        if cur is None:
            add.append(rec)
            continue
        if norm_company(cur.get("company")) != norm_company(rec["company"]):
            conflict.append((rec, cur))
            continue
        app_made = bool(_s(cur.get("data")))
        diff = {"no": no} if fill_no else {}
        for f in FIELDS:
            new, old = rec[f], _norm(f, cur.get(f))
            if not new or new == old:
                continue  # 엑셀 칸이 비면 앱 값을 그대로 둠
            if f == "company":
                continue  # '(주)' 같은 표기 차이만 있는 업체명은 앱 이름 그대로
            if app_made and old and f not in APP_MADE_OK:
                continue
            diff[f] = new
        if diff:
            update.append((str(cur["id"]), diff, cur))
        else:
            same += 1
    return {"add": add, "update": update, "same": same, "conflict": conflict, "dup": dup}


def show(f: str, v) -> str:
    """미리보기용 값 (금액은 쉼표)."""
    s = _norm(f, v)
    if f in MONEY and s:
        return f"{int(s):,}"
    return s or "(빈칸)"
