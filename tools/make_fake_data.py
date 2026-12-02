"""生成 50 个假学生的 3 次考试数据（纯标准库，无需 pandas）。
输出：data/fake_scores.csv
列：学号,姓名,考试,高数,大学英语,程序设计,思政,体育
"""
import csv
import os
import random

random.seed(20261130)

SUBJECTS = ["高数", "大学英语", "程序设计", "思政", "体育"]
EXAMS = ["第一次月考", "期中", "第二次月考"]

XING = list("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜")
MING = ["浩然", "子涵", "雨欣", "梓萱", "宇航", "思远", "佳怡", "明轩", "诗琪", "俊杰",
        "雅静", "天宇", "欣怡", "泽宇", "梦瑶", "子豪", "若曦", "嘉豪", "静怡", "博文",
        "晓彤", "一鸣", "书瑶", "皓轩", "婉清", "睿泽", "清扬", "亦凡", "嘉琪", "子墨"]

names = set()
while len(names) < 50:
    names.add(random.choice(XING) + random.choice(MING))
names = sorted(names)


def clip(x):
    return max(0, min(100, int(round(x))))


students = []
for i, name in enumerate(names, start=1):
    base = random.gauss(72, 11)
    talent = {s: random.gauss(0, 7) for s in SUBJECTS}
    talent["体育"] = random.gauss(6, 6)          # 体育普遍偏高
    talent["高数"] = random.gauss(-4, 8)          # 高数普遍偏低
    drift = 0.0
    trend = random.gauss(0, 1.6)                  # 每人自己的升降趋势
    for exam in EXAMS:
        drift += trend + random.gauss(0, 2)
        row = {"学号": f"2024{i:04d}", "姓名": name, "班级": "示例大学 软件工程2班", "考试": exam}
        for s in SUBJECTS:
            if random.random() < 0.02:           # 约 2% 缺考
                row[s] = "缺"
            else:
                row[s] = clip(base + talent[s] + drift + random.gauss(0, 5))
        students.append(row)

os.makedirs("data", exist_ok=True)
path = os.path.join("data", "fake_scores.csv")
with open(path, "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=["学号", "姓名", "班级", "考试"] + SUBJECTS)
    w.writeheader()
    w.writerows(students)
print(f"已生成 {len(students)} 行 -> {path}")
