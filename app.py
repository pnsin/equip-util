import hmac
import os
import time

# 2026-11-24 점검: Streamlit Cloud 서버 시계는 UTC (한국보다 9시간 느림). 그대로 두면 아침 9시 전에는 '오늘'이 어제로,
# 1일 아침에는 '이번 달'이 지난달로 잡히고 작성일시도 9시간 이르게 저장됨 → 프로그램 전체를 한국 시간으로
os.environ["TZ"] = "Asia/Seoul"
if hasattr(time, "tzset"):
    time.tzset()

from core import download_patch, grid_patch

download_patch.apply()  # 엑셀 내려받기 '파일 없음' 막기 (core/download_patch.py)
grid_patch.apply()  # 표 제목줄·고르기 칸 가운데 정렬 (core/grid_patch.py)
import streamlit as st

import ui_style  # noqa: E402

st.set_page_config(page_title=ui_style.SYSTEM_TAB_TITLE, page_icon=ui_style.favicon(), layout="wide",
                   initial_sidebar_state="auto")  # 휴대폰에선 메뉴 닫힌 채로 시작 (2026-11-20)

grid_patch.inject()  # 브라우저 캐시와 상관없이 표 글자 가운데 (core/grid_patch.py)

import importlib  # noqa: E402
import os  # noqa: E402
import sys  # noqa: E402

from core import calc, chargers, db, status, photos, itube, perf_export, period, quote_doc, quotes, rules, seed  # noqa: E402
from views import (calendar_entry, charger_board, coming_soon, companies, common, dashboard, entry, equip_detail,  # noqa: E402
                   entry_grid, equip_info, equip_status, equipment, export,
                   input_page, maintenance, quote,
                   records, settings, staff, trash)
from core import cs as cs_core  # noqa: E402
from views import cs as cs_view  # noqa: E402
from core import health  # noqa: E402
from core import guest  # noqa: E402
from views import guest as guest_view  # noqa: E402
from views import health as health_view  # noqa: E402
from core import lunch as lunch_core  # noqa: E402  쉬어가기 › 오늘의 점심 (빼려면 lunch 줄만 지우면 됨)
from views import lunch as lunch_view  # noqa: E402
from views import dashboard_v2  # noqa: E402
from core.terms import w  # noqa: E402

# 새 코드가 배포된 직후 Streamlit Cloud가 일부 파일만 새로 읽고 나머지는 옛 버전을 쓰는 일이 있어
# (예: "module 'core.db' has no attribute 'load_companies'"), 파일이 바뀐 모듈은 다시 읽어 옴.
# core 를 먼저, 그것을 쓰는 views 를 나중에 읽어야 views 가 새 core 함수를 가리킴.
for _m in (ui_style, seed, db, photos, calc, period, chargers, status, rules, itube, perf_export, quote_doc, quotes, cs_core, health, common,
           calendar_entry, entry_grid, charger_board, equip_status,
           coming_soon, entry, input_page, maintenance, quote, companies, dashboard_v2, dashboard,
           equip_detail, equip_info, cs_view,
           equipment, export, records, settings, staff, trash, health_view, lunch_core, lunch_view):
    _mt = os.path.getmtime(_m.__file__)
    if getattr(_m, "_src_mtime", None) != _mt:
        # 2026-11-19: Streamlit 이 바뀐 파일의 모듈을 sys.modules 에서 먼저 빼 두는 일이 있어 (KeyError),
        # 그때는 지금 쓰는 모듈을 다시 넣고 그 자리에서 다시 읽음 (다른 파일이 가진 참조도 함께 새 코드가 됨)
        sys.modules.setdefault(_m.__name__, _m)
        if sys.modules[_m.__name__] is not _m:
            _m = sys.modules[_m.__name__]
        _m = importlib.reload(_m)
        _m._src_mtime = _mt

ui_style.apply_style()


def check_password() -> bool:
    ui_style.preload_editors()
    try:
        pw = str(st.secrets.get("app_password", "") or "")
    except Exception:
        pw = ""
    if not pw or st.session_state.get("authed"):
        return True
    failed = bool(st.session_state.get("login_failed"))
    _, mid, _ = st.columns([1, 1.25, 1])
    with mid:
        ui_style.login_bg()
        lunch_view.login_sky()  # 2026-12-23 지금 오창에 비·눈이 올 때만 배경에 내림
        st.markdown('<div class="login-gap"></div>', unsafe_allow_html=True)
        with st.container(key="login_card"):
            ui_style.login_head(failed)
            with st.form("login", border=False, enter_to_submit=True):
                value = st.text_input("비밀번호", type="password", placeholder="비밀번호를 입력해 주세요", icon=":material/lock:",
                                      label_visibility="collapsed")
                if failed:
                    st.markdown('<div class="login-err">비밀번호가 맞지 않아요. 다시 입력해 주세요.</div>',
                                unsafe_allow_html=True)
                sent = st.form_submit_button("접속하기", type="primary", width="stretch",
                                             icon=":material/arrow_forward:", icon_position="right")
            ui_style.login_foot()
        lunch_view.login_brief()  # 2026-12-23 카드 아래 날씨 한 줄 (설정에서 끌 수 있음)
    if sent:
        if value and hmac.compare_digest(value.encode(), pw.encode()):
            st.session_state.authed = True
            st.session_state.pop("guest", None)
            st.session_state.pop("login_failed", None)
        elif value and guest.check(value):  # 2026-12-22 외부(위탁) 입력 전용 로그인
            st.session_state.authed = True
            st.session_state.guest = True
            st.session_state.me = guest.writer()
            st.session_state.pop("login_failed", None)
        else:
            st.session_state.login_failed = True
        st.rerun()
    return False


def _undo() -> None:
    label = db.undo_last()
    if label:
        for k in [k for k in st.session_state if str(k).endswith("_editor") or str(k).startswith("cal_ed_")]:
            st.session_state.pop(k, None)
        st.session_state.cal_ver = st.session_state.get("cal_ver", 0) + 1
        st.session_state.entry_ver = st.session_state.get("entry_ver", 0) + 1
        st.session_state.cs_ver = st.session_state.get("cs_ver", 0) + 1
        db.reset_seen()
    st.rerun()


# 다른 메뉴에 다녀와도 기간·필터 선택이 그대로 남도록 (Streamlit은 안 보이는 화면의 선택값을 지움)
KEEP_SUFFIX = ("_kind", "_year", "_month", "_q", "_h", "_week", "_range", "_from", "_to")
KEEP_KEYS = {"dash_to_today", "dash_loc", "dash_use", "dash_kind_eq", "dash_cmp", "dash_only_kpi", "dash_base",
             "rec_eq", "rec_comp", "rec_writer", "rec_cols", "detail_sel", "input_mode", "es_cat", "cb_center"}


def keep_choices() -> None:
    for k in list(st.session_state):
        k = str(k)
        if k in KEEP_KEYS or (k.split("_")[0] in ("dash", "rec", "detail", "itube", "report") and k.endswith(KEEP_SUFFIX)):
            try:
                st.session_state[k] = st.session_state[k]
            except Exception:  # noqa: BLE001 - 값을 다시 넣을 수 없는 위젯은 건너뜀
                pass


PAGES = {
    "현황": [
        st.Page(dashboard.render, title="장비 KPI 현황", url_path="home", default=True),
        st.Page(equip_status.render, title="장비 가동 현황", url_path="status"),
        st.Page(equip_detail.render, title="장비별 가동률", url_path="equip"),
    ],
    "실적": [
        st.Page(input_page.render, title="장비 사용 등록", url_path="input"),
        st.Page(records.render, title="수수료 입력", url_path="records"),
        st.Page(export.render_download, title="i-Tube 제출", url_path="download"),
    ],
    "장비": [
        st.Page(equip_info.render, title="장비 카드", url_path="equip-info"),
        st.Page(maintenance.render, title="유지보수", url_path="maintenance"),
    ],
    "업체": [
        st.Page(cs_view.render, title="CS·교육 활동", url_path="cs"),
        st.Page(quote.render_new, title="견적서 작성", url_path="quote"),
        st.Page(quote.render_ledger, title="견적서 발급대장", url_path="quote-ledger"),
    ],
    "정보": [
        st.Page(equipment.render, title="장비 정보", url_path="equipment"),
        st.Page(companies.render, title="업체 정보", url_path="companies"),
        st.Page(staff.render, title="팀원 정보", url_path="staff"),
    ],
    "관리": [
        st.Page(settings.render, title="설정", url_path="settings"),
        st.Page(settings.render_data, title="가져오기 · 백업", url_path="data"),
        st.Page(trash.render, title="휴지통 · 기록", url_path="trash"),
        st.Page(health_view.render, title="데이터 점검", url_path="check"),
    ],
    # 2026-12-23 노신: 팀이 재미있게 더 자주 들어오게. 앞으로 다른 쉬어가기 메뉴도 여기에
    "쉬어가기": [
        st.Page(lunch_view.render, title="오늘의 점심", url_path="lunch"),
    ],
}
common.PAGES.update({"equip": PAGES["현황"][1], "status": PAGES["현황"][2], "records": PAGES["실적"][1], "input": PAGES["실적"][0],
                     "equipment": PAGES["정보"][0], "equip_info": PAGES["장비"][0],
                     "quote": PAGES["업체"][1]})

# 예전 주소(/dashboard, /calendar …)로 들어와도 "Page not found" 없이 해당 화면이 열리게 하는 숨은 주소
ALIASES = [
    st.Page(equipment.render_prices, title="수수료 단가", url_path="rates"),  # 예전 주소
    st.Page(equipment.render_prices, title="수수료 단가 ", url_path="prices"),  # 예전 주소
    st.Page(dashboard.render, title="장비 KPI 현황", url_path="dashboard"),
    st.Page(equip_status.render_chargers, title="장비 가동 현황 ", url_path="chargers"),  # 2026-11-21 충방전기 현황 → 장비 가동 현황
    st.Page(input_page.render, title="장비 사용 등록", url_path="calendar"),
    st.Page(input_page.render, title="장비 사용 등록", url_path="entry"),
    st.Page(export.render_itube, title="i-Tube 장비일지", url_path="export"),
    # 메뉴에서 뺀 화면 (2026-11-04). 주소로는 계속 열리고, 메뉴에 다시 넣으려면 PAGES 로 옮기면 됨.
    st.Page(export.render_itube, title="i-Tube 장비일지", url_path="itube"),
    st.Page(export.render_report, title=w("가동률 분석 보고서"), url_path="report"),
]


# 왼쪽 메뉴 아이콘 · 묶음별 파스텔 색 (2026-11-06 디자인 통일)
NAV_ICONS = {
    "장비 KPI 현황": ":material/space_dashboard:", "장비별 가동률": ":material/speed:", "장비 가동 현황": ":material/monitor_heart:",
    "장비 사용 등록": ":material/edit_calendar:", "수수료 입력": ":material/payments:", "i-Tube 제출": ":material/upload_file:",
    "장비 카드": ":material/precision_manufacturing:", "유지보수": ":material/build:",
    "CS·교육 활동": ":material/handshake:", "견적서 작성": ":material/request_quote:", "업체 정보": ":material/apartment:",
    "장비 정보": ":material/inventory_2:", "수수료 단가": ":material/sell:", "팀원 정보": ":material/group:",
    "설정": ":material/settings:", "가져오기 · 백업": ":material/cloud_sync:", "휴지통 · 기록": ":material/delete:", "데이터 점검": ":material/fact_check:",
}
NAV_COLORS = [("#5B6CFF", "#E9EBFF"), ("#E0628F", "#FDE8F0"), ("#17936A", "#DFF5EC"),
              ("#D9821A", "#FDEFD9"), ("#8B5CF6", "#EFE8FE"), ("#5F6B85", "#ECEFF5")]


_LATE: dict = {}  # 화면을 다 그린 뒤 채울 '데이터 점검 (n)' 메뉴 자리


def _late_badge() -> None:
    """화면을 다 그린 뒤 데이터 점검 건수를 세어 메뉴 글자를 고침 (실패해도 화면은 그대로)."""
    slot, p = _LATE.pop("slot", None), _LATE.pop("page", None)
    if slot is None:
        return
    try:
        n = health_view.badge()
    except Exception:  # noqa: BLE001
        return
    st.session_state["_chk_n"] = n
    slot.page_link(p, label=p.title + (f" ({n})" if n else ""))


def sidebar(local: bool) -> None:
    with st.sidebar:
        ui_style.sidebar_brand()
        css = []
        for gi, (group, pages) in enumerate(PAGES.items()):
            if group == "쉬어가기" and not db.get_settings().get("lunch_on", True):
                continue  # 설정에서 끔
            if group == "쉬어가기":
                css.append(lunch_view.nav_css())
            fg, bg = NAV_COLORS[gi % len(NAV_COLORS)]
            ui_style.nav_group(group)
            for p in pages:
                label = p.title
                if p.url_path == "check":  # 확인할 실적이 있으면 메뉴에 건수 (2026-11-20)
                    # 2026-12-14 속도: 저장 직후처럼 아직 안 센 때는 화면을 먼저 그리고, 건수는 화면 뒤에 셈 (_late_badge)
                    try:
                        n_chk = health_view.badge_ready()
                    except Exception:  # noqa: BLE001 - 점검이 실패해도 메뉴는 그대로
                        n_chk = 0
                    if n_chk is None:
                        n_chk = st.session_state.get("_chk_n", 0)
                        _LATE["slot"] = st.empty()
                        _LATE["page"] = p
                    st.session_state["_chk_n"] = n_chk
                    label += f" ({n_chk})" if n_chk else ""
                    (_LATE["slot"] if "slot" in _LATE else st).page_link(p, label=label)
                    continue
                st.page_link(p, label=label)  # 2026-11-10 아이콘 없이 글자만 (깔끔하게)
                css.append(f'[data-testid="stSidebar"] a[href="{p.url_path}"] {{--nc:{fg};--nb:{bg};}}')
        # 지금 화면 메뉴 강조 (Streamlit 은 aria-current 를 달지 않아 주소로 고름)
        cur = "" if getattr(pg, "_default", False) else pg.url_path
        on = f'[data-testid="stSidebar"] a[href="{cur}"]'
        css.append(f'{on} {{background: #FDF2EE !important;}} {on} p {{color: #D97757 !important; font-weight: 700 !important;}} '
                   f'{on} [data-testid="stIconMaterial"] {{color: #D97757 !important;}}')
        # 2026-11-10 메뉴 앞 작은 점 (지금 화면은 테라코타로 빛남)
        lk = '[data-testid="stSidebar"] [data-testid="stPageLink"] a'
        css.append(f'{lk} span::before {{display:none !important;}} '
                   f'{lk}::before {{content:""; width:6px; height:6px; border-radius:50%; background:#D6D2C8; flex:none; '
                   f'transition:all .2s ease;}} {lk}:hover::before {{background:#736F66;}} '
                   f'{on}::before {{background:#D97757 !important; box-shadow:0 0 0 3px rgba(217,119,87,.2);}}')
        st.markdown("<style>" + "".join(css) + "</style>", unsafe_allow_html=True)
        last = db.last_undo()
        if last:
            st.markdown('<div style="height:1.2rem"></div>', unsafe_allow_html=True)
            st.divider()
            if st.button("마지막 작업 되돌리기", icon=":material/undo:", key="undo_side",
                         help=f"{last['at']:%H:%M} {last['label']}을(를) 취소합니다. "
                              "여러 번 누르면 그 전 작업도 차례로 취소됩니다."):
                _undo()
        ui_style.sidebar_logo()


# 주소(예: /input)로 바로 들어와도 접속 뒤에 그 화면이 열리도록 먼저 등록
# 2026-12-22 외부(위탁) 로그인: 장비 사용 등록 한 화면만 등록 → 다른 주소는 Streamlit 에 없는 화면
if guest.on():
    pg = st.navigation([st.Page(guest_view.render, title="장비 사용 등록", url_path="input", default=True)],
                       position="hidden")
else:
    pg = st.navigation({**PAGES, "": ALIASES}, position="hidden")

if check_password():
    try:
        db.get_store()
    except db.StorageError as e:
        st.error(f"데이터 저장소(구글 시트)에 연결하지 못했습니다. 잠시 뒤 새로고침해 보세요.\n\n자세한 내용: {e}")
        st.stop()
    if st.query_params.get("reload") == "1":
        # 2026-11-18: 구글 시트를 직접 고친 뒤 앱에 바로 보이게 (주소 끝에 ?reload=1). 평소엔 30분마다 새로 읽음
        db.clear_caches()
        del st.query_params["reload"]
    local = db.is_local()
    if guest.on():  # 외부 로그인: 왼쪽 메뉴 없이 (메뉴 자체를 그리지 않음)
        guest_view.hide_sidebar()
    else:
        sidebar(local)
    if local:
        st.warning("구글 시트가 연결되지 않아 임시 저장 중입니다. 앱이 재시작되면 데이터가 지워질 수 있습니다.")
    keep_choices()
    # 2026-11-24 동시에 고치기: 메뉴를 옮기면 그 화면에서 본 값부터 새로 기억 (core.db 동시에 고치기 막기)
    st.session_state["_page_entered"] = st.session_state.get("_page") != pg.url_path  # 다른 메뉴에서 막 들어옴
    if st.session_state.get("_page") != pg.url_path:
        db.reset_seen(keep_opened=True)
        if "_page" in st.session_state:
            st.session_state.pop("_conflict", None)
        st.session_state["_page"] = pg.url_path
        common.close_cards()  # 2026-12-15 사용자: 메뉴에 들어오면 입력 카드는 닫힌 채로
    common.conflict_notice()
    pg.run()
    if not guest.on():
        _late_badge()
