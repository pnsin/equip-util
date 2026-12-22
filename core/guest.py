"""외부(위탁) 입력 전용 로그인 (2026-12-22 사용자: 외부 업체는 문백 장비 사용 등록만 입력, 다른 화면은 못 보게).

- 설정 탭 guest_pw_hash = 외부용 비밀번호의 sha256 (비어 있으면 외부 로그인 꺼짐). 팀 비밀번호는 그대로.
- 외부로 들어오면 장비 사용 등록 한 화면만 등록되고(다른 주소는 없는 화면), 왼쪽 메뉴도 없음.
- 보이는 장비 = 배터리연구지원센터(문백) 장비만: 제조(문백) + 문백 충방전기.
"""
from __future__ import annotations

import hashlib
import hmac

import pandas as pd
import streamlit as st

from core import db

STAFF = "박노신"  # 외부가 넣은 실적의 TP 담당자 (문백 담당)


def hash_pw(pw: str) -> str:
    return hashlib.sha256(("equip-guest|" + pw).encode()).hexdigest()


def check(pw: str) -> bool:
    want = db.to_str(db.get_settings().get("guest_pw_hash"))
    return bool(want and pw) and hmac.compare_digest(hash_pw(pw), want)


def writer() -> str:
    name = db.to_str(db.get_settings().get("guest_name")) or "위탁업체"
    return f"외부({name})"


def company() -> str:
    """외부가 고를 수 있는 사용 업체 (2026-12-22 사용자: 다른 업체는 안 보이게). 설정 guest_company."""
    return db.to_str(db.get_settings().get("guest_company"))


def on() -> bool:
    return bool(st.session_state.get("guest"))


def scope_ids(eq: pd.DataFrame) -> set[int]:
    """외부가 볼 수 있는 장비 = 문백(배터리연구지원센터) 장비와 그 세부장비."""
    cen = db.equip_centers(eq)
    return {i for i, c in cen.items() if db.center_short(c) == "문백"}


BUSY = "충북TP"  # 2026-12-22 사용자: 실제 사용 업체명은 외부가 알면 안 됨 → 팀 실적은 모두 이 이름으로만 (ui_style.BUSY_NAME 과 같음)
# 팀 실적에서 지우는 칸 (업체·연락처·내용·수수료). 시간·장비·챔버·채널은 겹침 확인에 필요해서 남김
_HIDE = {"company": BUSY, "brn": "", "dept": "", "industry": "", "item": "", "sub_item": "", "product": "",
         "detail": "", "purpose_detail": "", "etc": "", "fee": 0, "fee_log": "", "created_by": "", "updated_by": "", "samples": 0}


def mine(logs: pd.DataFrame) -> pd.Series:
    """외부 로그인으로 넣은 실적인지 (입력자 = '외부(…)')."""
    col = logs["entered_by"] if "entered_by" in logs else pd.Series([""] * len(logs), index=logs.index)
    return col.map(db.to_str).str.startswith("외부(")


def limit(eq: pd.DataFrame, logs: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """외부 화면용: 문백 장비와 그 실적만. 팀이 넣은 실적은 업체명·내용 없이 '충북TP'로 (2026-12-22 사용자 B안)."""
    ids = scope_ids(eq)
    eq = eq[eq["id"].astype(int).isin(ids)].reset_index(drop=True)
    logs = logs[pd.to_numeric(logs["equip_id"], errors="coerce").isin(ids)].reset_index(drop=True).copy()
    other = ~mine(logs)
    for k, v in _HIDE.items():
        if k in logs:
            logs.loc[other, k] = v
    return eq, logs


def can_touch(log_ids) -> bool:
    """외부가 고치거나 지우거나 복사할 수 있는 실적인지 (자기가 넣은 문백 실적만). 팀 로그인은 늘 True."""
    if not on():
        return True
    want = {int(i) for i in log_ids if i not in (None, "")}
    if not want:
        return True
    logs = db.load_logs()
    hit = logs[logs["id"].astype(int).isin(want)]
    ok = scope_ids(db.load_equipment())
    return len(hit) == len(want) and bool(mine(hit).all()) and \
        bool(pd.to_numeric(hit["equip_id"], errors="coerce").isin(ok).all())
