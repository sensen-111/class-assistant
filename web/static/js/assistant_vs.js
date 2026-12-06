/* 班级对对碰：学科雷达（本班 vs 其他班平均）+ 各班平均总分 */
(function () {
  var el = document.getElementById('vsData');
  if (!el || !window.echarts) return;
  var D;
  try { D = JSON.parse(el.textContent); } catch (e) { return; }
  if (!D) return;

  var me = D.me || { subjects: {}, name: '本班', total: 0 };
  var peers = D.peers || {};
  var subs = (D.subjects && D.subjects.length) ? D.subjects : Object.keys(me.subjects || {});

  function init(dom) {
    var ins = echarts.init(dom, null, { renderer: 'svg' });
    window.addEventListener('resize', function () { ins.resize(); });
    return ins;
  }

  /* ---- 学科雷达：两个系列，指标是五科平均分 ---- */
  var radarDom = document.getElementById('vsRadar');
  if (radarDom && subs.length) {
    var maxV = 100;
    var all = subs.map(function (s) { return Math.max(me.subjects[s] || 0, peers[s] || 0); });
    var peak = Math.max.apply(null, all.concat([1]));
    maxV = Math.min(150, Math.ceil(peak * 1.08 / 5) * 5);   // 收紧一点，几个班的差异才看得出来
    init(radarDom).setOption({
      animation: false,
      color: ['#4a6cf7', '#f0a8a8'],
      tooltip: { trigger: 'item' },
      legend: { bottom: 0, itemWidth: 10, itemHeight: 10, textStyle: { color: '#7b879b', fontSize: 11 } },
      radar: {
        center: ['50%', '46%'],
        radius: '62%',
        indicator: subs.map(function (s) { return { name: s, max: maxV }; }),
        axisName: { color: '#5b6880', fontSize: 11.5 },
        splitLine: { lineStyle: { color: '#e6edf7' } },
        splitArea: { areaStyle: { color: ['#fbfdff', '#f6faff'] } },
        axisLine: { lineStyle: { color: '#e6edf7' } }
      },
      series: [{
        type: 'radar',
        symbolSize: 4,
        data: [
          { value: subs.map(function (s) { return me.subjects[s] || 0; }), name: me.name,
            areaStyle: { opacity: 0.28 }, lineStyle: { width: 1.8 } },
          { value: subs.map(function (s) { return peers[s] || 0; }), name: '其他班平均',
            areaStyle: { opacity: 0.1 }, lineStyle: { width: 1.5, type: 'dashed' } }
        ]
      }]
    });
  }

  /* ---- 各班平均总分：一根柱子一个班，本班高亮 ---- */
  var totalDom = document.getElementById('vsTotal');
  if (totalDom) {
    var list = (D.digests || []).filter(function (d) { return d.people > 0; });
    var names = list.map(function (d) { return d.name; });
    var vals = list.map(function (d) { return d.total || 0; });
    init(totalDom).setOption({
      animation: false,
      grid: { left: 54, right: 20, top: 26, bottom: 38 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' },
                 formatter: function (ps) {
                   var p = ps[0];
                   return p.name + '<br/>平均总分 ' + p.value + ' 分';
                 } },
      xAxis: { type: 'category', data: names,
               axisLabel: { color: '#8a97ad', fontSize: 11, interval: 0, rotate: names.length > 4 ? 18 : 0 },
               axisTick: { show: false }, axisLine: { lineStyle: { color: '#e6edf7' } } },
      yAxis: { type: 'value', min: 0,
               axisLabel: { color: '#8a97ad', fontSize: 11 },
               splitLine: { lineStyle: { color: '#f0f4fa' } } },
      series: [{
        type: 'bar',
        barMaxWidth: 46,
        data: list.map(function (d) {
          var on = d.id === D.cur;
          return { value: d.total || 0,
                   itemStyle: { color: on ? '#4a6cf7' : '#bcd2f0', borderRadius: [4, 4, 0, 0] } };
        }),
        label: { show: true, position: 'top', color: '#3c4a63', fontSize: 11 },
        markLine: {
          silent: true, symbol: 'none',
          lineStyle: { color: '#e58f8f', type: 'dashed' },
          label: { formatter: '各班平均 {c}', color: '#b4494a', fontSize: 11, position: 'insideStartTop' },
          data: [{ type: 'average' }]
        }
      }]
    });
  }
})();
