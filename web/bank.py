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
    paper = load_paper(src)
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
