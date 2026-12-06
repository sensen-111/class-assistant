/* 学生画像：左边名单，右边详情 */
(function () {
  var A = null;
  try { A = JSON.parse(document.getElementById('stuData').textContent || 'null'); } catch (e) { A = null; }
  if (!A || !A.students || !A.students.length) return;

  var students = A.students.slice();
  var exams = (A.meta && A.meta.考试) || [];
  var subjects = (A.meta && A.meta.科目) || [];
  var fulls = (A.meta && A.meta.各科满分) || {};
  var stats = A.exam_stats || {};
  var trend = A.trend || [];
  var lastExam = exams.length ? exams[exams.length - 1] : '';
  var klass = ((A.meta && A.meta.班级) || '').trim();

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) {
      return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c];
    });
  }
  function num(v, d) {
    if (v === null || v === undefined || v === '') return '—';
    var n = Number(v);
    return isNaN(n) ? '—' : (d === undefined ? Math.round(n) : n.toFixed(d));
  }

  var listEl = document.getElementById('stuList');
  var mainEl = document.getElementById('stuMain');
  var curSid = null;

  function renderList(kw) {
    kw = (kw || '').trim();
    var rows = students.filter(function (s) {
      if (!kw) return true;
      return (s.姓名 || '').indexOf(kw) >= 0 || String(s.学号 || '').indexOf(kw) >= 0;
    });
    if (!rows.length) {
      listEl.innerHTML = '<p class="stu-none">没找到</p>';
      return;
    }
    listEl.innerHTML = rows.map(function (s) {
      var mv = s.较上次;
      var cls = (mv === null || mv === undefined) ? 'flat' : (mv > 0 ? 'up' : (mv < 0 ? 'down' : 'flat'));
      var arrow = (mv === null || mv === undefined) ? '' :
        (mv > 0 ? '↑' + mv : (mv < 0 ? '↓' + Math.abs(mv) : '—'));
      var warn = (s.连续下滑 >= 2) ? '<span class="stu-flag">连着退</span>' : '';
      return '<button class="stu-row' + (String(s.学号) === String(curSid) ? ' on' : '') +
        '" data-sid="' + esc(s.学号) + '">' +
        '<span class="stu-no">' + esc(s.名次) + '</span>' +
        '<span class="stu-name">' + esc(s.姓名) + warn + '</span>' +
        '<span class="stu-score">' + num(s.总分) + '</span>' +
        '<span class="stu-mv ' + cls + '">' + arrow + '</span>' +
        '</button>';
    }).join('');
    [].forEach.call(listEl.querySelectorAll('.stu-row'), function (b) {
      b.addEventListener('click', function () {
        show(b.getAttribute('data-sid'));
      });
    });
  }

  function show(sid) {
    curSid = sid;
    var s = null;
    for (var i = 0; i < students.length; i++) {
      if (String(students[i].学号) === String(sid)) { s = students[i]; break; }
    }
    if (!s) return;
    [].forEach.call(listEl.querySelectorAll('.stu-row'), function (b) {
      b.classList.toggle('on', b.getAttribute('data-sid') === String(sid));
    });

    var mv = s.较上次;
    var mvText = (mv === null || mv === undefined) ? '这场是第一次比' :
      (mv > 0 ? '↑ 比上一场前进 ' + mv + ' 名' : (mv < 0 ? '↓ 比上一场退后 ' + Math.abs(mv) + ' 名' : '名次没动'));
    var mvCls = (mv === null || mv === undefined) ? 'flat' : (mv > 0 ? 'up' : (mv < 0 ? 'down' : 'flat'));

    var better = Array.isArray(s.提分科目) ? s.提分科目.slice(0, 3) : [];

    mainEl.innerHTML =
      '<div class="stu-print-only">' +
        (klass ? esc(klass) + ' · ' : '') + esc(s.姓名) + ' · ' + esc(lastExam) +
      '</div>' +
      '<div class="stu-head">' +
        '<div class="stu-h-name">' + esc(s.姓名) + '</div>' +
        '<div class="stu-h-meta">学号 ' + esc(s.学号) +
          ' · 第 ' + esc(s.名次) + ' 名 · 总分 ' + num(s.总分) +
          (s.连续下滑 >= 2 ? ' · <b class="down">连续 ' + s.连续下滑 + ' 场下滑</b>' : '') +
        '</div>' +
        '<div class="stu-h-mv ' + mvCls + '">' + mvText + '</div>' +
        (better.length ? '<div class="stu-h-tip">提分科目：' + better.map(esc).join('、') + '</div>' : '') +
        '<button class="btn-line stu-print-btn no-print" id="stuPrint">打印这个学生</button>' +
      '</div>' +
      '<div class="stu-charts">' +
        '<div class="card stu-chart"><h2>总分走势' +
          '<span class="ov-sub">实线是本人，灰虚线是班级平均</span></h2>' +
          '<div class="stu-canvas" id="cTrend"></div></div>' +
        '<div class="card stu-chart"><h2>各科得分率' +
          '<span class="ov-sub">' + esc(lastExam) + '</span></h2>' +
          '<div class="stu-canvas" id="cSubj"></div></div>' +
      '</div>';

    drawTrend(s);
    drawSubj(s);

    var pb = mainEl.querySelector('#stuPrint');
    if (pb) {
      pb.addEventListener('click', function () {
        // 打印时两张图会从并排变成上下铺满整宽，先让 ECharts 按新宽度重算再调打印
        fitChartsToPrint();
        window.requestAnimationFrame(function () { window.print(); });
      });
    }
  }

  // 打印时图高度会变（CSS 里改成 220px），ECharts 的 canvas 不会自己跟，得重算一次
  function fitChartsToPrint() {
    ['cTrend', 'cSubj'].forEach(function (id) {
      var box = mainEl.querySelector('#' + id);
      if (!box) return;
      var inst = echarts.getInstanceByDom(box);
      if (inst) inst.resize();
    });
  }
  window.addEventListener('beforeprint', fitChartsToPrint);

  function drawTrend(s) {
    var dom = document.getElementById('cTrend');
    if (!dom) return;
    // SVG 渲染：打印时能跟着容器矢量缩放，canvas 位图会缩在左半边
    var ch = echarts.init(dom, null, { renderer: 'svg' });
    window.addEventListener('resize', function () { ch.resize(); });
    var mine = exams.map(function (e) {
      var v = (s.各场总分 || {})[e];
      return (v === null || v === undefined) ? null : Number(v);
    });
    var avg = exams.map(function (e) {
      var t = trend.filter(function (x) { return x.考试 === e; })[0];
      return t ? Number(t.总分平均) : null;
    });
    ch.setOption({
      grid: { left: 52, right: 26, top: 26, bottom: 40 },
      tooltip: { trigger: 'axis' },
      legend: { bottom: 0, itemWidth: 12, itemHeight: 8, textStyle: { fontSize: 11, color: '#7c8a9e' } },
      xAxis: {
        type: 'category', data: exams,
        axisLine: { lineStyle: { color: '#d8e1ee' } },
        axisLabel: { color: '#8a97ad', fontSize: 10.5, interval: 0 }
      },
      yAxis: {
        type: 'value', scale: true,
        splitLine: { lineStyle: { color: '#eef3f9' } },
        axisLabel: { color: '#8a97ad', fontSize: 11 }
      },
      series: [
        {
          name: '本人总分', type: 'line', smooth: true, data: mine,
          lineStyle: { width: 2.4, color: '#4a6cf7' },
          itemStyle: { color: '#4a6cf7' },
          symbolSize: 6,
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: 'rgba(74,108,247,.20)' },
              { offset: 1, color: 'rgba(74,108,247,0)' }
            ])
          },
          label: { show: true, position: 'top', color: '#4a6cf7', fontSize: 11 }
        },
        {
          name: '班级平均', type: 'line', smooth: true, data: avg,
          lineStyle: { width: 1.6, color: '#c3cfdd', type: 'dashed' },
          itemStyle: { color: '#c3cfdd' },
          symbolSize: 4
        }
      ]
    });
  }

  function drawSubj(s) {
    var dom = document.getElementById('cSubj');
    if (!dom) return;
    // SVG 渲染：打印时能跟着容器矢量缩放，canvas 位图会缩在左半边
    var ch = echarts.init(dom, null, { renderer: 'svg' });
    window.addEventListener('resize', function () { ch.resize(); });
    var mine = [], cls = [];
    subjects.forEach(function (k) {
      var full = Number(fulls[k] || 0);
      var raw = (s.各科 || {})[k];
      var my = (raw === null || raw === undefined) ? null : Number(raw);
      var st = (stats[lastExam] || {}).科目 || {};
      var av = Number((st[k] || {}).平均分);
      mine.push((full && my !== null && !isNaN(my)) ? +(my / full * 100).toFixed(1) : null);
      cls.push(full && !isNaN(av) ? +(av / full * 100).toFixed(1) : null);
    });
    ch.setOption({
      grid: { left: 52, right: 26, top: 26, bottom: 40 },
      tooltip: { trigger: 'axis', valueFormatter: function (v) { return v + '%'; } },
      legend: { bottom: 0, itemWidth: 12, itemHeight: 8, textStyle: { fontSize: 11, color: '#7c8a9e' } },
      xAxis: {
        type: 'category', data: subjects,
        axisLine: { lineStyle: { color: '#d8e1ee' } },
        axisLabel: { color: '#8a97ad', fontSize: 11 }
      },
      yAxis: {
        type: 'value', max: 100,
        splitLine: { lineStyle: { color: '#eef3f9' } },
        axisLabel: { color: '#8a97ad', fontSize: 11, formatter: '{value}%' }
      },
      series: [
        {
          name: '本人', type: 'bar', data: mine, barWidth: 14,
          itemStyle: { color: '#4a6cf7', borderRadius: [4, 4, 0, 0] },
          label: { show: true, position: 'top', color: '#4a6cf7', fontSize: 10,
            formatter: function (p) { return (p.value === null || p.value === undefined) ? '缺考' : p.value + '%'; } }
        },
        {
          name: '班级平均', type: 'bar', data: cls, barWidth: 14,
          itemStyle: { color: '#c3cfdd', borderRadius: [4, 4, 0, 0] }
        }
      ]
    });
  }

  renderList('');
  var searchEl = document.getElementById('stuSearch');
  if (searchEl) {
    searchEl.addEventListener('input', function () { renderList(searchEl.value); });
  }
  window.addEventListener('resize', function () {
    [].forEach.call(document.querySelectorAll('.stu-canvas'), function (d) {
      var inst = echarts.getInstanceByDom(d);
      if (inst) inst.resize();
    });
  });
})();
