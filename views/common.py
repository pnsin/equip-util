"""여러 화면이 함께 쓰는 기간 선택 위젯."""
import datetime as dt
import html

import pandas as pd
import streamlit as st

from core.calc import period_bounds

HALF = ["상반기", "하반기"]


LAST_ROW = None  # period_picker 가 만든 줄 (뒤에서 같은 줄에 위젯을 더 붙일 때)


def period_picker(key: str, kinds: list[str], default_kind: str, completed: bool = False,
                  years: list[int] | None = None, extra=None, align: str = "left",
                  date_width: int | str = 150, labels: bool = True,
                  default_ref: dt.date | None = None) -> tuple[dt.date, dt.date, str, str]:
    """기간 단위와 기간을 한 줄에 나란히 고르고 (시작일, 종료일, 이름, 단위)를 돌려줍니다.

    completed=True 면 기본값이 '직전에 끝난 기간'(예: 11월이면 3분기)입니다.
    align="right" 면 줄을 오른쪽 끝에 붙임 (2026-11-10). 같은 줄에 더 붙이려면 LAST_ROW 를 씀.
    date_width="stretch" 면 시작일·종료일 칸이 남는 폭을 나눠 가짐 (i-Tube 제출, 2026-12-10).
    labels=False 면 '기간 단위'·'연도' 같은 칸 이름을 숨김 (제목 줄 안에 둘 때, 2026-12-11 사용자).
    default_ref 를 주면 그 날이 든 분기를 기본으로 (직접 지정 = 그 분기 첫날~끝날, 월·분기·반기·연도 그 날 기준).
    """
    global LAST_ROW
    today = dt.date.today()
    lv = "visible" if labels else "collapsed"
    row = st.container(horizontal=True, horizontal_alignment=align, vertical_alignment="bottom" if labels else "center",
                       gap="small", key=f"{key}_pp")
    LAST_ROW = row
    # 2026-12-11 사용자: 기간 단위 버튼(직접 지정·월·분기·반기·연)은 모두 같은 너비 (가장 긴 '직접 지정'에 맞춤)
    # 2026-12-17 사용자: 모양은 장비 정보 센터 버튼과 같게 (soft_pills)
    # 2026-12-17 사용자: 글자 색 + 앞 점도 다른 알약처럼 (버튼마다 다른 색)
    bw = 98 if "직접 지정" in kinds else 70
    soft_pills(f".st-key-{key}_kind", [PERIOD_COLORS.get(k, PLAIN) for k in kinds], width=bw)
    pw = min(bw, 66) if len(kinds) > 4 else bw  # 휴대폰: 다섯 개가 한 줄에 (글자 조금 작게, 좌우 여백 없이)
    k3 = f".st-key-{key}_kind" * 3
    st.html(f"<style>@media (max-width:640px){{{k3} [data-testid='stButtonGroup'] button{{width:{pw}px !important;"
            f"min-width:{pw}px !important;padding:0 !important}} {k3} [data-testid='stButtonGroup'] button p"
            f"{{font-size:.72rem !important;letter-spacing:-.02em !important}} {k3} [data-testid='stButtonGroup'] button p::before"
            f"{{margin-right:.22em !important}}}}</style>")
    with row:
        kind = st.segmented_control("기간 단위", kinds, default=default_kind, key=f"{key}_kind", label_visibility=lv) or default_kind
        if extra:
            extra()
        ref = default_ref or today
        if completed and kind in ("월", "분기", "반기"):
            ref = period_bounds(kind, today)[0] - dt.timedelta(days=1)

        if kind == "직접 지정":  # 시작일과 종료일을 따로 고름 (기본: 이번 달 1일 ~ 오늘)
            s0, e0 = (period_bounds("분기", default_ref)[:2] if default_ref else (today.replace(day=1), today))
            s = st.date_input("시작일", value=s0, format="YYYY-MM-DD", key=f"{key}_from", width=date_width, label_visibility=lv)
            e = st.date_input("종료일", value=e0, format="YYYY-MM-DD", key=f"{key}_to", width=date_width, label_visibility=lv)
            s, e = s or s0, e or e0
            if e < s:
                s, e = e, s
            return s, e, f"{s:%Y-%m-%d} ~ {e:%Y-%m-%d}", kind
        if kind == "주":
            d = st.date_input("기준일", value=today, format="YYYY-MM-DD", key=f"{key}_week", width=150, label_visibility=lv,
                              help="고른 날이 속한 주(월~일)를 봅니다.")
            s, e, label = period_bounds("주", d)
            return s, e, label, kind

        years = sorted(set((years or []) + [today.year, ref.year]), reverse=True)
        year = st.selectbox("연도", years, index=years.index(ref.year), key=f"{key}_year",
                            format_func=lambda v: f"{v}년", width=130, label_visibility=lv)
        if kind == "월":
            m = st.selectbox("월", list(range(1, 13)), index=ref.month - 1, format_func=lambda v: f"{v}월",
                             key=f"{key}_month", width=110, label_visibility=lv)
            d = dt.date(year, m, 1)
        elif kind == "분기":
            q = st.selectbox("분기", [1, 2, 3, 4], index=(ref.month - 1) // 3, format_func=lambda v: f"{v}분기",
                             key=f"{key}_q", width=110, label_visibility=lv)
            d = dt.date(year, (q - 1) * 3 + 1, 1)
        elif kind == "반기":
            h = st.selectbox("반기", HALF, index=0 if ref.month <= 6 else 1, key=f"{key}_h", width=120, label_visibility=lv)
            d = dt.date(year, 1 if h == "상반기" else 7, 1)
        else:
            d = dt.date(year, 1, 1)
    s, e, label = period_bounds(kind, d)
    return s, e, label, kind


# ── 목록 표의 '삭제' 칸 ─────────────────────────────────────────

DEL = "삭제"


def with_delete_column(view):
    """표 맨 앞에 '삭제' 체크 칸을 붙입니다."""
    view = view.copy()
    view.insert(0, DEL, False)
    return view


def delete_config() -> dict:
    return {DEL: st.column_config.CheckboxColumn(DEL, width="small", default=False,
                                                 help="지울 행에 체크한 뒤 저장을 누르세요.")}


def split_deleted(edited, name_col: str):
    """(남길 행, 지울 행 이름 목록)."""
    mask = edited[DEL].fillna(False).astype(bool)
    names = [str(n) for n in edited.loc[mask, name_col] if str(n) not in ("", "None", "<NA>", "nan")]
    return edited[~mask].drop(columns=[DEL]), names


def confirm_delete(names: list[str], key: str, unit: str = "개") -> bool:
    """지울 행이 있으면 무엇이 지워지는지 한 줄로 알려 줍니다 (지운 것은 되돌리기·휴지통으로 살릴 수 있음)."""
    if names:
        shown = ", ".join(names[:5]) + (f" 외 {len(names) - 5}{unit}" if len(names) > 5 else "")
        st.caption(f"저장하면 {len(names)}{unit} 삭제: {shown} · 실수해도 '되돌리기'나 휴지통에서 살릴 수 있습니다.")
    return True


# ── 여러 사람이 같이 쓸 때: 내가 고치기 시작한 표를 붙잡아 두고, 저장할 때 남이 고친 것과 합침 ──────

def _has_edits(v) -> bool:
    return isinstance(v, dict) and any(v.get(x) for x in ("edited_rows", "added_rows", "deleted_rows"))


def pin_table(prefix: str, view: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame | None]:
    """고치는 중이면 처음 펼친 표를 그대로 돌려줌 (그사이 다른 사람이 저장해도 내 칸이 엉뚱한 줄로 가지 않게).

    돌려주는 값: (화면에 쓸 표, 다른 사람이 바꾼 최신 표 또는 None).
    """
    ss = st.session_state
    pk = f"_pin_{prefix}"
    busy = any(_has_edits(ss[k]) for k in list(ss.keys()) if str(k).startswith(prefix) and k != pk)
    if busy and pk in ss:
        base = ss[pk]
        same = base.shape == view.shape and base.astype(str).equals(view.astype(str))
        return base, (None if same else view)
    ss[pk] = view.copy()
    return view, None


def unpin(prefix: str) -> None:
    st.session_state.pop(f"_pin_{prefix}", None)


def merge_edits(base: pd.DataFrame, edited: pd.DataFrame, latest: pd.DataFrame, key: str = "id") -> pd.DataFrame:
    """내가 바꾼 줄만 최신 표에 얹습니다 (남이 그사이 고친·추가한 줄은 그대로 둠).

    - base: 내가 고치기 시작할 때 표, edited: 내가 고친 표, latest: 지금 시트의 표
    - 내가 지운 줄은 최신 표에서도 지우고, 내가 새로 넣은 줄(ID 없음)은 맨 뒤에 붙임
    """
    def k(v):
        n = pd.to_numeric(pd.Series([v]), errors="coerce").iloc[0]
        return None if pd.isna(n) else int(n)

    def norm(v):
        if v is None or v is pd.NA or (isinstance(v, float) and pd.isna(v)):
            return ""
        if isinstance(v, float) and v.is_integer():
            v = int(v)
        return str(v).strip()

    def row_s(r):
        return {c: norm(r.get(c)) for c in base.columns if c != key}

    b = {k(r[key]): r for r in base.to_dict("records") if k(r[key]) is not None}
    e_rows = edited.to_dict("records")
    e = {k(r[key]): r for r in e_rows if k(r[key]) is not None}
    out, seen = [], set()
    for r in latest.to_dict("records"):
        i = k(r[key])
        if i in b and i not in e:      # 내가 지운 줄
            continue
        if i in e and row_s(e[i]) != row_s(b.get(i, {})):  # 내가 고친 줄
            r = {**r, **e[i]}
        out.append(r)
        seen.add(i)
    out += [r for r in e_rows if k(r[key]) is None]  # 내가 새로 넣은 줄
    return pd.DataFrame(out, columns=list(edited.columns)).reset_index(drop=True)


# ── 검색해도 바로 고칠 수 있는 목록 표 ───────────────────────────

POS = "_pos"


CENTER_COLORS = ["#C2410C", "#1E4D3B", "#8A2E5A", "#4C3575", "#55514A"]  # 전체 · 세 센터 · 기타 (장비 사용 등록 구분 색과 같은 계열)
CENTER_BGS = ["#FCE7DD", "#E6F2EC", "#F6E3EC", "#EFEBF8", "#EEEBE5"]


def center_pick(key: str, counts: dict | None = None, unit: str = "대") -> str | None:
    """전체 / 센터 셋 중 고르기. 전체면 None.

    counts={센터이름|'전체'|'기타': 건수} 를 주면 장비 사용 등록 구분 버튼처럼 '● 이름 n' (색 점 + 건수, 2026-12-15 사용자).
    """
    from core import db
    # 2026-11-24 사용자: 버튼도 센터 정식 이름으로. 휴대폰에서는 줄이 엇갈리지 않게 같은 너비 2칸 격자 (전체는 한 줄 통째로) — CSS 는 ui_style.
    opts = ["전체"] + db.CENTERS + ["기타"]
    if counts is not None and not counts.get("기타"):  # 2026-12-17 사용자: 기타가 0이면 버튼 없앰
        opts = opts[:-1]
    with st.container(key=f"cpk_{key}", width="content"):
        # 2026-12-11 사용자: 버튼 크기 모두 같게 → 도구 줄에서는 정식 이름을 두 줄로 접어 한 줄 도구 줄 유지 (꺾는 자리 = 보이지 않는 공백)
        brk = {c: c.replace("안전성평가", "안전성\u200b평가").replace("지원센터", "\u200b지원센터") for c in db.CENTERS}

        def fmt(x):  # 2026-12-17 사용자: 건수를 붙일 때도 정식 이름, 두 줄은 예쁘지 않아 한 줄로 (예: ● 배터리제조검증지원센터 26)
            # 2026-12-17 사용자: 숫자 뒤 단위도 모든 화면 같게 (장비 = 대, 기록 = 건)
            return f"{x} {counts.get(x, 0)}{unit}" if counts is not None else brk.get(x, x)
        c = st.segmented_control("센터", opts, default="전체", key=key, format_func=fmt, label_visibility="collapsed")
    if counts is not None:  # 색 점 + 고른 버튼은 그 색 바탕 (장비 사용 등록 구분 버튼과 같은 모양)
        dot_pills(f".st-key-cpk_{key}", list(zip(CENTER_COLORS, CENTER_BGS)), equal=True)
    return None if c in (None, "전체") else c


ACCENT = ("#C2410C", "#FCE7DD")  # 고른 버튼 = 연한 살구 바탕 + 진한 주황 글자 (장비 정보 센터 버튼, 2026-12-17)
PLAIN = ("#55514A", "#FCE7DD")
# 기간 단위 버튼 색 (글자·점, 고른 바탕) — 앱 구분 색과 같은 계열
PERIOD_COLORS = {"직접 지정": ("#C2410C", "#FCE7DD"), "주": ("#55514A", "#EEEBE5"), "월": ("#1E4D3B", "#E6F2EC"),
                 "분기": ("#8A2E5A", "#F6E3EC"), "반기": ("#4C3575", "#EFEBF8"), "연": ("#2C5470", "#E3EEF5")}   # 색 구분이 없는 묶음: 글자는 차분한 회갈색, 고르면 살구 바탕 + 주황 글자


def soft_pills(scope: str, colors: list[tuple[str, str]] | None = None, dots: bool | None = None,
               width: int | None = None, phone_cols: int | None = None, keep: bool = False) -> None:
    """고르기 버튼 묶음 공통 모양 (2026-12-17 사용자: 모든 고르기 버튼을 장비 정보 센터 버튼처럼).

    테두리 없는 연한 살구빛 알약 · 고른 버튼은 그 색의 연한 바탕 + 진한 글자 · 한 줄 · 묶음 안 버튼은 모두 같은 너비.
    scope = 묶음을 감싼 키 클래스 (예 '.st-key-es_cat'). colors=[(글자색, 고른 바탕색)] 버튼 순서대로 → 색 점도 붙음.
    colors 가 없으면 모든 버튼이 PLAIN (점 없음, 고르면 ACCENT). width = 버튼 너비 고정(px),
    phone_cols = 휴대폰에서 같은 너비 n칸 격자. keep = 부분 새로고침(fragment)·창이 있는 화면에서도 모양이 안 사라지게
    (st.html 의 스타일은 부분 새로고침 때 지워짐).
    """
    dots = bool(colors) if dots is None else dots
    s = scope + scope  # 앱 전체 기본 알약 모양(ui_style)보다 앞서게
    btn = f"{s} [data-testid='stButtonGroup'] button"
    on = f"{btn}[aria-checked='true'], {btn}[kind*='Active']"
    css = (f"{btn} {{border: none !important; box-shadow: none !important; background: rgba(217,119,87,0.10) !important; "
           f"border-radius: 999px !important; min-height: 34px !important; height: 34px !important; padding: 0 10px !important; "
           f"justify-content: center; transition: background .12s;}} "
           f"{btn}:hover {{background: rgba(217,119,87,0.17) !important;}} "
           f"{btn} p {{font-weight: 700 !important; font-size: .82rem !important; white-space: nowrap !important; "
           f"line-height: 1.2 !important; letter-spacing: 0 !important; color: {PLAIN[0]} !important; opacity: .8;}} "
           f"{on} {{background: {ACCENT[1]} !important;}} "
           f"{btn}[aria-checked='true'] p, {btn}[kind*='Active'] p {{color: {ACCENT[0]} !important; opacity: 1;}} ")
    if width:
        css += f"{btn} {{width: {width}px !important; min-width: {width}px !important;}} "
    for i, (fg, bg) in enumerate(colors or [], start=1):
        b = f"{btn}:nth-of-type({i})"
        css += (f"{b} p {{color: {fg} !important;}} "
                f"{b}[aria-checked='true'], {b}[kind*='Active'] {{background: {bg} !important;}} "
                f"{b}[aria-checked='true'] p, {b}[kind*='Active'] p {{color: {fg} !important;}} ")
        if dots:
            css += (f"{b} p::before {{content: ''; display: inline-block; width: .55em; height: .55em; border-radius: 50%; "
                    f"background: {fg}; margin-right: .38em; vertical-align: .05em;}} ")
    if phone_cols:
        g = f"{s} [data-testid='stButtonGroup'] > div"
        css += (f"@media (max-width: 640px) {{{s}, {s} [data-testid='stElementContainer'], {s} [data-testid='stButtonGroup'] "
                f"{{width: 100% !important; max-width: 100% !important; flex: 1 1 100% !important;}} "
                f"{g} {{display: grid !important; grid-template-columns: repeat({phone_cols}, minmax(0, 1fr)); gap: 5px !important; width: 100% !important;}} "
                f"{btn} {{width: 100% !important; min-width: 0 !important; padding: 0 4px !important; justify-content: center !important;}} "
                f"{btn} > div {{margin: 0 auto; justify-content: center;}}}} ")
    if keep:
        st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    else:
        st.html(f"<style>{css}</style>")


def soft_tabs(scope: str, width: int = 132, colors: list[tuple[str, str]] | None = None) -> None:
    """st.tabs 를 soft_pills 와 같은 알약으로 (밑줄·회색 선 없이, 모두 같은 너비). 탭 동작은 그대로."""
    s = scope + scope
    tl = f"{s} [role='tablist']"
    t = f"{tl} [role='tab']"
    st.html(f"<style>{tl} {{gap: 6px !important; border-bottom: none !important; margin-bottom: .6rem;}} "
            f"{s} .react-aria-SelectionIndicator, {s} [data-baseweb='tab-highlight'], {s} [data-baseweb='tab-border'] {{display: none !important;}} "
            f"{s} [data-testid='stTabs'] > div:first-child, {s} [role='tablist'] {{border: none !important; box-shadow: none !important;}} "
            f"{tl}::after, {tl}::before {{display: none !important;}} "
            f"{t} {{border-radius: 999px !important; background: rgba(217,119,87,0.10) !important; height: 34px !important; "
            f"width: {width}px; display: flex; align-items: center; justify-content: center; padding: 0 10px !important; border: none !important; "
            f"cursor: pointer; transition: background .12s;}} "
            f"{t}:hover {{background: rgba(217,119,87,0.17) !important;}} "
            f"{t} p {{font-weight: 700 !important; font-size: .82rem !important; color: {PLAIN[0]} !important; opacity: .8; white-space: nowrap;}} "
            f"{t}[aria-selected='true'] {{background: {ACCENT[1]} !important;}} "
            f"{t}[aria-selected='true'] p {{color: {ACCENT[0]} !important; opacity: 1;}} "
            f"@media (max-width: 640px) {{{tl} {{display: grid !important; grid-template-columns: 1fr 1fr;}} {t} {{width: 100%;}}}}"
            + "".join(  # 2026-12-17 사용자: 탭 글자도 다른 알약처럼 색 + 색 점
                f"{t}:nth-of-type({i}) p {{color: {fg} !important;}} {t}:nth-of-type({i})[aria-selected='true'] {{background: {bg} !important;}} "
                f"{t}:nth-of-type({i})[aria-selected='true'] p {{color: {fg} !important;}} "
                f"{t}:nth-of-type({i}) p::before {{content: ''; display: inline-block; width: .55em; height: .55em; border-radius: 50%; "
                f"background: {fg}; margin-right: .38em; vertical-align: .05em;}} "
                for i, (fg, bg) in enumerate(colors or [], start=1))
            + "</style>")


def dot_pills(scope: str, colors: list[tuple[str, str]], equal: bool = False) -> None:
    """색 점 + 건수 고르기 버튼 (장비 사용 등록 구분 · 센터 버튼). 모양은 soft_pills 와 같음.

    equal=True: 긴 이름(센터 정식 이름)도 한 줄 그대로, 버튼은 모두 가장 긴 이름에 맞춘 같은 너비 (2026-12-17 사용자).
    한 줄에 다 안 들어가는 폭에서는 글자가 아니라 버튼째 다음 줄로 (휴대폰은 한 줄에 하나씩).
    """
    soft_pills(scope, colors)
    if not equal:
        return
    g = f'{scope}{scope} [data-testid="stButtonGroup"] > div'
    # 모든 버튼 = 가장 긴 '● 배터리제조검증지원센터 nnn' 한 줄 너비 (190px). 줄 안에 다 안 들어가면 버튼째 다음 줄로, 휴대폰은 한 줄에 하나씩
    css = (f"{scope}, div:has(> {scope}), {scope} [data-testid='stElementContainer'], {scope} [data-testid='stButtonGroup'] "
           f"{{min-width: 0 !important; max-width: 100% !important; flex-shrink: 1 !important;}} "
           f"{g} {{display: flex !important; flex-wrap: wrap !important; gap: 6px !important; width: auto !important; max-width: 100% !important;}} "
           f"{g} > button {{flex: 0 0 190px !important; width: 190px !important; height: 36px !important; min-height: 36px !important; "
           f"padding: 0 8px !important; grid-column: auto !important;}} "
           f"{g} > button p {{white-space: nowrap !important; line-height: 1.2 !important; font-size: .8rem !important; letter-spacing: 0 !important;}} "
           f"@media (max-width: 640px) {{{g} > button {{flex: 1 1 100% !important; width: 100% !important; height: 34px !important; min-height: 34px !important;}} "
           f"{g} {{gap: 5px !important;}}}} ")
    st.html(f"<style>{css}</style>")


def center_counts(centers) -> dict:
    """센터 이름 목록(줄마다) → 버튼 건수 {'전체', 세 센터, '기타'}."""
    from core import db
    cs = [c or "" for c in centers]
    out = {"전체": len(cs), "기타": sum(1 for c in cs if c not in db.CENTERS)}
    out.update({c: cs.count(c) for c in db.CENTERS})
    return out


def in_center(cen, center: str):
    """센터 이름 시리즈 → 고른 센터인지. '기타' 는 세 센터 어디에도 없는 장비."""
    from core import db
    return ~cen.isin(db.CENTERS) if center == "기타" else cen.eq(center)


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def excel_box(key: str, df, heads: dict, sheet: str, apply, extra_sheet: tuple | None = None,
              levels: list[int] | None = None, money: tuple[str, ...] = (), finish=None,
              id_last: tuple[str, ...] = ()) -> None:
    """엑셀로 내려받기 → 고쳐서 올리기. apply(합친 목록) 은 오류 목록을 돌려줌.

    levels: 줄마다 0(주장비)/1…(세부장비) → 주장비 줄 강조·세부장비 들여쓰기. money: 쉼표 넣을 열.
    finish(bytes) → bytes: 요약 시트 같은 것을 더 붙일 때.
    """
    from core import sheet_io
    # 2026-11-19 '<목록> 내려받기&올리기' → 2026-12-11 '엑셀 받기·올리기' (모든 목록 같은 이름)
    # 2026-12-11 사용자: 모든 메뉴의 엑셀 버튼을 같은 이름·크기로 ('기록 추가' 옆 '엑셀로 내려받기'와 같은 162px)
    with st.container(key=f"tb_xl_{key}", width="content"), \
            st.popover("엑셀 받기·올리기", icon=":material/download:", width=162):
        def data(df=df, extra_sheet=extra_sheet):  # 엑셀 파일은 '엑셀 받기'를 누를 때만 만듦 (화면이 다시 그려질 때마다 만들지 않음)
            out = sheet_io.to_xlsx(df, heads, sheet, levels=levels, money=money, id_last=id_last)
            extras = extra_sheet if isinstance(extra_sheet, list) else [extra_sheet] if extra_sheet else []
            for name, frame in extras:  # 읽기용 참고 시트 (올려도 반영되지 않음), 준 순서대로
                out = sheet_io.add_sheet(out, name, frame, money=money)
            return finish(out) if finish else out
        # 2026-12-11 사용자: 안내 글 없이 같은 크기 버튼 두 개만 ('내려받기' · '올리기'). 올리기 글자는 ui_style CSS
        c1, c2 = st.container(key=f"xlb_{key}").columns(2, gap="small")
        with c1:
            st.download_button("내려받기", data, mime=XLSX,
                               file_name=f"{sheet}_목록_{dt.date.today():%y%m%d}.xlsx", icon=":material/download:",
                               key=f"{key}_dl", width="stretch")
        with c2:
            up = st.file_uploader("고친 엑셀 올리기", type=["xlsx"], key=f"{key}_up", label_visibility="collapsed")
        if up is None:
            return
        try:
            merged, n_add, n_upd, notes = sheet_io.merge(df, up.getvalue(), heads)
        except Exception as e:  # 다른 양식
            st.error(f"파일을 읽지 못했어요: {e}")
            return
        for n in notes:
            st.caption(n)
        if not (n_add or n_upd):
            st.caption("바뀐 내용이 없어요.")
            return
        if st.button(f"3. 반영하기 (수정 {n_upd} · 추가 {n_add})", type="primary", key=f"{key}_go", width="stretch"):
            errors = apply(merged)
            for e in errors or []:
                st.error(e)
            if not errors:
                st.session_state.pop(f"{key}_up", None)
                st.toast(f"엑셀 내용을 반영했어요 (수정 {n_upd} · 추가 {n_add})", icon=":material/check_circle:")
                st.rerun()


def search_box(key: str, placeholder: str, short: str = "", width: int | str = "stretch") -> str:
    """검색 칸. 휴대폰에서는 안내 글이 잘리지 않게 짧은 글(short)을 씀 (2026-11-20).
    2026-12-11 사용자: 도구 줄 안에 작게 (유지보수처럼 width=200, 넓은 안내 글은 short 로)."""
    import ui_style
    if short and (ui_style.is_phone() or width != "stretch"):
        placeholder = short
    return st.text_input("검색", placeholder=placeholder, key=key, label_visibility="collapsed",
                         icon=":material/search:", width=width)


def filtered_editor(view, mask, **kwargs):
    """검색에 맞는 행만 보여 주되 그대로 고칠 수 있는 표.

    돌려주는 값은 전체 목록(숨긴 행 + 고친 행 + 새 행)이며, 원래 순서를 지키고 새 행은 맨 뒤에 둡니다.
    view 에는 이미 '삭제' 칸이 있어야 합니다.
    """
    view = view.copy()
    view[POS] = range(len(view))
    order = kwargs.pop("column_order", None)
    shown = view if mask is None else view[mask].reset_index(drop=True)
    edited = st.data_editor(shown, column_order=order, **kwargs)
    full = edited if mask is None else pd.concat([view[~mask], edited])
    full = full.sort_values(POS, na_position="last", kind="stable").drop(columns=[POS])
    return full.reset_index(drop=True), len(edited)


# ── 다른 화면으로 바로 가기 (대시보드에서 누르면 장비 상세·수수료 입력) ─────────

PAGES: dict = {}  # app.py 가 채움: {"equip": st.Page, "records": st.Page, ...}
_CLICK_KEYS = ("dash_equip_chart", "dash_heat", "dash_equip_tbl", "dash_comp_chart")


def _leave() -> None:
    # 눌러 둔 그래프 선택이 남아 있으면 대시보드로 돌아왔을 때 또 넘어가므로 지움
    for k in _CLICK_KEYS:
        st.session_state.pop(k, None)


def go_equipment(equip_id: int) -> None:
    st.session_state.detail_equip = int(equip_id)
    _leave()
    if "equip" in PAGES:
        st.switch_page(PAGES["equip"])


def go_master_equipment(name: str) -> None:
    """'정보 › 장비' 표를 이 장비 이름으로 찾아 둔 채 엽니다."""
    st.session_state.equip_q = name
    _leave()
    if "equipment" in PAGES:
        st.switch_page(PAGES["equipment"])


def go_records(company: str | None = None, equip_label: str | None = None, start=None, end=None) -> None:
    st.session_state.records_prefilter = {"company": company, "equip": equip_label, "start": start, "end": end}
    _leave()
    if "records" in PAGES:
        st.switch_page(PAGES["records"])


# ── 입력 화면에서 바로 새 업체 등록 ─────────────────────────────

def _idx(options: list, value, default: int = 0) -> int:
    return options.index(value) if value in options else default


@st.dialog("새 업체 등록")
def new_company_dialog() -> None:
    """입력하던 화면을 떠나지 않고 업체를 추가합니다. 등록하면 바로 목록에서 고를 수 있습니다."""
    from core import db, seed
    name = st.text_input("업체명", placeholder="예: ○○배터리", key="nc_name")
    brn = st.text_input("사업자등록번호", placeholder="숫자 10자리 (- 는 넣어도 됨)", key="nc_brn")
    c1, c2, c3 = st.columns(3)
    ind = c1.selectbox("업종", seed.INDUSTRIES, index=_idx(seed.INDUSTRIES, "전기전자"), key="nc_ind")
    items = seed.ITEMS[ind]
    item = c2.selectbox("품목", items, index=_idx(items, "이차전지_에너지"), key=f"nc_item_{ind}")
    subs = seed.SUBITEMS.get(item, [])
    sub = c3.selectbox("세부품목", subs, key=f"nc_sub_{item}") if subs else ""
    c1, c2 = st.columns(2)
    contact = c1.text_input("업체 담당자", key="nc_contact")
    phone = c2.text_input("연락처", key="nc_phone")
    if st.button("등록", type="primary", icon=":material/add_business:", width="stretch", disabled=not name.strip()):
        comp = db.load_companies()
        rows = comp.to_dict("records") + [{"name": name.strip(), "brn": brn, "industry": ind, "item": item,
                                           "sub_item": sub or "", "contact": contact, "phone": phone, "note": ""}]
        df = pd.DataFrame(rows)
        errors = db.check_companies(df)
        if errors:
            for e in errors:
                st.error(e)
            return
        db.save_companies(df)
        st.session_state.company_added = name.strip()
        for k in [k for k in st.session_state if str(k).startswith("nc_")]:
            st.session_state.pop(k, None)
        st.rerun()


def _num_step(key: str, delta: float, lo: float, hi: float | None) -> None:
    try:
        v = float(str(st.session_state.get(key, "0")).replace(",", "") or 0)
    except ValueError:
        v = 0
    v = max(lo, v + delta)
    if hi is not None:
        v = min(hi, v)
    st.session_state[key] = f"{int(v):,}" if v == int(v) else f"{v:g}"


def _num_tag(v: float | None) -> str:
    if v is None:
        return "n"
    v = float(v)
    return str(int(v)) if v == int(v) else f"{v:g}".replace(".", "p").replace("-", "m")


# −/＋ 를 눌렀을 때 앱을 다시 그리지 않고 숫자 칸만 바로 바꿈. 마지막으로 누른 뒤 0.7초가 지나거나
# 다른 곳을 누르면(칸에서 포커스가 빠지면) 그때 한 번 앱에 값이 넘어감 → 저장 버튼을 눌러도 값이 맞음.
NUM_STEP_JS = r"""
(() => {
  const w = window.parent || window;
  if (w.__numStepJs) return; w.__numStepJs = 1;
  const doc = w.document;
  const RE = /^st-key-.+_(up|dn)_nstep_([0-9p]+)_([0-9pm]+)_([0-9pmn]+)$/;
  const num = (t) => t === 'n' ? null : parseFloat(t.replace('p', '.').replace('m', '-'));
  const info = (el) => {
    for (let n = el, i = 0; n && i < 10; n = n.parentElement, i++) {
      for (const c of (n.classList || [])) { const m = c.match(RE); if (m) return {box: n, dir: m[1], step: num(m[2]), lo: num(m[3]), hi: num(m[4])}; }
    }
    return null;
  };
  const setter = Object.getOwnPropertyDescriptor(w.HTMLInputElement.prototype, 'value').set;
  // 휴대폰에서 키보드가 뜨지 않게 누르는 동안은 칸에 포커스를 두지 않고, 알릴 때만 잠깐 포커스→해제
  const pending = new Set();
  let timer = null;
  const commit = () => { clearTimeout(timer); timer = null;
    pending.forEach(inp => { if (inp.isConnected) { inp.focus({preventScroll: true}); inp.blur(); } }); pending.clear(); };
  doc.addEventListener('mousedown', (e) => {
    if (e.button === 0 && info(e.target)) { e.preventDefault(); e.stopPropagation(); return; }
    if (pending.size) commit();  // 저장 등 다른 곳을 누르면 그 전에 값부터 넘김
  }, true);
  doc.addEventListener('touchstart', (e) => { if (pending.size && !info(e.target)) commit(); }, true);
  doc.addEventListener('click', (e) => {
    const f = info(e.target); if (!f) return;
    const row = f.box.closest('[class*="st-key-numr_"]'); const inp = row && row.querySelector('input');
    if (!inp) return;  // 모양이 달라지면 예전처럼 앱이 처리
    e.preventDefault(); e.stopPropagation();
    let v = parseFloat(String(inp.value).replace(/,/g, '')); if (isNaN(v)) v = 0;
    v += f.dir === 'up' ? f.step : -f.step;
    if (f.lo !== null) v = Math.max(f.lo, v); if (f.hi !== null) v = Math.min(f.hi, v);
    v = Math.round(v * 1000) / 1000;
    setter.call(inp, Number.isInteger(v) ? v.toLocaleString('en-US') : String(v));
    inp.dispatchEvent(new w.Event('input', {bubbles: true}));
    pending.add(inp); clearTimeout(timer); timer = setTimeout(commit, 700);
  }, true);
})();
"""


def num_input(container, label: str, key: str, value: float, step: float = 1, lo: float = 0,
              hi: float | None = None, steppers: bool = True, blank: bool = False) -> float | None:
    """숫자 칸 (−/＋ 버튼 + 직접 입력). Streamlit 숫자 칸 대신 글자 칸을 써서 가볍고 오류가 없음.
    blank=True: 비워 둘 수 있는 칸 (value=None 이면 빈 칸으로 시작, 비우면 None)."""
    if key not in st.session_state:
        st.session_state[key] = "" if value is None else (
            f"{int(value):,}" if float(value) == int(value) else f"{value:g}")
    box = container.container(key=f"num_{key}", gap=None)
    box.markdown(f"<div class='num-l'>{label}</div>", unsafe_allow_html=True)
    with box.container(horizontal=True, gap=None, vertical_alignment="center", key=f"numr_{key}"):
        # −/＋ 는 브라우저에서 바로 숫자를 바꾸고(NUM_STEP_JS), 잠시 멈추면 한 번만 앱에 알림 (2026-11-24 사용자: 느림)
        # 버튼 key 에 한 칸·최소·최대를 담아 둠. 스크립트가 없으면 예전처럼 눌릴 때마다 앱이 다시 그림.
        tag = f"nstep_{_num_tag(step)}_{_num_tag(lo)}_{_num_tag(hi)}"
        if steppers:
            st.button("−", key=f"{key}_dn_{tag}", on_click=_num_step, args=(key, -step, lo, hi))
        st.text_input(label, key=key, label_visibility="collapsed")
        if steppers:
            st.button("＋", key=f"{key}_up_{tag}", on_click=_num_step, args=(key, step, lo, hi))
    raw = str(st.session_state.get(key, "") or "").replace(",", "").strip()
    if blank and not raw:
        return None
    try:
        v = float(raw or 0)
    except ValueError:
        box.caption(":red[숫자만 입력하세요]")
        return None if value is None else float(value)
    v = max(lo, v)
    return min(hi, v) if hi is not None else v


# ── 잠긴 표 + 고른 줄만 고치기 (2026-11-10 사용자 요청: 평소엔 수정 막고, 선택한 줄만 고쳐서 저장 / 삭제) ──

PICK = "선택"


def _as_text(cfg: dict) -> dict:
    """잠긴 표에선 고르기 칸도 글자 칸으로 (고르기 칸은 가운데 정렬이 안 먹어서, 2026-11-10)."""
    out = {}
    for k, c in cfg.items():
        if isinstance(c, dict) and (c.get("type_config") or {}).get("type") == "selectbox":
            c = {**c, "type_config": {"type": "text"}}
        out[k] = c
    return out


LIST_CSS = """<style data-la="1">
/* 이 틀의 스타일 칸(data-la)이 만드는 줄 간격 없앰 → 제목과 흰 판 사이 간격이 장비 사용 등록과 같게 */
[data-testid="stElementContainer"]:has(style[data-la]) {display: none !important;}
/* 표를 담는 흰 둥근 판 (장비 사용 등록 달력 판 calcard 와 같은 모양) */
div[class*="st-key-listcard_"] {background: var(--panel); border-radius: 22px; padding: 16px 16px 14px;
  box-shadow: 0 1px 2px rgba(25,25,24,.04), 0 10px 30px rgba(25,25,24,.06); gap: .5rem;}
</style>"""


PICK_CARD_CSS = """<style data-la="1">
/* 2026-12-15 사용자: 추가·고치기 카드는 '장비 사용 등록' 입력 카드(calendar_entry ep_*)와 같은 모양으로 표 오른쪽에 */
.st-key-pk_panel {position: sticky !important; top: 4.2rem; max-height: calc(100vh - 5.2rem); overflow-y: auto !important;
  scrollbar-width: thin; animation: pkIn .18s ease-out;}
@keyframes pkIn {from {opacity: 0; transform: translateX(10px);} to {opacity: 1; transform: none;}}
.st-key-pk_panel {background: var(--panel); border: none; border-radius: 20px; padding: 16px 16px 14px;
  box-shadow: 0 2px 4px rgba(25,25,24,.04), 0 12px 32px rgba(25,25,24,.08); gap: .45rem;}
.st-key-pk_close {width: auto !important;}
.st-key-pk_close button {height: 38px; width: 38px; padding: 0; border-radius: 12px; border: none; background: #F2EFE9;}
.st-key-pk_form {gap: .45rem !important;}
.st-key-pk_form [data-testid="stWidgetLabel"] {margin-bottom: 0; min-height: 0;}
.st-key-pk_head {align-items: flex-start !important;}
/* 2026-11-20 카드 안을 내려도 날짜·닫기 줄은 위에 붙어 있게 (글자가 카드 끝에서 잘려 보이지 않게) */
[data-testid="stLayoutWrapper"]:has(> .st-key-pk_head), .st-key-pk_panel > [data-testid="stElementContainer"]:has(.st-key-pk_head),
.st-key-pk_head {position: sticky !important; top: -16px; z-index: 30; background: var(--panel);}
.st-key-pk_head {padding: 4px 0 8px !important; box-shadow: 0 -16px 0 var(--panel), 0 6px 10px -8px rgba(25,25,24,.5);}
.pk-h {line-height: 1.25;}
.pk-d {font-family: 'Nunito', 'Pretendard Variable', 'Pretendard', sans-serif; font-size: 1.3rem; font-weight: 900; color: var(--ink);}
.pk-d em {font-style: normal; font-size: .95rem; color: #55514A; font-weight: 700; margin-left: 4px;}
.pk-n {display: block; font-size: .85rem; font-weight: 700; color: var(--accent); margin-top: 2px;}
.st-key-pk_form {border-top: 1px solid #DCD8CE; padding-top: 14px; gap: .65rem;}
.st-key-pk_form [data-testid="stWidgetLabel"] p {font-size: .8rem; font-weight: 700; color: #55514A;}
.st-key-pk_form [data-baseweb="select"] > div, .st-key-pk_form [data-baseweb="input"], .st-key-pk_form [data-baseweb="textarea"],
.st-key-pk_form [data-testid="stNumberInputContainer"] {background: #F2EFE9 !important; border: 1.5px solid transparent !important; border-radius: 11px !important;}
.st-key-pk_form [data-baseweb="input"] > div, .st-key-pk_form [data-baseweb="textarea"] > div,
.st-key-pk_form [data-testid="stNumberInputContainer"] input, .st-key-pk_form [data-baseweb="input"] input,
.st-key-pk_form textarea {background: transparent !important;}
.st-key-pk_form [data-baseweb="select"] > div:focus-within, .st-key-pk_form [data-baseweb="input"]:focus-within,
.st-key-pk_form [data-baseweb="textarea"]:focus-within, .st-key-pk_form [data-testid="stNumberInputContainer"]:focus-within {
  border-color: var(--accent) !important; background: var(--panel) !important;}
.st-key-pk_form [data-testid="stNumberInputContainer"] button {background: var(--panel) !important; border-radius: 8px !important; margin: 3px;
  width: 28px; box-shadow: 0 1px 2px rgba(25,25,24,.06);}
.st-key-pk_form [data-testid="stButtonGroup"] button {border-radius: 999px !important; padding: 2px 13px; min-height: 0; height: 32px;
  border: none !important; background: #F2EFE9;}
.st-key-pk_form [data-testid="stButtonGroup"] button p {font-size: .82rem; font-weight: 600; color: #55514A;}
.st-key-pk_form [data-testid="stButtonGroup"] button[aria-checked="true"] {background: var(--accent) !important;}
.st-key-pk_form [data-testid="stButtonGroup"] button[aria-checked="true"] p {color: #fff !important;}
.st-key-pk_save button {height: 46px; border-radius: 13px; font-weight: 800; box-shadow: 0 4px 12px rgba(217,119,87, .3); border: none;}
.st-key-pk_save button p {font-weight: 800 !important;}
.st-key-pk_btns {gap: .5rem;} .st-key-pk_btns > div {flex: 1 1 0 !important; min-width: 0;}
.st-key-pk_btns button {height: 40px !important; border-radius: 13px; border: none !important;}
.st-key-pk_btns .st-key-pk_del button {background: rgba(200,75,49,0.14) !important; font-weight: 800;} .st-key-pk_btns .st-key-pk_del button p {color: #C84B31 !important; font-weight: 800;}
.st-key-pk_head .pk-d {font-size: 1.2rem; display: block; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;}
.st-key-pk_head {flex-wrap: nowrap !important;}
.st-key-pk_head [data-testid='stElementContainer']:has(.pk-h) {flex: 1 1 0 !important; min-width: 0 !important; width: auto !important;}
.st-key-pk_head .pk-h {min-width: 0; overflow: hidden;}
@media (max-width: 640px) {.st-key-pk_panel {position: relative !important; top: 0; max-height: none;}}
/* 2026-12-15 사용자: 글자 크기·색도 장비 사용 등록 카드와 같은 기준 (calendar_entry 뒤쪽 '입력 카드' 덮어쓰기 블록 복사) */
.st-key-pk_panel {position: sticky !important; top: 4rem; max-height: calc(100vh - 5rem); overflow-y: auto !important;
  padding: 16px !important; border-radius: 22px !important; gap: .5rem !important;
  box-shadow: 0 1px 2px rgba(25,25,24,.04), 0 10px 30px rgba(25,25,24,.06) !important;}
.pk-n {font-size: .75rem !important;}
.st-key-pk_close button {height: 32px !important; width: 32px !important; border-radius: 10px !important;}
.st-key-pk_form {border-top: 1px dashed #DCD8CE !important; padding-top: 10px !important; gap: .5rem !important;}
.st-key-pk_form [data-testid="stWidgetLabel"] p, .num-l {font-size: .72rem !important; font-weight: 700; color: #55514A !important;}
.num-l {margin-bottom: 4px;}
.st-key-pk_form [data-baseweb="select"] > div, .st-key-pk_form [data-baseweb="input"] {min-height: 36px;}
.st-key-pk_form [data-baseweb="select"] div, .st-key-pk_form input, .st-key-pk_form textarea {font-size: .82rem !important;}
.st-key-pk_form [data-testid="stButtonGroup"] button {height: 28px !important; padding: 0 10px !important;}
.st-key-pk_form [data-testid="stButtonGroup"] button p {font-size: .76rem !important; font-weight: 700 !important;}
/* 숫자 칸 (−/＋) */
div[class*="st-key-num_"] {gap: 0 !important;}
div[class*="st-key-num_"] [data-testid="stMarkdownContainer"] {margin-bottom: 0 !important;}
div[class*="st-key-numr_"] {background: rgba(217,119,87,0.16); border-radius: 10px; padding: 3px; flex-wrap: nowrap !important; min-height: 36px;}
div[class*="st-key-numr_"] [data-testid="stElementContainer"]:has(button) {width: auto !important; flex: none;}
div[class*="st-key-numr_"] button {min-height: 0 !important; height: 28px; width: 28px; padding: 0 !important; border: none !important;
  background: var(--panel) !important; border-radius: 8px !important; box-shadow: 0 1px 2px rgba(25,25,24,.06);}
div[class*="st-key-numr_"] button p {font-size: .9rem !important; color: #55514A; font-weight: 700;}
div[class*="st-key-numr_"] [data-baseweb="input"] {background: transparent !important; border: none !important; min-height: 28px !important;}
div[class*="st-key-numr_"] input {text-align: center; font-weight: 700; padding: 0 2px !important;}
.st-key-pk_form [data-testid="stExpander"] details {border: none !important; background: transparent;}
.st-key-pk_form [data-testid="stExpander"] summary {padding: 0 !important; font-size: .78rem; color: var(--accent); font-weight: 700;}
/* 배치 = 장비 사용 등록과 같게: 표 | 카드 = 2.6 : 1, 1500px 이하 화면은 카드 340px 고정, 900px 이하는 카드가 표 아래 */
@media (max-width: 1500px) and (min-width: 901px) {
  .st-key-pkwrap > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:not(:has(.st-key-pk_panel)) {
    flex: 1 1 0 !important; min-width: 0 !important; width: auto !important;}
  .st-key-pkwrap > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.st-key-pk_panel) {width: 340px !important; min-width: 340px !important; flex: none !important;}
}
@media (max-width: 900px) {
  .st-key-pkwrap > [data-testid="stHorizontalBlock"] {flex-direction: column !important;}
  .st-key-pkwrap > [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {width: 100% !important; flex: 1 1 100% !important; min-width: 0 !important;}
}
.st-key-pkwrap > [data-testid="stHorizontalBlock"] {align-items: stretch !important;}
.st-key-pkwrap [data-testid="stColumn"]:has(.st-key-pk_panel) > [data-testid="stVerticalBlock"] {height: 100%;}
.st-key-pkwrap [data-testid="stColumn"]:has(.st-key-pk_panel) {min-width: 360px;}
.st-key-pk_form [data-testid="stButtonGroup"] button {background: transparent !important;}
.st-key-pk_form [data-testid="stButtonGroup"] button[aria-checked="true"] {background: #D97757 !important; border-color: #D97757 !important;}
.st-key-pk_form [data-testid="stButtonGroup"] button[aria-checked="true"] p {color: #fff !important;}

/* 입력 카드: 단기/장기 같은 스위치 (장비 사용 등록 ep_mode 와 같은 모양) */
.st-key-pk_form div[class*="st-key-pk_mode_"] [data-testid="stButtonGroup"] {background: #F2EFE9; border-radius: 999px; padding: 3px; width: fit-content;}
.st-key-pk_form div[class*="st-key-pk_mode_"] [data-testid="stButtonGroup"] button {border: none !important; border-radius: 999px !important;
  min-height: 30px !important; height: auto !important; padding: 0 20px !important; background: transparent !important; color: var(--muted) !important;}
.st-key-pk_form div[class*="st-key-pk_mode_"] [data-testid="stButtonGroup"] button[aria-checked="true"] {background: var(--panel) !important;
  color: var(--accent) !important; box-shadow: 0 1px 4px rgba(25,25,24,.15); border: none !important;}
.st-key-pk_form div[class*="st-key-pk_mode_"] [data-testid="stButtonGroup"] button p {font-weight: 700 !important; font-size: .84rem !important; color: var(--muted) !important;}
.st-key-pk_form div[class*="st-key-pk_mode_"] [data-testid="stButtonGroup"] button[aria-checked="true"] p {color: var(--accent) !important;}

/* 2026-12-15 사용자: 나머지 입력 카드도 '장비 사용 등록' 카드처럼 — 고르기 알약 줄은 카드 폭에 맞춰 같은 너비로 고르게,
   안 고른 알약도 연한 바탕으로 버튼처럼 보이게, 제목 아래 '새로 입력' 없음 */
@media (min-width: 641px) {
  .st-key-pk_form [data-testid="stButtonGroup"] > div:has(> button):not(:has(> button:nth-of-type(7))) {
    display: grid !important; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 6px !important; width: 100% !important; max-width: none !important;}
}
@media (max-width: 640px) {
  .st-key-pk_form [data-testid="stButtonGroup"] > div:has(> button):not(:has(> button:nth-of-type(5))) {
    display: grid !important; grid-auto-flow: column; grid-auto-columns: minmax(0, 1fr); gap: 6px !important; width: 100% !important; max-width: none !important;}
}
.st-key-pk_head:not(:has(.pk-n)) {align-items: center !important;}
/* 2026-12-16 칸 아래 작은 설명 (장비 정보 '상위 장비') */
.pk-hint {font-size: .72rem; color: var(--muted); line-height: 1.45; margin: 2px 0 12px; text-align: left;}
/* 2026-12-16 제목 오른쪽 스위치 (장비 정보 '가동률 산정') */
.st-key-pk_head [data-testid="stElementContainer"]:has([data-testid="stCheckbox"]) {width: auto !important; flex: none;}
.st-key-pk_head [data-testid="stCheckbox"] label {background: rgba(217,119,87,0.12); border-radius: 999px; padding: 4px 12px 4px 8px; margin: 0;}
.st-key-pk_head [data-testid="stCheckbox"] label p {font-size: .78rem !important; font-weight: 800 !important; color: var(--accent) !important; white-space: nowrap;}
/* 2026-12-15 사용자: 줄 높이 맞춤 — −/＋ 숫자 칸도 옆 글자 칸과 같은 높이(40px)·같은 줄 */
.st-key-pk_form .num-l {margin-bottom: 0 !important;}
.st-key-pk_form div[class*="st-key-numr_"] {height: 40px !important; min-height: 40px !important; box-sizing: border-box; align-items: center !important;}
.st-key-pk_form div[class*="st-key-numr_"] [data-testid="stTextInputRootElement"],
.st-key-pk_form div[class*="st-key-numr_"] [data-baseweb="input"] {height: 34px !important; min-height: 34px !important;}
.st-key-pk_form [data-testid="stElementContainer"]:has(> [data-testid="stButtonGroup"]):not([class*="st-key-pk_mode_"]),
.st-key-pk_form [data-testid="stButtonGroup"] {width: 100% !important;}
.st-key-pk_form [data-testid="stButtonGroup"] button {background: #F5F2EC !important; height: 32px !important; padding: 0 8px !important; width: 100%;}
.st-key-pk_form [data-testid="stButtonGroup"] button:hover {background: rgba(217,119,87,0.14) !important;}
.st-key-pk_form [data-testid="stButtonGroup"] button p {font-size: .8rem !important; white-space: nowrap;}
.st-key-pk_form [data-testid="stButtonGroup"] button[aria-checked="true"] {background: #D97757 !important;}
/* 단기/장기 같은 스위치(pk_mode_)는 장비 사용 등록처럼 회색 띠 안 흰 알약 그대로 */
.st-key-pk_form div[class*="st-key-pk_mode_"] [data-testid="stButtonGroup"] > div:has(> button) {display: flex !important; width: auto; gap: 0 !important;}
.st-key-pk_form div[class*="st-key-pk_mode_"] [data-testid="stButtonGroup"] {width: fit-content;}
.st-key-pk_form div[class*="st-key-pk_mode_"] [data-testid="stButtonGroup"] button {background: transparent !important; width: auto; height: 30px !important; padding: 0 22px !important;}
.st-key-pk_form div[class*="st-key-pk_mode_"] [data-testid="stButtonGroup"] button[aria-checked="true"] {background: var(--panel) !important;}
</style>"""


def pick_layout():
    """표 | 오른쪽 입력 카드 자리 (장비 사용 등록 달력과 같은 2.6 : 1 배치). (왼쪽, 오른쪽) 을 돌려줌."""
    st.markdown(PICK_CARD_CSS, unsafe_allow_html=True)
    return st.container(key="pkwrap").columns([2.6, 1], gap="medium")


def _pick_open(key: str) -> bool:
    """고르기 표의 오른쪽 입력 카드가 열려 있는지 (한 줄 고름 또는 '추가' 한 줄)."""
    ss = st.session_state
    ver = ss.get(f"{key}_ver", 0)
    n_new = ss.get(f"{key}_new_{ver}", 0)
    picked0 = [r for r, v in ((ss.get(f"{key}_lock_{ver}") or {}).get("edited_rows") or {}).items() if (v or {}).get(PICK)]
    return (len(picked0) == 1 and not n_new) or (n_new == 1 and not picked0)


def list_area(key: str, is_open: bool | None = None):
    """장비 사용 등록과 같은 틀: 흰 둥근 판(맨 위 도구 줄 + 표) | 오른쪽 입력 카드 자리.
    (판, 카드 자리 또는 None) 을 돌려줌. 도구 줄은 판 안에 그리고 pick_table(area=...) 에 넘김."""
    st.markdown(LIST_CSS, unsafe_allow_html=True)
    # 화면 폭 = 장비 사용 등록과 같게 (카드가 닫혀도 열려도 넓게; ui_style.zoom_css 와 같은 규칙)
    st.markdown('<style data-la="1">@media (min-width:641px){.block-container{max-width:none !important;'
                'padding-left:2rem !important;padding-right:2rem !important}}</style>', unsafe_allow_html=True)
    if is_open is None:
        is_open = _pick_open(key)
    if is_open:
        left, right = pick_layout()
    else:
        left, right = st.container(), None
    return left.container(key=f"listcard_{key}"), right


def close_cards() -> None:
    """다른 메뉴에서 막 들어오면 입력 카드는 닫힌 채로 시작 (2026-12-15 사용자: 시작은 다 닫혀 있게)."""
    ss = st.session_state
    ss.pop("cs_open", None)
    for k in [str(k) for k in ss if ("_new_" in str(k) and isinstance(ss[k], int) and not isinstance(ss[k], bool))
              or "_lock_" in str(k)]:
        ss.pop(k, None)


def pick_card_head(title: str, sub: str, key: str = "pk_close", extra=None):
    """오른쪽 입력 카드 머리 (제목 + 작은 주황 부제 + 닫기). 닫기를 누르면 True. sub 가 비면 제목만.
    extra(): 제목과 닫기 사이에 그리는 것 (예: 장비 정보 '가동률 산정' 스위치). 주면 (닫기, extra 결과) 를 돌려줌."""
    with st.container(key="pk_head", horizontal=True, vertical_alignment="top" if extra is None else "center"):
        sub_html = f"<span class='pk-n'>{sub}</span>" if sub else ""
        st.markdown(f"<div class='pk-h'><span class='pk-d'>{title}</span>{sub_html}</div>",
                    unsafe_allow_html=True, width="stretch")
        got = extra() if extra is not None else None
        closed = st.button("", icon=":material/close:", key=key, help="닫기")
    return closed if extra is None else (closed, got)


def _blank(v) -> bool:
    if isinstance(v, (list, tuple, dict)):
        return False
    try:
        return v is None or bool(pd.isna(v))
    except (TypeError, ValueError):
        return False


def card_form(row: pd.Series, key: str, fields: list[str], cfg: dict, disabled=None, rows=None, new_ok=(),
              hints=None, placeholders=None, blank_values=None) -> dict:
    """표 한 줄을 세로 입력 카드로 (2026-12-15 사용자: 장비 사용 등록 카드와 같은 모양, 두 칸씩 나란히).

    칸 모양은 표의 column_config 를 따름: 고르기 → 고르기 상자, 숫자 → 숫자 칸, 날짜 → 날짜 칸, 체크 → 켜기/끄기.
    rows: 줄 배치를 직접 정함 ([[칸, 칸], [칸], ...]). new_ok: 목록에 없으면 새로 써 넣을 수 있는 고르기 칸.
    hints: 칸 아래 작은 설명 글. placeholders: 고르기 칸이 비었을 때 보이는 글.
    blank_values: {칸: 값} 이 값이면 빈 칸으로 보여 줌 (예: 상위 장비 '—' → '없음' 안내 글).
    """
    out = {}
    locked = set(disabled) if isinstance(disabled, (list, tuple, set)) else set()
    show = [f for f in fields if f in row.index]
    hints, placeholders, new_ok = hints or {}, placeholders or {}, set(new_ok or ())
    blank_values = blank_values or {}

    # 장비 사용 등록 카드처럼 두 칸씩 나란히 (고르기 여러 개·긴 글은 한 줄 통째로)
    wide = {"multiselect"}
    groups, i = [], 0
    if rows:
        groups = [[f for f in g if f in show] for g in rows]
        groups = [g for g in groups if g]
        i = len(show)
    while i < len(show):
        t0 = ((cfg.get(show[i]) or {}).get("type_config") or {}).get("type") if isinstance(cfg.get(show[i]), dict) else None
        t1 = ((cfg.get(show[i + 1]) or {}).get("type_config") or {}).get("type") \
            if i + 1 < len(show) and isinstance(cfg.get(show[i + 1]), dict) else None
        if t0 not in wide and i + 1 < len(show) and t1 not in wide:
            groups.append(show[i:i + 2]); i += 2
        else:
            groups.append(show[i:i + 1]); i += 1
    for n, grp in enumerate(groups):
        cols = st.columns(len(grp)) if len(grp) > 1 else [st.container()]
        for col, f in zip(cols, grp):
            c = cfg.get(f) or {}
            c = c if isinstance(c, dict) else {}
            tc = c.get("type_config") or {}
            t = tc.get("type", "text")
            v = row.get(f)
            if f in blank_values and not _blank(v) and v == blank_values[f]:
                v = None
            lab = c.get("label") or f
            kw = {"key": f"{key}_f{n}_{f}", "help": c.get("help"), "disabled": f in locked or bool(c.get("disabled"))}
            with col:
                if t == "selectbox":
                    opts = list(tc.get("options") or [])
                    if not _blank(v) and v not in opts:
                        opts = [v] + opts
                    if f in new_ok:  # 2026-12-16 사용자: 고르되, 맞는 게 없으면 새로 써 넣기
                        out[f] = st.selectbox(lab, opts, index=None if _blank(v) else opts.index(v),
                                              placeholder=placeholders.get(f, "고르거나 새로 쓰기"),
                                              accept_new_options=True, **kw)
                    else:
                        out[f] = st.selectbox(lab, opts, index=None if _blank(v) else opts.index(v),
                                              placeholder=placeholders.get(f, "고르기"), **kw)
                elif t == "number":  # 장비 사용 등록과 같은 −/＋ 숫자 칸
                    x = pd.to_numeric(v, errors="coerce")
                    step = float(tc.get("step") or 1)
                    if kw["disabled"]:
                        out[f] = st.text_input(lab, "" if pd.isna(x) else f"{x:,g}", **kw) and v
                        continue
                    lo = tc.get("min_value")
                    r = num_input(st.container(), lab, kw["key"], None if pd.isna(x) else float(x), step=step,
                                  lo=float(lo) if lo is not None else 0,
                                  hi=None if tc.get("max_value") is None else float(tc["max_value"]), blank=True)
                    out[f] = None if r is None else (int(r) if step.is_integer() and float(r).is_integer() else r)
                elif t == "date":
                    d = None if _blank(v) else pd.Timestamp(v).date()
                    out[f] = st.date_input(lab, d, format="YYYY.MM.DD", **kw)
                elif t == "checkbox":
                    out[f] = st.toggle(lab, bool(v) if not _blank(v) else False, **kw)
                elif t == "multiselect":
                    opts = [o["value"] if isinstance(o, dict) else o for o in tc.get("options") or []]
                    cur = list(v) if isinstance(v, (list, tuple)) else ([] if _blank(v) else [v])
                    out[f] = st.multiselect(lab, opts + [o for o in cur if o not in opts], default=cur,
                                            placeholder="여러 개 골라도 돼요", **kw)
                elif t in ("text", "link"):
                    txt = st.text_input(lab, "" if _blank(v) else str(v), **kw)
                    out[f] = txt.strip() or None
                else:  # 그림 등: 카드에서는 고치지 않고 그대로
                    out[f] = v
                if hints.get(f):
                    st.markdown(f"<div class='pk-hint'>{hints[f]}</div>", unsafe_allow_html=True)
    return out


def pick_table(view: pd.DataFrame, key: str, *, column_config: dict, column_order: list[str], name_col: str,
               mask=None, height: int | None = None, can_add: bool = True, add_label: str = "새로 추가",
               edit_order: list[str] | None = None, disabled: list[str] | None = None,
               extra_actions: list[tuple[str, str, str]] | None = None,
               extra_ui=None, add_at=None, table: str | None = None,
               edit_at=None, edit_top=None, area=None, card: dict | None = None,
               head_extra=None) -> tuple[str | None, pd.DataFrame, list[str]]:
    """평소에는 읽기만 되는 표. 맨 앞 '선택'을 체크한 줄만 아래 칸에서 고치고 [저장] / [삭제].

    돌려주는 값: (누른 버튼 'save' · 'delete' · extra_actions의 이름 · None, 반영한 전체 표, 지운 줄 이름).
    전체 표는 view 순서 그대로이고 새 줄은 맨 뒤에 붙습니다 (기존 save_* 함수에 그대로 넘기면 됨).
    extra_actions = [(이름, 버튼 글자, 아이콘)]: 고른 줄이 있을 때 [삭제] 옆에 나오는 버튼.
    누르면 반영한 표 자리에 '고른 줄'(view 그대로)을 돌려줍니다. extra_ui()는 그 버튼 줄 바로 위에 그림.
    add_at: '새로 추가' 버튼을 놓을 자리 (표 위 줄에 미리 만든 st.container). 없으면 표 아래.
    edit_at: 고치는 칸(저장·취소 상자)을 놓을 자리 (예: 표 위에 미리 만든 st.container). 없으면 표 아래.
    edit_top(row, key) → {열: 값}: 한 줄만 고칠 때 표 대신(또는 위에) 그리는 입력 칸 (예: 유지보수 입력 카드).
    돌려준 열은 아래 표에서 빼고 그 값으로 저장합니다. 모든 열을 돌려주면 표는 그리지 않습니다.
    card: 오른쪽 입력 카드 card_form 에 넘길 rows / new_ok / hints / placeholders.
    head_extra(row, key) → {열: 값}: 카드 제목 오른쪽(닫기 앞)에 그리는 칸 (예: '가동률 산정' 스위치).
    """
    ss = st.session_state
    tname = table  # 저장할 탭 이름 (아래 table 은 화면 표)
    ver = ss.get(f"{key}_ver", 0)
    view = view.reset_index(drop=True)
    shown = view if mask is None else view[pd.Series(mask, index=view.index).fillna(False).astype(bool)]
    table = shown.copy()
    table.insert(0, PICK, False)
    # 2026-12-11 사용자: 줄을 고르면 뜨는 고치는 칸은 모든 메뉴에서 표 위에 (유지보수와 같은 자리)
    # 2026-12-15 사용자: 한 줄을 추가·고칠 때는 표 오른쪽에 '장비 사용 등록'과 같은 둥근 입력 카드. 여러 줄을 고를 때만 표 위 칸
    n_new = ss.get(f"{key}_new_{ver}", 0)
    # 2026-12-15 사용자: 표는 장비 사용 등록처럼 흰 둥근 판 안에 (도구 줄도 판 안 맨 위), 입력 카드는 오른쪽
    tbl_at, card_at = area if area is not None else list_area(key)
    edit_at = edit_at if edit_at is not None else tbl_at.container()
    order = [PICK] + [c for c in column_order if c in table.columns]
    with tbl_at:  # st.data_editor 로 불러야 빈 칸 None 숨김(ui_style._blank_none)이 먹음
        locked = st.data_editor(
            table, key=f"{key}_lock_{ver}", hide_index=True, width="stretch", column_order=order,
            disabled=[c for c in table.columns if c != PICK],
            height=height or min(640, 38 + 35 * (len(table) + 1)),
            column_config={**_as_text(column_config), PICK: st.column_config.CheckboxColumn(PICK, width=64, default=False)})
    sel = [int(i) for i in locked.index[locked[PICK].fillna(False).astype(bool)]]
    if tname and sel and "id" in view.columns:  # 고를 때의 값을 기억 → 그 사이 다른 분이 고치면 저장할 때 알림
        from core import db
        db.opened(tname, [view.at[i, "id"] for i in sel], f"{key}_{ver}_{sel}")
    action, out, gone = None, view, []
    if sel or n_new:
        blank = pd.DataFrame([{c: None for c in view.columns}] * n_new,
                             index=range(len(view), len(view) + n_new)) if n_new else view.iloc[0:0]
        part = pd.concat([view.loc[sel], blank]) if n_new else view.loc[sel]
        ekey = f"{key}_edit_{ver}_{'_'.join(map(str, sel))}_{n_new}"
        fields = edit_order or [c for c in column_order if c in part.columns]
        if card_at is not None and len(part) == 1:
            row = part.iloc[0]
            with card_at.container(key="pk_panel"):
                title = add_label if n_new else (str(row.get(name_col)) if not _blank(row.get(name_col)) else "고치기")
                # 2026-12-15 사용자: 새 줄 카드는 '새로 입력' 글씨 없이 제목만
                head = pick_card_head(title, "" if n_new else "선택한 줄 고치기",
                                      extra=(lambda: head_extra(row, ekey)) if head_extra else None)
                closed, head_vals = head if head_extra else (head, None)
                if closed:
                    ss[f"{key}_ver"] = ver + 1
                    st.rerun()
                with st.container(key="pk_form"):
                    top = (edit_top or (lambda r, k: card_form(r, k, fields, column_config, disabled, **(card or {}))))(row, ekey)
                    top = {**(top or {}), **(head_vals or {})}
                    if sel and extra_ui:
                        extra_ui()
                    with st.container(key="pk_btns", horizontal=True, gap="small"):  # 저장 | 삭제 나란히 (장비 사용 등록과 같게)
                        if st.button("저장", type="primary", icon=":material/check:", key="pk_save", width="stretch"):
                            action = "save"
                        if sel and st.button("삭제", icon=":material/delete:", key="pk_del", width="stretch"):
                            action = "delete"
                        for name, label, icon in (extra_actions or []) if sel else []:
                            if st.button(label, icon=icon, key=f"pk_{name}", width="stretch"):
                                action = name
            ed = part.copy()
            for c, v in (top or {}).items():
                ed[c] = v
        else:
            with (edit_at or st.container()).container(border=True, key=f"{key}_editbox"):
                ed = st.data_editor(part, key=ekey, hide_index=True, width="stretch", column_order=fields,
                                    column_config=column_config, disabled=disabled or False)
                if sel and extra_ui:
                    extra_ui()
                # 2026-12-10 사용자: 취소도 저장처럼 칸 안에, 버튼은 좌우로 조금 길게 · 모두 같은 크기
                with st.container(horizontal=True, gap="small"):
                    if st.button("저장", type="primary", icon=":material/save:", key=f"{key}_save_{ver}", width=120):
                        action = "save"
                    if sel and st.button("삭제", icon=":material/delete:", key=f"{key}_del_{ver}", width=120):
                        action = "delete"
                    for name, label, icon in (extra_actions or []) if sel else []:
                        if st.button(label, icon=icon, key=f"{key}_{name}_{ver}"):
                            action = name
                    if st.button("취소", icon=":material/close:", key=f"{key}_cancel_{ver}", width=120):
                        ss[f"{key}_ver"] = ver + 1
                        st.rerun()
        if action == "save":
            out = view.copy()
            for i in sel:
                out.loc[i] = ed.loc[i]
            new = ed.loc[[i for i in ed.index if i >= len(view)]]
            new = new[new.apply(lambda r: any(str(v).strip() not in ("", "None", "nan", "<NA>", "NaT")
                                              for v in r.values), axis=1)]
            out = pd.concat([out, new]).reset_index(drop=True)
        elif action == "delete":
            gone = [str(view.at[i, name_col]) for i in sel]
            out = view.drop(index=sel).reset_index(drop=True)
        elif action:
            out = view.loc[sel]
    if can_add and not (sel or n_new):
        # 2026-12-11 사용자: 도구 줄의 추가 버튼은 모든 메뉴에서 채운 버튼 (유지보수 '기록 추가'와 같은 크기)
        if (add_at.button(add_label, icon=":material/add:", key=f"{key}_add_{ver}", type="primary", width=162)  # 2026-12-11 사용자: 추가·엑셀 버튼 같은 크기
                if add_at is not None else
                st.button(add_label, icon=":material/add:", key=f"{key}_add_{ver}", type="tertiary")):
            ss[f"{key}_new_{ver}"] = 1
            st.rerun()
    return action, out, gone


def pick_done(key: str) -> None:
    """저장·삭제 뒤 표를 처음 상태로 (선택 풀림)."""
    st.session_state[f"{key}_ver"] = st.session_state.get(f"{key}_ver", 0) + 1


# ── 동시에 고치기 알림 (2026-11-24) ─────────────────────────────────
# 저장하려는 행을 그 사이 다른 분이 먼저 고쳤으면 core.db 가 저장을 멈추고 화면을 다시 그립니다.
# 이때 맨 위에 짧은 알림과 '새로 불러오기' 버튼을 띄웁니다. 내가 적던 값은 그대로 남아 있어 옮겨 적을 수 있고,
# '새로 불러오기'를 누르면 입력 칸을 비우고 시트의 최신 값을 다시 보여 줍니다.

def reload_editors() -> None:
    """고치던 표·입력 카드를 처음 상태로 (되돌리기·새로 불러오기 뒤)."""
    ss = st.session_state
    for k in [str(k) for k in ss if "_lock_" in str(k)]:  # 고르기 표: 표 번호를 올려 체크까지 처음 상태로
        pre, _, n = k.rpartition("_lock_")
        if n.isdigit():
            ss[f"{pre}_ver"] = max(int(ss.get(f"{pre}_ver", 0) or 0), int(n))
    for k in [k for k in ss if str(k).endswith("_editor") or str(k).startswith(("cal_ed_", "_pin_"))
              or "_edit_" in str(k) or "_lock_" in str(k)]:  # 고르기 표(pick_table)의 고른 줄·고치던 칸도
        ss.pop(k, None)
    for k in [k for k in ss if str(k).endswith("_ver") and isinstance(ss[k], int) and not isinstance(ss[k], bool)]:
        ss[k] = ss[k] + 1  # 표·입력 칸 이름에 붙는 번호 → 바꾸면 새 값으로 다시 그림
    for k in ("cal_ver", "entry_ver", "cs_ver"):
        ss[k] = ss.get(k, 0) + 1


def _reload_now() -> None:
    from core import db
    ss = st.session_state
    c = ss.pop("_conflict", None) or {}
    reload_editors()
    if c.get("t") == "quotes" and isinstance(ss.get("qd"), dict) and ss["qd"].get("id"):
        hit = db.load_quotes()
        hit = hit[hit["id"] == str(ss["qd"]["id"])]
        if not hit.empty:  # 견적서는 불러온 내용이 따로 남아 있어 최신 내용으로 다시 불러옴
            from views import quote as _q
            _q._reset(_q._load_saved(hit.iloc[0].to_dict(), copy=False))
    db.reset_seen()


def conflict_notice() -> None:
    c = st.session_state.get("_conflict")
    if not c:
        return
    if not c.get("toasted"):  # 아래쪽 입력 카드에서 저장했어도 보이게 한 번 띄움
        st.toast(c["text"], icon=":material/group:")
        c["toasted"] = True
    rows = "".join(f"<div class='cf-row'>{html.escape(r)}</div>" for r in c.get("rows") or [])
    more = f"<div class='cf-row'>외 {c['more']}건</div>" if c.get("more") else ""
    with st.container(key="conflict_box", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f"<div class='cf-text'><b>{html.escape(c['text'])}</b>{rows}{more}</div>", unsafe_allow_html=True)
        st.space("stretch")
        st.button("새로 불러오기", icon=":material/refresh:", key="conflict_reload", type="primary", on_click=_reload_now)
    st.markdown(
        "<style>.st-key-conflict_box{background:#FDF2EE;border:1px solid #F0C9B8;border-radius:12px;"
        "padding:.7rem .9rem;margin-bottom:.8rem;flex-wrap:wrap}"
        ".st-key-conflict_box .cf-text{color:#7A3B22;font-size:.92rem;line-height:1.45}"
        ".st-key-conflict_box .cf-row{color:#9A6A55;font-size:.82rem}</style>", unsafe_allow_html=True)
