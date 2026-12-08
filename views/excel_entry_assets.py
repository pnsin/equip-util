"""엑셀식 입력 표의 CSS·JS (views/excel_entry.py). 표 한 장 = 장비 하나 × 한 달, 하루 한 줄."""

CSS = r"""
.xs-root { position: relative; font-variant-numeric: tabular-nums; }
.xs-wrap { border: 1px solid #E5DED2; border-radius: 12px; overflow: auto; max-height: calc(100vh - 230px); background: #fff;
  position: relative; }
.xs-root.big .xs-wrap { max-height: calc(100vh - 200px); }
table.xs { border-collapse: separate; border-spacing: 0; width: 100%; table-layout: fixed; font-size: 13.5px; color: #2B2A27;
  user-select: none; -webkit-user-select: none; }
.xs th { position: sticky; top: 0; z-index: 3; background: #F3EFE7; font-weight: 700; color: #4D4A44; height: 34px;
  border-right: 1px solid #E5DED2; border-bottom: 1px solid #DCD3C5; font-size: 13px; text-align: center; padding: 0 4px; }
.xs td { height: 27px; border-right: 1px solid #EEE8DF; border-bottom: 1px solid #EEE8DF; text-align: center; padding: 0 6px;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis; position: relative; background: #fff; cursor: cell; }
.xs-root.big .xs td { height: 38px; font-size: 14.5px; }
.xs-root.big .xs th { height: 40px; font-size: 14px; }
.xs th.rn, .xs td.rn { width: 40px; background: #F7F3EC; color: #9A958B; font-size: 11.5px; font-weight: 500;
  border-right: 1px solid #DCD3C5; padding: 0; cursor: default; position: sticky; left: 0; z-index: 2; }
.xs th.rn { z-index: 4; }
.xs td.dt { background: #FBF8F3; font-size: 13px; cursor: default; }
.xs td.dt b { font-weight: 600; margin-right: 5px; }
.xs td.dt i { font-style: normal; color: #8C877D; font-size: 12px; }
.xs tr.off td.dt i { color: #C9503A; }
.xs tr.off td { background: #F7F5F1; color: #6F6A62; }
.xs tr.off td.dt { background: #F3F0EA; }
.xs tr.off td.rn { background: #F7F3EC; }
.xs tr.more td.dt b, .xs tr.more td.dt i { visibility: hidden; }
.xs tr.cont td:not(.rn):not(.dt) { color: #B8B2A7; cursor: not-allowed; }
.xs td.auto { color: #9A958B; font-size: 12.5px; background: #FCFBF9; cursor: default; }
.xs tr.off td.auto { background: #F7F5F1; }
.xs td.hr { font-weight: 700; }
.xs td.chg { background: #FFF6D6 !important; }
.xs tr.saved td:not(.rn):not(.dt) { animation: xsSaved 1.2s ease-out; }
@keyframes xsSaved { 0% { background: #E3EEE6; } 100% { } }
.xs td.bad { box-shadow: inset 0 0 0 2px #E06A50; }
.xs td.rs { box-shadow: inset 0 0 0 9999px rgba(217,119,87,.10); }
.xs td.rs.bad { box-shadow: inset 0 0 0 2px #E06A50, inset 0 0 0 9999px rgba(217,119,87,.10); }
.xs tr.hl td.rn { background: #F6DDD0; color: #B2553A; font-weight: 700; }
.xs-box { position: absolute; border: 2px solid #D97757; pointer-events: none; z-index: 5; display: none; }
.xs-fill { position: absolute; width: 9px; height: 9px; background: #D97757; border: 2px solid #fff; z-index: 6; cursor: crosshair;
  display: none; }
.xs-ghost { position: absolute; border: 2px dashed #D97757; pointer-events: none; z-index: 5; display: none; }
.xs-ed { position: absolute; z-index: 7; border: 2px solid #D97757; background: #fff; font: inherit; font-size: 13.5px;
  text-align: center; padding: 0 6px; outline: none; color: #2B2A27; opacity: 0; pointer-events: none; box-sizing: border-box; }
.xs-ed.on { opacity: 1; pointer-events: auto; box-shadow: 0 2px 8px rgba(60,50,40,.18); }
.xs-root.big .xs-ed { font-size: 14.5px; }
.xs-list { position: absolute; z-index: 8; background: #fff; border: 1px solid #DCD3C5; border-radius: 8px; box-shadow: 0 6px 18px rgba(60,50,40,.16);
  max-height: 240px; overflow: auto; display: none; min-width: 140px; font-size: 13.5px; }
.xs-list div { padding: 6px 12px; cursor: pointer; white-space: nowrap; text-align: center; }
.xs-list div.on, .xs-list div:hover { background: #FBE3D8; color: #B2553A; }
.xs-list small { color: #9A958B; margin-left: 6px; font-size: 11.5px; }
.xs-add { position: absolute; right: 3px; top: 50%; transform: translateY(-50%); width: 18px; height: 18px; border-radius: 50%;
  border: none; background: #FBE3D8; color: #B2553A; font-size: 14px; line-height: 18px; padding: 0; cursor: pointer; display: none; }
.xs td.dt:hover .xs-add { display: block; }
.xs-foot { display: flex; justify-content: space-between; gap: 12px; margin-top: 8px; font-size: 12px; color: #8C877D; }
.xs-err { color: #C9503A; font-weight: 600; }
.xs-drop { position: absolute; right: 2px; top: 50%; transform: translateY(-50%); font-size: 10px; color: #B2553A; pointer-events: none; }
@media (max-width: 640px) {
  .xs-wrap { max-height: none; }
  table.xs { min-width: 860px; font-size: 13px; }
}
"""

JS = r"""
export default function(component) {
  const { data, setTriggerValue, parentElement } = component;
  const W = window;
  const ED = [1, 2, 4, 5, 7];             // 고칠 수 있는 칸 (0 날짜, 3 사업자번호, 6 의뢰자는 자동)
  const FI = {1: 0, 2: 1, 4: 2, 5: 3, 7: 4}; // 칸 → f 순서 (활용유형, 기업명, 사용목적, 내용, 시간)
  const NC = 8;
  let root = parentElement.querySelector('.xs-root');
  if (!root) {
    root = document.createElement('div'); root.className = 'xs-root';
    root.innerHTML = "<div class='xs-wrap'><table class='xs'></table><div class='xs-box'></div><div class='xs-ghost'></div>" +
      "<div class='xs-fill'></div><input class='xs-ed' autocomplete='off' spellcheck='false'><div class='xs-list'></div></div>" +
      "<div class='xs-foot'><span class='xs-err'></span><span>엑셀에서 복사 → 붙여넣기 · 칸 모서리 ■ 끌어 채우기 · Delete · Ctrl+Z · Enter 아래 · Tab 오른쪽 · 날짜 칸 + = 같은 날 줄 추가</span></div>";
    parentElement.appendChild(root);
  }
  root.classList.toggle('big', !!data.big);
  const wrap = root.querySelector('.xs-wrap'), table = root.querySelector('table.xs');
  const box = root.querySelector('.xs-box'), ghost = root.querySelector('.xs-ghost'), fillH = root.querySelector('.xs-fill');
  const ed = root.querySelector('.xs-ed'), list = root.querySelector('.xs-list'), errEl = root.querySelector('.xs-err');
  const drafts = W.__xsDraft || (W.__xsDraft = {});
  let S = root.__S;

  // ── 저장이 끝났으면 그 달 초안은 비움 ──
  // (자동 저장) 보낸 줄 중 '같은 날 줄 추가'로 만든 줄은 이제 진짜 실적 → 초안에서 뺌. 나머지 초안은 원래 값 비교로 저절로 정리
  if (data.ack != null && W.__xsAck !== data.ack) {
    W.__xsAck = data.ack; const sent = (W.__xsSent || {})[data.ack] || [], dr = drafts[data.key];
    if (dr) { sent.forEach(k => { delete dr.cells[k]; }); dr.added = (dr.added || []).filter(a => !sent.includes(a.k)); }
    W.__xsFlash = {key: data.key, days: (W.__xsSentDays || {})[data.ack] || []};
  }
  // 저장 오류 → 초안은 그대로, 문구만
  if (data.err && W.__xsErrReq !== data.errReq) { W.__xsErrReq = data.errReq; W.__xsHold = true; }  // 오류 → 다시 고칠 때까지 안 보냄

  const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);
  const comp = data.comp || {};

  if (!S || S.sig !== data.sig) {
    const prevEdit = S && S.key === data.key && S.edit ? {k: S.rows[S.edit.r] && S.rows[S.edit.r].k, c: S.edit.c, mode: S.edit.mode} : null;
    S = root.__S = {sig: data.sig, key: data.key, rows: data.rows.map(r => ({...r, o: r.f.slice(), f: r.f.slice(), ro: r.ro.slice()})),
                    sel: S && S.key === data.key ? S.sel : {a: {r: 0, c: 1}, b: {r: 0, c: 1}}, undo: [], redo: [], edit: null, addN: 0};
    const dr = drafts[data.key];
    if (dr) {  // 다른 장비·달에 다녀와도 저장 안 한 칸은 남아 있게 (원래 값이 그대로일 때만)
      dr.added && dr.added.forEach(a => { const i = S.rows.findIndex(r => r.k === a.after); if (i >= 0) S.rows.splice(i + 1, 0, {...S.rows[i], k: a.k, log: null, cont: false, f: ['', '', '', '', ''], o: ['', '', '', '', ''], ro: ['', ''], more: true}); });
      S.rows.forEach(r => { const d = dr.cells[r.k]; if (d && (same(d.o, r.o) || (d.s && same(d.s, r.o)))) { r.f = d.f.slice(); r.s = d.s; autoRo(r); } });
      S.addN = dr.addN || 0;
    }
    S.sel.a.r = Math.min(S.sel.a.r, S.rows.length - 1); S.sel.b.r = Math.min(S.sel.b.r, S.rows.length - 1);
    draw();
    // 저장 중에 다른 칸을 적고 있었으면 그 입력칸은 그대로 이어서
    if (prevEdit) { const r = S.rows.findIndex(x => x.k === prevEdit.k); if (r >= 0 && ed.classList.contains('on')) { S.edit = {r, c: prevEdit.c, mode: prevEdit.mode}; S.sel = {a: {r, c: prevEdit.c}, b: {r, c: prevEdit.c}}; place(ed, rectOf(r, prevEdit.c, r, prevEdit.c)); paint(); } else { ed.classList.remove('on'); } }
    // 방금 저장된 줄은 잠깐 연하게 반짝
    const fl = W.__xsFlash; W.__xsFlash = null;
    if (fl && fl.key === data.key && fl.days.length) {
      const trs = [...table.tBodies[0].rows].filter((tr, i) => S.rows[i] && fl.days.includes(S.rows[i].d));
      trs.forEach(tr => tr.classList.add('saved')); setTimeout(() => trs.forEach(tr => tr.classList.remove('saved')), 1200);
    }
  }
  errEl.textContent = data.err || '';

  function autoRo(r) {  // 업체명 → 사업자번호·의뢰자 (업체 목록)
    if (r.f[1] === r.o[1] && r.log != null) return;
    const m = comp[r.f[1]]; r.ro = m ? [fmtBrn(m[0]), m[1]] : ['', ''];
  }
  function fmtBrn(b) { const d = String(b || '').replace(/\D/g, ''); return d.length === 10 ? d.slice(0, 3) + '-' + d.slice(3, 5) + '-' + d.slice(5) : (b || ''); }
  function val(r, c) {
    const row = S.rows[r];
    if (c === 3) return row.ro[0]; if (c === 6) return row.ro[1];
    return row.f[FI[c]] || '';
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, ch => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[ch])); }
  function isBad(row, c) {
    const v = row.f[FI[c]]; if (!v) return false;
    if (c === 1) return !data.ut.includes(v);
    if (c === 4) return !data.pp.includes(v) && !['생산', '기타', '계측'].includes(v);
    if (c === 7) { const n = Number(v); return !(n > 0 && n <= 24); }
    return false;
  }
  function cellHtml(r, c) {
    const row = S.rows[r];
    const cls = [c === 3 || c === 6 ? 'auto' : '', c === 7 ? 'hr' : ''];
    if (ED.includes(c) && row.f[FI[c]] !== row.o[FI[c]]) cls.push('chg');
    if (ED.includes(c) && isBad(row, c)) cls.push('bad');
    return `<td data-c="${c}" class="${cls.join(' ')}">${esc(val(r, c))}</td>`;
  }
  function rowHtml(r) {
    const row = S.rows[r];
    const cls = [row.off ? 'off' : '', row.cont ? 'cont' : '', row.more ? 'more' : ''].join(' ');
    let h = `<tr data-r="${r}" class="${cls}"><td class="rn">${r + 2}</td><td class="dt" data-c="0"><b>${row.dl}</b><i>${row.wd}</i>` +
            (row.cont ? '' : `<button class="xs-add" data-add="${r}" title="같은 날 줄 추가">+</button>`) + '</td>';
    for (let c = 1; c < NC; c++) h += cellHtml(r, c);
    return h + '</tr>';
  }
  function draw() {
    const head = ['날짜', '활용유형', '사용기관(기업)명', '사업자번호', '사용목적', '내용', '의뢰자', '사용시간'];
    const w = [96, 96, 210, 130, 96, 220, 96, 90];
    table.innerHTML = `<colgroup><col style="width:40px">${w.map(x => `<col style="width:${x}px">`).join('')}</colgroup>` +
      `<thead><tr><th class="rn">1</th>${head.map(x => `<th>${x}</th>`).join('')}</tr></thead><tbody>` +
      S.rows.map((_, r) => rowHtml(r)).join('') + '</tbody>';
    paint();
  }
  function td(r, c) { const tr = table.tBodies[0] && table.tBodies[0].rows[r]; return tr ? tr.cells[c + 1] : null; }
  function refresh(r, c) { const t = td(r, c); if (!t) return; const tmp = document.createElement('tbody'); tmp.innerHTML = `<tr>${cellHtml(r, c)}</tr>`; t.replaceWith(tmp.rows[0].cells[0]); }
  function refreshRow(r) { for (let c = 1; c < NC; c++) refresh(r, c); }
  function rng() { const s = S.sel; return {r0: Math.min(s.a.r, s.b.r), r1: Math.max(s.a.r, s.b.r), c0: Math.min(s.a.c, s.b.c), c1: Math.max(s.a.c, s.b.c)}; }
  function rectOf(r0, c0, r1, c1) {
    const a = td(r0, c0), b = td(r1, c1); if (!a || !b) return null;
    const wr = wrap.getBoundingClientRect(), ra = a.getBoundingClientRect(), rb = b.getBoundingClientRect();
    return {left: ra.left - wr.left + wrap.scrollLeft, top: ra.top - wr.top + wrap.scrollTop, width: rb.right - ra.left, height: rb.bottom - ra.top};
  }
  function place(el, R, pad = 0) { el.style.left = (R.left - 1 - pad) + 'px'; el.style.top = (R.top - 1 - pad) + 'px'; el.style.width = (R.width + 1 + 2 * pad) + 'px'; el.style.height = (R.height + 1 + 2 * pad) + 'px'; }
  function paint() {
    table.querySelectorAll('td.rs').forEach(x => x.classList.remove('rs'));
    table.querySelectorAll('tr.hl').forEach(x => x.classList.remove('hl'));
    const {r0, r1, c0, c1} = rng();
    for (let r = r0; r <= r1; r++) {
      const tr = table.tBodies[0].rows[r]; if (tr) tr.classList.add('hl');
      if (r0 !== r1 || c0 !== c1) for (let c = c0; c <= c1; c++) { const t = td(r, c); if (t) t.classList.add('rs'); }
    }
    const R = rectOf(r0, c0, r1, c1);
    if (R) { place(box, R); box.style.display = 'block'; fillH.style.display = 'block'; fillH.style.left = (R.left + R.width - 6) + 'px'; fillH.style.top = (R.top + R.height - 6) + 'px'; }
    if (!S.edit) placeEd();
    updCount();
  }
  function placeEd() {  // 숨은 입력칸을 고른 칸 위에 (한글 입력이 첫 글자부터 되게)
    const a = S.sel.a, R = rectOf(a.r, a.c, a.r, a.c); if (!R) return;
    place(ed, R);
    if (W.__xsActive) { ed.value = ''; ed.focus({preventScroll: true}); }
  }
  function scrollInto(r, c) {
    const t = td(r, c); if (!t) return;
    const wr = wrap.getBoundingClientRect(), tr = t.getBoundingClientRect(), headH = 34;
    if (tr.top < wr.top + headH) wrap.scrollTop -= (wr.top + headH - tr.top);
    else if (tr.bottom > wr.bottom) wrap.scrollTop += tr.bottom - wr.bottom;
    if (tr.left < wr.left + 136) wrap.scrollLeft -= (wr.left + 136 - tr.left);
    else if (tr.right > wr.right) wrap.scrollLeft += tr.right - wr.right;
  }
  function changedCount() { let n = 0; S.rows.forEach(r => { for (let i = 0; i < 5; i++) if (r.f[i] !== r.o[i]) n++; }); return n; }
  function updCount() {
    // 초안 기억 (아직 다 안 적은 줄 · 저장하러 간 줄)
    const cells = {}; S.rows.forEach(r => { if (!same(r.f, r.o)) cells[r.k] = {f: r.f.slice(), o: r.o.slice(), s: r.s}; });
    const added = S.rows.filter(r => r.more && r.log == null && String(r.k).includes('|a')).map(r => ({k: r.k, after: S.rows[S.rows.indexOf(r) - 1].k}));
    if (Object.keys(cells).length || added.length) drafts[S.key] = {cells, added, addN: S.addN}; else delete drafts[S.key];
  }
  // ── 값 바꾸기 (되돌리기 기록과 함께) ──
  function normVal(c, v) {
    v = String(v == null ? '' : v).replace(/\r/g, '').trim();
    if (c === 1) { const m = data.ut.find(x => x === v) || data.ut.find(x => v && x.startsWith(v)); return m || v; }
    if (c === 4) { const map = {'생산': '제조', '기타': '지원'}; if (map[v]) return map[v]; const m = data.pp.find(x => x === v) || data.pp.find(x => v && x.startsWith(v)); return m || v; }
    if (c === 7) { const n = v.replace(/[hH시간\s,]/g, ''); return n; }
    return v;
  }
  function setCells(changes, label) {  // changes = [{r, c, v}]
    const op = [];
    changes.forEach(({r, c, v}) => {
      const row = S.rows[r]; if (!row || row.cont || !ED.includes(c)) return;
      const nv = normVal(c, v), i = FI[c];
      if (row.f[i] === nv) return;
      op.push({k: row.k, i, b: row.f[i], a: nv});
      row.f[i] = nv; if (c === 2) autoRo(row);
    });
    if (!op.length) return;
    S.undo.push(op); if (S.undo.length > 100) S.undo.shift(); S.redo = [];
    const rs = new Set(op.map(o => S.rows.findIndex(x => x.k === o.k)));
    rs.forEach(r => refreshRow(r)); paint(); autoSave();
  }
  function applyOp(op, back) {
    op.forEach(o => { const r = S.rows.findIndex(x => x.k === o.k); if (r < 0) return; const row = S.rows[r]; row.f[o.i] = back ? o.b : o.a; if (o.i === 1) autoRo(row); refreshRow(r); });
    paint(); autoSave();
  }
  function undo() {
    if (S.edit) return;
    const op = S.undo.pop();
    if (op) { applyOp(op, true); S.redo.push(op); return; }
    if (!changedCount() && !W.__xsSaving) setTriggerValue('ev', {t: 'undo', n: Date.now()});  // 저장된 것 되돌리기 (최근 30번)
  }
  function redo() { const op = S.redo.pop(); if (op) { applyOp(op, false); S.undo.push(op); } }

  // ── 편집 ──
  function startEdit(mode, keep) {
    const a = S.sel.a, row = S.rows[a.r];
    if (!row || row.cont || !ED.includes(a.c)) return false;
    S.edit = {r: a.r, c: a.c, mode};
    S.sel = {a: {...a}, b: {...a}}; paint();
    const R = rectOf(a.r, a.c, a.r, a.c); place(ed, R);
    if (keep) ed.value = val(a.r, a.c);
    ed.classList.add('on'); ed.focus({preventScroll: true});
    if (keep) ed.setSelectionRange(ed.value.length, ed.value.length);
    showList();
    return true;
  }
  function commit(move) {
    if (!S.edit) return;
    const {r, c} = S.edit, v = (S.listIdx >= 0 && S.listOpts && S.listOpts[S.listIdx]) ? S.listOpts[S.listIdx].v : ed.value;
    S.edit = null; ed.classList.remove('on'); hideList();
    setCells([{r, c, v}]);
    if (move) moveSel(move[0], move[1], false); else paint();
  }
  function cancel() { S.edit = null; ed.classList.remove('on'); ed.value = ''; hideList(); paint(); }
  function opts(c, q) {
    q = (q || '').trim();
    if (c === 1) return data.ut.filter(x => !q || x.includes(q)).map(v => ({v}));
    if (c === 4) return data.pp.filter(x => !q || x.includes(q)).map(v => ({v}));
    if (c === 2) {
      if (!q) return [];
      const names = Object.keys(comp), lq = q.toLowerCase();
      const st = names.filter(n => n.toLowerCase().startsWith(lq)), inc = names.filter(n => !n.toLowerCase().startsWith(lq) && n.toLowerCase().includes(lq));
      return st.concat(inc).slice(0, 8).map(v => ({v, s: comp[v][0] ? fmtBrn(comp[v][0]) : ''}));
    }
    return null;
  }
  function showList() {
    if (!S.edit) return hideList();
    const o = opts(S.edit.c, ed.value);
    if (!o || !o.length) return hideList();
    S.listOpts = o; S.listIdx = (S.edit.c === 2 || ed.value) ? 0 : -1;
    if (S.edit.c === 2 && !(ed.value && o.length)) S.listIdx = -1;
    list.innerHTML = o.map((x, i) => `<div data-i="${i}" class="${i === S.listIdx ? 'on' : ''}">${esc(x.v)}${x.s ? `<small>${esc(x.s)}</small>` : ''}</div>`).join('');
    const R = rectOf(S.edit.r, S.edit.c, S.edit.r, S.edit.c);
    list.style.left = R.left + 'px'; list.style.top = (R.top + R.height + 2) + 'px'; list.style.minWidth = R.width + 'px'; list.style.display = 'block';
  }
  function hideList() { list.style.display = 'none'; S.listOpts = null; S.listIdx = -1; }
  function moveList(d) {
    if (!S.listOpts) return false;
    S.listIdx = Math.max(0, Math.min(S.listOpts.length - 1, S.listIdx + d));
    [...list.children].forEach((el, i) => el.classList.toggle('on', i === S.listIdx));
    const el = list.children[S.listIdx]; if (el) el.scrollIntoView({block: 'nearest'});
    return true;
  }
  list.onmousedown = (ev) => { const el = ev.target.closest('[data-i]'); if (!el) return; ev.preventDefault(); S.listIdx = +el.dataset.i; commit(null); };

  function moveSel(dr, dc, ext) {
    const s = S.sel, p = ext ? {...s.b} : {...s.a};
    p.r = Math.max(0, Math.min(S.rows.length - 1, p.r + dr));
    let c = p.c + dc; if (c < 1) c = 1; if (c > NC - 1) c = NC - 1; p.c = c;
    S.sel = ext ? {a: s.a, b: p} : {a: p, b: {...p}};
    paint(); scrollInto(p.r, p.c);
  }
  // ── 복사 · 붙여넣기 · 지우기 · 채우기 ──
  function tsv() {
    const {r0, r1, c0, c1} = rng(), out = [];
    for (let r = r0; r <= r1; r++) { const line = []; for (let c = c0; c <= c1; c++) line.push(c === 0 ? S.rows[r].d : val(r, c)); out.push(line.join('\t')); }
    return out.join('\n');
  }
  function parseTsv(t) {
    t = t.replace(/\r\n?/g, '\n'); if (t.endsWith('\n')) t = t.slice(0, -1);
    const rows = []; let row = [], cur = '', q = false;
    for (let i = 0; i < t.length; i++) {
      const ch = t[i];
      if (q) { if (ch === '"') { if (t[i + 1] === '"') { cur += '"'; i++; } else q = false; } else cur += ch; }
      else if (ch === '"' && cur === '') q = true;
      else if (ch === '\t') { row.push(cur); cur = ''; }
      else if (ch === '\n') { row.push(cur); rows.push(row); row = []; cur = ''; }
      else cur += ch;
    }
    row.push(cur); rows.push(row);
    return rows;
  }
  function paste(text) {
    let g = parseTsv(text); if (!g.length) return;
    const {r0, c0, r1, c1} = rng();
    // 시험파트 엑셀(활용유형·기업명·사업자번호·기업규모·사용목적·의뢰자·사용시간)을 그대로 복사해 온 경우 → 이 표 칸에 맞춤
    const size = /^(|중소기업|중견기업|대기업|기관|대학|대학교|공공기관|연구기관|기타|소기업|중기업)$/;
    if (c0 === 1 && g.every(l => l.length === 7 && size.test(String(l[3]).trim()))) {
      g = g.map(l => { const t = String(l[4]).trim(); return [l[0], l[1], l[2], data.pp.includes(t) ? t : '', t, l[5], l[6]]; });
    }
    // 한 칸 값을 여러 칸 고른 곳에 붙이면 모두 채움 (엑셀처럼)
    const one = g.length === 1 && g[0].length === 1;
    const ch = [];
    if (one) { for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) ch.push({r, c, v: g[0][0]}); }
    else {
      let r = r0;
      g.forEach(line => {
        while (r < S.rows.length && S.rows[r].cont) r++;  // 기간 실적의 주말(읽기 전용) 줄은 건너뜀
        if (r >= S.rows.length) return;
        // 화면 칸 순서 그대로: 붙여넣는 첫 칸부터. 자동 칸(사업자번호·의뢰자) 자리 값은 버림
        line.forEach((v, j) => { const c = c0 + j; if (c < NC) ch.push({r, c, v}); });
        r++;
      });
    }
    setCells(ch);
    if (!one) { const n = g.length; S.sel = {a: {r: r0, c: c0}, b: {r: Math.min(S.rows.length - 1, r0 + n - 1), c: Math.min(NC - 1, c0 + Math.max(...g.map(l => l.length)) - 1)}}; paint(); }
  }
  function clearSel() { const {r0, r1, c0, c1} = rng(), ch = []; for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) ch.push({r, c, v: ''}); setCells(ch); }
  function fillTo(rEnd) {
    const {r0, r1, c0, c1} = rng(), n = r1 - r0 + 1, ch = [];
    if (rEnd > r1) { for (let r = r1 + 1, k = 0; r <= rEnd; r++) { if (S.rows[r].cont) continue; for (let c = c0; c <= c1; c++) ch.push({r, c, v: val(r0 + (k % n), c)}); k++; } }
    else if (rEnd < r0) { for (let r = r0 - 1, k = 0; r >= rEnd; r--) { if (S.rows[r].cont) continue; for (let c = c0; c <= c1; c++) ch.push({r, c, v: val(r1 - (k % n), c)}); k++; } }
    else return;
    setCells(ch);
    S.sel = {a: {r: Math.min(r0, rEnd), c: c0}, b: {r: Math.max(r1, rEnd), c: c1}}; paint();
  }
  function addRow(r) {
    const row = S.rows[r]; S.addN++;
    S.rows.splice(r + 1, 0, {...row, k: `${row.d}|a${S.addN}`, log: null, cont: false, more: true, f: ['', '', '', '', ''], o: ['', '', '', '', ''], ro: ['', '']});
    draw(); S.sel = {a: {r: r + 1, c: 1}, b: {r: r + 1, c: 1}}; paint();
  }

  // ── 마우스 ──
  const posOf = (t) => ({r: +t.parentElement.dataset.r, c: Math.max(1, +t.dataset.c)});
  let drag = null;
  root.onmousedown = (ev) => {
    W.__xsActive = true; W.__egActive = false;
    if (ev.target === ed || ev.target.closest('.xs-list')) return;
    const add = ev.target.closest('[data-add]');
    if (add) { ev.preventDefault(); if (S.edit) commit(null); addRow(+add.dataset.add); return; }
    if (ev.target === fillH) { ev.preventDefault(); if (S.edit) commit(null); drag = {fill: true}; return; }
    const t = ev.target.closest('td[data-c]'); if (!t || ev.button !== 0) return;
    ev.preventDefault();
    if (S.edit) commit(null);
    const p = posOf(t);
    if (ev.shiftKey) S.sel = {a: S.sel.a, b: p}; else S.sel = {a: p, b: {...p}};
    drag = {sel: true}; paint();
  };
  root.onmousemove = (ev) => {
    if (!drag) return;
    const t = ev.target.closest && ev.target.closest('td[data-c]'); if (!t) return;
    const p = posOf(t);
    if (drag.sel) { S.sel = {a: S.sel.a, b: p}; paint(); }
    else if (drag.fill) {
      const {r0, r1, c0, c1} = rng(); drag.to = p.r;
      const a = Math.min(r0, p.r), b = Math.max(r1, p.r);
      const R = rectOf(a, c0, b, c1); if (R && (p.r > r1 || p.r < r0)) { place(ghost, R); ghost.style.display = 'block'; } else ghost.style.display = 'none';
    }
  };
  root.ondblclick = (ev) => { const t = ev.target.closest('td[data-c]'); if (!t) return; S.sel = {a: posOf(t), b: posOf(t)}; startEdit('f2', true); };
  if (!W.__xsDoc) {
    W.__xsDoc = true;
    document.addEventListener('mouseup', () => { const R = W.__xsRoot; if (!R || !R.__drag) return; R.__drag(); }, true);
    document.addEventListener('mousedown', (ev) => {
      if (!W.__xsRoot) return;
      if (!ev.composedPath().includes(W.__xsRoot)) { W.__xsActive = false; if (W.__xsRoot.__S && W.__xsRoot.__S.edit) W.__xsRoot.__commit(); }
    }, true);
    window.addEventListener('beforeunload', (ev) => { if (Object.keys(W.__xsDraft || {}).length) { ev.preventDefault(); ev.returnValue = ''; } });
  }
  W.__xsRoot = root;
  root.__drag = () => { if (drag && drag.fill && drag.to != null) fillTo(drag.to); ghost.style.display = 'none'; drag = null; };
  root.__commit = () => commit(null);
  root.__undo = () => { if (S.edit) commit(null); undo(); };
  // 2026-12-07 사용자: 저장 버튼 없이 적으면 바로 저장 (엑셀처럼). 다 적은 줄만 보냄: 사용시간이 있고 빨간 칸이 없을 때,
  // 또는 줄을 다 지웠을 때. 덜 적은 줄은 노란 칸으로 남아 있다가 마저 적으면 저장
  function ready(r) {
    if (same(r.f, r.o)) return false;
    if (!r.f.some(x => x)) return r.log != null;
    if (!r.f[4] || [1, 4, 7].some(c => isBad(r, c))) return false;
    return !(r.f[0] === '외부' && !r.f[1]);
  }
  function autoSave(keep) { if (!keep) W.__xsHold = false; updCount(); clearTimeout(W.__xsTimer); W.__xsTimer = setTimeout(() => root.__save(), 350); }
  root.__save = () => {
    if (W.__xsSaving) { W.__xsAgain = true; return; }
    const send = S.rows.filter(ready);
    if (!send.length) return;
    send.forEach(r => { r.s = r.f.slice(); });
    updCount();
    const req = Date.now();
    (W.__xsSent || (W.__xsSent = {}))[req] = send.map(r => r.k);
    (W.__xsSentDays || (W.__xsSentDays = {}))[req] = [...new Set(send.map(r => r.d))];
    W.__xsSaving = true; W.__xsAgain = false; W.__xsReq = req;
    setTriggerValue('ev', {t: 'save', key: S.key, req, rows: send.map(r => ({k: r.k, d: r.d, log: r.log, f: r.f, o: r.o}))});
  };
  if (W.__xsSaving && (data.ack === W.__xsReq || (data.err && data.errReq === W.__xsReq))) {
    W.__xsSaving = false; if (W.__xsAgain && !W.__xsHold) autoSave(true);
  }

  // ── 키보드 (숨은 입력칸에서 받음) ──
  ed.onkeydown = (ev) => {
    const k = ev.key, ctrl = ev.ctrlKey || ev.metaKey;
    if (ev.isComposing || k === 'Process') return;
    if (S.edit) {
      if (k === 'Enter') { ev.preventDefault(); commit([ev.shiftKey ? -1 : 1, 0]); }
      else if (k === 'Tab') { ev.preventDefault(); commit([0, ev.shiftKey ? -1 : 1]); }
      else if (k === 'Escape') { ev.preventDefault(); cancel(); }
      else if ((k === 'ArrowDown' || k === 'ArrowUp') && S.listOpts) { ev.preventDefault(); moveList(k === 'ArrowDown' ? 1 : -1); }
      else if (S.edit.mode === 'type' && k.startsWith('Arrow')) {
        ev.preventDefault(); commit({ArrowDown: [1, 0], ArrowUp: [-1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1]}[k]);
      }
      return;
    }
    const mv = {ArrowDown: [1, 0], ArrowUp: [-1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1]}[k];
    if (mv) { ev.preventDefault(); moveSel(mv[0] * (ctrl ? 999 : 1), mv[1] * (ctrl ? 9 : 1), ev.shiftKey); return; }
    if (k === 'Enter') { ev.preventDefault(); moveSel(ev.shiftKey ? -1 : 1, 0, false); return; }
    if (k === 'Tab') { ev.preventDefault(); moveSel(0, ev.shiftKey ? -1 : 1, false); return; }
    if (k === 'Delete' || k === 'Backspace') { ev.preventDefault(); clearSel(); return; }
    if (k === 'F2') { ev.preventDefault(); startEdit('f2', true); return; }
    if (ctrl && (k === 'z' || k === 'Z')) { ev.preventDefault(); ev.shiftKey ? redo() : undo(); return; }
    if (ctrl && (k === 'y' || k === 'Y')) { ev.preventDefault(); redo(); return; }
    if (ctrl && (k === 's' || k === 'S')) { ev.preventDefault(); return; }  // 저절로 저장됨
    if (ctrl && (k === 'a' || k === 'A')) { ev.preventDefault(); S.sel = {a: {r: 0, c: 1}, b: {r: S.rows.length - 1, c: NC - 1}}; paint(); return; }
    if (ctrl && (k === 'd' || k === 'D')) { ev.preventDefault(); const {r0, r1} = rng(); if (r1 > r0) { const s = S.sel; S.sel = {a: {r: r0, c: Math.min(s.a.c, s.b.c)}, b: {r: r0, c: Math.max(s.a.c, s.b.c)}}; fillTo(r1); } return; }
    if (k === 'Escape') { ev.preventDefault(); return; }
  };
  ed.oninput = () => {
    if (!S.edit) { const v = ed.value; if (!startEdit('type', false)) { ed.value = ''; return; } ed.value = v; }
    showList();
  };
  ed.addEventListener('compositionstart', () => { if (!S.edit && !startEdit('type', false)) ed.blur(); });
  ed.oncopy = (ev) => { if (S.edit) return; ev.preventDefault(); ev.clipboardData.setData('text/plain', tsv()); };
  ed.oncut = (ev) => { if (S.edit) return; ev.preventDefault(); ev.clipboardData.setData('text/plain', tsv()); clearSel(); };
  ed.onpaste = (ev) => { if (S.edit) return; ev.preventDefault(); paste(ev.clipboardData.getData('text/plain')); };
  wrap.onscroll = () => { if (S.edit) { const R = rectOf(S.edit.r, S.edit.c, S.edit.r, S.edit.c); if (R) place(ed, R); } };
  updCount();
  if (!W.__xsSaving && !W.__xsHold && S.rows.some(ready)) autoSave(true);  // 다른 곳에 다녀온 뒤 남은 초안
}
"""
