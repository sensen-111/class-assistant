/* 试题库：导入页的「解析 → 逐题选难度 → 入库」，以及已有数据页的删除 */
(function () {
  var qs = function (s) { return document.querySelector(s); };
  var qsa = function (s) { return [].slice.call(document.querySelectorAll(s)); };

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  // ---------------- 导入页 ----------------
  var form = qs('#qform');
  if (form) {
    var fileEl = qs('#qfile');
    var picked = qs('#qpicked');
    var box = qs('#qbox');
    var rowsEl = qs('#qrows');
    var titleEl = qs('#qtitle');
    var statusEl = qs('#qstatus');
    var saveEl = qs('#qsaveStatus');
    var allSel = qs('#qall');
    var saveBtn = qs('#qsave');
    var levels = qsa('#qall option').map(function (o) { return o.value; }).filter(Boolean);
    var savedAs = '';

    fileEl.addEventListener('change', function () {
      var n = fileEl.files.length;
      if (!n) {
        picked.textContent = '选择题纲文件，或拍的照片…';
      } else if (n === 1) {
        picked.textContent = fileEl.files[0].name;
      } else {
        picked.textContent = n + ' 个文件';
      }
    });

    function renderRows(list) {
      rowsEl.innerHTML = list.map(function (q) {
        var opts = ['<option value="">未分级</option>'].concat(levels.map(function (l) {
          return '<option value="' + esc(l) + '"' + (q.level === l ? ' selected' : '') + '>' + esc(l) + '</option>';
        })).join('');
        return '<tr data-i="' + q.i + '">'
          + '<td class="c-idx">' + esc(q.no) + '</td>'
          + '<td class="c-tag">' + esc(q.qtype) + '</td>'
          + '<td class="c-num">' + (q.score ? esc(q.score) + ' 分' : '—') + '</td>'
          + '<td>' + esc(q.summary) + '</td>'
          + '<td class="c-act"><select class="q-lv">' + opts + '</select></td>'
          + '</tr>';
      }).join('');
    }

    allSel.addEventListener('change', function () {
      var v = allSel.value;
      if (!v) return;
      qsa('.q-lv').forEach(function (s) { s.value = v; });
      allSel.value = '';
    });

    form.addEventListener('submit', function (e) {
      e.preventDefault();
      if (!fileEl.files.length) {
        statusEl.textContent = '先选一个文件（题纲，或者拍的照片）。';
        return;
      }
      var fs = [].slice.call(fileEl.files);
      var isImg = function (f) { return /\.(png|jpe?g|webp|gif)$/i.test(f.name); };
      var imgs = fs.filter(isImg);
      if (imgs.length && imgs.length !== fs.length) {
        statusEl.textContent = '一次只传一类：要么题纲文件，要么图片。';
        return;
      }
      var byImg = imgs.length > 0;
      var fd = new FormData();
      if (byImg) {
        imgs.forEach(function (f) { fd.append('files', f); });
        statusEl.textContent = '正在让 AI 读图（' + imgs.length + ' 张，可能要等十几秒）…';
      } else {
        fd.append('file', fs[0]);
        statusEl.textContent = '正在读…';
      }
      saveEl.textContent = '';
      fetch(byImg ? '/api/questions/ocr' : '/api/questions/preview', { method: 'POST', body: fd })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (!d.ok) {
            statusEl.textContent = '✗ ' + (d.error || '读不出来');
            box.hidden = true;
            return;
          }
          savedAs = d.saved_as;
          titleEl.textContent = ' · ' + d.paper.title + '（' + d.paper.count + ' 道）';
          renderRows(d.questions);
          box.hidden = false;
          var extra = '';
          if (d.notes && d.notes.length) {
            extra = ' 有 ' + d.notes.length + ' 张没读出来：' + d.notes.slice(0, 3).join('；');
          }
          statusEl.textContent = (byImg ? '✓ 认出 ' : '✓ 读到 ') + d.paper.count
            + ' 道题，往下核对一下难度。' + extra;
          if (!qs('#qSubject').value && d.paper.subject) qs('#qSubject').value = d.paper.subject;
          if (!qs('#qGrade').value && d.paper.grade) qs('#qGrade').value = d.paper.grade;
          box.scrollIntoView({ behavior: 'smooth', block: 'start' });
        })
        .catch(function (err) {
          statusEl.textContent = '✗ 网络或服务出了问题：' + err;
        });
    });

    saveBtn.addEventListener('click', function () {
      if (!savedAs) {
        saveEl.textContent = '先把文件读进来。';
        return;
      }
      var lv = qsa('.q-lv').map(function (s) { return s.value; });
      var missing = lv.filter(function (v) { return !v; }).length;
      if (missing) {
        saveEl.textContent = '还有 ' + missing + ' 道没选难度 —— 用上面的「全部设成」一次填也行。';
        return;
      }
      saveBtn.disabled = true;
      saveEl.textContent = '正在入库…';
      fetch('/api/questions/save', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          saved_as: savedAs,
          levels: lv,
          subject: qs('#qSubject').value.trim(),
          grade: qs('#qGrade').value.trim(),
          term: qs('#qTerm').value.trim(),
          chapter: qs('#qChapter').value.trim()
        })
      }).then(function (r) { return r.json(); }).then(function (d) {
        saveBtn.disabled = false;
        if (!d.ok) {
          saveEl.textContent = '✗ ' + (d.error || '入库失败');
          return;
        }
        saveEl.innerHTML = '✓ 入库 ' + d.added + ' 道，题库现在共 ' + d.total
          + ' 道。<a href="/data?t=quiz">去试题库看看 →</a>';
        box.hidden = true;
        form.reset();
        picked.textContent = '选择题纲文件…';
      }).catch(function (err) {
        saveBtn.disabled = false;
        saveEl.textContent = '✗ 网络或服务出了问题：' + err;
      });
    });
  }

  // ---------------- 导入页：手动录一道 ----------------
  var newBtn = qs('#qnew');
  if (newBtn) {
    var newStatus = qs('#qnewStatus');
    var lines = function (s) {
      return s.split('\n').map(function (x) { return x.trim(); }).filter(Boolean);
    };
    newBtn.addEventListener('click', function () {
      var stem = qs('#nStem').value.trim();
      var opts = lines(qs('#nOptions').value);
      if (!stem && !opts.length) {
        newStatus.textContent = '题干是空的 —— 至少写一句。';
        return;
      }
      newBtn.disabled = true;
      newStatus.textContent = '正在存…';
      fetch('/api/questions/new', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          qtype: qs('#nType').value,
          level: qs('#nLevel').value,
          score: qs('#nScore').value,
          subject: qs('#nSubject').value.trim(),
          chapter: qs('#nChapter').value.trim(),
          stem: stem,
          options: opts,
          subs: lines(qs('#nSubs').value),
          answer: qs('#nAnswer').value.trim(),
          analysis: lines(qs('#nAnalysis').value),
          knowledge: qs('#nKnowledge').value.split(/[、,，]/).map(function (x) { return x.trim(); }).filter(Boolean)
        })
      }).then(function (r) { return r.json(); }).then(function (d) {
        newBtn.disabled = false;
        if (!d.ok) {
          newStatus.textContent = '✗ ' + (d.error || '存不了这道题');
          return;
        }
        newStatus.innerHTML = '✓ 存进去了（题库现在 ' + d.total
          + ' 道）。<a href="/data?t=quiz">去题库看 →</a>';
        ['#nStem', '#nOptions', '#nSubs', '#nAnswer', '#nAnalysis', '#nKnowledge', '#nScore']
          .forEach(function (s) { qs(s).value = ''; });
      }).catch(function (err) {
        newBtn.disabled = false;
        newStatus.textContent = '✗ 网络或服务出了问题：' + err;
      });
    });
  }

  // ---------------- 已有数据页：删题 ----------------
  qsa('.q-del').forEach(function (btn) {
    btn.addEventListener('click', function () {
      if (!confirm('删掉这一道？删了就没了。')) return;
      btn.disabled = true;
      fetch('/api/questions/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ id: btn.getAttribute('data-id') })
      }).then(function (r) { return r.json(); }).then(function (d) {
        if (!d.ok) {
          btn.disabled = false;
          alert(d.error || '删不了这一道');
          return;
        }
        var tr = btn.closest('tr');
        if (tr) tr.parentNode.removeChild(tr);
      }).catch(function () { btn.disabled = false; });
    });
  });
})();


// 点一下改章节：变成输入框（带 datalist 建议），回车存、Esc 取消
function bindChapterEdit() {
  document.querySelectorAll('.q-edit-ch').forEach(el => {
    el.addEventListener('click', () => {
      if (el.dataset.editing) return;
      el.dataset.editing = '1';
      const old = el.textContent.trim() === '未填' ? '' : el.textContent.trim();
      const inp = document.createElement('input');
      inp.className = 'q-ch-in';
      inp.setAttribute('list', 'chList');
      inp.setAttribute('placeholder', '选一章或直接打字');
      inp.value = old;
      el.textContent = '';
      el.appendChild(inp);
      inp.focus();
      inp.select();

      const done = async (save) => {
        if (!el.dataset.editing) return;
        delete el.dataset.editing;
        const v = (inp.value || '').trim();
        el.textContent = (save ? v : old) || '未填';
        el.classList.toggle('empty', !(save ? v : old));
        if (!save || v === old) return;
        try {
          const r = await fetch('/api/questions/update', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ id: el.dataset.id, field: 'chapter', value: v })
          });
          const j = await r.json();
          if (!j.ok) throw new Error(j.error || '没保存上');
        } catch (e) {
          el.textContent = old || '未填';
          el.classList.toggle('empty', !old);
          alert(e.message || '没保存上');
        }
      };

      inp.addEventListener('keydown', e => {
        if (e.key === 'Enter') { e.preventDefault(); done(true); }
        else if (e.key === 'Escape') { e.preventDefault(); done(false); }
      });
      inp.addEventListener('blur', () => done(true));
    });
  });
}

if (document.readyState !== 'loading') bindChapterEdit();
else document.addEventListener('DOMContentLoaded', bindChapterEdit);

/* ===== 难度 / 题型：点一下就改 ===== */
const Q_LEVELS = ['基础', '中档', '难', '未分级'];
const Q_TYPES = ['选择题', '填空题', '计算题', '实验题', '简答/论述', '其他'];

function bindEnumEdit(sel, field, options) {
  document.querySelectorAll(sel).forEach(function (el) {
    el.addEventListener('click', function () {
      if (el.dataset.editing) return;
      el.dataset.editing = '1';
      const qid = el.getAttribute('data-id');
      const cur = el.getAttribute('data-val') || el.textContent.trim();
      const oldHTML = el.innerHTML;
      const s = document.createElement('select');
      s.className = 'q-enum-in';
      options.forEach(function (o) {
        const op = document.createElement('option');
        op.value = o; op.textContent = o;
        if (o === cur) op.selected = true;
        s.appendChild(op);
      });
      el.innerHTML = '';
      el.appendChild(s);
      s.focus();
      let done = false;
      function restore() {
        el.innerHTML = oldHTML;
        el.removeAttribute('data-editing');
      }
      function save() {
        if (done) return;
        done = true;
        const v = s.value;
        if (v === cur) { restore(); return; }
        try { sessionStorage.setItem('qscroll', String(window.scrollY)); } catch (e) {}
        fetch('/api/questions/update', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ id: qid, field: field, value: v })
        }).then(function (r) { return r.json(); }).then(function (d) {
          if (!d.ok) throw new Error(d.error || '保存失败');
          location.reload();   // 胶囊颜色和顶上的统计行都要跟着变
        }).catch(function (err) {
          restore();
          alert('没存上：' + err.message);
        });
      }
      s.addEventListener('change', save);
      s.addEventListener('blur', function () { setTimeout(save, 120); });
      s.addEventListener('keydown', function (ev) {
        if (ev.key === 'Escape') { done = true; restore(); }
      });
    });
  });
}

if (document.getElementById('qlist')) {
  bindEnumEdit('.q-edit-enum[data-field="level"]', 'level', Q_LEVELS);
  bindEnumEdit('.q-edit-enum[data-field="qtype"]', 'qtype', Q_TYPES);
  try {
    const y = sessionStorage.getItem('qscroll');
    if (y) { window.scrollTo(0, +y); sessionStorage.removeItem('qscroll'); }
  } catch (e) {}
}