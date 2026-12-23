"""데이터 저장소.

secrets 에 [gsheets] spreadsheet_id 와 [gcp_service_account] 가 있으면 구글 시트에 저장하고,
없으면 data/ 폴더의 CSV 파일에 저장합니다 (내 PC에서 시험할 때).

구글 시트 구조: 탭 5개 (장비 / 업체 / 담당자 / 사용실적 / 설정). 없는 탭은 처음 연결할 때 자동으로 만듭니다. 1행 열 제목은 바꾸거나 옮기면 안 됩니다.
사용실적 탭의 '장비명(참고)' 열은 사람이 보기 위한 사본이며 프로그램은 읽지 않습니다.
"""
from __future__ import annotations

import datetime as dt
import re
import io
import json
import os
import threading
import time

import pandas as pd
import streamlit as st

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")

# 테이블: (탭 이름, [(내부 키, 시트 열 제목)])
TABLES = {
    "equipment": ("장비", [
        ("id", "ID"), ("name", "장비명"), ("code", "장비번호"), ("kind", "장비구분"),
        ("annual_hours", "연간기준시간"), ("acquired_on", "도입일"), ("retired_on", "불용일"),
        ("in_kpi", "가동률산정"), ("manager", "담당자"), ("note", "비고"),
        # 아래는 2026-11 추가 (장비 현황 엑셀 항목). 새 열은 항상 맨 뒤에만 덧붙임
        ("nfec", "국가연구시설장비번호"), ("model", "모델명"), ("location", "장비위치"), ("use", "장비용도"),
        # 2026-11-04 장비 분류 (장비 리스트 엑셀 '내부기준' 탭). 상위장비ID 로 장비 › 세부장비 › 세세부를 잇습니다.
        ("parent_id", "상위장비ID"), ("group", "대분류"), ("species", "주장비(종)"), ("category", "구분"),
        ("asset_no", "자산번호"), ("qty", "대수"), ("maker", "제조사"), ("vendor", "구매처"),
        ("system", "시스템 구성"), ("order", "순서"),
        # 2026-11-19 주간업무보고 분류 (비우면 소속 장비 → 대분류를 따름, core/report.py)
        ("report_cat", "보고분류"),
    ]),
    "companies": ("업체", [
        ("id", "ID"), ("name", "기업명"), ("brn", "사업자등록번호"), ("contact", "담당자"),
        ("phone", "연락처"), ("industry", "업종"), ("item", "품목"), ("sub_item", "세부품목"), ("note", "비고"),
    ]),
    "staff": ("담당자", [
        ("id", "ID"), ("name", "이름"), ("phone", "연락처"), ("email", "이메일"), ("role", "담당업무"),
        ("active", "재직"), ("note", "비고"),
        # 2026-11-04 팀원 명단(부서·팀·파트) 추가. 새 열은 항상 맨 뒤에만 덧붙임
        # 화면에서는 '파트' 대신 '담당업무'(role)를 쓰고 '재직'은 숨김 (모두 재직으로 저장). 열은 시트 호환 때문에 남겨 둠
        ("dept", "부서"), ("team", "팀"), ("part", "파트"),
        ("title", "직급"), ("birthday", "생일"),  # 2026-11-05 추가
    ]),
    "usage": ("사용실적", [
        ("id", "ID"), ("equip_id", "장비ID"), ("equip_ref", "장비명(참고)"),
        ("purpose", "사용목적"), ("usage_type", "활용유형"), ("company", "사용기관 기업명"),
        ("brn", "사업자등록번호"), ("dept", "내부부서명"), ("industry", "업종"), ("item", "품목"),
        ("sub_item", "세부품목"), ("product", "제품명"), ("samples", "시료수"), ("disclose", "세부지원공개여부"),
        ("detail", "세부지원내용"), ("start_date", "사용시작일"), ("end_date", "사용종료일"),
        ("include_holidays", "휴무일자포함"), ("hours", "사용시간"), ("fee", "사용료"),
        ("purpose_detail", "사용목적(상세)"), ("etc", "기타"), ("created_by", "작성자"),
        ("created_at", "작성일시"), ("updated_at", "수정일시"),
        # 2026-11 추가. 새 열은 항상 맨 뒤에만 덧붙임
        ("updated_by", "수정자"),
        # 2026-11-04 충방전기 챔버 (챔버구성 탭 ID, 쉼표로 여러 개) · 채널 일부만 쓸 때 (예: 1-8)
        ("chambers", "챔버ID"), ("ch_part", "채널(일부)"),
        # 몇 달짜리 기간 실적은 i-Tube 규칙(같은 해 · 2개월 이내) 때문에 달마다 한 줄씩 나눠 저장하고 같은 묶음ID로 이음
        ("series", "묶음ID"),
        # 2026-11-05 수수료를 나눠·늦게 받을 때 받은 내역 (JSON: [{"date","amount","memo"}]). 사용료 = 합계
        ("fee_log", "수수료 받은 내역"),
        # 2026-12-22 외부(위탁) 로그인으로 넣은 실적 = '외부(업체명)'. 팀이 넣은 실적은 비어 있음 (core/guest.py)
        ("entered_by", "입력자"),
    ]),
    # 충방전기 챔버 구성 (건물 › 장비명 › 싸이클러 › 챔버 › 채널). 예전 '충방전기 장비사용 현황표' 엑셀과 같은 모양
    "channels": ("챔버구성", [
        ("id", "ID"), ("equip_id", "장비ID"), ("center", "건물"), ("unit", "장비명"), ("cycler", "싸이클러"),
        ("chamber", "챔버"), ("channels", "채널 no."), ("ch_count", "채널수"), ("order", "순서"),
    ]),
    # 2026-11-04 견적서: 장비 단가 (시간당). 장비ID 가 비어 있으면 장비 목록에 없는 시험·기타 항목 (클린룸, 시험 종류별 단가 등)
    "rates": ("장비단가", [
        ("id", "ID"), ("equip_id", "장비ID"), ("name", "견적서 장비명"), ("spec", "용량"), ("unit", "단위"),
        ("price_req", "의뢰 단가"), ("price_self", "직접 단가"), ("note", "비고"), ("order", "순서"),
        ("retired", "불용"),  # 2026-11-19: Y = 불용 장비의 시험·기타 단가 (견적서·장비 목록에서 숨김, 기록은 남김)
    ]),
    # 발급한 견적서 (발급대장 한 줄 = 한 행). data = 견적서 내용 전체(JSON) — 다시 열거나 PDF 를 다시 만들 때 씀
    "quotes": ("견적서", [
        ("id", "ID"), ("seq", "No."), ("no", "견적번호"), ("issued_on", "발급일자"), ("company", "업체명"),
        ("equip_text", "기기명"), ("model", "모델명"), ("requester", "의뢰자"), ("region", "광역/도"),
        ("amount", "계(VAT별도)"), ("amount_vat", "계(부가세 포함)"), ("status", "진행여부"), ("writer", "발행자"),
        ("note", "비고"), ("form", "양식"), ("title", "제목"), ("data", "내용"), ("created_at", "작성일시"),
        ("updated_at", "수정일시"),
    ]),
    # 2026-11-04 장비 정보 › 유지보수: 언제 · 누가 · 어떤 장비에 · 어떤 유지보수를 했는지 (단순 기록)
    "maint": ("유지보수", [
        ("id", "ID"), ("date", "날짜"), ("equip_id", "장비ID"), ("equip_ref", "장비명(참고)"),
        ("kind", "종류"), ("content", "내용"), ("staff", "담당자"), ("note", "비고"),
        ("cost", "비용(원)"),  # 2026-11-05 추가
        # 2026-12-10 기관 '유지보수 현황' 엑셀 양식에 맞춤 (date 는 이제 화면에 없는 등록일, kind·note·cost 는 안 씀)
        ("year", "유지보수연도"), ("purpose", "구입용도"), ("doc", "기안문"), ("cost_k", "유지보수비용(천원)"),
        # 2026-12-10 팀 유지보수 관리 시트 칸 (고장·수리 이력). content = 수리내용(= 기관 양식 '유지보수 유형'), note = 비고
        ("sub", "세부장비"), ("fail_date", "고장발생일"), ("fail", "고장내용"), ("fix_date", "수리일자"),
        ("vendor", "수리업체"), ("done", "완료여부"),
    ]),
    # 2026-11-04 CS활동 (업체 대상 문의·방문·기술지원 등). 관련 장비는 장비ID를 쉼표로 이어 저장
    "cs": ("CS활동", [
        ("id", "ID"), ("date", "활동일"), ("kind", "유형"), ("title", "제목"), ("company", "업체"),
        ("contact", "업체 담당자"), ("staff", "우리 담당자"), ("equip_ids", "관련 장비ID"),
        ("equip_ref", "관련 장비(참고)"), ("content", "내용"), ("action", "조치·결과"), ("status", "상태"),
        ("follow_up", "후속 일정"), ("created_by", "작성자"), ("created_at", "작성일시"),
        ("updated_at", "수정일시"), ("updated_by", "수정자"),
        # 2026-12-10 구분(문의 / 교육/투어)·기간 끝·인원·연락처·이메일 (예전 열 뒤에 덧붙임)
        ("category", "구분"), ("end_date", "종료일"), ("people", "인원"), ("phone", "연락처"), ("email", "이메일"),
        ("center", "센터"),  # 2026-12-10 사용자: 입력 창에서 센터 선택
    ]),
    # 2026-11-05 재무팀 매출장 (재단 재무팀이 누적해서 보내 주는 엑셀). key = 같은 줄을 알아보는 고유값 (중복 방지)
    "fee_ledger": ("재무팀매출장", [
        ("id", "ID"), ("key", "고유키"), ("tax_date", "세금일자"), ("team", "팀명"), ("staff", "담당자"),
        ("company", "업체명"), ("brn", "사업자번호"), ("item", "발행내역"), ("supply", "공급가"), ("vat", "부가세"),
        ("total", "합계"), ("paid1_date", "입금일자(1차)"), ("paid1", "입금금액(1차)"), ("paid2_date", "입금일자(2차)"),
        ("paid2", "입금금액(2차)"), ("unpaid", "미수금"), ("imported_at", "올린시각"),
        ("report_cat", "보고분류"),  # 2026-11-19 비우면 발행내역으로 자동 분류 (core/report.py)
    ]),
    # 지운 행을 보관했다가 '관리 › 휴지통 · 기록'에서 되살림 (data = 원래 행, JSON)
    "trash": ("휴지통", [
        ("id", "ID"), ("deleted_at", "지운 시각"), ("deleted_by", "지운 사람"), ("table", "종류"),
        ("summary", "내용"), ("data", "원본"),
    ]),
    # 누가 언제 무엇을 바꿨는지
    "history": ("수정기록", [
        ("at", "시각"), ("who", "누가"), ("action", "작업"), ("target", "대상"), ("summary", "내용"),
    ]),
    "settings": ("설정", [("key", "항목"), ("value", "값")]),
    # 2026-11-04 '장비 정보' 화면: 장비 한 대의 사양 · 자료(링크) · 사진 · 메모. equip_id = 장비 탭 ID
    "equip_specs": ("장비사양", [("id", "ID"), ("equip_id", "장비ID"), ("item", "항목"), ("value", "값"),
                               ("order", "순서")]),
    "equip_docs": ("장비자료", [("id", "ID"), ("equip_id", "장비ID"), ("kind", "종류"), ("title", "제목"),
                              ("url", "링크"), ("note", "메모"), ("order", "순서")]),
    # 사진은 앱에서 줄여 글자(base64 JPEG)로 저장. 셀 한도(50,000자) 안에 들게 줄임
    "equip_photos": ("장비사진", [("id", "ID"), ("equip_id", "장비ID"), ("title", "설명"), ("order", "순서"),
                                ("thumb", "작은사진"), ("photo", "사진"), ("created_at", "올린시각"),
                                ("created_by", "올린사람")]),
    # 2026-11-05 장비 히스토리 (고장·문제 이력을 타임라인처럼 쌓음). 사진은 장비사진처럼 base64
    "equip_history": ("장비히스토리", [("id", "ID"), ("equip_id", "장비ID"), ("date", "날짜"), ("content", "내용"),
                                     ("thumb", "작은사진"), ("photo", "사진"), ("created_at", "작성일시"),
                                     ("created_by", "작성자")]),
    # 2026-12-23 쉬어가기 › 오늘의 점심 (core/lunch.py). 장비 데이터와 따로 — 빼려면 이 두 줄과 core/lunch.py 만 지우면 됨
    "lunch_places": ("점심맛집", [("id", "ID"), ("name", "가게"), ("cat", "분류"), ("menu", "대표 메뉴"), ("area", "동네"),
                                ("addr", "주소"), ("tags", "어울리는 날"), ("icon", "그림"), ("status", "상태"),
                                ("likes", "추천한 사람"), ("added_by", "넣은 사람"), ("created_at", "넣은 시각"), ("note", "메모")]),
    "lunch_votes": ("점심투표", [("id", "ID"), ("date", "날짜"), ("place_id", "가게ID"), ("who", "누가"), ("at", "시각")]),
    # 장비마다 한 줄 (id = 장비ID)
    "equip_notes": ("장비메모", [("id", "장비ID"), ("caution", "사용 시 주의"), ("contact", "A/S 연락처"),
                               ("updated_at", "수정일시"), ("updated_by", "수정자")]),
}
INFO_TABS = ("equip_specs", "equip_docs", "equip_photos", "equip_notes")

DEFAULT_SETTINGS = {
    "org_name": "차세대에너지센터 배터리산업팀",  # 2026-12-22: 팀 이름 바뀜 (차세대전지팀 → 배터리산업팀)
    "org_suffix": "배터리연구지원센터",
    "dept_default": "차세대에너지센터",
    "annual_hours": 2000,
    "target_util": 60.0,
    "alloc_mode": "spread",  # spread: 기간에 고르게 배분 / start: 시작일에 전부 반영
    "members": [],
    "template_b64": "",
    # 대시보드 보기 설정 (설정 화면에서 바꿈)
    "idle_days": 90,          # 이 날수 넘게 안 쓴 장비를 저활용·유휴 후보로
    "chart_top": 25,          # 장비별 그래프에 보여 줄 최대 대수
    "default_period": "월",   # 대시보드를 열 때 기간 단위
    "quote_next_seq": 145,
    "lunch_on": True,         # 2026-12-23 쉬어가기 › 오늘의 점심 보이기 (끄면 메뉴·접속 화면 한 줄 숨김)
    "health_ok": {},          # 데이터 점검에서 '확인'한 참고 실적 {항목: {실적 ID: 확인한 날}} (2026-11-24)    # 앱에 저장된 올해 견적서가 없을 때 쓸 다음 견적 번호 (2026 엑셀 대장이 144번까지)
}

CHUNK = 40000  # 구글 시트 셀 한도(50,000자)보다 작게 나눠 저장
LOG_FIELDS = [k for k, _ in TABLES["usage"][1] if k not in ("id", "equip_ref", "created_at", "updated_at", "updated_by")]


class StorageError(Exception):
    pass


def cols(t: str) -> list[str]:
    return [k for k, _ in TABLES[t][1]]


def heads(t: str) -> list[str]:
    return [h for _, h in TABLES[t][1]]


# ── 값 정리 도우미 ──────────────────────────────────────────────

def to_records(df: pd.DataFrame) -> list[dict]:
    """df.to_dict("records") 와 같은 값 (글자 열이 많은 표에서 5~10배 빠름, 2026-12-22)."""
    names = list(df.columns)
    cols_ = []
    for i in range(len(names)):
        v = df.iloc[:, i].tolist()
        if getattr(df.dtypes.iloc[i], "na_value", None) is pd.NA:  # Int64 같은 열의 빈칸은 to_dict 처럼 None
            v = [None if x is pd.NA else x for x in v]
        cols_.append(v)
    return [dict(zip(names, r)) for r in zip(*cols_)]


def to_date(v) -> dt.date | None:
    if v is None or v == "":
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    try:
        return pd.Timestamp(v).date()
    except Exception:
        return None


def to_num(v, default=None):
    if v is None or v == "":
        return default
    try:
        if pd.isna(v):
            return default
    except (TypeError, ValueError):
        pass
    try:
        return float(str(v).replace(",", "")) if isinstance(v, str) else float(v)
    except (TypeError, ValueError):
        return default


def to_str(v) -> str:
    if v is None:
        return ""
    try:
        if pd.isna(v):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def digits(v) -> str:
    return "".join(ch for ch in to_str(v) if ch.isdigit())


def _cell(v):
    """시트에 쓸 값. 날짜는 'YYYY-MM-DD' 글자로, 빈 값은 ''."""
    if v is None:
        return ""
    if isinstance(v, bool):
        return "Y" if v else "N"
    if isinstance(v, (dt.datetime, pd.Timestamp)):
        if pd.isna(v):
            return ""
        return v.strftime("%Y-%m-%d %H:%M:%S") if (v.hour or v.minute or v.second) else v.strftime("%Y-%m-%d")
    if isinstance(v, dt.date):
        return v.isoformat()
    try:
        if pd.isna(v):
            return ""
    except (TypeError, ValueError):
        pass
    if hasattr(v, "item"):  # numpy 숫자
        v = v.item()
    if isinstance(v, float) and v.is_integer():
        return int(v)
    return v


def _rows(t: str, records: list[dict]) -> list[list]:
    return [[_cell(r.get(c)) for c in cols(t)] for r in records]


# ── 저장소 (구글 시트 / CSV) ─────────────────────────────────────

def explain_error(e: Exception) -> str:
    code = getattr(getattr(e, "response", None), "status_code", None)
    text = str(e)
    if type(e).__name__ == "SpreadsheetNotFound" or code == 404:
        return ("스프레드시트를 찾을 수 없습니다. secrets의 spreadsheet_id를 확인하고, "
                "서비스 계정 이메일을 시트에 '편집자'로 공유했는지 확인하세요.")
    if code == 403 and ("has not been used" in text or "SERVICE_DISABLED" in text):
        return "Google Sheets API가 사용 설정되지 않았습니다. 구글 클라우드 콘솔에서 Google Sheets API를 사용 설정하세요."
    if code == 403:
        return "시트 접근 권한이 없습니다. 서비스 계정 이메일을 시트에 '편집자'로 공유했는지 확인하세요."
    if code == 429:
        return "구글 시트 요청 한도를 초과했습니다. 잠시 후 다시 시도하세요."
    if isinstance(e, (ValueError, KeyError)):
        return f"서비스 계정 인증 정보 형식이 올바르지 않습니다 ({type(e).__name__}). secrets의 [gcp_service_account]를 확인하세요."
    return f"구글 시트에 연결하지 못했습니다 ({type(e).__name__}). 네트워크와 인증 설정을 확인하세요."


def _call(fn, *args, **kw):
    """구글 API 호출. 한도·서버 오류는 최대 5회 재시도."""
    delay = 1.5
    for attempt in range(5):
        try:
            return fn(*args, **kw)
        except Exception as e:  # noqa: BLE001
            code = getattr(getattr(e, "response", None), "status_code", None)
            if code in (429, 500, 502, 503, 504) and attempt < 4:
                time.sleep(delay)
                delay *= 2
                continue
            raise StorageError(explain_error(e)) from e


def _frame(t: str, values: list[list]) -> pd.DataFrame:
    """시트 글자 → 표 (1행 = 열 제목, 빈 줄은 뺌)."""
    n = len(cols(t))
    rows = [([("" if c is None else str(c)) for c in r] + [""] * n)[:n]
            for r in values[1:] if any(str(c).strip() for c in r if c is not None)]
    return pd.DataFrame(rows, columns=cols(t))


def _cell_value(v) -> dict:
    """appendCells 용 칸 값 (values API 의 RAW 와 같게: 글자는 글자 그대로, 숫자는 숫자)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return {"userEnteredValue": {"stringValue": "" if v is None else str(v)}}
    return {"userEnteredValue": {"numberValue": v}}


def _apply_append(t: str, df: pd.DataFrame, rows: list[list]) -> pd.DataFrame:
    add = _frame(t, [heads(t)] + list(rows))
    return pd.concat([df, add], ignore_index=True) if len(add) else df


def _apply_update(t: str, df: pd.DataFrame, rows: dict[str, list]) -> pd.DataFrame:
    if not rows:
        return df
    df = df.copy()
    new = _frame(t, [heads(t)] + list(rows.values()))
    pos = {str(v).strip(): i for i, v in enumerate(df["id"])}
    for _, r in new.iterrows():
        i = pos.get(str(r["id"]).strip())
        if i is not None:
            df.iloc[i] = r.values
    return df


class SheetStore:
    label = "구글 시트"
    persistent = True

    def __init__(self, service_account_info: dict, spreadsheet_id: str):
        try:
            import gspread
            client = gspread.service_account_from_dict(
                dict(service_account_info), scopes=["https://www.googleapis.com/auth/spreadsheets"])
            self.ss = client.open_by_key(spreadsheet_id)
        except Exception as e:  # noqa: BLE001
            raise StorageError(explain_error(e)) from e
        existing = {w.title: w for w in _call(self.ss.worksheets)}
        self.ws = {}
        # 2026-11-18 속도: 탭마다 1행을 따로 읽지 않고 요청 한 번으로 모든 탭의 1행을 읽음 (첫 접속 약 5초 → 1초 안쪽)
        have = [title for t, (title, _) in TABLES.items() if title in existing]
        firsts: dict[str, list] = {}
        if have:
            res = _call(self.ss.values_batch_get, ["'" + x.replace("'", "''") + "'!1:1" for x in have])
            vrs = res.get("valueRanges", [])
            firsts = {x: ((vrs[i].get("values") or [[]])[0] if i < len(vrs) else []) for i, x in enumerate(have)}
        for t, (title, _) in TABLES.items():
            head = heads(t)
            ws = existing.get(title)
            if ws is None:
                ws = _call(self.ss.add_worksheet, title=title, rows=500, cols=len(head))
                _call(ws.update, values=[head], range_name="A1", value_input_option="RAW")
                try:
                    ws.freeze(rows=1)
                except Exception:  # noqa: BLE001 - 고정은 필수가 아님
                    pass
            else:
                first = [str(c).strip() for c in firsts.get(title, [])]
                while first and not first[-1]:  # row_values 처럼 끝의 빈 칸은 뺌
                    first.pop()
                if not first:
                    _call(ws.update, values=[head], range_name="A1", value_input_option="RAW")
                elif len(first) < len(head) and head[:len(first)] == first:
                    # 예전 열 제목 뒤에 새 열이 생긴 경우: 열 제목만 뒤에 덧붙임 (기존 데이터는 그대로)
                    if ws.col_count < len(head):
                        _call(ws.add_cols, len(head) - ws.col_count)
                    _call(ws.update, values=[head], range_name="A1", value_input_option="RAW")
                elif first[:len(head)] != head:
                    raise StorageError(f"구글 시트 '{title}' 탭의 1행 열 제목이 프로그램 기준과 다릅니다. "
                                       f"열 제목을 고치거나 열을 옮기지 마세요. (기대: {', '.join(head[:4])} …)")
            self.ws[t] = ws

    @staticmethod
    def _frame(t: str, values: list[list]) -> pd.DataFrame:
        return _frame(t, values)

    def _keep_order(self, t: str, values: list[list]) -> None:
        """시트의 줄 순서(ID)를 기억: 다음 저장 때 고칠 줄만 골라 읽는 데 씀 (2026-12-14)."""
        if not hasattr(self, "_order"):
            self._order = {}
        self._order[t] = [str(r[0]).strip() if r else "" for r in values[1:]]
        _READ_N.__dict__[t] = len(values)  # 이 스레드가 방금 읽은 줄 수 (_rewrite 가 줄 수를 다시 묻지 않게)

    def read_rows(self, t: str) -> tuple[pd.DataFrame, dict[str, int]]:
        """탭 내용과 ID → 행 번호를 요청 한 번으로 (지우기·고치기 전에 따로 두 번 읽지 않게)."""
        values = _call(self.ws[t].get_all_values)
        self._keep_order(t, values)
        where = {str(r[0]).strip(): i for i, r in enumerate(values, start=1) if i > 1 and r and str(r[0]).strip()}
        return _frame(t, values), where

    def read_some(self, t: str, ids) -> tuple[pd.DataFrame, dict[str, int]]:
        """2026-12-14 속도: 고치거나 지울 줄만 읽음 (탭 전체 대신 ID 열 + 그 줄들, 보통 구글 요청 한 번).
        돌려주는 값은 read_rows 와 같음: (그 줄들의 지금 값, 지금 시트의 ID → 행 번호 전체).
        줄 위치는 기억해 둔 순서로 짐작해 같이 읽고, ID 열로 맞는지 확인해 틀린 줄만 한 번 더 읽음."""
        from gspread.utils import rowcol_to_a1
        want = [str(i).strip() for i in ids if str(i).strip()]
        q = "'" + self.ws[t].title.replace("'", "''") + "'"
        end = "".join(ch for ch in rowcol_to_a1(1, len(cols(t))) if ch.isalpha())
        order = getattr(self, "_order", {}).get(t)
        guess: list[int] = []
        if order is not None:
            at: dict[str, int] = {}
            for i, k in enumerate(order, start=2):
                at[k] = i  # read_rows 와 같게 같은 ID면 마지막 줄
            guess = sorted({at[k] for k in want if k in at})
        res = _call(self.ss.values_batch_get, [f"{q}!A:A"] + [f"{q}!A{r}:{end}{r}" for r in guess])
        vrs = res.get("valueRanges", [])
        col = (vrs[0].get("values") or []) if vrs else []
        self._keep_order(t, col)
        where = {str(r[0]).strip(): i for i, r in enumerate(col, start=1) if i > 1 and r and str(r[0]).strip()}
        got = {r: ((vrs[n].get("values") or [[]])[0] if n < len(vrs) else []) for n, r in enumerate(guess, start=1)}
        rows, miss = {}, []
        for k in want:
            r = where.get(k)
            if r is None:
                continue  # 시트에 없음 (그 사이 지워짐)
            row = got.get(r)
            if row and str(row[0]).strip() == k:
                rows[k] = row
            else:
                miss.append((k, r))
        if miss:  # 짐작이 틀린 줄(시트를 직접 고쳐 줄이 밀림 등)만 한 번 더
            res2 = _call(self.ss.values_batch_get, [f"{q}!A{r}:{end}{r}" for _, r in miss])
            vr2 = res2.get("valueRanges", [])
            for n, (k, r) in enumerate(miss):
                row = (vr2[n].get("values") or [[]])[0] if n < len(vr2) else []
                if row and str(row[0]).strip() == k:
                    rows[k] = row
        width = len(cols(t))
        vals = [heads(t)] + [(list(rows[k]) + [""] * width)[:width] for k in want if k in rows]
        return _frame(t, vals), where

    def read(self, t: str) -> pd.DataFrame:
        values = _call(self.ws[t].get_all_values)
        self._keep_order(t, values)
        return self._frame(t, values)

    def read_many(self, ts: list[str]) -> dict[str, pd.DataFrame]:
        """여러 탭을 구글 API 요청 한 번으로 읽습니다 (탭마다 따로 읽으면 그만큼 기다림)."""
        ranges = ["'" + self.ws[t].title.replace("'", "''") + "'" for t in ts]
        res = _call(self.ss.values_batch_get, ranges)
        vrs = res.get("valueRanges", [])
        out = {}
        for i, t in enumerate(ts):
            vals = vrs[i].get("values", []) if i < len(vrs) else []
            self._keep_order(t, vals)
            out[t] = self._frame(t, vals)
        return out

    def append(self, t: str, rows: list[list]) -> None:
        tok = _dirty(t, wrote=())
        if rows:
            _call(self.ws[t].append_rows, rows, value_input_option="RAW", table_range="A1")
            order = getattr(self, "_order", {}).get(t)
            if order is not None:  # 아래에 붙음 (빈 줄이 끼어 있으면 짐작이 틀릴 수 있으나 저장 때 ID로 다시 확인함)
                order.extend(str(r[0]).strip() for r in rows)
        _applied(t, tok, lambda df: _apply_append(t, df, rows))
        _saw(t, rows)

    def rewrite(self, t: str, rows: list[list]) -> None:
        old = _known_rows(t)  # _dirty 가 기억을 비우기 전에
        tok = _dirty(t)
        self._rewrite(t, rows, old)
        _applied(t, tok, lambda df: _frame(t, [heads(t)] + rows))
        _saw(t, rows, whole=True)

    def _rewrite(self, t: str, rows: list[list], old: int | None = None) -> None:
        """old = 이 저장에서 방금 읽은 시트 줄 수 (모르면 ID 열을 읽어 셈)."""
        ws = self.ws[t]
        n = len(cols(t))
        old = len(_call(ws.col_values, 1)) if old is None else old
        values = [heads(t)] + rows
        values += [[""] * n for _ in range(max(0, old - len(values)))]  # 줄어든 만큼 아래 행 비우기
        if ws.row_count < len(values):
            _call(ws.add_rows, len(values) - ws.row_count)
        _call(ws.update, values=values, range_name="A1", value_input_option="RAW")
        self._keep_order(t, [heads(t)] + rows)

    def _row_numbers(self, t: str) -> dict[str, int]:
        """지금 시트에 있는 ID → 행 번호 (저장 직전에 다시 읽어 다른 사람이 추가한 행도 반영)."""
        ids = _call(self.ws[t].col_values, 1)
        return {str(v).strip(): i for i, v in enumerate(ids, start=1) if i > 1 and str(v).strip()}

    def row_numbers(self, ts: list[str]) -> dict[str, dict[str, int]]:
        """여러 탭의 ID → 행 번호를 요청 한 번으로 (2026-12-22 속도)."""
        res = _call(self.ss.values_batch_get, ["'" + self.ws[t].title.replace("'", "''") + "'!A:A" for t in ts])
        vrs = res.get("valueRanges", [])
        out = {}
        for i, t in enumerate(ts):
            col = (vrs[i].get("values") or []) if i < len(vrs) else []
            self._keep_order(t, col)
            out[t] = {str(r[0]).strip(): k for k, r in enumerate(col, start=1) if k > 1 and r and str(r[0]).strip()}
        return out

    def update_rows(self, t: str, rows: dict[str, list], where: dict[str, int] | None = None) -> int:
        """ID가 같은 행만 고칩니다. 전체를 다시 쓰지 않으므로 동시에 입력한 다른 사람의 행이 지워지지 않습니다.
        where = 방금 read_rows 로 읽은 행 번호 (주면 행 번호를 다시 읽지 않음)."""
        tok = _dirty(t, wrote=rows)
        from gspread.utils import rowcol_to_a1
        where = self._row_numbers(t) if where is None else where
        n = len(cols(t))
        hit = {rid: row for rid, row in rows.items() if rid in where}
        data = [{"range": f"A{where[rid]}:{rowcol_to_a1(where[rid], n)}", "values": [row]} for rid, row in hit.items()]
        if data:
            _call(self.ws[t].batch_update, data, value_input_option="RAW")
        _applied(t, tok, lambda df: _apply_update(t, df, hit))
        _saw(t, list(hit.values()))
        return len(data)

    def delete_ids(self, t: str, ids: list[str], where: dict[str, int] | None = None,
                   trash_rows: list[list] | None = None) -> int:
        """ID 행 지우기. trash_rows 를 주면 휴지통에 넣는 것까지 구글 요청 한 번으로 (2026-11-18)."""
        tok = _dirty(t)
        where = self._row_numbers(t) if where is None else where
        nums = sorted({where[i] for i in ids if i in where}, reverse=True)  # 아래 행부터 지워야 번호가 안 밀림
        reqs = []
        if trash_rows:
            _dirty("trash")
            reqs.append({"appendCells": {"sheetId": self.ws["trash"].id, "fields": "userEnteredValue",
                                         "rows": [{"values": [_cell_value(v) for v in r]} for r in trash_rows]}})
        if nums:
            sid = self.ws[t].id
            reqs += [{"deleteDimension": {"range": {"sheetId": sid, "dimension": "ROWS",
                                                    "startIndex": r - 1, "endIndex": r}}} for r in nums]
        if reqs:
            _call(self.ss.batch_update, {"requests": reqs})
        order = getattr(self, "_order", {}).get(t)
        if order is not None and nums:
            for r in nums:  # 아래 줄부터 (번호가 밀리지 않게)
                if 0 <= r - 2 < len(order):
                    del order[r - 2]
        if trash_rows and getattr(self, "_order", {}).get("trash") is not None:
            self._order["trash"].extend(str(r[0]).strip() for r in trash_rows)
        gone = set(ids)
        _applied(t, tok, lambda df: df[~df["id"].astype(str).str.strip().isin(gone)].reset_index(drop=True))
        _saw(t, gone=ids)
        return len(nums)


class CsvStore:
    label = "로컬 파일 (시험용)"
    persistent = False

    def __init__(self, folder: str):
        self.folder = folder
        os.makedirs(folder, exist_ok=True)

    def _path(self, t: str) -> str:
        return os.path.join(self.folder, f"{t}.csv")

    def read_many(self, ts: list[str]) -> dict[str, pd.DataFrame]:
        return {t: self.read(t) for t in ts}

    def read(self, t: str) -> pd.DataFrame:
        if not os.path.exists(self._path(t)):
            return pd.DataFrame(columns=cols(t))
        df = pd.read_csv(self._path(t), dtype=str, keep_default_na=False)
        return df.reindex(columns=cols(t), fill_value="")

    def append(self, t: str, rows: list[list]) -> None:
        tok = _dirty(t, wrote=())
        df = pd.concat([self.read(t), pd.DataFrame(rows, columns=cols(t)).astype(str)], ignore_index=True)
        df.to_csv(self._path(t), index=False)
        _applied(t, tok, lambda d: _apply_append(t, d, rows))
        _saw(t, rows)

    def rewrite(self, t: str, rows: list[list]) -> None:
        tok = _dirty(t)
        pd.DataFrame(rows, columns=cols(t)).to_csv(self._path(t), index=False)
        _applied(t, tok, lambda d: _frame(t, [heads(t)] + list(rows)))
        _saw(t, rows, whole=True)

    def read_rows(self, t: str) -> tuple[pd.DataFrame, dict[str, int]]:
        df = self.read(t)
        return df, {str(v).strip(): i + 2 for i, v in enumerate(df["id"]) if str(v).strip()}

    def read_some(self, t: str, ids) -> tuple[pd.DataFrame, dict[str, int]]:
        df, where = self.read_rows(t)
        want = {str(i).strip() for i in ids}
        return df[df["id"].astype(str).str.strip().isin(want)].reset_index(drop=True), where

    def row_numbers(self, ts: list[str]) -> dict[str, dict[str, int]]:
        return {t: self.read_rows(t)[1] for t in ts}

    def update_rows(self, t: str, rows: dict[str, list], where: dict | None = None) -> int:
        df = self.read(t)
        n = 0
        for rid, row in rows.items():
            mask = df["id"].astype(str).str.strip() == rid
            if mask.any():
                df.loc[mask, cols(t)] = [str(v) for v in row]
                n += 1
        self.rewrite(t, df.values.tolist())
        return n

    def delete_ids(self, t: str, ids: list[str], where: dict | None = None, trash_rows: list[list] | None = None) -> int:
        if trash_rows:
            self.append("trash", trash_rows)
        df = self.read(t)
        mask = df["id"].astype(str).str.strip().isin(set(ids))
        self.rewrite(t, df[~mask].values.tolist())
        return int(mask.sum())


def _sheet_secrets() -> tuple[dict | None, str]:
    try:
        info = st.secrets.get("gcp_service_account")
        sid = (st.secrets.get("gsheets") or {}).get("spreadsheet_id", "")
    except Exception:  # secrets.toml 이 없을 때
        return None, ""
    return (dict(info) if info else None), str(sid or "")


def get_store():
    info, sid = _sheet_secrets()
    # Secrets가 바뀌면(시트 ID·서비스 계정) 캐시 키가 달라져 새로 연결됨
    # 표 구성(열 제목)도 키에 넣어, 새 열·새 탭이 생긴 코드가 배포되면 예전 연결을 버리고 새로 연결함
    schema = "|".join(f"{t}:{','.join(heads(t))}" for t in TABLES)
    key = (sid if info else "", (info or {}).get("client_email", ""), schema)
    store = _open_store(*key)
    if not isinstance(store, (SheetStore, CsvStore)) or (
            hasattr(store, "ws") and not all(t in getattr(store, "ws", {}) for t in TABLES)):
        # 새 탭(예: 업체)이 생기기 전에 연결된 저장소가 남아 있으면 다시 연결해 탭을 만듦
        _open_store.clear()
        store = _open_store(*key)
    return store


@st.cache_resource
def _open_store(spreadsheet_id: str, client_email: str, schema: str = ""):
    info, _ = _sheet_secrets()
    if info and spreadsheet_id:
        return SheetStore(info, spreadsheet_id)
    return CsvStore(DATA_DIR)


def is_local() -> bool:
    return not get_store().persistent


def storage_label() -> str:
    return get_store().label


# 화면에서 쓰는 탭은 구글 요청 한 번으로 같이 읽어 30분 동안 기억합니다 (앱에서 저장하면 바로 새로 읽음).
# 사진이 든 장비 정보 탭과 휴지통·수정기록은 그 화면에서만 따로 읽음.
SNAP_TTL = 1800     # 이보다 오래된 묶음은 화면을 그리기 전에 새로 읽음
SNAP_AHEAD = 1200   # 이만큼 지나면 뒤에서 미리 새로 읽어 둠 (아무도 기다리지 않음, 2026-12-22)
SNAPSHOT_TABS = ("equipment", "companies", "staff", "usage", "settings", "channels", "maint",
                 "rates", "quotes", "cs", "fee_ledger", "equip_history")


# 2026-11-17 속도: 앱에서 쓴 탭은 그 탭만 다시 읽고(묶음 전체를 다시 읽지 않음),
# 화면용 표(load_*)는 데이터 번호(_VER)가 바뀔 때만 새로 만듦 (예전처럼 5~10분마다 저절로 버리지 않음)
# app.py 가 코드가 바뀌면 이 모듈을 다시 불러옴(reload): 캐시는 남으므로 상태도 이어 받음
_SNAP_LOCK = globals().get("_SNAP_LOCK") or threading.Lock()
_STALE: set[str] = globals().get("_STALE") or set()  # 앱에서 쓴 뒤 아직 다시 읽지 않은 탭
# 2026-11-18: 시작값을 시각으로. 코드를 새로 배포하면 Streamlit 이 이 파일을 다시 불러와 번호가 0부터 다시 시작했는데,
# 화면용 표 캐시(snap_cached)는 남아 있어서 예전 번호(예: 1)로 만든 '오래된 장비 목록'이 다시 쓰였음 (이름을 바꿔도 안 바뀌어 보임)
_VER = globals().get("_VER") or [time.time_ns()]  # 데이터가 바뀔 때마다 1씩 늘어남
_GEN = globals().get("_GEN") or [0]  # 묶음을 시트에서 새로 읽은 횟수
_SNAP_REF: list = globals().get("_SNAP_REF") or [None]  # 지금 묶음 (쓴 내용을 바로 반영할 곳)
_READS: dict[str, int] = globals().get("_READS") or {}  # 탭을 하나만 다시 읽은 횟수
_RECENT = globals().get("_RECENT") or threading.local()  # 이 화면(스레드)에서 쓴 탭: 저장이 끝난 뒤 한 번 더 '다시 읽기'로 표시
_FRAME_N: dict[str, int] = globals().get("_FRAME_N") or {}  # 묶음 안의 탭 표가 바뀐 횟수 (화면에서 본 값 기억용)


_TV: dict[str, int] = globals().get("_TV") or {}  # 탭마다의 데이터 번호 (snap_cached 가 자기가 쓴 탭만 봄)
_SNAP_AT = globals().get("_SNAP_AT") or [0.0]  # 묶음을 읽기 시작한 시각 (time.monotonic)
_WRITES: dict[str, int] = globals().get("_WRITES") or {}  # 탭마다 앱에서 쓴 횟수
_AHEAD: dict = globals().get("_AHEAD") or {"thread": None, "store": None, "retry": 0.0}


def _bump(*ts: str) -> None:
    """데이터 번호 올리기. 탭을 주면 그 탭만 바뀐 것으로 (안 주면 모든 탭)."""
    _VER[0] += 1
    for t in ts or TABLES:
        _TV[t] = _VER[0]


def data_version() -> int:
    """지금 데이터 번호 (묶음을 처음 읽거나 앱에서 쓰면 바뀜)."""
    _fresh_snapshot()  # 30분이 지나 묶음을 새로 읽었고 내용이 달라졌으면 번호도 바뀜
    _note_snapshot()
    return _VER[0]


# cache_resource: 꺼낼 때마다 통째로 복사하지 않음 (_tab 이 필요한 탭만 복사해 씀). 30분 기한은 _fresh_snapshot 이 봄
@st.cache_resource(show_spinner=False)
def _snapshot() -> dict[str, pd.DataFrame]:
    with _SNAP_LOCK:
        _STALE.difference_update(SNAPSHOT_TABS)
        _GEN[0] += 1
        old = _SNAP_REF[0]
    at = time.monotonic()
    store = get_store()
    snap = store.read_many(list(SNAPSHOT_TABS))
    with _SNAP_LOCK:
        # 2026-12-22 속도: 시트가 그대로면 데이터 번호를 안 올림 → 화면용 표·가동률을 다시 계산하지 않음
        diff = [t for t in SNAPSHOT_TABS if old is None or t not in old or not old[t].equals(snap[t])]
        _SNAP_REF[0] = snap
        _SNAP_AT[0] = at
        if diff:
            _bump(*diff)
    _start_ahead(store)
    return snap


_FRESH_LOCK = globals().get("_FRESH_LOCK") or threading.Lock()


def _fresh_snapshot() -> dict[str, pd.DataFrame]:
    """30분 넘은 묶음은 버리고 새로 읽음 (보통은 _read_ahead 가 그 전에 바꿔 둠)."""
    old = lambda: _SNAP_REF[0] is not None and time.monotonic() - _SNAP_AT[0] > SNAP_TTL  # noqa: E731
    if old():
        with _FRESH_LOCK:  # 여러 분이 함께 들어와도 한 번만 읽음
            if old():
                _snapshot.clear()
                return _snapshot()
    return _snapshot()


def _start_ahead(store) -> None:
    """2026-12-22 속도: 30분마다 한 분이 시트를 다시 읽는 1~2초를 기다리던 것을, 20분마다 뒤에서 미리 읽어 둠.
    화면에 보이는 값이 30분보다 오래되지 않는 것은 예전과 같음 (오히려 더 새 값)."""
    _AHEAD["store"] = store
    th = _AHEAD["thread"]
    if not getattr(store, "persistent", False) or (th is not None and th.is_alive()):
        return

    def loop() -> None:
        import sys
        while True:
            time.sleep(30)
            try:  # 배포로 이 파일이 다시 읽혀도 늘 지금 코드로
                mod = sys.modules.get(__name__)
                if mod is not None:
                    mod._read_ahead()
            except Exception:  # noqa: BLE001 - 실패하면 예전처럼 30분 뒤 화면에서 읽음
                _AHEAD["retry"] = time.monotonic() + 300

    _AHEAD["thread"] = threading.Thread(target=loop, daemon=True, name="snapshot-ahead")
    _AHEAD["thread"].start()


def _read_ahead(force: bool = False) -> list[str]:
    """묶음을 새로 읽어 달라진 탭만 바꿔 끼움. 읽는 사이 앱에서 쓴 탭은 건드리지 않음. 바뀐 탭을 돌려줌."""
    now = time.monotonic()
    snap, store = _SNAP_REF[0], _AHEAD["store"]
    if snap is None or store is None or not force and (now - _SNAP_AT[0] < SNAP_AHEAD or now < _AHEAD["retry"]):
        return []
    with _SNAP_LOCK:
        gen, mark = _GEN[0], {t: (_WRITES.get(t, 0), _READS.get(t, 0), t in _STALE) for t in SNAPSHOT_TABS}
    fresh = store.read_many(list(SNAPSHOT_TABS))
    with _SNAP_LOCK:
        if gen != _GEN[0] or _SNAP_REF[0] is not snap:
            return []  # 그 사이 화면에서 묶음을 새로 읽음
        diff, all_ok = [], True
        for t in SNAPSHOT_TABS:
            if mark[t][2] or mark[t] != (_WRITES.get(t, 0), _READS.get(t, 0), t in _STALE):
                all_ok = False  # 읽는 사이 앱에서 쓴 탭: 쓴 내용이 이미 묶음에 있으니 그대로 둠
                continue
            if not snap[t].equals(fresh[t]):
                snap[t] = fresh[t]
                _FRAME_N[t] = _FRAME_N.get(t, 0) + 1
                diff.append(t)
        if all_ok:
            _SNAP_AT[0] = now
        else:  # 못 바꾼 탭이 있으면 1분 뒤 다시
            _AHEAD["retry"] = now + 60
        if diff:
            _bump(*diff)
    return diff


def _dirty(t: str, wrote=None):
    """쓰기 직전: 그 탭을 '다시 읽기'로 표시. 쓰기가 끝나면 _applied 가 쓴 내용을 묶음에 바로 반영해 표시를 거둠.
    wrote = 줄 번호가 안 바뀌는 쓰기(고치기 = 고치는 ID들, 뒤에 붙이기 = 빈 것). 안 주면 줄 번호가 바뀌는 쓰기."""
    _forget(t, wrote)
    if t in INFO_TABS:
        return _info_dirty(t)
    if t not in SNAPSHOT_TABS:
        return None
    with _SNAP_LOCK:
        tok = (_GEN[0], _READS.get(t, 0), t in _STALE)
        _STALE.add(t)
        _bump(t)
    rec = getattr(_RECENT, "tabs", None)
    if rec is None:
        rec = _RECENT.tabs = set()
    rec.add(t)
    return tok


def _applied(t: str, tok, mutate) -> None:
    """2026-11-18 속도: 앱에서 쓴 내용을 묶음에 바로 반영 (저장 뒤 시트를 다시 읽지 않음).
    쓰는 사이에 묶음을 새로 읽었거나 그 탭을 누가 다시 읽었으면, 겹칠 수 있으니 그냥 다음에 다시 읽게 둠."""
    if tok is None:
        return
    if t in INFO_TABS:
        _info_applied(t, tok, mutate)
        return
    gen, reads, was_stale = tok
    with _SNAP_LOCK:
        _WRITES[t] = _WRITES.get(t, 0) + 1
        snap = _SNAP_REF[0]
        if (was_stale or gen != _GEN[0] or reads != _READS.get(t, 0) or snap is None or t not in snap):
            _STALE.add(t)  # 쓰는 사이에 읽어 간 내용은 쓰기 전 것일 수 있으니 한 번 더 읽게
            _bump(t)
            return
        try:
            new = mutate(snap[t])
            snap[t] = _frame(t, [heads(t)] + new.values.tolist())  # 시트에서 읽은 것과 같은 모양(글자)으로
            _FRAME_N[t] = _FRAME_N.get(t, 0) + 1
        except Exception:  # noqa: BLE001 - 반영이 안 되면 다음에 시트에서 다시 읽음
            return
        _STALE.discard(t)
        _bump(t)
    rec = getattr(_RECENT, "tabs", None)
    if rec:
        rec.discard(t)


_DEPS = globals().get("_DEPS") or threading.local()  # 지금 만드는 표가 읽은 탭을 적어 두는 자리


def _used(ts) -> None:
    for d in getattr(_DEPS, "stack", None) or ():
        d.update(ts)


def snap_cached(fn=None, *, max_entries: int = 12):
    """묶음 탭으로 만드는 화면용 표 캐시: 데이터가 같으면 다시 만들지 않음 (시간이 지나도 버리지 않음).

    2026-12-22 속도: 만들 때 읽은 탭(_tab)을 스스로 적어 두고 그 탭이 바뀔 때만 다시 만듦.
    예) 견적서를 저장해도 장비·실적·가동률 표는 그대로 씀. 다른 snap_cached 표를 쓰면 그 표가 읽은 탭도 함께 봄.
    날짜처럼 데이터 밖의 값은 꼭 인자로 넘길 것. 돌려주는 값은 부를 때마다 새 복사본 (받은 쪽이 고쳐도 됨).
    """
    if fn is None:
        return lambda f: snap_cached(f, max_entries=max_entries)
    import functools
    import pickle
    box: dict = {}
    lock = threading.Lock()

    @functools.wraps(fn)
    def outer(*a, **k):
        data_version()  # 30분 지난 묶음 새로 읽기
        key = (a, tuple(sorted(k.items())))
        with lock:
            hit = box.get(key)
            if hit is not None and all(_TV.get(t, 0) == v for t, v in hit[0].items()) and not _STALE.intersection(hit[0]):
                box[key] = box.pop(key)  # 최근에 쓴 것을 뒤로
            else:
                hit = None
        if hit is not None:
            _used(hit[0])
            return pickle.loads(hit[1])
        before = dict(_TV)  # 만드는 사이에 바뀌면 다음에 다시 만들게, 시작할 때 번호로 적음
        stack = getattr(_DEPS, "stack", None)
        if stack is None:
            stack = _DEPS.stack = []
        deps: set[str] = set()
        stack.append(deps)
        try:
            out = fn(*a, **k)
        finally:
            stack.pop()
        data = pickle.dumps(out, protocol=pickle.HIGHEST_PROTOCOL)
        with lock:
            box.pop(key, None)
            box[key] = ({t: before.get(t, 0) for t in deps}, data)
            while len(box) > max_entries:
                box.pop(next(iter(box)))
        return pickle.loads(data)

    def clear() -> None:
        with lock:
            box.clear()
    outer.clear = clear
    return outer


# ── 저장 한 번 안의 읽기 (2026-12-22 속도) ─────────────────────────
# 저장 함수들이 서로 부르면서 같은 탭을 두세 번씩 읽었음 (예: 업체 저장 = 업체 탭 3번). 저장(serial) 한 번 안에서는
# 같은 탭을 한 번만 읽고, 그 탭에 쓰면 잊음. 다른 저장은 _SAVE_LOCK 으로 기다리므로 그 사이 앱에서 바뀌지 않음.
_MEMO = globals().get("_MEMO") or threading.local()
_READ_N = globals().get("_READ_N") or threading.local()  # 탭 → 이 스레드가 마지막으로 읽은 시트 줄 수
_HELD = globals().get("_HELD") or threading.local()  # precheck 이 읽은 줄 (바로 이어지는 고치기·지우기에서 다시 읽지 않게)
HELD_SEC = 3.0


def _read(t: str) -> pd.DataFrame:
    """탭 전체 읽기. 저장 안에서는 같은 탭을 다시 읽지 않음."""
    memo = getattr(_MEMO, "tabs", None)
    if memo is None:
        return get_store().read(t)
    if t not in memo:
        df = get_store().read(t)
        memo[t] = (df, _READ_N.__dict__.get(t))
    return memo[t][0].copy()


def _read_first(*ts: str) -> None:
    """이 저장에서 쓸 탭 여러 개를 구글 요청 한 번으로 미리 읽음."""
    memo = getattr(_MEMO, "tabs", None)
    miss = [t for t in ts if memo is not None and t not in memo]
    if miss:
        for t, df in get_store().read_many(miss).items():
            memo[t] = (df, _READ_N.__dict__.get(t))


def _known_rows(t: str) -> int | None:
    memo = getattr(_MEMO, "tabs", None) or {}
    return memo[t][1] if t in memo else None


def _forget(t: str, wrote=None) -> None:
    (getattr(_MEMO, "tabs", None) or {}).pop(t, None)
    held = _HELD.__dict__
    if t in held:
        if wrote is None or held[t]["n"] != _WN.get(t, 0):
            held.pop(t)  # 줄 번호가 바뀌는 쓰기, 또는 그 사이 다른 분이 씀
        else:
            held[t]["n"] += 1
            held[t]["ids"] -= {str(i).strip() for i in wrote}  # 내가 고친 줄은 다시 읽어야 함
    with _SNAP_LOCK:
        _WN[t] = _WN.get(t, 0) + 1


_WN: dict[str, int] = globals().get("_WN") or {}  # 탭마다 쓰기를 시작한 횟수


def _read_some(t: str, ids, hold: bool = False) -> tuple[pd.DataFrame, dict[str, int]]:
    """store.read_some 과 같되, 방금(3초 안) precheck 이 읽은 줄이고 그 사이 아무도 안 썼으면 그대로 씀."""
    want = {str(i).strip() for i in ids if str(i).strip()}
    held = _HELD.__dict__.pop(t, None) if hold else _HELD.__dict__.get(t)
    if held and not hold and held["n"] == _WN.get(t, 0) and time.monotonic() - held["at"] < HELD_SEC \
            and want <= held["ids"]:
        df = held["df"]
        return df[df["id"].astype(str).str.strip().isin(want)].reset_index(drop=True), held["where"]
    n, at = _WN.get(t, 0), time.monotonic()
    df, where = get_store().read_some(t, ids)
    if hold:
        _HELD.__dict__[t] = {"n": n, "at": at, "ids": want, "df": df, "where": where}
    return df, where


# ── 동시에 고치기 막기 (2026-11-24) ──────────────────────────────────
# 팀 전체가 같은 시트를 동시에 씁니다. 화면을 연 뒤 다른 사람이 같은 행의 같은 칸을 먼저 고쳤는데
# 내가 예전 값이 남은 화면으로 저장하면 그 사람이 고친 내용이 지워집니다. 그래서:
#  1) 이 화면(세션)이 처음 본 행의 값을 기억해 둡니다 (메뉴를 옮기거나 저장하면 새로 기억).
#  2) 저장 직전에 시트를 다시 읽어, 그 사이 남이 바꾼 칸을 내가 다른 값으로 덮어쓰려 하면 저장을 멈추고 알립니다.
#     남이 바꾼 칸을 내가 건드리지 않았거나, 다른 행이면 그대로 저장됩니다 (알림 없음).
#  3) 저장은 서버 안에서 한 번에 하나씩 (읽고 쓰는 사이에 다른 저장이 끼어들지 않게).
# 시트에 버전 열을 따로 만들지 않으므로 기존 데이터·시트 모양은 그대로입니다. 시트를 직접 고친 칸도 똑같이 지켜집니다.
_SAVE_LOCK = globals().get("_SAVE_LOCK") or threading.RLock()
GUARD_SKIP = {"trash", "history", "settings", "lunch_places", "lunch_votes"}  # 기록용·설정 탭은 비교하지 않음
NO_CHECK = {"updated_at", "updated_by", "created_at", "equip_ref", "order", "imported_at"}  # 저장할 때 저절로 바뀌는 칸
_NUM = re.compile(r"-?(\d+\.?\d*|\.\d+)")


def serial(fn):
    """저장 함수 장식: 서버 안의 저장을 한 줄로 세워 읽기~쓰기 사이에 다른 저장이 끼지 않게 함."""
    import functools

    @functools.wraps(fn)
    def run(*a, **k):
        with _SAVE_LOCK:
            if getattr(_MEMO, "tabs", None) is not None:  # 저장 안에서 부른 저장
                return fn(*a, **k)
            _MEMO.tabs = {}
            try:
                return fn(*a, **k)
            finally:
                _MEMO.tabs = None
    return run


def _norm(v) -> str:
    """비교용 글자 (시트에서 읽은 '1,000' · 저장할 1000 · '1.0' 을 같게)."""
    s = to_str(_cell(v))
    t = s.replace(",", "")
    if _NUM.fullmatch(t):
        try:
            x = float(t)
            return str(int(x)) if x.is_integer() and abs(x) < 1e15 else (t if "." not in t else repr(x))
        except ValueError:
            pass
    return s


def _sig(row) -> tuple:
    return tuple(_norm(v) for v in row)


def _seen() -> dict:
    """이 세션이 본 행: {탭: {ID: 값 묶음}}."""
    try:
        ss = _state()
        if "_seen" not in ss:
            ss["_seen"] = {}
        return ss["_seen"]
    except Exception:  # noqa: BLE001 - 화면 밖(뒤에서 쓰는 기록 등)
        return {}


# 2026-12-14 속도: 화면을 열 때마다 표 전체(실적 1,200여 줄 × 30칸)의 '본 값'을 만들어 두지 않고,
# 본 표(묶음 안의 표, 서버가 같이 씀)만 가리켜 두었다가 저장할 때 그 줄의 값만 꺼냄 (메뉴 이동·저장 뒤 0.3~0.6초 줄임).
# 기억하는 내용은 예전과 같음: 줄마다 '처음 본 값' (입력 카드로 연 줄·내가 쓴 줄은 그때 값).
_IDX: dict = globals().get("_IDX") or {}  # id(표) → (약한 참조, {ID: 줄 위치})
_FRAMES_KEEP = 8  # 한 화면이 가리켜 둘 표 수 (넘치면 가장 오래된 표는 값으로 바꿔 둠)


def _frame_index(df: pd.DataFrame) -> dict:
    """표의 {ID: 첫 줄 위치} (같은 표는 한 번만 만듦)."""
    import weakref
    hit = _IDX.get(id(df))
    if hit is not None and hit[0]() is df:
        return hit[1]
    out: dict = {}
    for pos, v in enumerate(df["id"].tolist()):
        k = _norm(v)
        if k and k not in out:
            out[k] = pos
    if len(_IDX) > 64:
        for key in [key for key, (ref, _) in _IDX.items() if ref() is None] or list(_IDX)[:32]:
            _IDX.pop(key, None)
    try:
        _IDX[id(df)] = (weakref.ref(df), out)
    except TypeError:
        pass
    return out


class _Gone:
    """내가 지운 줄: 그 뒤에 본 표(idx 부터)에서만 다시 찾음."""
    __slots__ = ("idx",)

    def __init__(self, idx: int):
        self.idx = idx


class SeenMap:
    """한 탭에 대해 이 세션이 본 값: {ID: 값 묶음} 처럼 씀. 값은 필요할 때 본 표에서 꺼냄."""

    def __init__(self, t: str, explicit: dict | None = None):
        self.t = t
        self.explicit: dict = dict(explicit or {})  # 입력 카드로 연 줄·내가 쓴 줄 (본 표보다 먼저)
        self.frames: list = []  # 본 표 (본 순서대로)

    # 기억에 더하기
    def add_frame(self, df: pd.DataFrame) -> None:
        if self.frames and self.frames[-1] is df:
            return
        self.frames.append(df)
        if len(self.frames) > _FRAMES_KEEP:  # 가장 오래된 표는 그 표에서 처음 본 줄의 값으로 바꿔 두고 뺌
            old = self.frames.pop(0)
            self.absorb(old, gone_from=0)
            for v in self.explicit.values():
                if isinstance(v, _Gone) and v.idx > 0:
                    v.idx -= 1

    def absorb(self, df: pd.DataFrame, gone_from: int | None = None) -> None:
        """표의 값을 바로 기억 (아직 기억 없는 줄만). gone_from: 그 표 순서 — 지운 뒤 본 표면 다시 기억."""
        rows = df.reindex(columns=cols(self.t), fill_value="").values.tolist()
        for row in rows:
            k = _norm(row[0])
            if not k:
                continue
            v = self.explicit.get(k)
            if v is None or (isinstance(v, _Gone) and (gone_from is None or v.idx <= gone_from)):
                self.explicit[k] = _sig(row)

    def _row_sig(self, df: pd.DataFrame, pos: int) -> tuple:
        return _sig(df.iloc[[pos]].reindex(columns=cols(self.t), fill_value="").values.tolist()[0])

    def _find(self, k: str, start: int = 0):
        for df in self.frames[start:]:
            pos = _frame_index(df).get(k)
            if pos is not None:
                return self._row_sig(df, pos)
        return None

    # dict 처럼
    def get(self, k, default=None):
        v = self.explicit.get(k)
        if isinstance(v, _Gone):
            got = self._find(k, v.idx)
        elif v is not None:
            return v
        else:
            got = self._find(k)
        return default if got is None else got

    def __getitem__(self, k):
        v = self.get(k)
        if v is None:
            raise KeyError(k)
        return v

    def __contains__(self, k) -> bool:
        return self.get(k) is not None

    def __setitem__(self, k, v) -> None:
        self.explicit[k] = v

    def pop(self, k, default=None):
        v = self.get(k)
        self.explicit[k] = _Gone(len(self.frames))
        return default if v is None else v

    def keys(self) -> set:
        out = {k for k, v in self.explicit.items() if not isinstance(v, _Gone)}
        for i, df in enumerate(self.frames):
            for k in _frame_index(df):
                v = self.explicit.get(k)
                if v is None or (isinstance(v, _Gone) and i >= v.idx):
                    out.add(k)
        return out

    def __iter__(self):
        return iter(self.keys())

    def __len__(self) -> int:
        return len(self.keys())

    def __bool__(self) -> bool:
        return any(not isinstance(v, _Gone) for v in self.explicit.values()) or any(
            len(_frame_index(df)) for df in self.frames)


def _seen_map(t: str) -> SeenMap:
    seen = _seen()
    m = seen.get(t)
    if not isinstance(m, SeenMap):
        m = SeenMap(t, m)
        seen[t] = m
    return m


def _note(t: str, df: pd.DataFrame, eager: bool = False) -> None:
    """처음 보는 행만 기억 (이미 본 행은 처음 본 값을 그대로 둠).
    eager = 부를 때마다 새 표가 오는 경우(캐시 복사본: 장비 정보 탭)는 값을 바로 기억 (가리켜 둘 표가 쌓이지 않게)."""
    if t in GUARD_SKIP or t not in TABLES or df is None or "id" not in df:
        return
    m = _seen_map(t)
    if eager:
        m.absorb(df)
    else:
        m.add_frame(df)


def _note_snapshot() -> None:
    snap = _SNAP_REF[0]
    if snap is None:
        return
    try:
        ss = _state()
        marks = ss.get("_seen_frames")
        if marks is None:
            marks = ss["_seen_frames"] = {}
    except Exception:  # noqa: BLE001
        return
    for t in SNAPSHOT_TABS:
        if t in GUARD_SKIP or t in _STALE or t not in snap:
            continue
        tok = (_GEN[0], _FRAME_N.get(t, 0))
        if marks.get(t) != tok:
            _note(t, snap[t])
            marks[t] = tok


def reset_seen(keep_opened: bool = False) -> None:
    """메뉴를 옮기거나 '새로 불러오기'를 누르면: 지금 화면 값부터 다시 기억.
    keep_opened = 메뉴만 옮길 때: 열어 둔 입력 카드·견적서(mark_seen)의 기억은 남김 (다시 돌아와 저장할 수 있으니)."""
    ss = _state()
    try:
        kept = {}
        if keep_opened:
            old = ss.get("_seen") or {}
            kept = {t: {i: old[t][i] for i in ids if old.get(t) is not None and i in old[t]}
                    for t, ids in (ss.get("_seen_keep") or {}).items()}
        else:
            ss.pop("_seen_keep", None)
            for k in [k for k in ss if str(k).startswith("_opened_")]:
                ss.pop(k, None)
        ss.pop("_seen_frames", None)
        ss["_seen"] = {t: m for t, m in kept.items() if m}
    except Exception:  # noqa: BLE001
        pass


def mark_seen(t: str, ids) -> None:
    """입력 카드를 새로 열 때: 그 행은 지금 값을 본 것으로 (예전에 기억한 값은 버림)."""
    m = _seen_map(t)
    want = {_norm(i) for i in ids}
    try:
        keep = _state().setdefault("_seen_keep", {})
        keep[t] = (set(keep.get(t, set())) | want) if len(keep.get(t, ())) < 200 else want
    except Exception:  # noqa: BLE001
        pass
    df = _tab(t) if t in SNAPSHOT_TABS else (load_info().get(t) if t in INFO_TABS else None)
    if df is None:
        return
    idx = _frame_index(df)
    for k in want:
        if k in idx:
            m[k] = m._row_sig(df, idx[k])


def seen_ids(t: str) -> set[str] | None:
    """이 세션이 본 행 ID (기억이 없으면 None = 예전처럼 비교하지 않음)."""
    m = _seen().get(t)
    return set(m) if m else None


def _saw(t: str, rows: list[list] | None = None, gone=None, whole: bool = False) -> None:
    """이 세션이 직접 쓴 행은 쓴 값을 본 것으로 (내 저장끼리는 부딪히지 않게)."""
    if t in GUARD_SKIP or t not in TABLES:
        return
    seen = _seen()
    if whole:
        seen[t] = SeenMap(t)
    m = _seen_map(t)
    for r in rows or []:
        k = _norm(r[0])
        if k:
            m[k] = _sig((list(r) + [""] * len(cols(t)))[:len(cols(t))])
    for k in gone or []:
        m.pop(_norm(k), None)


class Conflict(StorageError):
    """다른 사람이 먼저 고친 행을 덮어쓰려 할 때."""

    def __init__(self, t: str, hits: list[tuple[str, dict]]):
        self.t, self.hits = t, hits
        super().__init__(conflict_text(t, hits))


def _josa(word: str, pair: str = "을를") -> str:
    ch = word[-1:] if word else ""
    if "가" <= ch <= "힣":
        return word + (pair[0] if (ord(ch) - 0xAC00) % 28 else pair[1])
    return word + pair[1]


def conflict_text(t: str, hits: list[tuple[str, dict]]) -> str:
    name = {"usage": "실적", "fee_ledger": "매출장"}.get(t, TABLE_NAMES.get(t, "내용"))
    if hits and all(k == "deleted" for k, _ in hits):
        return f"다른 분이 방금 이 {_josa(name)} 지웠어요. 새로 불러온 뒤 확인해 주세요."
    return f"다른 분이 방금 이 {_josa(name)} 고쳤어요. 새로 불러온 뒤 다시 저장해 주세요."


def _hit_summary(t: str, r: dict) -> str:
    try:
        return _usage_summary(r) if t == "usage" else _master_summary(t, r)
    except Exception:  # noqa: BLE001
        return ""


def _conflict(t: str, hits: list[tuple[str, dict]]) -> None:
    """저장을 멈추고 알림. 그 탭은 시트에서 새로 읽게 해 '새로 불러오기'를 누르면 최신 값이 보이게 함."""
    if t in SNAPSHOT_TABS:
        with _SNAP_LOCK:
            _STALE.add(t)
            _bump(t)
    if t in INFO_TABS and "load_info" in globals():
        load_info.clear()
    err = Conflict(t, hits)
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx
        in_app = get_script_run_ctx(suppress_warning=True) is not None
    except Exception:  # noqa: BLE001
        in_app = False
    if in_app:
        st.session_state["_conflict"] = {"t": t, "text": str(err),
                                         "rows": [s for s in (_hit_summary(t, r) for _, r in hits[:3]) if s],
                                         "more": max(0, len(hits) - 3)}
        st.rerun()  # 입력 창(대화상자·조각 화면) 안에서도 화면 전체를 다시 그려 맨 위에 알림을 띄움
    raise err  # 화면 밖(시험) 또는 버튼 콜백 안에서 rerun 이 안 될 때도 저장은 반드시 멈춤


def _guard(t: str, cur: pd.DataFrame, writes: dict[str, list | None]) -> dict[str, list]:
    """writes = {ID: 저장할 행(None = 지우기)}. 돌려주는 값 = 실제로 쓸 행 {ID: 행}.
    칸마다 세 값을 비교: 내가 본 값(b) · 지금 시트 값(c) · 내가 저장할 값(n).
      - 남이 바꾼 칸(c≠b)을 나는 그대로 뒀으면(n=b) → 남이 고친 값을 살림 (예전 값으로 되돌리지 않음)
      - 남도 바꾸고 나도 다르게 바꿨으면 → 저장을 멈추고 알림 (_conflict)
    지우기: 내가 본 뒤 남이 고친 행이면 알림. 고치기: 남이 지운 행을 내가 고쳤으면 알림."""
    if t in GUARD_SKIP or not writes:
        return {k: v for k, v in writes.items() if v is not None}
    base = _seen().get(t) or {}
    names = cols(t)
    n = len(names)
    chk = [i for i, c in enumerate(names) if c not in NO_CHECK]
    now = {_norm(r[0]): r for r in cur.reindex(columns=names, fill_value="").values.tolist()} if base else {}
    hits: list[tuple[str, dict]] = []
    out: dict[str, list] = {}
    for rid, new in writes.items():
        b = base.get(_norm(rid))
        if b is None:  # 이 화면에서 본 적 없는 행 (새 행 등)
            if new is not None:
                out[rid] = new
            continue
        c = now.get(_norm(rid))
        if c is None:
            if new is not None:
                if any(_sig((list(new) + [""] * n)[:n])[i] != b[i] for i in chk):
                    hits.append(("deleted", dict(zip(names, b))))
                # 아무것도 안 고쳤으면 되살리지 않음 (out 에 넣지 않음)
            continue
        cs = _sig(c)
        if new is None:
            if any(cs[i] != b[i] for i in chk):
                hits.append(("changed", dict(zip(names, c))))
            continue
        row = (list(new) + [""] * n)[:n]
        ns = _sig(row)
        clash = False
        for i in chk:
            if cs[i] == b[i] or ns[i] == cs[i]:
                continue
            if ns[i] == b[i]:
                row[i] = c[i]  # 남이 고친 칸, 나는 안 건드림 → 남의 값
            else:
                clash = True
        if clash:
            hits.append(("changed", dict(zip(names, c))))
        out[rid] = row
    if hits:
        _conflict(t, hits)
    return out


def opened(t: str, ids, key: str) -> None:
    """입력 카드·고칠 줄을 새로 열었을 때 (key 가 바뀌면) 그 행의 지금 값을 '본 값'으로 기억."""
    ss = _state()
    mk = f"_opened_{t}"
    try:
        if ss.get(mk) == key:
            return
        ss[mk] = key
    except Exception:  # noqa: BLE001
        return
    ids = [i for i in ids if to_str(i)]
    if ids:
        mark_seen(t, ids)


def precheck(t: str, updates: dict | None = None, deletes=None, clean=None) -> None:
    """여러 번에 나눠 저장하기 전에 한 번에 확인 (중간까지만 저장되는 일이 없게).
    updates = {ID: 고칠 칸 dict}, clean = 칸 정리 함수 (실적은 저절로). 시트를 한 번 더 읽습니다."""
    if not (updates or deletes) or not _seen().get(t):
        return
    clean = clean or (_clean_log if t == "usage" else dict)
    cur = _read_some(t, [_norm(i) for i in list(updates or {}) + list(deletes or [])], hold=True)[0]
    have = {_norm(i): r for i, r in zip(cur["id"], cur.to_dict("records"))}
    writes: dict[str, list | None] = {}
    for rid, vals in (updates or {}).items():
        old = have.get(_norm(rid))
        b = _seen()[t].get(_norm(rid))
        merged = dict(old) if old is not None else (dict(zip(cols(t), b)) if b else {})
        merged.update(clean(vals))
        writes[_norm(rid)] = _rows(t, [merged])[0]
    for rid in deletes or []:
        writes[_norm(rid)] = None
    _guard(t, cur, writes)


def _plan_master(t: str, new_rows: list[list], cur: pd.DataFrame) -> list[list]:
    """표 전체를 다시 쓰는 저장: 이 화면이 본 적 없는 행(그 사이 남이 추가)은 남기고,
    남이 지운 행은 내가 고치지 않았으면 되살리지 않음. 같은 칸을 둘 다 고쳤으면 _conflict."""
    base = _seen().get(t)
    if not base or t in GUARD_SKIP:
        return new_rows
    names = cols(t)
    cur_rows = cur.reindex(columns=names, fill_value="").values.tolist()
    out_ids = {_norm(r[0]) for r in new_rows}
    writes: dict[str, list | None] = {}
    for r in new_rows:
        writes.setdefault(_norm(r[0]), r)
    extra = []
    for r in cur_rows:
        k = _norm(r[0])
        if not k or k in out_ids:
            continue
        if k in base:
            writes[k] = None  # 내가 지운 행
        else:
            extra.append(list(r))  # 그 사이 다른 분이 추가한 행 → 그대로 둠
    keep = _guard(t, cur, writes)  # 남이 지운 행을 그대로 들고 있었을 뿐이면 빠짐 (되살리지 않음)
    return [keep[_norm(r[0])] for r in new_rows if _norm(r[0]) in keep and keep[_norm(r[0])] is not None] + extra


def _tab(t: str) -> pd.DataFrame:
    snap = _fresh_snapshot()
    _used((t,))
    if t in _STALE:
        fresh = get_store().read(t)  # 앱에서 쓴 탭 하나만 다시 읽음
        with _SNAP_LOCK:
            snap[t] = fresh
            _STALE.discard(t)
            _READS[t] = _READS.get(t, 0) + 1
            _FRAME_N[t] = _FRAME_N.get(t, 0) + 1
    _note_snapshot()
    df = snap[t].copy()
    for c in cols(t) if t in TABLES else ():  # 시트에 아직 없는 새 열은 빈 칸으로 (앱 재시작 전)
        if c not in df.columns:
            df[c] = ""
    return df


def refresh_data() -> None:
    """저장한 뒤: 이 화면에서 쓴 탭만 다음에 시트에서 새로 읽게 함 (다른 탭은 그대로 씀)."""
    rec = getattr(_RECENT, "tabs", None) or set()
    with _SNAP_LOCK:  # 쓰는 도중에 다른 사람이 먼저 읽어 갔어도, 다 쓴 뒤 한 번 더 새로 읽게
        _STALE.update(rec)
        if rec:
            _bump(*rec)
    _RECENT.tabs = set()
    # 화면용 표(load_*)는 snap_cached 가 바뀐 탭을 보고 스스로 다시 만듦 (2026-12-22)


def clear_caches(keep_snapshot: bool = False) -> None:
    """keep_snapshot = 시트 묶음은 그대로 두고 화면용 표만 새로 (앱에서 쓴 내용은 묶음에 이미 반영됨)."""
    if keep_snapshot:
        refresh_data()
        load_trash.clear()
        load_history.clear()
        return
    _snapshot.clear()
    _SNAP_REF[0] = None
    for f in ("load_rates", "load_quotes"):  # 아래(견적서)에 정의
        if f in globals():
            globals()[f].clear()
    load_info.clear()
    load_trash.clear()
    load_history.clear()
    load_equipment.clear()
    load_companies.clear()
    load_staff.clear()
    load_logs.clear()
    load_channels.clear()
    get_settings.clear()
    from core import cs, fee_ledger, history
    cs.load.clear()
    fee_ledger.load.clear()
    history.load.clear()


def _new_ids(n: int) -> list[str]:
    """동시에 저장해도 겹치지 않도록 시각 기반 ID (글자로 저장)."""
    base = int(time.time() * 1000) * 1000
    return [str(base + i) for i in range(n)]


# ── 누가 · 되돌리기 · 휴지통 · 수정 기록 ─────────────────────────
# 모든 저장 함수는 바꾸기 전 모습을 '되돌리기 단계'로 남깁니다. 화면에서 db.undo_last()를 부르면
# 마지막 작업을 거꾸로 적용합니다. 지운 행은 '휴지통' 탭에 원본째 보관해 나중에도 되살릴 수 있습니다.

TABLE_NAMES = {"usage": "실적", "equipment": "장비", "companies": "업체", "staff": "담당자", "settings": "설정",
               "channels": "챔버 구성", "rates": "장비 단가", "quotes": "견적서", "maint": "유지보수",
               "equip_specs": "장비 사양", "equip_docs": "장비 자료", "equip_photos": "장비 사진",
               "equip_notes": "장비 메모", "cs": "CS·교육 활동", "fee_ledger": "재무팀 매출장",
               "equip_history": "장비 히스토리"}
UNDO_KEEP = 30


def who() -> str:
    """지금 앱을 쓰는 사람 (이름을 고르지 않으므로 보통 빈 값)."""
    try:
        return to_str(st.session_state.get("me", ""))
    except Exception:  # noqa: BLE001 - 화면 밖(테스트)
        return ""


def _now() -> dt.datetime:
    return dt.datetime.now().replace(microsecond=0)


def _state() -> dict:
    try:
        return st.session_state
    except Exception:  # noqa: BLE001
        return {}


def undo_stack() -> list[dict]:
    return _state().setdefault("_undo_stack", [])


class undo_group:
    """with db.undo_group("10/28 저장"): ... 안의 여러 저장을 되돌리기 한 번으로 묶습니다."""

    def __init__(self, label: str):
        self.label = label
        self.outer = False

    def __enter__(self):
        ss = _state()
        if ss.get("_undo_open") is not None:
            self.outer = True
        else:
            ss["_undo_open"] = {"label": self.label, "steps": [], "at": _now()}
        return self

    def __exit__(self, exc_type, exc, tb):
        if self.outer:
            return False
        ss = _state()
        group = ss.pop("_undo_open", None)
        if group and group["steps"]:
            _push(group)
        return False


def _push(entry: dict) -> None:
    stack = undo_stack()
    stack.append(entry)
    del stack[:-UNDO_KEEP]


def _step(step: tuple, label: str) -> None:
    group = _state().get("_undo_open")
    if group is not None:
        group["steps"].append(step)
    else:
        _push({"label": label, "steps": [step], "at": _now()})


def last_undo() -> dict | None:
    stack = undo_stack()
    return stack[-1] if stack else None


_LOG_LOCK = threading.Lock()


def log(action: str, target: str, summary: str) -> None:
    """수정 기록 한 줄. 저장을 기다리게 하지 않도록 뒤에서 씁니다. 기록이 실패해도 저장은 그대로 둡니다."""
    try:
        store = get_store()
        rows = _rows("history", [{"at": _now(), "who": who() or "-", "action": action, "target": target,
                                  "summary": summary[:500]}])
    except Exception:  # noqa: BLE001
        return

    def write() -> None:
        try:
            with _LOG_LOCK:  # 기록 순서가 섞이지 않게 한 줄씩
                store.append("history", rows)
            load_history.clear()
        except Exception:  # noqa: BLE001
            pass

    if getattr(store, "persistent", False):
        threading.Thread(target=write, daemon=True).start()
    else:  # 로컬 파일(시험용)은 바로 씀
        write()


def _usage_summary(r: dict) -> str:
    h = to_num(r.get("hours"), 0) or 0
    return (f"{to_str(r.get('start_date'))[:10]} {to_str(r.get('equip_ref'))} · "
            f"{to_str(r.get('company')) or '내부'} · {h:g}h")


def _master_summary(t: str, r: dict) -> str:
    if t == "maint":
        return " ".join(x for x in (to_str(r.get("year")), to_str(r.get("equip_ref")), to_str(r.get("content"))) if x) \
            or f"ID {to_str(r.get('id'))}"
    if t == "channels":
        return f"{to_str(r.get('unit'))} {to_str(r.get('chamber'))}".strip() or f"ID {to_str(r.get('id'))}"
    if t == "cs":
        return " · ".join(x for x in (to_str(r.get("date"))[:10], to_str(r.get("company")), to_str(r.get("title"))) if x)
    if t == "quotes":
        return f"{to_str(r.get('no'))} {to_str(r.get('company'))}".strip() or f"ID {to_str(r.get('id'))}"
    for k in ("name", "item", "title"):
        if to_str(r.get(k)):
            return to_str(r.get(k))
    if t == "equip_photos":
        return f"사진 (장비 ID {to_str(r.get('equip_id'))})"
    return f"ID {to_str(r.get('id'))}"


def _trash_rows(t: str, rows: list[dict]) -> tuple[list[str], list[list]]:
    """휴지통에 넣을 행 (휴지통 ID, 시트에 쓸 행)."""
    if not rows:
        return [], []
    ids = _new_ids(len(rows))
    now = _now()
    recs = [{"id": i, "deleted_at": now, "deleted_by": who(), "table": t,
             "summary": _usage_summary(r) if t == "usage" else _master_summary(t, r),
             "data": json.dumps({k: ("" if k == "thumb" else str(v)) for k, v in r.items()}, ensure_ascii=False)}
            for i, r in zip(ids, rows)]  # 작은사진은 빼서 셀 한도 안에 (되살리면 큰 사진으로 대신 보임)
    return ids, _rows("trash", recs)


@serial
def trash_and_delete(t: str, keys: set[str]) -> tuple[pd.DataFrame, list[str], int]:
    """ID 행을 휴지통에 넣고 지움. 구글 요청 2번 (읽기 1 + 휴지통·지우기 한 번에), 예전엔 4번 (2026-11-18).
    돌려주는 값: (지운 행, 휴지통 ID, 지운 수)."""
    store = get_store()
    cur, where = _read_some(t, keys)  # 2026-12-14: 지울 줄만 읽음 (탭 전체 대신)
    cur = cur.astype(str)
    _guard(t, cur, {k: None for k in keys})
    gone = cur[cur["id"].str.strip().isin(keys)]
    trash_ids, trash = _trash_rows(t, gone.to_dict("records"))
    n = store.delete_ids(t, list(keys), where=where, trash_rows=trash)
    load_trash.clear()
    return gone, trash_ids, n


def _to_trash(t: str, rows: list[dict]) -> list[str]:
    """지운 행(원래 시트 글자 그대로)을 휴지통에 넣고 휴지통 ID를 돌려줍니다."""
    ids, recs = _trash_rows(t, rows)
    if recs:
        get_store().append("trash", recs)
        load_trash.clear()
    return ids


def _raw(t: str) -> pd.DataFrame:
    return _read(t).astype(str)


def _apply(step: tuple) -> None:
    store = get_store()
    kind, t = step[0], step[1]
    if kind == "delete":  # 추가한 것 지우기
        store.delete_ids(t, step[2])
    elif kind == "put":  # 고치기 전 값으로
        rows: dict[str, list] = step[2]
        _, where = store.read_some(t, list(rows))  # 2026-12-14: 탭 전체 대신 ID 열만 (행 번호도 같이)
        have = set(where)
        store.update_rows(t, {k: v for k, v in rows.items() if k in have}, where=where)
        store.append(t, [v for k, v in rows.items() if k not in have])
    elif kind == "readd":  # 지운 것 되살리기 (두 탭의 줄 번호를 요청 한 번으로, 2026-12-22)
        at = store.row_numbers([t, "trash"] if step[3] else [t])
        store.append(t, [r for r in step[2] if str(r[0]).strip() not in at[t]])
        if step[3]:
            store.delete_ids("trash", step[3], where=at["trash"])
    elif kind == "rewrite":  # 표 전체를 예전 모습으로
        store.rewrite(t, step[2])
        if len(step) > 3 and step[3]:
            store.delete_ids("trash", step[3])


@serial
def undo_last() -> str | None:
    """마지막 작업을 되돌리고 그 작업 이름을 돌려줍니다."""
    stack = undo_stack()
    if not stack:
        return None
    entry = stack.pop()
    for step in reversed(entry["steps"]):
        _apply(step)
    # 2026-12-14 속도: 되돌린 내용은 쓰면서 묶음에 바로 반영되므로 시트 전체를 다시 읽지 않음 (약 2초 줄임)
    clear_caches(keep_snapshot=True)
    log("되돌리기", "", entry["label"])
    return entry["label"]


@st.cache_data(ttl=120, show_spinner=False)
def _load_bins() -> dict[str, pd.DataFrame]:
    """휴지통·수정기록은 같은 화면에서 쓰므로 구글 요청 한 번으로 같이 읽음 (2026-12-22 속도)."""
    out = get_store().read_many(["trash", "history"])
    for t, c in (("trash", "deleted_at"), ("history", "at")):
        df = out[t]
        df[c] = pd.to_datetime(df[c], errors="coerce")
        out[t] = df.sort_values(c, ascending=False).reset_index(drop=True)
    return out


def load_trash() -> pd.DataFrame:
    return _load_bins()["trash"]


def load_history() -> pd.DataFrame:
    return _load_bins()["history"]


load_trash.clear = load_history.clear = _load_bins.clear


def delete_history(keys: list[tuple]) -> int:
    """수정 기록 지우기 (2026-11-10). keys = (일시 'YYYY-MM-DD HH:MM:SS', 누가, 작업, 대상, 내용)."""
    store = get_store()
    df = store.read("history")
    want = {tuple(str(x) for x in k) for k in keys}
    at = pd.to_datetime(df["at"], errors="coerce").dt.strftime("%Y-%m-%d %H:%M:%S").fillna("")
    hit = [(a, str(w), str(ac), str(t), str(sm)) in want
           for a, w, ac, t, sm in zip(at, df["who"], df["action"], df["target"], df["summary"])]
    keep = df[[not h for h in hit]]
    n = len(df) - len(keep)
    if n:
        store.rewrite("history", keep[cols("history")].astype(str).values.tolist())
        load_history.clear()
    return n


@serial
def restore_trash(trash_ids: list[str]) -> dict:
    """휴지통에서 골라 되살립니다. 이미 있는 실적은 건너뛰고, 장비·업체·담당자는 ID가 겹치면 새 ID를 붙입니다."""
    store = get_store()
    tr, trash_at = store.read_rows("trash")
    tr = tr[tr["id"].astype(str).isin([str(i) for i in trash_ids])]
    done, skipped, used = [], 0, {}
    rows_of: dict[str, list[list]] = {}  # 탭 → 되살릴 줄 (2026-12-22 속도: 한 건씩 말고 탭마다 한 번에 붙임)
    recs = [r for r in tr.to_dict("records")
            if r["table"] in TABLES and r["table"] not in ("trash", "history", "settings")]
    _read_first(*dict.fromkeys(r["table"] for r in recs))
    for r in recs:
        t = r["table"]
        try:
            data = json.loads(r["data"])
        except (TypeError, ValueError):
            continue
        if t not in used:
            used[t] = set(_read(t)["id"].astype(str).str.strip())
        rid = str(data.get("id", "")).strip()
        if rid in used[t]:
            if t in ("usage", "cs"):
                skipped += 1
                done.append(r["id"])
                continue
            nums = [int(x) for x in used[t] if x.isdigit()]
            rid = str((max(nums) if nums else 0) + 1)
        data["id"] = rid
        used[t].add(rid)
        rows_of.setdefault(t, []).append([data.get(c, "") for c in cols(t)])
        done.append(r["id"])
    added_steps: list[tuple] = []
    for t, rows in rows_of.items():
        store.append(t, rows)
        added_steps.append(("delete", t, [str(x[0]) for x in rows]))
    if done:
        store.delete_ids("trash", done, where=trash_at)
    n = sum(len(x) for x in rows_of.values())
    if added_steps:
        _push({"label": f"휴지통에서 {n}건 되살리기", "steps": added_steps, "at": _now()})
        log("되살리기", "휴지통", f"{n}건")
    clear_caches(keep_snapshot=True)  # 쓴 내용은 묶음에 이미 반영됨
    return {"restored": n, "skipped": skipped}


def purge_trash(trash_ids: list[str]) -> int:
    n = get_store().delete_ids("trash", [str(i) for i in trash_ids])
    load_trash.clear()
    if n:
        log("영구 삭제", "휴지통", f"{n}건")
    return n


@serial
def _save_master(t: str, out: list[dict], before_write=None) -> None:
    """장비·업체·담당자 표 전체를 다시 쓰고, 예전 모습은 되돌리기로, 빠진 행은 휴지통으로.
    2026-11-24: 그 사이 다른 분이 추가한 행은 남기고, 같은 칸을 먼저 고쳤으면 저장을 멈춤 (_plan_master).
    before_write(최종 행 dict 목록) = 확인이 끝난 뒤 쓰기 직전에 할 일 (이름 바꿈 반영 등)."""
    store = get_store()
    cur = _raw(t)
    old_rows = cur.values.tolist()
    old_map = {str(r[0]).strip(): [str(x) for x in r] for r in old_rows}
    new_rows = _plan_master(t, _rows(t, out), cur)
    if before_write is not None:
        before_write([dict(zip(cols(t), r)) for r in new_rows])
    new_ids = {str(r[0]).strip() for r in new_rows}
    gone = [r for r in cur.to_dict("records") if str(r["id"]).strip() and str(r["id"]).strip() not in new_ids]
    added = sum(1 for i in new_ids if i not in old_map)
    changed = sum(1 for r in new_rows if str(r[0]).strip() in old_map
                  and [str(x) for x in r] != old_map[str(r[0]).strip()][:len(r)])
    if not (added or gone or changed):
        return
    trash_ids = _to_trash(t, gone)
    store.rewrite(t, new_rows)
    _step(("rewrite", t, old_rows, trash_ids), f"{TABLE_NAMES[t]} 저장")
    log("저장", TABLE_NAMES[t], f"추가 {added} · 수정 {changed} · 삭제 {len(gone)}"
        + (" (" + ", ".join(_master_summary(t, g) for g in gone[:5]) + ")" if gone else ""))


# ── 장비 정보 (사양 · 자료 · 사진 · 메모) ────────────────────────────

def load_info() -> dict[str, pd.DataFrame]:
    """장비 정보 화면에서만 읽는 네 탭 (사진이 커서 다른 화면의 묶음 읽기에는 넣지 않음)."""
    raw = _info_raw()
    out = {}
    for t in INFO_TABS:
        gen, df, clean = raw[t]
        if clean is None:
            df = df.astype(str).apply(lambda c: c.str.strip())
            df = df[df["id"] != ""]
            if "order" in df:
                df["order"] = pd.to_numeric(df["order"], errors="coerce").fillna(0)
                df = df.sort_values(["equip_id", "order"], kind="stable")
            clean = raw[t][2] = df.reset_index(drop=True)
        try:  # 이 화면이 본 값 기억 (동시에 고치기 막기). 이미 기억한 표면 건너뜀
            marks = _state().setdefault("_seen_frames", {})
        except Exception:  # noqa: BLE001
            marks = {}
        if marks.get(t) != ("info", gen):
            _note(t, clean, eager=True)
            marks[t] = ("info", gen)
        out[t] = clean.copy()
    return out


# 2026-12-22 속도: 네 탭을 따로 기억해, 사양 한 칸을 고쳐도 큰 사진 탭까지 다시 읽지 않음. 앱에서 쓴 내용은 바로 반영하고
# 시트를 직접 고친 건 ?reload=1 이나 30분 뒤 (예전과 같음).
_INFO: dict[str, list] = globals().get("_INFO") or {}  # 탭 → [번호, 시트 글자 표, 화면용 표]
_INFO_AT: dict[str, float] = globals().get("_INFO_AT") or {}
_INFO_GEN: dict[str, int] = globals().get("_INFO_GEN") or {}


def _info_raw() -> dict[str, list]:
    now = time.monotonic()
    with _SNAP_LOCK:
        got = {t: _INFO[t] for t in INFO_TABS if t in _INFO and now - _INFO_AT.get(t, 0) < SNAP_TTL}
        gens = dict(_INFO_GEN)
    miss = [t for t in INFO_TABS if t not in got]
    if miss:
        for t, df in get_store().read_many(miss).items():
            with _SNAP_LOCK:
                same = _INFO_GEN.get(t, 0) == gens.get(t, 0)
                if same:
                    _INFO_GEN[t] = gens.get(t, 0) + 1
                got[t] = [_INFO_GEN.get(t, 0) if same else -time.time_ns(), df, None]
                if same:  # 읽는 사이 앱에서 쓴 탭이면 기억하지 않고 이번만 씀
                    _INFO[t], _INFO_AT[t] = got[t], now
    return got


def _info_dirty(t: str):
    with _SNAP_LOCK:
        _INFO_GEN[t] = _INFO_GEN.get(t, 0) + 1
        return _INFO_GEN[t], _INFO.pop(t, None), _INFO_AT.get(t, 0)


def _info_applied(t: str, tok, mutate) -> None:
    gen, old, at = tok
    with _SNAP_LOCK:
        same = _INFO_GEN.get(t, 0) == gen
        _INFO_GEN[t] = _INFO_GEN.get(t, 0) + 1
        _INFO.pop(t, None)
        if not same or old is None:
            return
        try:
            _INFO[t] = [_INFO_GEN[t], _frame(t, [heads(t)] + mutate(old[1]).values.tolist()), None]
            _INFO_AT[t] = at
        except Exception:  # noqa: BLE001 - 다음에 시트에서 다시 읽음
            _INFO.pop(t, None)


def _info_clear() -> None:
    with _SNAP_LOCK:
        for t in INFO_TABS:
            _INFO_GEN[t] = _INFO_GEN.get(t, 0) + 1
        _INFO.clear()


load_info.clear = _info_clear


@serial
def save_info_rows(t: str, equip_id: int, records: list[dict], label: str = "") -> int:
    """장비 한 대의 사양·자료·사진 줄을 저장합니다. 그 장비 줄만 행 단위로 고치므로
    다른 장비를 동시에 고치는 사람의 내용은 건드리지 않습니다. 바뀐 줄 수를 돌려줍니다."""
    store = get_store()
    eid = str(int(equip_id))
    # 2026-12-22 속도: 탭 전체(사진 탭은 몇 MB) 대신 이 장비 줄만 읽음
    known = _info_raw()[t][1]
    want = [i for i, e in zip(known["id"], known["equip_id"].astype(str).str.strip()) if e == eid]
    cur, where = store.read_some(t, dict.fromkeys(want + [to_str(r.get("id")) for r in records if to_str(r.get("id"))]))
    cur = cur.astype(str)
    mine = cur[cur["equip_id"].str.strip() == eid]
    old = {str(r["id"]).strip(): r for r in mine.to_dict("records")}
    recs = []
    for i, r in enumerate(records):
        r = dict(r)
        r["equip_id"] = eid
        if "order" in cols(t):
            r["order"] = i
        recs.append(r)
    fresh = [r for r in recs if not to_str(r.get("id"))]
    for r, nid in zip(fresh, _new_ids(len(fresh))):
        r["id"] = nid
    keep = {to_str(r["id"]) for r in recs}
    gone = [r for k, r in old.items() if k not in keep]
    rows = {to_str(r["id"]): _rows(t, [{**old.get(to_str(r["id"]), {}), **r}])[0] for r in recs}
    changed = {k: v for k, v in rows.items() if k in old and [str(x) for x in v] != [str(old[k].get(c, "")) for c in cols(t)]}
    added = [v for k, v in rows.items() if k not in old]
    if not (gone or changed or added):
        return 0
    merged = _guard(t, cur, {**changed, **{to_str(r["id"]): None for r in gone}})
    changed = {k: merged[k] for k in changed if k in merged}
    name = TABLE_NAMES.get(t, t)
    with undo_group(label or f"{name} 저장"):
        if changed:
            store.update_rows(t, changed, where=where)
            _step(("put", t, {k: [str(old[k].get(c, "")) for c in cols(t)] for k in changed}), label or name)
        if added:
            store.append(t, added)
            _step(("delete", t, [str(v[0]) for v in added]), label or name)
        if gone:
            trash_ids, trash = _trash_rows(t, gone)  # 휴지통에 넣기 + 지우기를 요청 한 번으로
            store.delete_ids(t, [to_str(r["id"]) for r in gone], where=where, trash_rows=trash)
            load_trash.clear()
            _step(("readd", t, [[str(r.get(c, "")) for c in cols(t)] for r in gone], trash_ids), label or name)
    log("저장", name, f"장비 ID {eid} · 추가 {len(added)} · 수정 {len(changed)} · 삭제 {len(gone)}")
    return len(gone) + len(changed) + len(added)


@serial
def save_info_note(equip_id: int, caution: str, contact: str) -> bool:
    """장비 한 대의 '사용 시 주의'와 'A/S 연락처'."""
    store = get_store()
    eid = str(int(equip_id))
    cur, where = store.read_some("equip_notes", [eid])
    cur = cur.astype(str)
    hit = cur[cur["id"].str.strip() == eid]
    rec = {"id": eid, "caution": caution.strip(), "contact": contact.strip(), "updated_at": _now(),
           "updated_by": who()}
    if not hit.empty:
        o = hit.iloc[0].to_dict()
        if to_str(o.get("caution")) == rec["caution"] and to_str(o.get("contact")) == rec["contact"]:
            return False
        row = _guard("equip_notes", cur, {eid: _rows("equip_notes", [rec])[0]})[eid]
        store.update_rows("equip_notes", {eid: row}, where=where)
        _step(("put", "equip_notes", {eid: [str(o.get(c, "")) for c in cols("equip_notes")]}), "장비 메모 저장")
    else:
        store.append("equip_notes", _rows("equip_notes", [rec]))
        _step(("delete", "equip_notes", [eid]), "장비 메모 저장")
    log("저장", "장비 메모", f"장비 ID {eid}")
    return True


# ── 설정 ────────────────────────────────────────────────────────

def _settings_raw(df: pd.DataFrame | None = None) -> dict[str, str]:
    df = _read("settings") if df is None else df
    return {to_str(k): str(v) for k, v in zip(df["key"], df["value"]) if to_str(k)}


@snap_cached  # 2026-11-17: 데이터가 바뀔 때만 다시 만듦 (st.cache_data(ttl=600) 대신)
def get_settings() -> dict:
    plain, chunks = {}, {}
    for k, v in _settings_raw(_tab("settings")).items():
        if "#" in k:
            base, i = k.rsplit("#", 1)
            chunks.setdefault(base, []).append((int(i) if i.isdigit() else 0, v))
        else:
            plain[k] = v
    for base, parts in chunks.items():
        plain[base] = "".join(v for _, v in sorted(parts))
    out = dict(DEFAULT_SETTINGS)
    for k, v in plain.items():
        try:
            out[k] = json.loads(v)
        except (TypeError, ValueError):
            pass
    return out


@serial
def save_settings(**kv) -> None:
    raw = _settings_raw()
    for k, v in kv.items():
        raw = {rk: rv for rk, rv in raw.items() if rk != k and not rk.startswith(k + "#")}
        s = json.dumps(v, ensure_ascii=False)
        if len(s) > CHUNK:
            for i in range(0, len(s), CHUNK):
                raw[f"{k}#{i // CHUNK}"] = s[i:i + CHUNK]
        else:
            raw[k] = s
    old = _raw("settings").values.tolist()
    get_store().rewrite("settings", [[k, v] for k, v in raw.items()])
    _step(("rewrite", "settings", old), "설정 저장")
    log("저장", "설정", ", ".join(k for k in kv if k != "template_b64") or "i-Tube 양식")
    refresh_data()


# ── 장비 ────────────────────────────────────────────────────────

EQUIP_TEXT = ("name", "code", "kind", "manager", "note", "nfec", "model", "location", "use",
              "group", "species", "category", "asset_no", "maker", "vendor", "system", "report_cat")


def _equipment_frame_raw() -> pd.DataFrame:
    df = _tab("equipment").reindex(columns=["id", "name", "parent_id"]).copy()
    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    df = df.dropna(subset=["id"])
    df["parent_id"] = pd.to_numeric(df["parent_id"].astype(str).str.replace(",", ""), errors="coerce")
    df["name"] = df["name"].fillna("").astype(str).str.strip()
    return df


def _equipment_frame(df: pd.DataFrame, fold: bool = False) -> pd.DataFrame:
    df = df.reindex(columns=cols("equipment"))  # 빠진 열이 있어도 멈추지 않게
    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype("int64")
    df["annual_hours"] = pd.to_numeric(df["annual_hours"].astype(str).str.replace(",", ""), errors="coerce")
    for c in ("acquired_on", "retired_on"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    df["in_kpi"] = df["in_kpi"].map(lambda v: str(v).strip().upper() not in ("N", "FALSE", "0", "아니오"))
    for c in EQUIP_TEXT:
        df[c] = df[c].fillna("").astype(str).str.strip()
    df["kind"] = df["kind"].replace("", "주장비")
    for c in ("parent_id", "qty", "order"):
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce")
    ids = set(df["id"])
    # 없는 장비나 자기 자신을 가리키면 최상위로
    df["parent_id"] = [p if pd.notna(p) and int(p) in ids and int(p) != i else pd.NA
                       for p, i in zip(df["parent_id"], df["id"])]
    df["parent_id"] = df["parent_id"].astype("Int64")
    # 2026-12-16 사용자: 연간기준시간은 '주장비 1대당 설정 값' 하나. 주장비 여러 대를 묶은 줄(예: 방폭챔버 1~4호기 묶음)은
    # 안에 든 주장비 수만큼 곱함 (장비별로 적던 연간기준시간 칸은 더 쓰지 않음, core/calc.available_hours)
    mains = df[(df["kind"] == "주장비") & df["parent_id"].notna()].groupby("parent_id").size()
    df["unit_n"] = [max(1, int(mains.get(i, 0))) for i in df["id"]]
    fold = _fold_map(df) if fold else {}
    if fold:  # 묶음 이름뿐인 중간 장비(예: '5L 믹서' 아래 양극·음극)는 빼고 그 아래 장비를 위로 올림
        df = df[~df["id"].isin(fold)].copy()
        df["parent_id"] = pd.array([fold.get(int(p), p) if pd.notna(p) else pd.NA for p in df["parent_id"]],
                                   dtype="Int64")
    return _tree_sort(df)


def _fold_map(df: pd.DataFrame) -> dict[int, object]:
    """빼도 되는 중간 장비 ID → 그 위 장비 ID.

    2026-11-10 사용자 요청: 믹서 한 대에 양극·음극이 있으면 실적은 양극/음극에만 넣으므로 '믹서' 줄은 없앰.
    위 장비가 있고, 아래 장비가 있고, 아래 장비 이름이 모두 이 이름으로 시작하는 경우만 (예: 5L 믹서 → 5L 믹서(양극)).
    """
    if df.empty or "parent_id" not in df:
        return {}
    par = {int(i): (int(p) if pd.notna(p) else None) for i, p in zip(df["id"], df["parent_id"])}
    name = {int(i): re.sub(r"\s+", "", str(n)) for i, n in zip(df["id"], df["name"])}
    kids: dict[int, list[int]] = {}
    for i, p in par.items():
        if p is not None:
            kids.setdefault(p, []).append(i)
    out = {i: par[i] for i, ks in kids.items()
           if par.get(i) is not None and name[i] and all(name[k].startswith(name[i]) and name[k] != name[i] for k in ks)}
    for i in list(out):  # 위 장비도 빠지면 그 위로
        seen = {i}
        while out[i] in out and out[i] not in seen:
            seen.add(out[i])
            out[i] = out[out[i]]
    return out


def _tree_sort(df: pd.DataFrame) -> pd.DataFrame:
    """상위 장비 바로 아래에 하위 장비가 오도록 정렬하고 depth·root_id·itube_id 를 붙입니다.

    정렬 기준은 '순서' 열(엑셀 순서), 없으면 이름. 고리(A의 상위가 B, B의 상위가 A)는 끊어서 최상위로 둡니다.
    itube_id = 자신 또는 가장 가까운 상위 중 ITUBE번호가 있는 장비 (i-Tube 제출 단위).
    """
    if df.empty:
        for c, v in (("depth", 0), ("root_id", 0), ("itube_id", 0)):
            df[c] = pd.Series(dtype="int64")
        return df.reset_index(drop=True)
    recs = {int(r["id"]): r for r in to_records(df)}
    parent = {i: (int(r["parent_id"]) if pd.notna(r["parent_id"]) else None) for i, r in recs.items()}
    for i in list(parent):  # 고리 끊기
        seen, cur = {i}, parent[i]
        while cur is not None:
            if cur in seen:
                parent[i] = None
                break
            seen.add(cur)
            cur = parent.get(cur)
    kids: dict = {}
    for i, p in parent.items():
        kids.setdefault(p, []).append(i)

    def key(i):
        o = recs[i]["order"]
        return (o if pd.notna(o) else float("inf"), recs[i]["name"], recs[i]["code"], i)

    out, depth, root, itube = [], {}, {}, {}

    def walk(i, d, r, t):
        t = i if recs[i]["code"] else t
        out.append(i)
        depth[i], root[i], itube[i] = d, r, t
        for k in _pole_first(sorted(kids.get(i, []), key=key), recs):
            walk(k, d + 1, r, t)

    for i in sorted(kids.get(None, []), key=key):
        walk(i, 0, i, None)
    df = df.set_index("id").loc[out].reset_index()
    df["parent_id"] = pd.array([parent[i] for i in out], dtype="Int64")
    df["depth"] = [depth[i] for i in out]
    df["root_id"] = [root[i] for i in out]
    df["itube_id"] = pd.array([itube[i] for i in out], dtype="Int64")
    return df


_POLE = re.compile(r"[(（]\s*(양극|음극)\s*[)）]")


def _pole_first(ids: list, recs: dict) -> list:
    """같은 상위 장비 아래 '(양극)/(음극)' 장비는 양극을 모두 먼저, 그다음 음극 (각각 원래 순서대로).

    2026-12-17 사용자: 양극 믹서·코터·프레스 → 음극 믹서·코터·프레스 순서 (공정 순서는 '순서' 열 그대로).
    양극·음극이 아닌 장비는 제자리에 두고, 양극·음극 장비가 차지하던 자리 안에서만 순서를 바꿈.
    """
    pole = {i: m.group(1) for i in ids if (m := _POLE.search(str(recs[i]["name"])))}
    if len(set(pole.values())) < 2:
        return ids
    poles = iter([i for i in ids if pole.get(i) == "양극"] + [i for i in ids if pole.get(i) == "음극"])
    return [next(poles) if i in pole else i for i in ids]


def descendants(eq: pd.DataFrame) -> dict[int, list[int]]:
    """장비 ID → 자신과 모든 하위 장비 ID (세부장비 시간을 위로 더할 때 씀)."""
    if eq.empty or "parent_id" not in eq:
        return {int(i): [int(i)] for i in eq.get("id", [])}
    parent = {int(i): (int(p) if pd.notna(p) else None) for i, p in zip(eq["id"], eq["parent_id"])}
    out = {i: [i] for i in parent}
    for i in parent:
        seen, cur = {i}, parent[i]
        while cur is not None and cur not in seen and cur in out:
            out[cur].append(i)
            seen.add(cur)
            cur = parent.get(cur)
    return out


@snap_cached  # 2026-11-17: 데이터가 바뀔 때만 다시 만듦 (st.cache_data(ttl=600) 대신)
def load_equipment(full: bool = False) -> pd.DataFrame:
    """장비 목록. 기본은 묶음 이름뿐인 중간 장비(예: '5L 믹서')를 뺀 목록 (화면·실적·가동률 모두 이것을 씀).

    full=True 는 시트 그대로 (장비 목록 편집·단가·견적서용: 단가는 '5L 믹서'처럼 묶음 장비에 붙어 있음).
    """
    df = _equipment_frame(_tab("equipment"), fold=not full)
    names = dict(zip(df["id"], df["name"]))
    base = []
    for n, d, r in zip(df["name"], df["depth"], df["root_id"]):
        lb = n
        if d > 0 and names.get(r) and names[r] != n:
            lb = f"{lb} · {names[r]}"  # 세부장비는 어느 장비 소속인지 함께
        base.append(lb)
    seen: dict[str, int] = {}
    for lb in base:
        seen[lb] = seen.get(lb, 0) + 1
    # 이름만 보이게 (2026-11-10): 같은 이름이 여럿일 때만 ITUBE번호로, 그래도 같으면 #번호로 구분
    labels = [f"{lb} ({c})" if seen[lb] > 1 and c else lb for lb, c in zip(base, df["code"])]
    seen2: dict[str, int] = {}
    for lb in labels:
        seen2[lb] = seen2.get(lb, 0) + 1
    df["label"] = [f"{lb} #{i}" if seen2[lb] > 1 else lb for lb, i in zip(labels, df["id"])]
    return add_pick_labels(df)


CENTERS = ["배터리제조검증지원센터", "MV배터리안전성평가센터", "배터리연구지원센터"]
CENTER_SHORT = {"제조검증": CENTERS[0], "MV": CENTERS[1], "문백": CENTERS[2]}  # 충방전기 현황표의 건물 이름
_SHORT_OF = {v: k for k, v in CENTER_SHORT.items()}


def center_short(name: str) -> str:
    """센터 전체 이름 → 버튼에 쓰는 짧은 이름 (배터리제조검증지원센터 → 제조검증). 모르는 이름은 그대로."""
    return _SHORT_OF.get(name, name)


def center_name(text: str) -> str:
    """장비위치·건물 이름 → 세 센터 중 하나 (모르면 "")."""
    t = to_str(text)
    if "제조검증" in t:
        return CENTERS[0]
    if "MV" in t.upper() or "안전성" in t:
        return CENTERS[1]
    if "연구지원" in t or "문백" in t:
        return CENTERS[2]
    return ""


def equip_centers(eq: pd.DataFrame) -> dict[int, str]:
    """장비 ID → 센터. 세부장비에 위치가 없으면 소속 장비의 센터를 따름."""
    own = {int(i): center_name(loc) for i, loc in zip(eq["id"], eq["location"])}
    parent = {int(i): int(p) for i, p in zip(eq["id"], eq["parent_id"]) if pd.notna(p)}
    out = {}
    for i in own:
        c, j, n = own[i], i, 0
        while not c and j in parent and n < 10:
            j, n = parent[j], n + 1
            c = own.get(j, "")
        out[i] = c
    return out


def _center(loc: str) -> str:
    """'배터리연구지원센터(문백)' → '문백' (괄호 안 지역명, 없으면 그대로)."""
    loc = to_str(loc)
    if "(" in loc and loc.endswith(")"):
        return loc[loc.rindex("(") + 1:-1].strip()
    return loc


def add_pick_labels(df: pd.DataFrame) -> pd.DataFrame:
    """입력 화면용 짧은 이름(short)과 맨 아래 장비 여부(leaf)를 붙입니다.

    short 는 장비 이름만 씁니다 (예: '5L 믹서(양극)'). 이름이 겹칠 때만 구분할 말을 붙입니다:
    센터 지역명 → 그래도 겹치면 i-Tube 번호 순으로 '1호기, 2호기'.
    leaf = 세부장비가 없는 장비 (실적은 여기에 입력).
    """
    df = df.copy()
    if df.empty:
        df["short"], df["leaf"] = pd.Series(dtype=str), pd.Series(dtype=bool)
        return df
    ids = df["id"].astype(int)
    has_kids = set(int(p) for p in df["parent_id"].dropna()) if "parent_id" in df else set()
    df["leaf"] = [i not in has_kids for i in ids]
    code_of = dict(zip(ids, df["code"]))
    itube = df["itube_id"] if "itube_id" in df else pd.Series([pd.NA] * len(df))
    tube = [code_of.get(int(t), "") if pd.notna(t) else "" for t in itube]
    names = list(df["name"])
    extras = ([_center(v) for v in df.get("location", [""] * len(df))],)
    groups: dict = {}
    for k, n in enumerate(names):
        groups.setdefault(n, []).append(k)
    out = list(names)
    for n, ks in groups.items():
        if len(ks) < 2:
            continue
        for ex in extras:  # 이 묶음을 서로 다르게 만드는 첫 구분 말을 씀
            vals = [ex[k] for k in ks]
            if all(vals) and len(set(vals)) == len(ks):
                for k in ks:
                    out[k] = f"{n} · {ex[k]}"
                break
        else:  # 같은 이름 여러 대 → i-Tube 번호 순으로 1호기, 2호기 … (2026-11-10: 번호 대신 짧게)
            # 2026-11-19: 같은 이름의 시스템(세부장비가 있는 장비, 예: 방폭챔버 4대 묶음)은 이름 그대로, 안의 장비만 n호기
            units = [k for k in ks if df["leaf"].iat[k]]
            if len(units) < 2:
                units = ks
            for no, k in enumerate(sorted(units, key=lambda k: (tube[k] or "~", k)), start=1):
                out[k] = f"{n} {no}호기"
    cnt: dict = {}
    for o in out:
        cnt[o] = cnt.get(o, 0) + 1
    d = {o for o, c in cnt.items() if c > 1}
    df["short"] = [f"{o} #{i}" if o in d else o for o, i in zip(out, ids)]
    return df


def pick_ids(eq: pd.DataFrame, day: dt.date | None = None) -> list[int]:
    """실적을 입력할 장비 = 세부장비가 없는 맨 아래 장비 (그날 보유 중인 것만, 장비 목록 순서).

    세부장비가 전부 불용이면 그 위 장비를 고를 수 있게 합니다.
    """
    if eq.empty:
        return []
    act = eq
    if day is not None:
        ts = pd.Timestamp(day)
        act = eq[(eq["retired_on"].isna() | (eq["retired_on"] >= ts)) &
                 (eq["acquired_on"].isna() | (eq["acquired_on"] <= ts))]
    has_kids = set(int(p) for p in act["parent_id"].dropna()) if "parent_id" in act else set()
    return [int(i) for i in act["id"] if int(i) not in has_kids]


def path_text(eq: pd.DataFrame, eid: int) -> str:
    """'5L 믹서 › 고안전성 전지 시제품 전극제조 시스템 (2212-C-0709)' 처럼 위쪽 장비들 (가까운 것부터)."""
    if eq.empty or "parent_id" not in eq:
        return ""
    rec = {int(r["id"]): r for r in to_records(eq[["id", "name", "code", "parent_id"]])}
    parts, seen = [], {int(eid)}
    p = rec.get(int(eid), {}).get("parent_id")
    while p is not None and pd.notna(p) and int(p) in rec and int(p) not in seen:
        r = rec[int(p)]
        parts.append(f"{r['name']} ({r['code']})" if r["code"] else r["name"])
        seen.add(int(p))
        p = r["parent_id"]
    return " › ".join(parts)


def _equip_record(r: dict) -> dict:
    in_kpi = r.get("in_kpi")
    return {
        "name": to_str(r.get("name")),
        "code": to_str(r.get("code")),
        "kind": to_str(r.get("kind")) or "주장비",
        "annual_hours": to_num(r.get("annual_hours")),
        "acquired_on": to_date(r.get("acquired_on")),
        "retired_on": to_date(r.get("retired_on")),
        "in_kpi": True if in_kpi is None or (isinstance(in_kpi, float) and pd.isna(in_kpi)) else bool(in_kpi),
        "manager": to_str(r.get("manager")),
        "note": to_str(r.get("note")),
        "nfec": to_str(r.get("nfec")),
        "model": to_str(r.get("model")),
        "location": to_str(r.get("location")),
        "use": to_str(r.get("use")),
        "parent_id": None if to_num(r.get("parent_id")) is None else int(to_num(r.get("parent_id"))),
        "group": to_str(r.get("group")),
        "species": to_str(r.get("species")),
        "category": to_str(r.get("category")),
        "asset_no": to_str(r.get("asset_no")),
        "qty": to_num(r.get("qty")),
        "maker": to_str(r.get("maker")),
        "vendor": to_str(r.get("vendor")),
        "system": to_str(r.get("system")),
        "order": to_num(r.get("order")),
        "report_cat": to_str(r.get("report_cat")),
    }


@serial
def save_equipment(edited: pd.DataFrame) -> list[str]:
    """장비 표 편집 결과를 반영합니다. 실적이 있는 장비는 삭제하지 않고 오류로 돌려줍니다.

    표의 행 순서를 '순서'로 저장합니다 (새 행은 소속 장비의 맨 아래로 감).
    지운 장비 아래에 있던 세부장비는 한 단계 위 장비로 옮겨 붙습니다.
    """
    store = get_store()
    current = _equipment_frame(_read("equipment"))
    orig = {int(r["id"]): r for r in current.to_dict("records")}
    errors: list[str] = []
    out, keep = [], set()
    next_id = (max(orig) if orig else 0) + 1
    for pos, r in enumerate(edited.to_dict("records"), start=1):
        rec = _equip_record(r)
        if not rec["name"]:
            continue
        rid = to_num(r.get("id"))
        if rid is not None and int(rid) in orig:
            rec["id"] = int(rid)
            keep.add(int(rid))
        else:
            rec["id"] = next_id
            next_id += 1
        rec["order"] = pos
        out.append(rec)
    seen = seen_ids("equipment")
    used_ids: set[int] = set()
    if set(orig) - keep:  # 지울 장비가 있을 때만: 실적·유지보수 기록이 있는 장비인지 (지금 시트 값으로)
        _read_first("usage", "maint")
        for tab in ("usage", "maint"):
            used_ids |= set(pd.to_numeric(_read(tab)["equip_id"], errors="coerce").dropna().astype(int))
    for gone in sorted(set(orig) - keep):
        if seen is not None and str(gone) not in seen:  # 이 화면을 연 뒤 다른 분이 추가한 장비 → 그대로 둠
            o = orig[gone]
            out.append(_equip_record(o) | {"id": gone, "order": o["order"] if pd.notna(o["order"]) else None})
            continue
        if gone in used_ids:
            errors.append(f"'{orig[gone]['name']}'은(는) 사용실적이 있어 삭제하지 않았습니다. 불용일을 입력해 주세요.")
            o = orig[gone]
            out.append(_equip_record(o) | {"id": gone, "order": o["order"] if pd.notna(o["order"]) else None})
    alive = {r["id"] for r in out}
    old_parent = {i: (int(r["parent_id"]) if pd.notna(r["parent_id"]) else None) for i, r in orig.items()}
    for rec in out:
        p = rec["parent_id"]
        while p is not None and p not in alive:  # 지운 상위 장비 → 그 위 장비로
            p = old_parent.get(p)
        rec["parent_id"] = p if p != rec["id"] else None
    with undo_group("장비 저장"):
        _save_master("equipment", out)
        _purge_equip_refs(set(orig) - alive)  # 지운 장비가 다른 탭에 남지 않게 (2026-11-10)
    clear_caches(keep_snapshot=True)  # 쓴 내용은 묶음에 이미 반영됨 (2026-12-22: 시트 전체를 다시 읽지 않음)
    return errors


# 장비를 지우면 함께 지울 탭: (탭, 장비 번호가 든 열)
_EQUIP_REF_TABS = (("channels", "equip_id"), ("equip_specs", "equip_id"), ("equip_docs", "equip_id"),
                   ("equip_photos", "equip_id"), ("equip_history", "equip_id"), ("equip_notes", "id"))


def _purge_equip_refs(gone: set[int]) -> None:
    """지운 장비의 충방전기 구성·사양·자료·사진·히스토리·메모를 지우고, CS활동의 관련 장비에서 뺍니다 (되돌리기 가능)."""
    if not gone:
        return
    store = get_store()
    try:
        _read_first(*[tab for tab, _ in _EQUIP_REF_TABS], "cs")
    except Exception:  # noqa: BLE001 - 아직 없는 탭이 있으면 아래에서 하나씩
        pass
    for tab, col in _EQUIP_REF_TABS:
        try:
            df = _raw(tab)
        except Exception:  # 아직 만들어지지 않은 탭
            continue
        if df.empty or col not in df:
            continue
        hit = pd.to_numeric(df[col].astype(str).str.replace(",", ""), errors="coerce").isin(gone)
        if hit.any():
            _step(("rewrite", tab, df.values.tolist()), "장비 삭제에 따른 정리")
            store.rewrite(tab, df[~hit][cols(tab)].values.tolist())
    cs = _raw("cs")
    if not cs.empty and "equip_ids" in cs:
        def _drop(v):
            ids = [x.strip() for x in str(v).split(",") if x.strip()]
            return ", ".join(x for x in ids if pd.to_numeric(x, errors="coerce") not in gone)
        new = cs["equip_ids"].map(_drop)
        if (new != cs["equip_ids"].astype(str)).any():
            _step(("rewrite", "cs", cs.values.tolist()), "장비 삭제에 따른 정리")
            cs["equip_ids"] = new
            store.rewrite("cs", cs[cols("cs")].values.tolist())


# ── 업체 ────────────────────────────────────────────────────────

COMPANY_TEXT = ("name", "brn", "contact", "phone", "industry", "item", "sub_item", "note")


@snap_cached  # 2026-11-17: 데이터가 바뀔 때만 다시 만듦 (st.cache_data(ttl=600) 대신)
def load_companies() -> pd.DataFrame:
    df = _tab("companies")
    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype("int64")
    for c in COMPANY_TEXT:
        df[c] = df[c].map(to_str)
    return df.sort_values("name").reset_index(drop=True)


def check_companies(edited: pd.DataFrame) -> list[str]:
    """업체 표를 저장하기 전에 검사합니다. 문제가 없으면 빈 목록."""
    from core import seed  # 순환 import 방지
    errors, seen = [], {}
    for r in edited.to_dict("records"):
        name = to_str(r.get("name"))
        if not name:
            continue
        key = name.replace(" ", "")
        if key in seen:
            errors.append(f"'{name}'이(가) 두 번 등록되어 있습니다 ('{seen[key]}'). 하나로 합쳐 주세요.")
        seen[key] = name
        brn_raw = to_str(r.get("brn"))
        if brn_raw and digits(brn_raw) != brn_raw.replace("-", ""):
            errors.append(f"[{name}] 사업자등록번호는 숫자와 '-'만 입력하세요.")
        elif brn_raw and len(digits(brn_raw)) != 10:
            errors.append(f"[{name}] 사업자등록번호는 10자리 숫자입니다.")
        ind, item, sub = (to_str(r.get(k)) for k in ("industry", "item", "sub_item"))
        if item and item not in seed.ITEMS.get(ind, []):
            errors.append(f"[{name}] 품목 '{item}'은(는) 업종 '{ind or '(비어 있음)'}'에 없습니다.")
        elif sub and sub not in seed.SUBITEMS.get(item, []):
            errors.append(f"[{name}] 세부품목 '{sub}'은(는) 품목 '{item or '(비어 있음)'}'에 없습니다.")
    return errors


@serial
def _companies_now() -> pd.DataFrame:
    """시트의 지금 업체 목록 (한 칸만 바꾸는 저장은 화면 값 대신 이걸로: 다른 행을 예전 값으로 덮지 않게)."""
    df = _read("companies")
    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype("int64")
    for c in COMPANY_TEXT:
        df[c] = df[c].map(to_str)
    return df.reset_index(drop=True)


@serial
def sync_company_contact(name: str, contact: str, phone: str) -> None:
    """견적서에 적은 업체 담당자·전화번호를 업체 정보에도 반영 (없는 업체면 새로 추가)."""
    name, phone = to_str(name), to_str(phone)
    contact = to_str(contact).removesuffix("님").strip()
    if not name:
        return
    df = _companies_now()
    hit = df["name"] == name
    if not hit.any():
        new = {c: "" for c in COMPANY_TEXT} | {"id": None, "name": name, "contact": contact, "phone": phone}
        save_companies(pd.concat([df, pd.DataFrame([new])], ignore_index=True))
        return
    i = df.index[hit][0]
    changed = False
    for col, v in (("contact", contact), ("phone", phone)):
        if v and df.at[i, col] != v:
            df.at[i, col] = v
            changed = True
    if changed:
        save_companies(df)


@serial
def set_company_brn(pairs: dict[str, str]) -> int:
    """데이터 점검에서 적은 사업자등록번호를 업체 목록에 넣음 (2026-11-24). 없는 업체면 새로 추가.
    i-Tube 파일·점검은 업체 목록 번호를 쓰므로 그 업체의 실적 전부에 바로 적용됨. 바꾼 업체 수를 돌려줌."""
    pairs = {to_str(n): digits(b) for n, b in pairs.items() if to_str(n) and digits(b)}
    if not pairs:
        return 0
    df = _companies_now()
    n = 0
    for name, brn in pairs.items():
        hit = df["name"] == name
        if hit.any():
            i = df.index[hit][0]
            if df.at[i, "brn"] != brn:
                df.at[i, "brn"] = brn
                n += 1
        else:
            new = {c: "" for c in COMPANY_TEXT} | {"id": None, "name": name, "brn": brn}
            df = pd.concat([df, pd.DataFrame([new])], ignore_index=True)
            n += 1
    if n:
        save_companies(df)
    return n


@serial
def save_companies(edited: pd.DataFrame) -> None:
    store = get_store()
    current = _read("companies")
    old_ids = set(pd.to_numeric(current["id"], errors="coerce").dropna().astype(int))
    next_id = (max(old_ids) if old_ids else 0) + 1
    out = []
    for r in edited.to_dict("records"):
        rec = {c: to_str(r.get(c)) for c in COMPANY_TEXT}
        if not rec["name"]:
            continue
        rec["brn"] = digits(rec["brn"])
        rid = to_num(r.get("id"))
        if rid is not None and int(rid) in old_ids:
            rec["id"] = int(rid)
        else:
            rec["id"] = next_id
            next_id += 1
        out.append(rec)
    _save_master("companies", out, before_write=lambda recs: _rename_refs(
        "companies", recs, [("usage", "company"), ("cs", "company")], "업체 이름 바꿈"))
    refresh_data()


# ── 담당자 ──────────────────────────────────────────────────────

STAFF_TEXT = ("name", "phone", "email", "role", "note", "dept", "team", "part", "title", "birthday")


@snap_cached  # 2026-11-17: 데이터가 바뀔 때만 다시 만듦 (st.cache_data(ttl=600) 대신)
def load_staff() -> pd.DataFrame:
    df = _tab("staff")
    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype("int64")
    for c in STAFF_TEXT:
        df[c] = df[c].map(to_str)
    df["active"] = df["active"].map(lambda v: to_str(v).upper() not in ("N", "FALSE", "0", "퇴직"))
    df = df[df["name"] != ""]
    if df.empty:  # 예전 '설정 → 팀원 명단'에 적어 둔 이름이 있으면 그대로 보여 줌 (저장하면 담당자 탭으로 옮겨짐)
        members = [to_str(m) for m in (get_settings().get("members") or []) if to_str(m)]
        df = pd.DataFrame({"id": range(1, len(members) + 1), "name": members, "phone": "", "email": "",
                           "role": "", "active": True, "note": "", "dept": "", "team": "", "part": "",
                           "title": "", "birthday": ""})
    return df.sort_values("name").reset_index(drop=True)


def staff_names(include: list[str] | None = None) -> list[str]:
    """입력 화면에서 고를 담당자 이름 (재직 중인 사람 + include 로 넘긴 기존 값)."""
    df = load_staff()
    names = list(df.loc[df["active"], "name"])
    return names + sorted({n for n in (include or []) if n and n not in names})


def check_staff(edited: pd.DataFrame) -> list[str]:
    errors, seen = [], set()
    for r in edited.to_dict("records"):
        name = to_str(r.get("name"))
        if not name:
            continue
        if name in seen:
            errors.append(f"'{name}'이(가) 두 번 등록되어 있습니다. 동명이인이면 '홍길동(시험)'처럼 구분해 주세요.")
        seen.add(name)
    return errors


@serial
def save_staff(edited: pd.DataFrame) -> None:
    store = get_store()
    old_ids = set(pd.to_numeric(_read("staff")["id"], errors="coerce").dropna().astype(int))
    next_id = (max(old_ids) if old_ids else 0) + 1
    out = []
    for r in edited.to_dict("records"):
        rec = {c: to_str(r.get(c)) for c in STAFF_TEXT}
        if not rec["name"]:
            continue
        a = r.get("active")
        rec["active"] = "N" if a is False or to_str(a).upper() in ("N", "FALSE", "0") else "Y"
        rid = to_num(r.get("id"))
        if rid is not None and int(rid) in old_ids:
            rec["id"] = int(rid)
        else:
            rec["id"] = next_id
            next_id += 1
        out.append(rec)
    _save_master("staff", out, before_write=lambda recs: _rename_refs(
        "staff", recs, [("equipment", "manager"), ("maint", "staff"), ("cs", "staff")], "담당자 이름 바꿈"))
    refresh_data()


def _rename_refs(t: str, out: list[dict], refs: list[tuple[str, str]], label: str) -> None:
    """2026-11-10 이름을 바꾸면 그 이름을 쓰던 다른 기록도 같이 바꿈 (어디서나 같은 이름이 보이게)."""
    store = get_store()
    cur = _read(t)
    old = {str(i).strip(): to_str(n) for i, n in zip(cur["id"], cur["name"])}
    ren = {old[str(r["id"])]: r["name"] for r in out if old.get(str(r["id"])) and old[str(r["id"])] != r["name"]}
    if not ren:
        return
    _read_first(*[tab for tab, _ in refs])
    one = lambda v: ren.get(str(v).strip(), v)
    for tab, col in refs:
        df = _raw(tab)
        if df.empty or col not in df:
            continue
        new = df[col].map(lambda v: ", ".join(str(one(x.strip())) for x in str(v).split(",")) if "," in str(v) else one(v))
        if (new != df[col]).any():
            _step(("rewrite", tab, df.values.tolist()), label)
            df[col] = new
            store.rewrite(tab, df[cols(tab)].values.tolist())


# ── 충방전기 챔버 구성 ────────────────────────────────────────

CHARGER_DAY_MAX = 8  # 충방전기는 챔버·채널이 여러 개라도 하루 최대 8시간으로 셈 (주말·공휴일 제외)


@snap_cached  # 2026-11-17: 데이터가 바뀔 때만 다시 만듦 (st.cache_data(ttl=600) 대신)
def load_channels() -> pd.DataFrame:
    df = _tab("channels")
    for c in ("id", "equip_id", "ch_count", "order"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype("int64")
    for c in ("center", "unit", "cycler", "chamber", "channels"):
        df[c] = df[c].map(to_str)
    df["ch_count"] = df["ch_count"].fillna(0).astype("int64")
    df["order"] = df["order"].fillna(df["id"])
    # 2026-11-10 장비명·건물은 장비 목록에서 (장비 목록을 고치면 여기도 바로 바뀜)
    eq = load_equipment(full=True)
    df["unit_sheet"] = df["unit"]  # 시트에 적힌 원래 이름 (전압·전류·채널 사양 '(5V, 100A, 16ch)'가 들어 있음)
    if not eq.empty and not df.empty:
        name = dict(zip(eq["id"].astype(int), eq["name"]))
        cen = equip_centers(eq)
        eid = df["equip_id"].map(lambda v: int(v) if pd.notna(v) else None)
        df["unit"] = [(name.get(e) or u) if e is not None else u for e, u in zip(eid, df["unit"])]
        df["center"] = [(cen.get(e) or c) if e is not None else c for e, c in zip(eid, df["center"])]
    return df.sort_values(["order", "id"]).reset_index(drop=True)


def charger_ids(eq: pd.DataFrame | None = None, ch: pd.DataFrame | None = None) -> set[int]:
    """충방전기 = 챔버 구성에 연결된 장비, 또는 이름에 '충방전기'가 들어간 맨 아래 장비."""
    eq = load_equipment() if eq is None else eq
    ch = load_channels() if ch is None else ch
    ids = {int(i) for i in ch["equip_id"].dropna()} if not ch.empty else set()
    if not eq.empty:
        leaf = eq["leaf"] if "leaf" in eq else pd.Series([True] * len(eq), index=eq.index)
        ids |= {int(i) for i, n, lf in zip(eq["id"], eq["name"], leaf) if lf and "충방전기" in to_str(n)}
    return ids


def charger_family(eq: pd.DataFrame | None = None, ch: pd.DataFrame | None = None) -> set[int]:
    """충방전기 + 충방전기를 세부장비로 둔 상위 장비 (예: 'MV급 배터리 구동시험 시스템', '이동형 충방전기').

    2026-11-20: 시험파트 자료처럼 어느 충방전기인지 모르고 상위 장비에 넣은 실적도 달력에서 '시험(충방전)'으로 보이게.
    입력 카드의 장비 고르기는 charger_ids 를 그대로 씀. 가동률 하루 8시간 규칙(day_caps)에서 이 묶음은 맨 위 주장비로 묶음 (2026-12-14).
    """
    eq = load_equipment() if eq is None else eq
    ids = charger_ids(eq, ch)
    parent = ({int(i): int(p) for i, p in zip(eq["id"], eq["parent_id"]) if pd.notna(p)}
              if "parent_id" in eq else {})
    out = set(ids)
    for i in ids:
        cur, seen = parent.get(i), set()
        while cur is not None and cur not in seen:
            out.add(cur)
            seen.add(cur)
            cur = parent.get(cur)
    return out


def day_caps(eq: pd.DataFrame | None = None) -> dict[int, tuple[float, int]]:
    """가동률 계산용: 장비 ID → (하루 최대 시간, 묶음 장비 ID). calc.expand_daily(caps=) 에 넘깁니다.

    2026-12-17 사용자: "충방전기 뿐만 아니라 모든 장비들도 세부장비가 돌아서 하루에 8시간 이상 잡히면 안됨"
    (하루 최대 8시간 법칙 = 연간 2,000시간 기준). 모든 주장비·부장비는 자기 실적 + 세부장비 실적을 합쳐 평일 하루
    최대 8시간까지만 셉니다 (기록 하나가 하루 24시간이어도, 같은 장비 기록이 겹쳐도).
    - 묶음: 세부장비 → 가장 가까운 주장비·부장비 (예: 노칭기 양극·음극 → 중대형 배터리 셀 조립 인프라 시스템).
      주장비·부장비는 아래에 있어도 자기 묶음 (예: 방폭챔버 1~4호기 82~85, Lab-scale 아래 초음파 융착기 122).
    - 하루 최대 = 8시간(설정 charger_day_max) × 그 줄에 묶인 주장비 수 (방폭챔버 묶음 #81 = 4대 → 32시간, db unit_n).
    - 충방전기 묶음은 2026-11-04/12-14 규칙 그대로 맨 위 주장비 (예: #45 아래 46~49).
    - 값 = (묶음 하루 최대, 묶음 장비 ID, 장비 한 대의 하루 최대). 세 번째는 세부장비 줄에 보여 줄 시간용
      (2026-12-17 사용자: 각 장비는 자기 시간(하루 8시간까지)으로 보이고, 주장비 가동률에는 8시간만).
    실적(사용시간) 자체는 그대로이고 가동률 계산에만 씁니다.
    """
    lim = float(to_num(get_settings().get("charger_day_max"), CHARGER_DAY_MAX) or CHARGER_DAY_MAX)
    eq = load_equipment() if eq is None else eq
    if eq.empty:
        return {}
    ids = [int(i) for i in eq["id"]]
    kind = dict(zip(ids, eq["kind"].map(to_str))) if "kind" in eq else {}
    parent = ({int(i): int(p) for i, p in zip(eq["id"], eq["parent_id"]) if pd.notna(p)}
              if "parent_id" in eq else {})
    unit_n = dict(zip(ids, eq["unit_n"])) if "unit_n" in eq else {}
    root = dict(zip(ids, eq["root_id"])) if "root_id" in eq else {}

    def group(i: int) -> int:
        cur, seen = i, set()
        while kind.get(cur) == "세부장비" and cur in parent and cur not in seen:
            seen.add(cur)
            cur = parent[cur]
        return cur

    def n_of(i: int) -> float:  # 하루 최대 = 8시간 × 그 줄에 묶인 주장비 수
        return lim * max(1, int(to_num(unit_n.get(i), 1) or 1))

    out = {}
    for i in ids:
        g = group(i)
        out[i] = (n_of(g), g, n_of(i))
    for i in charger_family(eq):  # 충방전기 + 그 상위 장비: 맨 위 주장비 묶음 (2026-12-14)
        r = root.get(i, i)
        r = int(r) if pd.notna(r) else i
        out[i] = (n_of(r), r, n_of(i))
    return out


def charger_caps() -> dict[int, tuple[float, int]]:
    """예전 이름 (2026-12-17부터 모든 장비에 같은 하루 최대 규칙: day_caps)."""
    return day_caps()


def chamber_ids(v) -> list[int]:
    """실적의 '챔버ID' 칸 ('3,4') → [3, 4]."""
    out = []
    for x in to_str(v).replace(" ", "").split(","):
        n = to_num(x)
        if n is not None:
            out.append(int(n))
    return out


@serial
def save_channels(edited: pd.DataFrame) -> None:
    store = get_store()
    old_ids = set(pd.to_numeric(_read("channels")["id"], errors="coerce").dropna().astype(int))
    next_id = (max(old_ids) if old_ids else 0) + 1
    out = []
    for k, r in enumerate(edited.to_dict("records"), start=1):
        rec = {c: to_str(r.get(c)) for c in ("center", "unit", "cycler", "chamber", "channels")}
        if not (rec["unit"] or rec["chamber"]):
            continue
        eid, n = to_num(r.get("equip_id")), to_num(r.get("ch_count"))
        rec["equip_id"] = int(eid) if eid is not None else ""
        rec["ch_count"] = int(n) if n is not None else _count_channels(rec["channels"])
        rec["order"] = k
        rid = to_num(r.get("id"))
        if rid is not None and int(rid) in old_ids:
            rec["id"] = int(rid)
        else:
            rec["id"] = next_id
            next_id += 1
        out.append(rec)
    _save_master("channels", out)
    refresh_data()


def _count_channels(text: str) -> int | str:
    """'17~32' → 16, '1' → 1. 모르면 빈 값."""
    t = to_str(text).replace("~", "-").replace("–", "-").replace(" ", "")
    if not t:
        return ""
    total = 0
    for part in t.split(","):
        a, _, b = part.partition("-")
        try:
            total += (int(b) - int(a) + 1) if b else 1
        except ValueError:
            return ""
    return total


# ── 유지보수 ────────────────────────────────────────────────────

MAINT_TEXT = ("kind", "content", "staff", "note", "purpose", "doc", "sub", "fail", "vendor", "done")
MAINT_DONE = ["완료", "일부 완료", "미완료"]


@snap_cached  # 2026-12-17 속도: 데이터가 바뀔 때만 다시 만듦 (장비 KPI 현황·유지보수 화면마다 0.04초)
def load_maint() -> pd.DataFrame:
    """유지보수 기록. year = 유지보수 연도(비면 등록일의 해), cost_k = 비용(천원), content = 유지보수 유형.
    순서: 연도 최근부터, 같은 해는 등록 순서 (엑셀 양식과 같은 순서)."""
    df = _tab("maint")
    df["id"] = pd.to_numeric(df["id"], errors="coerce")
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype("int64")
    for c in ("date", "fail_date", "fix_date"):
        df[c] = df[c].map(to_date)
    df["equip_id"] = pd.to_numeric(df["equip_id"], errors="coerce").astype("Int64")
    for c in MAINT_TEXT + ("equip_ref",):
        df[c] = df[c].map(to_str)
    df["cost"] = pd.to_numeric(df["cost"].map(lambda v: to_str(v).replace(",", "")), errors="coerce").astype("Int64")
    k = pd.to_numeric(df["cost_k"].map(lambda v: to_str(v).replace(",", "")), errors="coerce")
    old = df["cost"].astype("Float64") / 1000  # 옛 '비용(원)' 만 있는 줄
    df["cost_k"] = k.where(k.notna(), old).astype("Float64")
    y = pd.to_numeric(df["year"], errors="coerce")
    guess = [(f or g or d).year if (f or g or d) else None for f, g, d in zip(df["fix_date"], df["fail_date"], df["date"])]
    df["year"] = y.where(y.notna(), pd.Series(guess, index=df.index, dtype="Float64")).astype("Int64")
    df["_y"] = df["year"].fillna(10 ** 5)  # 연도 없는 줄은 맨 위
    return df.sort_values(["_y", "id"], ascending=[False, True]).drop(columns="_y").reset_index(drop=True)


def maint_defaults(df: pd.DataFrame, eq: pd.DataFrame) -> tuple[dict[int, str], dict[int, str]]:
    """장비별 기본값: (담당자 = 장비 목록 담당자, 구입용도 = 그 장비 마지막 기록의 구입용도)."""
    staff = {int(i): to_str(m) for i, m in zip(eq["id"], eq["manager"]) if to_str(m)}
    purpose = {}
    for e, p in zip(df["equip_id"], df["purpose"]):
        if pd.notna(e) and p:
            purpose[int(e)] = p  # 등록 순서상 뒤의 것이 이김
    return staff, purpose


@serial
def save_maint(edited: pd.DataFrame) -> int:
    """화면 표 전체를 저장합니다. 장비도 내용도 없는 빈 줄은 버립니다. 저장한 줄 수를 돌려줍니다.
    새 줄: 등록일 = 오늘, 연도 비면 올해, 담당자·구입용도 비면 장비 기본값."""
    store = get_store()
    raw = _read("maint")
    old_ids = set(pd.to_numeric(raw["id"], errors="coerce").dropna().astype(int))
    next_id = (max(old_ids) if old_ids else 0) + 1
    eq = load_equipment(full=True)
    names = dict(zip(eq["id"].astype(int), eq["name"]))
    d_staff, d_purpose = maint_defaults(load_maint(), eq)
    parent = {int(i): int(p) for i, p in zip(eq["id"], pd.to_numeric(eq["parent_id"], errors="coerce")) if pd.notna(p)}
    today = dt.date.today()
    out = []
    for r in edited.to_dict("records"):
        rec = {c: to_str(r.get(c)) for c in MAINT_TEXT}
        eid = to_num(r.get("equip_id"))
        rec["equip_id"] = int(eid) if eid is not None else ""
        rec["equip_ref"] = names.get(int(eid), "") if eid is not None else to_str(r.get("equip_ref"))
        if not (rec["equip_id"] != "" or rec["equip_ref"] or rec["content"] or rec["doc"] or rec["kind"] or rec["fail"]):
            continue
        rec["fail_date"] = to_date(r.get("fail_date")) or ""
        rec["fix_date"] = to_date(r.get("fix_date")) or ""
        rid = to_num(r.get("id"))
        is_new = not (rid is not None and int(rid) in old_ids)
        d = to_date(r.get("date"))
        rec["date"] = d or (today if is_new else "")
        cost = to_num(r.get("cost"))
        rec["cost"] = int(cost) if cost is not None else ""
        k = to_num(r.get("cost_k"))
        rec["cost_k"] = (int(k) if float(k).is_integer() else float(k)) if k is not None else ""
        y = to_num(r.get("year"))
        when = rec["fix_date"] or rec["fail_date"]
        rec["year"] = int(y) if y is not None else (when.year if when else (today.year if is_new else ""))
        if eid is not None:
            chain, cur = [], int(eid)  # 세부장비면 소속 장비의 기본값도 봄
            while cur is not None and cur not in chain:
                chain.append(cur)
                cur = parent.get(cur)
            rec["staff"] = rec["staff"] or next((d_staff[i] for i in chain if d_staff.get(i)), "")
            rec["purpose"] = rec["purpose"] or next((d_purpose[i] for i in chain if d_purpose.get(i)), "")
        if is_new:
            rec["id"] = next_id
            next_id += 1
        else:
            rec["id"] = int(rid)
        out.append(rec)
    out.sort(key=lambda x: int(x["id"]))
    _save_master("maint", out)
    refresh_data()
    return len(out)


# ── 사용실적 ────────────────────────────────────────────────────

def _usage_frame(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in ("id", "equip_id"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype("int64")
    df["equip_id"] = df["equip_id"].fillna(0).astype("int64")
    for c in ("hours", "fee", "samples"):
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce").fillna(0)
    for c in ("start_date", "end_date"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


@snap_cached  # 2026-11-17: 데이터가 바뀔 때만 다시 만듦 (st.cache_data(ttl=600) 대신)
def load_logs() -> pd.DataFrame:
    df = _usage_frame(_tab("usage")).drop(columns=["equip_ref"])
    # 2026-11-10 사업자번호·업종·품목은 업체 목록 값을 씀 (업체 목록을 고치면 실적·i-Tube 파일도 같이 바뀜)
    comp = load_companies()
    if not comp.empty and not df.empty:
        by = comp.drop_duplicates("name").set_index("name")
        for c in ("brn", "industry", "item", "sub_item"):
            m = df["company"].map(by[c]) if c in by else None
            if m is not None:
                df[c] = [v if isinstance(v, str) and v.strip() else o for v, o in zip(m, df[c])]
    fold = _fold_map(_equipment_frame_raw())
    if fold:  # 빠진 중간 장비에 바로 넣은 실적은 그 위 장비 실적으로
        df["equip_id"] = df["equip_id"].map(lambda v: fold.get(int(v), v) if pd.notna(v) else v)
    eq = load_equipment()[["id", "name", "code", "kind"]].rename(columns={
        "id": "_eid", "name": "equip_name", "code": "equip_code", "kind": "equip_kind"})
    df = df.merge(eq, left_on="equip_id", right_on="_eid", how="left").drop(columns=["_eid"])
    for c in ("equip_name", "equip_code", "equip_kind"):
        df[c] = df[c].fillna("")
    # i-Tube 에 올릴 때 쓰는 장비 = 자신 또는 ITUBE번호가 있는 가장 가까운 상위 장비
    full = load_equipment()
    by_id = full.set_index("id")
    it = {int(i): (int(t) if pd.notna(t) else None) for i, t in zip(full["id"], full["itube_id"])}
    tid = df["equip_id"].map(lambda v: it.get(int(v)) if pd.notna(v) else None)
    # ITUBE번호 없는 장비가 섞이면 tid 가 숫자+NaN 이 되므로 None 대신 notna 로 확인
    for col, key in (("itube_name", "name"), ("itube_code", "code"), ("itube_kind", "kind")):
        val = dict(zip(by_id.index, by_id[key]))  # 행마다 .at 대신 dict (실적이 많을 때 빠르게)
        df[col] = tid.map(lambda t, v=val: v.get(int(t), "") if pd.notna(t) else "")
    return df.sort_values(["start_date", "id"], ascending=False).reset_index(drop=True)


def _clean_log(rec: dict) -> dict:
    out = {k: rec.get(k) for k in LOG_FIELDS if k in rec}
    for k in ("start_date", "end_date"):
        if k in out:
            out[k] = to_date(out[k])
    for k in ("hours", "fee", "samples", "equip_id"):
        if k in out:
            out[k] = int(round(to_num(out[k], 0)))
    if "brn" in out:
        out["brn"] = digits(out["brn"])
    for k in ("purpose", "usage_type", "company", "dept", "industry", "item", "sub_item", "product",
              "disclose", "detail", "include_holidays", "purpose_detail", "etc", "created_by", "chambers", "ch_part", "series", "fee_log", "entered_by"):
        if k in out:
            out[k] = to_str(out[k])
    return out


def _equip_names() -> dict[int, str]:
    eq = load_equipment(full=True)
    return dict(zip(eq["id"].astype(int), eq["label"]))


def staff_depts() -> dict[str, str]:
    """담당자 이름 → 부서 (팀원 정보). 실적의 내부부서명은 담당자 부서를 따름 (사용자 2026-12-14)."""
    try:
        df = load_staff()
    except Exception:  # noqa: BLE001 - 담당자 표를 못 읽어도 실적 저장은 계속
        return {}
    return {n: d for n, d in zip(df["name"], df["dept"]) if n and d}


def _apply_staff_dept(row: dict, depts: dict[str, str]) -> None:
    dept = depts.get(to_str(row.get("created_by")))
    if dept:
        row["dept"] = dept


class GuestDenied(Exception):
    """외부(위탁) 로그인이 자기 실적·문백 장비 밖을 고치려 할 때 (화면에서 먼저 막지만 마지막으로 한 번 더)."""


def _guest_guard(ids: list, equip_ids: list | None = None, records: list | None = None) -> None:
    if not st.session_state.get("guest"):
        return
    from core import guest  # 서로 불러오는 것을 피해 여기서
    if ids and not guest.can_touch(ids):
        raise GuestDenied("팀이 넣은 실적은 고칠 수 없어요")
    ok = guest.scope_ids(load_equipment())
    comp = guest.company()
    if records is not None and any(to_str(r.get("company")) != comp for r in records if "company" in r):
        raise GuestDenied("위탁 업체 실적만 입력할 수 있어요")
    if any(e not in (None, "") and int(to_num(e, -1)) not in ok for e in (equip_ids or [])):
        raise GuestDenied("문백 장비만 입력할 수 있어요")


def insert_logs(records: list[dict], user: str = "", ids_out: list | None = None) -> int:
    """실적을 추가하고 추가한 건수를 돌려줍니다. ids_out 을 주면 새 id 를 담아 줍니다 (되돌리기용)."""
    if not records:
        return 0
    _guest_guard([], [r.get("equip_id") for r in records], records)
    now = dt.datetime.now().replace(microsecond=0)
    names = _equip_names()
    depts = staff_depts()
    rows = []
    for rid, r in zip(_new_ids(len(records)), records):
        row = _clean_log(r)
        if not row.get("created_by"):
            row["created_by"] = user or who()
        if st.session_state.get("guest"):  # 외부 로그인으로 넣은 실적 표시 (외부 화면에서 자기 실적만 보임)
            row["entered_by"] = who()
        _apply_staff_dept(row, depts)
        row.update(id=rid, equip_ref=names.get(row.get("equip_id"), ""), created_at=now, updated_at=now,
                   updated_by=who())
        rows.append(row)
        if ids_out is not None:
            ids_out.append(rid)
    get_store().append("usage", _rows("usage", rows))
    _step(("delete", "usage", [str(r["id"]) for r in rows]), f"실적 {len(rows)}건 추가")
    log("추가", "실적", f"{len(rows)}건: " + " / ".join(_usage_summary(r) for r in rows[:3])
        + (" …" if len(rows) > 3 else ""))
    refresh_data()
    return len(rows)


@serial
def update_logs(changes: dict[int, dict]) -> int:
    """고친 실적만 그 행에 다시 씁니다 (다른 사람이 동시에 추가·수정한 행은 건드리지 않음)."""
    if not changes:
        return 0
    _guest_guard(list(changes), [r.get("equip_id") for r in changes.values()], list(changes.values()))
    store = get_store()
    # 내용과 행 번호를 한 번에 (2026-12-14: 탭 전체 대신 고칠 줄만)
    df, where = _read_some("usage", [str(int(i)) for i in changes])
    names = _equip_names()
    depts = staff_depts()
    now = dt.datetime.now().replace(microsecond=0)
    ids = df["id"].astype(str).str.strip()
    out: dict[str, list] = {}
    before: dict[str, list] = {}
    asked: dict[str, list] = {}
    base = _seen().get("usage") or {}
    for log_id, vals in changes.items():
        key = str(int(log_id))
        hit = df[ids == key]
        row = _clean_log(vals)
        row["updated_at"] = now
        row["updated_by"] = who()
        if "equip_id" in row:
            row["equip_ref"] = names.get(row["equip_id"], "")
        if "created_by" in row:  # 담당자를 바꾸면 내부부서명도 그 사람 부서로
            _apply_staff_dept(row, depts)
        if hit.empty:
            if key in base:  # 그 사이 다른 분이 지운 실적: 내가 고친 게 있으면 알림
                asked[key] = _rows("usage", [dict(zip(cols("usage"), base[key])) | row])[0]
            continue
        cur = hit.iloc[0].to_dict()
        before[key] = [str(cur.get(c, "")) for c in cols("usage")]
        cur.update(row)
        out[key] = _rows("usage", [cur])[0]
    merged = _guard("usage", df, {**asked, **out})
    out = {k: merged[k] for k in out if k in merged}
    n = store.update_rows("usage", out, where=where)
    if n:
        _step(("put", "usage", before), f"실적 {n}건 수정")
        log("수정", "실적", f"{n}건: " + " / ".join(
            _usage_summary(dict(zip(cols("usage"), out[k]))) for k in list(out)[:3]) + (" …" if n > 3 else ""))
    refresh_data()
    return n


@serial
def delete_logs(ids: list[int]) -> int:
    if not ids:
        return 0
    _guest_guard(ids)
    keys = {str(int(i)) for i in ids}
    gone, trash_ids, n = trash_and_delete("usage", keys)
    if n:
        _step(("readd", "usage", gone.values.tolist(), trash_ids), f"실적 {n}건 삭제")
        log("삭제", "실적", f"{n}건: " + " / ".join(_usage_summary(r) for r in gone.to_dict("records")[:3])
            + (" …" if n > 3 else ""))
    refresh_data()
    return n


def import_parsed(rows: list[dict], equip_master: list[tuple[str, str]], user: str) -> dict:
    """i-Tube 양식에서 읽은 행을 등록합니다. 없는 장비는 새로 만들고, 이미 있는 실적은 건너뜁니다."""
    store = get_store()
    eq = [dict(r) for r in _equipment_frame(_read("equipment")).to_dict("records")]
    by_code = {r["code"]: r for r in eq if r["code"]}
    by_name: dict[str, dict] = {}
    for r in eq:
        by_name.setdefault(r["name"], r)
    next_id = max((int(r["id"]) for r in eq), default=0) + 1
    created, changed = 0, False

    def ensure(name: str, code: str, kind: str = "") -> int | None:
        nonlocal next_id, created, changed
        if code and code in by_code:
            return int(by_code[code]["id"])
        if name in by_name:
            r = by_name[name]
            if code and not r["code"]:  # 장비번호가 비어 있던 장비면 양식의 번호를 채움
                r["code"] = code
                by_code[code] = r
                changed = True
                return int(r["id"])
            if not code or r["code"] == code:
                return int(r["id"])
        if not name:
            return None
        r = {"id": next_id, "name": name, "code": code, "kind": kind or "주장비", "annual_hours": None,
             "acquired_on": None, "retired_on": None, "in_kpi": True, "manager": "", "note": ""}
        next_id += 1
        eq.append(r)
        by_name.setdefault(name, r)
        if code:
            by_code[code] = r
        created += 1
        changed = True
        return int(r["id"])

    for name, code in equip_master:
        ensure(name, code)
    prepared = []
    for r in rows:
        eid = ensure(r.get("equip_name", ""), r.get("equip_code", ""), r.get("equip_kind", ""))
        if eid is not None:
            prepared.append(dict(r, equip_id=eid))
    if changed:
        _save_master("equipment", eq)
    clear_caches(keep_snapshot=True)

    logs = load_logs()
    existing = {
        (int(e), to_date(s), to_date(f), str(c), int(h))
        for e, s, f, c, h in zip(logs["equip_id"], logs["start_date"], logs["end_date"], logs["company"], logs["hours"])
    }
    new_rows, skipped = [], 0
    for r in prepared:
        c = _clean_log(r)
        key = (c["equip_id"], c["start_date"], c["end_date"], c.get("company", ""), c["hours"])
        if key in existing:
            skipped += 1
            continue
        existing.add(key)
        new_rows.append(r)
    inserted = insert_logs(new_rows, user)
    return {"inserted": inserted, "skipped": skipped, "created_equipment": created}


# ── 백업 / 복원 ─────────────────────────────────────────────────

def backup_bytes() -> bytes:
    # 2026-12-22 속도: 탭마다 따로 읽지 않고 구글 요청 한 번으로
    tabs = get_store().read_many(["equipment", "companies", "staff", "usage", "maint", "settings", "rates", "quotes",
                                  "equip_specs", "equip_docs", "equip_notes", "cs"])
    st_df = tabs["settings"]
    st_df = st_df[~st_df["key"].astype(str).str.startswith("template_b64")]
    bio = io.BytesIO()
    with pd.ExcelWriter(bio, engine="openpyxl") as xw:
        tabs["equipment"].to_excel(xw, sheet_name="equipment", index=False)
        tabs["companies"].to_excel(xw, sheet_name="companies", index=False)
        tabs["staff"].to_excel(xw, sheet_name="staff", index=False)
        tabs["usage"].to_excel(xw, sheet_name="usage_log", index=False)
        tabs["maint"].to_excel(xw, sheet_name="maint", index=False)
        st_df.to_excel(xw, sheet_name="settings", index=False)
        tabs["rates"].to_excel(xw, sheet_name="rates", index=False)
        tabs["quotes"].to_excel(xw, sheet_name="quotes", index=False)
        for t in ("equip_specs", "equip_docs", "equip_notes"):  # 사진은 엑셀 셀에 안 들어가 뺌
            tabs[t].to_excel(xw, sheet_name=t, index=False)
        tabs["cs"].to_excel(xw, sheet_name="cs", index=False)
    bio.seek(0)
    import openpyxl
    wb = openpyxl.load_workbook(bio)
    for ws in wb.worksheets:  # 2026-11-10 탭 이름을 메뉴와 같은 한글로
        ws.title = BACKUP_KO.get(ws.title, ws.title)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


BACKUP_KO = {"equipment": "장비 목록", "companies": "업체", "staff": "담당자", "usage_log": "가동 실적",
             "maint": "유지보수", "settings": "설정", "rates": "수수료 단가", "quotes": "견적서",
             "equip_specs": "장비 사양", "equip_docs": "장비 자료", "equip_notes": "장비 메모", "cs": "CS·교육 활동"}


def restore_bytes(data: bytes) -> dict:
    with undo_group("백업 복원"):
        for t in ("equipment", "usage", "staff", "companies", "settings", "rates", "quotes", "maint", "cs"):
            _step(("rewrite", t, _raw(t).values.tolist()), "백업 복원")
        res = _restore_bytes(data)
    log("복원", "전체", f"장비 {res['equipment']}대, 실적 {res['usage_log']}건")
    return res


def _restore_bytes(data: bytes) -> dict:
    sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, dtype=str)
    en = {v: k for k, v in BACKUP_KO.items()}
    sheets = {en.get(k, k): v for k, v in sheets.items()}
    eq = sheets["equipment"].reindex(columns=cols("equipment")).fillna("")
    lg = sheets["usage_log"].reindex(columns=cols("usage")).fillna("")
    store = get_store()
    store.rewrite("equipment", eq.values.tolist())
    store.rewrite("usage", lg.values.tolist())
    if "staff" in sheets:
        store.rewrite("staff", sheets["staff"].reindex(columns=cols("staff")).fillna("").values.tolist())
    if "companies" in sheets:  # 업체 탭이 생기기 전 백업에는 없음
        store.rewrite("companies", sheets["companies"].reindex(columns=cols("companies")).fillna("").values.tolist())
    for t in ("rates", "quotes"):  # 견적서 기능(2026-11-04) 전 백업에는 없음
        if t in sheets:
            store.rewrite(t, sheets[t].reindex(columns=cols(t)).fillna("").values.tolist())
    if "maint" in sheets:  # 유지보수 탭이 생기기 전 백업에는 없음
        store.rewrite("maint", sheets["maint"].reindex(columns=cols("maint")).fillna("").values.tolist())
    if "cs" in sheets:  # CS활동 탭이 생기기 전 백업에는 없음
        store.rewrite("cs", sheets["cs"].reindex(columns=cols("cs")).fillna("").values.tolist())
    if "settings" in sheets:
        keep = {k: v for k, v in _settings_raw().items() if k.startswith("template_b64")}
        st_df = sheets["settings"].reindex(columns=["key", "value"]).fillna("")
        rows = [[k, v] for k, v in st_df.values.tolist() if k and not k.startswith("template_b64")]
        store.rewrite("settings", rows + [[k, v] for k, v in keep.items()])
    clear_caches()
    return {"equipment": len(eq), "usage_log": len(lg)}


# ── 견적서 · 장비 단가 ──────────────────────────────────────────

RATE_TEXT = ("name", "spec", "unit", "note", "retired")


@snap_cached  # 2026-11-17: 데이터가 바뀔 때만 다시 만듦 (st.cache_data(ttl=120) 대신)
def load_rates() -> pd.DataFrame:
    """장비 단가. 장비ID 가 있으면 장비 목록의 장비, 없으면 시험·기타 항목."""
    df = _tab("rates")
    for c in ("id", "equip_id", "price_req", "price_self", "order"):
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce")
    df = df.dropna(subset=["id"])
    df["id"] = df["id"].astype("int64")
    for c in RATE_TEXT:
        df[c] = df[c].map(to_str)
    df["unit"] = df["unit"].replace("", "hr")
    df["order"] = df["order"].fillna(df["id"])
    return df.sort_values(["order", "id"]).reset_index(drop=True)


@serial
def save_rates(rows: list[dict]) -> None:
    """장비 단가 표 전체 저장 (값이 하나도 없는 장비 줄은 저장하지 않음). 예전 모습은 되돌리기로."""
    old_ids = set(pd.to_numeric(_read("rates")["id"], errors="coerce").dropna().astype(int))
    next_id = (max(old_ids) if old_ids else 0) + 1
    out = []
    for i, r in enumerate(rows, start=1):
        rec = {c: to_str(r.get(c)) for c in RATE_TEXT}
        eid = to_num(r.get("equip_id"))
        rec["equip_id"] = int(eid) if eid is not None else ""
        for c in ("price_req", "price_self"):
            v = to_num(r.get(c))
            rec[c] = (int(v) if float(v).is_integer() else v) if v is not None else ""
        if rec["equip_id"] == "" and not rec["name"]:
            continue
        if rec["equip_id"] != "" and rec["price_req"] == "" and rec["price_self"] == "" and not rec["note"] \
                and not rec["spec"] and not r.get("_named"):
            continue
        rid = to_num(r.get("id"))
        if rid is not None and int(rid) in old_ids:
            rec["id"] = int(rid)
        else:
            rec["id"] = next_id
            next_id += 1
        rec["order"] = i
        out.append(rec)
    _save_master("rates", out)
    load_rates.clear()


@snap_cached  # 2026-11-17: 데이터가 바뀔 때만 다시 만듦 (st.cache_data(ttl=120) 대신)
def load_quotes() -> pd.DataFrame:
    df = _tab("quotes")
    df["id"] = df["id"].map(to_str)
    df = df[df["id"] != ""]
    for c in ("amount", "amount_vat"):
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ""), errors="coerce")
    df["issued_on"] = pd.to_datetime(df["issued_on"], errors="coerce")
    # 같은 날은 번호 큰 것이 위 (엑셀 대장에서 옮긴 줄은 작성일시가 모두 같음, 126-1 같은 번호는 앞 숫자)
    df["_n"] = pd.to_numeric(df["seq"].astype(str).str.extract(r"(\d+)", expand=False), errors="coerce")
    df = df.sort_values(["issued_on", "_n", "created_at"], ascending=False, na_position="last")
    return df.drop(columns="_n").reset_index(drop=True)


def quote_seqs(year: int) -> list[str]:
    df = load_quotes()
    df = df[df["issued_on"].dt.year == year]
    return [to_str(s) for s in df["seq"]]


@serial
def save_quote(rec: dict) -> str:
    """견적서 한 건 저장 (id 가 있으면 고치기, 없으면 새로). 저장한 id 를 돌려줍니다."""
    store = get_store()
    rec = dict(rec)
    now = _now()
    rid = to_str(rec.get("id"))
    have, where = store.read_some("quotes", [rid]) if rid else (None, {})  # 2026-12-22: 고칠 줄만 읽음
    have_ids = {to_str(x) for x in have["id"]} if rid else set()
    rec["updated_at"] = now
    if rid and rid in have_ids:
        old = have[have["id"].map(to_str) == rid].iloc[0].astype(str).tolist()
        rec["created_at"] = to_str(have.loc[have["id"].map(to_str) == rid, "created_at"].iloc[0]) or now
        row = _guard("quotes", have, {rid: _rows("quotes", [rec])[0]})[rid]
        store.update_rows("quotes", {rid: row}, where=where)
        _step(("put", "quotes", {rid: old}), f"견적서 {rec.get('no', '')} 고치기")
        log("수정", "견적서", f"{rec.get('no', '')} {rec.get('company', '')}")
    else:
        rid = _new_ids(1)[0]
        rec["id"] = rid
        rec["created_at"] = now
        store.append("quotes", _rows("quotes", [rec]))
        _step(("delete", "quotes", [rid]), f"견적서 {rec.get('no', '')} 발급")
        log("발급", "견적서", f"{rec.get('no', '')} {rec.get('company', '')}")
    load_quotes.clear()
    return rid


@serial
def import_quotes(rows: list[dict]) -> dict:
    """발급대장 엑셀 올리기 (2026-12-08). 저장하는 순간의 시트와 다시 맞춰 본 뒤 (그 사이 남이 발급해도 안전)
    바뀐 칸만 고치고 새 번호만 넣음. 지우는 줄 없음. 되돌리기 한 번으로 통째로 되돌림. 맞춰 본 결과를 돌려줍니다."""
    from core import quote_import as qi
    store = get_store()
    have = _read("quotes")
    fresh = have.copy()
    fresh["id"] = fresh["id"].map(to_str)
    p = qi.plan(fresh[fresh["id"] != ""], rows)
    if not (p["add"] or p["update"]):
        return p
    now = _now()
    label = f"발급대장 엑셀 올리기 (추가 {len(p['add'])} · 수정 {len(p['update'])})"
    with undo_group(label):
        if p["update"]:
            olds, news = {}, {}
            for rid, diff, cur in p["update"]:
                olds[rid] = [str(cur.get(c, "")) for c in cols("quotes")]
                news[rid] = _rows("quotes", [{**cur, **diff, "updated_at": now}])[0]
            store.update_rows("quotes", news)
            _step(("put", "quotes", olds), label)
        if p["add"]:
            recs = []
            for rec, rid in zip(p["add"], _new_ids(len(p["add"]))):
                recs.append({**{k: v for k, v in rec.items() if k in cols("quotes")}, "id": rid,
                             "created_at": now, "updated_at": now})
            store.append("quotes", _rows("quotes", recs))
            _step(("delete", "quotes", [r["id"] for r in recs]), label)
    log("엑셀 올리기", "견적서", f"추가 {len(p['add'])} · 수정 {len(p['update'])}")
    load_quotes.clear()
    return p


@serial
def delete_quote(rid: str) -> int:
    """견적서 발행 취소 (2026-12-01): 발급대장에서 지우고 휴지통에 넣음 (Ctrl+Z·휴지통으로 되살릴 수 있음)."""
    rid = to_str(rid)
    if not rid:
        return 0
    gone, trash_ids, n = trash_and_delete("quotes", {rid})
    if n:
        r = gone.iloc[0]
        _step(("readd", "quotes", gone.values.tolist(), trash_ids), f"견적서 {r.get('no', '')} 발행 취소")
        log("발행 취소", "견적서", f"{r.get('no', '')} {r.get('company', '')}")
    load_quotes.clear()
    return n
