"""统一读取成绩表：csv / xlsx 都行"""
import csv


def load_rows(path):
    """支持 .csv / .xlsx（老师直接拖 Excel 进来，不用另存为）"""
    low = path.lower()
    if low.endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.active
        data = [list(r) for r in ws.iter_rows(values_only=True)]
        # 找表头行：含「姓名」且含「考试」或「学号」的那一行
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
            d = {}
            for k, v in zip(head, r):
                if not k:
                    continue
                if isinstance(v, float) and v == int(v):
                    v = int(v)
                d[k] = "" if v is None else str(v)
            if d.get("姓名") or d.get("学号"):
                out.append(d)
        return out
    # CSV：先试 utf-8-sig，再试 gbk（老师电脑上另存的中文 csv 常是 gbk）
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            return list(csv.DictReader(open(path, encoding=enc)))
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"读不了这个文件：{path}")




def load_many(paths):
    """读多个成绩文件并合并；同名考试以「后出现」的为准（后面的文件更新）"""
    merged, order = {}, []
    for p in paths:
        for row in load_rows(p):
            exam = (row.get("考试") or "").strip() or "未命名考试"
            key = (exam, (row.get("学号") or "").strip(), (row.get("姓名") or "").strip())
            if key not in merged:
                order.append(key)
            merged[key] = row
    return [merged[k] for k in order]


def natural_key(name):
    """自然排序：01、02、10 按数字大小排，而不是字典序 1,10,2"""
    import re
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def scan_dir(folder, exts=(".xlsx", ".xlsm", ".csv")):
    """扫描目录下所有成绩文件（跳过 Excel 的 ~$ 临时文件），按文件名自然排序。
    排序决定「考试先后」，所以必须稳定——不能用修改时间（拷文件会改它）。"""
    import os
    if not os.path.isdir(folder):
        return []
    files = [f for f in os.listdir(folder)
             if f.lower().endswith(exts) and not f.startswith("~$")]
    return [os.path.join(folder, f) for f in sorted(files, key=natural_key)]
