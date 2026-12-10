"""유지보수 기록 → 기관 '3. 2026 유지보수 현황' 엑셀 양식 그대로 (2026-12-10).

양식 = assets/maint_template.xlsx (사용자가 준 '2026년도 특화센터 장비활용 및 관리실적' 엑셀의 그 시트만 남기고
기록을 지운 것: 1~2행 제목, 3행 = 기록 한 줄의 서식). 앱에서는 엑셀에 실제로 채워 쓰는 칸만 입력하고,
나머지 칸(i-Tube·ZEUS 번호, 구입년도, 노후장비, 부서·팀)은 장비 목록·담당자 표에서 채웁니다.
"""
from __future__ import annotations

import copy
import io
import re
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

TEMPLATE = Path(__file__).resolve().parent.parent / "assets" / "maint_template.xlsx"
FIRST = 3          # 첫 기록 줄
LAST_COL = 25      # Y열 ('예시' 칸까지 서식)
DEPT, TEAM = "차세대에너지센터", "배터리산업팀"  # 담당자 표에 없을 때
OLD_YEARS = 10     # 구입 후 이만큼 지나면 노후장비 '해당'


def _txt(v) -> str:
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return ""
    return str(v).strip()


def bought_year(row: dict) -> int | None:
    """도입일의 해. 없으면 i-Tube 번호 앞 두 자리(예: 2212-C-0709 → 2022)."""
    d = row.get("acquired_on")
    if d is not None and not pd.isna(d) and hasattr(d, "year"):
        return int(d.year)
    m = re.match(r"^(\d{2})(\d{2})-", _txt(row.get("code")))
    return 2000 + int(m.group(1)) if m else None


def own_device(eid, eq_rows: dict[int, dict]) -> dict:
    """i-Tube·ZEUS 번호가 있는 장비까지 위로 올라감 (세부장비를 골라도 소속 장비 이름·번호로)."""
    if eid is None or pd.isna(eid):
        return {}
    cur = eq_rows.get(int(eid), {})
    seen = set()
    while cur and not (_txt(cur.get("code")) or _txt(cur.get("nfec"))):
        p = cur.get("parent_id")
        if p is None or pd.isna(p) or int(p) in seen:
            break
        seen.add(int(p))
        cur = eq_rows.get(int(p), cur)
    return cur


def reportable(df: pd.DataFrame) -> pd.DataFrame:
    """기관 양식에 올릴 기록 = 비용이 있고(0원·빈칸 제외) 수리가 끝난 것 (완료 칸이 비었거나 '완료').
    2026-12-10: 팀 고장·수리 이력(무상 수리, 진행 중 건 포함)을 함께 넣으면서 정한 규칙."""
    if df.empty:
        return df
    cost = pd.to_numeric(df["cost_k"], errors="coerce").fillna(0)
    done = df["done"].fillna("").astype(str).str.strip() if "done" in df else pd.Series("", index=df.index)
    return df[(cost > 0) & done.isin(["", "완료"])]


def rows_for(df: pd.DataFrame, eq: pd.DataFrame, staff: pd.DataFrame) -> list[list]:
    """기록 → 엑셀 B~X 칸 값 (기록 순서 그대로)."""
    eq_rows = {int(r["id"]): r for r in eq.to_dict("records")}
    who = {_txt(r["name"]): r for r in staff.to_dict("records")}
    out = []
    for n, r in enumerate(df.to_dict("records"), start=1):
        dev = own_device(r.get("equip_id"), eq_rows)
        name = _txt(dev.get("name")) or _txt(r.get("equip_ref"))
        by = bought_year(dev) if dev else None
        year = r.get("year")
        year = int(year) if year is not None and not pd.isna(year) else None
        old = "" if not (by and year) else ("해당" if year - by >= OLD_YEARS else "미해당")
        person = _txt(r.get("staff"))
        s = who.get(person, {})
        cost = r.get("cost_k")
        cost = None if cost is None or pd.isna(cost) else (int(cost) if float(cost).is_integer() else float(cost))
        out.append([
            year, n, name,
            (_txt(dev.get("code")) or "-") if dev else "", (_txt(dev.get("nfec")) or "-") if dev else "",
            f"{by}년" if by else "", f"{by}년" if by else "", old,
            _txt(s.get("dept")) or DEPT, _txt(s.get("team")) or TEAM, person, _txt(r.get("purpose")),
            cost, None, _txt(r.get("content")) or _txt(r.get("fail")), _txt(r.get("doc")),
        ] + [None] * 7)  # R 수량 ~ X 소요시간: 기관 양식에 있지만 쓰지 않는 칸
    return out


def to_excel(df: pd.DataFrame, eq: pd.DataFrame, staff: pd.DataFrame) -> bytes:
    wb = load_workbook(TEMPLATE)
    ws = wb.worksheets[0]
    style = [copy.copy(ws.cell(FIRST, c)._style) for c in range(1, LAST_COL + 1)]
    height = ws.row_dimensions[FIRST].height
    rows = rows_for(df, eq, staff)
    for i, vals in enumerate(rows):
        r = FIRST + i
        for c in range(1, LAST_COL + 1):
            ws.cell(r, c)._style = copy.copy(style[c - 1])
        for j, v in enumerate(vals):
            ws.cell(r, 2 + j).value = v if v != "" else None
        if height:
            ws.row_dimensions[r].height = height
    last = FIRST + max(len(rows), 1) - 1
    ws.auto_filter.ref = f"B2:X{last}"
    ws.print_area = f"B1:X{last}"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
