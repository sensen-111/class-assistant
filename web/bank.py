# -*- coding: utf-8 -*-
"""题库：把一份「题纲 JSON」收进本班题库，供以后组卷 / 错题复习用。

设计取舍
--------
1. 题库就存一个 JSON 文件（`<班>/questionbank.json`），不建 sqlite 表 ——
   题量是「几十到上千道」，JSON 足够，而且能直接拷走、用记事本看、diff。
2. 向后兼容老的「题纲 JSON」：题纲本来就是一道题的完整描述
   （题干 / 小问 / 答案 / 解析 / 验算），这里只在它基础上补**索引字段**：
   科目、年级、学期、章节、题型、难度、知识点、来源。老文件不写这些也能导进来。
3. 难度由老师导入时选（基础 / 中档 / 难），不靠 AI 猜 —— 猜错会把组卷带偏。
"""
import io
import json
import os
import re
import time

QTYPES = ["选择题", "填空题", "计算题", "实验题", "简答/论述", "其他"]
LEVELS = ["基础", "中档", "难"]
UNRATED = "未分级"


def _as_list(v):
    if v is None:
        return []
    if isinstance(v, (list, tuple)):
        return list(v)
    if isinstance(v, str):
        return [v] if v.strip() else []
    return [str(v)]


def _txt(v):
    return v.strip() if isinstance(v, str) else ""


def _clean(seq):
    return [x.strip() for x in (_txt(i) for i in seq) if x]


def normalize(q, top, idx):
    """把一道题（可能来自老题纲）规范成题库里的一条记录。"""
    opts = _clean(_as_list(q.get("选项") or q.get("options")))
    subs = _clean(_as_list(q.get("小问")))
    stems = _clean(_as_list(q.get("题干")))
    qtype = _txt(q.get("题型")) or _txt(top.get("题型"))
    if not qtype:
        qtype = "选择题" if opts else "计算题"
    level = _txt(q.get("难度")) or UNRATED
    if level not in LEVELS:
        level = UNRATED
    try:
        score = float(q.get("分值") or 0)
    except (TypeError, ValueError):
        score = 0.0
    try:
        blank = int(q.get("留白") or 0)
    except (TypeError, ValueError):
        blank = 0
    return {
        "id": "",
        "no": q.get("编号") or (idx + 1),
        "score": score,
        "tag": _txt(q.get("标签")),
        "stem": stems,
        "subs": subs,
        "options": opts,
        "qtype": qtype,
        "subject": _txt(q.get("科目")) or _txt(top.get("科目")),
        "grade": _txt(q.get("年级")) or _txt(top.get("年级")),
        "term": _txt(q.get("学期")) or _txt(top.get("学期")),
        "chapter": _txt(q.get("章节")) or _txt(top.get("章节")),
        "knowledge": _clean(_as_list(q.get("知识点"))),
        "level": level,
        "source": _txt(q.get("来源")),
        "blank": blank,
        "answer": _txt(q.get("答案")),
        "analysis": _clean(_as_list(q.get("解析"))),
        "verify": _txt(q.get("验算")),
        "paper": "",
        "created": "",
    }


def load_paper(path):
    """读一份题纲 JSON，返回 {title, subtitle, tip, pitfalls, questions[]}。"""
    try:
        with io.open(path, encoding="utf-8-sig") as f:
            spec = json.load(f)
    except UnicodeDecodeError:
        raise SystemExit("这份文件不是 UTF-8 编码。用记事本「另存为」时把编码选成 UTF-8，再导一次。")
    except json.JSONDecodeError as e:
        raise SystemExit("这不是合法的 JSON：第 %d 行第 %d 列附近有问题（%s）。"
                         "常见原因是中文引号、末尾多了逗号。" % (e.lineno, e.colno, e.msg))
    if not isinstance(spec, dict):
        raise SystemExit("题纲的最外层要是一个对象（{ … }），现在读到的是 %s。" % type(spec).__name__)
    items = spec.get("题目") or spec.get("questions") or []
    if not isinstance(items, list) or not items:
        raise SystemExit("这份题纲里没有「题目」这一项，或者它是空的。")
    out = []
    for i, q in enumerate(items):
        if isinstance(q, dict):
            out.append(normalize(q, spec, i))
    if not out:
        raise SystemExit("「题目」里没有一道能读的题 —— 每一项都应该是 { … }。")
    return {
        "title": _txt(spec.get("标题")) or os.path.splitext(os.path.basename(path))[0],
        "subtitle": _txt(spec.get("副标题")),
        "tip": _txt(spec.get("提示")),
        "pitfalls": _clean(_as_list(spec.get("易错点"))),
        "subject": _txt(spec.get("科目")),
        "grade": _txt(spec.get("年级")),
        "questions": out,
    }


def _cell(v):
    if v is None:
        return ""
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v).strip()


def _lines(v):
    t = _cell(v).replace("\r\n", "\n").replace("\r", "\n")
    return [x.strip() for x in t.split("\n") if x.strip()]


def _opts(v):
    t = _cell(v).replace("\n", "|")
    return [x.strip() for x in re.split(r"[|｜]", t) if x.strip()]


def _tags(v):
    return [x.strip() for x in re.split(r"[、,，;；/]", _cell(v)) if x.strip()]


def load_paper_xlsx(path):
    """读 Excel 题库模板（一行一道题）。多行单元格用换行分段，选项用 | 隔开。"""
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise SystemExit("这台机器没装 openpyxl，读不了 xlsx。改用 .json 题纲，或者先 pip install openpyxl。")
    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as e:
        raise SystemExit("打不开这个 xlsx：%s" % e)
    ws = wb[wb.sheetnames[0]]
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    wb.close()

    hi, head = None, []
    for i, r in enumerate(rows[:12]):
        cells = [_cell(c) for c in r]
        if "题干" in cells:
            hi, head = i, cells
            break
    if hi is None:
        raise SystemExit("没找到表头 —— 第一行（或前几行）里要有一列叫「题干」。"
                         "下载「题库模板.xlsx」照着填最稳。")
    idx = {name: j for j, name in enumerate(head) if name}

    def get(r, name, default=""):
        j = idx.get(name)
        if j is None:
            return default
        return r[j] if j < len(r) else default

    out = []
    for r in rows[hi + 1:]:
        if not any(_cell(c) for c in r):
            continue
        stem = _lines(get(r, "题干"))
        opts = _opts(get(r, "选项"))
        if not stem and not opts:
            continue
        raw = {
            "编号": _cell(get(r, "编号")) or (len(out) + 1),
            "分值": _cell(get(r, "分值")),
            "标签": _cell(get(r, "标签")),
            "题干": stem,
            "选项": opts,
            "小问": _lines(get(r, "小问")),
            "题型": _cell(get(r, "题型")),
            "难度": _cell(get(r, "难度")),
            "科目": _cell(get(r, "科目")),
            "年级": _cell(get(r, "年级")),
            "学期": _cell(get(r, "学期")),
            "章节": _cell(get(r, "章节")),
            "知识点": _tags(get(r, "知识点")),
            "来源": _cell(get(r, "来源")),
            "答案": _cell(get(r, "答案")),
            "解析": _lines(get(r, "解析")),
            "验算": _cell(get(r, "验算")),
        }
        out.append(normalize(raw, {}, len(out)))
    if not out:
        raise SystemExit("表里没有题 —— 表头下面至少填一行「题干」。")
    return {
        "title": os.path.splitext(os.path.basename(path))[0],
        "subtitle": "",
        "tip": "",
        "pitfalls": [],
        "subject": "",
        "grade": "",
        "questions": out,
    }


def load_paper_any(src):
    if src.lower().endswith((".xlsx", ".xlsm")):
        return load_paper_xlsx(src)
    return load_paper(src)


def add_one(bank_file, raw):
    """网页上手动录一道题（前端传英文 key，这里翻成中文再走同一条规范化）。"""
    zh = {
        "qtype": "题型", "level": "难度", "score": "分值", "subject": "科目",
        "grade": "年级", "term": "学期", "chapter": "章节", "stem": "题干",
        "options": "选项", "subs": "小问", "answer": "答案", "analysis": "解析",
        "knowledge": "知识点", "source": "来源", "tag": "标签", "blank": "留白",
    }
    merged = {}
    for k, v in (raw or {}).items():
        merged[zh.get(k, k)] = v
    q = normalize(merged, {}, 0)
    if not q["stem"] and not q["options"] and not q["tag"]:
        raise SystemExit("题干是空的 —— 至少写一句。")
    bank = load_bank(bank_file)
    q["id"] = "q%04d" % (len(bank["questions"]) + 1)
    q["paper"] = "手动录入"
    q["created"] = time.strftime("%Y-%m-%d %H:%M")
    bank["questions"].append(q)
    save_bank(bank_file, bank)
    return {"id": q["id"], "total": len(bank["questions"])}


def summary(q, limit=64):
    """列表里显示的一句话摘要。"""
    for s in (q.get("tag") or "",
              " / ".join(q.get("stem") or []),
              " / ".join(q.get("subs") or []),
              " / ".join(q.get("options") or [])):
        s = (s or "").strip()
        if s:
            s = " ".join(s.split())
            return s if len(s) <= limit else s[:limit] + "…"
    return "（这道题没写题干）"


def load_bank(path):
    if not os.path.exists(path):
        return {"papers": [], "questions": []}
    try:
        with io.open(path, encoding="utf-8") as f:
            d = json.load(f)
    except Exception:
        return {"papers": [], "questions": []}
    if not isinstance(d, dict):
        return {"papers": [], "questions": []}
    d.setdefault("papers", [])
    d.setdefault("questions", [])
    if not isinstance(d["questions"], list):
        d["questions"] = []
    return d


def save_bank(path, bank):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(bank, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def import_paper(src, bank_file, levels=None, override=None):
    """把一份题纲收进题库。levels 按题序给难度；override 统一指定科目/年级/学期/章节。"""
    paper = load_paper_any(src)
    over = {k: _txt(v) for k, v in (override or {}).items()}
    levels = levels or []
    bank = load_bank(bank_file)
    base = len(bank["questions"])
    added = []
    for i, q in enumerate(paper["questions"]):
        for field, key in (("subject", "科目"), ("grade", "年级"),
                           ("term", "学期"), ("chapter", "章节")):
            if over.get(field) and not q.get(field):
                q[field] = over[field]
        lv = (levels[i] if i < len(levels) and isinstance(levels[i], str) else "").strip()
        if lv in LEVELS:
            q["level"] = lv
        q["id"] = "q%04d" % (base + len(added) + 1)
        q["paper"] = paper["title"]
        q["created"] = time.strftime("%Y-%m-%d %H:%M")
        added.append(q)
    bank["questions"].extend(added)
    bank["papers"].append({
        "title": paper["title"],
        "subtitle": paper["subtitle"],
        "count": len(added),
        "at": time.strftime("%Y-%m-%d %H:%M"),
    })
    save_bank(bank_file, bank)
    return {"added": len(added), "paper": paper["title"], "total": len(bank["questions"])}


def delete_question(bank_file, qid):
    bank = load_bank(bank_file)
    keep = [q for q in bank["questions"] if q.get("id") != qid]
    if len(keep) == len(bank["questions"]):
        return False
    bank["questions"] = keep
    save_bank(bank_file, bank)
    return True


def stats(bank):
    qs = bank.get("questions") or []
    by_subject, by_level, by_type = {}, {}, {}
    score = 0.0
    for q in qs:
        by_subject[q.get("subject") or "未标科目"] = by_subject.get(q.get("subject") or "未标科目", 0) + 1
        by_level[q.get("level") or UNRATED] = by_level.get(q.get("level") or UNRATED, 0) + 1
        by_type[q.get("qtype") or "未标题型"] = by_type.get(q.get("qtype") or "未标题型", 0) + 1
        try:
            score += float(q.get("score") or 0)
        except (TypeError, ValueError):
            pass
    return {
        "total": len(qs),
        "papers": len(bank.get("papers") or []),
        "by_subject": by_subject,
        "by_level": by_level,
        "by_type": by_type,
        "total_score": round(score, 1),
    }


def pick(bank, subject="", level="", qtype="", kw=""):
    """按条件筛题（给以后组卷用）。"""
    out = []
    for q in bank.get("questions") or []:
        if subject and (q.get("subject") or "") != subject:
            continue
        if level and (q.get("level") or "") != level:
            continue
        if qtype and (q.get("qtype") or "") != qtype:
            continue
        if kw:
            hay = " ".join([summary(q, 400)] + list(q.get("knowledge") or []) + [q.get("source") or ""])
            if kw not in hay:
                continue
        out.append(q)
    return out


# ---------- 单字段修改（题库列表里点一下就能改章节/难度等） ----------
ALLOWED_FIELDS = ("chapter", "level", "qtype", "subject", "source", "knowledge")


def set_field(bank_file, qid, field, value):
    if field not in ALLOWED_FIELDS:
        raise SystemExit("这个字段改不了：%s" % field)
    bank = load_bank(bank_file)
    for q in bank["questions"]:
        if q.get("id") == qid:
            if field == "knowledge":
                txt = str(value).replace("，", ",").replace("、", ",").replace(";", ",")
                q[field] = [x.strip() for x in txt.split(",") if x.strip()]
            elif field == "level":
                q[field] = value if value in LEVELS else UNRATED
            else:
                q[field] = str(value).strip()
            save_bank(bank_file, bank)
            return q
    raise SystemExit("题库里没有这道题：%s" % qid)