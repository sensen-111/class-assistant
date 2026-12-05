// 导入成绩页（M7）：上传 → 体检 → 入库。
// 生成报告的活儿挪到「已有数据」页，这里只负责把表存进成绩库。

let lastCheck = null;

const fileInput = document.getElementById('file');
const picked = document.getElementById('picked');
const pickedList = document.getElementById('pickedList');
const fileSummary = document.getElementById('fileSummary');
const form = document.getElementById('form');
const resultBox = document.getElementById('result');
const submitBtn = document.getElementById('submit');
const existingBox = document.getElementById('existing');
const saveBox = document.getElementById('saveBox');
const saveBtn = document.getElementById('save');
const saveStatus = document.getElementById('saveStatus');
const saveResult = document.getElementById('saveResult');

// 同名场次：renameMap = {旧名: 新名}，overwriteMap = {旧名: true}
let renameMap = {};
let overwriteMap = {};

function esc(s) {
  return String(s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
}

// 已选清单：1 个显示文件名，多个显示「已选 N 个文件」+ 逐行清单
// keepList：从清单里移除后剩 1 个时仍保留清单，否则没法把最后一个也移除掉
function refreshPicked(keepList) {
  const n = fileInput.files.length;
  if (!n) {
    picked.textContent = '选择文件…';
    pickedList.innerHTML = '';
    pickedList.hidden = true;
    return;
  }
  picked.textContent = n === 1 ? fileInput.files[0].name : '已选 ' + n + ' 个文件';
  if (n < 2 && !keepList) {
    pickedList.innerHTML = '';
    pickedList.hidden = true;
    return;
  }
  pickedList.innerHTML = Array.from(fileInput.files).map((f, i) =>
    '<div class="picked-item">' +
      '<span class="picked-name">' + esc(f.name) + '</span>' +
      '<button type="button" class="picked-x" data-i="' + i + '" title="移除">×</button>' +
    '</div>').join('');
  pickedList.hidden = false;
}

function removeFileAt(idx) {
  const dt = new DataTransfer();
  Array.from(fileInput.files).forEach((f, i) => {
    if (i !== idx) dt.items.add(f);
  });
  fileInput.files = dt.files;
  refreshPicked(true);
}

fileInput.addEventListener('change', () => refreshPicked());

pickedList.addEventListener('click', (ev) => {
  const btn = ev.target.closest ? ev.target.closest('.picked-x') : null;
  if (!btn) return;
  ev.preventDefault();
  removeFileAt(Number(btn.getAttribute('data-i')));
});

// 同名场次核对：库里已有同名场次时告诉老师「覆盖」还是「可能不是同一场，改个名」
function renderExisting(list) {
  existingBox.innerHTML = '';
  if (!list.length) {
    existingBox.hidden = true;
    return;
  }
  list.forEach(it => {
    const wrap = document.createElement('div');
    wrap.className = 'existing-item ' + (it.status === 'diff' ? 'existing-diff' : 'existing-same');
    if (it.status === 'same') {
      wrap.textContent = '✓ 库里已有「' + it.name + '」这一场，' + it.db_rows +
        ' 个人的分数与这次一致 —— 存进去会以这次的表为准覆盖它。';
      existingBox.appendChild(wrap);
      return;
    }
    const p = document.createElement('p');
    p.textContent = '⚠ 库里已有「' + it.name + '」这一场，但内容对不上（库里 ' + it.db_rows +
      ' 人 / 这次 ' + it.upload_rows + ' 人，' + it.diff_cells +
      ' 处分数不同）。请选一个再存：';
    wrap.appendChild(p);

    const say = document.createElement('span');
    say.className = 'rename-say';

    const row = document.createElement('div');
    row.className = 'rename-row';
    const btnOver = document.createElement('button');
    btnOver.type = 'button';
    btnOver.className = 'mini';
    btnOver.textContent = '覆盖库里那场';
    const btnName = document.createElement('button');
    btnName.type = 'button';
    btnName.className = 'mini';
    btnName.textContent = '换个名字';
    row.appendChild(btnOver);
    row.appendChild(btnName);
    wrap.appendChild(row);

    // 改名用的输入行，点了「换个名字」才露出来
    const nameRow = document.createElement('div');
    nameRow.className = 'rename-row';
    nameRow.hidden = true;
    const inp = document.createElement('input');
    inp.type = 'text';
    inp.maxLength = 40;
    inp.placeholder = '例如「期中（补考）」';
    inp.value = renameMap[it.name] || '';
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = '用这个名字';
    nameRow.appendChild(inp);
    nameRow.appendChild(btn);
    wrap.appendChild(nameRow);
    wrap.appendChild(say);

    btnOver.addEventListener('click', () => {
      delete renameMap[it.name];
      delete overwriteMap[it.name];
      overwriteMap[it.name] = true;
      nameRow.hidden = true;
      btnOver.classList.add('on');
      btnName.classList.remove('on');
      say.className = 'rename-say rename-ok';
      say.textContent = '✓ 会用这次的表覆盖库里的「' + it.name + '」';
    });
    btnName.addEventListener('click', () => {
      delete overwriteMap[it.name];
      if (!(renameMap[it.name])) say.textContent = '';
      nameRow.hidden = false;
      btnName.classList.add('on');
      btnOver.classList.remove('on');
      inp.focus();
    });
    btn.addEventListener('click', () => {
      const val = inp.value.trim();
      if (!val) {
        say.className = 'rename-say rename-bad';
        say.textContent = '先填个名字';
        return;
      }
      if (val === it.name) {
        say.className = 'rename-say rename-bad';
        say.textContent = '和原来的名字一样，等于没改';
        return;
      }
      delete overwriteMap[it.name];
      renameMap[it.name] = val;
      say.className = 'rename-say rename-ok';
      say.textContent = '✓ 存进去会记成「' + val + '」，库里的「' + it.name + '」保留';
    });

    if (overwriteMap[it.name]) {
      btnOver.classList.add('on');
      say.className = 'rename-say rename-ok';
      say.textContent = '✓ 会用这次的表覆盖库里的「' + it.name + '」';
    } else if (renameMap[it.name]) {
      btnName.classList.add('on');
      nameRow.hidden = false;
      say.className = 'rename-say rename-ok';
      say.textContent = '✓ 存进去会记成「' + renameMap[it.name] + '」，库里的「' + it.name + '」保留';
    }
    existingBox.appendChild(wrap);
  });
  existingBox.hidden = false;
}

function render(data) {
  const ok = data.ok && !(data.errors && data.errors.length);
  document.getElementById('verdict').innerHTML =
    ok ? '<p class="good">✓ 这份表能读，可以往下走了。</p>'
       : '<p class="bad">✗ 这份表有问题，先按下面改一下。</p>';

  // 多文件体检：count > 1 才显示「这次读了 N 个文件」；单文件保持原样
  const fileList = data.files || [];
  const cnt = Number(data.count || fileList.length || 0);
  if (cnt > 1) {
    fileSummary.innerHTML =
      '<p class="multi-head">这次读了 ' + cnt + ' 个文件</p>' +
      fileList.map(f => {
        const fok = f.ok && !(f.errors && f.errors.length);
        const ferrs = f.errors || [];
        return '<div class="multi-file">' +
          '<span class="multi-name">' + esc(f.name) + '</span>' +
          '<span class="multi-size">' + esc(f.size_kb) + ' KB</span>' +
          '<span class="' + (fok ? 'multi-ok' : 'multi-bad') + '">' + (fok ? '✓' : '✗') + '</span>' +
        '</div>' +
        (ferrs.length
          ? '<ul class="bad-list">' + ferrs.map(e => '<li>' + esc(e) + '</li>').join('') + '</ul>'
          : '');
      }).join('');
    fileSummary.hidden = false;
  } else {
    fileSummary.innerHTML = '';
    fileSummary.hidden = true;
  }

  const errs = data.errors || [];
  document.getElementById('errors').innerHTML = errs.length
    ? '<ul class="bad-list">' + errs.map(e => '<li>' + esc(e) + '</li>').join('') + '</ul>' : '';

  const warns = data.warnings || [];
  document.getElementById('warnings').innerHTML = warns.length
    ? '<h3>要留意</h3><ul class="warn-list">' + warns.map(w => '<li>' + esc(w) + '</li>').join('') + '</ul>' : '';

  const info = data.info || {};
  const rows = Object.keys(info).map(k => '<tr><th>' + esc(k) + '</th><td>' + esc(info[k]) + '</td></tr>');
  if (data.size_kb) rows.unshift('<tr><th>文件大小</th><td>' + data.size_kb + ' KB</td></tr>');
  document.getElementById('info').innerHTML = rows.length ? '<table>' + rows.join('') + '</table>' : '';

  renderExisting(data.existing || []);

  resultBox.hidden = false;
  resultBox.scrollIntoView({behavior: 'smooth', block: 'start'});

  lastCheck = ok ? data : null;
  saveBox.hidden = !ok;
  if (ok) {
    saveStatus.textContent = '';
    saveResult.innerHTML = '';
    saveResult.hidden = true;
  }
}

saveBtn.addEventListener('click', async () => {
  if (!lastCheck) return;
  // 库里已有同名但内容不同：必须选「覆盖」或「换个名字」，不选不放行
  const undecided = (lastCheck.existing || [])
    .filter(it => it.status === 'diff' && !renameMap[it.name] && !overwriteMap[it.name])
    .map(it => it.name);
  if (undecided.length) {
    saveStatus.textContent = '✗ 「' + undecided.join('、') +
      '」库里已有但内容不同，先在上面选「覆盖库里那场」或「换个名字」。';
    existingBox.scrollIntoView({behavior: 'smooth', block: 'center'});
    return;
  }
  saveBtn.disabled = true;
  saveBtn.textContent = '存着…';
  saveStatus.textContent = '正在存进成绩库…';
  saveResult.hidden = true;
  try {
    const body = {saved_as: lastCheck.saved_as};
    if (Object.keys(renameMap).length) body.rename = renameMap;
    if (Object.keys(overwriteMap).length) body.confirm_overwrite = Object.keys(overwriteMap);
    const res = await fetch('/api/import', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(body)
    });
    const data = await res.json();
    if (data && data.ok) {
      const added = (data.added || []);
      const all = (data.all || []);
      saveStatus.textContent = added.length
        ? '✓ 存好了：' + added.join('、') + '（库里现在共 ' + all.length + ' 场）'
        : '✓ 存好了（这几场原本就在库里，分数按这次的表更新）';
      saveResult.innerHTML = '<p class="good">下一步去「已有数据」勾场次、调顺序、生成报告：' +
        '<a href="/data">已有数据 →</a></p>';
      saveResult.hidden = false;
      // 存完清空选择，避免重复点
      const dt = new DataTransfer();
      fileInput.files = dt.files;
      refreshPicked();
    } else {
      saveStatus.textContent = '✗ ' + ((data && data.errors) || ['存入失败']).join('；');
    }
  } catch (e) {
    saveStatus.textContent = '✗ 请求失败：' + e;
  } finally {
    saveBtn.disabled = false;
    saveBtn.textContent = '存进成绩库';
  }
});

form.addEventListener('submit', async (ev) => {
  ev.preventDefault();
  if (!fileInput.files.length) return;
  submitBtn.disabled = true;
  submitBtn.textContent = '检查中…';
  try {
    const fd = new FormData();
    for (const f of fileInput.files) fd.append('files', f);
    const res = await fetch('/api/check', {method: 'POST', body: fd});
    render(await res.json());
  } catch (e) {
    render({ok: false, errors: ['请求失败：' + e]});
  } finally {
    submitBtn.disabled = false;
    submitBtn.textContent = '提交';
  }
});
