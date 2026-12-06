# -*- coding: utf-8 -*-
"""班级注册表：一个班 = 一套独立的数据目录（成绩库、报告、概览、往期互不干扰）。

布局：
  web/data/classes.json           {"current": "c1", "classes": [{id, grade, klass, school, teacher, created}]}
  web/data/classes/<id>/
      class.db                    这一班的成绩库
      meta/  past/  outputs/  uploads/  last_analysis.json  timetable.json
"""
import json
import os
import shutil
import time

BASE = os.path.dirname(os.path.abspath(__file__))          # .../src/app/web
DATA_ROOT = os.path.join(BASE, "data")
CLASS_ROOT = os.path.join(DATA_ROOT, "classes")
REG_PATH = os.path.join(DATA_ROOT, "classes.json")

SUBS = ("meta", "past", "outputs", "uploads")


def _read():
    try:
        with open(REG_PATH, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get("classes"), list):
            d.setdefault("current", "")
            return d
    except Exception:
        pass
    return {"current": "", "classes": []}


def _write(d):
    os.makedirs(DATA_ROOT, exist_ok=True)
    tmp = REG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=1)
    os.replace(tmp, REG_PATH)


def all_classes():
    return _read()["classes"]


def get(cid):
    for c in all_classes():
        if c.get("id") == cid:
            return c
    return None


def current():
    d = _read()
    cid = d.get("current") or ""
    if cid and get(cid):
        return cid
    lst = d["classes"]
    if lst:
        d["current"] = lst[0]["id"]
        _write(d)
        return lst[0]["id"]
    return ""


def set_current(cid):
    if not get(cid):
        return False
    d = _read()
    d["current"] = cid
    _write(d)
    return True


def dir_of(cid):
    return os.path.join(CLASS_ROOT, cid)


def db_path(cid):
    return os.path.join(dir_of(cid), "class.db")


def ensure_dirs(cid):
    os.makedirs(dir_of(cid), exist_ok=True)
    for s in SUBS:
        os.makedirs(os.path.join(dir_of(cid), s), exist_ok=True)


def display_name(c):
    if not c:
        return "未命名班级"
    name = ("%s %s" % (c.get("grade") or "", c.get("klass") or "")).strip()
    return name or "未命名班级"


def add(grade, klass, school="", teacher=""):
    d = _read()
    used = {c.get("id") for c in d["classes"]}
    n = 1
    while ("c%d" % n) in used:
        n += 1
    cid = "c%d" % n
    d["classes"].append({
        "id": cid,
        "grade": (grade or "").strip(),
        "klass": (klass or "").strip(),
        "school": (school or "").strip(),
        "teacher": (teacher or "").strip(),
        "created": time.strftime("%Y-%m-%d %H:%M"),
    })
    if not d.get("current"):
        d["current"] = cid
    _write(d)
    ensure_dirs(cid)
    return cid


def update(cid, **kw):
    d = _read()
    for c in d["classes"]:
        if c.get("id") == cid:
            for k in ("grade", "klass", "school", "teacher"):
                if k in kw and kw[k] is not None:
                    c[k] = str(kw[k]).strip()
            _write(d)
            return True
    return False


def remove(cid, drop_files=True):
    d = _read()
    keep = [c for c in d["classes"] if c.get("id") != cid]
    if len(keep) == len(d["classes"]):
        return False
    d["classes"] = keep
    if d.get("current") == cid:
        d["current"] = keep[0]["id"] if keep else ""
    _write(d)
    if drop_files:
        shutil.rmtree(dir_of(cid), ignore_errors=True)
    return True


def migrate_legacy():
    """把老版本的单班数据搬进第一个班（只跑一次）。"""
    if all_classes():
        return "already"
    app_root = os.path.dirname(BASE)                 # .../src/app
    legacy_db = os.path.join(app_root, "data", "class.db")
    legacy_profile = os.path.join(DATA_ROOT, "profile.json")

    prof = {}
    if os.path.isfile(legacy_profile):
        try:
            with open(legacy_profile, encoding="utf-8") as f:
                prof = json.load(f) or {}
        except Exception:
            prof = {}

    grade = prof.get("grade") or "高二"
    klass = prof.get("klass") or "3 班"
    if not isinstance(prof, dict):
        prof = {}
    cid = add(grade, klass, prof.get("school", ""), prof.get("teacher", ""))
    ensure_dirs(cid)

    moved = []
    if os.path.isfile(legacy_db):
        shutil.copy2(legacy_db, db_path(cid))
        moved.append("class.db")
    for name in ("meta", "past", "outputs", "uploads"):
        src = os.path.join(DATA_ROOT, name)
        if os.path.isdir(src):
            for item in os.listdir(src):
                s = os.path.join(src, item)
                dst = os.path.join(dir_of(cid), name, item)
                if os.path.exists(dst):
                    continue
                shutil.move(s, dst)
            moved.append(name)
    for name in ("last_analysis.json", "timetable.json"):
        src = os.path.join(DATA_ROOT, name)
        if os.path.isfile(src):
            shutil.move(src, os.path.join(dir_of(cid), name))
            moved.append(name)
    if os.path.isfile(legacy_profile):
        try:
            os.remove(legacy_profile)
            moved.append("profile.json")
        except OSError:
            pass
    return {"id": cid, "moved": moved}
