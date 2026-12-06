# -*- coding: utf-8 -*-
"""场次（考试）读取：把一份成绩表里有哪些考试读出来，供前端勾选。

刻意不依赖 FastAPI / 不 import app —— 可以单独跑、单独测。
真正的解析仍然交给逻辑层的 loader.py（一行都不改它），这里只是薄薄一层。
"""

import importlib.util
import json
import os
import re
import shutil
import sys

_BASE = os.path.dirname(os.path.abspath(__file__))

def _data_dir():
    """当前班级的数据目录（一个班一套：库、meta、往期、报告互不干扰）。"""
    try:
        import classes as _c
        cid = _c.current()
        if cid:
            return _c.dir_of(cid)
    except Exception:
        pass
    return os.path.join(_BASE, "data")


def _past_dir():
    return os.path.join(_data_dir(), "past")


def _meta_dir():
    return os.path.join(_data_dir(), "meta")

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
    path = os.path.join(_ensure_path(), "loader.py")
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
_DB_CID = None   # 当前 _DB 是哪个班的（切班要重新加载）


def _ensure_path():
    """把逻辑层根目录放进 sys.path。

    loader.py / db.py 是平铺模块，db.py 里直接 `import loader`；
    只用 spec_from_file_location 加载时它找不到兄弟模块，会报
    `ModuleNotFoundError: No module named 'loader'`。插一次就够，进程内无害。
    """
    root = project_root()
    if root not in sys.path:
        sys.path.insert(0, root)
    return root


def _db():
    """按文件路径加载逻辑层的 db.py（它不在 web/ 的 sys.path 里）。

    db.py 的库路径由环境变量 CLASSDASH_DB 决定，在它 import 的那一刻定死，
    所以**换了班级必须重新加载一次**：这里按当前班 id 做缓存键。
    """
    global _DB, _DB_CID
    cid = ""
    try:
        import classes as _c
        cid = _c.current()
        if cid:
            os.environ["CLASSDASH_DB"] = _c.db_path(cid)
        else:
            os.environ.pop("CLASSDASH_DB", None)
    except Exception:
        _c = None
    if _DB is not None and _DB_CID == cid:
        return _DB
    path = os.path.join(_ensure_path(), "db.py")
    spec = importlib.util.spec_from_file_location("_classdash_db", path)
    if spec is None or spec.loader is None:
        raise ImportError("加载 db.py 失败：%s" % path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _DB = mod
    _DB_CID = cid
    return mod


def _read_meta_archives():
    """读出 web/data/meta/*.json，按运行号从新到旧排。

    存档里直接就是 analysis.json 的 meta（也兼容外面再包一层 {"meta": ...}）。
    坏文件跳过，绝不因为一个坏 json 让往期列表整体失败。
    """
    if not os.path.isdir(_meta_dir()):
        return []
    items = []
    for fn in os.listdir(_meta_dir()):
        if not fn.lower().endswith(".json"):
            continue
        try:
            with open(os.path.join(_meta_dir(), fn), "r", encoding="utf-8") as f:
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
    return os.path.join(_past_dir(), "往期-%s.xlsx" % _safe_filename(name))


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

    os.makedirs(_past_dir(), exist_ok=True)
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


# ---------------------------------------------------------------------------
# 同名场次核对：上传的这场，库里是不是已经有、内容一不一样
# ---------------------------------------------------------------------------

_META_KEYS = ("学号", "姓名", "考试", "班级", "考号", "_满分")   # 最后一个就是 loader.FULL_KEY


def _cells_of_rows(rows, exam_name):
    """从 loader 读出来的行里，挑出某一场的 {学号: {科目: 分数}}。"""
    cells = {}
    for r in rows or []:
        if (r.get("考试") or "").strip() != exam_name:
            continue
        sid = (r.get("学号") or "").strip() or (r.get("姓名") or "").strip()
        if not sid:
            continue
        one = {}
        for k, v in r.items():
            if k in _META_KEYS:
                continue
            if v is None or v == "":
                continue
            try:
                one[k] = float(v)
            except (TypeError, ValueError):
                continue
        cells[sid] = one
    return cells


def _cells_of_db(exam_name):
    """库里某一场的 {学号: {科目: 分数}}（缺考不存在于 scores 表）。"""
    con = _db().connect()
    try:
        cur = con.execute(
            "SELECT sc.sid, sc.subject, sc.score FROM scores sc"
            " JOIN exams e ON e.id = sc.exam_id WHERE e.name = ?",
            (exam_name,),
        )
        cells = {}
        for sid, subject, score in cur.fetchall():
            cells.setdefault(sid, {})[subject] = None if score is None else float(score)
        return cells
    finally:
        con.close()


def _diff_cells(a, b):
    """两份 {sid:{subj:score}} 有几处不一样：学号差集 + 共同学号的科目差集。"""
    n = len(set(a) ^ set(b))
    for sid in set(a) & set(b):
        left, right = a[sid], b[sid]
        for subj in set(left) | set(right):
            x, y = left.get(subj), right.get(subj)
            if x is None and y is None:
                continue
            if x is None or y is None or abs(x - y) > 1e-9:
                n += 1
    return n


def check_same_name(paths, exam_name):
    """上传的这场在库里是否已有同名场次，内容是否一致。

    返回 {"status": "new"|"same"|"diff", "upload_rows": N, "db_rows": M,
          "diff_cells": K}：
      new  —— 库里没有，正常新增
      same —— 有且内容完全一致，直接以这次为准覆盖（无需老师干预）
      diff —— 有但内容不同，可能不是同一场，让老师决定改名还是覆盖
    """
    name = (exam_name or "").strip()
    if not name:
        return {"status": "new", "upload_rows": 0, "db_rows": 0, "diff_cells": 0}
    try:
        db_cells = _cells_of_db(name)
    except Exception:  # noqa: BLE001 - 库读不了就当没有，不能让体检整个失败
        return {"status": "new", "upload_rows": 0, "db_rows": 0, "diff_cells": 0}
    if not db_cells:
        return {"status": "new", "upload_rows": 0, "db_rows": 0, "diff_cells": 0}

    up_cells = {}
    for p in paths or []:
        try:
            rows = _loader().load_rows(p)
        except (Exception, SystemExit):  # noqa: BLE001
            continue
        for sid, one in _cells_of_rows(rows, name).items():
            up_cells.setdefault(sid, {}).update(one)
    if not up_cells:
        # 这份表里其实没有这场（可能是往期名），谈不上冲突
        return {"status": "new", "upload_rows": 0, "db_rows": len(db_cells), "diff_cells": 0}

    diff = _diff_cells(up_cells, db_cells)
    return {
        "status": "same" if diff == 0 else "diff",
        "upload_rows": len(up_cells),
        "db_rows": len(db_cells),
        "diff_cells": diff,
    }


# ---------------------------------------------------------------------------
# 改名：把「考试」列里的旧场次名换成新名，另存一份到 dst
# ---------------------------------------------------------------------------

def rename_exam_in_file(src, old, new, dst):
    """把 src 里 old 这一场的场次名改成 new，结果写到 dst。

    - xlsx/xlsm：找表头里的「考试」列，逐行改值；文件根本没有「考试」列时，
      场次名来自文件名，那就只改落盘的文件名（dst 由调用方给）。
    - csv：同上，按行改。
    返回 dst。
    """
    old = (old or "").strip()
    new = (new or "").strip()
    if not old or not new or old == new:
        raise ValueError("改名前后不能为空、也不能相同")

    ext = os.path.splitext(src)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        from openpyxl import load_workbook
        wb = load_workbook(src)
        hit = False
        for ws in wb.worksheets:
            head_row = None
            col = None
            for i, row in enumerate(ws.iter_rows(min_row=1, max_row=15, values_only=True), 1):
                names = [str(c).strip() if c is not None else "" for c in row]
                if "考试" in names:
                    head_row, col = i, names.index("考试") + 1
                    break
            if head_row is None:
                continue
            for r in range(head_row + 1, ws.max_row + 1):
                cur = ws.cell(row=r, column=col).value
                if cur is not None and str(cur).strip() == old:
                    ws.cell(row=r, column=col).value = new
                    hit = True
        if not hit:
            # 没有「考试」列，或列里没这个值：场次名来自文件名，改文件名即可
            wb.close()
            shutil.copy2(src, dst)
            return dst
        os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
        wb.save(dst)
        return dst

    if ext == ".csv":
        import csv
        with open(src, "r", encoding="utf-8-sig", newline="") as f:
            rows = list(csv.reader(f))
        idx = None
        head_at = None
        for i, row in enumerate(rows[:15]):
            names = [str(c).strip() for c in row]
            if "考试" in names:
                idx, head_at = names.index("考试"), i
                break
        if idx is None:
            shutil.copy2(src, dst)
            return dst
        hit = False
        for row in rows[head_at + 1:]:
            if len(row) > idx and str(row[idx]).strip() == old:
                row[idx] = new
                hit = True
        if not hit:
            shutil.copy2(src, dst)
            return dst
        os.makedirs(os.path.dirname(dst) or ".", exist_ok=True)
        with open(dst, "w", encoding="utf-8-sig", newline="") as f:
            csv.writer(f).writerows(rows)
        return dst

    raise ValueError("只支持 xlsx / csv 改场次名，收到的是 %s" % ext)
