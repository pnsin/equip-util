"""i-Tube 장비일지 업로드 양식 만들기 / 읽기, 분석 보고서 엑셀 만들기."""
from __future__ import annotations

import datetime as dt
import io
import math
from copy import copy

import pandas as pd
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation

from core import calc, seed
from core.db import digits, to_date, to_num, to_str
from core.terms import w

FIRST_ROW = 4
KEYS = [k for _, k in seed.COLUMNS]

_thin = Side(style="thin", color="000000")
_BORDER = Border(left=_thin, right=_thin, top=_thin, bottom=_thin)
_FONT = Font(name="맑은 고딕", size=11)
_HEADER_FILL = PatternFill("solid", fgColor="FFFF00")
_CENTER = Alignment(horizontal="center", vertical="center")
_LEFT = Alignment(vertical="center")
_WRAP = Alignment(vertical="center", wrap_text=True)
_LEFT_COLS = {"company", "brn", "dept", "purpose_detail", "etc"}


def _add_name(wb: Workbook, name: str, ref: str) -> None:
    dn = DefinedName(name, attr_text=ref)
    names = wb.defined_names
    if hasattr(names, "add"):  # openpyxl 3.1+
        names.add(dn)
    else:
        names.append(dn)


def _style_data_cell(cell, key: str) -> None:
    cell.font = _FONT
    cell.border = _BORDER
    if key == "detail":
        cell.alignment = _WRAP
    elif key in _LEFT_COLS:
        cell.alignment = _LEFT
    else:
        cell.alignment = _CENTER
    if key in ("start_date", "end_date"):
        cell.number_format = "yyyy-mm-dd"


def build_blank(equipment_rows: list[tuple[str, str]]) -> Workbook:
    """원본 양식과 같은 구조(시트·헤더·드롭다운 목록·이름 정의)의 빈 양식."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Sheet1"
    s2 = wb.create_sheet("Sheet2")
    wb.create_sheet("Sheet3")
    s4 = wb.create_sheet("Sheet4")

    ws["A1"] = seed.UPLOAD_NOTE
    ws["A1"].font = Font(name="맑은 고딕", size=10)
    ws["A1"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.merge_cells("A1:V1")
    ws.row_dimensions[1].height = 366
    ws.row_dimensions[1].hidden = True
    for i, (header, key) in enumerate(seed.COLUMNS, start=1):
        ws.cell(2, i, i)
        c = ws.cell(3, i, header)
        c.fill = _HEADER_FILL
        c.border = _BORDER
        c.font = _FONT
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=key in ("company", "brn"))
        ws.column_dimensions[get_column_letter(i)].width = seed.COLUMN_WIDTHS[i - 1]
    ws.row_dimensions[3].height = 33
    ws.auto_filter.ref = "A3:V3"

    for col, values in seed.SHEET2_COLUMNS.items():
        for r, v in enumerate(values, start=1):
            s2[f"{col}{r}"] = v
    for ref, v in seed.SHEET2_EXTRA.items():
        s2[ref] = v
    for name, ref in seed.DEFINED_NAMES:
        _add_name(wb, name, ref)

    for r, (name, code) in enumerate(equipment_rows, start=1):
        s4.cell(r, 1, name)
        s4.cell(r, 2, code or "등록중")
    return wb


def _add_validations(ws, last_row: int) -> None:
    def add(dv: DataValidation, sqref: str) -> None:
        dv.showInputMessage = True
        dv.showErrorMessage = True
        ws.add_data_validation(dv)
        for part in sqref.split():
            dv.add(part)

    r0, r1 = FIRST_ROW, last_row
    add(DataValidation(type="list", formula1="활용유형", allow_blank=True), f"B{r0}:B{r1}")
    add(DataValidation(type="list", formula1="사용목적", allow_blank=True), f"A{r0}:A{r1}")
    add(DataValidation(type="list", formula1="업종", allow_blank=True), f"F{r0}:F{r1}")
    add(DataValidation(type="list", formula1="노출여부", allow_blank=True), f"K{r0}:K{r1} R{r0}:R{r1}")
    add(DataValidation(type="date", formula1="43101", formula2="73415", allow_blank=True,
                       error="입력 형식 혹은 2018년 이후인지 확인하여 주십시요"), f"P{r0}:Q{r1}")
    add(DataValidation(type="whole", formula1="0", formula2="10000000", allow_blank=True), f"J{r0}:J{r1} S{r0}:S{r1}")
    add(DataValidation(type="whole", formula1="0", formula2="9999999999999990", allow_blank=True), f"T{r0}:T{r1}")
    add(DataValidation(type="list", formula1="장비구분", allow_blank=True), f"O{r0}:O{r1}")
    add(DataValidation(type="whole", formula1="0", formula2="999999999999", allow_blank=True), f"D{r0}:D{r1}")
    add(DataValidation(type="list", formula1="INDIRECT(F4)", allow_blank=True,
                       errorTitle="선택값 외의 데이터", error="선택값으로 데이터를 넣어주세요."), f"G{r0}:G{r1}")
    add(DataValidation(type="list", formula1="INDIRECT(G4)", allow_blank=True), f"H{r0}:H{r1}")


def _cell_value(key: str, rec: dict):
    v = rec.get(key)
    if key in ("start_date", "end_date"):
        return to_date(v)
    if key == "brn":
        d = digits(v)
        return int(d) if d else None
    if key in ("hours", "fee", "samples"):
        n = to_num(v)
        return None if n is None else int(round(n))
    s = to_str(v)
    return s or None


INTERNAL_ORG = ("(재)충북테크노파크", "3018213840")  # 활용유형 '내부' = 우리 기관

# 지원개요를 어디서도 찾지 못할 때 쓰는 사용목적별 기본 문구 (2026-11-23)
DEFAULT_OVERVIEW = {
    "시험": "배터리 시험 평가",
    "분석": "배터리 분석",
    "계측": "배터리 계측",
    "생산": "배터리 시제품 제조",
    "교육": "배터리 교육",
    "기타": "배터리 연구개발 지원",
}
DEFAULT_PRODUCT = "이차전지"
DEFAULT_DEPT = "차세대에너지센터"  # 담당자 부서를 모를 때


def _who(rec: dict) -> tuple[str, str, str]:
    """같은 업체·같은 i-Tube 장비·같은 사용목적을 알아보는 열쇠.

    2026-11-24: 사용목적까지 같아야 빌려 씀 (내부 '생산' 실적에 내부 '교육' 실적의 제품명 '배터리 제조 교육'이 들어가던 문제)."""
    code = to_str(rec.get("itube_code")) or to_str(rec.get("equip_code"))
    who = to_str(rec.get("company")) or f"내부:{to_str(rec.get('dept'))}"
    return code, who, to_str(rec.get("purpose"))


def known_details(history: list[dict]) -> dict[tuple[str, str], dict]:
    """다른 실적에 적힌 지원개요·시험법·제품명을 업체+장비별로 모아 둠 (최근 것이 이김)."""
    out: dict[tuple[str, str], dict] = {}
    rows = sorted(history, key=lambda r: (str(r.get("start_date") or ""), str(r.get("id") or "")))
    for r in rows:
        overview, method, _ = seed.parse_detail(r.get("detail"))
        k = _who(r)
        d = out.setdefault(k, {})
        if overview:
            d["overview"] = overview
            if method and method != "-":
                d["method"] = method
        if to_str(r.get("product")):
            d["product"] = to_str(r.get("product"))
    return out


def _fill_defaults(rec: dict, known: dict | None = None) -> dict:
    """내려받기 전에 비어 있는 칸 채우기 (시트의 실적은 그대로 둠).

    지원개요: 실적의 지원개요 → 사용목적(상세) → 같은 업체·장비의 다른 실적 → 사용목적별 기본 문구
    인증/인정/시험법: 없으면 '-' · 지원내용: 없으면 지원개요 · 사용목적(U열): 없으면 지원개요
    제품명: 같은 업체·장비·사용목적의 다른 실적 → 세부품목(없으면 이차전지)
    내부 실적: 기업명·사업자번호 = 우리 기관
    """
    rec = dict(rec)
    k = known.get(_who(rec), {}) if known else {}
    overview, method, content = seed.parse_detail(rec.get("detail"))
    purpose = to_str(rec.get("purpose"))
    overview = (overview or to_str(rec.get("purpose_detail")) or k.get("overview")
                or DEFAULT_OVERVIEW.get(purpose, DEFAULT_OVERVIEW["기타"]))
    method = method or k.get("method") or "-"
    rec["detail"] = seed.compose_detail(overview, method, content or overview)
    if not to_str(rec.get("purpose_detail")):
        rec["purpose_detail"] = overview
    if not to_str(rec.get("product")):
        # 2026-11-24: 교육이라고 '배터리 제조 교육'으로 채우지 않음 (시험 장비 재직자 교육 등에도 들어가서)
        rec["product"] = k.get("product") or to_str(rec.get("sub_item")) or DEFAULT_PRODUCT
    # 2026-11-23 사용자: 휴무일자포함은 모두 N, 주말·공휴일 시간은 뺌 (가동률 계산과 같은 기준).
    # 주말 포함(Y) 실적은 사용시간을 기간 안 평일 몫만 남김 (예: 화~다음 월 7일 148h → 평일 5일 몫 105.7h).
    if to_str(rec.get("include_holidays")) != "N":
        s, e = to_date(rec.get("start_date")), to_date(rec.get("end_date")) or to_date(rec.get("start_date"))
        if s and e and e >= s:
            days = [s + dt.timedelta(days=i) for i in range((e - s).days + 1)]
            off = calc.kr_holidays({d.year for d in days})
            work = sum(1 for d in days if d.weekday() < 5 and d not in off)
            rec["hours"] = (to_num(rec.get("hours"), 0) or 0) * work / len(days)
    rec["include_holidays"] = "N"
    # 2026-12-14 사용자: 내부부서명 = 실적 담당자의 부서 (팀원 정보), 모든 줄에 넣음.
    # (11-24에 '내부 타부서'만 남기던 것을 되돌림. 기관이 실제로 낸 장비일지도 모든 줄에 부서가 있음)
    rec["dept"] = to_str(rec.get("dept")) or DEFAULT_DEPT
    if to_str(rec.get("usage_type")) == "내부":
        if not to_str(rec.get("company")):
            rec["company"] = INTERNAL_ORG[0]
        if not digits(rec.get("brn")):
            rec["brn"] = INTERNAL_ORG[1]
    return rec


_SUM_KEYS = ("start_date", "end_date", "hours", "fee", "samples")


def merge_periods(records: list[dict], same_day_hours: bool = False) -> list[dict]:
    """하루씩 나뉜 실적을 기간 한 줄로 합침 (2026-11-23, 목록이 너무 길어서).

    시작·종료일과 시간·사용료·시료수만 빼고 모든 칸이 같은 실적끼리, 날짜가 이어지면
    (사이에 주말·공휴일만 있어도 이어진 것으로 봄) 한 줄로: 시작일 = 처음, 종료일 = 끝,
    사용시간·사용료 = 합계, 시료수 = 가장 큰 값. 같은 달 안에서만 합침
    (i-Tube 규칙: 같은 해, 2개월 이내 / 월별 제출과 맞춤).
    """
    if not records:
        return records
    dates = [to_date(r.get("start_date")) for r in records] + [to_date(r.get("end_date")) for r in records]
    off = calc.kr_holidays({d.year for d in dates if d})

    def rest_only(a: dt.date, b: dt.date) -> bool:  # a~b 사이(양 끝 제외)가 모두 쉬는 날인가
        d = a + dt.timedelta(days=1)
        while d < b:
            if d.weekday() < 5 and d not in off:
                return False
            d += dt.timedelta(days=1)
        return True

    def key(r: dict) -> tuple:
        k = tuple(_cell_value(k, r) for k in KEYS if k not in _SUM_KEYS)
        # 2026-12-17: 날짜별 줄을 합칠 때는 하루 시간이 같은 날끼리만 (기간 줄을 하루씩 고르게 나눠 봐도 주장비 하루 8시간 이하)
        # 그날 그 장비를 혼자 쓴 줄(_solo)은 시간이 달라도 합침 (평균이 그날들 최대를 넘지 않으니까)
        if not same_day_hours:
            return k
        return k + (("혼자",) if r.get("_solo") else ("같이", to_num(r.get("hours"), 0) or 0))

    groups: dict[tuple, list[dict]] = {}
    for r in records:
        groups.setdefault(key(r), []).append(r)
    out: list[dict] = []
    for rows in groups.values():
        rows.sort(key=lambda r: (to_date(r.get("start_date")) or dt.date.min, to_date(r.get("end_date")) or dt.date.min))
        cur = None
        for r in rows:
            s, e = to_date(r.get("start_date")), to_date(r.get("end_date")) or to_date(r.get("start_date"))
            if (cur is not None and s and cur["_e"] and (s.year, s.month) == (cur["_s"].year, cur["_s"].month)
                    and (e.year, e.month) == (cur["_s"].year, cur["_s"].month)
                    and (s <= cur["_e"] + dt.timedelta(days=1) or rest_only(cur["_e"], s))):
                cur["_e"] = max(cur["_e"], e)
                cur["hours"] = (to_num(cur.get("hours"), 0) or 0) + (to_num(r.get("hours"), 0) or 0)
                cur["fee"] = (to_num(cur.get("fee"), 0) or 0) + (to_num(r.get("fee"), 0) or 0)
                cur["samples"] = max(to_num(cur.get("samples"), 1) or 1, to_num(r.get("samples"), 1) or 1)
                continue
            cur = dict(r, _s=s, _e=e)
            out.append(cur)
    for r in out:
        r["start_date"], r["end_date"] = r.pop("_s"), r.pop("_e")
    out.sort(key=lambda r: (r["start_date"] or dt.date.min, to_str(r.get("equip_name"))))
    return out


def merge_safe(rows: list[dict]) -> list[dict]:
    """날짜별 줄을 가능한 한 기간 한 줄로 합치되, i-Tube 가 기간 줄을 평일마다 고르게 나눠 봐도
    주장비 하루 최대(day_limit, 보통 8시간)를 넘지 않을 때만 합침 (2026-12-17 사용자: "이전처럼 한 줄로").

    합치는 조건은 merge_periods 와 같음 (같은 내용, 같은 달, 날짜가 이어짐 · 사이 주말·공휴일만 OK) + 위 하루 최대 검사.
    """
    if not rows:
        return rows
    years = {r["start_date"].year for r in rows}
    off = calc.kr_holidays(years | {y + 1 for y in years})

    def workdays(a: dt.date, b: dt.date) -> list[dt.date]:
        days = [a + dt.timedelta(k) for k in range((b - a).days + 1)]
        return [d for d in days if d.weekday() < 5 and d not in off] or days

    def rest_only(a: dt.date, b: dt.date) -> bool:
        d = a + dt.timedelta(days=1)
        while d < b:
            if d.weekday() < 5 and d not in off:
                return False
            d += dt.timedelta(days=1)
        return True

    dev = lambda r: r["_dev"]  # noqa: E731 - 줄마다 한 번만 만들어 둠 (2026-12-22 속도)
    load: dict[tuple, float] = {}
    runs = []
    for r in rows:
        run = dict(r, _s=r["start_date"], _e=r["end_date"])
        run["_dev"] = (to_str(r.get("equip_code")), to_str(r.get("equip_name")))
        run["_wd"] = workdays(run["_s"], run["_e"])
        for d in run["_wd"]:
            load[dev(run) + (d,)] = load.get(dev(run) + (d,), 0.0) + float(run["hours"]) / len(run["_wd"])
        runs.append(run)
    groups: dict[tuple, list[dict]] = {}
    same = [k for k in KEYS if k not in _SUM_KEYS]
    for r in runs:
        groups.setdefault(dev(r) + tuple(_cell_value(k, r) for k in same), []).append(r)
    out = []
    for g in groups.values():
        g.sort(key=lambda r: r["_s"])
        cur = None
        for r in g:
            ok = (cur is not None and (r["_s"].year, r["_s"].month) == (cur["_s"].year, cur["_s"].month)
                  and (r["_e"].year, r["_e"].month) == (cur["_s"].year, cur["_s"].month)
                  and (r["_s"] <= cur["_e"] + dt.timedelta(days=1) or rest_only(cur["_e"], r["_s"])))
            if ok:
                wd = workdays(cur["_s"], max(cur["_e"], r["_e"]))
                h = float(cur["hours"]) + float(r["hours"])
                lim = (to_num(r.get("day_limit")) or 8.0) + 1e-9
                old = {}
                for x in (cur, r):
                    for d in x["_wd"]:
                        old[d] = old.get(d, 0.0) + float(x["hours"]) / len(x["_wd"])
                ok = all(load.get(dev(r) + (d,), 0.0) - old.get(d, 0.0) + h / len(wd) <= lim for d in wd)
            if ok:
                for d, v in old.items():
                    load[dev(r) + (d,)] -= v
                for d in wd:
                    load[dev(r) + (d,)] = load.get(dev(r) + (d,), 0.0) + h / len(wd)
                cur["_e"], cur["_wd"], cur["hours"] = max(cur["_e"], r["_e"]), wd, h
                cur["fee"] = (to_num(cur.get("fee"), 0) or 0) + (to_num(r.get("fee"), 0) or 0)
                cur["samples"] = max(to_num(cur.get("samples"), 1) or 1, to_num(r.get("samples"), 1) or 1)
                continue
            cur = r
            out.append(cur)
    for r in out:
        r["start_date"], r["end_date"] = r.pop("_s"), r.pop("_e")
        r.pop("_wd", None)
        r.pop("_dev", None)
    out.sort(key=lambda r: (r["start_date"], to_str(r.get("equip_name"))))
    return out


def split_days(records: list[dict], daily: pd.DataFrame) -> list[dict]:
    """실적을 날짜별 줄로 나누고 사용시간 = 가동률(KPI)과 같은 그날 몫 (2026-12-17).

    사용자: "어차피 주장비가 대표로 써지는 것이기 때문에 하루에는 한줄만 들어가는게 맞습니다. 노칭기가 하루에
    양극음극 각각 8시간씩 돌았으면 아이튜브 자료에는 하루에 8시간 기록만 남는거죠."
    daily = calc.expand_daily(전체 실적, caps=db.day_caps()) → 주장비(+세부장비) 하루 합계 최대 8시간, 주말·공휴일 0,
    하루 24시간 기록도 평일 8시간. 같은 날 같은 주장비·같은 내용(업체·목적 등)의 줄은 하나로 합치고
    (노칭기 양극+음극 → 8시간 한 줄), 업체가 다르면 업체마다 한 줄이지만 합계는 8시간을 넘지 않음.
    사용료 = 실적 사용료를 그 실적의 첫날 줄에 (합계 그대로).
    """
    if daily is None or not records:
        return list(records)
    ids = {r.get("id") for r in records}
    d = daily[daily["log_id"].isin(ids) & (daily["hours"] > 0)]
    by_id = {r.get("id"): r for r in records}
    out = []
    first = d.groupby("log_id")["day"].min().to_dict()
    for lid, day, h in zip(d["log_id"], d["day"], d["hours"]):
        r = by_id[lid]
        # 사용료는 나누지 않고 그 실적의 첫날 줄에 통째로 (원 단위 반올림으로 합계가 어긋나지 않게)
        fee = (to_num(r.get("fee"), 0) or 0) if day == first[lid] else 0
        day = to_date(day)
        out.append(dict(r, start_date=day, end_date=day, hours=float(h), fee=fee, include_holidays="N"))
    # 같은 날·같은 i-Tube 장비·같은 업체는 한 줄 (내용 칸은 그날 가장 오래 쓴 실적 것, 시간·사용료는 합계)
    same: dict[tuple, dict] = {}
    for r in sorted(out, key=lambda r: -r["hours"]):
        k = (to_str(r.get("equip_code")), to_str(r.get("equip_name")), r["start_date"],
             to_str(r.get("company")) or f"내부:{to_str(r.get('dept'))}")
        if k in same:
            same[k]["hours"] += r["hours"]
            same[k]["fee"] += r["fee"]
            same[k]["samples"] = max(to_num(same[k].get("samples"), 1) or 1, to_num(r.get("samples"), 1) or 1)
        else:
            same[k] = r
    rows = list(same.values())
    # 마지막 안전장치: i-Tube 한 줄 단위(장비번호)의 그날 합계가 하루 최대(day_limit, 8시간 × 묶인 대수)를 넘으면 비율대로 줄임
    # (가동률 묶음과 i-Tube 장비가 어긋나는 장비 구성이 생겨도 i-Tube 에는 하루 최대까지만)
    day_sum: dict[tuple, float] = {}
    for r in rows:
        k = (to_str(r.get("equip_code")), to_str(r.get("equip_name")), r["start_date"])
        day_sum[k] = day_sum.get(k, 0.0) + r["hours"]
    for r in rows:
        lim = to_num(r.get("day_limit"))
        t = day_sum[(to_str(r.get("equip_code")), to_str(r.get("equip_name")), r["start_date"])]
        if lim and t > lim:
            r["hours"] = r["hours"] * lim / t
    return rows


def left_out(records: list[dict], daily: pd.DataFrame) -> list[dict]:
    """가동률에 시간이 하나도 안 잡혀 i-Tube 파일에서 빠지는 실적 (주말·공휴일에만 쓴 실적, 0시간 실적)."""
    if daily is None or not records:
        return []
    have = set(daily.loc[daily["hours"] > 0, "log_id"])
    return [r for r in records if r.get("id") not in have]


def _round_days(rows: list[dict]) -> list[dict]:
    """날짜별 줄의 시간을 정수로: 장비·날짜마다 합계 = 그날 가동률 몫을 반올림한 값 (하루 최대 8시간을 넘지 않음).

    업체가 여럿이면 남는 1시간은 소수점이 큰 쪽부터, 같으면 그동안 덜 받은 업체부터 (날마다 같은 업체만 손해 보지 않게).
    """
    carry: dict[tuple, float] = {}
    days: dict[tuple, list[dict]] = {}
    for r in rows:
        days.setdefault((to_str(r.get("equip_code")), to_str(r.get("equip_name")), r["start_date"]), []).append(r)
    for (code, name, _), rs in sorted(days.items(), key=lambda kv: (kv[0][0], kv[0][1], kv[0][2])):
        who = [(code, name, to_str(r.get("company")) or f"내부:{to_str(r.get('dept'))}") for r in rs]
        exact = [float(r["hours"]) for r in rs]
        # 그날 합계: 반올림하되 장비별로 남은 소수점을 이어 받아 달·연 합계도 가동률과 같게 (내림~올림 사이 → 하루 최대를 넘지 않음)
        tot = sum(exact)
        dk = (code, name)
        target = min(max(int(tot + carry.get(dk, 0.0) + 0.5 + 1e-9), int(tot + 1e-9)), math.ceil(tot - 1e-9))
        carry[dk] = carry.get(dk, 0.0) + tot - target
        ints = [int(x + 1e-9) for x in exact]
        order = sorted(range(len(rs)), key=lambda i: (exact[i] - ints[i]) + carry.get(who[i], 0.0), reverse=True)
        for i in order[:max(target - sum(ints), 0)]:
            ints[i] += 1
        for r, w, x, n in zip(rs, who, exact, ints):
            carry[w] = carry.get(w, 0.0) + x - n
            r["hours"] = n
            r["_solo"] = len(rs) == 1
    # 반올림으로 0시간이 된 줄은 i-Tube 에 못 올리므로, 그 줄의 사용료는 같은 장비·같은 업체의 가까운 줄로 옮김 (사용료 합계 그대로)
    by_who: dict[tuple, list[dict]] = {}
    for r in rows:
        by_who.setdefault((to_str(r.get("equip_code")), to_str(r.get("equip_name")),
                           to_str(r.get("company")) or f"내부:{to_str(r.get('dept'))}"), []).append(r)
    for rs in by_who.values():
        rs.sort(key=lambda r: r["start_date"])
        live = [r for r in rs if r["hours"] > 0]
        for r in rs:
            if r["hours"] <= 0 and (to_num(r.get("fee"), 0) or 0):
                if live:
                    near = min(live, key=lambda x: abs((x["start_date"] - r["start_date"]).days))
                    near["fee"] = (to_num(near.get("fee"), 0) or 0) + r["fee"]
                    r["fee"] = 0
                else:  # 그 업체 줄이 모두 0시간: 그날 시간이 가장 많은 같은 장비 줄에서 1시간을 넘겨받아 남김 (하루 합계 그대로)
                    k = (to_str(r.get("equip_code")), to_str(r.get("equip_name")), r["start_date"])
                    big = max(days[k], key=lambda x: x["hours"])
                    lim = to_num(r.get("day_limit")) or 8
                    if big["hours"] >= 2:
                        big["hours"] -= 1
                    elif sum(x["hours"] for x in days[k]) + 1 > lim:
                        continue  # 하루 최대가 먼저 (이런 경우는 left_out 처럼 화면에 알림)
                    r["hours"] = 1
                    live.append(r)
    return rows


def prepare(records: list[dict], history: list[dict] | None = None, daily: pd.DataFrame | None = None) -> list[dict]:
    """엑셀에 들어갈 줄 그대로: 빈칸 채우기 → (daily 가 있으면) 날짜별 가동률 몫으로 나누기 → 기간 합치기 → 0시간 줄 빼기."""
    known = known_details(list(history or []) + list(records))
    rows = [_fill_defaults(r, known) for r in split_days(records, daily)]
    if daily is not None:  # 날짜별 정수 시간 → 하루 시간이 같은 날끼리만 기간 한 줄로
        out = merge_safe(_round_days(rows))
        for r in out:
            r.pop("_solo", None)
            r["hours"] = int(round(to_num(r.get("hours"), 0) or 0))
    else:
        out = merge_periods(rows)
    out = [r for r in out if (to_num(r.get("hours"), 0) or 0) > 0]  # 주말에만 쓴 실적은 빠짐
    # 2026-12-24: 장비별로 모아서 (장비 목록 순서 → 날짜). equip_order 가 없으면 날짜순 그대로
    if any(r.get("equip_order") is not None for r in out):
        out.sort(key=lambda r: (to_num(r.get("equip_order"), 1e9), to_str(r.get("equip_name")), r["start_date"],
                                to_str(r.get("company"))))
    return out


def check_rows(rows: list[dict]) -> list[dict]:
    """prepare 결과를 엑셀 칸 값(정수 시간 등)으로 i-Tube 규칙 검사. 문제 있는 줄만."""
    from core import rules
    out = []
    for r in rows:
        v = dict(r, hours=_cell_value("hours", r), brn=_cell_value("brn", r))
        for msg in rules.validate(v):
            out.append({"시작일": to_date(r.get("start_date")), "장비": to_str(r.get("equip_name")),
                        "기관": to_str(r.get("company")), "문제": msg})
    return out


def make_itube_file(records: list[dict], equipment_rows: list[tuple[str, str]],
                    template_bytes: bytes | None = None, history: list[dict] | None = None,
                    daily: pd.DataFrame | None = None, ready: list[dict] | None = None) -> bytes:
    """실적 목록을 i-Tube 업로드 양식에 채워 xlsx 바이트로 돌려줍니다.

    template_bytes 가 있으면(설정에서 올린 공식 양식) 그 파일에 그대로 채우고,
    없으면 build_blank 로 만든 양식에 채웁니다.
    history: 빈칸을 채울 때 참고할 전체 실적 (없으면 records 만 참고).
    daily: 가동률 계산의 날짜별 몫 (calc.expand_daily + db.day_caps). 주면 주장비 하루 최대 8시간 (split_days).
    """
    records = prepare(records, history, daily) if ready is None else ready  # ready = 화면에서 이미 만든 줄
    if template_bytes:
        wb = load_workbook(io.BytesIO(template_bytes))
        ws = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb.worksheets[0]
        styles = [copy(ws.cell(FIRST_ROW, c)._style) for c in range(1, len(KEYS) + 1)]
        for row in ws.iter_rows(min_row=FIRST_ROW, max_row=max(ws.max_row, FIRST_ROW)):
            for c in row:
                c.value = None
        for i, rec in enumerate(records):
            r = FIRST_ROW + i
            for j, key in enumerate(KEYS, start=1):
                c = ws.cell(r, j, _cell_value(key, rec))
                c._style = copy(styles[j - 1])
            ws.row_dimensions[r].height = 49.5
    else:
        wb = build_blank(equipment_rows)
        ws = wb["Sheet1"]
        last = max(302, FIRST_ROW + len(records) - 1)
        for r in range(FIRST_ROW, last + 1):
            rec = records[r - FIRST_ROW] if r - FIRST_ROW < len(records) else {}
            for j, key in enumerate(KEYS, start=1):
                c = ws.cell(r, j, _cell_value(key, rec) if rec else None)
                _style_data_cell(c, key)
            ws.row_dimensions[r].height = 49.5
        _add_validations(ws, last)
    wb.active = 0
    bio = io.BytesIO()
    wb.save(bio)
    return bio.getvalue()


def read_itube_file(data: bytes) -> tuple[list[dict], list[tuple[str, str]]]:
    """작성된 i-Tube 양식에서 실적 행과 (Sheet4가 있으면) 장비 목록을 읽습니다."""
    wb = load_workbook(io.BytesIO(data), data_only=True)
    ws = wb["Sheet1"] if "Sheet1" in wb.sheetnames else wb.worksheets[0]
    header_row = FIRST_ROW - 1
    for r in range(1, 11):  # 헤더 위치가 다른 파일 대비
        if to_str(ws.cell(r, 13).value) == "장비명" and to_str(ws.cell(r, 1).value) == "사용목적":
            header_row = r
            break
    rows = []
    for values in ws.iter_rows(min_row=header_row + 1, max_col=len(KEYS), values_only=True):
        rec = {k: v for k, v in zip(KEYS, values)}
        if not to_str(rec.get("equip_name")) or to_num(rec.get("hours")) is None:
            continue
        for k in ("start_date", "end_date"):
            v = rec.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                rec[k] = dt.date(1899, 12, 30) + dt.timedelta(days=int(v))
            else:
                rec[k] = to_date(v)
        rec["brn"] = digits(rec.get("brn"))
        for k in ("purpose", "usage_type", "company", "dept", "industry", "item", "sub_item", "product",
                  "disclose", "detail", "equip_name", "equip_code", "equip_kind", "include_holidays",
                  "purpose_detail", "etc"):
            rec[k] = to_str(rec.get(k))
        rec["disclose"] = rec["disclose"] or "N"
        rec["include_holidays"] = rec["include_holidays"] or "Y"
        rec["samples"] = int(to_num(rec.get("samples"), 1) or 1)
        rec["fee"] = int(to_num(rec.get("fee"), 0) or 0)
        rec["hours"] = int(round(to_num(rec.get("hours"), 0)))
        rows.append(rec)

    master: list[tuple[str, str]] = []
    if "Sheet4" in wb.sheetnames:
        for name, code in wb["Sheet4"].iter_rows(min_col=1, max_col=2, values_only=True):
            name, code = to_str(name), to_str(code)
            if name and not name.startswith("#"):
                master.append((name, "" if code in ("등록중", "#REF!") else code))
    return rows, master


def make_report(period_label: str, summary: pd.DataFrame, tot: dict, monthly: pd.DataFrame,
                by_purpose: pd.DataFrame, by_type: pd.DataFrame, logs: pd.DataFrame,
                target: float, annual: float) -> bytes:
    """가동률 분석 보고서 (요약 / 장비별 / 월별 / 목적·유형별 / 실적목록)."""
    bio = io.BytesIO()
    summary_rows = [
        ("분석기간", period_label),
        ("KPI 대상 장비 수", tot["equip_count"]),
        ("미사용 장비 수", tot["idle_count"]),
        ("총 사용시간(h)", round(tot["used"], 1)),
        ("총 가용시간(h)", round(tot["avail"], 1)),
        (w("평균 가동률(%)"), round(tot["util"], 1)),
        (w("목표 가동률(%)"), target),
        ("사용료 합계(원)", round(tot["fee"])),
        ("연간 기준시간(h)", annual),
        ("작성일", dt.date.today().isoformat()),
    ]
    eq = summary.drop(columns=["equip_id", "최상위"], errors="ignore").copy()
    eq["KPI"] = eq["KPI"].map({True: "대상", False: "제외"})
    eq["목표달성"] = eq["가동률"].map(lambda v: "" if v is None or pd.isna(v) else ("달성" if v >= target else "미달"))
    eq = eq.sort_values("가동률", ascending=False, na_position="last").round({"사용시간": 1, "가용시간": 1, "가동률": 1, "사용료": 0})

    log_cols = {"start_date": "사용시작일", "end_date": "사용종료일", "equip_name": "장비명", "equip_code": "장비번호",
                "purpose": "사용목적", "usage_type": "활용유형", "company": "기업명", "hours": "사용시간",
                "fee": "사용료", "product": "제품명", "created_by": "담당자"}
    lg = logs[list(log_cols)].rename(columns=log_cols).copy()
    for c in ("사용시작일", "사용종료일"):
        lg[c] = pd.to_datetime(lg[c]).dt.date

    with pd.ExcelWriter(bio, engine="openpyxl") as xw:
        pd.DataFrame(summary_rows, columns=["항목", "값"]).to_excel(xw, sheet_name="요약", index=False)
        eq.rename(columns=w).to_excel(xw, sheet_name=w("장비별 가동률"), index=False)
        monthly.round(1).rename(columns=w).to_excel(xw, sheet_name="월별 추이", index=False)
        by_purpose.round(1).to_excel(xw, sheet_name="사용목적별", index=False)
        by_type.round(1).to_excel(xw, sheet_name="활용유형별", index=False)
        lg.to_excel(xw, sheet_name="실적목록", index=False)
        for ws in xw.book.worksheets:
            for cell in ws[1]:
                cell.font = Font(name="맑은 고딕", bold=True)
                cell.fill = PatternFill("solid", fgColor="DDE7F3")
                cell.alignment = _CENTER
            for col in ws.columns:
                width = max(len(str(c.value or "")) for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(10, width * 1.6), 50)
            ws.freeze_panes = "A2"
    return bio.getvalue()
