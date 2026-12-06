/* 成绩分析：各科水平 + 分数分布 + 及格率 + 本场进退步名单 */
(function () {
  var box = document.getElementById('asData');
  if (!box) return;
  var A = JSON.parse(box.textContent || '{}');
  if (!A.meta) return;

  var meta = A.meta || {};
  var exams = meta.考试 || [];
  var last = exams[exams.length - 1] || '';
  var st = (A.exam_stats || {})[last] || {};
  var subj = st.科目 || {};
  var names = Object.keys(subj);

  var which = document.getElementById('whichExam');
  if (which) which.textContent = '最后一场 · ' + last;

  function chart(dom, opt) {
    var c = echarts.init(dom, null, { renderer: 'svg' });
    c.setOption(opt);
    return c;
  }

  var BLUE = '#4a6cf7';
  var DEEP = '#1b3a5c';
  var GREY = '#8a97ad';

  // 各科平均分 + 及格率
  if (names.length) {
    var avgs = names.map(function (n) { return subj[n].平均分; });
    var rates = names.map(function (n) { return subj[n].及格率; });
    var fulls = names.map(function (n) { return subj[n].满分; });
    chart(document.getElementById('cSubj'), {
      animation: false,
      grid: { left: 52, right: 56, top: 28, bottom: 34 },
      tooltip: {
        trigger: 'axis',
        formatter: function (ps) {
          var i = ps[0].dataIndex;
          return names[i] + '<br/>平均 ' + avgs[i] + ' 分（满分 ' + fulls[i] + '）<br/>及格率 ' + rates[i] + '%';
        }
      },
      legend: { data: ['平均分', '及格率'], right: 0, top: 0, textStyle: { color: GREY, fontSize: 11 } },
      xAxis: {
        type: 'category', data: names, axisTick: { show: false },
        axisLine: { lineStyle: { color: '#e3e9f2' } },
        axisLabel: { color: GREY, fontSize: 11 }
      },
      yAxis: [
        { type: 'value', name: '分', nameTextStyle: { color: GREY, fontSize: 10 }, splitLine: { lineStyle: { color: '#eef2f8' } }, axisLabel: { color: GREY, fontSize: 10 } },
        { type: 'value', name: '%', max: 100, nameTextStyle: { color: GREY, fontSize: 10 }, splitLine: { show: false }, axisLabel: { color: GREY, fontSize: 10 } }
      ],
      series: [
        {
          name: '平均分', type: 'bar', barWidth: '46%', data: avgs,
          itemStyle: { color: '#8fb3e8', borderRadius: [4, 4, 0, 0] },
          label: { show: true, position: 'top', color: DEEP, fontSize: 11 }
        },
        {
          name: '及格率', type: 'line', yAxisIndex: 1, data: rates, smooth: true,
          symbol: 'circle', symbolSize: 6, itemStyle: { color: BLUE },
          lineStyle: { width: 2 }
        }
      ]
    });
  }

  // 分数分布
  var dist = A.dist || [];
  if (dist.length) {
    chart(document.getElementById('cDist'), {
      animation: false,
      grid: { left: 46, right: 18, top: 20, bottom: 34 },
      tooltip: { trigger: 'axis', formatter: '{b} 分段<br/>{c} 人' },
      xAxis: {
        type: 'category', data: dist.map(function (d) { return d.区间; }),
        axisTick: { show: false }, axisLine: { lineStyle: { color: '#e3e9f2' } },
        axisLabel: { color: GREY, fontSize: 10, interval: 0, rotate: 32 }
      },
      yAxis: { type: 'value', splitLine: { lineStyle: { color: '#eef2f8' } }, axisLabel: { color: GREY, fontSize: 10 } },
      series: [{
        type: 'bar', data: dist.map(function (d) { return d.人数; }),
        barWidth: '62%', itemStyle: { color: '#9fbce8', borderRadius: [3, 3, 0, 0] },
        label: { show: true, position: 'top', color: DEEP, fontSize: 10 }
      }]
    });
  }

  // 各科及格率横排
  if (names.length) {
    chart(document.getElementById('cPass'), {
      animation: false,
      grid: { left: 46, right: 46, top: 14, bottom: 22 },
      tooltip: { trigger: 'axis', formatter: function (p) { return p[0].name + ' 及格率 ' + p[0].value + '%'; } },
      xAxis: { type: 'value', max: 100, splitLine: { lineStyle: { color: '#eef2f8' } }, axisLabel: { color: GREY, fontSize: 10 } },
      yAxis: {
        type: 'category', data: names.slice().reverse(), axisTick: { show: false },
        axisLine: { lineStyle: { color: '#e3e9f2' } }, axisLabel: { color: GREY, fontSize: 11 }
      },
      series: [{
        type: 'bar', barWidth: '52%',
        data: names.slice().reverse().map(function (n) {
          var v = subj[n].及格率;
          return { value: v, itemStyle: { color: v < 60 ? '#f0a8a8' : '#8fb3e8', borderRadius: [0, 4, 4, 0] } };
        }),
        label: { show: true, position: 'right', formatter: '{c}%', color: DEEP, fontSize: 11 }
      }]
    });
  }

  // 进步 / 退步名单
  function fillList(el, rows, dir) {
    if (!el) return;
    var list = (rows || []).slice(0, 6);
    if (!list.length) {
      el.innerHTML = '<li class="mv-empty">这一场没有明显' + (dir > 0 ? '进步' : '退步') + '的学生</li>';
      return;
    }
    el.innerHTML = list.map(function (r) {
      var d = r.变化 || 0;
      var cls = dir > 0 ? 'up' : 'down';
      var arrow = dir > 0 ? '↑' : '↓';
      var note = r.提分科目 ? '<span class="mv-subj">' + r.提分科目 + '</span>' : '';
      return '<li class="mv-row">' +
        '<span class="mv-name">' + r.姓名 + '</span>' +
        note +
        '<span class="mv-num ' + cls + '">' + arrow + Math.abs(d) + ' 名</span>' +
        '</li>';
    }).join('');
  }
  fillList(document.getElementById('upList'), A.improved, 1);
  fillList(document.getElementById('downList'), A.declined, -1);

  // 偏科生
  var weak = (A.weak || []).slice(0, 8);
  var wt = document.getElementById('weakTable');
  if (wt) {
    if (!weak.length) {
      wt.innerHTML = '<tbody><tr><td class="mini-empty">没有明显的偏科生</td></tr></tbody>';
    } else {
      wt.innerHTML =
        '<thead><tr><th>姓名</th><th>强项科目</th><th>总分名次</th><th>该科名次</th><th>差多少</th></tr></thead>' +
        '<tbody>' + weak.map(function (w) {
          return '<tr><td>' + w.姓名 + '</td><td class="c-subj">' + w.强项 + '</td>' +
            '<td class="num">' + w.总名次 + '</td>' +
            '<td class="num up">' + w.单科名次 + '</td>' +
            '<td class="num up">+' + w.差距 + '</td></tr>';
        }).join('') + '</tbody>';
    }
  }

  window.addEventListener('resize', function () {
    ['cSubj', 'cDist', 'cPass'].forEach(function (id) {
      var d = document.getElementById(id);
      if (!d) return;
      var i = echarts.getInstanceByDom(d);
      if (i) i.resize();
    });
  });
})();
