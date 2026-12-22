"""견적서 작성 · 장비 단가.

- 장비 단가 (정보): 장비 목록에 맞춘 시간당 단가표. 의뢰(우리가 운전) · 직접(업체가 직접 사용) 두 가지.
  장비 목록에 없는 시험 종류별 단가·클린룸 같은 항목은 오른쪽 '시험 · 기타 항목'에.
- 견적서 작성: 팀이 쓰던 엑셀 견적서(제조 · 시험) 그대로 PDF 를 만듭니다 (core/quote_doc.py).
  금액은 시간당 단가로 계산하고, 금액 칸에 직접 넣으면 그 값을 그대로 씁니다.
"""
from __future__ import annotations

import copy
import datetime as dt
import html
import json
import uuid

import pandas as pd
import streamlit as st

from core import db, quote_doc, quotes
from core.quote_doc import DISC_LABELS, EXTRA_TITLE, FORMS, MAX_EXTRAS, MAX_LINES, UNITS
from core.fee_ledger import TEAM_NOW
from ui_style import page_header
from views import common
from views.common import excel_box

STATUSES = ["예상견적", "시험의뢰", "기진행", "재견적"]
NUM = "localized"


def _clean(v):
    """data_editor 값 → 파이썬 값 (NaN·NA → None)."""
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if hasattr(v, "item"):
        v = v.item()
    return v


def _records(df: pd.DataFrame) -> list[dict]:
    return [{k: _clean(v) for k, v in r.items()} for r in df.to_dict("records")]


def _frame(rows: list[dict], columns: list[str], text: tuple) -> pd.DataFrame:
    """표에 넣을 모양: 글자 칸의 빈 값은 '' (None 이라고 보이지 않게), 숫자 칸은 숫자."""
    df = pd.DataFrame(rows, columns=columns)
    for c in text:
        df[c] = df[c].map(lambda v: "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v))
    for c in columns:
        if c not in text and c != "manual":
            df[c] = pd.to_numeric(df[c], errors="coerce")
    if "manual" in df:
        df["manual"] = df["manual"].fillna(False).astype(bool)
    return df


def _won(v) -> str:
    return f"{int(round(v)):,}"


# ══════════════════════════════════════════════════════════════
# 장비 단가
# ══════════════════════════════════════════════════════════════

def _rk(r: dict) -> str:
    """표 줄 고정 키: 장비 줄은 e+장비ID, 시험·기타 항목은 x+단가ID."""
    e = quotes._n(r.get("equip_id"))
    return f"e{int(e)}" if e is not None and r.get("kind") == "장비" else f"x{quotes._s(r.get('id'))}"


def render_rates() -> None:
    """2026-11-05: 장비 줄 + 시험·기타 항목을 한 표로 (장비 목록처럼). 충방전기는 ch당 단가."""
    page_header("장비 단가", "정보")
    msg = st.session_state.pop("rates_saved", None)
    if msg:
        st.toast(msg, icon=":material/check_circle:")
    eq = db.load_equipment(full=True)
    devices, extras = quotes.rate_table(eq, db.load_rates(), db.charger_ids(eq))
    ver = st.session_state.get("rates_ver", 0)
    ss = st.session_state
    if ss.get("rate_work_ver") != ver:  # 고친 내용은 저장 전까지 여기 (보기를 바꿔도 남게)
        rows = [r | {"kind": "장비"} for r in _records(devices)] + \
               [r | {"kind": "항목", "group": "", "equip": ""} for r in _records(extras)]
        ss.rate_work = {_rk(r): r for r in rows}
        ss.rate_work_ver = ver
    work: dict = ss.rate_work
    rows = list(work.values())

    filled = sum(1 for r in rows if not quotes.is_missing(r))
    with st.container(horizontal=True, vertical_alignment="center", key="rate_top"):
        st.markdown(f'<div class="q-tile q-inline"><b style="color:var(--ok)">{filled}</b><span>단가 있음</span></div>'
                    f'<div class="q-tile q-inline"><b style="color:var(--warn)">{len(rows) - filled}</b>'
                    f'<span>비어 있음</span></div>', unsafe_allow_html=True)
    dev_rows = [r for r in rows if r["kind"] == "장비"]
    xl = pd.DataFrame(dev_rows, columns=list(devices.columns)).assign(id=lambda d: d["equip_id"])

    def _apply_xl(m):
        for r in m.to_dict("records"):
            rid = db.to_num(r.get("id"))
            if rid is not None and f"e{int(rid)}" in work:
                work[f"e{int(rid)}"].update({c: r.get(c) for c in RATE_COLS})
        _save_rates(eq, list(work.values()))
        return []

    with st.container(horizontal=True, vertical_alignment="center"):
        excel_box("rate_xl", xl, RATE_XL, "장비단가", _apply_xl)
        only_missing = st.toggle("비어 있는 것만", key="rate_missing")
    key = f"rate_tbl_{ver}_{only_missing}"
    if ss.get("rate_base_key") != key:  # 표 원본은 이 보기에서 처음 그릴 때 한 번만 만듦
        view = pd.DataFrame(rows, columns=["rk", "kind", "id", "equip_id", "group", "equip"] + RATE_COLS)
        view["rk"] = [_rk(r) for r in rows]
        view["확인"] = ["비어 있음" if quotes.is_missing(r) else "" for r in rows]
        if only_missing:
            view = view[view["확인"] != ""]
        for c in ("price_req", "price_self"):
            view[c] = pd.to_numeric(view[c], errors="coerce")
        ss.rate_base, ss.rate_base_key = view.reset_index(drop=True), key
    base = ss.rate_base
    ed = st.data_editor(
        base, key=key, hide_index=True, width="stretch", height=min(760, 38 + 35 * (len(base) + 2)),
        num_rows="dynamic",
        column_order=["group", "equip", "name", "spec", "unit", "price_req", "price_self", "note", "확인"],
        disabled=["group", "equip", "확인"],
        column_config={
            "group": st.column_config.TextColumn("대분류", width="small"),
            "equip": st.column_config.TextColumn("장비", width="medium",
                                                 help="비어 있는 줄은 장비 목록에 없는 시험·기타 항목 (맨 아래에 줄을 더해 넣어요)"),
            "name": st.column_config.TextColumn("견적서 이름", width="medium",
                                                help="견적서에 찍히는 장비명·항목명. 견적서에서 고르면 이 이름이 들어가요."),
            "spec": st.column_config.TextColumn("용량", width="small", help="견적서 '용량' 칸 기본값 (예: 50Ah)"),
            "unit": st.column_config.SelectboxColumn("단위", options=UNITS, width="small", default="hr",
                                                     help="충방전기는 ch → 단가는 채널 1개 · 1시간 단가, 견적서에서 채널 수를 넣으면 곱해져요."),
            "price_req": st.column_config.NumberColumn("의뢰 단가", format=NUM, min_value=0,
                                                       help="우리가 운전할 때 시간당 단가 (ch 단위면 ch당)"),
            "price_self": st.column_config.NumberColumn("직접 단가", format=NUM, min_value=0,
                                                        help="업체가 직접 쓸 때 시간당 단가 (ch 단위면 ch당)"),
            "note": st.column_config.TextColumn("비고", width="medium"),
            "확인": st.column_config.TextColumn("", width="small"),
        })
    shown = set(base["rk"])
    for r in _records(ed):
        cur = work.get(quotes._s(r.get("rk")))
        if cur is not None:
            cur.update({c: r.get(c) for c in RATE_COLS})
    if st.button("단가 저장", type="primary", icon=":material/save:"):
        kept = {quotes._s(r.get("rk")) for r in _records(ed)}
        out = [r for k, r in work.items() if k not in shown or k in kept]  # 표에서 지운 줄은 빼고
        out += [{c: r.get(c) for c in RATE_COLS} | {"kind": "항목", "id": None, "equip_id": None}
                for r in _records(ed) if not quotes._s(r.get("rk")) and quotes._s(r.get("name"))]
        _save_rates(eq, out)
        ss.rates_saved = "단가를 저장했어요."
        st.rerun()


RATE_COLS = ["name", "spec", "unit", "price_req", "price_self", "note"]
RATE_XL = {"group": "대분류", "equip": "장비(참고)", "name": "견적서 장비명", "spec": "용량", "unit": "단위",
           "price_req": "의뢰 단가", "price_self": "직접 단가", "note": "비고"}


def _save_rates(eq: pd.DataFrame, rows: list[dict]) -> None:
    name_of = dict(zip(eq["id"].astype(int), eq["name"]))
    out = []
    for r in rows:
        r = dict(r)
        if r.get("kind") == "장비":
            dname = name_of.get(int(r["equip_id"]), "")
            r["_named"] = quotes._s(r.get("name")) not in ("", dname)
            if not r["_named"]:
                r["name"] = dname
        elif not quotes._s(r.get("name")):
            continue
        out.append(r)
    db.save_rates(out)
    st.session_state.rates_ver = st.session_state.get("rates_ver", 0) + 1
    st.session_state.pop("rate_base_key", None)


# ══════════════════════════════════════════════════════════════
# 견적서 작성
# ══════════════════════════════════════════════════════════════

def _staff_map() -> dict[str, dict]:
    return {r["name"]: r for r in db.load_staff().to_dict("records")}


def _last_title(writer: str) -> str:
    """담당자 목록의 직급, 없으면 같은 사람이 지난번 견적서에 쓴 직급 (예: 선임연구원)."""
    own = (_staff_map().get(writer) or {}).get("title", "")
    if own:
        return own
    qs = db.load_quotes()
    for d in qs.loc[qs["writer"] == writer, "data"]:
        try:
            t = json.loads(d).get("writer_title")
        except (TypeError, ValueError):
            continue
        if t:
            return t
    return ""


def _next_no(day: dt.date) -> str:
    seqs = db.quote_seqs(day.year)
    if seqs:
        n = quote_doc.next_seq(seqs)
    else:
        n = int(db.to_num(db.get_settings().get("quote_next_seq"), 1) or 1) if day.year == 2026 else 1
    return quote_doc.make_no(day, n)


# 장비사용료 할인 기준 (고르면 할인율이 들어가고, 숫자는 직접 고칠 수 있음)
DISC_HELP = "고른 할인을 더해요 (장기사용은 가장 큰 것 하나) · 제조장비 최대 20%, 시험평가장비 최대 30%"
DISC_RULES = {
    "제조": {"max": 20, "help": DISC_HELP,
             "opts": {"지역기업 10%": 10, "회원사 5%": 5, "장기사용(100시간 이상), 5%": 5}},
    "시험": {"max": 30, "help": DISC_HELP,
             "opts": {"장기시험(100~300시간), 10%": 10, "장기시험(301~500시간), 15%": 15,
                      "장기시험(501시간 이상), 20%": 20, "지역기업 10%": 10, "회원사 5%": 5}},
}
# 2026-12-01 이름 바꿈: 예전에 저장한 견적서의 고른 할인도 새 이름으로 읽음
DISC_ALIAS = {"장기 100~300h 10%": "장기시험(100~300시간), 10%", "장기 301~500h 15%": "장기시험(301~500시간), 15%",
              "장기 501h↑ 20%": "장기시험(501시간 이상), 20%", "장기사용 5%": "장기사용(100시간 이상), 5%"}


def _blank(form: str = "제조", writer: str = "") -> dict:
    today = dt.date.today()
    staff = _staff_map()
    return {
        "id": "", "form": form, "no": _next_no(today), "_auto_no": _next_no(today), "date": today.isoformat(), "company": "", "contact": "",
        "phone": "", "title": "", "writer": writer, "writer_title": _last_title(writer) if writer else "",
        "email": (staff.get(writer) or {}).get("email", ""),
        "lines": [quotes.new_line(form) for _ in range(3)],
        "extras": [dict(quotes.clean_extra(e), key=f"x{i}") for i, e in enumerate(quote_doc.DEFAULT_EXTRAS[form])],
        "disc1": None, "disc2": None, "remarks": quote_doc.DEFAULT_REMARKS[form],
        "status": "예상견적", "equip_text": "", "model": "", "requester": "", "region": "", "note": "",
    }


def _draft() -> dict:
    # 2026-12-01 노신: 메뉴로 들어올 때, 이미 저장된 견적서(발급했거나 불러온 것)가 떠 있으면 빈 견적서로.
    # 아직 발급 안 한 작성 중 내용은 그대로 둠 (다른 메뉴 다녀와도 안 사라지게). 발급대장 '고치기'로 오면 그 견적서
    keep = st.session_state.pop("q_keep", False)
    cur = st.session_state.get("qd")
    if st.session_state.get("_page_entered") and not keep and isinstance(cur, dict) and cur.get("id"):
        _reset(_blank(writer=st.session_state.get("q_last_writer", "")))
    if "qd" not in st.session_state:
        st.session_state.qd = _blank(writer=st.session_state.get("q_last_writer", ""))
    return st.session_state.qd


def _bump(d: dict) -> None:
    """표를 새로 그림: 지금까지 고친 줄을 표 원본으로 삼고 표 이름(key)을 바꿈."""
    d["lines_base"] = d["lines"]
    d["extras_base"] = d["extras"]
    st.session_state.q_ver = st.session_state.get("q_ver", 0) + 1


def _reset(d: dict) -> None:
    d.pop("lines_base", None)
    d.pop("extras_base", None)
    st.session_state.qd = d
    st.session_state.q_ver = st.session_state.get("q_ver", 0) + 1
    st.session_state.pop("q_files", None)
    st.session_state.q_keep = True  # 발급대장에서 열고 넘어올 때 이 견적서를 그대로 보여 줌


def _load_saved(rec: dict, copy: bool) -> dict:
    try:
        d = json.loads(rec.get("data") or "{}")
    except (TypeError, ValueError):
        d = {}
    base = _blank(d.get("form", "제조"))
    base.update({k: v for k, v in d.items() if k in base})
    if not d:  # 엑셀 발급대장에서 옮겨온 줄 (2026-11-25): 견적서 내용은 없고 대장 칸만 있음
        day = rec.get("issued_on")
        day = day.date() if isinstance(day, (pd.Timestamp, dt.datetime)) and pd.notna(day) else None
        base.update({"no": quotes._s(rec.get("no")) or base["no"], "company": quotes._s(rec.get("company")),
                     "writer": quotes._s(rec.get("writer")), "title": quotes._s(rec.get("title"))})
        if day:
            base["date"] = day.isoformat()
    for k in ("status", "equip_text", "model", "requester", "region", "note"):
        base[k] = quotes._s(rec.get(k))
    base["id"] = "" if copy else quotes._s(rec.get("id"))
    base["_saved_no"] = "" if copy else base["no"]  # 불러온 견적서 번호: 번호를 바꿔 발급하면 새 견적서(재발행)로 저장
    if base["id"]:  # 불러온 순간의 값을 기억 → 그 사이 다른 분이 고치면 저장할 때 알림 (2026-11-24)
        db.mark_seen("quotes", [base["id"]])
    if copy:
        base["no"] = base["_auto_no"] = _next_no(dt.date.today())
        base["date"] = dt.date.today().isoformat()
        base["status"] = "예상견적"
    return base


def _line_columns(form: str, options: list[str], has_ch: bool = False) -> tuple[list[str], dict]:
    pick = st.column_config.SelectboxColumn("장비 고르기", options=[quotes.DIRECT] + options, width="medium",
                                            help="고르면 장비명·단가가 단가표에서 채워져요. 장비 없이 쓰려면 맨 위 '직접 입력'을 고르고 품목·단위·사용량·단가를 써 주세요.")
    amount = st.column_config.NumberColumn("금액", format=NUM, min_value=0,
                                           help="자동 계산돼요. 직접 고치면 그 금액 그대로 들어가요.")
    manual = st.column_config.CheckboxColumn("직접", width="small", help="금액을 직접 넣은 줄. 끄면 다시 자동 계산")
    price = st.column_config.NumberColumn("단가", format=NUM, min_value=0, help="시간당 단가")
    mode = st.column_config.SelectboxColumn("이용", options=list(quotes.MODES), width="small",
                                            help="의뢰 = 우리가 운전 · 직접 = 업체가 직접 사용")
    ch = st.column_config.NumberColumn("채널", min_value=0, step=1, width="small", format="%d",
                                       help="충방전기처럼 ch당 단가일 때 쓰는 채널 수. 금액 = 단가 × 채널 수. 비우면 1")
    if form == "시험":
        order = ["pick", "mode", "spec", "name", "count", "qty", "ch", "price", "difficulty", "amount"]
        cfg = {"pick": pick, "mode": mode, "ch": ch,
               "spec": st.column_config.TextColumn("품명", width="medium"),
               "name": st.column_config.TextColumn("장비명/시험명", width="medium"),
               "count": st.column_config.NumberColumn("수량", min_value=0, width="small"),
               "qty": st.column_config.NumberColumn("시험시간", min_value=0, width="small"),
               "price": price,
               "difficulty": st.column_config.NumberColumn("난이도", min_value=0, step=0.1, width="small", format="%.1f"),
               "amount": amount, "manual": manual}
    else:
        order = ["pick", "mode", "name", "spec", "note", "qty", "unit", "ch", "price", "amount"]
        cfg = {"pick": pick, "mode": mode, "ch": ch,
               "name": st.column_config.TextColumn("장비명", width="medium"),
               "spec": st.column_config.TextColumn("용량", width="small"),
               "note": st.column_config.TextColumn("비고", width="medium"),
               "qty": st.column_config.NumberColumn("사용량", min_value=0, width="small"),
               "unit": st.column_config.SelectboxColumn("단위", options=UNITS, width="small"),
               "price": price, "amount": amount, "manual": manual}
    # 2026-11-10: '직접' 칸은 빼고(누르면 새로고침만 됨), 채널은 충방전기 줄이 있을 때만
    if not has_ch:
        order = [c for c in order if c != "ch"]
    return order, cfg


def _totals_html(form: str, t: dict, d: dict) -> str:
    l1, l2 = DISC_LABELS[form]
    rows = [("장비사용료 합계 (할인 전)", t["eq"])]
    if t["d1"]:
        rows.append((f"{l1} {quotes._s(d.get('disc1'))}%", -t["d1"]))
    if form == "제조" and t["d2"]:
        rows.append((f"{l2} {quotes._s(d.get('disc2'))}%", -t["d2"]))
    if t["d1"] or (form == "제조" and t["d2"]):
        rows.append(("장비사용료 합계 (할인 후)", t["after"]))
    rows.append((f"{EXTRA_TITLE[form]} 합계", t["extras"]))
    if form == "시험" and t["d2"]:
        rows.append((f"{l2} {quotes._s(d.get('disc2'))}%", -t["d2"]))
    rows.append(("총계 (천 원 미만 절사)", t["final"]))
    body = "".join(f'<div class="q-tr"><span>{html.escape(a)}</span><b>{_won(b)}</b></div>' for a, b in rows)
    return (f'<div class="q-total">{body}<div class="q-big"><span>견적 금액 (부가세 포함)</span>'
            f'<b>{_won(t["vat"])}원</b></div></div>')


def render_new() -> None:
    page_header("견적서 작성", "업체")
    d = _draft()
    ver = st.session_state.get("q_ver", 0)
    eq = db.load_equipment(full=True)
    devices, extras = quotes.rate_table(eq, db.load_rates(), db.charger_ids(eq))
    options = quotes.pick_options(devices, extras)
    comp = db.load_companies()
    companies = {r["name"]: r for r in comp.to_dict("records")}
    staff = _staff_map()

    # 맨 위: 양식 · 불러오기(맨 위 '새로 만들기'). 재발행 = 불러와서 번호만 바꾸고 발급 (2026-12-01 노신)
    with st.container(horizontal=True, vertical_alignment="center", key="q_top"):
        form = st.segmented_control("양식", list(FORMS), default=d["form"], key=f"q_form_{ver}",
                                    format_func=lambda f: f"{f}파트",  # 2026-12-11 사용자: 제조파트·시험파트, 알약 모양
                                    label_visibility="collapsed") or d["form"]
        from views.common import soft_pills
        soft_pills(f".st-key-q_form_{ver}", [("#1E4D3B", "#E6F2EC"), ("#9A3412", "#FDE8E4")])  # 제조 = 초록, 시험 = 주황 (가동 현황 구분 색)  # 2026-12-17 사용자: 장비 정보 센터 버튼과 같은 모양
        saved = db.load_quotes()
        labels = {f"{r['no']} · {r['company']}": r for r in saved.to_dict("records")}
        # 2026-12-01 노신: 목록에서 고르면 바로 그 견적서가 열림 (열기 버튼 없음)
        cur = next((k for k, r in labels.items() if d.get("id") and quotes._s(r.get("id")) == quotes._s(d.get("id"))), None)
        NEW = "＋ 새로 만들기"  # 2026-12-01 노신: 새로 만들기 버튼 대신 목록 맨 위
        keys = [NEW] + list(labels)
        pick = st.selectbox("불러오기", keys, index=keys.index(cur) if cur else None, placeholder="저장한 견적서 불러오기",
                            key=f"q_open_{ver}", label_visibility="collapsed", width=320)
        if pick == NEW:
            _reset(_blank(form, d.get("writer", "")))
            st.rerun()
        if pick and pick != cur:
            _reset(_load_saved(labels[pick], copy=False))
            st.rerun()
    if form != d["form"]:
        keep = {k: d[k] for k in ("no", "date", "company", "contact", "phone", "title", "writer", "writer_title",
                                  "email", "id", "status", "_auto_no", "_saved_no") if k in d}
        nd = _blank(form, d.get("writer", ""))
        nd.update(keep)
        _reset(nd)
        st.rerun()

    # 2026-12-11 사용자: 칸 이름이 심심함 → 주황 점 + 글자만 (테두리·바탕 없음), 칸 왼쪽 끝에 맞춤 (가운데는 어색함), 양식 알약은 좌우를 조금 넓게
    st.markdown("<style>.st-key-q_head [data-testid='stWidgetLabel']{justify-content:flex-start !important;width:100% !important;display:flex}"
                ".st-key-q_head [data-testid='stWidgetLabel'] > div{display:flex;justify-content:flex-start;width:100%}"
                ".st-key-q_head [data-testid='stWidgetLabel'] p{text-align:left;display:inline-block;background:none;"
                "color:#B5563A !important;font-weight:700;font-size:.82rem;padding:0 0 0 2px;letter-spacing:.02em}"
                ".st-key-q_head [data-testid='stWidgetLabel'] p::before{content:'';display:inline-block;width:6px;height:6px;"
                "border-radius:50%;background:#D97757;margin-right:6px;vertical-align:middle;position:relative;top:-1px}"
                "div[class*='st-key-q_form_'] [data-testid='stButtonGroup'] button{padding:0 22px !important;min-width:104px}"
                "</style>", unsafe_allow_html=True)
    left, right = st.columns([1.75, 1], gap="large")
    with left:
        with st.container(border=True, key="q_head"):
            # 2026-12-01 노신: 견적 정보 → TP 담당자 → 업체 순서
            # 줄마다 작은 이름표 + 연한 구분선으로 무엇을 넣는 칸인지 보이게 (2026-12-01 노신)
            # 네 칸 바둑판에 맞춤: 위 두 줄은 1:1:2 (제목·메일은 넓게), 업체 줄은 네 칸 똑같이 (2026-12-01)
            # 묶음 이름은 줄 왼쪽에 작게 (따로 한 줄을 쓰지 않아 상자가 낮아짐, 2026-12-01)
            def _grp(label: str, spec, first: bool = False):
                spec = [spec] * 1 if isinstance(spec, int) else list(spec)
                spec = [1] * spec[0] if len(spec) == 1 else spec
                # 2026-12-11 사용자: 왼쪽 세로 이름표(견적정보·업체정보·TP담당)는 잘 안 읽혀서 뺌, 칸 이름은 가운데
                return st.columns(spec, vertical_alignment="center", gap="small")
            # 순서: 견적 정보 → 업체 정보 → TP 담당자 정보 (2026-12-01 노신)
            r1 = _grp("견적정보", [1, 1, 1], first=True)  # 번호·일자·제목 (세 줄 모두 같은 칸 너비, 2026-12-01)
            r3 = _grp("업체정보", [1, 1, 1])  # 업체명·담당자·전화번호 (지역·진행여부·직급 칸은 뺌, 자동으로 채움 2026-12-01)
            r2 = _grp("<span class='tcy'>TP</span>담당", [1, 1, 1])
            d["no"] = r1[0].text_input("견적번호", value=d["no"], key=f"q_no_{ver}")
            day = r1[1].date_input("견적일자", value=dt.date.fromisoformat(d["date"][:10]), key=f"q_date_{ver}",
                                format="YYYY-MM-DD")
            d["date"] = day.isoformat()
            # 2026-12-01 노신: 새 견적서 번호는 늘 발급대장의 다음 번호 (그 사이 다른 분이 발급했거나 일자 달이 바뀌면 다시 맞춤).
            # 번호를 직접 고쳤으면 그대로 둠
            if not d.get("id") and d["no"] == d.get("_auto_no"):
                fresh = _next_no(day)
                if fresh != d["no"]:
                    d["no"] = d["_auto_no"] = fresh
                    _bump(d)
                    st.rerun()
            if d.get("status") not in STATUSES:  # 진행여부는 발급대장에서 고침. 새 견적은 '예상견적'
                d["status"] = STATUSES[0]
            names = list(companies)
            cur = d["company"] if d["company"] in names else None
            comp_pick = r3[0].selectbox("업체명", names + ([d["company"]] if d["company"] and not cur else []),
                                     index=(names + [d["company"]]).index(d["company"]) if d["company"] else None,
                                     placeholder="업체 고르기", accept_new_options=True,
                                     key=f"q_comp_{ver}")
            if (comp_pick or "") != d["company"]:
                d["company"] = comp_pick or ""
                d["region"] = quotes.last_region(d["company"], db.load_quotes()) or d.get("region") or ""
                saved = quotes.recent_contacts(d["company"], db.load_quotes(), companies.get(d["company"]))
                if saved and not d["contact"]:  # 가장 최근 담당자를 먼저 채움
                    d["contact"] = saved[0]["contact"]
                if saved and not d["phone"]:
                    d["phone"] = saved[0]["phone"]
                _bump(d)
                st.rerun()
            d["title"] = r1[2].text_input("제목", value=d["title"], key=f"q_title_{ver}", placeholder="예: 전극 장비 사용")
            # 지역(발급대장 광역/도)은 칸 없이 그 업체 지난 견적서 지역으로 채움 (없으면 발급대장에서 씀)
            qdf = db.load_quotes()
            if not quotes._s(d.get("region")):
                d["region"] = quotes.last_region(d["company"], qdf)
            # 업체마다 최근 담당자 4명을 고를 수 있게 (새 이름은 '홍길동 대리님'처럼 그냥 쓰면 됨). 고르면 전화번호도 채움
            saved = quotes.recent_contacts(d["company"], qdf, companies.get(d["company"]))
            phone_of = {x["contact"]: x["phone"] for x in saved}
            copts = list(phone_of) + ([d["contact"]] if d["contact"] and d["contact"] not in phone_of else [])
            who = r3[1].selectbox("업체 담당자", copts, index=copts.index(d["contact"]) if d["contact"] else None,
                                  placeholder="예: 홍길동 대리님", accept_new_options=True, key=f"q_contact_{ver}")
            if (who or "") != d["contact"]:
                d["contact"] = who or ""
                hit = phone_of.get(d["contact"]) or next(
                    (x["phone"] for x in saved if quotes._person(x["contact"]) == quotes._person(d["contact"])), "")
                if hit:
                    d["phone"] = hit
                _bump(d)
                st.rerun()
            d["phone"] = r3[2].text_input("전화번호", value=d["phone"], key=f"q_phone_{ver}")
            wnames = list(staff)
            w = r2[0].selectbox("TP담당자", wnames, index=wnames.index(d["writer"]) if d["writer"] in wnames else None,
                             placeholder="담당자 고르기", key=f"q_writer_{ver}")
            if (w or "") != d["writer"]:
                d["writer"] = w or ""
                d["email"] = (staff.get(d["writer"]) or {}).get("email", "") or d["email"]
                d["writer_title"] = _last_title(d["writer"]) or d["writer_title"]
                st.session_state.q_last_writer = d["writer"]
                _bump(d)
                st.rerun()
            d["writer_title"] = r2[1].text_input("직급", value=d["writer_title"], key=f"q_wt_{ver}",
                                              placeholder="예: 선임연구원")
            d["email"] = r2[2].text_input("E-Mail", value=d["email"], key=f"q_email_{ver}")

    with right:
        total_box = st.empty()
        action_box = st.container()

    # 1. 장비사용료
    with st.container(border=True, key="q_lines_box"):
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.markdown('<div class="q-sub" style="margin:0 0 1rem 0;line-height:36px">1. 장비사용료</div>', unsafe_allow_html=True, width="stretch")
            act = _row_buttons(f"q_lbtn_{ver}", "q_lines_box")
        if act.add:
            d["lines"] = d["lines"] + [quotes.new_line(form)]
            _bump(d)
            st.rerun()
        has_ch = any(str(ln.get("unit") or "") == "ch" or db.to_num(ln.get("ch")) for ln in d["lines"]) or any(
            str((options.get(ln.get("pick") or "") or {}).get("unit") or "") == "ch" for ln in d["lines"])
        # 예전 이름으로 고른 줄(2026-12-01 전 저장분)도 그대로 보이게 목록 끝에 둠
        old_picks = [p for p in dict.fromkeys(quotes._s(ln.get("pick")) for ln in d["lines"])
                     if p and p not in options and p != quotes.DIRECT]
        order, cfg = _line_columns(form, list(options) + old_picks, has_ch)
        # 표에 넣는 원본은 줄을 다시 정리할 때만 바꿈 (원본이 바뀌면 Streamlit 이 표에서 고친 내용을 버림)
        lines_df = _frame(d.setdefault("lines_base", d["lines"]), list(quotes.LINE_KEYS),
                          ("key", "pick", "mode", "name", "spec", "note", "unit"))
        # 보이는 칸 순서대로 열을 둠 (숨긴 열이 사이에 있으면 표에서 고친 값이 다른 열로 들어가는 문제가 있음)
        lines_df = lines_df[order + [c for c in lines_df.columns if c not in order]]
        # 맨 아래 빈 줄에 바로 쓰면 줄이 생김. 지우기: 줄을 눌러 고르고 위 [삭제]
        ed = st.data_editor(lines_df, key=f"q_lines_{ver}", hide_index=True, width="stretch", num_rows="add",
                            column_order=order, column_config=cfg,
                            height=38 + 35 * (len(lines_df) + 1) + 2)
        new_lines = quotes.apply_line_edits(form, d["lines"], _records(ed), options)
        if len(new_lines) > MAX_LINES[form]:
            st.caption(f":orange[양식에는 {MAX_LINES[form]}줄까지 들어가요. 그 아래 줄은 PDF에 빠져요.]")
        gone = _drop_row(new_lines, act.row)
        if gone or _redraw(new_lines, _records(ed), d["lines_base"]):
            d["lines"] = new_lines
            _bump(d)
            st.rerun()
        d["lines"] = new_lines
        l1 = DISC_LABELS[form][0]
        rules = DISC_RULES[form]
        d["disc_pick"] = [DISC_ALIAS.get(p, p) for p in (d.get("disc_pick") or []) if DISC_ALIAS.get(p, p) in rules["opts"]]
        picked = st.pills("할인 기준", list(rules["opts"]), selection_mode="multi", key=f"q_dpick_{ver}",
                          default=d.get("disc_pick") or [], help=rules["help"])
        if picked != (d.get("disc_pick") or []):
            d["disc_pick"] = picked
            long_ = [rules["opts"][p] for p in picked if p.startswith("장기")]
            rest = [rules["opts"][p] for p in picked if not p.startswith("장기")]
            d["disc1"] = min(rules["max"], sum(rest) + (max(long_) if long_ else 0)) or None
            _bump(d)
            st.rerun()
        c1, _ = st.columns([1, 2.4])
        d["disc1"] = c1.number_input(f"{l1} (%)", min_value=0.0, max_value=100.0, step=1.0, format="%g",
                                     value=float(db.to_num(d.get("disc1"), 0) or 0), key=f"q_d1_{ver}") or None
        if form == "제조":
            d["disc2"] = None  # 전 공정 할인은 쓰지 않음 (2026-11-05)

    # 2. 재료비 / 기술료
    with st.container(border=True, key="q_extra_box"):
        with st.container(horizontal=True, vertical_alignment="center", gap="small"):
            st.markdown(f'<div class="q-sub" style="margin:0 0 1rem 0;line-height:36px">2. {EXTRA_TITLE[form]}</div>', unsafe_allow_html=True,
                        width="stretch")
            act2 = _row_buttons(f"q_xbtn_{ver}", "q_extra_box")
        if act2.add:
            d["extras"] = d["extras"] + [{"key": uuid.uuid4().hex[:8], "name": "", "qty": None, "unit": "",
                                          "price": None, "amount": None, "manual": False}]
            _bump(d)
            st.rerun()
        ex_df = _frame(d.setdefault("extras_base", d["extras"]),
                       ["key", "name", "qty", "unit", "price", "amount", "manual"], ("key", "name", "unit"))
        ex_cfg = {"name": st.column_config.TextColumn("재료명" if form == "제조" else "항목", width="large"),
                  "qty": st.column_config.NumberColumn("사용량", min_value=0, width="small"),
                  "unit": st.column_config.SelectboxColumn("단위", options=UNITS, width="small"),
                  "price": st.column_config.NumberColumn("단가", format=NUM, min_value=0),
                  "amount": st.column_config.NumberColumn("금액", format=NUM, min_value=0),
                  "manual": st.column_config.CheckboxColumn("직접", width="small")}
        ex_order = ["name", "qty", "unit", "price", "amount"] if form == "제조" else ["name", "qty", "price", "amount"]
        ex_df = ex_df[ex_order + [c for c in ex_df.columns if c not in ex_order]]
        ed2 = st.data_editor(ex_df, key=f"q_ex_{ver}", hide_index=True, width="stretch",
                             num_rows="add",
                             column_order=ex_order, column_config=ex_cfg, height=38 + 35 * (len(ex_df) + 1) + 2)
        new_ex = quotes.apply_extra_edits(d["extras"], _records(ed2))
        if len(new_ex) > MAX_EXTRAS[form]:
            st.caption(f":orange[양식에는 {MAX_EXTRAS[form]}줄까지 들어가요.]")
        gone = _drop_row(new_ex, act2.row)
        if gone or _redraw(new_ex, _records(ed2), d["extras_base"]):
            d["extras"] = new_ex
            _bump(d)
            st.rerun()
        d["extras"] = new_ex
        if form == "시험":
            l2 = DISC_LABELS[form][1]
            c1, _ = st.columns([1, 2.4])
            d["disc2"] = c1.number_input(f"{l2} (%)", min_value=0.0, max_value=100.0, step=1.0, format="%g",
                                         value=float(db.to_num(d.get("disc2"), 0) or 0), key=f"q_d2_{ver}") or None

    with st.expander("기타사항 · 기기명·모델명·의뢰자·비고"):
        d["remarks"] = st.text_area("기타사항 (견적서에 찍혀요)", value=d.get("remarks") or "", key=f"q_rem_{ver}",
                                    height=90)
        c1, c2, c3, c4 = st.columns(4)  # 기기명·의뢰자는 비워 두면 자동으로 채워짐
        d["equip_text"] = c1.text_input("기기명", value=d.get("equip_text") or quotes.equip_text(d["lines"]),
                                        key=f"q_et_{ver}")
        d["model"] = c2.text_input("모델명", value=d.get("model") or "", key=f"q_model_{ver}")
        d["requester"] = c3.text_input("의뢰자", value=d.get("requester") or quotes.requester_of(d["contact"]),
                                       key=f"q_req_{ver}")
        d["note"] = c4.text_input("비고", value=d.get("note") or "", key=f"q_note_{ver}")

    t = quote_doc.totals(d)
    total_box.markdown(_totals_html(form, t, d), unsafe_allow_html=True)
    with action_box:
        # 2026-12-01 노신: 미리 띄우는 안내(⚠ 업체명을 골라 주세요 등)는 없앰. 발급을 누를 때만 빠진 것을 알려 줌
        if st.button("견적서 발급하기", type="primary",
                     icon=":material/picture_as_pdf:", width="stretch", key=f"q_issue_{ver}"):
            problems = _problems(d)
            for p in problems:
                st.toast(p, icon=":material/error:")
            if not problems:
                _issue(d, t)
                _bump(d)  # 위 '불러오기' 목록에 방금 발급한 견적서가 바로 보이게
                st.rerun()
        files = st.session_state.get("q_files")
        # 2026-12-01 노신: PDF 다운로드·엑셀 다운로드를 한 줄에 같은 모양으로
        dl = []
        if files and files.get("no") == d["no"]:
            dl += [("pdf", x) for x in files["pdfs"]]
        if files and files.get("xlsx") and files.get("xlsx_no") == d["no"]:
            dl.append(("xlsx", None))
        # 2026-12-01 노신: 발행 취소는 '방금 실수로 발급한 것'만. 이 화면에서 방금 발급했고 그 번호가 발급대장의 마지막 번호일 때만
        # (예전 견적서를 지우면 중간 번호가 비므로 안 보임. 새로 만들기·다른 견적서·다른 메뉴로 가면 사라짐)
        just = bool(files and files.get("xlsx_no") == d["no"] and d.get("id"))
        if just and quotes.seq_of(d["no"]) == str(quote_doc.next_seq(
                db.quote_seqs(dt.date.fromisoformat(d["date"][:10]).year)) - 1):
            dl.append(("cancel", None))
        if dl:
            for col, (kind, x) in zip(st.columns(len(dl), gap="small"), dl):
                if kind == "pdf":
                    label, data, name = x
                    if any(k == "cancel" for k, _ in dl):  # 세 칸이면 글자가 잘려서 짧게
                        label = label.replace(" 다운로드", "")
                    col.download_button(label, data=data, file_name=name, mime="application/pdf", width="stretch",
                                        icon=":material/download:", key=f"q_dl_{name}_{ver}")
                elif kind == "xlsx":
                    col.download_button("엑셀" if any(k == "cancel" for k, _ in dl) else "엑셀 다운로드", data=files["xlsx"], file_name=quote_doc.file_name(d, "xlsx"),
                                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                        icon=":material/download:", width="stretch", key=f"q_xlsx_{ver}")
                else:
                    with col.popover("발행 취소", icon=":material/undo:", width="stretch"):
                        st.markdown(f"**{d['no']}** 견적서를 발급대장에서 지울까요? 화면의 내용은 그대로 남아요.")
                        if st.button("발행 취소하기", type="primary", key=f"q_cancel_{ver}", width="stretch"):
                            db.delete_quote(d["id"])
                            st.toast(f"{d['no']} 발행을 취소했어요.", icon=":material/undo:")
                            d["id"] = d["_saved_no"] = ""
                            d["_auto_no"] = d["no"] if d["no"] == _next_no(dt.date.fromisoformat(d["date"][:10])) else ""
                            st.session_state.pop("q_files", None)
                            _bump(d)
                            st.rerun()
        if files and files.get("error"):
            st.caption(f":red[{files['error']}]")
    files = st.session_state.get("q_files")
    if files and files.get("no") == d["no"] and files.get("preview"):
        with st.expander("PDF 미리보기", expanded=True):
            st.image(files["preview"], width=760)


def render_ledger() -> None:
    """업체 › 견적서 발급대장 (2026-11-10 견적서 작성과 따로 메뉴)."""
    _ledger()


LEDGER = {"no": "견적번호", "issued_on": "발급일자", "company": "업체명", "equip_text": "기기명", "model": "모델명",
          "requester": "의뢰자", "region": "광역/도", "amount": "계(VAT별도)", "amount_vat": "계(부가세 포함)",
          "status": "진행여부", "writer": "발행자", "note": "비고"}


def _ledger_xlsx(df: pd.DataFrame, year: int) -> bytes:
    """발급대장 엑셀 (팀이 쓰던 '견적서 발급대장' 모양: 제목 두 줄 + 표)."""
    import io

    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = f"발급대장({year})"
    heads = ["구분", "발급일자", "견적번호", "No."] + list(LEDGER.values())[2:]
    n = len(heads)
    ws.cell(1, 1, "재단법인 충북테크노파크").font = Font(bold=True, size=12)
    ws.cell(2, 1, f"{TEAM_NOW} 견적서 발급대장({year})").font = Font(bold=True, size=14)
    for r in (1, 2):
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=n)
        ws.cell(r, 1).alignment = Alignment(horizontal="center")
    thin = Side(style="thin", color="999999")
    box = Border(left=thin, right=thin, top=thin, bottom=thin)
    for c, h in enumerate(heads, start=1):
        x = ws.cell(4, c, h)
        x.font, x.border = Font(bold=True), box
        x.fill = PatternFill("solid", fgColor="DDEBF7")
        x.alignment = Alignment(horizontal="center", vertical="center")
    for i, r in enumerate(df.sort_values(["issued_on", "seq"]).to_dict("records"), start=5):
        day = r["issued_on"]
        vals = [str(r["no"]).split("-")[0] if r["no"] else "", day.date() if pd.notna(day) else "", r["no"],
                db.to_num(r["seq"]), r["company"], r["equip_text"], r["model"], r["requester"], r["region"],
                r["amount"] if pd.notna(r["amount"]) else None, r["amount_vat"] if pd.notna(r["amount_vat"]) else None,
                r["status"], r["writer"], r["note"]]
        for c, v in enumerate(vals, start=1):
            x = ws.cell(i, c, v)
            x.border = box
            x.alignment = Alignment(horizontal="center", vertical="center")
            if isinstance(v, dt.date):
                x.number_format = "yyyy-mm-dd"
            elif c in (10, 11):
                x.number_format = "#,##0"
    for c, wdt in enumerate([7, 12, 15, 6, 22, 24, 14, 10, 9, 14, 14, 10, 9, 20], start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(c)].width = wdt
    ws.freeze_panes = "A5"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _year_of(df: pd.DataFrame) -> pd.Series:
    """발급 연도. 발급일자가 빈 줄(엑셀 대장에 날짜가 안 적힌 줄)은 견적번호(RAT-26..) → 작성일시 순으로 봄."""
    by_no = pd.to_numeric(df["no"].astype(str).str.extract(r"RAT-(\d{2})", expand=False), errors="coerce") + 2000
    made = pd.to_datetime(df["created_at"], errors="coerce").dt.year
    return df["issued_on"].dt.year.fillna(by_no).fillna(made)


def _ledger() -> None:
    """견적서 발급대장: 발급한 견적서 목록을 보고 엑셀로 내려받기 (2026-11-10)."""
    df = db.load_quotes()
    this_year = dt.date.today().year
    years = sorted({int(y) for y in _year_of(df).dropna()} | {this_year}, reverse=True) if not df.empty else [this_year]
    # 2026-12-11 사용자: 연도는 다른 메뉴처럼 제목 줄 맨 오른쪽 (유지보수·CS·교육 활동과 같은 모양)
    with st.container(key="ql_head"):
        hl, hr = st.columns([1, 1], vertical_alignment="center")
        with hl:
            page_header("견적서 발급대장", "업체")
        with hr, st.container(key="tb_ledger", horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
            # 엑셀 버튼 두 개 + 연도 (연도는 맨 오른쪽). 버튼은 연도를 고른 뒤 채움
            b_dl, b_up = st.empty(), st.empty()
            # 2026-12-07 사용자: 연도는 드롭다운, 기본값은 올해
            year = st.selectbox("연도", years, index=years.index(this_year), key="q_led_year", label_visibility="collapsed",
                                format_func=lambda y: f"{y}년", width=130)
    st.markdown("<style>.st-key-ql_head{position:relative;border-bottom:1px solid #DCD8CE;margin-bottom:18px;padding-bottom:12px}"
                ".st-key-ql_head .ph2{border-bottom:none;margin-bottom:0}.st-key-ql_head .ph2::after{display:none}"
                ".st-key-ql_head::after{content:'';position:absolute;left:0;bottom:-1px;width:120px;height:2px;border-radius:2px;"
                "background:linear-gradient(90deg,#C9963F,transparent)}</style>", unsafe_allow_html=True)
    if df.empty:
        st.caption("아직 발급한 견적서가 없어요.")
        return
    # 2026-12-11 사용자: 엑셀 버튼은 다른 메뉴와 같은 이름·크기 ('엑셀로 내려받기' · '엑셀 올리기' 162px), 제목 줄 안에
    cur = df[_year_of(df) == year]
    with b_dl.container(key="tb_xl_ql_dl", width="content"):
        st.download_button("엑셀로 내려받기", lambda cur=cur, year=year: _ledger_xlsx(cur, year),
                           file_name=f"견적서_발급대장_{year}.xlsx", icon=":material/download:", key="q_led_dl",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width=162)
    with b_up.container(key="tb_xl_ql_up", width="content"):
        # 2026-12-08 사용자: 앱과 오프라인 엑셀을 같이 쓰는 동안, 팀원이 엑셀에 적은 견적서를 올려서 합침
        if st.button("엑셀 올리기", icon=":material/upload:", key="q_led_up_btn", width=162):
            st.session_state.q_led_upv = st.session_state.get("q_led_upv", 0) + 1
            st.dialog("발급대장 엑셀 올리기", width="large", on_dismiss="rerun")(_ledger_upload)()
    view = cur[list(LEDGER)].rename(columns=LEDGER).reset_index(drop=True)
    # 2026-12-10: 발급일자가 빈 줄은 'None' 대신 빈칸 (글자로 바꿔도 YYYY-MM-DD 라 정렬은 그대로)
    view["발급일자"] = view["발급일자"].dt.strftime("%Y-%m-%d").fillna("")
    recs = cur.to_dict("records")
    tv = st.session_state.get("q_led_ver", 0)
    money = ["계(VAT별도)", "계(부가세 포함)"]
    view[money] = view[money].fillna(0)  # 금액이 빈 줄: 값은 0(정렬용), 화면에는 빈칸
    styled = view.style.set_properties(subset=["견적번호"], **{"color": "#C26344", "font-weight": "600"}) \
        .format(lambda v: f"{v:,.0f}" if v else "", subset=money)
    # 2026-11-25: 한 번에 많이 보이게 — 표가 화면 아래까지 (줄이 적으면 줄 수만큼, 휴대폰도 최소 420px)
    full = 38 + 35 * (len(view) + 1)
    st.html(f"""<style>
.st-key-q_led_box {{ flex: none !important; height: min({full}px, max(420px, calc(100dvh - 15.5rem))) !important; }}
.st-key-q_led_box > [data-testid="stElementContainer"] {{ flex: 1 1 0; min-height: 0; }}
.st-key-q_led_box [data-testid="stFullScreenFrame"], .st-key-q_led_box [data-testid="stDataFrame"] {{
  height: 100% !important; display: block; }}
</style>""")
    box = st.container(key="q_led_box")
    ev = box.dataframe(styled, hide_index=True, width="stretch", height="stretch",
                      on_select="rerun", selection_mode="single-cell", key=f"q_led_tbl_{year}_{tv}")
    cells = (ev.selection or {}).get("cells") or [] if ev else []
    if cells:
        row = cells[0][0] if isinstance(cells[0], (list, tuple)) else cells[0].get("row")
        r = recs[int(row)] if row is not None and 0 <= int(row) < len(recs) else None
        # 2026-12-10 사용자: 엑셀에서 옮겨온 줄(견적서 내용 없음)을 누르면 뜨던 '파일 없음' 창은 없앰 → 줄만 선택됨.
        # 앱에서 만든 견적서는 그대로 창이 열림 (PDF·엑셀을 다시 받는 곳이 여기뿐)
        if r is not None and quotes.has_content(r.get("data")):
            # 표의 선택을 비워 둬야 창을 닫은 뒤 같은 칸을 다시 눌러도 열림
            st.session_state.q_led_ver = tv + 1
            title = " · ".join(x for x in (quotes._s(r.get("no")), quotes._s(r.get("company"))) if x) or "견적서"
            st.dialog(title, width="large", on_dismiss="rerun")(_show_quote)(r)


def _ledger_upload() -> None:
    """발급대장 엑셀을 올리면 견적번호로 맞춰 보고, 새로 들어갈 줄·바뀌는 칸을 먼저 보여 준 뒤 반영 (2026-12-08)."""
    from core import quote_import as qi
    st.caption("팀 발급대장 엑셀이나 여기서 내려받은 엑셀을 그대로 올리세요. 견적번호로 맞춰서 바뀐 칸만 고치고 "
               "없는 번호만 새로 넣어요. 지워지는 견적서는 없어요.")
    up = st.file_uploader("발급대장 엑셀", type=["xlsx", "xlsm"], label_visibility="collapsed",
                          key=f"q_led_up_{st.session_state.get('q_led_upv', 0)}")
    if up is None:
        return
    try:
        rows = qi.read_ledger(up.getvalue())
    except Exception as e:  # noqa: BLE001 - 다른 양식·깨진 파일
        st.warning(str(e) if isinstance(e, ValueError) else f"파일을 읽지 못했어요: {e}")
        return
    p = qi.plan(db.load_quotes(), rows)
    n_add, n_upd = len(p["add"]), len(p["update"])
    parts = [f"새로 {n_add}건", f"수정 {n_upd}건", f"같음 {p['same']}건"]
    if p["conflict"]:
        parts.append(f"번호 겹침 {len(p['conflict'])}건")
    st.markdown(f"<div style='text-align:center;font-weight:700;margin:4px 0 8px'>{' · '.join(parts)}</div>",
                unsafe_allow_html=True)
    out = []
    for r in p["add"]:
        what = " · ".join(x for x in (r["equip_text"], qi.show("amount", r["amount"]) + "원" if r["amount"] else "",
                                      r["status"], r["writer"]) if x)
        out.append({"구분": "새로", "견적번호": r["no"] or f"No.{r['seq']}", "발급일자": r["issued_on"],
                    "업체명": r["company"], "내용": what})
    for _, diff, cur in p["update"]:
        what = " · ".join(f"{qi.LABELS[f]} {qi.show(f, cur.get(f))} → {qi.show(f, v)}" for f, v in diff.items())
        out.append({"구분": "수정", "견적번호": quotes._s(cur.get("no")) or f"No.{quotes._s(cur.get('seq'))}",
                    "발급일자": qi._date(cur.get("issued_on")), "업체명": quotes._s(cur.get("company")), "내용": what})
    if out:
        st.dataframe(pd.DataFrame(out), hide_index=True, width="stretch", height=min(38 + 35 * len(out), 420),
                     column_config={"내용": st.column_config.TextColumn(width="large")})
    for r, cur in p["conflict"]:
        st.caption(f"{r['no']}: 앱에는 '{quotes._s(cur.get('company'))}', 엑셀에는 '{r['company']}'로 같은 번호가 있어 "
                   "건드리지 않았어요. 엑셀의 번호를 고쳐서 다시 올려 주세요.")
    for no in p["dup"]:
        st.caption(f"{no}: 엑셀에 같은 번호가 두 줄 있어 첫 줄만 봤어요.")
    if not out:
        st.caption("앱 발급대장과 달라진 내용이 없어요.")
        return
    if st.button(f"반영하기 (새로 {n_add} · 수정 {n_upd})", type="primary", key="q_led_up_go", width="stretch"):
        done = db.import_quotes(rows)
        st.session_state.q_led_upv = st.session_state.get("q_led_upv", 0) + 1
        st.toast(f"발급대장에 반영했어요 (새로 {len(done['add'])} · 수정 {len(done['update'])})",
                 icon=":material/check_circle:")
        st.rerun()


@st.cache_data(show_spinner=False, max_entries=40)
def _quote_files(data: str) -> dict:
    """저장한 견적서 내용으로 발급 때와 같은 엑셀·PDF·미리보기를 만듦 (같은 내용이면 다시 안 만듦)."""
    d = json.loads(data)
    out = {"xlsx": quote_doc.fill_xlsx(copy.deepcopy(d)), "pdfs": [], "pages": [], "error": ""}
    parts = [("customer", "PDF 다운로드")] \
        if d.get("form") == "시험" else [("all", "PDF 다운로드")]
    try:
        for part, label in parts:
            pdf = quote_doc.to_pdf(quote_doc.fill_xlsx(copy.deepcopy(d), part))
            out["pdfs"].append((label, pdf, quote_doc.file_name(d, "pdf", part)))
        out["pages"] = _pages(out["pdfs"][0][1])
    except quote_doc.PdfError as e:
        out["error"] = f"{e} 엑셀로 받아서 보세요."
    return out


def _pages(pdf: bytes) -> list[bytes]:
    """PDF 모든 쪽 그림 (pdftoppm 이 있을 때만)."""
    import glob
    import shutil
    import subprocess
    import tempfile
    exe = shutil.which("pdftoppm")
    if not exe:
        return []
    with tempfile.TemporaryDirectory() as tmp:
        with open(f"{tmp}/q.pdf", "wb") as f:
            f.write(pdf)
        try:
            subprocess.run([exe, "-png", "-r", "110", f"{tmp}/q.pdf", f"{tmp}/p"], check=True, capture_output=True,
                           timeout=60)
        except Exception:  # noqa: BLE001 - 미리보기는 없어도 됨
            return []
        out = []
        for name in sorted(glob.glob(f"{tmp}/p*.png")):
            with open(name, "rb") as f:
                out.append(f.read())
        return out


def _show_quote(rec: dict) -> None:
    """발급대장에서 견적번호를 누르면: 발급한 그대로의 견적서 + 내려받기 + 고치기."""
    if not quotes._s(rec.get("data")):  # 엑셀 발급대장에서 옮겨온 줄: 앱에서 만든 견적서가 아니라 파일이 없음
        st.caption("엑셀 발급대장에서 옮겨온 견적서라 앱에 저장된 견적서 파일은 없어요.")
        if st.button("견적서 작성에서 내용 채우기", icon=":material/edit:", key="q_led_fill"):
            _reset(_load_saved(rec, copy=False))
            st.switch_page(common.PAGES["quote"])
        return
    d = _load_saved(rec, copy=False)
    d["lines"] = [ln for ln in d["lines"] if not quote_doc.is_blank_line(ln)]
    with st.spinner("견적서 여는 중…"):
        files = _quote_files(json.dumps(d, ensure_ascii=False, default=str))
    with st.container(horizontal=True, key="q_led_btns"):
        for label, data, name in files["pdfs"]:
            st.download_button(label, data=data, file_name=name, mime="application/pdf",
                               icon=":material/download:", key=f"q_led_pdf_{name}", on_click="ignore")
        st.download_button("엑셀로 받기", data=files["xlsx"], file_name=quote_doc.file_name(d, "xlsx"),
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                           icon=":material/download:", key="q_led_xlsx", on_click="ignore")
        if st.button("견적서 작성에서 고치기", icon=":material/edit:", key="q_led_edit"):
            _reset(_load_saved(rec, copy=False))
            st.switch_page(common.PAGES["quote"])
    if files["error"]:
        st.caption(f":red[{files['error']}]")
    for png in files["pages"]:
        st.image(png, width="stretch")


# 표 제목 줄 맨 오른쪽 [추가] [삭제] (2026-11-20). [삭제]는 표에서 마지막으로 누른 줄을 지움
# (누른 줄은 core/grid_patch.py 가 window.__gridLast 에 적어 둠). 줄을 고르지 않았으면 흐리게.
_ROW_BTNS = st.components.v2.component(
    "q_row_buttons",
    html="""<div class="rowbtns"><button data-a="add"><svg viewBox="0 0 24 24"><path d="M11 13H5v-2h6V5h2v6h6v2h-6v6h-2z"/></svg>추가</button>
<button data-a="del" class="off"><svg viewBox="0 0 24 24"><path d="M7 21q-.8 0-1.4-.6T5 19V6H4V4h5V3h6v1h5v2h-1v13q0 .8-.6 1.4T17 21zm2-4h2V8H9zm4 0h2V8h-2z"/></svg>삭제</button></div>""",
    css="""
.rowbtns { display:flex; gap:.25rem; justify-content:flex-end; align-items:center; }
.rowbtns button { display:inline-flex; align-items:center; gap:.3rem; height:2.25rem; padding:0 .6rem; border:0;
  border-radius:.5rem; background:transparent; color:var(--st-text-color, #191918); font:inherit; font-size:.95rem; cursor:pointer; }
.rowbtns button:hover { background:rgba(217,119,87,.16); color:#C26344; }
.rowbtns button svg { width:1.1rem; height:1.1rem; fill:currentColor; }
.rowbtns button.off { opacity:.4; cursor:default; }
.rowbtns button.off:hover { background:transparent; color:var(--st-text-color, #191918); }
""",
    js="""
export default function({ data, parentElement, setTriggerValue }) {
  const root = parentElement.querySelector('.rowbtns');
  const del = root.querySelector('[data-a=del]');
  const picked = () => {
    const last = window.__gridLast, box = document.querySelector('.st-key-' + data.box);
    return last && box && box.contains(last.wrap) ? last.row : null;
  };
  const sync = () => del.classList.toggle('off', picked() === null);
  root.querySelector('[data-a=add]').onclick = () => setTriggerValue('add', Date.now());
  del.onclick = () => { const r = picked(); if (r !== null) setTriggerValue('row', r); };
  document.addEventListener('gridpick', sync);
  sync();
  return () => document.removeEventListener('gridpick', sync);
}
""",
)


def _row_buttons(key: str, box: str):
    return _ROW_BTNS(key=key, data={"box": box}, width="content",
                     on_add_change=lambda: None, on_row_change=lambda: None)


def _drop_row(rows: list[dict], idx) -> bool:
    """[삭제]로 고른 줄을 뺌. 맨 아래 빈 입력 줄 등 없는 줄이면 그대로."""
    if idx is None:
        return False
    i = int(idx)
    if 0 <= i < len(rows):
        del rows[i]
        return True
    return False


def _redraw(new: list[dict], edited: list[dict], base: list[dict]) -> bool:
    """표를 다시 그려야 하는지. 맨 아래 빈 줄을 눌러 막 생긴 빈 줄은 다시 그리지 않음
    (다시 그리면 그 칸에 치던 글자가 사라짐). 줄을 지웠으면 다시 그림."""
    _s = quotes._s
    keys = {_s(e.get("key")) for e in edited}
    if any(_s(b.get("key")) not in keys for b in base):
        return True
    keep = [i for i, e in enumerate(edited)
            if _s(e.get("key")) or _s(e.get("pick")) or not quote_doc.is_blank_line(e)]
    return _changed([new[i] for i in keep], [edited[i] for i in keep])


def _changed(new: list[dict], edited: list[dict]) -> bool:
    """정리한 줄이 표에 보이는 값과 달라졌는지 (달라졌으면 표를 다시 그려야 함)."""
    if len(new) != len(edited):
        return True
    for a, b in zip(new, edited):
        for k, v in a.items():
            if not quotes._same(v, b.get(k)) and not (k == "manual" and bool(v) == bool(b.get(k))):
                return True
    return False


def _problems(d: dict) -> list[str]:
    out = []
    if not quotes._s(d.get("company")):
        out.append("업체명을 골라 주세요.")
    if not quotes._s(d.get("no")):
        out.append("견적번호를 넣어 주세요.")
    elif not d.get("id") or (d.get("_saved_no") and quotes._s(d["no"]) != quotes._s(d["_saved_no"])):
        have = set(db.load_quotes()["no"].map(quotes._s))
        if quotes._s(d["no"]) in have:
            out.append(f"{d['no']}은(는) 이미 발급한 번호예요. 다른 번호로 바꿔 주세요.")
    return out


def _issue(d: dict, t: dict) -> None:
    if d.get("id") and d.get("_saved_no") and quotes._s(d["no"]) != quotes._s(d["_saved_no"]):
        # 불러온 견적서의 번호를 바꿨으면 재발행: 원래 견적서는 그대로 두고 새 견적서로 저장
        d["id"] = ""
        d["status"] = "예상견적"
    lines = [ln for ln in d["lines"] if not quote_doc.is_blank_line(ln)]
    data = {k: d.get(k) for k in ("form", "no", "date", "company", "contact", "phone", "title", "writer",
                                  "writer_title", "email", "disc1", "disc2", "remarks")}
    data["lines"] = lines
    data["extras"] = [e for e in d["extras"] if quotes._s(e.get("name")) or e.get("amount")]
    rec = {"id": d.get("id") or "", "seq": quotes.seq_of(d["no"]), "no": d["no"], "issued_on": d["date"],
           "company": d["company"], "equip_text": d.get("equip_text") or quotes.equip_text(lines),
           "model": d.get("model") or "", "requester": d.get("requester") or quotes.requester_of(d["contact"]),
           "region": d.get("region") or "", "amount": t["final"], "amount_vat": t["vat"],
           "status": d.get("status") or "예상견적", "writer": d.get("writer") or "", "note": d.get("note") or "",
           "form": d["form"], "title": d.get("title") or "",
           "data": json.dumps(data, ensure_ascii=False, default=str)}
    if not d.get("id") and d["no"] == d.get("_auto_no") and quotes.seq_of(d["no"]) in db.quote_seqs(dt.date.fromisoformat(d["date"][:10]).year):
        # 같은 번호가 이미 발급대장에 있음 (방금 다른 분이 발급) → 다음 번호로 바꿔서 발급
        old_no = d["no"]
        d["no"] = d["_auto_no"] = _next_no(dt.date.fromisoformat(d["date"][:10]))
        rec.update(no=d["no"], seq=quotes.seq_of(d["no"]))
        data["no"] = d["no"]
        rec["data"] = json.dumps(data, ensure_ascii=False, default=str)
        st.toast(f"{old_no}는 이미 있어서 {d['no']}로 발급했어요.", icon=":material/info:")
    with st.spinner("PDF 만드는 중…"):
        d["id"] = db.save_quote(rec)
        d["_saved_no"] = d["no"]
        try:
            db.sync_company_contact(d["company"], d.get("contact"), d.get("phone"))
        except Exception:  # 업체 정보 반영이 안 돼도 견적서 발급은 계속
            pass
        xlsx = quote_doc.fill_xlsx(d)
        files = {"no": d["no"], "pdfs": []}
        try:
            parts = [("customer", "PDF 다운로드")] \
                if d["form"] == "시험" else [("all", "PDF 다운로드")]
            for part, label in parts:
                pdf = quote_doc.to_pdf(quote_doc.fill_xlsx(d, part))
                files["pdfs"].append((label, pdf, quote_doc.file_name(d, "pdf", part)))
            files["preview"] = _preview(files["pdfs"][0][1])
        except quote_doc.PdfError as e:
            files = {"no": "", "error": f"{e} 엑셀로 받아서 PDF로 저장해 주세요."}
    files.update(xlsx=xlsx, xlsx_no=d["no"])
    st.session_state.q_files = files
    st.toast(f"{d['no']} 저장했어요.", icon=":material/check_circle:")


def _preview(pdf: bytes) -> bytes | None:
    """PDF 첫 쪽 그림 (pdftoppm 이 있을 때만)."""
    import shutil
    import subprocess
    import tempfile
    exe = shutil.which("pdftoppm")
    if not exe:
        return None
    with tempfile.TemporaryDirectory() as tmp:
        src = f"{tmp}/q.pdf"
        with open(src, "wb") as f:
            f.write(pdf)
        try:
            subprocess.run([exe, "-png", "-r", "110", "-f", "1", "-l", "1", "-singlefile", src, f"{tmp}/p"],
                           check=True, capture_output=True, timeout=30)
            with open(f"{tmp}/p.png", "rb") as f:
                return f.read()
        except Exception:  # noqa: BLE001 - 미리보기는 없어도 됨
            return None
