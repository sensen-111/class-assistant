"""计算模块：标准成绩表 -> analysis.json（唯一中间产物，渲染层只读它）

用法：python3 compute.py [数据文件] [输出json]
默认：data/fake_scores.csv -> 输出/analysis.json
"""
import csv
import json
import os
import statistics
import sys
from collections import defaultdict

SUBJECTS_FALLBACK = ["高数", "大学英语", "程序设计", "思政", "体育"]
META_COLS = {"学号", "姓名", "考试", "班级", "考号", "_满分"}
PASS_RATE = 0.6          # 及格线 = 本科满分 × 60%（100 分制就是 60）
EXCELLENT_RATE = 0.85    # 优秀线同理

src = sys.argv[1] if len(sys.argv) > 1 else "data/fake_scores.csv"
dst = sys.argv[2] if len(sys.argv) > 2 and not sys.argv[2].startswith("--") else "输出/analysis.json"

# --last N   只分析最近 N 场考试（默认全部）
# --exams A,B  只分析指定考试（按给的名字）
# --order A,B  手动指定考试先后（默认按文件名自然排序）
# --max N      最多分析 N 场（多了只留最近 N 场）
only_last, only_names, order_names, max_n = None, None, None, None
for a in sys.argv[1:]:
    if a.startswith("--last="):
        only_last = int(a.split("=", 1)[1])
    elif a.startswith("--exams="):
        only_names = [x.strip() for x in a.split("=", 1)[1].split(",") if x.strip()]
    elif a.startswith("--order="):
        order_names = [x.strip() for x in a.split("=", 1)[1].split(",") if x.strip()]
    elif a.startswith("--max="):
        max_n = int(a.split("=", 1)[1])

from loader import load_many, load_rows, scan_dir

if os.path.isdir(src):
    files = scan_dir(src)
    if not files:
        others = [f for f in os.listdir(src)
                  if f.lower().endswith((".xls", ".et", ".numbers"))]
        if others:
            raise SystemExit(
                f"这个文件夹里只有 {others[0]} 这类旧格式，读不了。\n"
                "请用 Excel 打开它 → 另存为「Excel 工作簿(*.xlsx)」→ 再放进来。"
            )
        raise SystemExit(
            f"这个文件夹里没有成绩文件：{src}\n"
            "支持 .xlsx / .xlsm / .csv；如果是 .xls（旧格式），请先用 Excel 另存为 .xlsx。"
        )
    rows = load_many(files)
    print(f"从目录读入 {len(files)} 个文件：{[os.path.basename(f) for f in files]}")
else:
    rows = load_rows(src)
if not rows:
    raise SystemExit("数据为空")

subjects = [c for c in rows[0].keys() if c not in META_COLS] or SUBJECTS_FALLBACK

# 每科满分：真实年级表里各科满分不一样（语文 150、生物 50…），不能一律按 100 算
subj_full = dict(rows[0].get("_满分") or {}) or {s: 100 for s in subjects}
for s in subjects:
    subj_full.setdefault(s, 100)
FULL = sum(subj_full[s] for s in subjects)
exams, seen = [], set()
for r in rows:
    e = r["考试"].strip()
    if e not in seen:
        seen.add(e)
        exams.append(e)

if only_names:
    missing = [n for n in only_names if n not in exams]
    if missing:
        raise SystemExit("这些考试名找不到：" + "、".join(missing) +
                         "\n可选的考试：" + "、".join(exams))
    exams = [e for e in exams if e in only_names]
elif only_last:
    exams = exams[-only_last:]

# --order：老师手动指定先后（GUI 里拖动/上移下移后传进来）
if order_names:
    unknown = [n for n in order_names if n not in exams]
    if unknown:
        raise SystemExit("--order 里这些考试名找不到：" + "、".join(unknown) +
                         "\n可选的考试：" + "、".join(exams))
    # 只调整 order 里点到的这几场，没点到的按原来的相对位置跟在后面
    picked = [e for e in order_names if e in exams]
    exams = picked + [e for e in exams if e not in picked]

# --max：一次最多分析几场（默认 4 场；超了只留最近的几场并提醒）
MAX_EXAMS = 4
if max_n and len(exams) > max_n:
    print(f"⚠️  这次放进来 {len(exams)} 场考试，最多一次分析 {max_n} 场，只用了最近的 {max_n} 场："
          + "、".join(exams[-max_n:]))
    exams = exams[-max_n:]
elif not only_names and not only_last and len(exams) > MAX_EXAMS:
    print(f"⚠️  这次放进来 {len(exams)} 场考试，一次最多分析 {MAX_EXAMS} 场，"
          f"默认只用了最近的 {MAX_EXAMS} 场："
          + "、".join(exams[-MAX_EXAMS:])
          + "\n    想换场次的话，用 --exams=考试名,考试名 指定，或者只放想分析的几个文件。")
    exams = exams[-MAX_EXAMS:]

info, data, missing = {}, defaultdict(dict), []
for r in rows:
    sid, name, exam = r["学号"].strip(), r["姓名"].strip(), r["考试"].strip()
    info[sid] = name
    rec = {}
    for s in subjects:
        v = (r.get(s) or "").strip()
        if v in ("", "缺", "缺考", "-", "—"):
            rec[s] = None
            missing.append({"考试": exam, "姓名": name, "科目": s})
        else:
            rec[s] = float(v)
    data[exam][sid] = rec

# 科目名对不上的场次：老师把「高数」改叫「高等数学」以后两边混着分析，这种场次一行
# 有效分数也取不到，留着只会让后面算出空报告（render_word 的 max() 曾在空列表上崩）。
# 先剔掉并明说，而不是带着一场空数据往下跑。
_blank = [e for e in exams
          if not any(rec[s] is not None for rec in data[e].values() for s in subjects)]
if _blank:
    print("⚠️  这些场次里没有一科能对上本次的科目（" + "、".join(subjects)
          + "），已跳过：" + "、".join(_blank))
    exams = [e for e in exams if e not in _blank]
if not exams:
    raise SystemExit("没有任何一场考试能和这次的科目对上。\n"
                     "本次的科目：" + "、".join(subjects) + "\n"
                     "对不上的场次：" + "、".join(_blank) + "\n"
                     "检查一下这些表的表头是不是同一套科目名。")


def total_of(rec):
    vals = [v for v in rec.values() if v is not None]
    return round(sum(vals), 1) if vals else 0.0


def rank_map(scores):
    ordered = sorted(scores.items(), key=lambda kv: -kv[1])
    out, last_v, last_r = {}, None, 0
    for i, (sid, v) in enumerate(ordered, start=1):
        if v != last_v:
            last_r, last_v = i, v
        out[sid] = last_r
    return out


totals = {e: {sid: total_of(rec) for sid, rec in data[e].items()} for e in exams}
ranks = {e: rank_map(totals[e]) for e in exams}
first, last = exams[0], exams[-1]

# 总分分布（按 50 分一档，满分 = 各科满分之和）
full = FULL
STEP = 50
n_buckets = (full + STEP - 1) // STEP
buckets = {i: 0 for i in range(n_buckets)}
for sid, t in totals[last].items():
    idx = min(int(t // STEP), n_buckets - 1)      # 超过满分也归到最后一档
    buckets[idx] += 1
dist = []
for i in range(n_buckets):
    lo = i * STEP
    hi = min((i + 1) * STEP - 1, full)
    dist.append({"区间": f"{lo}-{hi}", "人数": buckets[i]})

# 低分段（总分不到满分的 50%）：这些人比"中等偏上"更该被看见
low_line = full * 0.5
low_scorers = [{"姓名": info[sid], "总分": totals[last][sid]}
               for sid, t in totals[last].items() if t < low_line]
low_scorers.sort(key=lambda x: x["总分"])

exam_stats = {}
for e in exams:
    ss = {}
    for s in subjects:
        vals = [rec[s] for rec in data[e].values() if rec[s] is not None]
        if not vals:
            continue
        avg = sum(vals) / len(vals)
        _kfull = subj_full.get(s, 100) or 100
        ss[s] = {
            "平均分": round(avg, 1),
            "及格率": round(sum(1 for v in vals if v >= _kfull * PASS_RATE) / len(vals) * 100),
            "优秀率": round(sum(1 for v in vals if v >= _kfull * EXCELLENT_RATE) / len(vals) * 100),
            "标准差": round(statistics.pstdev(vals), 1) if len(vals) > 1 else 0.0,
            "最高": max(vals), "最低": min(vals), "人数": len(vals),
            "满分": _kfull,
        }
    tt = list(totals[e].values())
    exam_stats[e] = {
        "科目": ss,
        "总分平均": round(sum(tt) / len(tt), 1),
        "总分最高": max(tt), "总分最低": min(tt),
        "满分": full,
    }

# 单科 vs 总分 名次差 -> 偏科（正数=单科比总分靠前=强科；负数=靠后=弱科）
weak = []
weak_bad = []
for sid in data[last]:
    for s in subjects:
        sc = {k: (v[s] if v[s] is not None else 0) for k, v in data[last].items()}
        sr = rank_map(sc)[sid]
        gap = ranks[last][sid] - sr
        if gap >= 10:
            weak.append({"姓名": info[sid], "强项": s, "总名次": ranks[last][sid],
                         "单科名次": sr, "差距": gap})
        elif gap <= -10:
            weak_bad.append({"姓名": info[sid], "弱项": s, "总名次": ranks[last][sid],
                             "单科名次": sr, "差距": -gap})
weak.sort(key=lambda x: -x["差距"])
weak_bad.sort(key=lambda x: -x["差距"])

sids = sorted(ranks[last], key=lambda s: ranks[last][s])
prev = exams[-2] if len(exams) > 1 else None
students = []
for sid in sids:
    r_first = ranks[first].get(sid)
    r_last = ranks[last].get(sid)
    ch = (r_first - r_last) if (r_first is not None and r_last is not None) else None
    row = {
        "学号": sid, "姓名": info[sid],
        "名次": ranks[last][sid], "总分": totals[last][sid],
        "首次名次": r_first, "变化": ch,
        "各科": data[last][sid],
        # 每场考试的总分（附表要把「每次考试的具体分数」都列出来）
        "各场总分": {e: (totals[e].get(sid) if sid in data[e] else None) for e in exams},
    }
    if prev:
        # 上一场可能没这个人（转学、缺考、或那份表只是部分学生），不能硬取
        _pr = ranks[prev].get(sid)
        row["上次名次"] = _pr
        row["较上次"] = (_pr - ranks[last][sid]) if _pr is not None else None
        delta_s = {}
        _prev_rec = data[prev].get(sid) or {}
        for s2 in subjects:
            a2 = data[last][sid].get(s2)
            b2 = _prev_rec.get(s2)
            if a2 is not None and b2 is not None:
                delta_s[s2] = round(a2 - b2, 1)
        row["各科变化"] = delta_s
        if delta_s:
            bs = max(delta_s, key=lambda k: delta_s[k])
            row["提分科目"] = bs if delta_s[bs] > 0 else ""
    # 连续下滑场数 + 上一场考试名（用户要"是哪个上次"说清楚）
    _prev = exams[-2] if len(exams) > 1 else None
    if _prev:
        k = 0
        for _i in range(len(exams) - 1, 0, -1):
            _a = ranks[exams[_i - 1]].get(sid)
            _b = ranks[exams[_i]].get(sid)
            if _a is None or _b is None:
                break
            if _a - _b < 0:
                k += 1
            else:
                break
        row["上一场"] = _prev
        row["连续下滑"] = k
    students.append(row)

improved = sorted(students, key=lambda x: (x["变化"] is None, -(x["变化"] or 0)))[:8]

# 单科第一
subj_top = []
for sub in subjects:
    bs, bv = None, None
    for sid, rec in data[last].items():
        v = rec.get(sub)
        if v is not None and (bv is None or v > bv):
            bs, bv = sid, v
    if bs:
        subj_top.append({"科目": sub, "姓名": info[bs], "分数": bv})

# 稳健：各次名次波动 ≤5 且最好名次 ≤15
steady = []
for sid in info:
    rs = [ranks[e].get(sid) for e in exams]
    if all(r is not None for r in rs) and max(rs) - min(rs) <= 5 and min(rs) <= 15:
        steady.append({"姓名": info[sid], "名次": ranks[last][sid], "波动": max(rs) - min(rs)})
steady.sort(key=lambda x: (x["波动"], x["名次"]))
declined = sorted(students, key=lambda x: (x["变化"] is None, (x["变化"] or 0)))[:8]

# 回访：上一次报告会点名「较上一场退后 ≥6 名」的同学（见 render_word 谈心名单），
# 这次回头看他们怎么样——配合「越用越熟」的问候用，让老师觉得小助手是真记着人的。
back = {"状态": "不足", "上次点名": 0, "还退着": [], "回升": []}
if len(exams) >= 3:
    e_now, e_prev, e_before = exams[-1], exams[-2], exams[-3]
    flagged = []
    for sid in data[e_now]:
        if sid in ranks[e_prev] and sid in ranks[e_before]:
            d_prev = ranks[e_before][sid] - ranks[e_prev][sid]
            if d_prev <= -6:
                d_now = ranks[e_prev][sid] - ranks[e_now][sid]
                flagged.append({"姓名": info[sid], "上次变化": d_prev, "这次变化": d_now})
    still = sorted([x for x in flagged if x["这次变化"] < 0], key=lambda x: x["这次变化"])
    up = sorted([x for x in flagged if x["这次变化"] > 0], key=lambda x: -x["这次变化"])
    # 口径对齐报告：「上回点过名的」= 上回谈心名单取退后最多的 3 位（render_word 同规则）
    named = sorted(flagged, key=lambda x: x["上次变化"])[:3]
    back = {
        "状态": "有" if named else "无点名",
        "上次考试": e_prev, "回访的是": e_prev,
        "上次点名": len(named),
        "还退着": [x for x in still if x in named][:3], "还退着人数": len([x for x in still if x in named]),
        "回升": [x for x in up if x in named][:3], "回升人数": len([x for x in up if x in named]),
        "上次名单": [x["姓名"] for x in named],
    }

trend = []
for e in exams:
    es = exam_stats[e]
    trend.append({"考试": e, "总分平均": es["总分平均"],
                  "各科": {k: v["平均分"] for k, v in es["科目"].items()}})

trend_conclusion = ""
if len(trend) >= 2:
    d1, d2 = trend[0]["总分平均"], trend[-1]["总分平均"]
    gap = round(d2 - d1, 1)
    if gap >= 5:
        trend_conclusion = f"从{trend[0]['考试']}到{trend[-1]['考试']}，班级总分平均上升了 {gap} 分，整体在进步。"
    elif gap <= -5:
        trend_conclusion = f"从{trend[0]['考试']}到{trend[-1]['考试']}，班级总分平均下降了 {abs(gap)} 分，整体需要拉一把。"
    else:
        trend_conclusion = f"从{trend[0]['考试']}到{trend[-1]['考试']}，班级总分平均变化 {gap:+} 分，整体基本持平。"

result = {
    "meta": {
        "班级": (rows[0].get("班级", "").strip()
                 or os.environ.get("CLASSDASH_KLASS", "").strip()
                 or "未填写班级"),
        "考试": exams, "人数": len(info), "科目": subjects,
        "缺考记录数": len(missing), "满分": full,
        "各科满分": {s: subj_full.get(s, 100) for s in subjects},
        "口径": "总分=各科相加；缺考不计入总分并单独列出；名次并列取同名次",
        "生成": __import__("datetime").date.today().isoformat(),
    },
    # 只有一场时别写成「A → A」，封面看着像笔误
    "对比区间": first if first == last else f"{first} → {last}",
    "exam_stats": exam_stats,
    "dist": dist,
    "students": students,
    "improved": [{"姓名": s["姓名"], "变化": s["变化"], "提分科目": s.get("提分科目", ""),
                  "提分幅度": s.get("各科变化", {}).get(s.get("提分科目", ""), 0)}
                 for s in improved if (s.get("变化") or 0) > 0],
    "declined": [{"姓名": s["姓名"], "变化": s["变化"], "提分科目": s.get("提分科目", "")}
                 for s in declined if (s.get("变化") or 0) < 0],
    "weak": weak[:15],
    "weak_bad": weak_bad[:15],
    "missing": missing,
    "trend": trend,
    "趋势结论": trend_conclusion,
    "低分段": low_scorers[:10],
    "低分段人数": len(low_scorers),
    "满分": full,
    "单科第一": subj_top,
    "稳健": steady[:3],
    "回访": back,
    "总分第一": students[0]["姓名"] if students else "",
}

os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
json.dump(result, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"analysis.json 已生成 -> {dst}")
print(f"班级={result['meta']['班级']} 人数={len(info)} 考试={exams} 缺考={len(missing)}")
