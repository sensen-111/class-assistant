# -*- coding: utf-8 -*-
"""上传文件的“体检”：能不能读、缺什么列、哪里可疑。

刻意不依赖 FastAPI —— 可以单独跑、单独测。
只做格式与内容检查，不做业务计算（计算仍走 core_run.py）。
"""

import csv
import io
import os
from collections import Counter

REQUIRED = ("学号", "姓名")

# 判断某一列“像不像分数列”时，最多看前多少行
SAMPLE_ROWS = 20


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def _read_csv(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            text = raw.decode(enc)
        except UnicodeDecodeError:
            continue
        rows = list(csv.reader(io.StringIO(text)))
        if rows:
            return rows, enc
    raise ValueError("CSV 编码认不出来（utf-8 / gbk 都试过了）")


def _read_xlsx(path):
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=True, read_only=True)
    ws = wb.active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()
    return rows


def read_table(path):
    """返回 (rows, meta)。rows 是二维字符串列表。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        rows, enc = _read_csv(path)
        return [[_cell(c) for c in r] for r in rows], {"格式": "CSV", "编码": enc}
    if ext in (".xlsx", ".xlsm"):
        rows = _read_xlsx(path)
        return [[_cell(c) for c in r] for r in rows], {"格式": "Excel"}
    raise ValueError("不支持 %s，只支持 xlsx / csv" % ext)


def _find_header(rows):
    """表头可能不在第 1 行（有的表格上面有标题）。返回行号，找不到返回 -1。"""
    for i, r in enumerate(rows[:30]):
        cells = [c for c in r if c]
        if len(cells) >= 2 and ("学号" in r or "姓名" in r):
            return i
    return -1


def _is_number(s):
    try:
        float(s)
        return True
    except (TypeError, ValueError):
        return False


def check_file(path):
    """体检一份成绩表，返回 dict。

    ok=True 表示“能读、必填列齐、没有硬错误”；
    warnings 里的东西不一定挡路，但会提醒老师注意。
    """
    res = {
        "ok": False,
        "file": os.path.basename(path),
        "errors": [],
        "warnings": [],
        "info": {},
    }

    try:
        rows, meta = read_table(path)
    except Exception as e:  # noqa: BLE001 - 要把人话错误给老师看
        res["errors"].append("%s：%s" % (os.path.basename(path), e))
        return res

    res["info"].update(meta)

    if not rows:
        res["errors"].append("文件是空的，一行数据都没有")
        return res

    hi = _find_header(rows)
    if hi < 0:
        res["errors"].append(
            "找不到表头：前 30 行里没看到「学号」或「姓名」。"
            "建议把表头放在第一行，或者用老师版导出模板。"
        )
        return res

    header = [h for h in rows[hi]]
    while header and not header[-1]:
        header.pop()

    missing = [c for c in REQUIRED if c not in header]
    for c in missing:
        res["errors"].append("缺少必需列「%s」" % c)

    data = rows[hi + 1:]
    data = [r for r in data if any(r)]
    res["info"]["表头在第 %d 行" % (hi + 1)] = ""
    res["info"]["数据行数"] = len(data)
    res["info"]["列数"] = len(header)
    res["info"]["列名"] = " / ".join(header)

    if not data:
        res["errors"].append("表头下面是空的，没有学生数据")
        return res

    # 考试列（有就用；没有的话 core_run 会用文件名当场次名）
    if "考试" in header:
        res["info"]["考试列"] = "有"
    else:
        res["warnings"].append(
            "没有「考试」列 —— 没关系，程序会把文件名当成这一场的名字"
            "（如「英语期末考.xlsx」→「英语期末考」）"
        )

    def col(name):
        return header.index(name) if name in header else -1

    idx_id, idx_name = col("学号"), col("姓名")

    # 分数列：学号/姓名/班级/考试 之外的列，看有没有数字
    skip = {"学号", "姓名", "班级", "考试", "序号", "排名", "总分", "备注"}
    score_cols = []
    for j, h in enumerate(header):
        if not h or h in skip:
            continue
        sample = [r[j] for r in data[:SAMPLE_ROWS] if j < len(r) and r[j]]
        if sample and sum(_is_number(x) for x in sample) >= max(1, len(sample) // 2):
            score_cols.append(h)

    res["info"]["识别到的分数列"] = " / ".join(score_cols) if score_cols else "（没有）"
    if not score_cols:
        res["errors"].append(
            "一个分数列都没识别到 —— 表里可能只有等第（及格/不及格/红分），"
            "这种表目前做不了总分和排名"
        )

    # 内容检查（"缺"/"缺考"这类是正常的缺考标记，不算脏数据）
    ABSENT_MARKS = {"缺", "缺考", "缺课", "未考", "-", "—", "/", "无"}
    bad_num = 0
    bad_examples = []
    absent = 0
    for r in data:
        for h in score_cols:
            j = col(h)
            v = r[j] if j < len(r) else ""
            if not v:
                continue
            if v in ABSENT_MARKS:
                absent += 1
                continue
            if not _is_number(v):
                bad_num += 1
                if len(bad_examples) < 3:
                    bad_examples.append("%s=%s" % (h, v))
    if absent:
        res["info"]["缺考标记"] = "%d 个（缺/缺考/—）" % absent
    if bad_num:
        res["warnings"].append(
            "有 %d 个分数格里不是数字（如 %s）—— 这些行可能算不出分数"
            % (bad_num, "，".join(bad_examples))
        )

    if idx_id >= 0:
        ids = [r[idx_id] for r in data if idx_id < len(r) and r[idx_id]]
        if len(ids) < len(data):
            res["warnings"].append("有 %d 行没填学号" % (len(data) - len(ids)))

        # 同名/同学号只有在“同一场考试里重复”才可疑；
        # 一份表里放多场考试时，同一个学号出现多次是正常的。
        groups = {}
        if "考试" in header:
            j = col("考试")
            for r in data:
                g = (r[j] if j < len(r) else "") or "（空）"
                groups.setdefault(g, []).append(r[idx_id] if idx_id < len(r) else "")
        else:
            groups["全部"] = ids
        for gname, gids in groups.items():
            gids = [x for x in gids if x]
            dup = [k for k, v in Counter(gids).items() if v > 1]
            if dup:
                res["warnings"].append(
                    "「%s」里学号重复 %d 个（如 %s）—— 可能同一场有重复行"
                    % (gname, len(dup), "，".join(dup[:3]))
                )

    if idx_name >= 0:
        empty_names = sum(1 for r in data if idx_name >= len(r) or not r[idx_name])
        if empty_names:
            res["warnings"].append("有 %d 行没填姓名" % empty_names)

    res["ok"] = not res["errors"]
    return res


if __name__ == "__main__":
    import json
    import sys

    if len(sys.argv) < 2:
        print("用法：python validate.py <成绩表.xlsx>")
        raise SystemExit(2)
    print(json.dumps(check_file(sys.argv[1]), ensure_ascii=False, indent=2))
