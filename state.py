"""记录使用次数，用于「首次欢迎 / 熟悉度」文案。"""
import json
import os
import sys


def _app_dir():
    if getattr(sys, "frozen", False) and not os.environ.get("CLASSDASH_INNER_PY"):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


P = os.path.join(_app_dir(), "usage.json")


def _load():
    if os.path.exists(P):
        try:
            return json.load(open(P, encoding="utf-8"))
        except Exception:
            pass
    return {"runs": 0, "exams": 0}


def bump(flag="runs"):
    d = _load()
    d[flag] = d.get(flag, 0) + 1
    os.makedirs(os.path.dirname(P) or ".", exist_ok=True)
    json.dump(d, open(P, "w", encoding="utf-8"), ensure_ascii=False)
    return d[flag]


def runs():
    return _load().get("runs", 0)
