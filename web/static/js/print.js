(function () {
  var el = document.getElementById('pData');
  if (!el) return;
  var A;
  try { A = JSON.parse(el.textContent || 'null'); } catch (e) { return; }
  if (!A || !A.students) return;

  var meta = A.meta || {};
  var exams = meta.考试 || [];
  var subjects = meta.科目 || [];
  var fulls = meta.各科满分 || {};
  var stats = A.exam_stats || {};
  var lastExam = exams[exams.length - 1] || '';

  function num(x) { return (x === null || x === undefined || x === '') ? '—' : x; }
  function pct(x) { return (x === null || x === undefined) ? '—' : (Math.round(x * 10) / 10) + '%'; }

  /* ---------- 四个指标 ---------- */
  var trend = A.trend || [];
  var lastTrend = trend[trend.length - 1] || {};
  var top = (A.students || []).slice().sort(function (a, b) { return (a.名次 || 999) - (b.名次 || 999); })[0] || {};
  var passList = [];
  var st = (stats[lastExam] || {}).科目 || {};
  subjects.forEach(function (k) {
    var o = st[k];
    if (o && o.及格率 !== undefined && o.及格率 !== null) passList.push(Number(o.及格率));
  });
  var passAvg = passList.length ? passList.reduce(function (a, b) { return a + b; }, 0) / passList.length : null;

  document.getElementById('pcAvg').textContent = num(lastTrend.总分平均);
  document.getElementById('pcMax').textContent = num(top.总分);
  document.getElementById('pcPass').textContent = pct(passAvg);
  document.getElementById('pcPeople').textContent = num(meta.人数);

  var sub = document.getElementById('pSubjSub');
  if (sub) sub.textContent = lastExam ? ' ' + lastExam : '';

  /* ---------- 总分走势 ---------- */
  var domTrend = document.getElementById('pTrend');
  if (domTrend && window.echarts && trend.length) {
    // SVG 渲染：打印时按纸张宽度矢量缩放，canvas 位图不会跟着变宽
    var ch = echarts.init(domTrend, null, { renderer: 'svg' });
    window.addEventListener('resize', function () { ch.resize(); });
    ch.setOption({
      animation: false,
      grid: { left: 46, right: 20, top: 22, bottom: 34 },
      tooltip: { trigger: 'axis' },
      xAxis: {
        type: 'category',
        data: trend.map(function (t) { return t.考试; }),
        axisLine: { lineStyle: { color: '#d8e1ee' } },
        axisTick: { show: false },
        axisLabel: { color: '#8a97ad', fontSize: 10.5, interval: 0 }
      },
      yAxis: {
        type: 'value', scale: true,
        splitLine: { lineStyle: { color: '#eef3f9' } },
        axisLabel: { color: '#8a97ad', fontSize: 10.5 }
      },
      series: [{
        type: 'line', smooth: true,
        data: trend.map(function (t) { return t.总分平均; }),
        lineStyle: { width: 2.4, color: '#4a6cf7' },
        itemStyle: { color: '#4a6cf7' },
        symbolSize: 6,
        label: { show: true, position: 'top', color: '#4a6cf7', fontSize: 10.5 }
      }]
    });
  }

  /* ---------- 各科平均 ---------- */
  var domSubj = document.getElementById('pSubj');
  if (domSubj && window.echarts && subjects.length) {
    var ch2 = echarts.init(domSubj, null, { renderer: 'svg' });
    window.addEventListener('resize', function () { ch2.resize(); });
    var avgs = subjects.map(function (k) {
      var o = st[k];
      return (o && o.平均分 !== undefined) ? Number(o.平均分) : null;
    });
    var rates = avgs.map(function (v, i) {
      var f = Number(fulls[subjects[i]] || 0);
      return (f && v !== null) ? +(v / f * 100).toFixed(1) : null;
    });
    ch2.setOption({
      animation: false,
      grid: { left: 46, right: 20, top: 22, bottom: 34 },
      tooltip: {
        trigger: 'axis',
        formatter: function (ps) {
          var i = ps[0].dataIndex;
          var v = avgs[i];
          var f = Number(fulls[subjects[i]] || 0);
          return subjects[i] + '<br/>平均 ' + num(v) + ' 分' + (f ? ' / 满分 ' + f + '（得分率 ' + rates[i] + '%）' : '');
        }
      },
      xAxis: {
        type: 'category', data: subjects,
        axisLine: { lineStyle: { color: '#d8e1ee' } },
        axisTick: { show: false },
        axisLabel: { color: '#8a97ad', fontSize: 10.5, interval: 0 }
      },
      yAxis: {
        type: 'value',
        splitLine: { lineStyle: { color: '#eef3f9' } },
        axisLabel: { color: '#8a97ad', fontSize: 10.5 }
      },
      series: [{
        type: 'bar', barWidth: 26,
        data: avgs.map(function (v, i) {
          return {
            value: v,
            itemStyle: {
              color: (rates[i] !== null && rates[i] < 60) ? '#f0a8a8' : '#8fb3e8',
              borderRadius: [4, 4, 0, 0]
            }
          };
        }),
        label: { show: true, position: 'top', color: '#5a6b82', fontSize: 10.5 }
      }]
    });
  }

  /* ---------- 成绩总表 ---------- */
  var table = document.getElementById('pTable');
  if (table) {
    var thead = table.querySelector('thead');
    var tbody = table.querySelector('tbody');
    var head = '<tr><th class="c-no">名次</th><th class="c-name">姓名</th>';
    exams.forEach(function (e) { head += '<th>' + e + '</th>'; });
    head += '<th class="c-move">较上次</th></tr>';
    thead.innerHTML = head;

    var rows = (A.students || []).slice().sort(function (a, b) { return (a.名次 || 999) - (b.名次 || 999); });
    var html = '';
    rows.forEach(function (s) {
      html += '<tr><td class="c-no">' + num(s.名次) + '</td><td class="c-name">' + (s.姓名 || '') + '</td>';
      var prev = null;
      exams.forEach(function (e) {
        var v = (s.各场总分 || {})[e];
        var cls = '';
        if (v !== null && v !== undefined && prev !== null && prev !== undefined) {
          if (v > prev) cls = ' up';
          else if (v < prev) cls = ' down';
        }
        html += '<td class="num' + cls + '">' + num(v) + '</td>';
        if (v !== null && v !== undefined) prev = v;
      });
      var mv = s.较上次;
      var mvTxt = (mv === null || mv === undefined) ? '—' : (mv > 0 ? '↑' + mv : (mv < 0 ? '↓' + Math.abs(mv) : '—'));
      var mvCls = (mv === null || mv === undefined || mv === 0) ? '' : (mv > 0 ? ' up' : ' down');
      html += '<td class="num c-move' + mvCls + '">' + mvTxt + '</td></tr>';
    });
    tbody.innerHTML = html;
  }

  /* ---------- 打印 ---------- */
  var btn = document.getElementById('btnPrint');
  if (btn) {
    btn.addEventListener('click', function () {
      // 图表是 canvas，等一帧再打，避免打出空白
      window.requestAnimationFrame(function () { window.print(); });
    });
  }
})();
