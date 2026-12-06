# -*- coding: utf-8 -*-
"""网页版「只导入」：把成绩表存进库，顺手把各科满分存档。

设计约束：
- 入库**不自己写 SQL**，一律调 `db.import_csv`，保证和 core_run 走同一条路。
- 满分（150 / 150 / 150 / 50 / 50 这种混排）只有 loader 能解析出来，`db.py` 表里
  只存分数。所以额外读一遍表，把 `{考试: {科目: 满分}}` 写进 `data/meta/`。
  往期导出靠这份存档才能还原满分制，否则 150 分制科目会被当成 100 分算错。
"""
import json
import os

import store


def _files(path):
    """目录里要入库的成绩文件（自然排序，和逻辑层一致）。"""
    if os.path.isdir(path):
        try:
            return list(store._loader().scan_dir(path) or [])
        except Exception:  # noqa: BLE001 - scan_dir 不正常就退回朴素排序
            return [os.path.join(path, fn) for fn in sorted(os.listdir(path))
                    if fn.lower().endswith((".xlsx", ".xlsm", ".csv"))]
    return [path]


def read_fulls(path):
    """`{考试名: {科目: 满分}}`；读不出来就返回 {}，绝不因此挡住入库。"""
    files = _files(path)
    if not files:
        return {}
    try:
        rows = store._loader().load_many(files) or []
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for r in rows:
        try:
            name = str(r.get("考试") or "").strip()
            fulls = r.get("_满分")
        except AttributeError:      # rows 里混进非 dict，跳过
            continue
        if name and name not in out and isinstance(fulls, dict) and fulls:
            out[name] = {str(k): v for k, v in fulls.items()}
    return out


def save_fulls(fulls, stamp):
    """一场一个 json（不同场次满分可能不同，混一个 dict 会串）。"""
    saved = []
    if not fulls:
        return saved
    try:
        os.makedirs(store._meta_dir(), exist_ok=True)
    except OSError:
        return saved
    for i, (name, f) in enumerate(fulls.items()):
        fn = os.path.join(store._meta_dir(), "ingest-%s-%02d.json" % (stamp, i))
        try:
            with open(fn, "w", encoding="utf-8") as fh:
                json.dump({"考试": [name], "各科满分": f}, fh,
                          ensure_ascii=False, indent=2)
            saved.append(name)
        except OSError:
            pass
    return saved


def ingest(path, stamp=None):
    """把一个文件/目录入库。返回 `{新增场次, 库里全部场次, 文件数}`。

    失败抛异常（含 db.import_csv 的 SystemExit，由调用方翻译成 400）。
    """
    files = _files(path)
    if not files:
        raise RuntimeError("这个目录里没有 xlsx / xlsm / csv 文件")

    before = {e.get("name") for e in store.history_exams()}
    fulls = read_fulls(path)          # 先读满分：入库失败就别写存档
    store._db().import_csv(path if os.path.isdir(path) else files[0])
    names = [e.get("name") for e in store.history_exams()]
    added = [n for n in names if n not in before]

    saved = save_fulls(fulls, stamp or "ing")
    return {
        "added": added,               # 这次新进库的场次（前端直接 join 显示）
        "count": len(added),
        "exams": added,
        "all": names,
        "files": len(files),
        "fulls_saved": saved,
    }
