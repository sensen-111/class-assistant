// 已有数据页（M7）：勾场次、调顺序、生成报告。
// 数据来源是成绩库（/api/history），生成走 /api/run-db（后端把选中的场次导成表再跑）。

let examNames = [];
let examChecked = [];

const examList = document.getElementById('examList');
const examWarn = document.getElementById('examWarn');
const emptyBox = document.getElementById('empty');
const runBox = document.getElementById('runbox');
const runBtn = document.getElementById('run');
const runStatus = document.getElementById('runstatus');
const filesBox = document.getElementById('files');
const logBox = document.getElementById('log');
const summaryBox = document.getElementById('runSummary');

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
}

function paintExams() {
  examList.innerHTML = examNames.map((name, i) =>
    '<div class="exam-item" data-i="' + i + '">' +
      '<input type="checkbox" data-i="' + i + '"' + (examChecked[i] ? ' checked' : '') + '>' +
      '<span class="exam-name">' + esc(name) + '</span>' +
      '<span class="exam-move">' +
        '<button type="button" class="mv" data-mv="' + i + '" data-d="-1"' +
          (i === 0 ? ' disabled' : '') + ' title="往前移">↑</button>' +
        '<button type="button" class="mv" data-mv="' + i + '" data-d="1"' +
          (i === examNames.length - 1 ? ' disabled' : '') + ' title="往后移">↓</button>' +
      '</span>' +
      '<button type="button" class="exam-del" data-del="' + i + '" title="从成绩库删掉">删除</button>' +
    '</div>').join('');
}

// 右键改名：把名字就地变成输入框，回车存、Esc 取消、点别处也算存
function startRename(item, i) {
  const nameSpan = item.querySelector('.exam-name');
  if (!nameSpan || item.querySelector('.rename-input')) return;
  const old = examNames[i];
  const inp = document.createElement('input');
  inp.className = 'rename-input';
  inp.value = old;
  inp.maxLength = 30;
  nameSpan.replaceWith(inp);
  inp.focus();
  inp.select();

  let done = false;
  const finish = async (save) => {
    if (done) return;
    done = true;
    const nv = (inp.value || '').trim();
    if (!save || !nv || nv === old) { paintExams(); return; }
    try {
      const r = await fetch('/api/rename-exam', {
        method: 'POST',
        headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({old: old, new: nv})
      });
      const d = await r.json();
      if (d && d.ok) {
        examNames[i] = nv;
        paintExams();
      } else {
        alert((d && d.error) || '改名失败');
        paintExams();
      }
    } catch (e) {
      alert('改名请求失败：' + e);
      paintExams();
    }
  };

  inp.addEventListener('keydown', (ev) => {
    if (ev.key === 'Enter') { ev.preventDefault(); finish(true); }
    if (ev.key === 'Escape') { ev.preventDefault(); finish(false); }
  });
  inp.addEventListener('blur', () => finish(true));
}

examList.addEventListener('contextmenu', (ev) => {
  const item = ev.target.closest ? ev.target.closest('.exam-item') : null;
  if (!item) return;
  ev.preventDefault();
  const i = Number(item.dataset.i);
  if (Number.isNaN(i)) return;
  startRename(item, i);
});

function selected() {
  return examNames.filter((_, i) => examChecked[i]);
}

// 生成结果摘要：读了哪几场 / 多少人 / 满分 / 缺考
function renderRunSummary(summary) {
  const exams = (summary && Array.isArray(summary.考试))
    ? summary.考试.map(s => String(s == null ? '' : s).trim()).filter(Boolean)
    : [];
  if (!summary || !exams.length) {
    summaryBox.innerHTML = '';
    summaryBox.hidden = true;
    return;
  }
  const chips = ['<span class="chip">读了 ' + exams.length + ' 场：' + exams.map(esc).join('、') + '</span>'];
  if (summary.人数 != null) chips.push('<span class="chip">' + esc(summary.人数) + ' 名学生</span>');
  if (summary.满分 != null) chips.push('<span class="chip">满分 ' + esc(summary.满分) + '</span>');
  if (summary.缺考记录数 != null) chips.push('<span class="chip">缺考 ' + esc(summary.缺考记录数) + ' 条</span>');
  let html = '<div class="chips">' + chips.join('') + '</div>';
  const skipped = Array.isArray(summary.跳过)
    ? summary.跳过.map(s => String(s == null ? '' : s).trim()).filter(Boolean)
    : [];
  if (skipped.length) {
    const why = summary.跳过原因 === '上限'
      ? '这次只算了最近 4 场，另外 ' + skipped.length + ' 场没进报告：'
      : '你自己取消了 ' + skipped.length + ' 场，没进报告：';
    html += '<p class="skip-note">' + why + skipped.map(esc).join('、') + '</p>';
  }
  summaryBox.innerHTML = html;
  summaryBox.hidden = false;
}

async function load() {
  try {
    const res = await fetch('/api/history');
    const data = await res.json();
    if (!data || !data.ok) return;
    examNames = (data.exams || [])
      .map(e => String(e.name == null ? '' : e.name).trim())
      .filter(Boolean);
    examChecked = examNames.map(() => true);
    paintExams();
    emptyBox.hidden = examNames.length > 0;
    runBox.hidden = examNames.length === 0;
  } catch (e) {
    // 接口异常时不拿红字吓人，保持空状态
  }
}

// ↑↓ 调顺序：名字和勾选状态一起换
examList.addEventListener('click', (ev) => {
  const mv = ev.target.closest ? ev.target.closest('button.mv') : null;
  if (mv) {
    ev.preventDefault();
    const i = Number(mv.dataset.mv), d = Number(mv.dataset.d), j = i + d;
    if (j < 0 || j >= examNames.length) return;
    const nm = examNames[i]; examNames[i] = examNames[j]; examNames[j] = nm;
    const ck = examChecked[i]; examChecked[i] = examChecked[j]; examChecked[j] = ck;
    paintExams();
    return;
  }
  const del = ev.target.closest ? ev.target.closest('button.exam-del') : null;
  if (!del) return;
  ev.preventDefault();
  const i = Number(del.dataset.del);
  const name = examNames[i];
  if (name == null) return;
  if (!confirm('确定删掉「' + name + '」这一场吗？删了库里就没有了，不能撤回。')) return;
  del.disabled = true;
  fetch('/api/delete-exam', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name: name})
  }).then(r => r.json()).then(data => {
    if (data && data.ok) {
      examNames.splice(i, 1);
      examChecked.splice(i, 1);
      paintExams();
      emptyBox.hidden = examNames.length > 0;
      runBox.hidden = examNames.length === 0;
    } else {
      alert(((data && data.errors) || ['删除失败']).join('；'));
      del.disabled = false;
    }
  }).catch(e => {
    alert('删除请求失败：' + e);
    del.disabled = false;
  });
});

// 至少留一场
examList.addEventListener('change', (ev) => {
  const el = ev.target;
  if (!el.matches || !el.matches('input[type="checkbox"]')) return;
  const i = Number(el.dataset.i);
  if (!Number.isNaN(i)) examChecked[i] = el.checked;
  if (!examList.querySelector('input[type="checkbox"]:checked')) {
    el.checked = true;
    if (!Number.isNaN(i)) examChecked[i] = true;
    examWarn.hidden = false;
  } else {
    examWarn.hidden = true;
  }
});

runBtn.addEventListener('click', async () => {
  const pick = selected();
  if (!pick.length) {
    runStatus.textContent = '✗ 先勾一场';
    return;
  }
  runBtn.disabled = true;
  runBtn.textContent = '生成中…';
  runStatus.textContent = '正在跑：计算 → 三份产物，大约几秒。';
  summaryBox.hidden = true;
  filesBox.innerHTML = '';
  logBox.hidden = true;
  try {
    const res = await fetch('/api/run-db', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({exams: pick})
    });
    const data = await res.json();
    if (data.ok) {
      runStatus.textContent = '✓ 生成完成，用时 ' + data.elapsed + ' 秒';
      renderRunSummary(data.summary);
      const cta = data.run_id
        ? '<p class="print-cta"><a class="btn-line" href="/print/' + esc(data.run_id) +
          '">打印预览</a><span class="muted">在浏览器里可以直接存成 PDF</span></p>'
        : '';
      filesBox.innerHTML =
        '<ul class="downloads">' + data.files.map(f =>
          '<li><a href="' + esc(f.url) + '">' + esc(f.name) + '</a>' +
          '<span class="muted">' + f.size_kb + ' KB</span></li>').join('') + '</ul>' + cta;
    } else {
      runStatus.textContent = '✗ ' + (data.errors || ['生成失败']).join('；');
      if (data.log) {
        logBox.hidden = false;
        logBox.textContent = data.log;
      }
    }
  } catch (e) {
    runStatus.textContent = '✗ 请求失败：' + e;
  } finally {
    runBtn.disabled = false;
    runBtn.textContent = '开始生成';
  }
});

load();
