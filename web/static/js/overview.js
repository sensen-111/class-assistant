/* 概览页：三张建议卡 + 两张图 + 右侧排名/课表 + 底部大成绩表 */
(function () {
  'use strict';

  var raw = document.getElementById('ovData');
  var A = null;
  try { A = JSON.parse((raw && raw.textContent || '').trim() || 'null'); } catch (e) { A = null; }
  if (!A) return;

  var meta = A.meta || {};
  var exams = meta['考试'] || [];
  var subjects = meta['科目'] || [];
  var fulls = meta['各科满分'] || {};
  var trend = A.trend || [];
  var students = (A.students || []).slice();

  var NAVY = '#1b3a5c', BLUE = '#4a6cf7', GREEN = '#22c55e', RED = '#ef4444', GREY = '#98a6bd';

  function hasECharts(id) {
    return typeof window.echarts !== 'undefined' && document.getElementById(id);
  }

  /* ---------------- 图 1：总分走势 ---------------- */
  if (hasECharts('chartTrend')) {
    var c1 = echarts.init(document.getElementById('chartTrend'));
    c1.setOption({
      grid: { left: 64, right: 30, top: 24, bottom: 40 },
      tooltip: { trigger: 'axis' },
      xAxis: {
        type: 'category', boundaryGap: false,
        data: trend.map(function (t) { return t['考试']; }),
        axisLine: { lineStyle: { color: '#dfe6f1' } },
        axisLabel: { color: '#5b6b85', fontSize: 12 }
      },
      yAxis: {
        type: 'value', scale: true,
        axisLabel: { color: '#8a97ad', fontSize: 12 },
        splitLine: { lineStyle: { color: '#f0f4fa' } }
      },
      series: [{
        name: '总分平均',
        type: 'line', smooth: true, symbolSize: 7,
        data: trend.map(function (t, i) {
          // 第一个点贴着 y 轴，标签放右边才不会压住刻度
          return {
            value: t['总分平均'],
            label: { show: true, position: i === 0 ? 'right' : 'top', color: NAVY, fontSize: 12 }
          };
        }),
        itemStyle: { color: BLUE },
        lineStyle: { width: 3, color: BLUE },
        areaStyle: {
          color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
            { offset: 0, color: 'rgba(74,108,247,.22)' },
            { offset: 1, color: 'rgba(74,108,247,0)' }
          ])
        }
      }]
    });
    window.addEventListener('resize', function () { c1.resize(); });
  }

  /* ---------------- 图 2：各科平均分（最后一场） ---------------- */
  if (hasECharts('chartSubj')) {
    var last = exams.length ? exams[exams.length - 1] : '';
    var st = (A['exam_stats'] || {})[last] || {};
    var subjMap = st['科目'] || {};
    var names = subjects.filter(function (s) { return subjMap[s]; });
    var vals = names.map(function (s) { return subjMap[s]['平均分']; });
    var caps = names.map(function (s) { return fulls[s] || 100; });

    var c2 = echarts.init(document.getElementById('chartSubj'));
    c2.setOption({
      grid: { left: 48, right: 24, top: 24, bottom: 40 },
      tooltip: {
        trigger: 'axis',
        formatter: function (p) {
          var i = p[0].dataIndex;
          return p[0].name + '：平均 ' + p[0].value + ' 分 / 满分 ' + caps[i] +
            '（得分率 ' + Math.round(p[0].value / caps[i] * 100) + '%）';
        }
      },
      xAxis: {
        type: 'category', data: names,
        axisLine: { lineStyle: { color: '#dfe6f1' } },
        axisLabel: { color: '#5b6b85', fontSize: 12 }
      },
      yAxis: {
        type: 'value',
        axisLabel: { color: '#8a97ad', fontSize: 12 },
        splitLine: { lineStyle: { color: '#f0f4fa' } }
      },
      series: [{
        type: 'bar', barWidth: '46%',
        data: vals.map(function (v, i) {
          // 得分率低于 60% 的科目红一点，提醒该重讲
          return {
            value: v,
            itemStyle: {
              color: (v / caps[i]) < 0.6 ? '#f0a8a8' : '#8fb3e8',
              borderRadius: [6, 6, 0, 0]
            }
          };
        }),
        label: { show: true, position: 'top', color: NAVY, fontSize: 12 }
      }]
    });
    window.addEventListener('resize', function () { c2.resize(); });
  }

  /* ---------------- 右栏：排名 ---------------- */
  students.sort(function (a, b) { return (a['名次'] || 9999) - (b['名次'] || 9999); });
  var rankBox = document.getElementById('rankList');
  if (rankBox) {
    rankBox.innerHTML = students.map(function (s) {
      var d = s['较上次'];
      var move = '';
      if (typeof d === 'number' && d !== 0) {
        move = d > 0
          ? '<span class="mv up">↑' + d + '</span>'
          : '<span class="mv down">↓' + (-d) + '</span>';
      } else {
        move = '<span class="mv flat">—</span>';
      }
      return '<div class="rank-row">' +
        '<span class="rank-no">' + (s['名次'] || '—') + '</span>' +
        '<span class="rank-name" title="' + (s['姓名'] || '') + '">' + (s['姓名'] || '') + '</span>' +
        '<span class="rank-score">' + (s['总分'] != null ? s['总分'] : '—') + '</span>' +
        move + '</div>';
    }).join('');
  }

  /* ---------------- 右栏 tab：排名 / 课表 ---------------- */
  var tt = null;
  try {
    var ttRaw = document.getElementById('ttData');
    tt = JSON.parse((ttRaw && ttRaw.textContent || '').trim() || 'null');
  } catch (e) { tt = null; }

  function renderTimetable(t) {
    var box = document.getElementById('ttBox');
    if (!box || !t) return;
    // 今天星期几 —— cols 顺序是 周一…周六…周日
    var d = new Date().getDay();
    var idx = d === 0 ? 6 : d - 1;
    var dayName = (t.cols && t.cols[idx]) || '';
    var items = [];
    (t.rows || []).forEach(function (r) {
      if (r.break) return;
      var v = (r.cells || [])[idx];
      if (!v) return;
      var parts = (r.time || '').split('|');
      items.push({ name: parts[0], when: parts[1] || '', subject: v });
    });

    var html = '<p class="tt-head">今天 · ' + dayName + '</p>';
    if (!items.length) {
      html += '<p class="tt-none">今天没有课</p>';
    } else {
      html += '<ul class="tt-list">' + items.map(function (it) {
        return '<li><span class="tt-when">' + it.when + '</span>' +
          '<span class="tt-subj">' + it.subject + '</span>' +
          '<span class="tt-name">' + it.name + '</span></li>';
      }).join('') + '</ul>';
    }
    box.innerHTML = html;
  }

  function renderNoTimetable() {
    var box = document.getElementById('ttBox');
    if (!box) return;
    box.innerHTML = '<p class="tt-none">目前还没有导入课表</p>' +
      '<a class="tt-go" href="/timetable">去导入（那里能下模板）→</a>';
  }

  if (tt) { renderTimetable(tt); } else { renderNoTimetable(); }

  var tabs = document.querySelectorAll('.ov-tab');
  var ttBox = document.getElementById('ttBox');
  tabs.forEach(function (btn) {
    btn.addEventListener('click', function () {
      tabs.forEach(function (b) { b.classList.remove('on'); });
      btn.classList.add('on');
      var toRank = btn.getAttribute('data-t') === 'rank';
      if (rankBox) rankBox.hidden = !toRank;
      if (ttBox) ttBox.hidden = toRank;
    });
  });

  /* ---------------- 底部大表：名次 / 姓名 / 各场总分 / 较上次 ---------------- */
  var tbl = document.getElementById('scoreTable');
  if (tbl) {
    var head = '<thead><tr><th class="c-no">名次</th><th class="c-name">姓名</th>' +
      exams.map(function (e) { return '<th>' + e + '</th>'; }).join('') +
      '<th class="c-move">较上次</th></tr></thead>';

    var body = students.map(function (s) {
      var per = s['各场总分'] || {};
      var cells = exams.map(function (e, i) {
        var v = per[e];
        if (v == null) return '<td class="num empty">—</td>';
        var cls = 'num';
        if (i > 0) {
          var pv = per[exams[i - 1]];
          if (pv != null && v !== pv) cls += v > pv ? ' up' : ' down';
        }
        return '<td class="' + cls + '">' + v + '</td>';
      }).join('');
      var d = s['较上次'];
      var mv = '<td class="c-move">';
      if (typeof d === 'number' && d !== 0) {
        mv += d > 0 ? '<span class="mv up">↑' + d + '</span>'
                    : '<span class="mv down">↓' + (-d) + '</span>';
      } else {
        mv += '<span class="mv flat">—</span>';
      }
      mv += '</td>';
      return '<tr><td class="c-no">' + (s['名次'] || '—') + '</td>' +
        '<td class="c-name">' + (s['姓名'] || '') + '</td>' + cells + mv + '</tr>';
    }).join('');

    tbl.innerHTML = head + '<tbody>' + body + '</tbody>';
  }
})();
