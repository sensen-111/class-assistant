"""自查（单文件，不依赖项目里任何模块）
用法：python 自检.py 原始数据
"""
import csv
import os
import sys


def read_one(path):
    """读 csv 或 xlsx，返回 list[dict]"""
    if path.lower().endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.active
        data = [list(r) for r in ws.iter_rows(values_only=True)]
        head_i = 0
        for i, r in enumerate(data[:15]):
            cells = [str(c or "").strip() for c in r]
            if any("姓名" in c for c in cells) and any(("考试" in c or "学号" in c) for c in cells):
                head_i = i
                break
        head = [str(c or "").strip() for c in data[head_i]]
        out = []
        for r in data[head_i + 1:]:
            if not any(r):
                continue
            d = {k: ("" if v is None else str(v)) for k, v in zip(head, r) if k}
            if d.get("姓名") or d.get("学号"):
                out.append(d)
        return out
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            return list(csv.DictReader(open(path, encoding=enc)))
        except UnicodeDecodeError:
            continue
    return []


folder = sys.argv[1] if len(sys.argv) > 1 else "原始数据"
print("=" * 46)
print("检查目录：", os.path.abspath(folder))
print("=" * 46)

if not os.path.isdir(folder):
    sys.exit("这不是一个文件夹：" + folder)

files = [os.path.join(folder, f) for f in sorted(os.listdir(folder))
         if f.lower().endswith((".xlsx", ".xlsm", ".csv")) and not f.startswith("~$")]
print("发现 %d 个成绩文件：" % len(files))
for f in files:
    print("   -", os.path.basename(f))
if not files:
    sys.exit("\n没有成绩文件。先把 Excel 放进这个文件夹。")

rows, exams, seen, people = [], [], set(), set()
for f in files:
    part = read_one(f)
    print("     %s -> %d 条" % (os.path.basename(f), len(part)))
    rows += part
for r in rows:
    e = (r.get("考试") or "").strip() or "未命名考试"
    if e not in seen:
        seen.add(e)
        exams.append(e)
    people.add((r.get("学号"), r.get("姓名")))

print()
print("合并后：%d 条记录 / %d 名学生 / %d 场考试" % (len(rows), len(people), len(exams)))
for i, e in enumerate(exams, 1):
    n = sum(1 for r in rows if ((r.get("考试") or "").strip() or "未命名考试") == e)
    print("   %d. %s：%d 条" % (i, e, n))

if os.path.exists("输出/analysis.json"):
    import json
    a = json.load(open("输出/analysis.json", encoding="utf-8"))
    used = a["meta"]["考试"]
    print()
    print("上次生成的报告用了：", used)
    if len(used) < len(exams):
        print("⚠ 数据 %d 场、报告 %d 场 —— 被截断了！检查 GUI 有没有写死 --last" % (len(exams), len(used)))
    else:
        print("✓ 报告用满全部 %d 场" % len(used))
else:
    print()
    print("（还没生成过报告）")
