"""장비 정보 › 유지보수: 기관 '유지보수 현황' 엑셀에 실제로 채워 쓰는 칸만 입력하는 표.

- 2026-12-10 사용자: 입력은 엑셀에 내용이 들어가는 칸만 (연도 · 장비 · 담당자 · 구입용도 · 비용(천원) · 유지보수 유형 · 기안문),
  같은 날 팀 '유지보수' 관리 시트(세부장비·고장일·고장내용·수리일·수리업체·완료·비고)도 넣어 달라고 해서 칸 추가.
  내려받으면 기관 시트와 똑같은 엑셀 (나머지 칸은 장비 목록·담당자 표에서 채움, core/maint_export.py).
  종류 칩(점검·수리·교정…)은 1년에 몇 건 안 돼서 뺌.
- 장비는 장비 목록에서 고릅니다. 담당자·구입용도는 비우면 장비 담당자 · 그 장비의 지난 구입용도로 채움.
- 평소엔 표가 잠겨 있고, '선택'한 줄만 아래에서 고쳐 [저장] / [삭제] (2026-11-10).
- 2026-12-15 사용자: 기록 추가·한 줄 고치기는 장비 사용 등록과 같은 세로 입력 카드. 장비(맨 위 장비)를 먼저 고르고, 그 장비의 세부장비를 여러 개 고름 (하루에 2~3개 고치기도 함).
  센터 '전체'일 때는 장비 이름 끝에 (위치). 세부장비는 '양극 코터, 음극 코터'처럼 쉼표로 이어 저장.
"""
import datetime as dt

import pandas as pd
import streamlit as st

from core import db, maint_export
from ui_style import page_header
from views.common import center_counts, center_pick, in_center, list_area, num_input, pick_done, pick_table

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
COLS = {"id": "id", "date": "date", "year": "연도", "equip": "장비", "sub": "세부장비", "fail_date": "고장일",
        "fail": "고장내용", "fix_date": "수리일", "content": "수리내용", "vendor": "수리업체", "cost_k": "비용(천원)",
        "done": "완료", "staff": "담당자", "purpose": "구입용도", "doc": "기안문", "note": "비고"}
# 2026-12-10: 팀 유지보수 관리 시트(고장·수리 이력) 칸도 함께. 기관 엑셀로 나가는 칸 = 연도·장비·담당자·구입용도·비용·수리내용·기안문
SHOW = ["연도", "장비", "세부장비", "고장일", "고장내용", "수리일", "수리내용", "수리업체", "비용(천원)", "완료",
        "담당자", "구입용도", "기안문", "비고"]
TEXT = ["장비", "세부장비", "고장내용", "수리내용", "수리업체", "완료", "담당자", "구입용도", "기안문", "비고"]

CSS = """<style>
.st-key-mt_head {position: relative; border-bottom: 1px solid #DCD8CE; margin-bottom: 18px; padding-bottom: 12px;}
.st-key-mt_head .ph2 {border-bottom: none; margin-bottom: 0;}
.st-key-mt_head .ph2::after {display: none;}
.st-key-mt_head::after {content: ''; position: absolute; left: 0; bottom: -1px; width: 120px; height: 2px;
  border-radius: 2px; background: linear-gradient(90deg, #4A6B5D, transparent);}
.st-key-mt_tools {align-items: center; gap: .5rem; flex-wrap: wrap;}
.st-key-mt_tools .st-key-maint_xlsx button {padding: 0 12px; white-space: nowrap;}
@media (min-width: 641px) {
}
.st-key-mt_tools .st-key-mt_add, .st-key-mt_tools .st-key-maint_xlsx {margin-left: 6px;}
.st-key-mt_tools .st-key-maint_xlsx button {height: 40px; border-radius: 12px; font-weight: 700;}
.st-key-mt_tools .st-key-mt_add button {width: 162px; height: 40px; background: var(--accent); color: #fff; border: none;
  border-radius: 12px; font-weight: 700; box-shadow: 0 3px 10px rgba(217, 119, 87, .25);}
.st-key-mt_tools .st-key-mt_add button p, .st-key-mt_tools .st-key-mt_add button span {color: #fff !important; font-weight: 700;}
.st-key-mt_tools .st-key-mt_add button:hover {filter: brightness(.96);}
[data-testid='stMarkdownContainer'] p.mt-lb {font-size: .72rem !important; font-weight: 700 !important; color: #55514A !important; margin: -.7rem 0 -.5rem;}
.st-key-mt_subpick [data-testid='stPopoverButton'] {justify-content: flex-start; text-align: left;}
.st-key-mt_subpick button {justify-content: space-between; font-weight: 400; background: var(--panel); border: 1px solid #DCD8CE; border-radius: 11px; min-height: 40px;}
.st-key-mt_subpick button p {font-size: .82rem; text-align: left;}
.st-key-mt_subpick button div {justify-content: flex-start !important; text-align: left !important;}
.st-key-mt_subpick button > div {width: 100%;}
.st-key-mt_subpick button p {text-align: left;}
</style>"""


def _newest_first(df: pd.DataFrame) -> pd.DataFrame:
    """2026-12-17 사용자: 수리일 최신이 위로.
    수리일 없이 고장일만 있는 줄(아직 안 고친 고장)은 맨 위에 고장일 최신순,
    날짜가 하나도 없는 줄(기관 엑셀에서 옮긴 줄)은 맨 아래 ID 순. 엑셀 내려받기는 ID 순 그대로."""
    if df.empty:
        return df
    fix = pd.to_datetime(df["fix_date"], errors="coerce")
    fail = pd.to_datetime(df["fail_date"], errors="coerce")
    grp = fix.notna().map({True: 1, False: 0}).where(fix.notna() | fail.notna(), 2)
    key = fix.fillna(fail)
    out = df.assign(_g=grp, _k=key, _i=pd.to_numeric(df["id"], errors="coerce"))
    out = out.sort_values(["_g", "_k", "_i"], ascending=[True, False, True], na_position="last", kind="stable")
    return out.drop(columns=["_g", "_k", "_i"]).reset_index(drop=True)


def render() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    msg = st.session_state.pop("maint_saved", None)
    if msg:
        st.toast(msg, icon=":material/check_circle:")

    df = _newest_first(db.load_maint())
    eq = db.load_equipment()
    label_of = dict(zip(eq["id"].astype(int), eq["label"]))
    id_of = {v: k for k, v in label_of.items()}

    this_year = dt.date.today().year
    years = sorted({int(y) for y in df["year"].dropna()} | {this_year}, reverse=True)
    # 2026-12-10 사용자: 요약 알약 줄·'기록|장비별' 없앰, 연도는 제목 줄 맨 오른쪽 (CS·교육 활동과 같은 모양)
    with st.container(key="mt_head"):
        hl, hr = st.columns([1, 1], vertical_alignment="center")
        with hl:
            page_header("유지보수", "장비")
        with hr, st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center"):
            year = st.selectbox("연도", years, index=years.index(this_year), key="maint_year",
                                label_visibility="collapsed", format_func=lambda y: f"{y}년", width=130)

    view = pd.DataFrame({
        "id": df["id"].astype("Int64"),
        "date": df["date"],
        "연도": df["year"],
        "장비": [label_of.get(int(e), r or "") if pd.notna(e) else (r or "") for e, r in zip(df["equip_id"], df["equip_ref"])],
        "세부장비": df["sub"], "고장일": df["fail_date"], "고장내용": df["fail"], "수리일": df["fix_date"],
        "수리내용": df["content"], "수리업체": df["vendor"], "비용(천원)": df["cost_k"], "완료": df["done"],
        "담당자": df["staff"], "구입용도": df["purpose"], "기안문": df["doc"], "비고": df["note"],
    })
    view = view.astype({c: "string" for c in TEXT})
    for c in ("고장일", "수리일"):
        view[c] = pd.to_datetime(view[c]).dt.date

    # 2026-12-10 사용자: 찾기 칸은 짧게, '기록 추가'는 칸 안에 크게, 옆에 같은 크기 '엑셀로 내려받기' (CS·교육 활동과 같은 줄)
    # 2026-12-10 사용자: 센터 버튼과 찾기·기록 추가·엑셀을 크기를 줄여 한 줄로
    panel, card_at = list_area("maint_tbl")  # 2026-12-15 사용자: 장비 사용 등록처럼 도구 줄도 흰 판 안 맨 위
    with panel, st.container(key="mt_tools", horizontal=True, vertical_alignment="center"):
        eqc = db.equip_centers(eq)
        yr_rows = df[df["year"] == year]
        center = center_pick("maint_center", counts=center_counts(
            [eqc.get(int(e)) if pd.notna(e) else "" for e in yr_rows["equip_id"]]), unit="건")
        # 2026-12-17 센터 버튼 한 줄 정식 이름 → 오른쪽 도구 묶음은 한 덩어리로 (자리가 모자라면 묶음째 다음 줄 오른쪽)
        with st.container(key="tools_r_maint", horizontal=True, vertical_alignment="center", width="content"):
            q = st.text_input("검색", placeholder="장비·고장·업체로 찾기", key="maint_q",
                              label_visibility="collapsed", icon=":material/search:", width=200)
            add_at = st.container(key="mt_add", width="content")
            cur = df[df["year"] == year]  # 2026-12-10 사용자: 그 해 기록 전부 (무상·진행 중 포함)
            st.download_button(
                "엑셀로 내려받기", lambda cur=cur: maint_export.to_excel(cur.sort_values("id"), db.load_equipment(full=True), db.load_staff()),
                file_name=f"{year} 유지보수 현황.xlsx", mime=XLSX, icon=":material/download:", key="maint_xlsx",
                help=f"{year}년 기록 {len(cur)}건을 기관 '유지보수 현황' 엑셀 양식 그대로 내려받기",
                disabled=cur.empty, width=162)

    mask = view["연도"] == year
    if q:
        hay = view[TEXT].fillna("").astype(str).agg(" ".join, axis=1)
        mask &= hay.str.contains(q, case=False, regex=False)
    if center:
        cen = db.equip_centers(eq)
        mask &= in_center(pd.Series([cen.get(id_of.get(e)) or "" for e in view["장비"]], index=view.index), center)
    mask = mask.fillna(False)

    staff = db.staff_names(include=list(df["staff"]))
    edit_top = _equip_picker(eq, label_of, center, staff, year)
    equip_opts = list(label_of.values()) + sorted({v for v in view["장비"].dropna() if v and v not in id_of})
    purposes = sorted({p for p in df["purpose"] if p})
    action, out, gone = pick_table(
        view, "maint_tbl", table="maint", mask=mask, name_col="장비", add_label="기록 추가", add_at=add_at, area=(panel, card_at),
        edit_top=edit_top, column_order=SHOW,  # 2026-12-11 사용자: 열 너비를 줄여 넓은 화면에서 옆으로 밀지 않아도 끝까지 보이게
        column_config={
            "연도": st.column_config.NumberColumn(min_value=2000, max_value=2100, step=1, format="%d", default=year,
                                                width=56, help="비우면 수리일(없으면 고장일)의 해"),
            "장비": st.column_config.SelectboxColumn(options=equip_opts, width=170),
            "세부장비": st.column_config.TextColumn(width=72, help="예: 양극코터, 칠러(시설)"),
            "고장일": st.column_config.DateColumn(format="YY.MM.DD", width=74),
            "고장내용": st.column_config.TextColumn(width=115),
            "수리일": st.column_config.DateColumn(format="YY.MM.DD", width=74),
            "수리내용": st.column_config.TextColumn(width=115, help="기관 엑셀의 '유지보수 유형' 칸으로 나가요"),
            "수리업체": st.column_config.TextColumn(width=80),
            "비용(천원)": st.column_config.NumberColumn(min_value=0, step=1, format="localized", width=72),
            "완료": st.column_config.SelectboxColumn(options=db.MAINT_DONE, width=64),
            "담당자": st.column_config.SelectboxColumn(options=staff, width=60, help="비우면 장비 목록의 담당자"),
            "구입용도": st.column_config.TextColumn(width=80, help="비우면 그 장비의 지난 구입용도"
                                                  + (f" (예: {', '.join(purposes[:3])})" if purposes else "")),
            "기안문": st.column_config.TextColumn(width=96, help="예: 차세대에너지센터-1890"),
            "비고": st.column_config.TextColumn(width=70),
        })
    if action:
        o = out.rename(columns={v: k for k, v in COLS.items()})
        o["equip_id"] = [id_of.get(e) if isinstance(e, str) else None for e in o["equip"]]
        o["equip_ref"] = o["equip"]
        db.save_maint(o.drop(columns=["equip"]))
        pick_done("maint_tbl")
        st.session_state.maint_saved = f"{len(gone)}건 삭제했어요." if gone else "저장했어요."
        st.rerun()



def _txt(v) -> str:
    return "" if v is None or (not isinstance(v, (list, dict)) and pd.isna(v)) else str(v).strip()


def _day(v):
    return None if v is None or pd.isna(v) else pd.Timestamp(v).date()


def _equip_picker(eq: pd.DataFrame, label_of: dict, center: str | None, staff: list, year: int):
    """기록 추가·한 줄 고치기 = 장비 사용 등록과 같은 세로 입력 카드 (2026-12-15 사용자).

    분류 → 장비(주장비 하나, 센터 '전체'면 이름 끝에 (위치)) → 세부장비(펼치는 목록, 왼쪽 체크로 여러 개) → 나머지 칸.
    """
    from views.calendar_entry import CATS, _cat_of
    ids = eq["id"].astype(int)
    root_of = dict(zip(ids, eq["root_id"].astype(int)))
    short_of = dict(zip(ids, eq["short"]))
    use_of = dict(zip(ids, eq["use"] if "use" in eq else [""] * len(eq)))
    cen = db.equip_centers(eq)
    roots = [int(i) for i, p in zip(ids, eq["parent_id"]) if pd.isna(p)]
    if center:
        roots = [i for i in roots if in_center(pd.Series([cen.get(i) or ""]), center).iat[0]]
    kids: dict[int, list[int]] = {}
    for i in ids:
        if root_of.get(int(i)) != int(i):
            kids.setdefault(root_of[int(i)], []).append(int(i))
    cat_of = {}
    for r in roots:  # 주장비 분류 = 자기 장비용도, 없으면 세부장비 용도
        cs = [_cat_of(use_of.get(i)) for i in [r] + kids.get(r, [])]
        cat_of[r] = next((c for c in cs if c != "기타"), "기타")
    cats = ["전체"] + [c for c in CATS if c in set(cat_of.values())]

    def name(i: int) -> str:  # 전체일 때 이름 끝에 (위치) — 2026-12-15 사용자
        lb = label_of.get(i, "")
        return f"{lb} ({db.center_short(cen[i])})" if not center and cen.get(i) else lb

    def draw(row: pd.Series, key: str) -> dict:
        lid = {v: k for k, v in label_of.items()}.get(row.get("장비"))
        root = root_of.get(lid) if lid is not None else None
        cat = (st.pills("분류", cats, default=cats[0], key=f"{key}_cat", label_visibility="collapsed")
               if len(cats) > 2 else None) or "전체"
        c1 = c2 = st.container()  # 좁은 카드: 한 줄에 하나
        opts = [i for i in roots if cat == "전체" or cat_of.get(i) == cat]
        if root is not None and root not in opts:
            opts = [root] + opts
        pick = c1.selectbox("장비", opts, index=opts.index(root) if root in opts else None, key=f"{key}_eq",
                            format_func=name, placeholder="장비 고르기 (글자를 쳐서 찾기)")
        sub_opts = [short_of[k] for k in kids.get(pick, [])]
        old = [x.strip() for x in _txt(row.get("세부장비")).split(",") if x.strip()]
        if lid is not None and lid != root and pick == root:
            old = [short_of[lid]] + old
        old = list(dict.fromkeys(old))
        # 세부장비: 장비 칸처럼 펼치는 목록, 줄마다 왼쪽 체크로 여러 개
        boxes = sub_opts + [o for o in old if o not in sub_opts]
        ck = f"{key}_sub_{pick}"
        got = [o for n, o in enumerate(boxes) if st.session_state.get(f"{ck}_{n}", pick == root and o in old)]
        c2.markdown("<p class='mt-lb'>세부장비</p>", unsafe_allow_html=True)
        with c2.container(key="mt_subpick").popover(
                ", ".join(got) or ("세부장비 고르기 (여러 개 체크)" if boxes else "세부장비 없음"),
                width="stretch", disabled=not boxes):
            subs = [o for n, o in enumerate(boxes)
                    if st.checkbox(o, value=pick == root and o in old, key=f"{ck}_{n}")]
        c1, c2 = st.columns(2)  # 장비 사용 등록 카드처럼 두 칸씩
        fail_d = c1.date_input("고장일", _day(row.get("고장일")), key=f"{key}_fd", format="YYYY.MM.DD")
        fix_d = c2.date_input("수리일", _day(row.get("수리일")), key=f"{key}_xd", format="YYYY.MM.DD")
        c1, c2 = st.columns(2)
        fail = c1.text_input("고장내용", _txt(row.get("고장내용")), key=f"{key}_f", placeholder="예: 롤 베어링 소음")
        content = c2.text_input("수리내용", _txt(row.get("수리내용")), key=f"{key}_c", placeholder="예: 베어링 교체")
        c1, c2 = st.columns(2)
        vendor = c1.text_input("수리업체", _txt(row.get("수리업체")), key=f"{key}_v")
        cost0 = pd.to_numeric(row.get("비용(천원)"), errors="coerce")
        cost = num_input(c2, "비용(천원)", f"{key}_k", None if pd.isna(cost0) else float(cost0), blank=True)
        cost = None if cost is None else int(cost)
        done = _txt(row.get("완료")) or None  # 2026-12-15 사용자: 입력 카드에서 '완료' 칸은 뺌 (있던 값은 그대로 저장)
        c1, c2 = st.columns(2)
        st0 = _txt(row.get("담당자"))
        staff_opts = staff + ([st0] if st0 and st0 not in staff else [])
        who = c1.selectbox("담당자", staff_opts, index=staff_opts.index(st0) if st0 else None, key=f"{key}_s",
                           placeholder="비우면 장비 담당자")
        purpose = c2.text_input("구입용도", _txt(row.get("구입용도")), key=f"{key}_p", placeholder="비우면 지난 구입용도")
        c1, c2 = st.columns(2)
        doc = c1.text_input("기안문", _txt(row.get("기안문")), key=f"{key}_doc", placeholder="예: 차세대에너지센터-1890")
        y0 = pd.to_numeric(row.get("연도"), errors="coerce")
        y_now = int(y0) if pd.notna(y0) else year
        y_opts = sorted({y_now, year - 1, year, year + 1}, reverse=True)
        yr = c2.selectbox("연도", y_opts, index=y_opts.index(y_now), key=f"{key}_y")
        note = st.text_input("비고", _txt(row.get("비고")), key=f"{key}_n")
        return {"연도": yr, "장비": label_of[pick] if pick is not None else row.get("장비"),
                "세부장비": ", ".join(subs) or None, "고장일": fail_d, "고장내용": fail or None, "수리일": fix_d,
                "수리내용": content or None, "수리업체": vendor or None, "비용(천원)": cost, "완료": done,
                "담당자": who, "구입용도": purpose or None, "기안문": doc or None, "비고": note or None}
    return draw
