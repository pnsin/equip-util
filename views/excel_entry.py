"""장비 사용 등록 › 엑셀식 입력 (2026-12-07 사용자).

시험파트는 원래 엑셀(장비마다 시트, 하루 한 줄)로 실적을 적어서, 지금 표·입력 카드가 낯설다고 함.
→ 같은 모양의 표: 장비 하나를 고르면 그달 하루 = 한 줄 (같은 날 실적이 둘이면 두 줄).
칸: 날짜 · 활용유형 · 사용기관(기업)명 · 사업자번호(자동) · 사용목적 · 내용 · 의뢰자(자동) · 사용시간.
엑셀처럼: 칸 고르기(끌기·Shift), 바로 입력(한글 포함), Enter·Tab·화살표, 복사·붙여넣기(엑셀에서 여러 줄),
채우기 손잡이(■ 끌기), Delete, Ctrl+Z/Y. 고친 칸은 노란색이고 '저장'을 눌러야 들어감.

저장 규칙 (실적 표는 그대로, 엑셀식은 보기·입력 방법만 다름):
- 원래 실적의 날을 고치거나 지우면 그 실적에서 그날만 바뀜 (가운데를 바꾸면 앞·뒤로 나뉨, 나머지 칸·i-Tube 항목은 그대로).
- 새로 적은 줄은 이어진 날 + 같은 내용(업체·목적·내용·시간)이면 실적 1건으로 묶음.
- 사업자번호·의뢰자는 업체 목록에서 (의뢰자 = 업체 담당자, 시험파트 엑셀 내려받기와 같음).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json

import pandas as pd
import streamlit as st

from core import db, rules, seed
from core import period as per
from core.calc import expand_daily, expand_daily_raw
from core.period import kr_holidays

WEEK = "월화수목금토일"
COLS = ["활용유형", "사용기관(기업)명", "사업자번호", "사용목적", "내용", "의뢰자", "사용시간"]
# 사용목적 화면 이름 (저장은 i-Tube 값: 제조 = 생산, 지원 = 기타)
PP_LABELS = [seed.purpose_label(p) for p in seed.PURPOSE_CHOICES]
PP_CODE = {seed.purpose_label(p): p for p in seed.PURPOSES} | {p: p for p in seed.PURPOSES}
DEFAULT_PP = {"시험(환경)": "시험", "시험(충방전)": "시험", "제조(오창)": "생산", "제조(문백)": "생산", "분석": "분석"}


def _hfmt(h: float) -> str:
    if h is None or h == "":
        return ""
    h = round(float(h), 2)
    return f"{int(h)}" if h.is_integer() else f"{h:g}"


def _companies() -> tuple[dict, dict]:
    """업체명 → (사업자번호, 업체 담당자), 업체명 → 업체 목록 행."""
    comp = db.load_companies()
    if comp.empty:
        return {}, {}
    out, rows = {}, {}
    for r in comp.to_dict("records"):
        n = db.to_str(r.get("name"))
        if not n:
            continue
        c = db.to_str(r.get("contact"))
        out[n] = [db.to_str(r.get("brn")), "" if c in ("-",) else c]
        rows[n] = r
    return out, rows


def _fmt_brn(b: str) -> str:
    d = "".join(ch for ch in db.to_str(b) if ch.isdigit())
    return f"{d[:3]}-{d[3:5]}-{d[5:]}" if len(d) == 10 else db.to_str(b)


def device_logs(logs: pd.DataFrame, eq: pd.DataFrame, eid: int) -> pd.DataFrame:
    """이 줄(장비)의 실적. SMT 처럼 한 줄로만 쓰는 묶음은 세부장비 실적도 함께."""
    if logs.empty:
        return logs
    from views import entry_grid
    ids = {eid}
    short = dict(zip(eq["id"].astype(int), eq["short"]))
    if entry_grid.is_one_row(short.get(eid, "")):
        ids |= set(db.descendants(eq).get(eid, [eid]))
    return logs[logs["equip_id"].astype(int).isin(ids)]


def _rec_days(r: dict, mode: str) -> tuple[dict, list]:
    """실적 한 건 → ({날짜: 그날 시간·사용료}, [시간이 안 나뉘는 날 = 주말 제외 실적의 주말·공휴일])."""
    row = pd.DataFrame([r])
    dd = expand_daily_raw(row, mode)
    share = {d.date(): (float(h), float(f)) for d, h, f in zip(dd["day"], dd["hours"], dd["fee"])}
    s, e = db.to_date(r["start_date"]), db.to_date(r.get("end_date")) or db.to_date(r["start_date"])
    if e is None or e < s:
        e = s
    cont = [s + dt.timedelta(days=k) for k in range((e - s).days + 1)]
    cont = [d for d in cont if d not in share]
    return share, cont


def _content(r: dict, hours: float) -> list[str]:
    """화면 칸 값 (편집 칸만): 활용유형, 기업명, 사용목적(화면 이름), 내용, 사용시간."""
    return [db.to_str(r.get("usage_type")), db.to_str(r.get("company")),
            seed.purpose_label(db.to_str(r.get("purpose"))), db.to_str(r.get("purpose_detail")), _hfmt(hours)]


def build_rows(dlogs: pd.DataFrame, month: dt.date, cmap: dict, mode: str) -> list[dict]:
    m0 = month.replace(day=1)
    m1 = (m0 + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    hol = kr_holidays({m0.year})
    by_day: dict[dt.date, list[dict]] = {}
    if not dlogs.empty:
        lg = dlogs.copy()
        lg["end_date"] = lg["end_date"].fillna(lg["start_date"])
        lg = lg[(lg["start_date"] <= pd.Timestamp(m1)) & (lg["end_date"] >= pd.Timestamp(m0))]
        for r in sorted(lg.to_dict("records"), key=lambda x: (x["start_date"], x["id"])):
            share, cont = _rec_days(r, mode)
            co = db.to_str(r.get("company"))
            brn = _fmt_brn(db.to_str(r.get("brn")) or (cmap.get(co) or ["", ""])[0])
            rq = (cmap.get(co) or ["", ""])[1]
            for d, (h, _f) in share.items():
                if m0 <= d <= m1:
                    by_day.setdefault(d, []).append({"log": int(r["id"]), "f": _content(r, h), "ro": [brn, rq], "cont": False})
            for d in cont:
                if m0 <= d <= m1:
                    by_day.setdefault(d, []).append({"log": int(r["id"]), "f": _content(r, 0)[:4] + [""], "ro": [brn, rq],
                                                     "cont": True})
    rows = []
    for k in range((m1 - m0).days + 1):
        d = m0 + dt.timedelta(days=k)
        off = d.weekday() >= 5 or d in hol
        base = {"d": d.isoformat(), "dl": f"{d.month}/{d.day}", "wd": WEEK[d.weekday()], "off": off}
        items = by_day.get(d) or [{"log": None, "f": ["", "", "", "", ""], "ro": ["", ""], "cont": False}]
        for n, it in enumerate(items):
            rows.append(base | it | {"k": f"{d.isoformat()}|{it['log'] if it['log'] is not None else 'n' + str(n)}"})
    return rows


# ── 저장 ──────────────────────────────────────────────────────────────────────
def _norm_f(f: list) -> tuple:
    """비교용: (활용유형, 기업명, 사용목적 코드, 내용, 시간)."""
    ut, co, pp, txt, hr = (list(f) + [""] * 5)[:5]
    h = db.to_num(hr, None)
    return (db.to_str(ut), db.to_str(co), PP_CODE.get(db.to_str(pp), db.to_str(pp)), db.to_str(txt),
            round(float(h), 2) if h is not None else None)


def _is_blank(t: tuple) -> bool:
    return not any(v not in ("", None) for v in t)


def _fill_new(t: tuple, group: str) -> tuple:
    """빈 활용유형·사용목적은 알맞게 채움 (업체가 있으면 외부, 없으면 내부 · 사용목적은 구분 기본값)."""
    ut, co, pp, txt, h = t
    if not ut:
        ut = "외부" if co else "내부"
    if not pp:
        pp = DEFAULT_PP.get(group, "시험")
    return (ut, co, pp, txt, h)


def _check(t: tuple, label: str) -> list[str]:
    ut, co, pp, txt, h = t
    errs = []
    if ut not in seed.USAGE_TYPES:
        errs.append(f"{label}: 활용유형은 {'·'.join(seed.USAGE_TYPES)} 중 하나로 적어 주세요")
    if pp not in seed.PURPOSES:
        errs.append(f"{label}: 사용목적은 {'·'.join(PP_LABELS)} 중 하나로 적어 주세요")
    if h is None or h <= 0:
        errs.append(f"{label}: 사용시간을 숫자로 적어 주세요")
    elif h > 24:
        errs.append(f"{label}: 하루 사용시간은 24h까지예요")
    if ut == "외부" and not co:
        errs.append(f"{label}: 외부 실적은 사용기관(기업)명이 필요해요")
    return errs


def _apply(base: dict, t: tuple, comp_rows: dict, cfg: dict) -> dict:
    """원래 실적(또는 비슷한 실적) 칸에 화면 값을 덮어씀. 업체가 바뀌면 사업자번호·업종도 업체 목록 기준."""
    from views.calendar_entry import DEFAULT_INDUSTRY
    ut, co, pp, txt, _h = t
    rec = dict(base)
    if db.to_str(rec.get("company")) != co or not db.to_str(rec.get("brn")):
        m = comp_rows.get(co)
        rec["brn"] = db.to_str(m.get("brn")) if m is not None else ""
        for k, v in zip(("industry", "item", "sub_item"), DEFAULT_INDUSTRY):
            mv = db.to_str(m.get(k)) if m is not None else ""
            rec[k] = mv or db.to_str(rec.get(k)) or v
    rec.update(usage_type=ut, company=co, purpose=pp, purpose_detail=txt)
    if not db.to_str(rec.get("dept")):
        rec["dept"] = cfg.get("dept_default", "")
    rec.setdefault("disclose", "N")
    return rec


def _plain(r: dict, t: tuple, eid: int, mode: str) -> bool:
    """이어 붙여도 되는 실적: 같은 장비·같은 내용·날마다 같은 시간, 사용료·기간 묶음·채널 없음."""
    if db.to_num(r.get("equip_id"), -1) != eid or db.to_str(r.get("series")) or db.to_num(r.get("fee"), 0) \
            or db.to_str(r.get("fee_log")) or db.to_str(r.get("chambers")):
        return False
    if _norm_f(_content(r, 0))[:4] != t[:4]:
        return False
    share, _ = _rec_days(r, mode)
    return bool(share) and all(abs(h - t[4]) < 0.01 for h, _f in share.values())


def _absorb(run: dict, t: tuple, eid: int, full: pd.DataFrame, by_id: dict, mode: str,
            upd: dict, dels: list, busy: set) -> bool:
    """새 줄 묶음(run)을 바로 앞·뒤 날의 같은 내용 실적에 붙임. 붙였으면 True (upd/dels 에 반영)."""
    d0, d1 = run["days"][0], run["days"][-1]
    mine = full[pd.to_numeric(full["equip_id"], errors="coerce") == eid]
    near = []
    for r in mine.to_dict("records"):
        rid = int(r["id"])
        if rid in busy or not _plain(r, t, eid, mode):
            continue
        s, e = db.to_date(r["start_date"]), db.to_date(r["end_date"]) or db.to_date(r["start_date"])
        if e == d0 - dt.timedelta(days=1) or s == d1 + dt.timedelta(days=1):
            near.append(r)
    if not near:
        return False
    near.sort(key=lambda r: db.to_date(r["start_date"]))
    days = set(run["days"])
    for r in near:
        days |= set(_rec_days(r, mode)[0])
    lo, hi = min(days), max(days)
    for ih in ("N", "Y"):
        rec = {k: near[0].get(k) for k in db.LOG_FIELDS if k in near[0]}
        rec.update(start_date=lo, end_date=hi, include_holidays=ih, hours=round(t[4] * len(days), 1))
        share, _ = _rec_days(rec | {"id": near[0]["id"]}, mode)
        if set(share) == days and all(abs(h - t[4]) < 0.01 for h, _f in share.values()):
            break
    else:
        return False  # 이어 붙이면 날마다 시간이 달라짐 → 따로 한 건
    keep = int(near[0]["id"])
    upd[keep] = rec
    for r in near[1:]:
        dels.append(int(r["id"]))
    busy.update(int(r["id"]) for r in near)
    return True


def save(eid: int, month: dt.date, group: str, edits: list[dict]) -> tuple[int, str]:
    """화면에서 고친 줄 → 실적. (바뀐 칸 수, 오류 문구)"""
    cfg = db.get_settings()
    mode = cfg.get("alloc_mode", "spread")
    eq = db.load_equipment()
    logs = db.load_logs()
    cmap, comp_rows = _companies()
    full = logs.copy()
    full["end_date"] = full["end_date"].fillna(full["start_date"])
    by_id = {int(r["id"]): r for r in full.to_dict("records")}

    touched: dict[int, dict[dt.date, tuple | None]] = {}
    new_rows: list[tuple[dt.date, tuple]] = []
    errs: list[str] = []
    for e in edits:
        try:
            d = dt.date.fromisoformat(e["d"])
        except (KeyError, TypeError, ValueError):
            continue
        cur, org = _norm_f(e.get("f") or []), _norm_f(e.get("o") or [])
        lid = e.get("log")
        label = f"{d.month}/{d.day}"
        if lid is None:
            if not _is_blank(cur):
                t = _fill_new(cur, group)
                errs += _check(t, label)
                new_rows.append((d, t))
            continue
        r = by_id.get(int(lid))
        if r is None:
            return 0, "그 사이 다른 분이 실적을 지웠어요. 새로 불러온 표에서 다시 적어 주세요."
        share, _ = _rec_days(r, mode)
        if d not in share:
            continue
        now = _norm_f(_content(r, share[d][0]))
        if now != org:
            return 0, f"{label} 실적을 그 사이 다른 분이 고쳤어요. 새로 불러온 표에서 다시 확인해 주세요."
        if _is_blank(cur):
            touched.setdefault(int(lid), {})[d] = None
        else:
            t = _fill_new(cur, group)
            errs += _check(t, label)
            touched.setdefault(int(lid), {})[d] = t
    if errs:
        return 0, " · ".join(dict.fromkeys(errs[:4])) + (" …" if len(errs) > 4 else "")

    upd: dict[int, dict] = {}
    adds: list[dict] = []
    dels: list[int] = []
    # 1) 원래 실적: 그날들만 바꾸고 이어진 같은 내용끼리 다시 한 건으로
    for rid, chg in touched.items():
        r = by_id[rid]
        share, _ = _rec_days(r, mode)
        orig_t = _norm_f(_content(r, 0))[:4]
        base = {k: r.get(k) for k in db.LOG_FIELDS if k in r}
        runs: list[dict] = []
        cur_run = None
        for d in sorted(share):
            h0, f0 = share[d]
            t = chg.get(d, "keep")
            if t == "keep":
                t = orig_t + (round(h0, 2),)
            if t is None:
                cur_run = None
                continue
            if cur_run is not None and cur_run["t"] == t:
                cur_run["days"].append(d)
                cur_run["fee"] += f0
            else:
                cur_run = {"t": t, "days": [d], "fee": f0}
                runs.append(cur_run)
        if not runs:
            dels.append(rid)
            continue
        recs = []
        for run in runs:
            t = run["t"]
            same = t[:4] == orig_t
            rec = dict(base) if same else _apply(base, t, comp_rows, cfg)
            hours = sum(run["t"][4] for _ in run["days"])
            rec.update(start_date=run["days"][0], end_date=run["days"][-1], hours=round(hours, 1),
                       fee=round(run["fee"]))
            if not same:
                rec.update(series="")  # 내용이 달라진 조각은 따로 한 건 (기간 묶음에서 빠짐)
            recs.append((same, rec))
        keep = next((k for k, (s, _r) in enumerate(recs) if s), 0)  # 원래 ID 는 내용이 같은 조각이 이어받음
        upd[rid] = recs[keep][1]
        adds += [rec for k, (_s, rec) in enumerate(recs) if k != keep]
    # 2) 새 줄: 이어진 날 + 같은 내용 → 한 건. 같은 업체·장비의 최근 실적에서 i-Tube 항목(제품명·지원개요 등)을 가져옴
    hol = kr_holidays({month.year})
    open_runs: list[dict] = []
    for d, t in sorted(new_rows, key=lambda x: x[0]):
        for run in open_runs:
            if run["t"] == t and run["days"][-1] == d - dt.timedelta(days=1):
                run["days"].append(d)
                break
        else:
            open_runs.append({"t": t, "days": [d]})
    dl = device_logs(logs, eq, eid)
    busy = set(upd) | set(dels)
    for run in open_runs:
        t = run["t"]
        # 2026-12-07 자동 저장: 한 칸씩 저장돼도 앞뒤 날의 같은 내용 실적에 이어 붙여 한 건으로 (엑셀처럼 하루씩 적어도 묶임)
        if _absorb(run, t, eid, full, by_id, mode, upd, dels, busy):
            continue
        prev = dl[dl["company"].map(db.to_str) == t[1]] if not dl.empty else dl
        base = {}
        if not prev.empty:
            p = prev.sort_values(["start_date", "id"]).iloc[-1].to_dict()
            base = {k: p.get(k) for k in ("product", "detail", "disclose", "dept", "industry", "item", "sub_item", "brn",
                                          "company")}
        rec = _apply(base, t, comp_rows, cfg)
        off = any(d.weekday() >= 5 or d in hol for d in run["days"])
        rec.update(equip_id=eid, start_date=run["days"][0], end_date=run["days"][-1],
                   hours=round(t[4] * len(run["days"]), 1), fee=0, include_holidays="Y" if off else "N",
                   samples=0, series="", fee_log="", chambers="", ch_part="")
        bad = [x for x in rules.validate(rec) if "정수" not in x and "사용목적" not in x and "활용유형" not in x]
        if bad:
            return 0, f"{run['days'][0].month}/{run['days'][0].day}: {bad[0]}"
        adds.append(rec)

    n = len(edits)
    if not (upd or adds or dels):
        return 0, ""
    try:
        db.precheck("usage", upd, dels)
    except Exception as ex:  # noqa: BLE001 - 다른 분이 같은 실적을 고친 경우 (동시 수정 보호)
        return 0, f"저장하지 못했어요: {ex}"
    with db.undo_group(f"엑셀식 입력 {n}줄"):
        if upd:
            db.update_logs(upd)
        if adds:
            db.insert_logs(adds)
        if dels:
            db.delete_logs(dels)
    return n, ""


# ── 화면 ──────────────────────────────────────────────────────────────────────
def _on_event() -> None:
    obj = st.session_state.get("xs_sheet")
    get = (lambda k: getattr(obj, k, None)) if obj is not None and not isinstance(obj, dict) else (
        lambda k: (obj or {}).get(k))
    ev = get("ev")
    if not ev:
        return
    if ev.get("t") == "undo":
        if db.undo_last():
            st.session_state["_eg_full"] = True
        return
    if ev.get("t") != "save":
        return
    ctx = st.session_state.get("xs_ctx") or {}
    if ev.get("key") != ctx.get("key"):
        return
    n, err = save(int(ctx["eid"]), ctx["month"], ctx["group"], ev.get("rows") or [])
    if err:
        st.session_state["xs_err"] = {"req": ev.get("req"), "msg": err}
        return
    st.session_state.pop("xs_err", None)
    st.session_state["xs_ack"] = {"req": ev.get("req"), "key": ev.get("key")}


def _excel_bytes(ids: list[int], year: int) -> bytes:
    from core import status
    eq, logs = db.load_equipment(), db.load_logs()
    root = {int(i): int(r) for i, r in zip(eq["id"], eq["root_id"]) if pd.notna(r) and int(r)} if "root_id" in eq else {}
    fam = db.descendants(eq)
    roots = list(dict.fromkeys(root.get(i, i) for i in ids))
    rws = [{"id": x, "root": r} for r in roots for x in fam.get(r, [r])]
    return status.to_excel(rws, logs, eq, year, dt.date.today(), db.get_settings(), "엑셀식 입력")


BTN_CSS = """<style>
.st-key-xs_right [data-testid="stElementContainer"] { width: auto !important; }
.st-key-xs_right { flex-wrap: nowrap !important; }
</style>"""


def render_top_right(slot, group_ids: list[int], eid: int | None, name: str, group: str, month: dt.date) -> None:
    """둘째 줄 오른쪽: 엑셀 내려받기 (저장·되돌리기 버튼은 없음: 적으면 바로 저장, Ctrl+Z 는 표에서)."""
    with slot:
        st.markdown(BTN_CSS, unsafe_allow_html=True)
        with st.popover("엑셀 내려받기", icon=":material/download:", key="xs_dl"):
            y = month.year
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if eid is not None:
                st.download_button(f"이 장비만 ({y}년)", lambda: _excel_bytes([eid], y), key="xs_dl1",
                                   file_name=f"{y}_장비 가동률_{name}_{dt.date.today():%y%m%d}.xlsx", mime=mime,
                                   width="stretch")
            tag = group.replace("(", "_").replace(")", "")
            st.download_button(f"{group} 전체 ({y}년)", lambda: _excel_bytes(group_ids, y), key="xs_dl2",
                               file_name=f"{y}_장비 가동률_{tag}_{dt.date.today():%y%m%d}.xlsx", mime=mime,
                               width="stretch")
            st.caption("시험파트 가동률 파일과 같은 양식 (장비마다 시트, 하루 한 줄)")


def device_options(eq, logs, cfg, month, group) -> list[tuple[int, str]]:
    from views import entry_grid
    data = entry_grid.build(eq, logs, cfg, month, group, False)
    out, seen = [], {}
    for r in data["rows"]:
        nm = r["name"]
        if group.startswith("제조") or nm in ("라인 전체", "장비 전체"):
            lab = f"{r['sec']} › {nm}" if r["sec"] and r["sec"] != nm else nm
        else:
            lab = nm + (f" ({r['parent']})" if r.get("parent") else "")
        seen[lab] = seen.get(lab, 0) + 1
        out.append((r["id"], lab, r["sec"]))
    return [(i, (f"{lab} · {sec}" if seen[lab] > 1 and sec else lab)) for i, lab, sec in out]


def render_sheet(container, eq, logs, cfg, month: dt.date, group: str, eid: int, big: bool) -> None:
    mode = cfg.get("alloc_mode", "spread")
    cmap, _ = _companies()
    rows = build_rows(device_logs(logs, eq, eid), month, cmap, mode)
    key = f"{eid}|{month:%Y-%m}"
    st.session_state["xs_ctx"] = {"key": key, "eid": eid, "month": month, "group": group}
    body = json.dumps(rows, ensure_ascii=False, sort_keys=True)
    sig = key + "|" + hashlib.md5(body.encode()).hexdigest()[:10]
    ack = st.session_state.get("xs_ack") or {}
    err = st.session_state.get("xs_err") or {}
    data = {"sig": sig, "key": key, "rows": rows, "comp": cmap, "ut": seed.USAGE_TYPES, "pp": PP_LABELS,
            "ack": ack.get("req") if ack.get("key") == key else None, "err": err.get("msg", ""), "errReq": err.get("req"),
            "big": big}
    with container:
        _component()(data=data, key="xs_sheet", on_ev_change=_on_event)


_COMP = None


def _component():
    global _COMP
    if _COMP is None:
        from views.excel_entry_assets import CSS, JS
        _COMP = st.components.v2.component("equip_excel_sheet", css=CSS, js=JS)
    return _COMP


def render(card, right_slot, eq, logs, cfg, month: dt.date, left_slot=None, top=None) -> None:
    """엑셀형: 첫 줄(top) = 보기 전환·구분 버튼·축소 모드. 둘째 줄 = 왼쪽 장비 · 가운데 달 · 오른쪽 엑셀 내려받기. 그 아래 표."""
    from ui_style import zoom_css, zoom_toggle
    from views import entry_grid
    with top or card:
        g, big = entry_grid.group_row(eq, month, lambda _g: zoom_toggle("eg_zoom"))
    with card:
        zoom_css("eg_zoom", big)
    opts = device_options(eq, logs, cfg, month, g)
    ids = [i for i, _ in opts]
    lab = dict(opts)
    eid = None
    with (left_slot or card).container(key="xs_left", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown("<span class='xs-dl'>장비</span>", unsafe_allow_html=True)
        if ids:
            k = f"xs_dev_{g}"
            if st.session_state.get(k) not in ids:
                st.session_state.pop(k, None)
            # 2026-12-07 사용자: 장비 칸이 너무 넓음 → 이 구분에서 가장 긴 이름에 맞춤 (장비를 바꿔도 폭은 그대로)
            longest = max(sum(1.0 if ord(ch) > 0x2E80 else 0.62 for ch in lab[i]) for i in ids)
            eid = st.selectbox("장비", ids, key=k, format_func=lambda i: lab.get(i, str(i)),
                               label_visibility="collapsed", width=int(min(max(longest * 15 + 64, 240), 460)))
    st.markdown("<style>.st-key-xs_left [data-testid='stSelectbox'] [data-baseweb='select']>div{font-weight:700}"
                ".st-key-xs_left{flex-wrap:nowrap !important}.st-key-xs_left .stElementContainer{min-width:0;flex-shrink:1}"
                ".st-key-xs_left .stElementContainer:has(.xs-dl){width:auto !important;flex:none;display:flex;align-items:center;height:40px}"
                ".st-key-xs_left .stElementContainer:has(.xs-dl) [data-testid='stMarkdownContainer']{margin:0 !important}"
                ".st-key-xs_left .stElementContainer:has(.xs-dl) p{margin:0}"
                ".xs-dl{font-size:13.5px;color:#736F66;font-weight:600;white-space:nowrap}</style>",
                unsafe_allow_html=True)
    render_top_right(right_slot, ids, eid, lab.get(eid, ""), g, month)
    if eid is None:
        card.caption("이 구분에는 장비가 없어요")
        return
    render_sheet(card, eq, logs, cfg, month, g, int(eid), big)
