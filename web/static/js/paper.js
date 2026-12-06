/* 组卷：左选右排 */
(function () {
  const list = document.getElementById('ppList');
  if (!list) return;                       // 题库为空时页面上没有这几块

  const picked = document.getElementById('ppPicked');
  const stat = document.getElementById('ppStat');
  const pickEmpty = document.getElementById('ppPickEmpty');
  const kw = document.getElementById('ppKw');
  const subjSel = document.getElementById('ppSubj');
  const levelSel = document.getElementById('ppLevel');
  const emptyTip = document.getElementById('ppEmpty');
  const btn = document.getElementById('ppBuild');
  const msg = document.getElementById('ppMsg');

  const sel = [];   // 已选：{id, sum, type, score}

  function fmt(n) {
    return Math.round(n * 10) / 10;
  }

  function totalScore() {
    return sel.reduce(function (a, q) { return a + (Number(q.score) || 0); }, 0);
  }

  function findItem(id) {
    return list.querySelector('.pp-item[data-id="' + id + '"]');
  }

  function renderPicked() {
    picked.innerHTML = '';
    sel.forEach(function (q, i) {
      const li = document.createElement('li');
      li.className = 'pp-picked-row';
      li.innerHTML =
        '<span class="pp-no">' + (i + 1) + '</span>' +
        '<span class="pp-ptxt">' + q.sum + '</span>' +
        '<span class="pp-pmeta">' + fmt(q.score) + ' 分</span>' +
        '<button type="button" class="mini pp-up" data-i="' + i + '" title="上移">↑</button>' +
        '<button type="button" class="mini pp-down" data-i="' + i + '" title="下移">↓</button>' +
        '<button type="button" class="mini pp-drop" data-i="' + i + '" title="不要这道">×</button>';
      picked.appendChild(li);
    });
    pickEmpty.hidden = sel.length > 0;
    stat.textContent = sel.length
      ? sel.length + ' 题 · 满分 ' + fmt(totalScore()) + ' 分'
      : '还没选题';
  }

  function refresh() {
    // 让左侧勾选和 sel 保持一致
    list.querySelectorAll('.pp-ck').forEach(function (ck) {
      ck.checked = sel.some(function (q) { return q.id === ck.value; });
    });
    renderPicked();
    const mx = document.getElementById('ppMaxNote');
    if (mx) mx.textContent = '';
  }

  list.addEventListener('change', function (e) {
    const ck = e.target.closest('.pp-ck');
    if (!ck) return;
    const li = ck.closest('.pp-item');
    const id = li.getAttribute('data-id');
    if (ck.checked) {
      if (!sel.some(function (q) { return q.id === id; })) {
        sel.push({
          id: id,
          sum: li.getAttribute('data-sum'),
          type: li.getAttribute('data-type'),
          score: Number(li.getAttribute('data-score')) || 0
        });
      }
    } else {
      const i = sel.findIndex(function (q) { return q.id === id; });
      if (i >= 0) sel.splice(i, 1);
    }
    renderPicked();
    msg.textContent = '';
  });

  picked.addEventListener('click', function (e) {
    const t = e.target;
    const i = Number(t.getAttribute('data-i'));
    if (isNaN(i)) return;
    if (t.classList.contains('pp-up') && i > 0) {
      const tmp = sel[i - 1]; sel[i - 1] = sel[i]; sel[i] = tmp;
    } else if (t.classList.contains('pp-down') && i < sel.length - 1) {
      const tmp = sel[i + 1]; sel[i + 1] = sel[i]; sel[i] = tmp;
    } else if (t.classList.contains('pp-drop')) {
      sel.splice(i, 1);
    } else {
      return;
    }
    refresh();
  });

  function applyFilter() {
    const k = (kw.value || '').trim().toLowerCase();
    const s = subjSel.value;
    const l = levelSel.value;
    let shown = 0;
    list.querySelectorAll('.pp-item').forEach(function (li) {
      const okKw = !k || (li.getAttribute('data-kw') || '').indexOf(k) >= 0;
      const okS = !s || li.getAttribute('data-subj') === s;
      const okL = !l || li.getAttribute('data-level') === l;
      const on = okKw && okS && okL;
      li.hidden = !on;
      if (on) shown++;
    });
    emptyTip.hidden = shown > 0;
  }

  kw.addEventListener('input', applyFilter);
  subjSel.addEventListener('change', applyFilter);
  levelSel.addEventListener('change', applyFilter);

  btn.addEventListener('click', function () {
    if (!sel.length) {
      msg.textContent = '先勾几道题。';
      return;
    }
    btn.disabled = true;
    const old = btn.textContent;
    btn.textContent = '生成中…';
    msg.textContent = '';
    const body = {
      ids: sel.map(function (q) { return q.id; }),
      title: document.getElementById('ppTitle').value.trim(),
      subtitle: document.getElementById('ppSub').value.trim(),
      hint: document.getElementById('ppHint').value.trim()
    };
    fetch('/api/paper/build', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body)
    })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok) throw new Error(d.error || '生成失败');
        msg.innerHTML = '✓ 出好了：' + d.n + ' 题 · 满分 ' + fmt(d.total) + ' 分 —— ' +
          '<a href="' + d.url + '">下载 ' + d.name + '</a>';
      })
      .catch(function (e) {
        msg.textContent = '✗ ' + e.message;
      })
      .then(function () {
        btn.disabled = false;
        btn.textContent = old;
      });
  });

  renderPicked();
})();
