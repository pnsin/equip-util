"""장비 사용 등록 › 장비표 (2026-11-23 사용자): 예전 엑셀처럼 왼쪽 = 장비, 오른쪽 = 날짜.

- 위 버튼으로 시험(환경) · 시험(충방전) · 제조(오창) · 제조(문백) · 분석 중 하나를 고르면 그 장비만 줄로 나옴 (충방전기는 센터 상관없이 시험(충방전)).
- 칸 = 시간 + 업체 약칭 (업체마다 색), 며칠 이어지는 실적(기간·묶음)은 띠 하나. 같은 장비에서 겹치면 줄이 나뉨.
- 칸을 누르면 오른쪽 입력 카드가 그 장비·날짜로 열림 (있는 실적이면 그 실적). 빈칸 여러 개를 끌면 장기(기간) 입력.
- 기간 실적도 날짜 칸마다 시간+업체 (엑셀처럼). 칸 고르기 → Ctrl+C/V, Delete, Ctrl+Z.
"""
from __future__ import annotations

import datetime as dt
import html
import re

import pandas as pd
import streamlit as st

from core import db
from core import period as per
from core.calc import expand_daily_raw
from core import guest
from core.period import kr_holidays
from ui_style import BAR_BUSY, BAR_INNER, BAR_MINE, BAR_TP, BAR_OUTER, COMPANY_PALETTE, NAME_W, company_bar_colors, company_color_map, zoom_css, zoom_toggle

# 2026-11-23 사용자: 문백 장비(제조 라인 + 충방전기 + 실환경모사·안전시험 챔버)는 예전 문백 엑셀처럼 한 버튼에
MB = "제조(문백)"  # 문백 센터 장비 (제조 라인·시험 챔버; 충방전기는 2026-12-16부터 시험(충방전)). 2026-11-24 사용자: 버튼 이름은 제조(문백)
GROUPS = ["시험(환경)", "시험(충방전)", "제조(오창)", MB, "분석"]
# 구분 버튼 (글자·점 색, 고른 바탕색) — 장비 가동 현황 구분 버튼과 같은 색 (2026-12-17)
GROUP_PAIR = {"시험(환경)": ("#9A3412", "#FDE8E4"), "시험(충방전)": ("#8A2E5A", "#F6E3EC"), "제조(오창)": ("#1E4D3B", "#E6F2EC"),
              MB: ("#92400E", "#FEF3C7"), "분석": ("#4C3575", "#EFEBF8"), "기타": ("#3F3D38", "#EAE8E3")}
WEEK = "월화수목금토일"
# 막대 색 = ui_style (2026-12-15 사용자: "업체별로 색은 좀 다르면 좋겠는데요") — 내부 = 살구, 외부 업체마다 다른 연한 색.
# 장비 사용 등록 표·장비 가동 현황이 같은 규칙(month_colors)이라 같은 업체 = 같은 색.
INNER = BAR_INNER[1]
OUTER = BAR_OUTER[1]
_BG = {BAR_INNER[1]: BAR_INNER[0], BAR_BUSY[1]: BAR_BUSY[0], **{fg: bg for bg, fg in COMPANY_PALETTE},
       BAR_MINE[1]: BAR_MINE[0], BAR_TP[1]: BAR_TP[0]}


def equip_groups(eq: pd.DataFrame) -> dict[int, str]:
    """장비 ID → 버튼. 구분은 장비 가동 현황과 같은 규칙(맨 위 장비를 따름), 제조만 센터로 오창(제조검증·MV)/문백."""
    from core import status
    if guest.on():  # 2026-12-22 사용자: 외부(위탁) 화면은 문백 장비 전부를 한 표로 (버튼 없이)
        return {int(i): MB for i in eq["id"]}
    grp = status.device_group(eq, db.load_channels())
    cen = db.equip_centers(eq)
    root = {int(i): int(r) for i, r in zip(eq["id"], eq["root_id"]) if pd.notna(r) and int(r)} if "root_id" in eq else {}
    out = {}
    for i in eq["id"].astype(int):
        g = grp.get(root.get(i, i), grp.get(i, "기타"))
        # 2026-12-16 사용자: 문백 충방전기도 장비 가동 현황처럼 '시험(충방전)'에 (현황과 등록이 같게)
        if g == status.CHARGER or grp.get(i) == status.CHARGER:
            out[i] = "시험(충방전)"
        elif db.center_short(cen.get(i, "")) == "문백":
            out[i] = MB
        elif g == "제조":
            out[i] = "제조(오창)"
        elif g == "시험":
            out[i] = "시험(환경)"
        elif g == "분석":
            out[i] = "분석"
        else:
            out[i] = "기타"
    return out


def is_inner(name) -> bool:
    """내부 사용인지: 업체 칸이 비었거나 '내부', 또는 충북테크노파크 (2026-12-09 사용자: 내부 = 충북테크노파크)."""
    n = db.to_str(name).replace(" ", "")
    return not n or n == "내부" or "충북테크노파크" in n


def short_company(name: str) -> str:
    """업체 약칭: (주)·주식회사 등을 떼고 앞 다섯 글자 (칸이 좁아서)."""
    n = db.to_str(name)
    if is_inner(n):
        return "내부"
    if n == guest.BUSY:
        return n
    n = re.sub(r"\(주\)|㈜|주식회사|\(재\)|\(사\)|재단법인|사단법인|\(유\)|유한회사", "", n).strip()
    return n[:5] or "내부"


def company_color(name: str, cmap: dict | None = None) -> str:
    """막대 글씨 색: 내부 = 살구 계열, 외부 업체 = 업체마다 다른 색 (바탕은 _BG[글씨 색])."""
    return company_bar_colors(name, is_inner(name), cmap)[1]


def month_colors(logs: pd.DataFrame, d0: dt.date, d1: dt.date) -> dict:
    """d0~d1 이 걸친 달(1일~말일)의 모든 외부 업체 실적 → 업체 색표. 두 화면이 같은 달이면 같은 색표가 나옴."""
    if logs is None or logs.empty:
        return {}
    m0 = d0.replace(day=1)
    m1 = (d1.replace(day=1) + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    end = logs["end_date"].fillna(logs["start_date"])
    near = logs[(logs["start_date"] <= pd.Timestamp(m1)) & (end >= pd.Timestamp(m0))]
    names = [db.to_str(c) for c in near["company"]] if "company" in near else []
    names = [n for n in names if not is_inner(n) and n != guest.BUSY]
    try:
        co = db.load_companies()
        from ui_style import _company_key
        order = {_company_key(n): int(i) for i, n in zip(co["id"], co["name"]) if pd.notna(i) and db.to_str(n)}
    except Exception:  # noqa: BLE001 - 업체 목록을 못 읽어도 색은 나옴 (이름으로)
        order = {}
    return company_color_map(names, order)


def _rgba(c: str, a: float) -> str:
    c = c.lstrip("#")
    return f"rgba({int(c[:2], 16)},{int(c[2:4], 16)},{int(c[4:], 16)},{a})"


def _ch_label(rec: dict) -> str:
    """충방전기 채널 일부를 쓴 실적이면 'n ch' (전체면 빈칸)."""
    part = db.to_str(rec.get("ch_part"))
    if not part:
        return ""
    try:
        from core import chargers
        n = len(chargers.nums(part))
        return f"{n}ch" if n else ""
    except Exception:  # noqa: BLE001 - 표시용이라 못 읽으면 생략
        return ""


def build(eq: pd.DataFrame, logs: pd.DataFrame, cfg: dict, month: dt.date, group: str, hide_off: bool) -> dict:
    """화면에 그릴 표 데이터: 날짜 열, 묶음(구분 칸)별 장비 줄, 줄마다 실적(날짜 칸)."""
    m0 = month.replace(day=1)
    m1 = (m0 + dt.timedelta(days=32)).replace(day=1) - dt.timedelta(days=1)
    ts0, ts1 = pd.Timestamp(m0), pd.Timestamp(m1)
    groups = equip_groups(eq)
    hol = kr_holidays({m0.year})
    order = [int(i) for i in eq["id"]]
    short = dict(zip(eq["id"].astype(int), eq["short"]))
    parent = {int(i): int(p) for i, p in zip(eq["id"], eq["parent_id"]) if pd.notna(p)} if "parent_id" in eq else {}
    root = {int(i): int(r) for i, r in zip(eq["id"], eq["root_id"]) if pd.notna(r) and int(r)} if "root_id" in eq else {}
    cen = db.equip_centers(eq)
    cmap = month_colors(logs, m0, m1)
    near = logs[(logs["start_date"] <= ts1) & (logs["end_date"].fillna(logs["start_date"]) >= ts0)] if not logs.empty else logs
    near = near[near["equip_id"].map(lambda v: groups.get(int(v)) == group)] if not near.empty else near
    # 2026-11-24 사용자: 세부장비를 따로 쓸 수 없는 묶음(SMT)은 주장비 한 줄로, 표 맨 아래에
    one = {i for i in order if groups.get(i) == group and root.get(i, i) == i and is_one_row(short.get(i, ""))}
    up = {i: root[i] for i in order if root.get(i) in one and i != root[i]}
    if up and not near.empty:
        near = near.assign(equip_id=near["equip_id"].map(lambda v: up.get(int(v), int(v))))
    with_logs = set(near["equip_id"].astype(int)) if not near.empty else set()
    leaves = set(db.pick_ids(eq, m1))
    ids = [i for i in order if groups.get(i) == group and i not in up and (i in leaves or i in with_logs or i in one)]

    # 구분 칸: 제조는 라인(맨 위 장비), 문백은 라인·충방전기 묶음 + 시험 챔버, 나머지는 센터
    from core import status
    dg = status.device_group(eq, db.load_channels())

    def section(i: int) -> str:
        if i in one:
            return "SMT"
        if group == MB and dg.get(root.get(i, i)) == "시험":
            return "시험 챔버"
        if group.startswith("제조") or group == MB:
            return short.get(root.get(i, i), "")
        return cen.get(i, "") or "기타"  # 2026-11-24 사용자: 센터는 정식 이름으로
    sec_order: list[str] = []
    for i in ids:
        s = section(i)
        if s not in sec_order:
            sec_order.append(s)
    ids.sort(key=lambda i: (i in one, sec_order.index(section(i))))  # 같은 묶음끼리 모음, 한 줄 묶음은 맨 아래

    # 실적 → 한 건(묶음ID로 이은 기간 실적은 하나)
    items_by_eq: dict[int, list[dict]] = {}
    if not near.empty:
        lg = near.copy()
        lg["end_date"] = lg["end_date"].fillna(lg["start_date"])
        ser = lg["series"].map(db.to_str) if "series" in lg else pd.Series([""] * len(lg), index=lg.index)
        lg["_k"] = [s or f"#{i}" for s, i in zip(ser, lg["id"])]
        full = logs.copy()
        full["end_date"] = full["end_date"].fillna(full["start_date"])
        for (eid, k), g in lg.groupby(["equip_id", "_k"], sort=False):
            g = g.sort_values("start_date")
            first = g.iloc[0].to_dict()
            allg = per.series_rows(full, int(first["id"])) if k[0] != "#" else g
            s, e = db.to_date(allg["start_date"].min()), db.to_date(allg["end_date"].max())
            period = s != e or k[0] != "#"
            hours = float(pd.to_numeric(g["hours"], errors="coerce").fillna(0).sum())
            if period:
                try:
                    pdh = float(per.per_day_of(allg))
                except Exception:  # noqa: BLE001
                    pdh = 0.0
                hlab = f"{pdh:g}h/일" if pdh else ""
            else:
                hlab = f"{hours:g}"
            comp = db.to_str(first.get("company"))
            # 날짜별 시간 (기간 실적도 칸마다 보이게; 주말 제외 실적은 주말 칸이 비어 있음)
            if period:
                dd = expand_daily_raw(g, cfg.get("alloc_mode", "spread"))
                per_day = {d.date(): float(h) for d, h in dd.groupby("day")["hours"].sum().items() if h > 0}
            else:
                per_day = {s: hours}
            items_by_eq.setdefault(int(eid), []).append({
                "log": int(first["id"]), "s": s, "e": e, "period": period, "h": hlab, "days": per_day,
                # 2026-12-22 사용자: 외부 화면에서 앤비티에스 = 'NBTS' (대문자 약어)
                "co": "NBTS" if guest.on() and comp != guest.BUSY else short_company(comp), "full": comp or "내부",
                "color": BAR_TP[1] if comp == guest.BUSY else (BAR_MINE[1] if guest.on() else company_color(comp, cmap)),
                "ch": _ch_label(first)})

    # 보이는 날짜: 주말·공휴일 숨기기를 켜도, 하루짜리 실적이 있는 날은 보임
    days = [m0 + dt.timedelta(days=n) for n in range((m1 - m0).days + 1)]
    off = {d for d in days if d.weekday() >= 5 or d in hol}
    if hide_off:
        busy = {it["s"] for v in items_by_eq.values() for it in v if not it["period"]}
        days = [d for d in days if d not in off or d in busy]

    rows = []
    for i in ids:
        its = sorted(items_by_eq.get(i, []), key=lambda it: (it["s"], not it["period"]))
        lanes: list[list[dict]] = []
        for it in its:
            vis = [d for d in days if d in it["days"]]
            if not vis:
                continue
            it = {**it, "vis": set(vis)}
            for ln in lanes:  # 같은 날 겹치는 실적은 줄을 나눔 (한 실적은 늘 같은 줄)
                if all(not (it["vis"] & o["vis"]) for o in ln):
                    ln.append(it)
                    break
            else:
                lanes.append([it])
        p = parent.get(i)
        name = re.sub(r"\s*\+\s*챔버.*$", "", short.get(i, str(i)))  # '…+챔버 3대(문백#1~#3)' 는 줄 이름에서 뺌
        name = re.sub(r"\s·\s(문백|오창|제조검증|MV)$", "", name)  # 센터별로 나눈 표라 같은 이름 구분용 꼬리는 뺌
        sub = short.get(p, "") if p is not None and not group.startswith("제조") and group != MB else ""
        if sub and sub in name:
            sub = ""
        if i in one:
            name = short.get(i, name)  # 표면실장 기술지원 장비(SMT) 한 줄
        elif (group.startswith("제조") or group == MB) and root.get(i, i) == i and any(parent.get(j) == i for j in ids):
            name = "라인 전체" if dg.get(i) == "제조" else "장비 전체"
        pole = 0
        if group.startswith("제조") or group == MB:
            # 2026-11-25 사용자: '(양극)/(음극)' 장비는 왼쪽에 양극·음극 병합, 오른쪽엔 장비 이름만. 양극 위·음극 아래
            m = re.match(r"^(.*?)\s*\((양극|음극)\)$", name)
            if m:
                name, sub, pole = m.group(1), m.group(2), (1 if m.group(2) == "양극" else 2)
        rows.append({"id": i, "name": name, "full": short.get(i, str(i)), "parent": sub, "sec": section(i),
                     "lanes": lanes or [[]], "_o": (0 if name in ("라인 전체", "장비 전체") else pole or 3)})
    first: dict[str, int] = {}
    for n, r in enumerate(rows):
        first.setdefault(r["sec"], n)
    rows.sort(key=lambda r: (first[r["sec"]], r["_o"]))  # 안정 정렬: 그 밖의 순서는 그대로
    for r in rows:
        r.pop("_o")
    return {"days": days, "off": off, "rows": rows, "m0": m0}


GRP_W = 86  # 2026-12-17 사용자 세 번째: 조금 더 작게 (96 → 86). 주장비 칸 너비 (CSS --grpw 와 같게)


def is_one_row(name: str) -> bool:
    """세부장비를 따로 쓰지 않고 주장비 한 줄로만 등록하는 묶음 (SMT)."""
    n = db.to_str(name)
    return "SMT" in n.upper() or "표면실장" in n


def _text_px(t: str, wide: float = 12.5, narrow: float = 7.0) -> float:
    """글자 폭 어림 (한글 12px 글꼴 기준)."""
    return sum(wide if ord(ch) > 0x2E80 else narrow for ch in t)


def _two_lines(t: str, px: float) -> float:
    """낱말 단위로 두 줄로 나눌 때 더 긴 줄의 폭 (글자 폭 어림 × px/12.5)."""
    w = t.split()
    if len(w) < 2:
        return _text_px(t) * px / 12.5
    return min(max(_text_px(" ".join(w[:k])), _text_px(" ".join(w[k:]))) for k in range(1, len(w))) * px / 12.5


def grp_width(rows: list[dict]) -> int:
    """주장비 칸 너비 = 가장 긴 주장비 이름이 두 줄 안에 들어가게 (최소 GRP_W, 최대 140px).
    2026-12-17 사용자: 좁은 칸에 이름이 3~4줄로 쌓여 줄 높이가 제각각이던 것 고침."""
    need = max((_two_lines(r["parent"], 11.5) for r in rows if r["parent"]), default=0)
    return int(min(140, max(GRP_W, need + 16)))


def _dev_width(rows: list[dict]) -> int:
    """장비 칸 너비 = 이 표에서 가장 긴 이름에 맞춤 (2026-11-24 사용자: 칸이 너무 넓은 곳은 줄이기).
    괄호(사양)는 아랫줄이라 따로 잼. 너무 긴 이름은 줄바꿈 (최대 230px)."""
    has_grp = any(r["parent"] for r in rows)
    gw = grp_width(rows)
    need = 0.0
    for r in rows:
        n = r["name"]
        i = n.find("(")
        main, spec = (n[:i].rstrip(), n[i:]) if i > 0 else (n, "")
        w = max(_text_px(main), _text_px(spec, 11, 6.2))
        if has_grp and not r["parent"]:  # 주장비 칸까지 합친 줄은 그만큼 덜 필요
            w -= gw
        need = max(need, w)
    return int(min(230, max(110, need + 24)))


def is_tall(rows: list[dict]) -> bool:
    """두 줄짜리 이름(괄호 사양 또는 주장비 칸)이 있는 표 → 모든 줄을 같은 높이(34px)로."""
    return any(r["parent"] or "(" in r["name"] for r in rows)


def _name_html(name: str) -> str:
    """괄호(사양)는 한 줄 아래에 작게 (2026-11-24 사용자). 예: 배터리 완제품 활성화 장비 / (5V, 50A, 192ch)"""
    i = name.find("(")
    if i <= 0:
        return html.escape(name)
    return f"{html.escape(name[:i].rstrip())}<span class='spec'>{html.escape(name[i:])}</span>"


def to_html(data: dict, today: dt.date, sel: dict | None) -> str:
    """표 HTML (칸에 data-eid·data-day, 실적에 data-log)."""
    e = html.escape
    days = data["days"]
    rows = data["rows"]
    if not rows:
        return "<div class='eg-empty'>이 구분에는 이번 달에 보일 장비가 없어요.</div>"
    # 2026-11-24 사용자: 같은 주장비 아래 세부장비는 왼쪽에 주장비 이름을 한 번만(셀 병합), 오른쪽에 장비 이름
    has_grp = any(r["parent"] for r in rows)
    h = ["<div class='eg-scroll'><table class='eg" + (" has-grp" if has_grp else "") + (" tall" if is_tall(rows) else "")
         + "'><colgroup><col class='c-sec'>" + ("<col class='c-grp'>" if has_grp else "") + "<col class='c-dev'>"]
    h += ["<col>" for _ in days]
    h.append("</colgroup><thead><tr class='wkr'><th class='sec' rowspan='2'>구분</th>"
             + ("<th class='dev wide' colspan='2' rowspan='2'>장비</th>" if has_grp
                else "<th class='dev' rowspan='2'>장비</th>"))
    # 주가 바뀌는 곳(그 주의 마지막 보이는 날) 오른쪽 선을 조금 진하게 (2026-11-24 사용자)
    wk_end = {d for d, nx in zip(days, days[1:]) if nx.isocalendar()[:2] != d.isocalendar()[:2]}
    # 날짜 위에 'n주차' 띠 (2026-11-24 사용자): 1일이 든 주 = 1주차
    weeks = []
    for d in days:
        k = d.isocalendar()[:2]
        if weeks and weeks[-1][0] == k:
            weeks[-1][1] += 1
        else:
            weeks.append([k, 1])
    for n, (_k, cnt) in enumerate(weeks, 1):
        last = n < len(weeks)
        h.append(f"<th class='wkl{' wk' if last else ''}' colspan='{cnt}'>{n}주차</th>")
    h.append("</tr><tr class='dtr'>")
    for d in days:
        cls = ("off " if d in data["off"] else "") + ("today " if d == today else "") + ("wk" if d in wk_end else "")
        h.append(f"<th class='{cls}'>{d.day}<small>{WEEK[d.weekday()]}</small></th>")
    h.append("</tr></thead><tbody>")  # 합계 열은 뺌 (2026-11-23 사용자: 앱에서는 필요 없음)
    sec_rows: dict[str, int] = {}
    for r in rows:
        sec_rows[r["sec"]] = sec_rows.get(r["sec"], 0) + len(r["lanes"])
    # 주장비 묶음: 같은 구분 안에서 이어지는 같은 주장비 줄들 → 시작 줄 번호: 묶음 줄 수
    grp_span: dict[int, int] = {}
    k = 0
    while k < len(rows):
        j = k
        if rows[k]["parent"]:
            while j + 1 < len(rows) and rows[j + 1]["parent"] == rows[k]["parent"] and rows[j + 1]["sec"] == rows[k]["sec"]:
                j += 1
            grp_span[k] = sum(len(rows[x]["lanes"]) for x in range(k, j + 1))
        k = j + 1
    seen: set[str] = set()
    sel_eid, sel_day, sel_log = (sel or {}).get("eid"), (sel or {}).get("day"), (sel or {}).get("log")
    ri = 0
    for idx, r in enumerate(rows):
        n = len(r["lanes"])
        for li, lane in enumerate(r["lanes"]):
            last = " last" if li == n - 1 else ""
            h.append(f"<tr class='{'first' if li == 0 else ''}{last}' data-ri='{ri}'>")
            ri += 1
            if li == 0 and r["sec"] not in seen:
                seen.add(r["sec"])
                sec_txt = e(r["sec"])
                # 긴 센터 이름은 낱말마다 줄바꿈 (2026-12-11 사용자: 칸 밖으로 넘치지 않게)
                # 2026-12-11 사용자: 센터 이름에만 (장비 이름 '고안전성 …'이 '고' 한 글자만 윗줄에 남던 것 고침)
                for part in ("안전성", "평가센터", "제조검증", "지원센터"):
                    k = sec_txt.find(part)
                    if k > 0 and sec_txt.endswith("센터"):
                        sec_txt = sec_txt[:k] + "<br>" + sec_txt[k:]
                h.append(f"<td class='sec' rowspan='{sec_rows[r['sec']]}'><span>{sec_txt}</span></td>")
            if li == 0:
                if idx in grp_span:
                    h.append(f"<td class='grp' rowspan='{grp_span[idx]}'>{e(r['parent'])}</td>")
                if has_grp and not r["parent"]:
                    h.append(f"<td class='dev wide' colspan='2' rowspan='{n}' title='{e(r['full'])}'>"
                             f"<div class='nm'>{_name_html(r['name'])}</div></td>")
                else:
                    h.append(f"<td class='dev' rowspan='{n}' title='{e(r['full'])}'><div class='nm'>{_name_html(r['name'])}</div></td>")
            at = {d: it for it in lane for d in it["vis"]}
            for ci, d in enumerate(days):
                cls = ("off" if d in data["off"] else "") + (" wk" if d in wk_end else "")
                it = at.get(d)
                if it is None:
                    s_cls = " sel" if sel_eid == r["id"] and sel_day == d and not sel_log else ""
                    h.append(f"<td class='{cls}{s_cls}' data-eid='{r['id']}' data-day='{d}' data-ci='{ci}'></td>")
                    continue
                c = it["color"]
                # 누른 그 칸만 표시 (기간 실적의 다른 날 칸은 그대로) — 2026-11-24 사용자
                picked = " picked" if sel_log == it["log"] and (sel_day is None or sel_day == d) else ""
                hv = it["days"][d]
                hl = f"{round(hv, 1):g}"
                tip = e(f"{it['full']} · {d:%m/%d} {hl}h" + (f" · {it['s']:%m/%d}~{it['e']:%m/%d}" if it["period"] else "")
                        + (f" · {it['ch']}" if it["ch"] else ""))
                # 기간 실적은 이어지는 칸끼리 붙여 보이게 (왼쪽·오른쪽 이음)
                prev_same = ci > 0 and at.get(days[ci - 1]) is it
                next_same = ci + 1 < len(days) and at.get(days[ci + 1]) is it
                join = (" jl" if prev_same else "") + (" jr" if next_same else "")
                h.append(f"<td class='{cls} has' data-eid='{r['id']}' data-day='{d}' data-ci='{ci}'>"
                         f"<div class='cell{join}{picked}' data-log='{it['log']}' data-day='{d}' title='{tip}' "
                         f"style='background:{_BG.get(c, _rgba(c, .18))};color:{c}'><b>{e(hl)}</b><span>{e(it['co'])}</span></div></td>")
            h.append("</tr>")
    h.append("</tbody></table></div>")
    # 색 안내: 내부 = 살구, 외부 업체 = 업체마다 다른 색 (2026-12-15)
    used = {it["color"] for r in rows for lane in r["lanes"] for it in lane}
    leg = legend_html(INNER in used, bool(used - {INNER}))
    if guest.on():  # 외부 화면: 충북TP 칸(파랑) · NBTS 칸(빨강)
        leg = (f"<span><i style='background:{BAR_TP[0]};box-shadow:inset 0 0 0 1px {BAR_TP[1]}55'></i>충북TP 입력</span>"
               f"<span><i style='background:{BAR_MINE[0]};box-shadow:inset 0 0 0 1px {BAR_MINE[1]}55'></i>NBTS 입력</span>")
    h.append(f"<div class='eg-foot'><div class='eg-leg'>{leg}</div><div class='eg-note'>칸 고르기(끌기·Shift+클릭) · Ctrl+C / Ctrl+V · Delete · Ctrl+Z</div></div>")
    return "".join(h)


def legend_html(inner: bool = True, outer: bool = True) -> str:
    """막대 색 안내 (두 화면 같은 모양): 내부 한 칸 + 외부 업체 여러 색 칸."""
    out = []
    if inner:
        out.append(f"<span><i style='background:{BAR_INNER[0]};box-shadow:inset 0 0 0 1px {BAR_INNER[1]}33'></i>내부</span>")
    if outer:
        mini = "".join(f"<i style='background:{bg};box-shadow:inset 0 0 0 1px {fg}33;margin-right:1px'></i>"
                       for bg, fg in COMPANY_PALETTE[:4])
        out.append(f"<span>{mini}&nbsp;외부 업체 (업체마다 다른 색)</span>")
    return "".join(out)


# 2026-12-22 사용자: "한 칸 한 칸이 좌우로 너무 긴 것 같음, 이름 칸 말고 날짜 칸만 줄여 주세요"
# → 날짜 칸 폭은 DAY_MAX px 까지 (표가 화면보다 좁으면 표 상자도 그만큼만). 이름 칸은 그대로. 외부 화면은 따로(1320px).
# 60px 은 너무 작다 함 → 원래(약 89px)보다 조금만 좁게 78px.
# 같은 날 사용자: 장비 가동 현황 표와 전체 폭이 같게 → 상한 = NAME_W + 날짜 수 × DAY_MAX (가동 현황 .tl2.cap 과 같은 식)
DAY_MAX = 78


def _span_days(month: dt.date, hide: bool) -> int:
    """가동 현황 1달 표의 날짜 칸 수와 같게 (공휴일도 칸으로 셈) → 두 표 전체 폭이 같음."""
    d, n = month.replace(day=1), 0
    while d.month == month.month:
        n += (not hide) or d.weekday() < 5
        d += dt.timedelta(days=1)
    return n

CSS = """
:host{display:block}
.eg-scroll{max-width:var(--maxw,none);box-sizing:border-box;margin:0 auto;overflow-x:auto;border:1px solid #DCD8CE;border-radius:14px;background:#FFFFFF}
table.eg{border-collapse:separate;border-spacing:0;table-layout:fixed;width:100%;min-width:var(--minw,900px);
  font-family:inherit;color:#191918}
.eg col.c-sec{width:82px}.eg col.c-dev{width:var(--devw,190px)}.eg col.c-tot{width:58px}
.eg th.wk,.eg td.wk{border-right:2px solid #D2C9BA!important}.eg thead tr.wkr th.wkl{height:20px;font-size:12px;font-weight:600;color:#625E56;top:0}.eg thead tr.dtr th{top:20px;height:34px}
.eg th,.eg td{border-right:1px solid #E0DCD3;border-bottom:1px solid #E0DCD3;text-align:center;padding:0;height:34px;
  font-size:12px;position:relative;box-sizing:border-box}
.eg thead th{background:#F2EFE9;height:42px;font-weight:600;color:#3A3833;font-size:12px;position:sticky;top:0;z-index:3}
.eg thead th small{display:block;font-size:11px;color:#736F66;font-weight:400}
.eg thead th.off,.eg thead th.off small{color:#C84B31}
.eg thead th.today{background:#D97757;color:#fff}.eg thead th.today small{color:#FDF2EE}
.eg td.off{background:#F7F5F0}
.eg td.sec{background:#FAF9F5;color:#55514A;font-weight:700;font-size:12px;padding:4px 6px;line-height:1.35;word-break:keep-all;text-wrap:balance}
.eg td.dev{text-align:center;padding:0 10px;font-size:12px;background:#FFFFFF}
.eg td.dev .nm{white-space:normal;word-break:keep-all;overflow-wrap:anywhere;line-height:1.25;margin:4px 0}  /* 장비 이름은 다 보이게, 길면 줄바꿈 (2026-11-24 사용자) */
.eg col.c-grp{width:var(--grpw,86px)}
.eg td.dev .nm .spec{display:block;font-size:11.5px;color:#625E56;margin-top:1px}
.eg td.grp{background:#FAF8F4;color:#55514A;font-size:11.5px;font-weight:600;line-height:1.3;padding:4px 6px;word-break:keep-all;position:sticky;left:82px;z-index:2}
.eg.has-grp td.dev:not(.wide),.eg.has-grp th.dev:not(.wide){left:calc(82px + var(--grpw,86px))}
.eg td.dev small{display:block;color:#736F66;font-size:10.5px;line-height:1.1;overflow:hidden;text-overflow:ellipsis}
.eg th.sec,.eg td.sec{position:sticky;left:0;z-index:2}
.eg th.dev,.eg td.dev{position:sticky;left:82px;z-index:2}
.eg thead th.sec,.eg thead th.dev{z-index:4}
.eg td.tot{font-weight:700;background:#F2EFE9;font-size:12px}
.eg td.tot.z{color:#736F66;font-weight:400}
.eg tbody td[data-eid]{cursor:pointer}
.eg tbody td[data-eid]:hover{background:rgba(217,119,87,.14)}
.eg tbody td.drag{background:rgba(217,119,87,.28)!important}
.eg tbody td.sel{box-shadow:inset 0 0 0 2px #D97757}
.cell{position:absolute;inset:2px;border-radius:5px;display:flex;flex-direction:column;align-items:center;justify-content:center;
  line-height:1.15;cursor:pointer;color:#191918;overflow:hidden}
.cell b{font-size:12px}.cell span{font-size:9.5px;letter-spacing:-.2px;opacity:.92;white-space:nowrap}
.bar{position:absolute;top:3px;bottom:3px;left:2px;right:2px;border-radius:6px;border-left:3px solid;display:flex;align-items:center;
  gap:6px;padding:0 8px;font-size:12px;white-space:nowrap;overflow:hidden;cursor:pointer;color:#191918}
.bar.cl{border-top-left-radius:0;border-bottom-left-radius:0}.bar.cr{border-top-right-radius:0;border-bottom-right-radius:0}
.bar .d{opacity:.7;font-size:11px}
.cell:hover,.bar:hover{filter:brightness(.96)}
.cell.picked,.bar.picked{outline:2px solid #D97757;outline-offset:-2px}
.cell.jl{left:0;border-top-left-radius:0;border-bottom-left-radius:0}
.cell.jr{right:0;border-top-right-radius:0;border-bottom-right-radius:0}
.eg tbody td.rs{background:rgba(217,119,87,.22)!important}
.eg tbody td.rs .cell{box-shadow:inset 0 0 0 2px #C26344}
.eg tbody td.cp{outline:2px dashed #D97757;outline-offset:-3px}
.cell.pend{opacity:1}  /* 2026-12-11 사용자: 붙여넣기가 느려 보임 → 저장을 기다리는 칸도 바로 진하게 */
/* 2026-12-17 사용자: 붙여넣기가 됐는지 바로 알 수 있게 — 붙인 칸에만 짧게 표시 (배너·글 없음, 칸 크기 그대로)
   붙이는 순간 = 살짝 튀어나오며 주황 테두리 · 저장을 기다리는 동안 = 연한 주황 테두리
   저장됨 = 초록 테두리가 퍼지며 사라짐 + 오른쪽 위 작은 ✓ · 저장 안 됨(겹침·다른 사람이 먼저 고침 등) = 빨간 테두리로 살짝 흔들림 */
.cell.pend{box-shadow:inset 0 0 0 1.5px rgba(217,119,87,.55)}
.cell.eg-pop{animation:egPop .42s cubic-bezier(.3,1.5,.6,1)}
@keyframes egPop{0%{transform:scale(.78);box-shadow:0 0 0 4px rgba(217,119,87,.5)}100%{transform:scale(1);box-shadow:inset 0 0 0 1.5px rgba(217,119,87,.55)}}
.cell.eg-ok{animation:egOk 1.6s ease-out}
@keyframes egOk{0%{box-shadow:0 0 0 0 rgba(74,107,93,.75),inset 0 0 0 2px #4A6B5D}30%{box-shadow:0 0 0 5px rgba(74,107,93,0),inset 0 0 0 2px #4A6B5D}60%{box-shadow:0 0 0 0 rgba(74,107,93,0),inset 0 0 0 2px #4A6B5D}100%{box-shadow:0 0 0 0 rgba(74,107,93,0),inset 0 0 0 2px rgba(74,107,93,0)}}
.cell.eg-ok::after{content:"✓";position:absolute;top:0;right:2px;font-size:9px;font-weight:800;color:#4A6B5D;animation:egTick 1.6s ease-out forwards}
@keyframes egTick{0%,60%{opacity:1}100%{opacity:0}}
.eg tbody td.eg-no{animation:egNo 1.3s ease-out}
@keyframes egNo{0%,45%{box-shadow:inset 0 0 0 2px #C84B31;background:rgba(200,75,49,.12)}100%{box-shadow:inset 0 0 0 2px rgba(200,75,49,0)}}
.eg tbody td.eg-no>*{animation:egShake .36s ease-in-out}
@keyframes egShake{0%,100%{translate:0}25%{translate:-3px}75%{translate:3px}}
.eg tbody td.eg-del{animation:egDel .6s ease-out}
@keyframes egDel{0%{background:rgba(217,119,87,.32)}100%{background:transparent}}
.cell.eg-copy{animation:egCopy .7s ease-out}
@keyframes egCopy{0%{transform:scale(.88);box-shadow:0 0 0 0 rgba(217,119,87,.7),inset 0 0 0 2px #D97757}40%{transform:scale(1.03);box-shadow:0 0 0 6px rgba(217,119,87,0),inset 0 0 0 2px #D97757}100%{transform:scale(1);box-shadow:0 0 0 0 rgba(217,119,87,0),inset 0 0 0 2px rgba(217,119,87,0)}}
@media (prefers-reduced-motion:reduce){.cell.eg-copy,.cell.eg-pop,.eg tbody td.eg-no>*{animation:none}}
.eg-tip{font-size:12px;color:#736F66;margin-top:6px}
.eg-foot{display:flex;justify-content:space-between;gap:12px;margin-top:10px;flex-wrap:wrap}
.eg-leg{display:flex;gap:12px;flex-wrap:wrap;font-size:12px;color:#55514A}
.eg-leg i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:4px;vertical-align:-1px}
.eg-note{font-size:12px;color:#736F66}
/* 2026-12-15 사용자: 장비 가동 현황 표와 같은 크기로 조금 작게 (줄 43 → 40px, 글씨 14 → 13) */
/* 2026-12-17 사용자 세 번째: 같은 비율로 약 10% 더 (줄 36 → 32px). 같은 날 저녁 사용자: '글자가 잘 안 보임' → 글씨는 12-15 크기로 되돌림
   (장비 12.5·구분 11.5·날짜 12·시간 12.5·업체 10px). 두 줄 이름(사양·주장비)이 있는 표는 모든 줄 34px 로 같게 (.tall) */
@media (min-width:641px){.eg-root.big{zoom:.92}.eg-root.big .eg th,.eg-root.big .eg td{height:32px}.eg-root.big .eg.tall tbody td{height:34px}.eg-root.big .eg thead tr.dtr th{height:29px;top:16px}.eg-root.big .eg thead tr.wkr th.wkl{height:16px}.eg-root.big .eg td.dev{font-size:12.5px}.eg-root.big .eg td.dev .nm .spec{font-size:11px}.eg-root.big .eg td.sec,.eg-root.big .eg td.grp{font-size:11.5px}.eg-root.big .eg thead th{font-size:12px}.eg-root.big .cell b{font-size:12.5px}.eg-root.big .cell span{font-size:10px}.eg-root.big .bar{font-size:11px}.eg-root.big .cell{inset:2px}}
/* 2026-12-22 사용자: "비율을 조금만 줄여주세요, 칸 높이가 달라지면 안 됨" → 기본(확대) 표 전체를 0.92배로 같이 줄임 (모든 칸이 같은 비율) */
.eg td.dev .nm{line-height:1.2;margin:2px 0}.eg td.grp{line-height:1.2;padding:2px 6px}
.eg-root.cmp .eg th,.eg-root.cmp .eg td{height:26px}.eg-root.cmp .eg.tall tbody td{height:28px}.eg-root.cmp .eg thead tr.dtr th{height:28px}.eg-root.cmp .eg td.dev .nm{margin:0;line-height:1.15}.eg-root.cmp .cell{inset:1px}.eg-root.cmp .cell b{font-size:11px}.eg-root.cmp .cell span{font-size:8.5px}.eg-root.cmp .eg td.dev small{font-size:9.5px}
.eg-empty{padding:40px;text-align:center;color:#55514A;border:1px dashed #DCD8CE;border-radius:14px}
@media (max-width:640px){
  .eg col.c-sec{width:26px}.eg td.sec{writing-mode:vertical-rl;padding:4px 0;font-size:10px;letter-spacing:.5px}
  .eg th.sec{font-size:0}
  .eg th.dev,.eg td.dev{left:26px}.eg col.c-dev{width:140px}.eg td.grp{left:26px;font-size:10px;padding:3px 4px}.eg col.c-grp{width:64px}.eg.has-grp td.dev:not(.wide),.eg.has-grp th.dev:not(.wide){left:90px}.eg td.dev{padding:0 6px;font-size:11px}
  .eg col.c-tot{width:44px}
  table.eg{min-width:calc(26px + 140px + var(--ndays) * 42px)}.eg.has-grp{min-width:calc(90px + 140px + var(--ndays) * 42px)}
}
"""
# 2026-12-22 사용자: 외부 화면이 심심함 → 칸 안이 아니라 머리줄·왼쪽 구분/장비 칸에 색 (팀 화면은 그대로, .cmp 일 때만)
# 2026-12-22 사용자: 왼쪽 구분·장비 칸은 모두 한 색으로
CSS += (".eg-root.cmp .eg td.sec,.eg-root.cmp .eg td.grp,.eg-root.cmp .eg td.dev{background:#E8F0EB;color:#191918}"
        + ".eg-root.cmp .eg td.sec,.eg-root.cmp .eg td.grp{font-weight:700}"
        + ".eg-root.cmp .eg thead th:not(.today){background:#FBE6DA;color:#8E3F1F}"
        + ".eg-root.cmp .eg thead tr.wkr th.wkl{background:#F6D3C0;color:#7A3418}"
        + ".eg-root.cmp .eg thead th:not(.today) small{color:#A0583A}"
        + ".eg-root.cmp .eg-scroll{border-color:#EBC3AE}"
        # 2026-12-22 사용자: 칸 높이는 다 동일하게 — 규격(괄호)도 같은 줄에, 줄바꿈 없이
        + ".eg-root.cmp .eg tbody td,.eg-root.cmp .eg.tall tbody td{height:26px;max-height:26px;padding-top:0;padding-bottom:0}"
        + ".eg-root.cmp .eg td.dev{white-space:nowrap}.eg-root.cmp .eg td.dev .nm .spec{display:inline;margin:0 0 0 4px}"
        # 왼쪽 묶음 이름이 길어 줄이 늘어나지 않게 구분 칸을 넓힘 (휴대폰은 세로 글씨라 그대로)
        + "@media (min-width:641px){.eg-root.cmp .eg col.c-sec{width:124px}.eg-root.cmp .eg td.sec{font-size:11px;line-height:1.25;padding:0 4px}"
        + ".eg-root.cmp .eg td.grp,.eg-root.cmp .eg th.dev,.eg-root.cmp .eg td.dev{left:124px}"
        + ".eg-root.cmp .eg.has-grp td.dev:not(.wide),.eg-root.cmp .eg.has-grp th.dev:not(.wide){left:calc(124px + var(--grpw,86px))}}")

# 글자 잘 보이게 (2026-11-24 사용자 C안): 넓은 화면은 조금 크고 굵게, 휴대폰은 크기 그대로 굵기만
READ_CSS = ("@media (min-width:641px){.eg td.dev{font-size:13px}.eg td.grp,.eg td.sec{font-size:12px}"
            ".eg thead th{font-size:13px}.eg thead th small{font-size:11px}.eg thead tr.wkr th.wkl{font-size:12px}"
            ".eg td.dev .nm .spec,.eg td.dev small{font-size:11px}}"
            ".eg td.dev{font-weight:600}.eg td.grp,.eg td.sec{font-weight:700}.eg thead th{font-weight:700}"
            ".eg thead th small{font-weight:600}.eg td.dev .nm .spec,.eg td.dev small{font-weight:500}.cell span{font-weight:500}"
            ".eg thead tr.wkr th.wkl{font-weight:700}.eg thead th{background:#ECE8DF;color:#2A2825}.eg td.grp{background:#F5F2EC}"
            ".eg thead th.today{background:#D97757;color:#fff}.eg thead th.off,.eg thead th.off small{color:#C84B31}")

JS = r"""
export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  const W = window;
  let box = parentElement.querySelector('.eg-root');
  if (!box) { box = document.createElement('div'); box.className = 'eg-root'; parentElement.appendChild(box); }
  // 2026-12-17 사용자: 붙여넣기·지우기가 저장됐는지 칸에 짧게 표시 (저장된 칸 = 초록 ✓, 안 된 칸 = 빨간 흔들림)
  const flash = (el, c) => { el.classList.remove(c); void el.offsetWidth; el.classList.add(c); setTimeout(() => el.classList.remove(c), 1700); };
  const txt = (c, q) => { const x = c.querySelector(q); return x ? x.textContent : ''; };
  function cue(P) {
    P.cells.forEach(x => {
      if (!x.eid) return;
      const tds = [...box.querySelectorAll(`td[data-eid="${x.eid}"][data-day="${x.day}"]`)];
      const hit = tds.map(td => [...td.querySelectorAll('.cell')].find(c => txt(c, 'b') === x.b && txt(c, 'span') === x.co)).find(c => c);
      if (x.kind === 'paste') {
        if (hit) flash(hit, 'eg-ok');
        else { const tr = box.querySelector(`tbody tr[data-ri="${x.ri}"]`), el = tr && tr.querySelector(`td[data-ci="${x.ci}"]`);
               const td = el && el.dataset.eid === String(x.eid) ? el : tds[0]; if (td) flash(td, 'eg-no'); }
      } else if (hit) flash(hit.parentElement, 'eg-no');  // 지웠는데 그대로 남음 = 지우기가 안 됨
    });
  }
  // 2026-12-01 부드럽게: 같은 표면 다시 그리지 않고, 다시 그려도 옆으로 넘긴 위치는 그대로
  const fresh = box.__html !== data.html;
  if (fresh) { box.innerHTML = data.html; box.__html = data.html; }
  box.classList.toggle('big', !!data.big);  // 확대 모드 (2026-12-07)
  box.classList.toggle('cmp', !!data.cmp);  // 외부 화면: 줄 낮게 (2026-12-22)
  box.style.setProperty('--maxw', data.maxw ? data.maxw + 'px' : 'none');  // 날짜 칸 폭 상한 (2026-12-22)
  const t = box.querySelector('table.eg');
  if (t) { t.style.setProperty('--ndays', data.ndays); t.style.setProperty('--minw', data.minw + 'px'); t.style.setProperty('--devw', data.devw + 'px'); t.style.setProperty('--grpw', (data.grpw || 86) + 'px'); }
  // 붙여넣기·지우기를 바로 그려 둔 칸: 서버가 그 일을 마칠 때까지는 (그 사이 다른 클릭으로 표가 새로 와도) 다시 덮어 그림
  const P = W.__egPend;
  if (P && (data.done || 0) >= P.n) { W.__egPend = null; if (P.sig === data.sig) cue(P); }
  else if (P && P.sig === data.sig) {
    P.cells.forEach(x => {
      const tr = box.querySelector(`tbody tr[data-ri="${x.ri}"]`), el = tr && tr.querySelector(`td[data-ci="${x.ci}"]`);
      if (!el) return;
      el.innerHTML = x.html; el.classList.toggle('has', !!x.html);
    });
    box.__html = null;
  }
  const sc = box.querySelector('.eg-scroll');
  if (fresh && sc) {  // 표 폭(--minw)이 정해진 뒤에 넘긴 위치를 되돌림
    if (W.__egSL) sc.scrollLeft = W.__egSL;
    if (W.__egST && W.__egSTk === data.sig) sc.scrollTop = W.__egST;  // 틀 고정 뒤 위아래 위치도
    sc.addEventListener('scroll', () => { W.__egSL = sc.scrollLeft; W.__egST = sc.scrollTop; W.__egSTk = data.sig; }, {passive: true});
  }
  // 엑셀처럼: 칸 고르기(끌기·Shift+클릭) → Ctrl+C → 다른 칸 누르고 Ctrl+V
  const trs = () => [...box.querySelectorAll('tbody tr[data-ri]')];
  const cellAt = (r, c) => { const tr = trs()[r]; return tr ? tr.querySelector(`td[data-ci="${c}"]`) : null; };
  const pos = (td) => ({r: +td.parentElement.dataset.ri, c: +td.dataset.ci});
  if (W.__egSig !== data.sig) { W.__egSel = null; W.__egSig = data.sig; }
  const paintSel = () => {
    box.querySelectorAll('td.rs').forEach(x => x.classList.remove('rs'));
    const s = W.__egSel; if (!s) return;
    const [r0, r1] = [Math.min(s.a.r, s.b.r), Math.max(s.a.r, s.b.r)], [c0, c1] = [Math.min(s.a.c, s.b.c), Math.max(s.a.c, s.b.c)];
    if (r0 === r1 && c0 === c1) return;  // 한 칸은 노란 테두리(선택)로 이미 보임
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) { const td = cellAt(r, c); if (td) td.classList.add('rs'); }
  };
  const paintClip = () => {
    box.querySelectorAll('td.cp').forEach(x => x.classList.remove('cp'));
    const k = W.__egClip; if (!k || k.sig !== data.sig) return;
    k.items.forEach(it => { const td = box.querySelector(`td[data-day="${it.day}"] .cell[data-log="${it.log}"]`); if (td) td.parentElement.classList.add('cp'); });
  };
  paintSel(); paintClip();
  let down = null, moved = false;
  box.onmousedown = (ev) => {
    W.__egActive = true;
    const td = ev.target.closest('td[data-ci]');
    if (!td || ev.button !== 0) return;
    ev.preventDefault();
    if (ev.shiftKey && W.__egSel) { W.__egSel = {a: W.__egSel.a, b: pos(td)}; paintSel(); return; }
    down = td; moved = false; W.__egSel = {a: pos(td), b: pos(td)}; paintSel();
  };
  box.onmouseover = (ev) => {
    if (!down) return;
    const td = ev.target.closest('td[data-ci]');
    if (td && td !== down) { moved = true; W.__egSel = {a: pos(down), b: pos(td)}; paintSel(); }
  };
  box.onmouseup = (ev) => {
    if (!down) return;
    const a = down; down = null;
    const td = ev.target.closest ? ev.target.closest('td[data-ci]') : null;
    if (!moved) {
      // 누른 칸을 바로 표시 (서버 답을 기다리지 않음)
      box.querySelectorAll('td.sel').forEach(x => x.classList.remove('sel'));
      box.querySelectorAll('.picked').forEach(x => x.classList.remove('picked'));
      const it = a.querySelector('[data-log]');
      if (it) it.classList.add('picked'); else a.classList.add('sel');
      if (it) setTriggerValue('pick', {t: 'log', log: +it.dataset.log, day: it.dataset.day, n: Date.now()});
      else setTriggerValue('pick', {t: 'new', eid: +a.dataset.eid, day: a.dataset.day, n: Date.now()});
      return;
    }
    // 한 줄에서 빈칸만 끌었으면 기간(장기) 입력으로 열기
    if (td && td.parentElement === a.parentElement) {
      const s = W.__egSel, c0 = Math.min(s.a.c, s.b.c), c1 = Math.max(s.a.c, s.b.c);
      let empty = true;
      for (let c = c0; c <= c1; c++) { const x = cellAt(s.a.r, c); if (x && x.querySelector('[data-log]')) empty = false; }
      if (empty) {
        const d = [a.dataset.day, td.dataset.day].sort();
        setTriggerValue('pick', {t: 'range', eid: +a.dataset.eid, d0: d[0], d1: d[1], n: Date.now()});
      }
    }
  };
  if (!W.__egKeys) {
    W.__egKeys = true;
    // 표는 shadow DOM 안에 있어서 문서에서는 composedPath 로 확인
    document.addEventListener('mousedown', (ev) => {
      if (!ev.composedPath().some(n => n && n.classList && n.classList.contains('eg-root'))) W.__egActive = false;
    }, true);
    document.addEventListener('mouseup', () => { if (W.__egUp) W.__egUp(); });
    document.addEventListener('keydown', (ev) => {
      if (!W.__egActive || !W.__egKey) return;
      const tg = ev.target, tag = (tg && tg.tagName || '').toLowerCase();
      if (tag === 'input' || tag === 'textarea' || tag === 'select' || (tg && tg.isContentEditable)) return;
      W.__egKey(ev);
    });
  }
  W.__egUp = () => { down = null; };
  W.__egKey = (ev) => {
    const ctl = ev.ctrlKey || ev.metaKey, k = ev.key.toLowerCase();
    const s = W.__egSel;
    if (k === 'escape') { W.__egClip = null; paintClip(); return; }
    if (ctl && k === 'z') { ev.preventDefault(); setTriggerValue('pick', {t: 'undo', n: Date.now()}); return; }
    if (!s) return;
    const [r0, r1] = [Math.min(s.a.r, s.b.r), Math.max(s.a.r, s.b.r)], [c0, c1] = [Math.min(s.a.c, s.b.c), Math.max(s.a.c, s.b.c)];
    if (k === 'delete' || k === 'backspace') {
      const out = [];
      for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
        const td = cellAt(r, c), it = td && td.querySelector('[data-log]');
        if (it) out.push({log: +it.dataset.log, day: it.dataset.day});
      }
      if (!out.length) return;
      ev.preventDefault();
      // 지운 칸도 바로 비워 보이게 (저장 뒤 표를 새로 그림)
      const pend = [], n = Date.now();
      for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
        const td = cellAt(r, c);
        const it = td && td.querySelector('[data-log]');
        if (it) {
          pend.push({ri: r, ci: c, html: '', kind: 'del', eid: td.dataset.eid, day: td.dataset.day, b: txt(it, 'b'), co: txt(it, 'span')});
          td.innerHTML = ''; td.classList.remove('has'); flash(td, 'eg-del');
        }
      }
      W.__egPend = {sig: data.sig, n, cells: pend}; box.__html = null;
      setTriggerValue('pick', {t: 'del', items: out, n});
      return;
    }
    if (!ctl) return;
    if (k === 'c') {
      const items = [];
      for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) {
        const td = cellAt(r, c), it = td && td.querySelector('[data-log]');
        if (it) items.push({dr: r - r0, dc: c - c0, log: +it.dataset.log, day: it.dataset.day, html: it.outerHTML});
      }
      if (!items.length) return;
      ev.preventDefault();
      W.__egClip = {sig: data.sig, items}; paintClip();
      // 2026-12-17 사용자: 복사했을 때도 됐다는 느낌 → 복사한 칸이 짧게 반짝임 (점선 테두리는 그대로 남음)
      box.querySelectorAll('td.cp .cell').forEach(c => flash(c, 'eg-copy'));
    } else if (k === 'v') {
      const clip = W.__egClip; if (!clip) return;
      ev.preventDefault();
      const out = [], pend = [];
      // 2026-12-11 사용자: 엑셀처럼 한 칸(또는 몇 칸)을 복사해 더 넓게 고른 칸에 붙이면 고른 칸을 모두 채움 (복사한 모양을 되풀이)
      const ch = Math.max(...clip.items.map(it => it.dr)) + 1, cw = Math.max(...clip.items.map(it => it.dc)) + 1;
      const sh = r1 - r0 + 1, sw = c1 - c0 + 1;
      const tile = (sh > ch || sw > cw) && sh % ch === 0 && sw % cw === 0;
      const placed = [];
      for (let y = 0; y < (tile ? sh / ch : 1); y++) for (let x = 0; x < (tile ? sw / cw : 1); x++)
        clip.items.forEach(it => placed.push({...it, dr: it.dr + y * ch, dc: it.dc + x * cw}));
      placed.forEach(it => {
        const td = cellAt(r0 + it.dr, c0 + it.dc);
        if (!td) return;
        const cur = td.querySelector('[data-log]');
        if (cur && +cur.dataset.log === it.log && cur.dataset.day === it.day) return;  // 제자리에 붙여넣기
        // 2026-12-09 사용자: 실적이 있는 칸에도 붙여넣기 → 그 칸(그날)의 실적을 바꿈
        out.push({log: it.log, src: it.day, eid: +td.dataset.eid, day: td.dataset.day,
                  over: cur ? +cur.dataset.log : null});
        // 2026-12-09 사용자: 붙여넣기가 느림 → 서버 저장을 기다리지 않고 바로 칸에 그려 둠 (저장 뒤 표를 새로 그림)
        td.innerHTML = it.html; td.classList.add('has');
        const nc = td.querySelector('.cell');
        if (nc) { nc.classList.remove('picked', 'jl', 'jr', 'eg-ok', 'eg-pop'); nc.classList.add('pend'); nc.removeAttribute('data-log'); }
        pend.push({ri: r0 + it.dr, ci: c0 + it.dc, html: td.innerHTML, kind: 'paste', eid: td.dataset.eid, day: td.dataset.day,
                   b: nc ? txt(nc, 'b') : '', co: nc ? txt(nc, 'span') : ''});
        if (nc) nc.classList.add('eg-pop');  // 그려 둔 html 에는 넣지 않음 (다시 덮어 그릴 때 또 튀지 않게)
      });
      if (out.length) {
        const n = Date.now();
        W.__egPend = {sig: data.sig, n, cells: pend}; box.__html = null;
        setTriggerValue('pick', {t: 'paste', items: out, n});
      }
    }
  };
}
"""

_COMP = None


def _component():
    global _COMP
    if _COMP is None:
        _COMP = st.components.v2.component("equip_entry_grid", css=CSS + READ_CSS, js=JS)
    return _COMP


def _paste(items: list[dict]) -> None:
    """복사한 칸(실적)을 고른 칸에 하루짜리 실적으로 붙여 넣음. 기간 실적은 그날 몫 시간으로.

    고른 칸에 이미 실적이 있으면 그 칸(그날)만 바꿈 (2026-12-09 사용자). 기간 실적이면 그날만 빠지고 나머지는 남음.
    다른 줄에 같은 장비·같은 날·같은 업체 실적이 있으면 건너뜀 (두 번 붙여 넣어도 겹치지 않게). Ctrl+Z 로 한 번에 되돌림."""
    logs = db.load_logs()
    if logs.empty or not items:
        return
    full = logs.copy()
    full["end_date"] = full["end_date"].fillna(full["start_date"])
    cfg = db.get_settings()
    mode = cfg.get("alloc_mode", "spread")
    recs, cut, skipped = [], [], 0
    for it in items:
        try:
            lid, eid = int(it["log"]), int(it["eid"])
            src_day, day = dt.date.fromisoformat(it["src"]), dt.date.fromisoformat(it["day"])
            over = int(it["over"]) if it.get("over") not in (None, "") else None
        except (KeyError, TypeError, ValueError):
            continue
        if over == lid and src_day == day:
            continue
        hit = full[full["id"] == lid]
        if hit.empty:
            continue
        src = hit.iloc[0].to_dict()
        hours = db.to_num(src.get("hours"), 0) or 0
        if per.is_period(src):
            rows = per.series_rows(full, lid)
            dd = expand_daily_raw(rows, mode)
            dd = dd[dd["day"] == pd.Timestamp(src_day)]
            hours = float(dd["hours"].sum()) if not dd.empty else 0
        if hours <= 0:
            continue
        comp = db.to_str(src.get("company"))
        ts = pd.Timestamp(day)
        same = full[(full["equip_id"] == eid) & (full["start_date"] <= ts) & (full["end_date"] >= ts)
                    & (full["company"].map(db.to_str) == comp)]
        if over is not None:  # 덮어쓸 실적(묶음 포함)은 겹침으로 치지 않음
            same = same[~same["id"].isin(per.series_rows(full, over)["id"])]
        if not same.empty or any(r["equip_id"] == eid and r["start_date"] == day and r["company"] == comp for r in recs):
            skipped += 1
            continue
        rec = {k: src.get(k) for k in db.LOG_FIELDS if k in src}
        rec.update(equip_id=eid, start_date=day, end_date=day, hours=round(hours, 1), fee=0, series="", fee_log="",
                   company=comp)
        if eid != int(src["equip_id"]):  # 다른 장비면 챔버·채널 선택은 가져오지 않음
            rec.update(chambers="", ch_part="")
        recs.append(rec)
        if over is not None:
            cut.append({"log": over, "day": day.isoformat()})
    if recs:
        upd, adds, dels = _cut_plan(full, cut, mode)
        if upd and dels:  # 일부만 바뀌는 일이 없게 먼저 확인 (한 가지만 쓰면 그 저장이 스스로 확인 → 시트 읽기 한 번 아낌)
            db.precheck("usage", upd, dels)
        with db.undo_group(f"붙여넣기 {len(recs)}건"):
            if upd:
                db.update_logs(upd)
            if dels:
                db.delete_logs(dels)
            db.insert_logs(adds + recs)
        _reset_panel()
        st.toast(f"{len(recs)}칸 붙여 넣었어요" + (f" (이미 있는 {skipped}칸은 건너뜀)" if skipped else ""))
    elif skipped:
        st.toast("이미 같은 실적이 있어서 붙여 넣지 않았어요")


def _reset_panel() -> None:
    """실적이 바뀌었으니 오른쪽 입력 카드를 닫고 다시 그림 (지워진 실적을 들고 있지 않게)."""
    for k in ("cal_pick", "cal_picks", "cal_preset"):
        st.session_state.pop(k, None)
    st.session_state.cal_ver = st.session_state.get("cal_ver", 0) + 1
    st.session_state.entry_ver = st.session_state.get("entry_ver", 0) + 1


def _undo(_items=None) -> None:
    """Ctrl+Z: 마지막 저장·삭제·붙여넣기를 되돌림 (최근 30번까지, 달력과 같은 기록)."""
    label = db.undo_last()
    if label:
        _reset_panel()
        st.toast(f"되돌렸어요: {label}")


def _cut_plan(full: pd.DataFrame, items: list[dict], mode: str) -> tuple[dict, list, list]:
    """칸들(실적 id + 날짜)을 실적에서 빼는 계획 → (고칠 행, 더할 행, 지울 id).
    기간 실적은 고른 날만 빼고 나머지는 남김 (가운데를 빼면 둘로 나뉨)."""
    rm: dict[int, set] = {}
    for it in items:
        try:
            lid, day = int(it["log"]), dt.date.fromisoformat(str(it["day"]))
        except (KeyError, TypeError, ValueError):
            continue
        rows = per.series_rows(full, lid)
        ts = pd.Timestamp(day)
        hit = rows[(rows["start_date"] <= ts) & (rows["end_date"] >= ts)]
        if hit.empty:
            continue
        rm.setdefault(int(hit.iloc[0]["id"]), set()).add(day)
    dels, upd, adds = [], {}, []
    for rid, days in rm.items():
        row = full[full["id"] == rid]
        r = row.iloc[0].to_dict()
        dd = expand_daily_raw(row, mode)
        dd = dd[dd["hours"] > 0] if (dd["hours"] > 0).any() else dd
        all_days = [d.date() for d in dd["day"]]
        hours = dict(zip(all_days, dd["hours"].astype(float)))
        fees = dict(zip(all_days, dd["fee"].astype(float)))
        keep = [d for d in all_days if d not in days]
        if not keep:
            dels.append(rid)
            continue
        runs, cur = [], [keep[0]]
        for d in keep[1:]:  # 지운 날이 사이에 있으면 끊김
            between = [x for x in all_days if cur[-1] < x < d]
            if any(x in days for x in between):
                runs.append(cur)
                cur = [d]
            else:
                cur.append(d)
        runs.append(cur)
        pieces = [{"start_date": rr[0], "end_date": rr[-1], "hours": round(sum(hours[x] for x in rr), 1),
                   "fee": round(sum(fees[x] for x in rr))} for rr in runs]
        base = {k: r.get(k) for k in db.LOG_FIELDS if k in r}
        upd[rid] = base | pieces[0]
        adds += [base | p for p in pieces[1:]]
    return upd, adds, dels


def _delete(items: list[dict]) -> None:
    """고른 칸의 실적을 지움 (엑셀의 Delete). 기간 실적은 고른 날만 빼고 나머지는 남김 (가운데를 빼면 둘로 나뉨)."""
    logs = db.load_logs()
    if logs.empty or not items:
        return
    full = logs.copy()
    full["end_date"] = full["end_date"].fillna(full["start_date"])
    upd, adds, dels = _cut_plan(full, items, db.get_settings().get("alloc_mode", "spread"))
    if not (upd or adds or dels):
        return
    if upd and dels:  # 일부만 지워지는 일이 없게 먼저 확인 (한 가지만 쓰면 그 저장이 스스로 확인 → 시트 읽기 한 번 아낌)
        db.precheck("usage", upd, dels)
    with db.undo_group(f"칸 지우기 {len(items)}칸"):
        if upd:
            db.update_logs(upd)
        if adds:
            db.insert_logs(adds)
        if dels:
            db.delete_logs(dels)
    _reset_panel()
    st.toast(f"{len(items)}칸 지웠어요 · Ctrl+Z로 되돌리기")


def _on_pick() -> None:
    """표에서 누른 것 → 오른쪽 입력 카드 (views.calendar_entry 의 cal_* 상태를 그대로 씀)."""
    st_obj = st.session_state.get("eg_grid")
    ev = getattr(st_obj, "pick", None) if st_obj is not None else None
    if ev is None and isinstance(st_obj, dict):
        ev = st_obj.get("pick")
    if not ev:
        return
    if ev.get("t") in ("paste", "del", "undo"):
        # 2026-12-09 빠르게: 표 부분만 다시 그림. 메뉴의 '되돌리기' 버튼이 생기거나 없어질 때만 화면 전체를 다시 그림
        had = db.last_undo() is not None
        st.session_state["eg_done"] = ev.get("n") or 0  # 표가 '바로 그려 둔 칸'을 내려놓는 표시 (실패해도)
        items = ev.get("items") or []
        if ev["t"] in ("paste", "del") and guest.on():  # 외부 로그인: 자기가 넣은 실적만 복사·덮어쓰기·지우기
            items = [it for it in items if guest.can_touch([it.get("log"), it.get("over")])]
            if len(items) < len(ev.get("items") or []):
                st.toast("팀이 넣은 실적은 고칠 수 없어요")
                st.session_state["_eg_full"] = True
        try:
            {"paste": _paste, "del": _delete, "undo": _undo}[ev["t"]](items)
        except db.Conflict:
            # 2026-12-17: 다른 사람이 먼저 고친 칸 → 저장 안 함. 표는 원래대로 (안 된 칸은 빨갛게 흔들림),
            # 화면 전체를 다시 그려 맨 위 '새로 불러오기' 알림이 보이게
            st.session_state["_eg_full"] = True
            return
        if (db.last_undo() is not None) != had:
            st.session_state["_eg_full"] = True
        return
    from views import calendar_entry as ce
    ce._clear_sel()
    st.session_state.pop("cal_delask", None)  # 다른 칸을 누르면 '삭제할까요?'는 접음
    st.session_state.cal_open = True
    # 입력 카드의 장비 구분·사용목적 기본값도 그 구분으로
    lane = {"시험(환경)": "시험", "시험(충방전)": ce.CHARGER_GROUP, "제조(오창)": "제조",
            "분석": "분석"}.get(st.session_state.get("eg_last", ""))
    if st.session_state.get("eg_last") == MB and ev.get("eid") is not None:  # 문백: 누른 장비의 구분으로
        from core import status
        eq = db.load_equipment()
        g = status.device_group(eq, db.load_channels())
        rt = dict(zip(eq["id"].astype(int), eq["root_id"])) if "root_id" in eq else {}
        r0 = int(rt.get(int(ev["eid"])) or int(ev["eid"]))
        lane = {"시험": "시험", status.CHARGER: ce.CHARGER_GROUP, "제조": "제조", "분석": "분석"}.get(
            g.get(int(ev["eid"])) if g.get(int(ev["eid"])) == status.CHARGER else g.get(r0, g.get(int(ev["eid"]))))
    if lane:
        st.session_state.cal_lane = lane
    else:
        st.session_state.pop("cal_lane", None)
    st.session_state["cal_pv"] = st.session_state.get("cal_pv", 0) + 1
    if ev.get("t") == "log" and not guest.can_touch([ev.get("log")]):  # 외부: 팀 실적은 열지 않음
        st.toast("팀이 넣은 실적이라 열 수 없어요")
        return
    if ev.get("t") == "log":
        logs = db.load_logs()
        hit = logs[logs["id"] == int(ev["log"])]
        if hit.empty:
            return
        r = hit.iloc[0].to_dict()
        d = dt.date.fromisoformat(ev["day"])
        st.session_state.pop("cal_preset", None)
        st.session_state.cal_pick = {"day": d, "id": int(r["id"]), "rec": r, "period": per.is_period(r),
                                     "label": db.to_str(r.get("company")) or "내부"}
        st.session_state.cal_day = d
    elif ev.get("t") == "range":
        a, b = dt.date.fromisoformat(ev["d0"]), dt.date.fromisoformat(ev["d1"])
        st.session_state.pop("cal_pick", None)
        st.session_state.cal_preset = {"eq": int(ev["eid"]), "mode": "기간", "start": a, "end": b}
        st.session_state.cal_day = a
    else:
        d = dt.date.fromisoformat(ev["day"])
        st.session_state.pop("cal_pick", None)
        st.session_state.cal_preset = {"eq": int(ev["eid"]), "mode": "하루"}
        st.session_state.cal_day = d


def group_row(eq: pd.DataFrame, month: dt.date, right) -> tuple[str, object]:
    """구분 버튼 줄 (장비표·엑셀식 입력이 같이 씀). right(): 줄 맨 오른쪽에 둘 것 → 그 값을 돌려줌."""
    groups = equip_groups(eq)
    leaves = set(db.pick_ids(eq, month))
    cnt = {g: sum(1 for i, v in groups.items() if v == g and i in leaves) for g in GROUPS}
    opts = GROUPS + (["기타"] if any(v == "기타" and i in leaves for i, v in groups.items()) else [])
    guest_on = guest.on()
    if guest_on:  # 2026-12-22 외부(위탁) 로그인: 문백 장비가 있는 버튼만 (제조(문백) · 문백 충방전기)
        opts = [MB]
    with st.container(key="eg_top", horizontal=True, vertical_alignment="center", gap="small"):
        # 2026-12-07 사용자: 보기 전환은 구분 버튼과 달라 보이게 (회색 바탕 스위치 + 아이콘 + 오른쪽 세로줄)
        view = None if guest_on else st.segmented_control(
            "보기", ["달력형", "엑셀형"], key="cal_view2", label_visibility="collapsed",
            format_func=lambda v: {"달력형": ":material/calendar_view_month: 달력형", "엑셀형": ":material/table: 엑셀형"}[v])
        st.session_state["cal_view2_last"] = view or "달력형"
        # 예전 버튼 이름(제조(문백) 등)이 남아 있으면 첫 버튼으로
        old = {"문백": MB}.get(st.session_state.get("eg_last"))  # 이름만 바뀐 버튼은 그 버튼으로
        if old:
            st.session_state["eg_last"] = old
        if st.session_state.get("eg_last") not in opts:
            st.session_state["eg_last"] = opts[0] if guest_on else GROUPS[0]
        if st.session_state.get("eg_grp") not in opts:
            st.session_state.pop("eg_grp", None)
        g = MB if guest_on else st.pills("구분", opts, default=st.session_state.get("eg_last", GROUPS[0]), key="eg_grp",
                     label_visibility="collapsed",
                     format_func=lambda x: f"{'충방전기(문백)' if guest_on and x == '시험(충방전)' else x} {cnt.get(x, 0)}대")
        g = g or st.session_state.get("eg_last", GROUPS[0])
        st.session_state["eg_last"] = g
        # 2026-12-07 사용자: 스위치 두 개는 버튼 줄과 가로 가운데 맞춤, 맨 오른쪽으로
        with st.container(key="eg_sw", horizontal=True, vertical_alignment="center", gap="medium", width="content"):
            out = right(g)
    # 2026-12-17 사용자: 장비 정보 센터 버튼과 같은 모양 (고르면 연한 바탕, 색 점 = 장비 가동 현황 구분 색)
    from views.common import soft_pills
    soft_pills(".st-key-eg_grp", [GROUP_PAIR[x] for x in opts], phone_cols=2)
    st.markdown(f"<style>.st-key-eg_top{{flex-wrap:wrap;align-items:center}}"
                " .st-key-cal_view2{{margin-left:.15rem;padding-left:.6rem;border-left:1.5px solid #E5DED2}}"
                # 2026-12-17 사용자: 달력형/엑셀형은 잘 안 써서 줄 맨 오른쪽으로 (주말 숨기기·작게 보기 다음)
                " .st-key-cal_view2,.st-key-eg_top>div:has(.st-key-cal_view2){{order:99}}"
                " .st-key-cal_view2 [data-testid='stButtonGroup']{{background:#F3EFE7;border-radius:12px;padding:3px;gap:2px}}"
                " .st-key-cal_view2 button{{border:none !important;background:transparent !important;border-radius:9px !important;"
                "box-shadow:none !important;min-height:36px;padding:0 9px !important}}"
                " .st-key-cal_view2 button p{{color:#736F66 !important;font-weight:600}}"
                " .st-key-cal_view2 button[aria-checked='true'],.st-key-cal_view2 button[kind*='Active']{{background:#fff !important;"
                "box-shadow:0 1px 3px rgba(60,50,40,.15) !important}}"
                " .st-key-cal_view2 button[aria-checked='true'] p,.st-key-cal_view2 button[kind*='Active'] p,"
                ".st-key-cal_view2 button[aria-checked='true'] span,.st-key-cal_view2 button[kind*='Active'] span{{color:#C4623F !important}} .st-key-eg_sw{{margin-left:auto}} .st-key-eg_top>div:has(.st-key-eg_sw){{margin-left:auto}}"
                " .st-key-eg_top{{gap:.6rem !important}} .st-key-eg_grp [data-testid='stButtonGroup']{{gap:.4rem}}"
                " .st-key-eg_sw [data-testid='stTooltipHoverTarget'],.st-key-eg_sw [data-testid='stTooltipIcon']{{display:none}}"
                " @media (max-width:640px){{.st-key-cal_view2{{border-left:none !important}}}}"
                " .st-key-eg_top{{padding-bottom:.85rem;border-bottom:1px solid #F0EAE0;margin-bottom:.15rem}}"
                " .st-key-eg_sw .stElementContainer{{display:flex;align-items:center}}</style>"
                .replace("{{", "{").replace("}}", "}"), unsafe_allow_html=True)
    return g, out


def render_grid(container, eq: pd.DataFrame, logs: pd.DataFrame, cfg: dict, month: dt.date, top=None,
                right_slot=None) -> None:
    """버튼 줄 + 표 (입력 카드는 calendar_entry.render 가 오른쪽에 그림).
    top = 첫 줄 자리 (보기·구분·주말 숨기기·작게 보기), right_slot = 예전 자리 (지금은 안 씀)."""
    # 2026-12-10 사용자: '주말 숨기기'는 '작게 보기' 바로 옆 (첫 줄 오른쪽 스위치 묶음)
    def _switches(_g):
        h = st.toggle("주말 숨기기", value=True, key="eg_hide")
        return h, zoom_toggle("eg_zoom")

    if guest.on():  # 2026-12-22 사용자: 외부 화면은 버튼·스위치 줄 없이 작게, 한 화면에 쏙 (주말은 숨김)
        g, hide, big = MB, True, False
    else:
        with top or container:
            g, (hide, big) = group_row(eq, month, _switches)
    with container:
        zoom_css("eg_zoom", big)
        data = build(eq, logs, cfg, month, g, hide)
        pick = st.session_state.get("cal_pick")
        pre = st.session_state.get("cal_preset")
        sel = None
        if st.session_state.get("cal_open"):
            if pick:
                sel = {"log": int(pick["id"]), "day": pick.get("day")}
            elif pre:
                sel = {"eid": pre["eq"], "day": st.session_state.get("cal_day")}
        nd = len(data["days"])
        # 2026-12-15 사용자: 장비 가동 현황 표와 같은 폭 → 왼쪽 이름 칸들의 합 = ui_style.NAME_W (날짜 칸 폭도 같아짐)
        # 2026-12-17 사용자: 칸 크기가 제각각·글자가 안 보임 → 주장비 칸이 있는 표는 NAME_W 를 셋으로 나누면 장비 칸이
        # 77px 뿐이라 이름이 5~7줄로 쌓였음. 장비·주장비 칸은 이름에 맞춘 너비 이상으로 (그만큼 날짜 칸이 조금 좁아짐)
        rws = data["rows"]
        hg = any(r["parent"] for r in rws)
        grpw = grp_width(rws) if hg else 0
        devw = max(NAME_W - 82 - grpw, _dev_width(rws))
        left = 82 + grpw + devw
        # 2026-12-22 사용자: 표가 좁아져 가운데로 왔으니 위 버튼 줄·아래 범례도 표 양 끝에 맞게 → 흰 카드를 표 폭(+안쪽 여백)으로.
        # 입력 카드가 열려 옆에 있을 때는 그대로 (표 자리가 좁아짐)
        if nd > 7 and not guest.on() and not st.session_state.get("cal_open"):
            cw = (NAME_W + _span_days(month, hide) * DAY_MAX) * (.92 if big else 1) + 32
            # 같은 날 사용자: 맨 위 제목 줄(아이콘·제목·밑줄)도 흰 카드 양 끝에 맞춤
            st.html("<style>@media (min-width:641px){.st-key-calcard{box-sizing:border-box;max-width:%.1fpx;"
                    "margin-left:auto !important;margin-right:auto !important}"
                    ".ph2{max-width:%.1fpx;margin-left:auto !important;margin-right:auto !important}}</style>" % (cw, cw))
        _component()(data={"html": to_html(data, dt.date.today(), sel), "ndays": nd, "sig": f"{g}|{month:%Y-%m}|{hide}",
                           "minw": left + nd * (36 if big else 34), "maxw": NAME_W + _span_days(month, hide) * DAY_MAX if nd > 7 and not guest.on() else 0, "devw": devw, "grpw": grpw or GRP_W, "big": big, "cmp": guest.on(),
                           "done": st.session_state.get("eg_done", 0)},
                     key="eg_grid", on_pick_change=_on_pick)
