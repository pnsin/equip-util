"""표(st.data_editor / st.dataframe) 제목줄과 고르기 칸 글자를 가운데로 (2026-11-10, 노신 승인).

Streamlit 표는 글자를 그림(canvas)으로 그려서 CSS가 안 먹고, column_config 의 alignment 도
칸 안 글자에만 적용돼요. 제목줄과 고르기(selectbox) 칸은 항상 왼쪽에 그리게 되어 있어서,
앱이 켜질 때 Streamlit 화면 파일(DataFrame.*.js)에서 그 두 곳만 '가운데'로 바꿔 둡니다.
Streamlit 버전이 바뀌어 고칠 문장을 못 찾으면 아무것도 하지 않아요 (표는 원래대로 동작).
"""
from __future__ import annotations

import os
from pathlib import Path

PATCHES = [
    # 제목줄 글자
    ("if(m&&(e.textAlign=`right`),h.textBounds!==void 0&&e.fillText(a.title,m?h.textBounds.x+h.textBounds.width:h.textBounds.x,"
     "n+i/2+io(e,s.headerFontFull)),m&&(e.textAlign=`left`)",
     "if(e.textAlign=`center`,h.textBounds!==void 0&&e.fillText(a.title,(h.textBounds.x+t+r)/2,"
     "n+i/2+io(e,s.headerFontFull)),e.textAlign=`left`"),
    # 고르기(selectbox) 칸 글자
    ("n.fillText(s,i.x+r.cellHorizontalPadding,i.y+i.height/2+io(n,r))",
     "(n.textAlign=`center`,n.fillText(s,i.x+i.width/2,i.y+i.height/2+io(n,r)),n.textAlign=`left`)"),
]


_DONE = False


def apply() -> int:
    """고친 파일 수. 이미 고쳤거나 못 찾으면 0. 서버가 켜진 뒤 한 번만 봄 (화면마다 큰 js 파일을 다시 읽지 않게, 2026-12-22)."""
    global _DONE
    if _DONE:
        return 0
    try:
        import streamlit
        js = Path(os.path.dirname(streamlit.__file__)) / "static" / "static" / "js"
        n = 0
        for f in js.glob("DataFrame.*.js"):
            s = f.read_text(encoding="utf-8")
            t = s
            for a, b in PATCHES:
                t = t.replace(a, b)
            if t != s:
                f.write_text(t, encoding="utf-8")
                n += 1
        _DONE = True
        return n
    except Exception:  # 읽기 전용 설치 등: 그냥 넘어감
        return 0


# 브라우저가 옛 DataFrame 화면 파일을 1년간 저장해 두면(캐시) 위 고침이 안 보이므로,
# 화면에서 직접 그림 도구(canvas)를 가로채 '왼쪽 정렬로 그리는 글자'를 칸 가운데로 옮김.
# 이미 가운데로 그려진 글자는 건드리지 않아서 위 고침과 함께 써도 안전.
RUNTIME_JS = """
(function(){
  var W = window; if (W.__gridCenter) return; W.__gridCenter = 1;
  var P = W.CanvasRenderingContext2D && W.CanvasRenderingContext2D.prototype; if (!P) return;
  var rect = P.rect, ft = P.fillText, memo = new WeakMap();
  function inGrid(c){
    var v = memo.get(c);
    if (v === undefined){
      v = !!(c && c.closest && c.closest('[data-testid="stDataFrame"],[data-testid="stDataFrameGlideDataEditor"]'));
      if (v) memo.set(c, v);
      // 2026-11-23 휴대폰 등에서는 표를 숨긴 그림판(문서 맨 바깥에 붙은 display:none canvas)에 먼저 그린 뒤 옮김 → 그것도 표로 봄
      else if (c && c.parentElement === document.documentElement && c.style.display === 'none'
               && document.querySelector('[data-testid="stDataFrame"],[data-testid="stDataFrameGlideDataEditor"]')){ v = true; memo.set(c, v); }
    }
    return v;
  }
  P.rect = function(x, y, w, h){ this.__r = [x, y, w, h]; return rect.apply(this, arguments); };
  var di = P.drawImage;
  P.drawImage = function(img, x, y, w, h){  // 모든 표의 머리글 아이콘(종류·정렬 표시)은 숨김
    if (arguments.length >= 5 && y >= -2 && y < 40 && w <= 28 && h <= 28 && inGrid(this.canvas)){ return; }
    return di.apply(this, arguments);
  };
  // 2026-11-10 표에서 칸을 누르면 그 줄 전체를 옅게 표시 (옆으로 넘겨도 어느 줄인지 보이게)
  var GRID = '[data-testid="stDataFrame"],[data-testid="stDataFrameGlideDataEditor"]';
  var RH = 35, sel = null;
  function place(){
    if (!sel) return;
    var w = sel.wrap, sc = w.querySelector('.dvn-scroller'), cv = w.querySelector('canvas');
    if (!document.body.contains(w) || !sc || !cv){ if (sel.bar) sel.bar.remove(); sel = null; return; }
    var top = RH + sel.row * RH - sc.scrollTop, h = cv.clientHeight;
    var b = sel.bar;
    if (top < RH - 1 || top + RH > h + 1){ b.style.display = 'none'; return; }
    b.style.display = 'block';
    b.style.top = (cv.offsetTop + top) + 'px';
    b.style.left = cv.offsetLeft + 'px';
    b.style.width = cv.clientWidth + 'px';
  }
  document.addEventListener('pointerdown', function(e){
    var wrap = e.target && e.target.closest && e.target.closest(GRID);
    var cv = wrap && wrap.querySelector('canvas');
    if (!wrap){
      // 표 위 [삭제] 버튼을 누를 때는 고른 줄을 기억해 둠 (2026-11-20)
      var keep = (e.composedPath ? e.composedPath() : []).some(function(n){ return n.classList && n.classList.contains('rowbtns'); });
      if (!keep){
        if (sel){ sel.bar.remove(); sel = null; }
        W.__gridLast = null; document.dispatchEvent(new Event('gridpick'));
      }
      return;
    }
    var y = e.clientY - cv.getBoundingClientRect().top;
    if (y < RH) return;  // 머리글
    var sc = wrap.querySelector('.dvn-scroller');
    var row = Math.floor((y - RH + (sc ? sc.scrollTop : 0)) / RH);
    W.__gridLast = {wrap: wrap, row: row}; document.dispatchEvent(new Event('gridpick'));
    if (sel && sel.wrap !== wrap){ sel.bar.remove(); sel = null; }
    if (!sel){
      var host = cv.parentElement;
      if (getComputedStyle(host).position === 'static') host.style.position = 'relative';
      var b = document.createElement('div');
      b.style.cssText = 'position:absolute;pointer-events:none;height:' + RH + 'px;background:rgba(217,119,87,.22);box-shadow:inset 0 0 0 1px rgba(217,119,87,.7);z-index:2;';
      host.appendChild(b);
      sel = {wrap: wrap, bar: b};
    }
    sel.row = row; place();
  }, true);
  document.addEventListener('scroll', place, true);
  W.addEventListener('resize', place);
  // 2026-12-16 가로로 넘길 때 글자 깨짐: 맨 앞 '선택' 칸이 고정이라 그 밑으로 반쯤 들어간 칸은 보이는 부분만 잘라 그림
  // (마지막 rect = 보이는 부분). 예전엔 그 잘린 폭을 칸 폭으로 알고 가운데·말줄임을 계산해서, 같은 글자가 넘길 때마다
  // 다른 자리에 그려지고 겹쳤음. → 칸 오른쪽 끝(늘 정확)과 '그 칸의 진짜 폭'(처음 다 보일 때 기억)으로 칸을 다시 구함.
  var scMemo = new WeakMap(), wMemo = new WeakMap();
  function scroller(c){
    var s = scMemo.get(c);
    if (s === undefined){
      var g = c && c.closest && c.closest('[data-testid="stDataFrame"],[data-testid="stDataFrameGlideDataEditor"]');
      s = (g && g.querySelector('.dvn-scroller')) || null;
      if (s) scMemo.set(c, s);
    }
    return s;
  }
  function cellBox(c, r){
    var R = r[0] + r[2], sc = scroller(c);
    if (!sc) return [r[0], r[2]];
    var m = wMemo.get(c); if (!m){ m = new Map(); wMemo.set(c, m); }
    var k = Math.round(R + sc.scrollLeft), w = m.get(k) || 0;
    if (r[2] > w){ w = r[2]; m.set(k, w); }
    return [R - w, w];
  }
  P.fillText = function(t, x, y, mw){
    var r0 = this.__r;
    if (!r0 || !inGrid(this.canvas)) return ft.apply(this, arguments);
    var r = cellBox(this.canvas, r0);
    if ((this.textAlign === 'left' || this.textAlign === 'start' || this.textAlign === 'right') && x >= r[0] - 1 && x <= r[0] + r[1] && this.measureText(t).width <= r[1] - 20){
      this.textAlign = 'center';
      ft.call(this, t, r[0] + r[1] / 2, y);
      this.textAlign = 'start';
      return;
    }
    // 2026-11-23 칸보다 긴 글자: 가운데 정렬이면 앞뒤가 같이 잘려서 앞글자가 안 보였음
    // → 칸 왼쪽부터 그리고, 넘치는 끝만 '…'로 줄임 (전체 글자는 칸을 누르면 그대로 보임)
    // 2026-12-11 스크롤 중 글자 깨짐: 높이 조건 없이 언제나 같은 모양으로 그림 (가로 위치만 봄)
    if (x >= r[0] - 1 && x <= r[0] + r[1] && r[1] > 30){
      var room = r[1] - 10;
      if (this.measureText(t).width > room){
        var s = String(t), lo = 0, hi = s.length;
        while (lo < hi){ var mid = (lo + hi + 1) >> 1; if (this.measureText(s.slice(0, mid) + '…').width <= room) lo = mid; else hi = mid - 1; }
        var a = this.textAlign; this.textAlign = 'left';
        ft.call(this, s.slice(0, lo).replace(/\\s+$/, '') + '…', r[0] + 5, y);
        this.textAlign = a;
        return;
      }
    }
    return ft.apply(this, arguments);
  };
})();
"""


def inject():
    import streamlit as st
    from views.common import NUM_STEP_JS  # 숫자 칸 −/＋ 를 브라우저에서 바로 (views/common.num_input)
    st.html("<script>" + RUNTIME_JS + NUM_STEP_JS + "</script>", unsafe_allow_javascript=True)
