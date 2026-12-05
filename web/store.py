# -*- coding: utf-8 -*-
"""场次（考试）读取：把一份成绩表里有哪些考试读出来，供前端勾选。

刻意不依赖 FastAPI / 不 import app —— 可以单独跑、单独测。
真正的解析仍然交给逻辑层的 loader.py（一行都不改它），这里只是薄薄一层。
"""

import importlib.util
import json
import os
import re

_BASE = os.path.dirname(os.path.abspath(__file__))

# 往期成绩的两个缓存目录（都在 web/data/ 下，随 DATA_DIR 一起被 .gitignore 忽略）
PAST_DIR = os.path.join(_BASE, "data", "past")
META_DIR = os.path.join(_BASE, "data", "meta")

# 契约规定的人话提示：库里没存过这场的各科满分，只能按 100 分制猜
NO_FULL_WARN = "这场没有满分记录，按 100 分制导出，150 分制的科目可能不准"


def _find_root():
    """定位逻辑层根目录（core_run.py 所在），与 app.py 的探测保持一致。"""
    env = os.environ.get("CLASSDASH_PROJECT_ROOT")
    if env and os.path.isfile(os.path.join(env, "core_run.py")):
        return os.path.abspath(env)

    parent = os.path.dirname(_BASE)
    cands = [parent, os.path.join(parent, "班级小助手")]
    try:
        cands += [os.path.join(parent, n) for n in sorted(os.listdir(parent))]
    except OSError:
        pass
    for c in cands:
        if os.path.isfile(os.path.join(c, "core_run.py")):
            return os.path.abspath(c)
    return os.path.abspath(parent)


def project_root() -> str:
    """逻辑层根目录（core_run.py 所在），复用 app.py 的探测结果即可。"""
    # 服务运行时 app 模块已经加载，直接用它探测好的 PROJECT_ROOT；
    # 独立单测（没 import app）时回退到同样的探测逻辑。
    # 用 sys.modules 查而不用 import：避免单测时连带把整个 FastAPI 应用拉起来。
    import sys

    _app = sys.modules.get("app")
    root = getattr(_app, "PROJECT_ROOT", None) if _app is not None else None
    if root and os.path.isfile(os.path.join(root, "core_run.py")):
        return os.path.abspath(root)
    return _find_root()


_LOADER = None


def _loader():
    """按文件路径加载逻辑层的 loader.py（它不在 sys.path 里）。"""
    global _LOADER
    if _LOADER is not None:
        return _LOADER
    path = os.path.join(project_root(), "loader.py")
    spec = importlib.util.spec_from_file_location("_classdash_loader", path)
    if spec is None or spec.loader is None:
        raise ImportError("加载 loader.py 失败：%s" % path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _LOADER = mod
    return mod


def _flatten_files(paths):
    """把入参（文件或目录的混合）展平成文件列表，保持传入顺序。

    目录交给逻辑层 scan_dir：自然排序（01、02、10）与 core_run 完全一致。
    """
    files = []
    for p in paths or []:
        try:
            if os.path.isdir(p):
                files += list(_loader().scan_dir(p))
            elif os.path.isfile(p):
                files.append(p)
        except (Exception, SystemExit):  # noqa: BLE001 - 某个目录读不了就跳过，不挡路
            continue
    return files


def list_exams_many(paths: list[str]) -> list[str]:
    """多个文件（或目录）的场次合并去重，保持出现顺序。

    必须走逻辑层的 load_many（不是逐文件 load_rows），否则多文件里重名的场次
    拿不到 core_run 用的那个加注名（「期中（A-两场）」），用户勾了就会被 400 拒。
    """
    files = _flatten_files(paths)
    if not files:
        return []

    old = os.environ.get("DSH_NOWARN")
    os.environ["DSH_NOWARN"] = "1"          # 体检时别重复打 load_many 的重名警告
    try:
        rows = _loader().load_many(files)
    except (Exception, SystemExit):         # noqa: BLE001 - 读不出来就是没有场次
        rows = []
    finally:
        if old is None:
            os.environ.pop("DSH_NOWARN", None)
        else:
            os.environ["DSH_NOWARN"] = old

    seen = []
    for r in rows or []:
        e = (r.get("考试") or "").strip()
        if e and e not in seen:
            seen.append(e)
    return seen


def list_exams(xlsx_path: str) -> list[str]:
    """读一份成绩表，返回里面出现的考试名（按出现顺序去重）。出错返回 []。

    体检（validate.check_file）已经负责把格式错误讲给老师听，这里只负责
    「能读就报场次，读不了就闭嘴」，绝不因为读不出场次而让 /api/check 报错。
    """
    try:
        rows = _loader().load_rows(xlsx_path)
        seen = []
        for r in rows or []:
            e = (r.get("考试") or "").strip()
            if e and e not in seen:
                seen.append(e)
        return seen
    except (Exception, SystemExit):  # loader 解析失败时可能 raise SystemExit
        return []


# ---------------------------------------------------------------------------
# 往期成绩：读库里的场次 / 导成 xlsx / 存档「各科满分」
# ---------------------------------------------------------------------------

_DB = None


def _db():
    """按文件路径加载逻辑层的 db.py（它不在 web/ 的 sys.path 里）。

    和 _loader() 同一个套路。db.py 的库路径由环境变量 CLASSDASH_DB 决定，
    在它 import 的那一刻定死，所以这个模块只加载一次、全程复用。
    """
    global _DB
    if _DB is not None:
        return _DB
    path = os.path.join(project_root(), "db.py")
    spec = importlib.util.spec_from_file_location("_classdash_db", path)
    if spec is None or spec.loader is None:
        raise ImportError("加载 db.py 失败：%s" % path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _DB = mod
    return mod


def _read_meta_archives():
    """读出 web/data/meta/*.json，按运行号从新到旧排。

    存档里直接就是 analysis.json 的 meta（也兼容外面再包一层 {"meta": ...}）。
    坏文件跳过，绝不因为一个坏 json 让往期列表整体失败。
    """
    if not os.path.isdir(META_DIR):
        return []
    items = []
    for fn in os.listdir(META_DIR):
        if not fn.lower().endswith(".json"):
            continue
        try:
            with open(os.path.join(META_DIR, fn), "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and isinstance(data.get("meta"), dict):
            data = data["meta"]
        if isinstance(data, dict):
            items.append((fn, data))
    items.sort(key=lambda x: x[0], reverse=True)   # 运行号是时间戳，字符串排序 = 从新到旧
    return items


def fulls_for(name: str):
    """按考试名找「包含这一场的最近一次运行」的各科满分；找不到返回 None。"""
    key = (name or "").strip()
    if not key:
        return None
    for _fn, meta in _read_meta_archives():
        exams = meta.get("考试")
        if not isinstance(exams, (list, tuple)):
            continue
        try:
            hit = key in [str(x).strip() for x in exams]
        except Exception:  # noqa: BLE001 - 奇怪的考试名就当没命中
            hit = False
        if not hit:
            continue
        fulls = meta.get("各科满分")
        if isinstance(fulls, dict) and fulls:
            return {str(k): v for k, v in fulls.items()}
        return None
    return None


def history_exams() -> list[dict]:
    """库里已有的场次（契约 2.1 的形状），按录入顺序。"""
    out = []
    for d in _db().list_exams_detail() or []:
        name = (d.get("考试") or "").strip()
        if not name:
            continue
        out.append({
            "name": name,
            "people": int(d.get("人数") or 0),
            "subjects": int(d.get("科目数") or 0),
            "fulls": fulls_for(name),
        })
    return out


_BAD_FN = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _safe_filename(name: str) -> str:
    """考试名直接进文件名要防 Windows 非法字符，只影响文件名，表里「考试」列仍写原名。"""
    s = _BAD_FN.sub("_", str(name or "")).strip().strip(".")
    s = re.sub(r"\s+", " ", s)
    return s[:80] or "未命名"


def past_path(name: str) -> str:
    """这一场导出后的缓存路径（导出与删除共用同一个命名规则）。"""
    return os.path.join(PAST_DIR, "往期-%s.xlsx" % _safe_filename(name))


def export_past(name: str):
    """把库里这一场导成 xlsx（loader 认的表头），返回 (路径, warn 或 None)。

    库里没这场 / 没有分数 → 抛 ValueError（调用方决定怎么报给老师）。
    缺考写空单元格（写 0 会被算成 0 分）。
    """
    key = (name or "").strip()
    if not key:
        raise ValueError("要导出哪一场？")

    con = _db().connect()
    try:
        row = con.execute("SELECT id FROM exams WHERE name=?", (key,)).fetchone()
        if not row:
            raise ValueError("库里没有这场：%s" % key)
        eid = row[0]
        subjects = [r[0] for r in con.execute(
            "SELECT subject FROM scores WHERE exam_id=? "
            "GROUP BY subject ORDER BY MIN(rowid)", (eid,))]
        rows = con.execute(
            "SELECT s.sid, st.name, st.klass, s.subject, s.score "
            "FROM scores s JOIN students st ON st.sid = s.sid "
            "WHERE s.exam_id=? ORDER BY st.sid", (eid,)).fetchall()
    finally:
        con.close()

    if not subjects or not rows:
        raise ValueError("这场没有分数记录：%s" % key)

    # 按学生归并（同一学生的每一科都写在同一行）
    order, people = [], {}
    for sid, sname, klass, subject, score in rows:
        sid = (sid or "").strip()
        if sid not in people:
            people[sid] = {"姓名": (sname or "").strip(),
                           "班级": (klass or "").strip(),
                           "分数": {}}
            order.append(sid)
        people[sid]["分数"][subject] = score

    fulls = fulls_for(key)

    def _head(s):
        """有满分就当「XX成绩/共N分」，没有/值不合法就只写科目名（loader 按 100 算）。"""
        try:
            return "%s成绩/共%d分" % (s, int(fulls[s]))
        except (KeyError, TypeError, ValueError):
            return s

    headers = ["学号", "姓名", "班级", "考试"] + [_head(s) for s in subjects]

    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = "考试成绩"
    ws.append(headers)
    for sid in order:
        p = people[sid]
        line = [sid, p["姓名"], p["班级"], key]   # 「考试」列写原名，不加前缀
        for s in subjects:
            v = p["分数"].get(s)
            if v is None:
                line.append(None)                  # 缺考 = 空单元格
            else:
                f = float(v)
                line.append(int(f) if f == int(f) else f)
        ws.append(line)

    os.makedirs(PAST_DIR, exist_ok=True)
    path = past_path(key)
    wb.save(path)
    return path, (None if fulls else NO_FULL_WARN)


def delete_past_cache(name: str) -> bool:
    """删掉这一场的导出缓存（有才删，删不掉也不影响删库）。"""
    path = past_path(name)
    try:
        if os.path.isfile(path):
            os.remove(path)
            return True
    except OSError:
        pass
    return False


def delete_exam(name: str) -> int:
    """删掉库里一整场，返回删掉的分数条数（0 = 库里没这场）。"""
    return _db().delete_exam((name or "").strip())
