let lastCheck = null;

    const fileInput = document.getElementById('file');
    const picked = document.getElementById('picked');
    const pickedList = document.getElementById('pickedList');
    const fileSummary = document.getElementById('fileSummary');
    const form = document.getElementById('form');
    const resultBox = document.getElementById('result');
    const submitBtn = document.getElementById('submit');
    const examBox = document.getElementById('examBox');
    const examList = document.getElementById('examList');
    const examWarn = document.getElementById('examWarn');
    let uploadNames = [];   // 本次上传里识别到的场次（只来自体检结果）
    let examNames = [];     // 「要分析哪几场」的列表 = 上传场次 + 勾上的往期，可混合排序
    let examChecked = [];
    // 往期成绩：pastInfo 是 /api/history 的原始条目，pastNames/pastChecked 等长
    let pastInfo = [];
    let pastNames = [];
    let pastChecked = [];

    function esc(s) {
      return String(s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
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

    // 单个移除：用 DataTransfer 重建 fileInput.files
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

    // 生成结果页的 summary：没有 / 为空 / 考试为空 → 整块保持 hidden，页面和 M1~M3 一模一样
    function renderRunSummary(summary) {
      const box = document.getElementById('runSummary');
      if (!box) return;
      const exams = (summary && Array.isArray(summary.考试))
        ? summary.考试.map(s => String(s == null ? '' : s).trim()).filter(Boolean)
        : [];
      if (!summary || !exams.length) {
        box.innerHTML = '';
        box.hidden = true;
        return;
      }
      const chips = ['<span class="chip">读了 ' + exams.length + ' 场：' + exams.map(esc).join('、') + '</span>'];
      // 缺字段不显示；0 条缺考要显示出来（表示「这次没人缺考」，不是没这项信息）
      if (summary.人数 != null) chips.push('<span class="chip">' + esc(summary.人数) + ' 名学生</span>');
      if (summary.满分 != null) chips.push('<span class="chip">满分 ' + esc(summary.满分) + '</span>');
      if (summary.缺考记录数 != null) chips.push('<span class="chip">缺考 ' + esc(summary.缺考记录数) + ' 条</span>');
      let html = '<div class="chips">' + chips.join('') + '</div>';
      const skipped = Array.isArray(summary.跳过)
        ? summary.跳过.map(s => String(s == null ? '' : s).trim()).filter(Boolean)
        : [];
      if (skipped.length) {
        // 「被 4 场上限截断」和「你自己取消的」是两件事，文案不能混
        const why = summary.跳过原因 === '上限'
          ? '这次只算了最近 4 场，另外 ' + skipped.length + ' 场没进报告：'
          : '你自己取消了 ' + skipped.length + ' 场，没进报告：';
        html += '<p class="skip-note">' + why + skipped.map(esc).join('、') + '</p>';
      }
      box.innerHTML = html;
      box.hidden = false;
    }

    // 同名场次核对：库里已有同名场次时告诉老师「覆盖」还是「可能不是同一场，改个名」
    const existingBox = document.getElementById('existing');
    let renameMap = {};   // {旧名: 新名}，生成时一起传给后端
    let overwriteMap = {};  // {旧名: true}，选「覆盖库里那场」的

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
            ' 个人的分数与这次一致 —— 直接生成会以这次的表为准覆盖它。';
          existingBox.appendChild(wrap);
          return;
        }
        const p = document.createElement('p');
        p.textContent = '⚠ 库里已有「' + it.name + '」这一场，但内容对不上（库里 ' + it.db_rows +
          ' 人 / 这次 ' + it.upload_rows + ' 人，' + it.diff_cells +
          ' 处分数不同）。请选一个再生成：';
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
          say.textContent = '✓ 生成时会记成「' + val + '」，库里的「' + it.name + '」保留';
          // 场次列表里的旧名一起换掉，免得勾选框里还挂着原来的名字
          uploadNames = uploadNames.map(n => (n === it.name ? val : n));
          examNames = examNames.map(n => (n === it.name ? val : n));
          rebuildExamList();
        });

        // 重新体检后把上次的选择显示出来
        if (overwriteMap[it.name]) {
          btnOver.classList.add('on');
          say.className = 'rename-say rename-ok';
          say.textContent = '✓ 会用这次的表覆盖库里的「' + it.name + '」';
        } else if (renameMap[it.name]) {
          btnName.classList.add('on');
          nameRow.hidden = false;
          say.className = 'rename-say rename-ok';
          say.textContent = '✓ 生成时会记成「' + renameMap[it.name] + '」，库里的「' + it.name + '」保留';
        }
        existingBox.appendChild(wrap);
      });
      existingBox.hidden = false;
    }

    function render(data) {
      const ok = data.ok && !(data.errors && data.errors.length);
      document.getElementById('verdict').innerHTML =
        ok ? '<p class="good">✓ 这份表能读，可以往下一步走。</p>'
           : '<p class="bad">✗ 这份表有问题，先按下面改一下。</p>';

      // 多文件体检：count > 1 才显示「这次读了 N 个文件」；单文件保持 M2 原样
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

      // 换文件重新体检：清空旧勾选，按新表的场次重建（体检没过就整块藏起来）
      renderExams(ok ? data.exams : null, !ok);

      lastCheck = ok ? data : null;
      const runbox = document.getElementById('runbox');
      runbox.hidden = !ok;
      if (ok) {
        document.getElementById('runstatus').textContent = '';
        const runSummary = document.getElementById('runSummary');
        runSummary.innerHTML = '';
        runSummary.hidden = true;
        document.getElementById('files').innerHTML = '';
        document.getElementById('log').hidden = true;
      }
    }

    // 体检结果回来：本次上传的场次换新的，往期勾选一律保留（默认不勾）
    // 两者合到一起进「要分析哪几场」——往期也能用 ↑↓ 调顺序
    // failed=true 表示这次体检没过，整个区块直接藏起来
    function renderExams(exams, failed) {
      uploadNames = (exams || []).map(s => String(s).trim()).filter(Boolean);
      examNames = [];
      examChecked = [];
      rebuildExamList();
      examWarn.hidden = true;
      if (failed) {
        examBox.hidden = true;
      }
    }

    // 重建「要分析哪几场」：上传场次 + 勾上的往期，按名字去重。
    // 已有顺序尽量不动（老师调过的先后不能因为勾一下就往期跑到最后），
    // 新出现的排到末尾并默认勾上；取消勾选的往期从列表里整行移除。
    // 往期同名于上传场次时只留一个（先到的上传场次，避免同一个名字两条）。
    function rebuildExamList() {
      const want = uploadNames.slice();
      selectedPast().forEach(n => { if (want.indexOf(n) < 0) want.push(n); });
      const kept = examNames.filter(n => want.indexOf(n) >= 0);
      const added = want.filter(n => kept.indexOf(n) < 0);
      const oldChecked = {};
      examNames.forEach((n, i) => { oldChecked[n] = examChecked[i]; });
      examNames = kept.concat(added);
      examChecked = examNames.map(n => (n in oldChecked ? oldChecked[n] : true));
      paintExams();
      examBox.hidden = examNames.length < 2;   // 1 场没得选，藏起来
    }

    // 只重画列表（保持勾选状态与顺序），排序后调它
    // 往期场次带一个淡色「往期」小标签，跟本次上传的场次区分开
    function paintExams() {
      examList.innerHTML = examNames.map((name, i) => {
        const fromPast = uploadNames.indexOf(name) < 0;
        return '<div class="exam-item">' +
          '<input type="checkbox" data-i="' + i + '"' + (examChecked[i] ? ' checked' : '') + '>' +
          '<span class="exam-name">' + esc(name) + '</span>' +
          (fromPast ? '<span class="exam-tag">往期</span>' : '') +
          '<span class="exam-move">' +
            '<button type="button" class="mv" data-mv="' + i + '" data-d="-1"' +
              (i === 0 ? ' disabled' : '') + ' title="往前移">↑</button>' +
            '<button type="button" class="mv" data-mv="' + i + '" data-d="1"' +
              (i === examNames.length - 1 ? ' disabled' : '') + ' title="往后移">↓</button>' +
          '</span>' +
        '</div>';
      }).join('');
    }

    function selectedExams() {
      return examNames.filter((_, i) => examChecked[i]);
    }

    // ---- 往期成绩（M5）：列出库里已有场次，勾上一起分析，可逐场删除 ----
    const historyBox = document.getElementById('historyBox');
    const pastList = document.getElementById('pastList');
    const pastEmpty = document.getElementById('pastEmpty');
    const historyErr = document.getElementById('historyErr');

    function selectedPast() {
      return pastNames.filter((_, i) => pastChecked[i]);
    }

    // 考试名是用户数据：全部走 textContent / createElement，不拼 innerHTML
    function paintPast() {
      pastList.innerHTML = '';   // 只清空容器，内容逐节点创建
      pastNames.forEach((name, i) => {
        const info = pastInfo[i] || {};
        const row = document.createElement('div');
        row.className = 'past-item';

        const cb = document.createElement('input');
        cb.type = 'checkbox';
        cb.dataset.i = String(i);
        cb.checked = !!pastChecked[i];
        row.appendChild(cb);

        const nm = document.createElement('span');
        nm.className = 'past-name';
        nm.textContent = name;
        row.appendChild(nm);

        const meta = document.createElement('span');
        meta.className = 'past-meta';
        meta.textContent = (info.people != null ? info.people : '?') + ' 人 · ' +
                           (info.subjects != null ? info.subjects : '?') + ' 科';
        row.appendChild(meta);

        if (info.fulls == null) {
          const unk = document.createElement('span');
          unk.className = 'past-unknown';
          unk.textContent = '满分未知';
          row.appendChild(unk);
        }

        const del = document.createElement('button');
        del.type = 'button';
        del.className = 'past-del';
        del.dataset.i = String(i);
        del.textContent = '删除';
        row.appendChild(del);

        pastList.appendChild(row);
      });
      pastEmpty.hidden = pastNames.length > 0;
    }

    // 重新渲染时按名字保留原勾选状态；新出现的场次默认不勾（老师自己挑）
    function renderPast(exams) {
      const old = {};
      pastNames.forEach((n, i) => { old[n] = pastChecked[i]; });
      const list = Array.isArray(exams) ? exams : [];
      const kept = list.filter(e => e && String(e.name == null ? '' : e.name).trim());
      pastInfo = kept;
      pastNames = kept.map(e => String(e.name).trim());
      pastChecked = pastNames.map(n => (n in old ? old[n] : false));
      paintPast();
      rebuildExamList();
    }

    async function loadPast() {
      try {
        const res = await fetch('/api/history');
        const data = await res.json();
        if (!data || !data.ok) return;
        historyErr.hidden = true;
        historyErr.textContent = '';
        renderPast(data.exams || []);
        historyBox.hidden = false;
      } catch (e) {
        // 接口还没上线 / 返回不是 JSON：静默保持原样，不拿红字吓用户
      }
    }

    pastList.addEventListener('change', (ev) => {
      const el = ev.target;
      if (!el.matches || !el.matches('input[type="checkbox"]')) return;
      const i = Number(el.dataset.i);
      if (!Number.isNaN(i) && i >= 0 && i < pastChecked.length) pastChecked[i] = el.checked;
      rebuildExamList();   // 勾上往期后，场次总数够了就该让「要分析哪几场」露出来
    });

    pastList.addEventListener('click', async (ev) => {
      const btn = ev.target.closest ? ev.target.closest('button.past-del') : null;
      if (!btn) return;
      ev.preventDefault();
      const i = Number(btn.dataset.i);
      const name = pastNames[i];
      if (name == null) return;
      if (!confirm('确定删掉「' + name + '」这一场吗？删了库里就没有了，不能撤回。')) return;
      btn.disabled = true;
      try {
        const res = await fetch('/api/delete-exam', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify({name: name})
        });
        const data = await res.json();
        if (data && data.ok) {
          pastInfo.splice(i, 1);
          pastNames.splice(i, 1);
          pastChecked.splice(i, 1);
          historyErr.hidden = true;
          historyErr.textContent = '';
          paintPast();   // 移掉这一行，剩下的行重新编号
          rebuildExamList();
        } else {
          const errs = (data && data.errors) || ['删除失败'];
          historyErr.textContent = errs.join('；');
          historyErr.hidden = false;
          btn.disabled = false;
        }
      } catch (e) {
        historyErr.textContent = '删除请求失败：' + e;
        historyErr.hidden = false;
        btn.disabled = false;
      }
    });

    // ↑↓ 调顺序：名字和勾选状态一起换，然后重画
    examList.addEventListener('click', (ev) => {
      const btn = ev.target.closest ? ev.target.closest('button.mv') : null;
      if (!btn) return;
      ev.preventDefault();
      const i = Number(btn.dataset.mv), d = Number(btn.dataset.d), j = i + d;
      if (j < 0 || j >= examNames.length) return;
      const nm = examNames[i]; examNames[i] = examNames[j]; examNames[j] = nm;
      const ck = examChecked[i]; examChecked[i] = examChecked[j]; examChecked[j] = ck;
      paintExams();
    });

    // 至少留一场：取消到最后一个就自动勾回来，并提示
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

    document.getElementById('run').addEventListener('click', async () => {
      if (!lastCheck) return;
      const btn = document.getElementById('run');
      const status = document.getElementById('runstatus');
      // 库里已有同名但内容不同的场次：必须选「覆盖」或「换个名字」，不选不放行
      const undecided = (lastCheck.existing || [])
        .filter(it => it.status === 'diff' && !renameMap[it.name] && !overwriteMap[it.name])
        .map(it => it.name);
      if (undecided.length) {
        status.textContent = '✗ 「' + undecided.join('、') +
          '」库里已有但内容不同，先在上面选「覆盖库里那场」或「换个名字」。';
        existingBox.scrollIntoView({behavior: 'smooth', block: 'center'});
        return;
      }
      btn.disabled = true;
      btn.textContent = '生成中…';
      status.textContent = '正在跑：入库 → 计算 → 三份产物，大约几秒。';
      try {
        const body = {saved_as: lastCheck.saved_as};
        // 有场次信息时，把勾选结果一起带上；没勾选过就按全部处理
        if (examNames.length) {
          const picked = selectedExams();
          if (picked.length) body.exams = picked;
        }
        body.past = selectedPast();
        // 体检时老师给同名场次改过的名字（空对象就不带，后端按原名入库）
        if (Object.keys(renameMap).length) body.rename = renameMap;
        // 老师选了「覆盖库里那场」的，明示后端可以盖掉库里的旧数据
        if (Object.keys(overwriteMap).length) body.confirm_overwrite = Object.keys(overwriteMap);
        const res = await fetch('/api/run', {
          method: 'POST',
          headers: {'Content-Type': 'application/json'},
          body: JSON.stringify(body)
        });
        const data = await res.json();
        if (data.ok) {
          status.textContent = '✓ 生成完成，用时 ' + data.elapsed + ' 秒';
          renderRunSummary(data.summary);
          loadPast();   // 刚跑完的场次应该出现在往期里
          document.getElementById('files').innerHTML =
            '<ul class="downloads">' + data.files.map(f =>
              '<li><a href="' + esc(f.url) + '">' + esc(f.name) + '</a>' +
              '<span class="muted">' + f.size_kb + ' KB</span></li>').join('') + '</ul>';
        } else {
          renderRunSummary(null);
          status.textContent = '✗ ' + (data.errors || ['生成失败']).join('；');
          const log = document.getElementById('log');
          log.hidden = false;
          log.textContent = data.log || '';
        }
      } catch (e) {
        status.textContent = '✗ 请求失败：' + e;
      } finally {
        btn.disabled = false;
        btn.textContent = '开始生成';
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
        fd.append('past', selectedPast().join(','));
        const res = await fetch('/api/check', {method: 'POST', body: fd});
        render(await res.json());
      } catch (e) {
        render({ok: false, errors: ['请求失败：' + e]});
      } finally {
        submitBtn.disabled = false;
        submitBtn.textContent = '提交';
      }
    });

    // 页面加载完就把库里已有的场次拉出来
    loadPast();
