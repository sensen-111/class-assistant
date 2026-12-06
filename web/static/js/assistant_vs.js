/* 班级对对碰：学科雷达（本班 vs 可选对比对象）+ 各班平均总分 + 单科均分对比 */
(function () {
  var el = document.getElementById('vsData');
  if (!el || !window.echarts) return;
  var D;
  try { D = JSON.parse(el.textContent); } catch (e) { return; }
  if (!D) return;

  var me = D.me || { subjects: {}, name: '本班', total: 0 };
  var peers = D.peers || {};
  var subs = (D.subjects && D.subjects.length) ? D.subjects : Object.keys(me.subjects || {});
  var digests = (D.digests || []).filter(function (d) { return d.people > 0; });
  var others = digests.filter(function (d) { return d.id !== D.cur; });

  function init(dom) {
    var ins = echarts.init(dom, null, { renderer: 'svg' });
    window.addEventListener('resize', function () { ins.resize(); });
    return ins;
  }

  /* ---- 学科雷达：对比对象可选「其余班平均」或某一个班 ---- */
  var radarIns = null;
  var radarDom = document.getElementById('vsRadar');

  function peerSeries(key) {
    if (key === 'avg') return { name: D.peersLabel || '全部班级平均', vals: peers };
    var d = null;
    for (var i = 0; i < others.length; i++) if (others[i].id === key) d = others[i];
    return d ? { name: d.name, vals: d.subjects } : { name: D.peersLabel || '全部班级平均', vals: peers };
  }

  function drawRadar(key) {
    if (!radarDom || !subs.length) return;
    var pr = peerSeries(key);
    var peak = 1;
    subs.forEach(function (s) {
      peak = Math.max(peak, me.subjects[s] || 0, pr.vals[s] || 0);
    });
    var maxV = Math.min(150, Math.ceil(peak * 1.08 / 5) * 5);
    if (!radarIns) radarIns = init(radarDom);
    radarIns.setOption({
      animation: false,
      color: ['#4a6cf7', '#eaa9a9'],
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
          { value: subs.map(function (s) { return pr.vals[s] || 0; }), name: pr.name,
            areaStyle: { opacity: 0.12 }, lineStyle: { width: 1.5, type: 'dashed' } }
        ]
      }]
    }, true);
  }

  var peerSel = document.getElementById('vsPeer');
  if (peerSel) {
    var opts = ['<option value="avg">' + (D.peersLabel || '全部班级平均') + '</option>'];
    others.forEach(function (d) { opts.push('<option value="' + d.id + '">' + d.name + '</option>'); });
    peerSel.innerHTML = opts.join('');
    peerSel.addEventListener('change', function () { drawRadar(peerSel.value); });
    drawRadar('avg');
  }

  /* ---- 各班平均总分 ---- */
  var totalDom = document.getElementById('vsTotal');
  if (totalDom) {
    init(totalDom).setOption({
      animation: false,
      grid: { left: 54, right: 20, top: 26, bottom: 38 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' },
                 formatter: function (ps) { return ps[0].name + '<br/>平均总分 ' + ps[0].value + ' 分'; } },
      xAxis: { type: 'category', data: digests.map(function (d) { return d.name; }),
               axisLabel: { color: '#8a97ad', fontSize: 11, interval: 0, rotate: digests.length > 4 ? 18 : 0 },
               axisTick: { show: false }, axisLine: { lineStyle: { color: '#e6edf7' } } },
      yAxis: { type: 'value', min: 0,
               axisLabel: { color: '#8a97ad', fontSize: 11 },
               splitLine: { lineStyle: { color: '#f0f4fa' } } },
      series: [{
        type: 'bar',
        barMaxWidth: 46,
        data: digests.map(function (d) {
          var on = d.id === D.cur;
          return { value: d.total || 0,
                   itemStyle: { color: on ? '#4a6cf7' : '#bcd2f0', borderRadius: [4, 4, 0, 0] } };
        }),
        label: { show: true, position: 'top', color: '#3c4a63', fontSize: 11 },
        markLine: {
          silent: true, symbol: 'none',
          lineStyle: { color: '#e58f8f', type: 'dashed' },
          label: { show: false },
          data: [{ type: 'average' }]
        }
      }]
    });
  }

  /* ---- 各科均分对比：一次只画一科，科目可切 ---- */
  var subjIns = null;
  var subjDom = document.getElementById('vsSubjBar');

  function drawSubj(subj) {
    if (!subjDom || !subj) return;
    var vals = digests.map(function (d) { return (d.subjects && d.subjects[subj]) || 0; });
    if (!subjIns) subjIns = init(subjDom);
    subjIns.setOption({
      animation: false,
      grid: { left: 54, right: 20, top: 26, bottom: 38 },
      tooltip: { trigger: 'axis', axisPointer: { type: 'shadow' },
                 formatter: function (ps) { return ps[0].name + '<br/>' + subj + '均分 ' + ps[0].value + ' 分'; } },
      xAxis: { type: 'category', data: digests.map(function (d) { return d.name; }),
               axisLabel: { color: '#8a97ad', fontSize: 11, interval: 0, rotate: digests.length > 4 ? 18 : 0 },
               axisTick: { show: false }, axisLine: { lineStyle: { color: '#e6edf7' } } },
      yAxis: { type: 'value', min: 0,
               axisLabel: { color: '#8a97ad', fontSize: 11 },
               splitLine: { lineStyle: { color: '#f0f4fa' } } },
      series: [{
        type: 'bar',
        barMaxWidth: 46,
        data: digests.map(function (d, i) {
          var on = d.id === D.cur;
          return { value: vals[i],
                   itemStyle: { color: on ? '#4a6cf7' : '#bcd2f0', borderRadius: [4, 4, 0, 0] } };
        }),
        label: { show: true, position: 'top', color: '#3c4a63', fontSize: 11 },
        markLine: {
          silent: true, symbol: 'none',
          lineStyle: { color: '#e58f8f', type: 'dashed' },
          label: { show: false },
          data: [{ type: 'average' }]
        }
      }]
    }, true);
  }

  var subjSel = document.getElementById('vsSubj');
  if (subjSel && subs.length) {
    subjSel.innerHTML = subs.map(function (s) {
      return '<option value="' + s + '">' + s + '</option>';
    }).join('');
    subjSel.addEventListener('change', function () { drawSubj(subjSel.value); });
    drawSubj(subs[0]);
  }
})();
