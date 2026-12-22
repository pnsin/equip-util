"""외부(위탁) 로그인 화면: 장비 사용 등록(문백 장비만) 한 화면 (core/guest.py)."""
import streamlit as st

from core import guest
from views import calendar_entry


def hide_sidebar() -> None:
    st.markdown("<style>[data-testid='stSidebar'],[data-testid='stSidebarCollapsedControl'],"
                "[data-testid='stExpandSidebarButton']{display:none !important}</style>", unsafe_allow_html=True)


def _logout() -> None:
    for k in list(st.session_state):
        st.session_state.pop(k, None)


# 2026-12-22 사용자: 빈 공간을 줄이고 한 화면에 쏙 → 위쪽 여백·제목 줄을 줄이고, 표 폭과 줄 높이를 줄임
_CSS = """<style>
[data-testid='stHeader'],[data-testid='stToolbar'],[data-testid='stDecoration']{display:none !important}
.block-container,.stApp:not(:has(.login-bg, .login-preview-bg)) [data-testid='stMainBlockContainer'].block-container{padding-top:.8rem !important;padding-bottom:1rem !important;max-width:1320px !important}
[data-testid='stMainBlockContainer']>[data-testid='stVerticalBlock']{gap:0 !important}
.st-key-guest_bar{margin-bottom:.5rem}
.st-key-guest_bar .g-t{font-size:1.25rem;font-weight:800;color:#2B2925}
.st-key-guest_bar .g-s{color:#736F66;font-size:.82rem;margin-left:.6rem}
.st-key-cal_toprow{display:none !important}
/* 2026-12-22 사용자: 브라우저 125%로 본 크기가 딱 좋음 → 큰 모니터에서는 100%에서도 그 크기로.
   작은 화면이나 이미 브라우저를 키운 화면은 조건에 안 걸려 그대로 (두 번 커지지 않음) */
@media (min-width:1700px) and (min-height:1180px){.stApp [data-testid='stMainBlockContainer'].block-container{zoom:1.25}}
</style>"""


def render() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)
    with st.container(key="guest_bar", horizontal=True, vertical_alignment="center"):
        st.markdown(f"<span class='g-t'>장비 사용 등록</span><span class='g-s'>{guest.writer()} · 문백 장비</span>",
                    unsafe_allow_html=True)
        st.space("stretch")
        st.button("나가기", icon=":material/logout:", key="guest_out", type="tertiary", on_click=_logout)
    calendar_entry.render(header=False)
