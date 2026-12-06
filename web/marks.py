# -*- coding: utf-8 -*-
"""登分：把组过的卷子当一次小考，登完分就能算「哪个章节没掌握」。

设计取舍
--------
1. 卷子档案（`<班>/papers.json`）里存的是**组卷当时的快照**：题号、分值、
   章节、知识点都抄一份。题库后来改名 / 删题都不影响历史卷子。
2. 登分（`<班>/marks.json`）按 `{卷子id: {学号: {"题号": 得分}}}` 存，
   **只存填了分的格子** —— 缺考 / 没登的学生不占地方，也不会被当成 0 分。
3. 得分率按题算：**分母是「这道题真登过分的那几个学生」的满分之和**，
   不是「全班人数 × 分值」，否则缺考的人会把分子拉低。
4. 章节得分率是这一版的主产物；知识点级同理，等老师真填了知识点再说。
"""
import io
import json
import os
import time


def _load(path, default):
    try:
        with io.open(path, encoding="utf-8-sig") as f:
            d = json.load(f)
        return d if isinstance(d, type(default)) else default
    except Exception:  # noqa: BLE001
        return default


def _save(path, data):
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = path + ".tmp"
    with io.open(tmp, "w", encoding="utf-8", newline="") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def _num(v, default=None):
    try:
        if v is None or (isinstance(v, str) and not v.strip()):
            return default
        return float(v)
    except (TypeError, ValueError):
        return default


# ---------- 卷子档案 ----------

def add_paper(data_dir, rec):
    """组卷成功后记一笔。rec 至少要 {id, title, items:[{no, score, chapter, ...}]}。"""
    path = os.path.join(data_dir, "papers.json")
    d = _load(path, {"papers": []})
    items = []
    for it in (rec.get("items") or []):
        items.append({
            "qid": it.get("qid") or "",
            "no": int(it.get("no") or 0),
            "score": _num(it.get("score"), 0.0) or 0.0,
            "summary": (it.get("summary") or "")[:64],
            "chapter": (it.get("chapter") or "").strip(),
            "knowledge": it.get("knowledge") or [],
            "qtype": (it.get("qtype") or "").strip(),
            "level": (it.get("level") or "").strip(),
            "subject": (it.get("subject") or "").strip(),
        })
    total = sum(i["score"] for i in items)
    rec = {
        "id": rec["id"],
        "title": (rec.get("title") or "加练卷").strip(),
        "created": rec.get("created") or time.strftime("%Y-%m-%d %H:%M:%S"),
        "total": total,
        "items": items,
    }
    d["papers"] = [p for p in d.get("papers", []) if p.get("id") != rec["id"]]
    d["papers"].insert(0, rec)
    _save(path, d)
    return rec


def list_papers(data_dir):
    d = _load(os.path.join(data_dir, "papers.json"), {"papers": []})
    return d.get("papers", [])


def get_paper(data_dir, pid):
    for p in list_papers(data_dir):
        if p.get("id") == pid:
            return p
    return None


# ---------- 登分 ----------

def load_marks(data_dir, pid):
    d = _load(os.path.join(data_dir, "marks.json"), {"marks": {}})
    one = (d.get("marks") or {}).get(pid) or {}
    out = {}
    for sid, cells in one.items():
        if isinstance(cells, dict):
            out[sid] = {str(k): _num(v) for k, v in cells.items()}
        elif isinstance(cells, list):
            out[sid] = {str(i + 1): _num(v) for i, v in enumerate(cells)}
    return out


def save_marks(data_dir, pid, rows):
    """rows = {学号: {"题号": 得分}}；空格子请调用方先剔掉。"""
    path = os.path.join(data_dir, "marks.json")
    d = _load(path, {"marks": {}})
    d.setdefault("marks", {})
    clean = {}
    for sid, cells in (rows or {}).items():
        sid = str(sid).strip()
        if not sid or not isinstance(cells, dict):
            continue
        got = {}
        for k, v in cells.items():
            n = _num(v)
            if n is None:
                continue
            got[str(k)] = n
        if got:
            clean[sid] = got
    d["marks"][pid] = clean
    _save(path, d)
    return clean


# ---------- 统计 ----------

def chapter_stats(paper, marks):
    """按章节算得分率。分母只算「这道题真登过分的学生」的满分。"""
    agg = {}
    for it in (paper.get("items") or []):
        ch = it.get("chapter") or "未分章节"
        a = agg.setdefault(ch, {"chapter": ch, "full": 0.0, "got": 0.0,
                                "done_full": 0.0, "n": 0, "students": set()})
        a["full"] += float(it.get("score") or 0)
        a["n"] += 1
    for sid, cells in (marks or {}).items():
        for it in (paper.get("items") or []):
            key = str(it.get("no"))
            v = (cells or {}).get(key)
            if v is None:
                continue
            ch = it.get("chapter") or "未分章节"
            a = agg[ch]
            a["got"] += float(v)
            a["done_full"] += float(it.get("score") or 0)
            a["students"].add(sid)
    out = []
    for ch, a in agg.items():
        rate = (a["got"] / a["done_full"] * 100.0) if a["done_full"] else None
        out.append({
            "chapter": ch,
            "questions": a["n"],
            "full": round(a["full"], 1),
            "got": round(a["got"], 1),
            "done_full": round(a["done_full"], 1),
            "rate": None if rate is None else round(rate, 1),
            "students": len(a["students"]),
        })
    out.sort(key=lambda x: (x["rate"] is None, x["rate"] if x["rate"] is not None else 0))
    return out


def student_stats(paper, marks, students):
    """每个学生的总分 / 得分率 + 错得最多的题。students = [{sid,name}]。"""
    items = {str(it.get("no")): it for it in (paper.get("items") or [])}
    out = []
    for s in students:
        sid = str(s.get("sid"))
        cells = (marks or {}).get(sid) or {}
        got = 0.0
        full = 0.0
        wrong = []
        for no, it in items.items():
            v = cells.get(no)
            if v is None:
                continue
            sc = float(it.get("score") or 0)
            got += float(v)
            full += sc
            if float(v) < sc - 1e-6:
                wrong.append({"no": int(no), "chapter": it.get("chapter") or "",
                              "got": round(float(v), 1), "score": sc})
        out.append({
            "sid": sid,
            "name": s.get("name") or "",
            "got": round(got, 1),
            "full": round(full, 1),
            "rate": round(got / full * 100, 1) if full else None,
            "wrong": wrong,
            "marked": bool(cells),
        })
    return out
