"""V0.1 成绩分析：纯标准库（不装 pandas、不调用 AI），产出 Markdown 报告。
输入：data/fake_scores.csv   输出：报告/V0.1-成绩分析.md
"""
import csv
import os
from collections import defaultdict

SUBJECTS = ["高数", "大学英语", "程序设计", "思政", "体育"]
EXAMS = ["第一次月考", "期中", "第二次月考"]
PASS = 60

rows = list(csv.DictReader(open("data/fake_scores.csv", encoding="utf-8-sig")))

# ---------- 清洗：缺考缺值统一成 None，并记下来 ----------
data = defaultdict(dict)      # (考试) -> {学号: {...}}
info = {}                     # 学号 -> 姓名
missing = []                  # (考试, 姓名, 科目)
for r in rows:
    sid, name, exam = r["学号"], r["姓名"], r["考试"]
    info[sid] = name
    rec = {}
    for s in SUBJECTS:
        v = (r[s] or "").strip()
        if v in ("", "缺", "缺考", "-"):
            rec[s] = None
            missing.append((exam, name, s))
        else:
            rec[s] = float(v)
    data[exam][sid] = rec


def total_of(rec):
    vals = [v for v in rec.values() if v is not None]
    return sum(vals) if vals else 0.0


def rank_map(scores):
    """分数越高名次越前；并列同名次。返回 学号 -> 名次"""
    ordered = sorted(scores.items(), key=lambda kv: -kv[1])
    out, last_v, last_r = {}, None, 0
    for i, (sid, v) in enumerate(ordered, start=1):
        if v != last_v:
            last_r, last_v = i, v
        out[sid] = last_r
    return out


# ---------- 每次考试的排名 ----------
totals = {}
for exam in EXAMS:
    totals[exam] = {sid: total_of(rec) for sid, rec in data[exam].items()}
ranks = {exam: rank_map(totals[exam]) for exam in EXAMS}

first, last = EXAMS[0], EXAMS[-1]
delta = {sid: ranks[first][sid] - ranks[last][sid] for sid in info}   # 正数=进步

# ---------- 单科统计 ----------
subj_stats = {}
for exam in EXAMS:
    for s in SUBJECTS:
        vals = [rec[s] for rec in data[exam].values() if rec[s] is not None]
        if not vals:
            continue
        subj_stats[(exam, s)] = {
            "avg": sum(vals) / len(vals),
            "pass": sum(1 for v in vals if v >= PASS) / len(vals) * 100,
            "max": max(vals), "min": min(vals), "n": len(vals),
        }

# ---------- 偏科：单科名次 与 总分名次 的差 ----------
weak = []
for sid in info:
    subj_rank = {}
    for s in SUBJECTS:
        sc = {k: (v[s] if v[s] is not None else 0) for k, v in data[last].items()}
        subj_rank[s] = rank_map(sc)[sid]
    for s in SUBJECTS:
        gap = ranks[last][sid] - subj_rank[s]      # 正数=这科明显强于整体
        if gap >= 10:
            weak.append((info[sid], s, ranks[last][sid], subj_rank[s], gap))

os.makedirs("报告", exist_ok=True)
lines = []
A = lines.append

A(f"# 班级成绩分析（V0.1 · 纯计算，未用 AI）\n")
A(f"- 班级人数：{len(info)}")
A(f"- 考试场次：{' / '.join(EXAMS)}")
A(f"- 缺考记录：{len(missing)} 条")
A(f"- 口径：总分 = 五科相加；缺考科目不计入总分但单独标注；排名并列同名次\n")

A("## 一、班级整体（最近一次：" + last + "）\n")
A("| 科目 | 平均分 | 及格率 | 最高 | 最低 |")
A("|---|---|---|---|---|")
for s in SUBJECTS:
    st = subj_stats[(last, s)]
    A(f"| {s} | {st['avg']:.1f} | {st['pass']:.0f}% | {st['max']:.0f} | {st['min']:.0f} |")

A("\n## 二、总分排名与升降（" + first + " → " + last + "）\n")
A("| 名次 | 姓名 | 总分 | 较首次 |")
A("|---|---|---|---|")
order = sorted(ranks[last].items(), key=lambda kv: kv[1])
for sid, rk in order:
    up = delta[sid]
    tag = f"↑{up}" if up > 0 else (f"↓{-up}" if up < 0 else "—")
    A(f"| {rk} | {info[sid]} | {totals[last][sid]:.0f} | {tag} |")

A("\n## 三、进步 / 退步前十\n")
up = sorted(info, key=lambda sid: -delta[sid])[:10]
down = sorted(info, key=lambda sid: delta[sid])[:10]
A("**进步**：" + "、".join(f"{info[s]}(↑{delta[s]})" for s in up if delta[s] > 0))
A("\n**退步**：" + "、".join(f"{info[s]}(↓{-delta[s]})" for s in down if delta[s] < 0))

A("\n## 四、偏科提醒（单科名次比总分名次靠前 10 名以上）\n")
if weak:
    A("| 姓名 | 强项科目 | 总名次 | 单科名次 | 差距 |")
    A("|---|---|---|---|---|")
    for row in sorted(weak, key=lambda x: -x[4])[:15]:
        A("| {} | {} | {} | {} | +{} |".format(*row))
else:
    A("（无）")

A("\n## 五、缺考名单（需老师确认）\n")
if missing:
    for exam, name, s in missing:
        A(f"- {exam} · {name} · {s}")
else:
    A("（无）")

out = os.path.join("报告", "V0.1-成绩分析.md")
open(out, "w", encoding="utf-8").write("\n".join(lines) + "\n")

print("报告已生成 ->", out)
print("人数:", len(info), "| 缺考:", len(missing), "| 偏科提醒:", len(weak))
print("最近一次第一:", info[order[0][0]], totals[last][order[0][0]])
print("进步最多:", info[up[0]], "+", delta[up[0]])
