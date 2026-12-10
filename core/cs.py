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
          "follow_up", "category", "end_date", "people", "phone", "email")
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
    df = store.read(T)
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
    n = store.update_rows(T, out)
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


def stats(df: pd.DataFrame, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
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


def to_excel(df: pd.DataFrame) -> bytes:
    import io
    view = pd.DataFrame({
        "구분": df["category"], "활동일": df["date"].dt.date, "종료일": df["end_date"].dt.date,
        "기관·업체": df["company"], "제목": df["title"], "인원": df["people_n"].where(df["people_n"] > 0),
        "업체 담당자": df["contact"], "연락처": df["phone"], "이메일": df["email"],
        "TP담당자": df["staff"], "관련 장비": df["equip_ref"], "내용": df["content"],
    })
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as xw:
        view.to_excel(xw, sheet_name="CS·교육 활동", index=False)
        ws = xw.sheets["CS·교육 활동"]
        for col, wdt in zip("ABCDEFGHIJKL", (10, 12, 12, 24, 36, 7, 14, 15, 28, 11, 24, 40)):
            ws.column_dimensions[col].width = wdt
        ws.freeze_panes = "A2"
    return bio.getvalue()
