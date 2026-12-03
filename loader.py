"""统一读取成绩表：csv / xlsx 都行

真实成绩单（年级统考导出）表头常常长这样：
    姓名 | 学号 | 考号 | 总分成绩（原始分）共650分 | 总分年级排名共314人 | 语文成绩/共150分 | 语文班级排名共55人 | ...
只有「XX成绩/共N分」是真正的分数列，排名列和总分列不是科目。
所以读入时统一做一次列分类：身份列保留、科目列改回短名并记下满分、其余整列丢掉。
"""
import csv
import os
import re

# 身份列（原样保留）
ID_COLS = {"姓名", "学号", "考试", "班级", "考号", "序号", "备注", "考场", "座位号"}
# 每行携带的各科满分（compute 用它算及格线/分布，不当科目参与计算）
FULL_KEY = "_满分"

_RE_SCORE = re.compile(r"^(.+?)成绩\s*/\s*共\s*(\d+)\s*分$")


def _bad_header(path):
    raise SystemExit(
        f"文件「{os.path.basename(path)}」里找不到表头行。\n"
        "表头需要同时包含「姓名」和「考试」（或「学号」）两列。\n"
        "常见原因：表头被删了、表头不在第一行、或者选错了 sheet。"
    )


def _col_kind(h):
    """把一列表头分成三类：id（身份）/ subj（分数）/ drop（排名、总分、空列）

    subj 返回 (短名, 满分)。像「语文成绩/共150分」拆成 ("语文", 150)；
    普通表里的「语文」原样当科目名，满分按 100 记。
    """
    s = str(h or "").strip()
    if not s:
        return ("drop", None)
    if s in ID_COLS:
        return ("id", s)
    if s.startswith("总分") or "排名" in s:
        return ("drop", None)
    m = _RE_SCORE.match(s)
    if m:
        return ("subj", (m.group(1).strip(), int(m.group(2))))
    return ("subj", (s, 100))


_RE_PAREN = re.compile(r"[（(]([^）)]*)[）)]")


def drop_combined(subj_full):
    """去掉「合卷」列：年级表常同时给「地理生物(地理、生物)」合卷和「地理」「生物」拆分列，
    两个都算就会把同一份分数算两遍（总分直接虚高）。括号里点到的科目如果都单独存在，
    说明合卷只是汇总，丢掉它，用更细的拆分科目。"""
    parts_of = {}
    for name in subj_full:
        m = _RE_PAREN.search(name)
        if not m:
            continue
        parts = [p.strip() for p in re.split(r"[、,，/]", m.group(1)) if p.strip()]
        if len(parts) >= 2 and all(p in subj_full for p in parts):
            parts_of[name] = parts
    return {k: v for k, v in subj_full.items() if k not in parts_of}, parts_of


def profile_columns(headers):
    """公共方法：给出一份表头里哪些是科目、各自满分多少（db/compute 都能用）"""
    out = {}
    for h in headers:
        kind, info = _col_kind(h)
        if kind == "subj":
            out[info[0]] = info[1]
    return out


def _build(data_head, data_rows, stem, path):
    """head 是原始表头；返回 rows（科目已改短名，各科满分挂在 FULL_KEY 里）"""
    kinds = [_col_kind(h) for h in data_head]
    subj_all = {k[1][0]: k[1][1] for k in kinds if k[0] == "subj"}
    subj_full, _parts = drop_combined(subj_all)
    keep = []
    for i, k in enumerate(kinds):
        if k[0] == "drop":
            continue
        if k[0] == "subj" and k[1][0] not in subj_full:
            continue          # 合卷列：已被拆分科目替代
        keep.append((i, k))

    out = []
    for r in data_rows:
        if not any(r):
            continue
        d = {}
        for i, (kind, info) in keep:
            v = r[i] if i < len(r) else None
            if isinstance(v, float) and v == int(v):
                v = int(v)
            name = info if kind == "id" else info[0]
            d[name] = "" if v is None else str(v).strip()
        if not d.get("考试"):
            d["考试"] = stem          # 一份表通常就是一次考试，缺列就用文件名
        if d.get("姓名") or d.get("学号"):
            out.append(d)
    if out and subj_full:
        for d in out:
            d[FULL_KEY] = dict(subj_full)
    _check_has_scores(out, path)
    return out


def load_rows(path):
    """支持 .csv / .xlsx（老师直接拖 Excel 进来，不用另存为）"""
    low = path.lower()
    stem = os.path.splitext(os.path.basename(path))[0]
    if low.endswith((".xlsx", ".xlsm")):
        import openpyxl
        wb = openpyxl.load_workbook(path, data_only=True)
        ws = wb.active
        data = [list(r) for r in ws.iter_rows(values_only=True)]
        # 找表头行：含「姓名」且含「考试」或「学号」的那一行
        head_i = None
        for i, r in enumerate(data[:15]):
            cells = [str(c or "").strip() for c in r]
            if any("姓名" in c for c in cells) and any(("考试" in c or "学号" in c) for c in cells):
                head_i = i
                break
        if head_i is None:
            # 找不到表头就报错，绝不拿第一条数据当表头（那会静默少掉一整场考试）
            _bad_header(path)
        head = [str(c or "").strip() for c in data[head_i]]
        return _build(head, data[head_i + 1:], stem, path)
    # CSV：先试 utf-8-sig，再试 gbk（老师电脑上另存的中文 csv 常是 gbk）
    rows = None
    for enc in ("utf-8-sig", "gbk", "utf-8"):
        try:
            with open(path, encoding=enc, newline="") as f:
                rows = list(csv.DictReader(f))
            break
        except UnicodeDecodeError:
            continue
    if rows is None:
        raise SystemExit(f"读不了这个文件：{path}")
    if rows:
        keys = [k.strip() for k in (rows[0].keys() if rows[0] else []) if k]
        if not any("姓名" in k for k in keys) or not any("考试" in k or "学号" in k for k in keys):
            _bad_header(path)
    head = [k for k in (rows[0].keys() if rows else []) if k]
    flat = [[r.get(h) for h in head] for r in rows]
    return _build(head, flat, stem, path)


# 非分数列（身份信息 / 备注），不参与分数校验
META_IN_ROW = {"学号", "姓名", "班级", "考试", "序号", "备注", "考号", FULL_KEY}
MISSING_MARKS = {"", "缺", "缺考", "-", "—", "免考", "缺考/免考"}


def _check_has_scores(rows, path):
    """整份表里连一个数字分数都没有时，给出人话提示，而不是 ValueError('✓')。"""
    if not rows:
        return
    cols = [k for k in rows[0].keys() if k not in META_IN_ROW]
    sample_bad = None
    for k in cols:
        for r in rows:
            v = str(r.get(k) or "").strip()
            if v in MISSING_MARKS:
                continue
            try:
                float(v)
                return                      # 找到分数了，正常
            except ValueError:
                sample_bad = sample_bad or (k, v)
                break
    name = os.path.basename(path)
    hint = (f"，比如「{sample_bad[0]}」列里写的是「{sample_bad[1]}」" if sample_bad else "")
    raise SystemExit(
        f"文件「{name}」里没有可以算的分数{hint}。\n"
        "目前只支持**分数制**（每科一个百分制分数列）。\n"
        "如果这份表只有「及格 / 不及格 / 红分」这类等第，暂不支持——"
        "等第模式正在排期，先把分数列补上再跑，或者告诉我你平时怎么用这份数据。"
    )


def load_many(paths):
    """读多个成绩文件并合并。

    规则：
    - 同一场考试可能分成多个文件（一个班一个文件）→ 学号不重复，正常合并；
    - 但如果「考试名相同 + 同一学生」出现在两个文件里，说明这是两场同名考试
      （典型：两次都叫「周考」），绝不能静默合并——按文件名区分，并提示用户改名。
    """
    per_file = [(p, load_rows(p)) for p in paths]

    seen, clash = {}, set()
    for p, rows in per_file:
        for r in rows:
            exam = (r.get("考试") or "").strip()
            if not exam:
                continue
            who = (r.get("学号") or "").strip() or (r.get("姓名") or "").strip()
            k = (exam, who)
            if k in seen and seen[k] != p:
                clash.add(exam)
            seen[k] = p

    if clash and os.environ.get("DSH_NOWARN") != "1":
        print("⚠️  这些考试名在多个文件里重复，且是同一批学生："
              + "、".join(sorted(clash)))
        print("    已按文件名区分（如「周考（10.18周考）」）。")
        print("    更省事的做法：把表内「考试」列写成带日期的名字，比如「10.18 周考」。")

    merged, order = {}, []
    for p, rows in per_file:
        stem = os.path.splitext(os.path.basename(p))[0]
        for row in rows:
            exam = (row.get("考试") or "").strip() or stem      # 没有「考试」列就用文件名（一份表通常就是一次考试）
            if exam in clash:
                tag = stem.replace(exam, "").strip(" -_·（）()") or stem   # 「10.18周考」→「10.18」
                exam = f"{exam}（{tag}）"
            row = dict(row)
            row["考试"] = exam          # 补回考试名，否则下游 compute 读不到 → KeyError
            key = (exam, (row.get("学号") or "").strip(), (row.get("姓名") or "").strip())
            if key not in merged:
                order.append(key)
            merged[key] = row
    return [merged[k] for k in order]


def natural_key(name):
    """自然排序：01、02、10 按数字大小排，而不是字典序 1,10,2"""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", name)]


def scan_dir(folder, exts=(".xlsx", ".xlsm", ".csv")):
    """扫描目录下所有成绩文件（跳过 Excel 的 ~$ 临时文件），按文件名自然排序。
    排序决定「考试先后」，所以必须稳定——不能用修改时间（拷文件会改它）。"""
    if not os.path.isdir(folder):
        return []
    files = [f for f in os.listdir(folder)
             if f.lower().endswith(exts) and not f.startswith("~$")]
    return [os.path.join(folder, f) for f in sorted(files, key=natural_key)]
