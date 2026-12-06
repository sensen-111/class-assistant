/* 进步曲线：全班总分走势 + 各科走势 + 爬坡/滑落名单 */
(function () {
  var box = document.getElementById('atData');
  if (!box) return;
  var A = JSON.parse(box.textContent || '{}');
  if (!A.meta) return;

  var trend = A.trend || [];
  var exams = trend.map(function (t) { return t.考试; });
  var DEEP = '#1b3a5c';
  var GREY = '#8a97ad';
  var BLUE = '#4a6cf7';

  var note = document.getElementById('trendNote');
  if (note && exams.length) note.textContent = exams.length + ' 场';

  function chart(dom, opt) {
    var c = echarts.init(dom, null, { renderer: 'svg' });
    c.setOption(opt);
    return c;
  }

  // 总分走势
  if (trend.length) {
    chart(document.getElementById('cTotal'), {
      animation: false,
      grid: { left: 52, right: 24, top: 26, bottom: 34 },
      tooltip: { trigger: 'axis', formatter: '{b}<br/>平均总分 {c}' },
      xAxis: {
        type: 'category', data: exams, boundaryGap: false,
        axisTick: { show: false }, axisLine: { lineStyle: { color: '#e3e9f2' } },
        axisLabel: { color: GREY, fontSize: 11, interval: 0 }
      },
      yAxis: {
        type: 'value', scale: true, splitLine: { lineStyle: { color: '#eef2f8' } },
        axisLabel: { color: GREY, fontSize: 10 }
      },
      series: [{
        type: 'line', smooth: true, symbol: 'circle', symbolSize: 7,
        data: trend.map(function (t) { return Math.round(t.总分平均 * 10) / 10; }),
        itemStyle: { color: BLUE }, lineStyle: { width: 2.5 },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(74,108,247,.22)' },
            { offset: 1, color: 'rgba(74,108,247,.02)' }
          ])
        },
        label: { show: true, position: 'top', color: DEEP, fontSize: 11 }
      }]
    });
  }

  // 各科走势
  var subs = (A.meta && A.meta.科目) || [];
  if (trend.length && subs.length) {
    var palette = ['#4a6cf7', '#f0a33a', '#22a06b', '#a855f7', '#e0567b', '#0ea5e9', '#8b8b4a', '#64748b'];
    chart(document.getElementById('cSubjTrend'), {
      animation: false,
      grid: { left: 52, right: 128, top: 30, bottom: 34 },
      tooltip: { trigger: 'axis' },
      legend: { orient: 'vertical', right: 8, top: 26, textStyle: { color: GREY, fontSize: 11 } },
      xAxis: {
        type: 'category', data: exams, boundaryGap: false,
        axisTick: { show: false }, axisLine: { lineStyle: { color: '#e3e9f2' } },
        axisLabel: { color: GREY, fontSize: 11, interval: 0 }
      },
      yAxis: {
        type: 'value', scale: true, splitLine: { lineStyle: { color: '#eef2f8' } },
        axisLabel: { color: GREY, fontSize: 10 }
      },
      series: subs.slice(0, 8).map(function (s, i) {
        return {
          name: s, type: 'line', smooth: true, symbol: 'circle', symbolSize: 5,
          data: trend.map(function (t) { return (t.各科 || {})[s]; }),
          itemStyle: { color: palette[i % palette.length] },
          lineStyle: { width: 2 }
        };
      })
    });
  }

  // 爬坡 / 滑落：按连续同向的场次数排
  var seqOf = function (s) {
    return exams.map(function (e) { return (s.各场总分 || {})[e]; });
  };
  function runLen(vals, dirUp) {
    var n = 0;
    for (var i = vals.length - 1; i > 0; i--) {
      var a = vals[i], b = vals[i - 1];
      if (a == null || b == null) break;
      if (dirUp ? a > b : a < b) n++; else break;
    }
    return n;
  }

  var people = (A.students || []).map(function (s) {
    var vals = seqOf(s);
    return {
      name: s.姓名, rank: s.名次, total: s.总分, vals: vals,
      up: runLen(vals, true), down: runLen(vals, false)
    };
  });

  var climb = people.filter(function (p) { return p.up >= 2; })
    .sort(function (a, b) { return b.up - a.up || a.total - b.total; }).slice(0, 5);
  var slide = people.filter(function (p) { return p.down >= 2; })
    .sort(function (a, b) { return b.down - a.down || b.total - a.total; }).slice(0, 5);

  function paint(el, rows, dir) {
    if (!el) return;
    if (!rows.length) {
      el.innerHTML = '<li class="mv-empty">没有连续' + (dir > 0 ? '进步的' : '下滑的') + '学生</li>';
      return;
    }
    el.innerHTML = rows.map(function (p) {
      var n = dir > 0 ? p.up : p.down;
      var cls = dir > 0 ? 'up' : 'down';
      var arrow = dir > 0 ? '↑' : '↓';
      var path = p.vals.map(function (v) { return v == null ? '—' : Math.round(v); }).join(' → ');
      return '<li class="mv-row tall">' +
        '<div class="mv-line1">' +
          '<span class="mv-name">' + p.name + '</span>' +
          '<span class="mv-num ' + cls + '">' + arrow + '连' + n + '场</span>' +
        '</div>' +
        '<div class="mv-path">' + path + '</div>' +
        '</li>';
    }).join('');
  }
  paint(document.getElementById('climbList'), climb, 1);
  paint(document.getElementById('slideList'), slide, -1);

  window.addEventListener('resize', function () {
    ['cTotal', 'cSubjTrend'].forEach(function (id) {
      var d = document.getElementById(id);
      if (!d) return;
      var i = echarts.getInstanceByDom(d);
      if (i) i.resize();
    });
  });
})();
