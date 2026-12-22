"""CS활동: 업체를 대상으로 한 문의·상담, 방문, 기술지원, 요청·불만, 교육·견학 기록 ('CS활동' 시트 탭).

실적과 같이 행 단위로 저장해(동시에 여러 사람이 써도 서로 덮어쓰지 않음) 되돌리기·휴지통·수정 기록을 남깁니다.
"""
import datetime as dt

import pandas as pd
import streamlit as st

from core import db

T = "cs"
KINDS = ["문의·상담", "방문", "기술지원", "요청·불만", "교육·견학"]
STATUSES = ["접수", "진행 중", "완료"]
# 유형 색 (글자색, 바탕색) — 달력 사용목적 색과 어울리는 파스텔
KIND_COLOR = {
    "문의·상담": ("#2E9BD6", "#E6F3FB"), "방문": ("#4A6B5D", "#EBF2EE"), "기술지원": ("#8E6CC0", "#F1ECF8"),
    "요청·불만": ("#D45087", "#FBEAF1"), "교육·견학": ("#E39A2D", "#FDF2E2"),
}
STATUS_COLOR = {"접수": ("#92400E", "#FBF3E2"), "진행 중": ("#C26344", "#FDF2EE"), "완료": ("#4A6B5D", "#EBF2EE")}
FIELDS = ("date", "kind", "title", "company", "contact", "staff", "equip_ids", "content", "action", "status",
          "follow_up", "category", "end_date", "people", "phone", "email", "center")
# 2026-12-10 사용자: 'CS'와 '교육/투어' 두 가지로 나눔 (빈 값 = CS, 잠깐 쓴 이름 '문의'도 CS)
CATS = ["CS", "교육/투어"]
DATES = ("date", "follow_up", "end_date")


def _ids(v) -> list[int]:
    out = []
    for x in str(v or "").replace(";", ",").split(","):
        n = db.to_num(x.strip())
        if n is not None:
            out.append(int(n))
    return out


@db.snap_cached  # 데이터가 바뀔 때만 다시 만듦
def load() -> pd.DataFrame:
    df = db._tab(T)
    df = df[df["id"].astype(str).str.strip() != ""].copy()
    for c in db.cols(T):
        if c not in DATES:
            df[c] = df[c].map(db.to_str)
    for c in DATES:
        df[c] = pd.to_datetime(df[c].map(db.to_date), errors="coerce")
    df["end_date"] = df["end_date"].where(df["end_date"] > df["date"])  # 하루짜리는 비움
    df["category"] = df["category"].replace({"문의": "CS"}).where(lambda c: c.isin(CATS), CATS[0])
    df["people_n"] = df["people"].map(lambda v: int(db.to_num(v, 0) or 0))
    df["equip_list"] = df["equip_ids"].map(_ids)
    names = dict(zip(db.load_equipment(full=True)["id"].astype(int), db.load_equipment(full=True)["name"]))
    df["equip_ref"] = [", ".join(names[i] for i in ids if i in names) or ref
                       for ids, ref in zip(df["equip_list"], df["equip_ref"])]  # 장비 이름을 바꿔도 바로 반영
    df["status"] = df["status"].where(df["status"].isin(STATUSES), "접수")
    return df.sort_values(["date", "created_at"], ascending=False, na_position="last").reset_index(drop=True)


def summary(r: dict) -> str:
    return db._master_summary(T, r)


def _clean(rec: dict) -> dict:
    out = {}
    for k in FIELDS:
        if k not in rec:
            continue
        v = rec[k]
        if k in DATES:
            out[k] = db.to_date(v)
        elif k == "people":
            n = db.to_num(v)
            out[k] = str(int(n)) if n else ""
        elif k == "equip_ids":
            ids = v if isinstance(v, (list, tuple)) else _ids(v)
            out[k] = ",".join(str(int(i)) for i in ids)
        else:
            out[k] = db.to_str(v)
    if "kind" in out and out["kind"] not in KINDS:
        out["kind"] = out["kind"] or KINDS[0]
    if "category" in out and out["category"] not in CATS:
        out["category"] = CATS[0]
    if out.get("end_date") and out.get("date") and out["end_date"] <= out["date"]:
        out["end_date"] = None  # 하루짜리
    if "status" in out and out["status"] not in STATUSES:
        out["status"] = "접수"
    if "equip_ids" in out:
        names = db._equip_names()
        out["equip_ref"] = ", ".join(names.get(i, "") for i in _ids(out["equip_ids"]) if names.get(i))
    return out


def check(rec: dict) -> list[str]:
    errs = []
    if not db.to_date(rec.get("date")):
        errs.append("활동일을 넣어 주세요.")
    elif db.to_date(rec.get("end_date")) and db.to_date(rec.get("end_date")) < db.to_date(rec.get("date")):
        errs.append("끝나는 날이 시작일보다 앞이에요.")
    if not (db.to_str(rec.get("title")) or db.to_str(rec.get("content"))):
        errs.append("제목이나 내용 중 하나는 적어 주세요.")
    return errs


def insert(records: list[dict]) -> list[str]:
    if not records:
        return []
    now = db._now()
    rows = []
    for rid, r in zip(db._new_ids(len(records)), records):
        row = _clean(r)
        row.update(id=rid, created_by=db.who(), created_at=now, updated_at=now, updated_by=db.who())
        rows.append(row)
    db.get_store().append(T, db._rows(T, rows))
    ids = [str(r["id"]) for r in rows]
    db._step(("delete", T, ids), f"CS·교육 활동 {len(rows)}건 추가")
    db.log("추가", "CS·교육 활동", f"{len(rows)}건: " + " / ".join(summary(r) for r in rows[:3]))
    load.clear()
    return ids


@db.serial
def update(changes: dict[str, dict]) -> int:
    if not changes:
        return 0
    store = db.get_store()
    df, where = db._read_some(T, list(changes))  # 2026-12-22: 고칠 줄만 읽음
    keys = df["id"].astype(str).str.strip()
    now = db._now()
    out, before = {}, {}
    for rid, vals in changes.items():
        hit = df[keys == str(rid)]
        if hit.empty:
            continue
        cur = hit.iloc[0].to_dict()
        before[str(rid)] = [str(cur.get(c, "")) for c in db.cols(T)]
        cur.update(_clean(vals))
        cur.update(updated_at=now, updated_by=db.who())
        out[str(rid)] = db._rows(T, [cur])[0]
    merged = db._guard(T, df, out)
    out = {k: merged[k] for k in out if k in merged}
    n = store.update_rows(T, out, where=where)
    if n:
        db._step(("put", T, before), f"CS·교육 활동 {n}건 수정")
        db.log("수정", "CS·교육 활동", f"{n}건: " + " / ".join(
            summary(dict(zip(db.cols(T), out[k]))) for k in list(out)[:3]))
    load.clear()
    return n


def delete(ids: list[str]) -> int:
    keys = {str(i) for i in ids}
    if not keys:
        return 0
    gone, trash_ids, n = db.trash_and_delete(T, keys)
    if n:
        db._step(("readd", T, gone.values.tolist(), trash_ids), f"CS·교육 활동 {n}건 삭제")
        db.log("삭제", "CS·교육 활동", f"{n}건: " + " / ".join(summary(r) for r in gone.to_dict("records")[:3]))
    load.clear()
    return n


def stats(df: pd.DataFrame, today: dt.date | None = None, year: int | None = None) -> dict:
    today = today or dt.date.today()
    if year:  # 고른 해의 숫자 (2026-12-10 연도 고르기)
        today = dt.date(year, 12, 31) if year != today.year else today
    month = df[(df["date"].dt.year == today.year) & (df["date"].dt.month == today.month)]
    wk_s = pd.Timestamp(today - dt.timedelta(days=today.weekday()))
    wk_e = wk_s + pd.Timedelta(days=6)
    open_ = df[df["status"] != "완료"]
    yr = df[df["date"].dt.year == today.year]
    edu = yr[yr["category"] == "교육/투어"]
    return {
        "ask": int((yr["category"] == "CS").sum()),
        "edu": len(edu),
        "people": int(edu["people_n"].sum()),
        "orgs": int(edu.loc[edu["company"] != "", "company"].nunique()),
        "month": len(month),
        "year": int((df["date"].dt.year == today.year).sum()),
        "open": len(open_),
        "follow": int(((open_["follow_up"] >= wk_s) & (open_["follow_up"] <= wk_e)).sum()),
        "overdue": int((open_["follow_up"] < pd.Timestamp(today)).sum()),
        "companies": int(month.loc[month["company"] != "", "company"].nunique()),
    }


# ── 엑셀 내려받기 (2026-12-10 사용자: 양식을 예쁘게) ────────────────────────
# 팀 엑셀처럼 CS / 교육·투어를 시트로 나누고, 제목·요약·합계 줄을 넣은 보고서 모양. 앱의 따뜻한 색(테라코타·세이지).
X_FONT, X_ACC, X_SAGE, X_INK, X_MUTED = "맑은 고딕", "D97757", "4A6B5D", "2B2A27", "8A857C"
X_HEAD_BG, X_ZEBRA, X_LINE, X_TOTAL_BG = "FBEDE7", "FCFBF8", "E4DED4", "EEF3F0"


def _period(s, e) -> str:
    if pd.isna(s):
        return ""
    if pd.isna(e):
        return f"{s:%Y-%m-%d}"
    return f"{s:%Y-%m-%d} ~ " + (f"{e:%m-%d}" if e.year == s.year else f"{e:%Y-%m-%d}")


def _sheet(wb, name: str, title: str, note: str, heads: list[str], rows: list[list], widths: dict[str, tuple],
           total: list | None = None) -> None:
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    from core.sheet_io import _text_width
    ws = wb.create_sheet(name)
    ws.sheet_view.showGridLines = False
    n = len(heads)
    last = get_column_letter(n)
    thin = Side(style="thin", color=X_LINE)
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    mid = Alignment(horizontal="center", vertical="center", wrap_text=True)
    # 1행 제목 · 2행 요약
    ws.merge_cells(f"A1:{last}1")
    ws["A1"] = title
    ws["A1"].font = Font(name=X_FONT, size=16, bold=True, color=X_INK)
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 34
    ws.merge_cells(f"A2:{last}2")
    ws["A2"] = note
    ws["A2"].font = Font(name=X_FONT, size=10, color=X_MUTED)
    ws["A2"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 20
    for c in range(1, n + 1):  # 제목 아래 굵은 선
        ws.cell(2, c).border = Border(bottom=Side(style="medium", color=X_ACC))
    hr = 4
    for c, h in enumerate(heads, 1):
        cell = ws.cell(hr, c, h)
        cell.font = Font(name=X_FONT, size=10.5, bold=True, color="8F4A33")
        cell.fill = PatternFill("solid", fgColor=X_HEAD_BG)
        cell.alignment, cell.border = mid, box
    ws.row_dimensions[hr].height = 26
    for i, row in enumerate(rows):
        r = hr + 1 + i
        for c, v in enumerate(row, 1):
            cell = ws.cell(r, c, v if v not in ("", None) else None)
            cell.font = Font(name=X_FONT, size=10, color=X_INK)
            cell.alignment, cell.border = mid, box
            if i % 2:
                cell.fill = PatternFill("solid", fgColor=X_ZEBRA)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                cell.number_format = "#,##0"
            elif isinstance(v, dt.date):
                cell.number_format = "yyyy-mm-dd"
        ws.row_dimensions[r].height = 22
    end = hr + len(rows)
    if total:
        end += 1
        for c, v in enumerate(total, 1):
            cell = ws.cell(end, c, v if v not in ("", None) else None)
            cell.font = Font(name=X_FONT, size=10.5, bold=True, color=X_SAGE)
            cell.fill = PatternFill("solid", fgColor=X_TOTAL_BG)
            cell.alignment, cell.border = mid, box
            if isinstance(v, (int, float)):
                cell.number_format = "#,##0"
        ws.row_dimensions[end].height = 24
    # 열 너비: 내용에 맞추되 (최소, 최대) 안에서 — 긴 글은 줄바꿈
    for c, h in enumerate(heads, 1):
        lo, hi = widths.get(h, (8, 30))
        vals = [h] + [row[c - 1] for row in rows]
        want = max(_text_width(f"{v:%Y-%m-%d}" if isinstance(v, dt.date) else v) for v in vals) + 3
        ws.column_dimensions[get_column_letter(c)].width = max(lo, min(hi, want))
    ws.freeze_panes = ws.cell(hr + 1, 1)
    if rows:
        ws.auto_filter.ref = f"A{hr}:{last}{hr + len(rows)}"
    ws.print_title_rows = f"{hr}:{hr}"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True


def to_excel(df: pd.DataFrame) -> bytes:
    import io
    from openpyxl import Workbook
    df = df.sort_values(["date", "created_at"], na_position="last")  # 팀 엑셀처럼 오래된 것부터 1, 2, 3…
    years = sorted({int(y) for y in df["date"].dt.year.dropna()})
    span = f"{years[0]}" if len(years) == 1 else (f"{years[0]}~{years[-1]}" if years else "")
    ask, edu = df[df["category"] == "CS"], df[df["category"] == "교육/투어"]
    people = int(edu["people_n"].sum())
    today = f"{dt.date.today():%Y-%m-%d} 내려받음"
    wb = Workbook()
    wb.remove(wb.active)
    eq = lambda v: v if v else ""  # noqa: E731
    if not ask.empty or edu.empty:
        rows = [[i, r["date"].date() if pd.notna(r["date"]) else "", r["company"], r["title"], r["contact"],
                 r["phone"], r["email"], r["staff"], eq(r["equip_ref"]), r["content"]]
                for i, r in enumerate(ask.to_dict("records"), 1)]
        _sheet(wb, "CS", f"{span} CS 활동".strip(), f"CS {len(ask)}건 · {ask['company'].replace('', pd.NA).nunique()}곳  |  {today}",
               ["순번", "날짜", "기관·업체", "지원 내용", "업체 담당자", "연락처", "이메일", "TP담당자", "관련 장비", "비고"],
               rows, {"순번": (6, 6), "날짜": (12, 12), "기관·업체": (14, 34), "지원 내용": (24, 46),
                      "업체 담당자": (11, 16), "연락처": (14, 15), "이메일": (12, 34), "TP담당자": (10, 12),
                      "관련 장비": (10, 30), "비고": (10, 40)})
    if not edu.empty or ask.empty:
        rows = [[i, _period(r["date"], r["end_date"]), r["company"], r["title"], r["people_n"] or "", r["staff"],
                 r["content"]] for i, r in enumerate(edu.to_dict("records"), 1)]
        _sheet(wb, "교육·투어", f"{span} 교육/투어".strip(),
               f"교육/투어 {len(edu)}건 · 인원 {people:,}명  |  {today}",
               ["순번", "지원 날짜", "기관명", "지원 내용", "인원", "TP담당자", "비고"], rows,
               {"순번": (6, 6), "지원 날짜": (14, 26), "기관명": (14, 30), "지원 내용": (24, 46), "인원": (8, 9),
                "TP담당자": (10, 12), "비고": (10, 40)},
               total=["합계", "", f"{len(edu)}건", "", people, "", ""])
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()
