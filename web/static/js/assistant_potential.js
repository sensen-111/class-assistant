/* 潜力生挖掘：总分低于班平均、且最近连续进步 */
(function () {
  var box = document.getElementById('apData');
  if (!box) return;
  var A = JSON.parse(box.textContent || '{}');
  if (!A.meta) return;

  var exams = A.meta.考试 || [];
  var people = A.students || [];
  var avg = (A.trend && A.trend.length) ? A.trend[A.trend.length - 1].总分平均 : 0;

  // 末尾连升几场（相邻两场分数都在涨）
  function streak(s) {
    var vals = exams.map(function (e) { return (s.各场总分 || {})[e]; });
    var n = 0;
    for (var i = vals.length - 1; i > 0; i--) {
      var a = vals[i], b = vals[i - 1];
      if (a == null || b == null) break;
      if (a > b) n++; else break;
    }
    return { n: n, vals: vals };
  }

  var pot = people.map(function (s) {
    var r = streak(s);
    return { s: s, up: r.n, vals: r.vals };
  }).filter(function (p) {
    return p.up >= 2 && p.s.总分 != null && p.s.总分 < avg;
  }).sort(function (a, b) {
    return b.up - a.up || a.s.总分 - b.s.总分;
  });

  var note = document.getElementById('potNote');
  if (note) {
    note.textContent = pot.length ? pot.length + ' 人' : '暂时没有';
  }

  var grid = document.getElementById('potGrid');
  if (!grid) return;

  if (!pot.length) {
    grid.innerHTML = '<div class="pot-empty">这次的数据里没有「总分低于平均、又连涨两场以上」的学生。' +
      '要么是整体都在退，要么样本还不够多——等下一场再看。</div>';
    return;
  }

  grid.innerHTML = pot.map(function (p) {
    var s = p.s;
    var nums = p.vals.filter(function (v) { return v != null; });
    var lo = Math.min.apply(null, nums);
    var hi = Math.max.apply(null, nums);
    var span = (hi - lo) || 1;
    var bars = p.vals.map(function (v) {
      // 每张卡按自己的最低/最高自适应：看的是「一直在涨」这个形状，
      // 绝对分在下面那行文字里写着，不必让不同学生之间可比
      var h = v == null ? 0 : Math.round(24 + (v - lo) / span * 76);
      var cls = v == null ? 'none' : 'ok';
      return '<span class="pot-bar ' + cls + '" style="height:' + h + '%" title="' +
        (v == null ? '缺考' : Math.round(v) + ' 分') + '"></span>';
    }).join('');
    var seq = p.vals.map(function (v) { return v == null ? '—' : Math.round(v); }).join(' → ');
    var gap = Math.round((avg - s.总分) * 10) / 10;
    return '<div class="pot-card">' +
      '<div class="pot-head">' +
        '<span class="pot-name">' + s.姓名 + '</span>' +
        '<span class="pot-badge">连涨 ' + p.up + ' 场</span>' +
      '</div>' +
      '<div class="pot-bars">' + bars + '</div>' +
      '<div class="pot-seq">' + seq + '</div>' +
      '<div class="pot-foot">第 ' + s.名次 + ' 名 · 总分 ' + Math.round(s.总分) +
        ' · 差班平均 ' + gap + ' 分</div>' +
      '</div>';
  }).join('');
})();
