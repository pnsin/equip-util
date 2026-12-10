"""장비 정보 › 유지보수: 기관 '유지보수 현황' 엑셀에 실제로 채워 쓰는 칸만 입력하는 표.

- 2026-12-10 사용자: 입력은 엑셀에 내용이 들어가는 칸만 (연도 · 장비 · 담당자 · 구입용도 · 비용(천원) · 유지보수 유형 · 기안문),
  같은 날 팀 '유지보수' 관리 시트(세부장비·고장일·고장내용·수리일·수리업체·완료·비고)도 넣어 달라고 해서 칸 추가.
  내려받으면 기관 시트와 똑같은 엑셀 (나머지 칸은 장비 목록·담당자 표에서 채움, core/maint_export.py).
  종류 칩(점검·수리·교정…)은 1년에 몇 건 안 돼서 뺌.
- 장비는 장비 목록에서 고릅니다. 담당자·구입용도는 비우면 장비 담당자 · 그 장비의 지난 구입용도로 채움.
- 평소엔 표가 잠겨 있고, '선택'한 줄만 아래에서 고쳐 [저장] / [삭제] (2026-11-10).
"""
import datetime as dt
import html

import pandas as pd
import streamlit as st

from core import db, maint_export
from ui_style import page_header
from views.common import center_pick, in_center, pick_done, pick_table

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
COLS = {"id": "id", "date": "date", "year": "연도", "equip": "장비", "sub": "세부장비", "fail_date": "고장일",
        "fail": "고장내용", "fix_date": "수리일", "content": "수리내용", "vendor": "수리업체", "cost_k": "비용(천원)",
        "done": "완료", "staff": "담당자", "purpose": "구입용도", "doc": "기안문", "note": "비고"}
# 2026-12-10: 팀 유지보수 관리 시트(고장·수리 이력) 칸도 함께. 기관 엑셀로 나가는 칸 = 연도·장비·담당자·구입용도·비용·수리내용·기안문
SHOW = ["연도", "장비", "세부장비", "고장일", "고장내용", "수리일", "수리내용", "수리업체", "비용(천원)", "완료",
        "담당자", "구입용도", "기안문", "비고"]
TEXT = ["장비", "세부장비", "고장내용", "수리내용", "수리업체", "완료", "담당자", "구입용도", "기안문", "비고"]

CSS = """<style>
.mt-sum {display:flex; flex-wrap:wrap; gap:.5rem; margin:-.2rem 0 1rem;}
.mt-sum .p {display:flex; align-items:baseline; gap:.45rem; padding:.45rem .95rem; border-radius:999px;
  background:var(--panel); border:1px solid var(--line); box-shadow:var(--card-shadow); font-size:.85rem; color:var(--muted);}
.mt-sum .p b {font-size:1.05rem; font-weight:700; color:var(--ink); font-variant-numeric:tabular-nums;}
.mt-sum .p.a {background:var(--accent-bg); border-color:color-mix(in srgb, var(--accent) 25%, transparent);}
.mt-sum .p.a b {color:var(--accent);}
.mt-sum .p.g {background:var(--ok-bg); border-color:color-mix(in srgb, var(--ok) 25%, transparent);}
.mt-sum .p.g b {color:var(--ok);}
.st-key-mt_tools {align-items: center; gap: .5rem; flex-wrap: wrap;}
.st-key-mt_tools .st-key-mt_add, .st-key-mt_tools .st-key-maint_xlsx {margin-left: 12px;}
.st-key-mt_tools .st-key-maint_xlsx button {height: 40px; border-radius: 12px; font-weight: 700;}
.st-key-mt_tools .st-key-mt_add button {width: 168px; height: 40px; background: var(--accent); color: #fff; border: none;
  border-radius: 12px; font-weight: 700; box-shadow: 0 3px 10px rgba(217, 119, 87, .25);}
.st-key-mt_tools .st-key-mt_add button p, .st-key-mt_tools .st-key-mt_add button span {color: #fff !important; font-weight: 700;}
.st-key-mt_tools .st-key-mt_add button:hover {filter: brightness(.96);}
</style>"""


def _k(v: float) -> str:
    return f"{v:,.0f}" if float(v).is_integer() else f"{v:,.1f}"


def _summary(df: pd.DataFrame, year: int) -> None:
    yr = df[df["year"] == year]
    cost = float(yr["cost_k"].fillna(0).sum())
    todo = int(((df["done"] != "") & (df["done"] != "완료")).sum())
    pills = [("a", f"{year}년", f"{len(yr):,}건"), ("g", f"{year}년 비용", f"{_k(cost)}천원"), ("", "전체", f"{len(df):,}건")]
    if todo:
        pills.append(("a", "수리 안 끝남", f"{todo:,}건"))
    st.markdown("<div class='mt-sum'>" + "".join(
        f"<div class='p {c}'>{html.escape(t)}<b>{n}</b></div>" for c, t, n in pills) + "</div>",
        unsafe_allow_html=True)


def _by_equipment(df: pd.DataFrame, eq: pd.DataFrame, center: str | None, year: int) -> None:
    """주장비 아래 세부장비까지 한 줄씩: 그 해 횟수 · 비용 · 최근 수리내용 (빠진 장비가 없게)."""
    if center:
        cen = db.equip_centers(eq)
        eq = eq[in_center(eq["id"].astype(int).map(cen), center)]
    cnt, cost, last = {}, {}, {}
    for e, y, c, k in zip(df["equip_id"], df["year"], df["cost_k"], df["content"]):
        if pd.isna(e) or y != year:
            continue
        e = int(e)
        cnt[e] = cnt.get(e, 0) + 1
        cost[e] = cost.get(e, 0) + (float(c) if pd.notna(c) else 0)
        if k:
            last[e] = k
    ids = eq["id"].astype(int)
    tbl = pd.DataFrame({
        "장비": ["■ " + n if d <= 0 else "　" * (d - 1) + "└ " + n for n, d in zip(eq["name"], eq["depth"])],
        f"{year}년 횟수": [cnt.get(i, 0) for i in ids],
        f"{year}년 비용(천원)": [cost.get(i, 0) for i in ids],
        "최근 수리내용": [last.get(i, "") for i in ids],
    })
    st.dataframe(tbl, hide_index=True, width="stretch", height=min(700, 38 + 35 * (len(tbl) + 1)),
                 column_config={f"{year}년 비용(천원)": st.column_config.NumberColumn(format="localized")})
    st.caption(f"전체 {len(tbl)}대 · {year}년 유지보수 장비 {sum(1 for i in ids if i in cnt)}대")


def render() -> None:
    page_header("유지보수", "장비")
    st.markdown(CSS, unsafe_allow_html=True)
    msg = st.session_state.pop("maint_saved", None)
    if msg:
        st.toast(msg, icon=":material/check_circle:")

    df = db.load_maint()
    eq = db.load_equipment()
    label_of = dict(zip(eq["id"].astype(int), eq["label"]))
    id_of = {v: k for k, v in label_of.items()}

    this_year = dt.date.today().year
    years = sorted({int(y) for y in df["year"].dropna()} | {this_year}, reverse=True)
    with st.container(horizontal=True, vertical_alignment="center"):  # 기록/장비별은 오른쪽 끝 (표 끝과 맞춤)
        center = center_pick("maint_center")
        st.space("stretch")
        year = st.selectbox("연도", years, index=years.index(this_year), key="maint_year",
                            label_visibility="collapsed", format_func=lambda y: f"{y}년", width=130)
        mode = st.segmented_control("보기", ["기록", "장비별"], default="기록", key="maint_mode",
                                    label_visibility="collapsed") or "기록"
    _summary(df, year)
    if mode == "장비별":
        _by_equipment(df, eq, center, year)
        return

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
    with st.container(key="mt_tools", horizontal=True, vertical_alignment="center"):
        st.space("stretch")
        q = st.text_input("검색", placeholder="장비·고장·수리내용·업체로 찾기", key="maint_q",
                          label_visibility="collapsed", icon=":material/search:", width=300)
        add_at = st.container(key="mt_add", width="content")
        cur = df[df["year"] == year]  # 2026-12-10 사용자: 그 해 기록 전부 (무상·진행 중 포함)
        st.download_button(
            "엑셀로 내려받기", lambda cur=cur: maint_export.to_excel(cur.sort_values("id"), db.load_equipment(full=True), db.load_staff()),
            file_name=f"{year} 유지보수 현황.xlsx", mime=XLSX, icon=":material/download:", key="maint_xlsx",
            help=f"{year}년 기록 {len(cur)}건을 기관 '유지보수 현황' 엑셀 양식 그대로 내려받기",
            disabled=cur.empty, width=168)

    mask = view["연도"] == year
    if q:
        hay = view[TEXT].fillna("").astype(str).agg(" ".join, axis=1)
        mask &= hay.str.contains(q, case=False, regex=False)
    if center:
        cen = db.equip_centers(eq)
        mask &= in_center(pd.Series([cen.get(id_of.get(e)) or "" for e in view["장비"]], index=view.index), center)
    mask = mask.fillna(False)

    staff = db.staff_names(include=list(df["staff"]))
    equip_opts = list(label_of.values()) + sorted({v for v in view["장비"].dropna() if v and v not in id_of})
    purposes = sorted({p for p in df["purpose"] if p})
    edit_at = st.container()  # 2026-12-10 사용자: 입력 칸은 기록 표 위에
    action, out, gone = pick_table(
        view, "maint_tbl", table="maint", mask=mask, name_col="장비", add_label="기록 추가", add_at=add_at, edit_at=edit_at,
        column_order=SHOW,
        column_config={
            "연도": st.column_config.NumberColumn(min_value=2000, max_value=2100, step=1, format="%d", default=year,
                                                width=70, help="비우면 수리일(없으면 고장일)의 해"),
            "장비": st.column_config.SelectboxColumn(options=equip_opts, width=250),
            "세부장비": st.column_config.TextColumn(width=120, help="예: 양극코터, 칠러(시설)"),
            "고장일": st.column_config.DateColumn(format="YY.MM.DD", width=82),
            "고장내용": st.column_config.TextColumn(width=190),
            "수리일": st.column_config.DateColumn(format="YY.MM.DD", width=82),
            "수리내용": st.column_config.TextColumn(width=190, help="기관 엑셀의 '유지보수 유형' 칸으로 나가요"),
            "수리업체": st.column_config.TextColumn(width=100),
            "비용(천원)": st.column_config.NumberColumn(min_value=0, step=1, format="localized", width=88),
            "완료": st.column_config.SelectboxColumn(options=db.MAINT_DONE, width=82),
            "담당자": st.column_config.SelectboxColumn(options=staff, width=72, help="비우면 장비 목록의 담당자"),
            "구입용도": st.column_config.TextColumn(width=150, help="비우면 그 장비의 지난 구입용도"
                                                  + (f" (예: {', '.join(purposes[:3])})" if purposes else "")),
            "기안문": st.column_config.TextColumn(width=170, help="예: 차세대에너지센터-1890"),
            "비고": st.column_config.TextColumn(width=180),
        })
    if action:
        o = out.rename(columns={v: k for k, v in COLS.items()})
        o["equip_id"] = [id_of.get(e) if isinstance(e, str) else None for e in o["equip"]]
        o["equip_ref"] = o["equip"]
        db.save_maint(o.drop(columns=["equip"]))
        pick_done("maint_tbl")
        st.session_state.maint_saved = f"{len(gone)}건 삭제했어요." if gone else "저장했어요."
        st.rerun()
