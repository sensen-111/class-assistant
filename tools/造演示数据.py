"""生成一套演示用假数据：4 场考试 + 1 个格式不规整的文件"""
import os
import random

import openpyxl

random.seed(20261201)
SUBJECTS = ["高数", "大学英语", "程序设计", "思政", "体育"]
EXAMS = ["第一次月考", "期中", "第二次月考", "期末模拟"]
# 每场考试的「整体难度修正」：期中卷子难、期末模拟偏易，真实考试就是这样
EXAM_HARD = {"第一次月考": 0, "期中": -7, "第二次月考": 2, "期末模拟": 6, "单元小测": -4}

# 故意混入长名字、复姓，检验版式会不会被撑破
NAMES = [
    "欧阳娜娜", "司马云帆", "诸葛青禾", "上官静姝", "慕容晓", "长孙无忌", "尉迟恭",
    "张子涵", "沈博文", "何佳怡", "蒋欣怡", "许诗琪", "孔诗琪", "秦梦瑶", "钱雨欣",
    "冯俊杰", "郑清扬", "吴诗琪", "周睿泽", "赵一鸣", "魏雅静", "陈皓轩", "李思远",
    "王雨欣", "刘梓萱", "陈宇航", "杨佳怡", "黄明轩", "赵诗琪", "吴俊杰", "周雅静",
    "徐天宇", "孙欣怡", "马泽宇", "朱梦瑶", "胡子豪", "郭若曦", "何嘉豪", "高静怡",
    "林博文", "罗晓彤", "梁一鸣", "宋书瑶", "唐皓轩", "许婉清", "韩睿泽", "冯清扬",
    "邓亦凡", "曹嘉琪", "彭子墨", "曾雨桐", "汪清和", "傅书言",
]
NAMES = NAMES[:52]
while len(NAMES) < 52:                      # 不够就补
    NAMES.append(f"学生{len(NAMES)+1:02d}")


def gen():
    st = []
    for i, name in enumerate(NAMES, 1):
        base = random.gauss(72, 11)
        talent = {s: random.gauss(0, 7) for s in SUBJECTS}
        talent["体育"] += 6
        talent["高数"] -= 4
        st.append({"sid": f"2026{i:04d}", "name": name, "base": base,
                   "talent": talent, "drift": 0.0,
                   "trend": random.gauss(0, 1.8)})
    return st


students = gen()
files = []
for ei, exam in enumerate(EXAMS):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = exam
    ws.append(["学号", "姓名", "班级", "考试"] + SUBJECTS)
    for s in students:
        s["drift"] += s["trend"] + random.gauss(0, 3.5)
        # 约 15% 的学生在某一场出现"心态/状态"大波动，真实成绩单里很常见
        shock = 0
        if random.random() < 0.15:
            shock = random.choice([-1, 1]) * random.uniform(8, 20)
        hard = EXAM_HARD.get(exam, 0)
        row = [s["sid"], s["name"], "示例大学 软件工程2班", exam]
        for sub in SUBJECTS:
            r = random.random()
            if r < 0.02:                     # 缺考写「缺」
                row.append("缺")
            elif r < 0.03:                   # 空白也算缺考
                row.append("")
            else:
                v = s["base"] + s["talent"][sub] + s["drift"] + hard + shock + random.gauss(0, 5)
                row.append(max(0, min(100, round(v))))
        ws.append(row)
    os.makedirs("演示数据", exist_ok=True)
    p = f"演示数据/0{ei+1}{exam}.xlsx"
    wb.save(p)
    files.append(p)

# 格式不规整：前两行是标题、表头在第 4 行、中间有空白行
wb = openpyxl.Workbook()
ws = wb.active
ws.append(["2026 届 示例大学 软件工程2班 成绩册"])
ws.append(["（2026-2027 学年 第一学期）"])
ws.append([])
ws.append(["学号", "姓名", "班级", "考试"] + SUBJECTS)
for s in students[:30]:
    row = [s["sid"], s["name"], "示例大学 软件工程2班", "单元小测"]
    for sub in SUBJECTS:
        row.append(round(s["base"] + s["talent"][sub] + random.gauss(0, 6)))
    ws.append(row)
p = "演示数据/05格式不规整-单元小测.xlsx"
wb.save(p)
files.append(p)
print("已生成：")
for f in files:
    print("  ", f)
