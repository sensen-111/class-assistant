/* 登分：填格子 + 实时合计 + 保存后重画章节得分率 */
(function () {
  var tbl = document.getElementById('mkTable');
  if (!tbl) return;
  var pid = tbl.getAttribute('data-pid');
  var msg = document.getElementById('mkMsg');
  var btn = document.getElementById('mkSave');

  function num(v) {
    var n = parseFloat(String(v == null ? '' : v).replace(/[^\d.\-]/g, ''));
    return isNaN(n) ? null : n;
  }

  function rowSum(tr) {
    var got = 0, full = 0, any = false;
    tr.querySelectorAll('input.mk-in').forEach(function (i) {
      var f = parseFloat(i.getAttribute('data-full')) || 0;
      var v = num(i.value);
      if (v === null) return;
      if (v > f) { v = f; i.value = String(f); }      // 超过满分按满分算
      if (v < 0) { v = 0; i.value = '0'; }
      got += v; full += f; any = true;
    });
    return { got: got, full: full, any: any };
  }

  function refreshSums() {
    var n = 0;
    tbl.querySelectorAll('tbody tr').forEach(function (tr) {
      var s = rowSum(tr);
      var cell = tr.querySelector('.mk-sum');
      if (cell) cell.textContent = s.any ? (Math.round(s.got * 10) / 10) : '—';
      if (s.any) n++;
    });
    var note = tbl.closest('.card').querySelector('.h2-note');
    if (note) note.textContent = note.textContent.replace(/已填 \d+ 人/, '已填 ' + n + ' 人');
  }

  function collect() {
    var rows = {};
    tbl.querySelectorAll('tbody tr').forEach(function (tr) {
      var sid = tr.getAttribute('data-sid');
      var cells = {};
      tr.querySelectorAll('input.mk-in').forEach(function (i) {
        var v = num(i.value);
        if (v !== null) cells[i.getAttribute('data-no')] = v;
      });
      if (Object.keys(cells).length) rows[sid] = cells;
    });
    return rows;
  }

  function renderChapters(list) {
    var wrap = document.getElementById('mkChWrap');
    if (!wrap) return;
    if (!list || !list.length) { wrap.innerHTML = '<p class="hint">还没登分。</p>'; return; }
    var h = '<table class="mini-table mk-cht" id="mkChT"><thead><tr>' +
      '<th>章节</th><th class="num">题数</th><th class="num">满分</th>' +
      '<th class="num">实得</th><th>得分率</th></tr></thead><tbody>';
    list.forEach(function (c) {
      h += '<tr><td class="c-subj">' + (c.chapter || '未分章节') + '</td>' +
        '<td class="num">' + c.questions + '</td>' +
        '<td class="num">' + c.done_full + '</td>' +
        '<td class="num">' + c.got + '</td><td class="mk-rate-cell">';
      if (c.rate === null || c.rate === undefined) {
        h += '<span class="mk-na">还没登分</span>';
      } else {
        var low = c.rate < 60;
        h += '<div class="mk-rate"><span class="mk-bar-in' + (low ? ' low' : '') +
          '" style="width:' + Math.max(2, Math.min(100, c.rate)) + '%"></span></div>' +
          '<span class="mk-rate-n' + (low ? ' low' : '') + '">' + c.rate + '%</span>';
      }
      h += '</td></tr>';
    });
    wrap.innerHTML = h + '</tbody></table>';
  }

  tbl.addEventListener('input', refreshSums);
  refreshSums();

  // 回车 / 上下键在格子里跳，别用鼠标点
  tbl.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' && e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return;
    var i = e.target;
    if (!i.classList || !i.classList.contains('mk-in')) return;
    e.preventDefault();
    var tr = i.closest('tr');
    var ins = Array.prototype.slice.call(tr.querySelectorAll('input.mk-in'));
    var idx = ins.indexOf(i);
    var sib = (e.key === 'ArrowUp') ? tr.previousElementSibling : tr.nextElementSibling;
    if (!sib) return;
    var next = sib.querySelectorAll('input.mk-in')[idx];
    if (next) { next.focus(); next.select(); }
  });

  btn.addEventListener('click', function () {
    btn.disabled = true;
    msg.textContent = '保存中…';
    fetch('/api/marks/save', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ paper_id: pid, rows: collect() })
    }).then(function (r) { return r.json(); }).then(function (d) {
      if (!d.ok) throw new Error(d.error || '保存失败');
      msg.textContent = '✓ 存好了：' + d.students + ' 人';
      renderChapters(d.chapters);
    }).catch(function (err) {
      msg.textContent = '✗ ' + err.message;
    }).then(function () { btn.disabled = false; });
  });
})();
