# -*- coding: utf-8 -*-
"""场次（考试）读取：把一份成绩表里有哪些考试读出来，供前端勾选。

刻意不依赖 FastAPI / 不 import app —— 可以单独跑、单独测。
真正的解析仍然交给逻辑层的 loader.py（一行都不改它），这里只是薄薄一层。
"""

import importlib.util
import os

_BASE = os.path.dirname(os.path.abspath(__file__))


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
