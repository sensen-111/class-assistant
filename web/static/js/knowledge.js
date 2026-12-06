/* 知识点目录页：导入 + 手加一条 + 树的删除 */
(function () {
  var form = document.getElementById('kform');
  var msg = document.getElementById('kmsg');

  function say(s, bad) {
    if (!msg) return;
    msg.textContent = s;
    msg.className = 'small' + (bad ? ' bad' : '');
  }

  if (form) {
    form.addEventListener('submit', function (e) {
      e.preventDefault();
      var f = document.getElementById('kfile');
      if (!f || !f.files || !f.files.length) {
        say('先选一个文件。', true);
        return;
      }
      var fd = new FormData();
      fd.append('file', f.files[0]);
      fd.append('subject', (document.getElementById('ksubj') || {}).value || '');
      fd.append('grade', (document.getElementById('kgrade') || {}).value || '');
      fd.append('term', (document.getElementById('kterm') || {}).value || '');
      say('正在读…');
      fetch('/api/knowledge/import', { method: 'POST', body: fd })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (!d.ok) {
            say('✗ ' + (d.error || '导入失败'), true);
            return;
          }
          say('✓ 读进来 ' + d.used + ' 行，目录里现在共 ' + d.total + ' 个节点。');
          setTimeout(function () { location.href = '/data?t=know&v=' + Date.now(); }, 600);
        })
        .catch(function (err) { say('✗ ' + err, true); });
    });
  }

  var add = document.getElementById('kadd');
  if (add) {
    add.addEventListener('submit', function (e) {
      e.preventDefault();
      var path = ((document.getElementById('a-path') || {}).value || '').trim();
      if (!path) {
        say('路径不能空着。', true);
        return;
      }
      var parts = path.split('★').map(function (s) { return s.trim(); }).filter(Boolean);
      say('正在加…');
      fetch('/api/knowledge/add', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          subject: (document.getElementById('a-subj') || {}).value || '',
          grade: (document.getElementById('a-grade') || {}).value || '',
          term: (document.getElementById('a-term') || {}).value || '',
          path: parts
        })
      })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (!d.ok) {
            say('✗ ' + (d.error || '没加成'), true);
            return;
          }
          say('✓ 加好了，目录里现在共 ' + d.total + ' 个节点。');
          setTimeout(function () { location.href = '/data?t=know&v=' + Date.now(); }, 500);
        })
        .catch(function (err) { say('✗ ' + err, true); });
    });
  }

  // 删节点：点在 summary 里的按钮不该顺带折叠
  document.addEventListener('click', function (e) {
    var b = e.target.closest ? e.target.closest('.kn-del') : null;
    if (!b) return;
    e.preventDefault();
    e.stopPropagation();
    var trail = (b.getAttribute('data-trail') || '').split('★').map(function (s) { return s.trim(); }).filter(Boolean);
    if (!trail.length) return;
    if (!confirm('删掉「' + trail.join(' / ') + '」？下面的子节点会一起删。')) return;
    fetch('/api/knowledge/delete', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        subject: b.getAttribute('data-subj'),
        zone: b.getAttribute('data-zone'),
        trail: trail
      })
    })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        if (!d.ok) {
          alert(d.error || '没删成');
          return;
        }
        var li = b.closest('.kn-item');
        if (li) li.remove();
      })
      .catch(function (err) { alert(err); });
  });
})();
