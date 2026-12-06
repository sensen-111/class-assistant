# -*- coding: utf-8 -*-
"""知识点树：按「科目 → 年级+学期 → 章节」存成一棵树。

存在 web/data/knowledge.json，**跨班共用**——教材是一个年级通用的，
换个班看的还是同一本书。结构：

{
  "化学": {
    "九年级 上册": [
      {"t": "第一单元 物质的变化", "c": [
        {"t": "课题1 物质的变化和性质", "c": []}
      ]}
    ]
  }
}
"""
import io
import json
import os

BASE = os.path.dirname(os.path.abspath(__file__))
PATH = os.path.join(BASE, "data", "knowledge.json")

# 表头别名：老师写「章」「单元」「章节」都认
COL_ALIAS = {
    "科目": "subject", "学科": "subject",
    "年级": "grade",
    "学期": "term", "册": "term",
    "一级": "l1", "一级目录": "l1", "章": "l1", "章节": "l1", "单元": "l1",
    "二级": "l2", "二级目录": "l2", "节": "l2", "小节": "l2", "课题": "l2",
    "三级": "l3", "三级目录": "l3", "子目": "l3", "目": "l3",
}


def load(path=None):
    p = path or PATH
    try:
        with io.open(p, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save(d, path=None):
    p = path or PATH
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with io.open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)
    return p


def _clean(v):
    return str(v).strip() if v is not None else ""


def _zone(grade, term):
    z = (_clean(grade) + " " + _clean(term)).strip()
    return z or "未分年级"


def _find(nodes, name):
    for n in nodes:
        if n.get("t") == name:
            return n
    return None


def add_path(d, subject, grade, term, parts):
    """把一条路径插进树，已存在的层级复用。"""
    subject = _clean(subject) or "未分科目"
    zone = _zone(grade, term)
    parts = [_clean(p) for p in parts if _clean(p)]
    if not parts:
        raise SystemExit("有一行没写章节名，跳过了。")
    cur = d.setdefault(subject, {}).setdefault(zone, [])
    for name in parts:
        node = _find(cur, name)
        if node is None:
            node = {"t": name, "c": []}
            cur.append(node)
        cur = node.setdefault("c", [])
    return (subject, zone, parts)


def remove_path(d, subject, zone, trail):
    """按 [一级, 二级, …] 删一个节点（连子节点）。"""
    nodes = d.get(subject, {}).get(zone)
    if nodes is None or not trail:
        return False
    for depth in range(len(trail) - 1):
        node = _find(nodes, trail[depth])
        if node is None:
            return False
        nodes = node.setdefault("c", [])
    last = trail[-1]
    for i, n in enumerate(nodes):
        if n.get("t") == last:
            nodes.pop(i)
            return True
    return False


def count(d):
    def walk(nodes):
        n = 0
        for x in nodes or []:
            n += 1 + walk(x.get("c"))
        return n

    total = 0
    for zones in d.values():
        for nodes in zones.values():
            total += walk(nodes)
    return total


def zones_of(d):
    """[(科目, 年级学期, 一级章节数)]，给下拉和概览用。"""
    out = []
    for subj, zones in d.items():
        for zone, nodes in zones.items():
            out.append((subj, zone, len(nodes or [])))
    return out


def chapters(d, subject=None):
    """[(科目, 年级学期, 一级章节名)]，给题库筛选下拉用。"""
    out = []
    for subj, zones in d.items():
        if subject and subj != subject:
            continue
        for zone, nodes in zones.items():
            for n in nodes or []:
                out.append((subj, zone, n.get("t")))
    return out


def chapter_names(d, subject=None):
    names = []
    for _, _, t in chapters(d, subject):
        if t and t not in names:
            names.append(t)
    return names


def rows_to_tree(rows, override=None):
    """rows = [(科目, 年级, 学期, l1, l2, l3)] → (树, 用了几行)。"""
    ov = override or {}
    d = {}
    used = 0
    for r in rows:
        subj = ov.get("subject") or _clean(r[0])
        grade = ov.get("grade") or _clean(r[1])
        term = ov.get("term") or _clean(r[2])
        parts = [_clean(x) for x in r[3:]]
        if not any(parts):
            continue
        add_path(d, subj, grade, term, parts)
        used += 1
    if not used:
        raise SystemExit(
            "表里一条章节都没读到。看看表头是不是「科目 / 年级 / 学期 / 一级目录」这种。"
        )
    return d, used


def load_xlsx(path):
    from openpyxl import load_workbook

    wb = load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        raise SystemExit("这个 Excel 是空的。")

    head_i = None
    for i, r in enumerate(rows[:12]):
        if any(_clean(c) in COL_ALIAS for c in r):
            head_i = i
            break
    if head_i is None:
        raise SystemExit(
            "前 12 行里没找到表头。表头里至少要有一列叫「科目」或「一级目录 / 章节」。"
        )

    head = [_clean(c) for c in rows[head_i]]
    keys = {}
    for j, c in enumerate(head):
        key = COL_ALIAS.get(c)
        if key and key not in keys:
            keys[key] = j
    if "l1" not in keys:
        raise SystemExit("表头里没有「一级目录 / 章节」这一列，没法建树。")

    def pick(r, key):
        j = keys.get(key)
        return r[j] if j is not None and j < len(r) else None

    out = []
    for r in rows[head_i + 1:]:
        out.append((
            pick(r, "subject"), pick(r, "grade"), pick(r, "term"),
            pick(r, "l1"), pick(r, "l2"), pick(r, "l3"),
        ))
    return out


def prune(d):
    """删掉空壳：某册下一个章都不剩就删这册，某科目下没有册就删这科目。"""
    for subj in list(d.keys()):
        zones = d.get(subj) or {}
        for zone in list(zones.keys()):
            if not zones.get(zone):
                zones.pop(zone, None)
        if not zones:
            d.pop(subj, None)
    return d


def merge_into(dst_nodes, node):
    """把 node 按名字并进 dst_nodes（同名就合并子节点，否则追加）。"""
    name = node.get("t")
    for n in dst_nodes:
        if n.get("t") == name:
            for c in node.get("c") or []:
                merge_into(n.setdefault("c", []), c)
            return n
    dst_nodes.append(node)
    return node


def merge_tree(old, new):
    """把另一棵树并进来（导入时用，重复导入不会长出重复章节）。"""
    for subj, zones in (new or {}).items():
        for zone, nodes in (zones or {}).items():
            dst = old.setdefault(subj, {}).setdefault(zone, [])
            for n in nodes or []:
                merge_into(dst, n)
    return old


def load_any(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        return load_xlsx(path)
    if ext == ".json":
        with io.open(path, encoding="utf-8-sig") as f:
            raw = json.load(f)
        if isinstance(raw, dict):
            raw = raw.get("rows") or raw.get("目录") or []
        if not isinstance(raw, list):
            raise SystemExit('JSON 要么是数组，要么是 {"rows": [...]}。')
        out = []
        for it in raw:
            if not isinstance(it, dict):
                continue
            out.append((
                it.get("科目"), it.get("年级"), it.get("学期"),
                it.get("一级") or it.get("章节") or it.get("单元"),
                it.get("二级"), it.get("三级"),
            ))
        return out
    raise SystemExit("只认 .xlsx / .xlsm / .json 三种文件。")
