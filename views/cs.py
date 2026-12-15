"""장비 정보 › CS활동: 업체 문의·방문·기술지원 같은 고객지원 활동을 카드나 표로 기록합니다.

- 카드: 누르면 오른쪽 입력 카드가 열려 고치기·복사·삭제.
- 표: 엑셀처럼 칸을 바로 고치고, 여러 줄 붙여넣기·행 추가·삭제 체크 후 한 번에 저장.
"""
import datetime as dt
import html

import pandas as pd
import streamlit as st

from core import cs, db
from ui_style import empty_state, page_header
from views.common import pin_table, unpin

E = html.escape
WD = "월화수목금토일"

CSS = """<style>
/* 2026-12-10 사용자: 숫자는 제목 줄 오른쪽에 작게 — 2026년 · CS 활동 n건 · 교육/투어 n건 (n명) */
.cs-pills {display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end;}
.cs-pill {background: var(--panel); border: 1px solid var(--line); border-radius: 999px; padding: 6px 14px;
  font-size: .86rem; font-weight: 600; color: #55514A; white-space: nowrap;}
.cs-pill b {font-weight: 800; color: var(--ink); font-variant-numeric: tabular-nums;}
.cs-pill.y {background: #F2EFE9; font-weight: 800; color: var(--ink);}
.cs-pill.c b {color: #2E7FB0;} .cs-pill.e b {color: #B9761A;}
.cs-pill.c, .cs-pill.e {min-width: 176px; text-align: center;}  /* 두 알약 같은 크기 */
@media (max-width: 640px) {.cs-pill {padding: 4px 9px; font-size: .74rem;}}
.st-key-cs_tools {align-items: center; gap: .5rem; flex-wrap: wrap;}
.st-key-cs_tools [data-testid="stButtonGroup"] button {border-radius: 999px !important; height: 34px; min-height: 0;
  padding: 0 14px; background: var(--panel); border: 1px solid var(--line) !important;}
.st-key-cs_tools [data-testid="stButtonGroup"] button p {font-size: .84rem; font-weight: 600; color: #55514A;}
.st-key-cs_tools [data-testid="stButtonGroup"] button[aria-checked="true"] p {color: #fff !important;}
.st-key-cs_tools [data-testid="stButtonGroup"] button {height: 40px; padding: 0 22px; min-width: 76px;}
.st-key-cs_tools [data-testid="stButtonGroup"] button p {font-size: .95rem; font-weight: 700;}
.st-key-cs_tools .st-key-cs_xlsx button {height: 40px; border-radius: 12px; font-weight: 700;}
.st-key-cs_tools .st-key-cs_new button {height: 40px; background: var(--accent); color: #fff; border: none; border-radius: 12px;
  font-weight: 700; box-shadow: 0 3px 10px rgba(217, 119, 87, .25);}
.st-key-cs_tools .st-key-cs_new button p {color: #fff; font-weight: 700;}
/* 2026-12-10 사용자: 카드 대신 엑셀처럼 표, 입력 칸은 '추가'를 누를 때만 (창) */
.st-key-cs_panel {gap: .5rem;}
.st-key-cs_top {flex-wrap: wrap; row-gap: 6px;}
.st-key-cs_save button {height: 40px !important; border-radius: 13px; font-weight: 800; box-shadow: 0 4px 12px rgba(217,119,87, .3); border: none;}
/* 제목 줄: 왼쪽 제목, 오른쪽 연도·숫자 — 밑줄은 줄 전체에 */
.st-key-cs_head {border-bottom: 1px solid #DCD8CE; margin-bottom: 18px;}
.st-key-cs_head .ph2 {border-bottom: none; margin-bottom: 0;}
.st-key-cs_head {position: relative;}
/* 찾기 · 실적 등록 · 엑셀 사이 숨 쉴 틈 (사용자 2026-12-10) */
.st-key-cs_tools .st-key-cs_new, .st-key-cs_tools .st-key-cs_xlsx {margin-left: 12px;}
.st-key-cs_head .ph2::after {display: none;}
.st-key-cs_head::after {content: ''; position: absolute; left: 0; bottom: -1px; width: 120px; height: 2px;
  border-radius: 2px; background: linear-gradient(90deg, #C9963F, transparent);}
.st-key-cs_head [data-testid="stMarkdownContainer"] {margin-bottom: 0;}
.st-key-cs_head [data-testid="stMarkdownContainer"] p {margin: 0;}
.st-key-cs_head .cs-pill {line-height: 22px;}
.st-key-cs_head [data-testid="stElementContainer"]:has(.cs-pills) {width: auto !important;}
/* 입력 창 맨 위: 구분 · 파트 · 센터를 연한 띠 하나에 */
.st-key-cs_top {background: #F6F3EE; border-radius: 14px; padding: 7px 10px; margin-top: -1.6rem; flex-wrap: wrap;}
.st-key-cs_top [data-testid="stElementContainer"]:has(.cs-sep) {width: auto !important;}
.cs-sep {display: block; width: 1px; height: 22px; background: #DDD6CA;}
.st-key-cs_top [data-baseweb="select"] > div {background: var(--panel) !important; min-height: 34px;}
.st-key-cs_panel [data-baseweb="input"], .st-key-cs_panel [data-baseweb="select"] > div {min-height: 38px;}
.st-key-cs_panel [data-baseweb="input"] input {padding-top: 7px; padding-bottom: 7px;}
.st-key-cs_panel [data-testid="stWidgetLabel"] {margin-bottom: 0; min-height: 0;}
.st-key-cs_panel [data-testid="stWidgetLabel"] p {font-size: .8rem; font-weight: 700; color: #55514A;}
.st-key-cs_panel [data-baseweb="select"] > div, .st-key-cs_panel [data-baseweb="input"], .st-key-cs_panel [data-baseweb="textarea"] {
  background: #F2EFE9 !important; border: 1.5px solid transparent !important; border-radius: 11px !important;}
.st-key-cs_panel [data-baseweb="input"] > div, .st-key-cs_panel [data-baseweb="input"] input,
.st-key-cs_panel [data-baseweb="textarea"] > div, .st-key-cs_panel textarea {background: transparent !important;}
.st-key-cs_panel [data-baseweb="select"] > div:focus-within, .st-key-cs_panel [data-baseweb="input"]:focus-within,
.st-key-cs_panel [data-baseweb="textarea"]:focus-within {border-color: var(--accent) !important; background: var(--panel) !important;}
.st-key-cs_panel [data-testid="stButtonGroup"] button {border-radius: 999px !important; padding: 2px 12px; min-height: 0; height: 31px;
}
.st-key-cs_panel [data-testid="stButtonGroup"] button p {font-size: .8rem; font-weight: 600; color: #55514A;}
.st-key-cs_panel [data-testid="stButtonGroup"] button[aria-checked="true"] {background: var(--accent) !important;}
.st-key-cs_panel [data-testid="stButtonGroup"] button[aria-checked="true"] p {color: #fff !important;}
.st-key-cs_btns {margin-top: .4rem;}
.st-key-cs_btns > div {width: auto !important;}
.st-key-cs_btns .st-key-cs_save {flex: 1 1 auto; width: auto !important;}
.st-key-cs_save button {height: 44px; border-radius: 13px; font-weight: 800; border: none; box-shadow: 0 4px 12px rgba(217, 119, 87, .25);}
.st-key-cs_copy button {height: 44px; border-radius: 13px; border: none; background: #F2EFE9; color: #55514A;}
.st-key-cs_del button, .st-key-cs_delok button {height: 44px; border-radius: 13px; color: #C84B31; background: #FBEAE5; border: none;}
.cs-ask {font-size: .85rem; font-weight: 700; color: #C84B31; background: #FBEAE5; border-radius: 12px; padding: 10px 12px;}
</style>"""


def _stats_html(df: pd.DataFrame, year: int) -> str:
    s = cs.stats(df, year=year)
    return (f'<div class="cs-pills"><span class="cs-pill c">CS 활동 <b>{s["ask"]:,}</b>건</span>'
            f'<span class="cs-pill e">교육/투어 <b>{s["edu"]:,}</b>건 ({s["people"]:,}명)</span></div>')


def _years(df: pd.DataFrame) -> list[int]:
    """기록 있는 해 + 올해 (12월에는 다음 해도 미리)."""
    today = dt.date.today()
    ys = {int(y) for y in df["date"].dt.year.dropna()} | {today.year}
    if today.month == 12:
        ys.add(today.year + 1)
    return sorted(ys, reverse=True)


PARTS = ["제조파트", "시험파트"]


def _part(use: str) -> str:
    """장비용도로 파트 구분 (모르는 장비는 "" = 두 파트 모두에 보임)."""
    u = str(use or "").strip()
    return "제조파트" if u in ("생산", "제조") else "시험파트" if u in ("시험", "분석", "계측") else ""


def _open(rid: str) -> None:
    st.session_state.cs_open = rid
    st.session_state.pop("cs_delask", None)
    st.session_state.cs_ver = st.session_state.get("cs_ver", 0) + 1


def _close() -> None:
    st.session_state.pop("cs_open", None)
    st.session_state.pop("cs_prefill", None)
    st.session_state.pop("cs_delask", None)


def _new(prefill: dict | None = None) -> None:
    _open("new")
    if prefill:
        st.session_state.cs_prefill = prefill
    else:
        st.session_state.pop("cs_prefill", None)


def _filter(df: pd.DataFrame, q: str, label_of: dict) -> pd.DataFrame:
    if q:
        hay = (df["title"] + " " + df["company"] + " " + df["contact"] + " " + df["staff"] + " " + df["content"]
               + " " + df["phone"] + " " + df["email"]
               + " " + df["equip_list"].map(lambda ids: " ".join(label_of.get(i, "") for i in ids)))
        df = df[hay.str.contains(q, case=False, regex=False)]
    return df


def _grid(view: pd.DataFrame, label_of: dict) -> None:
    """엑셀처럼 모든 칸이 보이는 표. 줄을 누르면 고치기 창이 열려요."""
    if view.empty:
        empty_state("아직 기록이 없어요", "'실적 등록'를 눌러 첫 기록을 남겨 보세요.", "🤝")
        return
    t = pd.DataFrame({
        "구분": view["category"],
        "날짜": [cs._period(a, b) for a, b in zip(view["date"], view["end_date"])],
        "기관·업체": view["company"], "제목": view["title"],
        "인원": view["people_n"].map(lambda n: str(n) if n else ""),
        "업체 담당자": view["contact"], "연락처": view["phone"], "이메일": view["email"], "TP담당자": view["staff"],
        "관련 장비": view["equip_list"].map(lambda ids: ", ".join(label_of[i] for i in ids if i in label_of)),
        "내용": view["content"],
    }).reset_index(drop=True)
    ids = list(view["id"].astype(str))
    ver = st.session_state.get("cs_tv", 0)
    styled = t.style.set_properties(**{"text-align": "center"}).map(
        lambda v: "color: #B9761A; font-weight: 700" if v == "교육/투어" else "color: #2E7FB0; font-weight: 700",
        subset=["구분"])
    # 견적서 발급대장처럼 표가 화면 아래까지 (줄이 적으면 줄 수만큼)
    full = 38 + 35 * (len(t) + 1)
    st.html(f"""<style>
.st-key-cs_box {{ flex: none !important; height: min({full}px, max(420px, calc(100dvh - 17rem))) !important; }}
.st-key-cs_box > [data-testid="stElementContainer"] {{ flex: 1 1 0; min-height: 0; }}
.st-key-cs_box [data-testid="stFullScreenFrame"], .st-key-cs_box [data-testid="stDataFrame"] {{
  height: 100% !important; display: block; }}
</style>""")
    c = {k: st.column_config.TextColumn(width=w) for k, w in (
        # 2026-12-11 사용자: 넓은 화면에서 옆으로 밀지 않아도 끝 열까지 보이게 (글이 길면 … 로, 누르면 전체)
        ("구분", 70), ("날짜", 140), ("기관·업체", 150), ("제목", 210), ("업체 담당자", 90),
        ("연락처", 110), ("이메일", 140), ("TP담당자", 70), ("관련 장비", 140), ("내용", 140))}
    c["인원"] = st.column_config.TextColumn(width=50)
    ev = st.container(key="cs_box").dataframe(
        styled, hide_index=True, width="stretch", height="stretch", on_select="rerun", selection_mode="single-cell",
        key=f"cs_tbl_{ver}", column_config=c)
    cells = (ev.selection or {}).get("cells") or [] if ev else []
    if cells:
        row = cells[0][0] if isinstance(cells[0], (list, tuple)) else cells[0].get("row")
        st.session_state.cs_tv = ver + 1  # 창을 닫은 뒤 같은 줄을 다시 눌러도 열리게
        if row is not None and 0 <= int(row) < len(ids):
            _open(ids[int(row)])


# ── 표 보기 (엑셀처럼) ─────────────────────────────────────────

TCOLS = {"date": "활동일", "title": "제목", "company": "업체", "contact": "업체 담당자", "staff": "TP담당자",
         "equip": "관련 장비", "content": "내용"}


def _table(view: pd.DataFrame, label_of: dict, id_of: dict, companies: list[str], staff: list[str]) -> None:
    t = pd.DataFrame({
        "삭제": False, "활동일": view["date"].dt.date, "제목": view["title"],
        "업체": view["company"], "업체 담당자": view["contact"], "TP담당자": view["staff"],
        "관련 장비": view["equip_list"].map(lambda ids: [label_of[i] for i in ids if i in label_of]),
        "내용": view["content"],
    })
    t.insert(0, "_id", list(view["id"].astype(str)))
    t = t.reset_index(drop=True)
    t = t.astype({c: "string" for c in ("제목", "업체 담당자", "내용")})
    t, _ = pin_table("cs_editor", t)  # 고치는 중에 다른 분이 저장해도 내 칸이 엉뚱한 줄로 가지 않게 (저장은 ID로)
    comp_opts = companies + sorted({c for c in view["company"] if c and c not in companies})
    staff_opts = staff + sorted({s for s in view["staff"] if s and s not in staff})
    edited = st.data_editor(
        t, key="cs_editor", num_rows="dynamic", hide_index=True, width="stretch", column_order=[c for c in t.columns if c != "_id"],
        height=min(640, 40 + 35 * (len(t) + 2)),
        column_config={
            "삭제": st.column_config.CheckboxColumn(width="small", default=False, help="지울 행에 체크한 뒤 저장"),
            "활동일": st.column_config.DateColumn(format="YYYY-MM-DD", required=True, default=dt.date.today()),
            "제목": st.column_config.TextColumn(width="medium"),
            "업체": st.column_config.SelectboxColumn(options=comp_opts, width="medium"),
            "TP담당자": st.column_config.SelectboxColumn(options=staff_opts),
            "관련 장비": st.column_config.MultiselectColumn(options=list(id_of), width="medium"),
            "내용": st.column_config.TextColumn(width="large"),
        },
    )

    def rec(row) -> dict:
        return {"date": row["활동일"], "title": row["제목"], "company": row["업체"],
                "contact": row["업체 담당자"], "staff": row["TP담당자"],
                "equip_ids": [id_of[x] for x in (row["관련 장비"] or []) if x in id_of],
                "content": row["내용"]}

    def same(a, b) -> bool:
        def norm(v):
            if isinstance(v, (list, tuple)) or hasattr(v, "tolist"):
                return ",".join(map(str, list(v)))
            return db.to_str(v)
        return all(norm(a[c]) == norm(b[c]) for c in t.columns if c not in ("삭제", "_id"))

    orig = t.set_index("_id")
    known = set(orig.index)
    dels, ups, adds, kept = [], {}, [], set()
    for row in edited.to_dict("records"):  # 새 행은 _id 가 비어 있음
        rid = db.to_str(row.get("_id")) or None
        rid = rid if rid in known else None
        if rid:
            kept.add(rid)
        if bool(row.get("삭제")):
            if rid:
                dels.append(rid)
        elif rid:
            if not same(row, orig.loc[rid]):
                ups[rid] = rec(row)
        elif any(db.to_str(row.get(c)) for c in ("제목", "내용", "업체")):
            adds.append(rec(row))
    dels += [i for i in known if i not in kept]  # 행 머리에서 지운 행
    n = len(ups) + len(adds) + len(dels)
    c1, c2 = st.columns([1, 3], vertical_alignment="center")
    if c1.button("변경 내용 저장", type="primary", icon=":material/save:", disabled=not n, width="stretch", key="cs_tsave"):
        errors = [f"[{r['date'] or '날짜 없음'} {db.to_str(r['title'])[:12]}] {e}" for r in list(ups.values()) + adds
                  for e in cs.check(r)]
        if errors:
            for e in errors:
                st.error(e)
        else:
            db.precheck(cs.T, ups, dels, clean=cs._clean)  # 일부만 저장되는 일이 없게 먼저 확인
            with db.undo_group(f"CS·교육 활동 표 저장 (추가 {len(adds)} · 수정 {len(ups)} · 삭제 {len(dels)})"):
                cs.insert(adds)
                cs.update(ups)
                cs.delete(dels)
            st.session_state.pop("cs_editor", None)
            unpin("cs_editor")
            st.rerun()
    if n:
        c2.caption(f"추가 {len(adds)} · 수정 {len(ups)} · 삭제 {len(dels)} 저장 대기"
                   + (" · 지운 것은 '되돌리기'나 휴지통에서 살릴 수 있어요" if dels else ""))


# ── 입력 카드 ────────────────────────────────────────────────

def _panel(df: pd.DataFrame, label_of: dict, id_of: dict, companies: list[str], staff: list[str],
           part_of: dict) -> None:
    rid = st.session_state.get("cs_open") or "new"  # 아무것도 안 열었으면 바로 새 기록 칸 (2026-11-10)
    cur = None
    if rid != "new":
        hit = df[df["id"] == rid]
        if hit.empty:
            _close()
            st.rerun()
        cur = hit.iloc[0].to_dict()
    pre = cur or st.session_state.get("cs_prefill") or {}
    k = f"{rid}_{st.session_state.get('cs_ver', 0)}"
    if cur is not None:  # 연 순간의 값을 기억 (2026-11-24 동시에 고치기)
        db.opened(cs.T, [rid], k)
    d0 = pre.get("date")
    d0 = d0.date() if isinstance(d0, pd.Timestamp) and pd.notna(d0) else (d0 if isinstance(d0, dt.date) else dt.date.today())
    with st.container(key="cs_form"):
        cat0 = pre.get("category") if pre.get("category") in cs.CATS else cs.CATS[0]
        part0 = pre.get("kind") if pre.get("kind") in PARTS else None
        cen0 = pre.get("center") if pre.get("center") in db.CENTERS else None
        # 2026-12-10 사용자: ① CS·교육/투어 ② 제조·시험파트 ③ 센터 — 한 줄로 묶어 입력 칸 바로 위에
        with st.container(key="cs_top", horizontal=True, gap="small", vertical_alignment="center"):
            v_cat = st.segmented_control("구분", cs.CATS, default=cat0, key=f"cs_g_{k}",
                                         label_visibility="collapsed") or cat0
            st.markdown('<span class="cs-sep"></span>', unsafe_allow_html=True)
            v_part = st.segmented_control("파트", PARTS, default=part0, key=f"cs_p_{k}", label_visibility="collapsed")
            st.markdown('<span class="cs-sep"></span>', unsafe_allow_html=True)
            v_cen = st.selectbox("센터", db.CENTERS, index=db.CENTERS.index(cen0) if cen0 else None,
                                 placeholder="센터 선택", key=f"cs_cen_{k}", label_visibility="collapsed", width=230)
        edu = v_cat == "교육/투어"
        v_end, v_people = None, None
        ks, ke = f"cs_d_{k}", f"cs_de_{k}"
        st.session_state.setdefault(ks, d0)
        if edu:  # 교육은 여러 날·인원 (엑셀 '교육/투어' 표와 같은 칸)
            st.session_state.setdefault(ke, db.to_date(pre.get("end_date")) or st.session_state[ks])

            def same_day(ks=ks, ke=ke):  # 대부분 하루라서 시작일을 고르면 끝나는 날도 같은 날로
                st.session_state[ke] = st.session_state[ks]

            c1, c2, c3 = st.columns([1.15, 1.15, .8])
            v_date = c1.date_input("시작일", format="YYYY-MM-DD", key=ks, on_change=same_day)
            v_end = c2.date_input("끝나는 날", format="YYYY-MM-DD", key=ke, help="여러 날일 때만 바꾸세요")
            p0 = int(db.to_num(pre.get("people"), 0) or 0)
            v_people = c3.number_input("인원", min_value=0, step=1, value=p0 or None, placeholder="명",
                                       key=f"cs_n_{k}")
            c_title = st
        else:  # CS: 활동일 옆에 제목
            c1, c_title = st.columns([1.4, 2])
            v_date = c1.date_input("활동일", format="YYYY-MM-DD", key=ks)
        v_title = c_title.text_input("제목", pre.get("title", ""), key=f"cs_t_{k}",
                                     placeholder="예: 배터리 제조 현장 방문 투어" if edu else "예: 충방전기 장기 시험 일정 문의")
        comp0 = pre.get("company") or None
        opts = companies + ([comp0] if comp0 and comp0 not in companies else [])
        c1, c2 = st.columns(2)  # 기관·업체는 반 칸 (2026-12-10 너무 큼)
        v_comp = c1.selectbox("기관·업체", opts, index=opts.index(comp0) if comp0 in opts else None,
                              placeholder="찾기 · 없으면 그냥 쓰기", accept_new_options=True, key=f"cs_c_{k}")
        v_contact = c2.text_input("업체 담당자", pre.get("contact", ""), placeholder="예: 김OO 과장", key=f"cs_ct_{k}")
        c1, c2 = st.columns(2)
        v_phone = c1.text_input("연락처", pre.get("phone", ""), placeholder="010-0000-0000", key=f"cs_ph_{k}")
        v_email = c2.text_input("이메일", pre.get("email", ""), key=f"cs_em_{k}")
        staff0 = pre.get("staff") or st.session_state.get("me") or None
        sopts = staff + ([staff0] if staff0 and staff0 not in staff else [])
        eq0 = [label_of[i] for i in (pre.get("equip_list") or []) if i in label_of]
        eq_opts = [n for n, i in id_of.items() if not v_part or part_of.get(i) in (v_part, "")]
        eq_opts += [n for n in eq0 if n not in eq_opts]
        c1, c2 = st.columns([1, 1.6])  # TP담당자는 좁게, 관련 장비는 옆에
        v_staff = c1.selectbox("TP담당자", sopts, index=sopts.index(staff0) if staff0 in sopts else None,
                               placeholder="선택", key=f"cs_s_{k}")
        v_eq = c2.multiselect("관련 장비", eq_opts, default=eq0, placeholder="여러 대 골라도 돼요", key=f"cs_e_{k}")
        v_content = st.text_area("내용", pre.get("content", ""), height=72, key=f"cs_m_{k}")

        rec = {"date": v_date, "category": v_cat, "end_date": v_end, "people": v_people or "",
               "phone": v_phone, "email": v_email, "kind": v_part or "", "title": v_title, "company": v_comp or "", "contact": v_contact,
               "staff": v_staff or "", "equip_ids": [id_of[x] for x in v_eq], "content": v_content,
               "center": v_cen or ""}
        if st.session_state.get("cs_delask"):
            st.markdown('<div class="cs-ask">이 활동을 삭제할까요? 휴지통에서 다시 살릴 수 있어요.</div>',
                        unsafe_allow_html=True)
            with st.container(horizontal=True, gap="small", key="cs_btns"):
                if st.button("삭제", icon=":material/delete:", key="cs_delok", width="stretch"):
                    cs.delete([rid])
                    _close()
                    st.rerun()
                st.button("취소", key="cs_delno", width="stretch", on_click=lambda: st.session_state.pop("cs_delask", None))
            return
        with st.container(horizontal=True, gap="small", key="cs_btns"):
            save = st.button("저장" if cur is not None else "추가", icon=":material/check:", type="primary",
                             key="cs_save", width="stretch")
            if cur is not None:
                st.button("", icon=":material/content_copy:", key="cs_copy", help="이 내용으로 새 활동 만들기 (오늘 날짜)",
                          on_click=_new, args=({**cur, "date": dt.date.today(), "end_date": None},))
                st.button("", icon=":material/delete:", key="cs_del", help="삭제",
                          on_click=lambda: st.session_state.update(cs_delask=True))
        if save:
            errors = cs.check(rec)
            if errors:
                for e in errors:
                    st.error(e)
                return
            if cur is not None:
                cs.update({rid: rec})
            else:
                cs.insert([rec])
            _close()
            st.rerun()  # 창 닫힘


def render() -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    df = cs.load()
    # 2026-12-10 사용자: 연도를 고를 수 있게 (곧 2027년), 숫자 알약은 제목 줄 오른쪽에
    years = _years(df)
    with st.container(key="cs_head"):
        hl, hr = st.columns([1, 1.25], vertical_alignment="center")
        with hl:
            page_header("CS·교육 활동", "업체")
        with hr, st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center", gap="small"):
            # 2026-12-11 사용자: 연도는 다른 메뉴처럼 맨 오른쪽, 흰 바탕 (숫자 알약은 그 왼쪽)
            stats = st.empty()
            this = dt.date.today().year
            year = st.selectbox("연도", years, index=years.index(this), key="cs_year", label_visibility="collapsed",
                                format_func=lambda y: f"{y}년", width=130)
            stats.markdown(_stats_html(df, year), unsafe_allow_html=True)
    df = df[df["date"].dt.year == year]
    eq = db.load_equipment()
    label_of = dict(zip(eq["id"].astype(int), eq["label"]))
    id_of = {v: k for k, v in label_of.items()}
    part_of = dict(zip(eq["id"].astype(int), (_part(u) for u in eq.get("use", pd.Series([""] * len(eq))))))
    companies = list(db.load_companies()["name"])
    staff = db.staff_names()

    # 2026-12-10 사용자: 구분 버튼은 크게, 찾기 칸은 짧게, '입력하기'·'엑셀로 내려받기' 글자 버튼
    with st.container(key="cs_tools", horizontal=True, vertical_alignment="center"):
        n_cat = {"전체": len(df), **{c: int((df["category"] == c).sum()) for c in cs.CATS}}
        with st.container(key="cs_catbox", width="content"):  # 장비 사용 등록 구분 버튼처럼 색 점 + 건수
            cat = st.segmented_control("구분", ["전체"] + cs.CATS, default="전체", key="cs_cat",
                                       format_func=lambda c: f"{c} {n_cat.get(c, 0)}",
                                       label_visibility="collapsed") or "전체"
        from views.common import dot_pills
        dot_pills(".st-key-cs_catbox", [("#C2410C", "#FCE7DD"), ("#2C5470", "#E3EEF5"), ("#92400E", "#FEF3C7")])
        st.space("stretch")
        q = st.text_input("검색", placeholder="기관·업체·담당자·내용으로 찾기", key="cs_q", label_visibility="collapsed",
                          icon=":material/search:", width=300)
        view = _filter(df if cat == "전체" else df[df["category"] == cat], q.strip(), label_of)
        st.button("실적 등록", icon=":material/edit_square:", key="cs_new", on_click=_new, width=168)
        st.download_button("엑셀로 내려받기", lambda view=view: cs.to_excel(view),
                           file_name=f"CS·교육활동_{dt.date.today():%y%m%d}.xlsx", icon=":material/download:",
                           key="cs_xlsx", help="보이는 목록을 엑셀로 내려받기", disabled=view.empty, width=168)

    from views.common import LIST_CSS
    st.markdown(LIST_CSS, unsafe_allow_html=True)
    rid = st.session_state.get("cs_open")
    if not rid:
        with st.container(key="listcard_cs"):  # 표는 장비 사용 등록처럼 흰 둥근 판 안에
            _grid(view, label_of)
        return
    # 2026-12-15 사용자: 실적 등록·고치기는 가운데 창 대신 장비 사용 등록처럼 표 오른쪽 카드 (표는 왼쪽으로 줄어듦)
    from views.common import pick_card_head, pick_layout
    left, right = pick_layout()
    with left, st.container(key="listcard_cs"):
        _grid(view, label_of)
    with right, st.container(key="pk_panel"):
        if pick_card_head("실적 등록" if rid == "new" else "활동 고치기", "새로 입력" if rid == "new" else "선택한 활동 고치기"):
            _close()
            st.rerun()
        with st.container(key="pk_form"):
            _panel(df, label_of, id_of, companies, staff, part_of)
