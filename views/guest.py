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


def render() -> None:
    with st.container(key="guest_bar", horizontal=True, vertical_alignment="center"):
        st.markdown(f"<span style='color:#736F66;font-size:.85rem'>{guest.writer()} · 문백 장비 입력 전용</span>",
                    unsafe_allow_html=True)
        st.space("stretch")
        st.button("나가기", icon=":material/logout:", key="guest_out", type="tertiary", on_click=_logout)
    calendar_entry.render()
