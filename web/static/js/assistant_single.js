/* 小助手 · 成绩分析页：只用 analysis.json，不重算 */
(function () {
  var raw = document.getElementById('asData');
  if (!raw) return;
  var A;
  try { A = JSON.parse(raw.textContent || 'null'); } catch (e) { return; }
  if (!A || !A.students) return;

  var meta = A.meta || {};
  var exams = meta.考试 || [];
  var last = exams.length ? exams[exams.length - 1] : '';
  var trend = A.trend || [];
  var PALETTE = ['#4a6cf7', '#f2994a', '#27ae60', '#9b51e0', '#eb5757', '#2d9cdb', '#f2c94c', '#6fcf97'];

  function initChart(id) {
    var dom = document.getElementById(id);
    if (!dom || !window.echarts) return null;
    var c = echarts.init(dom, null, { renderer: 'svg' });
    window.addEventListener('resize', function () { c.resize(); });
    return c;
  }

  /* ---- 各科水平：柱=平均分，线=及格率（双 y 轴） ---- */
  (function drawLevel() {
    var c = initChart('cLevel');
    if (!c) return;
    var st = ((A.exam_stats || {})[last] || {}).科目 || {};
    var names = [], avgs = [], passes = [];
    (meta.科目 || []).forEach(function (s) {
      var r = st[s];
      if (!r) return;
      names.push(s);
      avgs.push(Math.round((r.平均分 || 0) * 10) / 10);
      passes.push(r.及格率 == null ? null : r.及格率);
    });
    c.setOption({
      animation: false,
      grid: { left: 46, right: 52, top: 34, bottom: 30 },
      legend: { top: 0, right: 0, textStyle: { fontSize: 11, color: '#7c8a9e' } },
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        formatter: function (ps) {
          var i = ps[0].dataIndex;
          var r = st[names[i]] || {};
          var full = r.满分 || '-';
          return '<b>' + names[i] + '</b><br/>平均 ' + avgs[i] + ' 分（满分 ' + full +
            '）<br/>及格率 ' + (passes[i] == null ? '-' : passes[i] + '%');
        }
      },
      xAxis: {
        type: 'category',
        data: names,
        axisLine: { lineStyle: { color: '#e6ecf5' } },
        axisLabel: { color: '#8a97ad', fontSize: 11.5, interval: 0 }
      },
      yAxis: [
        {
          type: 'value',
          name: '分',
          nameTextStyle: { color: '#a9b4c6', fontSize: 11 },
          axisLabel: { color: '#8a97ad', fontSize: 11 },
          splitLine: { lineStyle: { color: '#f0f4fa' } }
        },
        {
          type: 'value',
          name: '及格率',
          min: 0,
          max: 100,
          nameTextStyle: { color: '#a9b4c6', fontSize: 11 },
          axisLabel: { color: '#8a97ad', fontSize: 11, formatter: '{value}%' },
          splitLine: { show: false }
        }
      ],
      series: [
        {
          name: '平均分',
          type: 'bar',
          data: avgs,
          barWidth: '46%',
          itemStyle: { color: '#8fb3e8', borderRadius: [3, 3, 0, 0] },
          label: { show: true, position: 'top', color: '#7c8a9e', fontSize: 11 }
        },
        {
          name: '及格率',
          type: 'line',
          yAxisIndex: 1,
          data: passes,
          smooth: true,
          symbol: 'circle',
          symbolSize: 6,
          lineStyle: { width: 2, color: '#4a6cf7' },
          itemStyle: { color: '#4a6cf7' }
        }
      ]
    });
  })();

  /* ---- 分数分布 ---- */
  (function drawDist() {
    var c = initChart('cDist');
    if (!c) return;
    var d = A.dist || [];
    c.setOption({
      animation: false,
      grid: { left: 40, right: 12, top: 20, bottom: 44 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' } },
      xAxis: {
        type: 'category',
        data: d.map(function (x) { return x.区间; }),
        axisLine: { lineStyle: { color: '#e6ecf5' } },
        axisLabel: { color: '#8a97ad', fontSize: 10, rotate: 35, interval: 0 }
      },
      yAxis: {
        type: 'value',
        minInterval: 1,
        axisLabel: { color: '#8a97ad', fontSize: 11 },
        splitLine: { lineStyle: { color: '#f0f4fa' } }
      },
      series: [{
        type: 'bar',
        data: d.map(function (x) { return x.人数; }),
        barWidth: '58%',
        itemStyle: { color: '#8fb3e8', borderRadius: [3, 3, 0, 0] },
        label: { show: true, position: 'top', color: '#7c8a9e', fontSize: 11 }
      }]
    });
  })();

  /* ---- 补弱 / 提升：按最后一场各科及格率分开看 ----
     不设死阈值：及格率最低的一两科就是「该补的」，85% 以上的算「已经稳住」。 */
  (function fillAdvice() {
    var st = ((A.exam_stats || {})[last] || {}).科目 || {};
    var all = (meta.科目 || []).map(function (s) {
      var r = st[s];
      if (!r) return null;
      return { s: s, p: typeof r.及格率 === 'number' ? r.及格率 : 0, y: r.优秀率 || 0 };
    }).filter(Boolean);
    all.sort(function (a, b) { return a.p - b.p; });

    var weak = all.filter(function (x) { return x.p < 85; }).slice(0, 2);
    var up = all.filter(function (x) { return x.p >= 85; }).sort(function (a, b) { return b.p - a.p; }).slice(0, 3);

    var boxW = document.getElementById('advWeak');
    var boxU = document.getElementById('advUp');
    if (boxW) {
      boxW.innerHTML = weak.length
        ? weak.map(function (x) {
            return '<span class="adv-subj">' + x.s + ' · 及格率 ' + x.p + '%</span>';
          }).join('')
        : '<span class="adv-none">这几科及格率都在 85% 以上，没有明显拖后腿的。</span>';
    }
    if (boxU) {
      boxU.innerHTML = up.length
        ? up.map(function (x) {
            return '<span class="adv-subj good">' + x.s + ' · 及格率 ' + x.p + '%</span>';
          }).join('')
        : '<span class="adv-none">还没有特别稳的科，先补基础。</span>';
    }
  })();

  /* ---- 进步 / 退步名单 ---- */
  function paintMove(boxId, list, sign) {
    var box = document.getElementById(boxId);
    if (!box) return;
    if (!list || !list.length) {
      box.innerHTML = '<li class="mv-empty">这一场没有' + (sign > 0 ? '进步' : '退步') + '的人。</li>';
      return;
    }
    box.innerHTML = list.slice(0, 6).map(function (x) {
      var n = Math.abs(x.变化 || 0);
      var subj = x.提分科目 ? '<span class="mv-subj">' + x.提分科目 + '</span>' : '';
      var cls = sign > 0 ? 'up' : 'down';
      var arrow = sign > 0 ? '↑' : '↓';
      return '<li class="mv-row"><div class="mv-line1">' +
        '<span class="mv-name">' + x.姓名 + '</span>' + subj +
        '<span class="mv-num ' + cls + '">' + arrow + n + ' 名</span>' +
        '</div></li>';
    }).join('');
  }
  paintMove('upList', A.improved, 1);
  paintMove('downList', A.declined, -1);

  /* ---- 偏科生：强项 + 弱项一起 ---- */
  (function paintWeak() {
    var tbody = document.querySelector('#weakTable tbody');
    if (!tbody) return;
    var rows = [];
    (A.weak || []).forEach(function (x) {
      rows.push({ 姓名: x.姓名, 科目: x.强项, 类型: '强项', 总名次: x.总名次, 单科名次: x.单科名次, 差距: x.差距, good: true });
    });
    (A.weak_bad || []).forEach(function (x) {
      rows.push({ 姓名: x.姓名, 科目: x.弱项, 类型: '弱项', 总名次: x.总名次, 单科名次: x.单科名次, 差距: x.差距, good: false });
    });
    if (!rows.length) {
      tbody.innerHTML = '<tr><td class="mini-empty" colspan="6">没有名次差到 10 名的科目，全班各科比较均衡。</td></tr>';
      return;
    }
    // 强项在前、弱项在后，各自按差距从大到小
    rows.sort(function (a, b) {
      if (a.good !== b.good) return a.good ? -1 : 1;
      return b.差距 - a.差距;
    });
    tbody.innerHTML = rows.map(function (x) {
      var tag = x.good ? '<span class="weak-tag good">强项</span>' : '<span class="weak-tag bad">弱项</span>';
      var num = x.good ? '+' + x.差距 : '−' + x.差距;
      return '<tr>' +
        '<td>' + x.姓名 + '</td>' +
        '<td class="c-subj">' + x.科目 + '</td>' +
        '<td>' + tag + '</td>' +
        '<td class="num">' + x.总名次 + '</td>' +
        '<td class="num">' + x.单科名次 + '</td>' +
        '<td class="num ' + (x.good ? 'up' : 'down') + '">' + num + ' 名</td>' +
        '</tr>';
    }).join('');
  })();
})();