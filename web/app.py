# -*- coding: utf-8 -*-
"""班级小助手 · 网页版（M1：上传 → 体检 → 生成三份产物）

流程：
1. 打开首页，看到“支持什么文件”的小字提示
2. 上传成绩表，先做格式/内容体检，把问题直接说给老师看
3. 体检通过 → 点「开始生成」→ 子进程调 core_run.py → 拿到三份产物
4. 页面给下载链接（文件存 data/outputs/<运行号>/）

用法：python app.py    然后浏览器会自动打开 127.0.0.1:8000
"""

import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from typing import List
import urllib.error
import urllib.request
from urllib.parse import quote

from fastapi import FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from ingest import ingest
import ocr
from store import (_db, check_same_name, delete_exam, delete_past_cache,
                   export_past, history_exams, list_exams_many,
                   rename_exam_in_file)
from validate import check_file
import bank
import classes
import knowledge
import marks


BASE = os.path.dirname(os.path.abspath(__file__))

# AI key 是全局的（不跟班级走），存在 web/data/ai.json，不进 git
AI_CONF = os.path.join(BASE, "data", "ai.json")


def _load_ai_conf():
    try:
        with open(AI_CONF, encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d["key"] = (d.get("key") or "").strip()
            d["model"] = (d.get("model") or "").strip() or "deepseek-chat"
            return d
    except Exception:
        pass
    return {"key": "", "model": "deepseek-chat"}


def _save_ai_conf(conf):
    os.makedirs(os.path.dirname(AI_CONF), exist_ok=True)
    tmp = AI_CONF + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(conf, f, ensure_ascii=False, indent=2)
    os.replace(tmp, AI_CONF)


def _mask_key(k):
    k = (k or "").strip()
    if not k:
        return ""
    if len(k) <= 10:
        return k[:2] + "…"
    return k[:6] + "…" + k[-4:]
# 静态资源版本号：每次重启服务换一个，前端就不会抱着旧的 js/css 不放
_START = int(time.time())


def _find_project_root():
    """定位逻辑层根目录（core_run.py 所在处）。

    两种布局都要能跑：
      1) 仓库布局：  <项目根>/web/              → 上一级就是项目根
      2) 交付布局：  D:\\班级小助手\\web/       → 项目根是 <上一级>\\班级小助手\\
    也可以用环境变量 CLASSDASH_PROJECT_ROOT 显式指定（优先级最高）。
    """
    env = os.environ.get("CLASSDASH_PROJECT_ROOT")
    if env and os.path.isfile(os.path.join(env, "core_run.py")):
        return os.path.abspath(env)

    parent = os.path.dirname(BASE)
    cands = [parent, os.path.join(parent, "班级小助手")]
    try:
        cands += [os.path.join(parent, n) for n in sorted(os.listdir(parent))]
    except OSError:
        pass

    for c in cands:
        if os.path.isfile(os.path.join(c, "core_run.py")):
            return os.path.abspath(c)
    return os.path.abspath(parent)


PROJECT_ROOT = _find_project_root()

# 逻辑层的 paper.py 在项目根，组卷要用它
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)
from paper import build as paper_build  # noqa: E402
CORE_RUN = os.path.join(PROJECT_ROOT, "core_run.py")

DATA_DIR = os.path.join(BASE, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
OUTPUT_DIR = os.path.join(DATA_DIR, "outputs")
META_DIR = os.path.join(DATA_DIR, "meta")          # 每次生成后存档 meta（含各科满分）
PROFILE_PATH = os.path.join(DATA_DIR, "profile.json")   # 年级/班级/学校（旧路径，现在存在 classes.json）
LAST_ANALYSIS = os.path.join(DATA_DIR, "last_analysis.json")  # 最近一次生成的完整分析（概览页直接吃它）
for d in (UPLOAD_DIR, OUTPUT_DIR, META_DIR):
    os.makedirs(d, exist_ok=True)


def _apply_class():
    """把上面这些全局路径切到「当前班级」的目录上（每个请求进来先调一次）。"""
    global DATA_DIR, UPLOAD_DIR, OUTPUT_DIR, META_DIR, PROFILE_PATH, LAST_ANALYSIS
    try:
        classes.migrate_legacy()
    except Exception:
        pass
    cid = classes.current()
    if not cid:
        return None
    d = classes.dir_of(cid)
    classes.ensure_dirs(cid)
    DATA_DIR = d
    UPLOAD_DIR = os.path.join(d, "uploads")
    OUTPUT_DIR = os.path.join(d, "outputs")
    META_DIR = os.path.join(d, "meta")
    PROFILE_PATH = os.path.join(d, "profile.json")
    LAST_ANALYSIS = os.path.join(d, "last_analysis.json")
    return cid


ALLOWED_EXT = (".xlsx", ".xlsm", ".csv")
MAX_MB = 30
RUN_TIMEOUT = 180

app = FastAPI(title="班级小助手")
app.mount("/static", StaticFiles(directory=os.path.join(BASE, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(BASE, "templates"))


@app.middleware("http")
async def _class_scope(request, call_next):
    """每个请求先切到当前班级的目录，页面和接口才都落在同一套数据上。"""
    try:
        _apply_class()
    except Exception:
        pass
    return await call_next(request)


def _recent_uploads(n=10):
    """最近上传的文件名（只给人看，所以取原始文件名，不带时间戳目录）"""
    files = []
    for d in sorted(os.listdir(UPLOAD_DIR), reverse=True):
        sub = os.path.join(UPLOAD_DIR, d)
        if not os.path.isdir(sub) or d.startswith("."):
            continue
        for f in sorted(os.listdir(sub), reverse=True):
            if not f.startswith("."):
                files.append(f)
    return files[:n]


def _parse_past(raw):
    """把表单的 "期中,期末模拟"（也认全角逗号）和 JSON 的 ["期中"] 统一成去重列表。"""
    if not raw:
        return []
    if isinstance(raw, (list, tuple)):
        items = raw
    elif isinstance(raw, str):
        items = raw.replace("，", ",").split(",")
    else:
        items = [raw]
    names = []
    for item in items:
        n = str(item or "").strip()
        if n and n not in names:
            names.append(n)
    return names


def _archive_meta(run_id):
    """把这次运行 analysis.json 的 meta 存到 data/meta/<run_id>.json。

    库里只存分数、不存满分，往期导出时靠这份存档找回「各科满分」。
    读不到/写不了都只是少一条存档，绝不影响本次生成结果。
    """
    try:
        src = os.path.join(PROJECT_ROOT, "输出", "analysis.json")
        if not os.path.isfile(src):
            return
        with open(src, "r", encoding="utf-8") as f:
            meta = (json.load(f) or {}).get("meta")
        if not isinstance(meta, dict):
            return
        os.makedirs(META_DIR, exist_ok=True)
        dst = os.path.join(META_DIR, "%s.json" % os.path.basename(run_id))
        with open(dst, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=1)
    except (OSError, ValueError, TypeError):
        pass


def _load_profile():
    """读当前班级的年级/班级/学校/班主任。没有班级时返回 None。"""
    c = classes.get(classes.current())
    if c and (c.get("grade") or c.get("klass")):
        return {"grade": c.get("grade", ""), "klass": c.get("klass", ""),
                "school": c.get("school", ""), "teacher": c.get("teacher", "")}
    return None


def _has_analysis():
    """库里有没有跑过分析（生成时会给每场存一份 meta json）。"""
    try:
        return any(n.endswith(".json") for n in os.listdir(META_DIR))
    except OSError:
        return False


def _load_last_analysis():
    """最近一次生成的 analysis.json（概览页的图表和成绩表都直接吃它，不重算）。"""
    try:
        with open(LAST_ANALYSIS, encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("students"):
            return data
    except (OSError, ValueError):
        pass
    return None


def _phrases():
    """台词库：老师自己给的原话，改 语言模板.json 就能改所有文案（网页和 Word 共用）。"""
    try:
        with open(os.path.join(PROJECT_ROOT, "语言模板.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _pick(pool, idx):
    """从台词池里挑一句；池子短了就绕回来，空了给空串。"""
    if not pool:
        return ""
    return pool[idx % len(pool)]


def _build_todo(A):
    """今天先做这三件事——跟 Word 报告第一页同源，文案全取 语言模板.json 的「行动清单」。"""
    students = A.get("students") or []
    exams = (A.get("meta") or {}).get("考试") or []
    acts = (_phrases().get("行动清单") or {})
    out = []

    # ① 谈心：名次往回掉 6 名以上的前 3 位
    down = sorted([x for x in students if (x.get("较上次") or 0) <= -6],
                  key=lambda x: x.get("较上次") or 0)[:3]
    pool1 = acts.get("谈心") or []
    if down:
        names = "、".join(x.get("姓名") or "" for x in down)
        # 有人连着两场以上往下走，用更急的那句
        urgent = any((x.get("连续下滑") or 0) >= 2 for x in down)
        body = (_pick(pool1, 1 if urgent else 0)
                or "{名单}这几位最近名次回落明显，可以找他们聊聊。").replace("{名单}", names)
    else:
        body = "这次没有明显往回走的同学，按平常节奏跟进就好。"
    out.append({"icon": "①", "title": "今天可以找这几位聊聊", "body": body})

    # ② 重讲：最后一场里最该再讲一遍的那一科
    last = exams[-1] if exams else ""
    subj = ((A.get("exam_stats") or {}).get(last) or {}).get("科目") or {}
    pool2 = acts.get("重讲") or []
    if A.get("items"):
        worst = min(A["items"], key=lambda x: x.get("得分率") or 100)
        body2 = "%s 题全班得分率只有 %s%%，明天花 10 分钟再讲一遍这一类。" % (
            worst.get("题号"), worst.get("得分率"))
    elif subj:
        name, st = min(subj.items(), key=lambda kv: (kv[1].get("及格率", 999), kv[1].get("平均分", 0)))
        rate = st.get("及格率") or 0
        sd = st.get("标准差") or 0
        good = st.get("优秀率") or 100
        # 台词池里 5 句各有适用场景，按数据挑一句最贴的
        if rate < 60:
            idx = 4      # 及格率低
        elif sd >= 18:
            idx = 2      # 两极分化
        elif good < 20:
            idx = 1      # 高分同学不多
        elif rate >= 70:
            idx = 3      # 整体不错但基础还不够稳
        else:
            idx = 0
        body2 = (_pick(pool2, idx)
                 or "明天先花 10 分钟复习一下{科目}的基础。").replace(
            "{科目}", name).replace("{及格率}", "%s%%" % rate)
    else:
        body2 = "这一场没有可统计的科目分数。"
    out.append({"icon": "②", "title": "明天这节课能再讲讲", "body": body2})

    # ③ 表扬
    stars = [x.get("姓名") for x in (A.get("improved") or [])[:3] if x.get("姓名")]
    pool3 = acts.get("表扬") or []
    if stars:
        body3 = (_pick(pool3, 0)
                 or "{名单}同学近期进步明显，记得点名表扬。").replace("{名单}", "、".join(stars))
    else:
        body3 = "这次没有名次明显上升的同学，进步本来就需要时间攒。"
    out.append({"icon": "③", "title": "记得夸夸这几位", "body": body3})
    return out


def _load_timetable():
    """课表：老师导入过的优先，没有就用仓库里那份示例。"""
    for p in (os.path.join(DATA_DIR, "timetable.json"),
              os.path.join(BASE, "timetable.json")):
        try:
            with open(p, encoding="utf-8") as f:
                t = json.load(f)
            if isinstance(t, dict) and t.get("rows"):
                return t
        except (OSError, ValueError):
            continue
    return None


TT_COLS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
TT_SLOTS = [
    "早自习|7:30-7:55", "第一节|8:00-8:40", "第二节|9:10-9:50",
    "第三节|10:00-10:40", "第四节|10:50-11:30", "第五节|11:40-12:25",
    "午休", "第六节|14:30-15:10", "第七节|15:20-16:00",
    "第八节|16:10-16:50", "课管|17:00-17:40", "晚自习|18:50-22:00",
]


def _save_timetable(tt):
    """老师导入的课表存 data/timetable.json（覆盖仓库里那份示例）。"""
    path = os.path.join(DATA_DIR, "timetable.json")
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(tt, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return path


def _split_slot(name):
    """「第一节|8:00-8:40」或「第一节 8:00-8:40」→ ('第一节', '8:00-8:40')。"""
    import re as _re

    s = (name or "").strip()
    if "|" in s:
        a, b = s.split("|", 1)
        return a.strip(), b.strip()
    if "\n" in s:
        a, b = s.split("\n", 1)
        return a.strip(), b.strip()
    m = _re.search(r"(\d{1,2}:\d{2}\s*[–\-—~至]\s*\d{1,2}:\d{2})", s)
    if m:
        t = m.group(1).replace("—", "–").replace("~", "–").replace("至", "–")
        t = t.replace("-", "–").replace(" ", "")
        rest = (s[:m.start()] + " " + s[m.end():]).strip(" 　")
        return rest, t
    return s, ""


def _parse_timetable(path):
    """读老师填的课表 xlsx：找到「周一」表头那行，往下每行读 7 个格子。"""
    import openpyxl

    try:
        wb = openpyxl.load_workbook(path, data_only=True)
    except Exception as e:
        raise SystemExit("这个文件打不开，是不是不是 .xlsx？" + str(e)[:60])
    ws = wb.active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    if not rows:
        raise SystemExit("这个文件是空的。")
    head_i = None
    for i, r in enumerate(rows[:20]):
        hits = sum(1 for c in r if c and "周" in str(c))
        if hits >= 3:
            head_i = i
            break
    if head_i is None:
        raise SystemExit("没找到「周一 / 周二 …」那一行表头，先用「下载模板」拿到标准格式。")
    head = [str(c or "").strip() for c in rows[head_i]]
    c0 = 1
    for j, h in enumerate(head):
        if h.startswith("周"):
            c0 = j
            break
    cols = []
    for j in range(c0, min(c0 + 7, len(head))):
        cols.append(head[j] or TT_COLS[len(cols)])
    while len(cols) < 7:
        cols.append(TT_COLS[len(cols)])
    title = ""
    for r in rows[:head_i]:
        for c in r:
            if c and str(c).strip():
                title = str(c).strip()
                break
        if title:
            break
    out = []
    for r in rows[head_i + 1:]:
        name = str(r[0] or "").strip() if r else ""
        cells = []
        for j in range(c0, c0 + 7):
            v = r[j] if j < len(r) else None
            cells.append("" if v is None else str(v).strip())
        if not any(cells):
            a, b = _split_slot(name)
            t = (a + "|" + b).strip("|")
            if t and t not in ("时间段", "节次"):
                out.append({"break": t})
            continue
        a, b = _split_slot(name)
        out.append({"time": (a + "|" + b).strip("|"), "cells": cells})
    filled = sum(1 for r in out if r.get("cells") and any(r["cells"]))
    if not filled:
        raise SystemExit("表里一节课都没填，先在格子里写上科目再导入。")
    return {"title": title or "班级课表", "cols": cols, "rows": out}


def _side_ctx():
    """左栏头像是班主任姓氏的那个字；没填就显示「班」。"""
    prof = _load_profile() or {}
    t = (prof.get("teacher") or "").strip()
    return {"prof": prof, "teacher_char": (t[:1] if t else "班")}



def _render(request, name, ctx=None):
    """所有页面都要的左栏信息统一在这里塞进去，模板里不用各写一遍。"""
    c = _side_ctx()
    c["ver"] = _START
    if ctx:
        c.update(ctx)
    return templates.TemplateResponse(request, name, c)


@app.get("/")
def page_overview(request: Request):
    profile = _load_profile()
    if not profile:
        return RedirectResponse("/setup", status_code=303)
    A = _load_last_analysis()
    data_json = json.dumps(A, ensure_ascii=False) if A else ""
    tt = _load_timetable()
    return _render(request, "overview.html", {
        "nav": "overview",
        "profile": profile,
        "has_analysis": bool(A),
        "todo": _build_todo(A) if A else [],
        "data_json": data_json,
        "tt_json": json.dumps(tt, ensure_ascii=False) if tt else "",
    })


@app.get("/timetable")
def page_timetable(request: Request):
    profile = _load_profile()
    if not profile:
        return RedirectResponse("/setup", status_code=303)
    tt = _load_timetable()
    if not tt:
        tt = {"title": "班级课表", "cols": TT_COLS,
              "rows": [{"time": s} for s in TT_SLOTS]}
    return _render(request, "timetable.html", {
        "nav": "timetable",
        "tt_json": json.dumps(tt, ensure_ascii=False),
    })


@app.post("/api/timetable/import")
async def api_timetable_import(file: UploadFile = File(...)):
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    d = os.path.join(DATA_DIR, "uploads", "tt-" + stamp)
    os.makedirs(d, exist_ok=True)
    fn = os.path.basename(file.filename or "timetable.xlsx")
    path = os.path.join(d, fn)
    with open(path, "wb") as f:
        f.write(await file.read())
    try:
        tt = _parse_timetable(path)
    except SystemExit as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": "课表读不出来：" + str(e)[:120]},
                            status_code=500)
    _save_timetable(tt)
    return {"ok": True, "title": tt.get("title", ""), "rows": len(tt["rows"])}


@app.post("/api/timetable/save")
async def api_timetable_save(request: Request):
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "请求格式不对"}, status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"ok": False, "error": "请求格式不对"}, status_code=400)
    rows = body.get("rows") or []
    if not isinstance(rows, list):
        return JSONResponse({"ok": False, "error": "数据格式不对"}, status_code=400)
    out = []
    for r in rows:
        if not isinstance(r, dict):
            continue
        t = str(r.get("time") or "").strip()
        cells = [str(c or "").strip() for c in (r.get("cells") or [])][:7]
        while len(cells) < 7:
            cells.append("")
        if not any(cells):
            if t:
                out.append({"break": t})
            continue
        out.append({"time": t, "cells": cells})
    if not out:
        return JSONResponse({"ok": False, "error": "一格都没填"}, status_code=400)
    tt = {"title": str(body.get("title") or "").strip() or "班级课表",
          "cols": TT_COLS, "rows": out}
    _save_timetable(tt)
    return {"ok": True, "rows": len(out)}


@app.get("/import")
def page_import(request: Request, t: str = "exam"):
    return _render(request, "import.html", {
        "nav": "import",
        "tab": "quiz" if t == "quiz" else "exam",
        "uploads": _recent_uploads(),
        "levels": bank.LEVELS,
        "qtypes": bank.QTYPES,
    })


def _bank_path():
    return os.path.join(DATA_DIR, "questionbank.json")


@app.get("/data")
def page_data(request: Request, t: str = "exam", subj: str = "", level: str = "",
              qtype: str = "", chapter: str = ""):
    try:
        exams = history_exams()
    except Exception:
        exams = []
    kb = knowledge.load()
    qb = bank.load_bank(_bank_path())
    shown = bank.pick(qb, subject=subj, level=level, qtype=qtype)
    if chapter:
        shown = [q for q in shown if (q.get("chapter") or "").strip() == chapter]
    st = bank.stats(qb)
    rows = [{
        "id": q.get("id"),
        "summary": bank.summary(q),
        "subject": q.get("subject") or "",
        "level": q.get("level") or bank.UNRATED,
        "qtype": q.get("qtype") or "",
        "score": q.get("score") or 0,
        "paper": q.get("paper") or "",
        "created": q.get("created") or "",
        "chapter": q.get("chapter") or "",
        "kl": "、".join(q.get("knowledge") or []),
    } for q in shown]
    tab = "know" if t == "know" else ("quiz" if t == "quiz" else "exam")
    return _render(request, "data.html", {
        "nav": "data",
        "tab": tab,
        "exams": exams,
        "qstats": st,
        "qrows": rows,
        "subj": subj,
        "level": level,
        "qtype": qtype,
        "chapter": chapter,
        "levels": bank.LEVELS,
        "qtypes": bank.QTYPES,
        "tree": kb,
        "know_count": knowledge.count(kb),
        "know_zones": knowledge.zones_of(kb),
        "chapters": knowledge.chapter_names(kb, subj or None),
    })


_ASSISTANT_VIEWS = {
    "single": ("成绩分析",
               "这一场考得怎么样：各科水平、分数分布、谁进了谁退了。",
               "assistant_single.html"),
    "potential": ("潜力生挖掘",
                  "总分还不高，但一直在往上爬的那几个。",
                  "assistant_potential.html"),
    "vs": ("班级对对碰",
           "两个班的成绩摆在一起比。",
           "assistant_vs.html"),
}


def _class_digest(c):
    """一个班的横向摘要：人数、最后一场的各科平均、总分平均（对碰页用）。"""
    cid = c.get("id", "")
    out = {"id": cid, "name": classes.display_name(c), "people": 0,
           "subjects": {}, "total": 0.0, "exam": "", "school": c.get("school") or ""}
    p = classes.db_path(cid)
    if not os.path.isfile(p):
        return out
    try:
        con = sqlite3.connect(p)
    except Exception:
        return out
    try:
        out["people"] = con.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        row = con.execute("SELECT id, name FROM exams ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return out
        eid, en = row
        out["exam"] = en
        for s, v in con.execute(
                "SELECT subject, AVG(score) FROM scores WHERE exam_id=? "
                "AND score IS NOT NULL GROUP BY subject", (eid,)):
            out["subjects"][s] = round(float(v or 0), 1)
        t = con.execute(
            "SELECT AVG(t) FROM (SELECT sid, SUM(score) t FROM scores "
            "WHERE exam_id=? AND score IS NOT NULL GROUP BY sid)", (eid,)).fetchone()[0]
        out["total"] = round(float(t or 0), 1)
    except Exception:
        pass
    finally:
        con.close()
    return out


_PAPER_BLANK = {"选择题": 0, "填空题": 1, "计算题": 5, "实验题": 4, "简答/论述": 6, "其他": 3}


def _q_to_paper(q, no):
    """把题库里的一道题翻成 paper.py 认的题纲格式。"""
    stem = [x for x in (q.get("stem") or []) if x]
    opts = [x for x in (q.get("options") or []) if x]
    if opts:
        # A4 两栏很窄，选项两两一行
        for i in range(0, len(opts), 2):
            stem.append("　　".join(opts[i:i + 2]))
    subs = [x for x in (q.get("subs") or []) if x]
    if not stem and not subs:
        stem = ["（这道题还没有题干，先回题库补上）"]
    sc = q.get("score") or 0
    try:
        sc = float(sc)
        if sc == int(sc):
            sc = int(sc)          # 10.0 要印成 10 分
    except (TypeError, ValueError):
        sc = 0
    return {
        "编号": no,
        "分值": sc,
        "标签": q.get("tag") or "",   # 老题纲把题干首句放在「标签」里，卷面要印出来
        "题干": stem,
        "小问": subs,
        "留白": _PAPER_BLANK.get(q.get("qtype") or "", 3),
        "答案": q.get("answer") or "",
        "解析": [x for x in (q.get("analysis") or []) if x],
        "验算": q.get("verify") or "",
    }


@app.get("/paper")
def page_paper(request: Request):
    _apply_class()
    b = bank.load_bank(_bank_path())
    shown = bank.pick(b)
    rows = [{
        "id": q.get("id"),
        "summary": bank.summary(q),
        "subject": q.get("subject") or "",
        "level": q.get("level") or bank.UNRATED,
        "qtype": q.get("qtype") or "",
        "score": q.get("score") or 0,
        "kl": "、".join(q.get("knowledge") or []),
    } for q in shown]
    return _render(request, "paper.html", {
        "nav": "paper",
        "meta": {"title": "组卷", "sub": "勾几道题，排好顺序，出一份能直接打印的 A4 卷子。"},
        "qrows": rows,
        "qstats": bank.stats(b),
        "chapters": knowledge.chapter_names(knowledge.load(), None),
    })


@app.post("/api/paper/build")
async def api_paper_build(request: Request):
    _apply_class()
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "请求格式不对"}, status_code=400)
    ids = [str(i) for i in (body.get("ids") or [])]
    if not ids:
        return JSONResponse({"ok": False, "error": "先勾几道题再生成"}, status_code=400)
    b = bank.load_bank(_bank_path())
    by_id = {q.get("id"): q for q in b.get("questions", [])}
    picked = [by_id[i] for i in ids if i in by_id]
    if not picked:
        return JSONResponse({"ok": False, "error": "勾的题在题库里找不到了，刷新一下再试"}, status_code=400)

    total = 0.0
    for q in picked:
        try:
            total += float(q.get("score") or 0)
        except (TypeError, ValueError):
            pass

    title = (body.get("title") or "").strip() or "专项加练"
    sub = (body.get("subtitle") or "").strip()
    if not sub:
        parts = ["%d 道题" % len(picked)]
        if total:
            parts.append("满分 %g 分" % total)
        sub = " · ".join(parts)
    spec = {"标题": title, "副标题": sub, "题目": []}
    hint = (body.get("hint") or "").strip()
    if hint:
        spec["提示"] = hint
    tips = [x.strip() for x in (body.get("tips") or []) if str(x).strip()]
    if tips:
        spec["易错点"] = tips
    for i, q in enumerate(picked, 1):
        spec["题目"].append(_q_to_paper(q, i))

    rid = "paper-" + datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir = os.path.join(OUTPUT_DIR, rid)
    os.makedirs(out_dir, exist_ok=True)
    safe = re.sub(r'[\\/:*?"<>|]', "", title)[:40].strip() or "加练卷"
    name = safe + ".docx"
    out = os.path.join(out_dir, name)
    try:
        paper_build(spec, out)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": "生成失败：%s" % e}, status_code=500)

    # 记一笔卷子档案：登分和章节得分率都靠它（存的是组卷当时的快照）
    try:
        marks.add_paper(DATA_DIR, {
            "id": rid,
            "title": title,
            "items": [{
                "qid": q.get("id"),
                "no": i,
                "score": q.get("score"),
                "summary": (q.get("tag") or (q.get("stem") or [""])[0] or "")[:64],
                "chapter": q.get("chapter") or "",
                "knowledge": q.get("knowledge") or [],
                "qtype": q.get("qtype") or "",
                "level": q.get("level") or "",
                "subject": q.get("subject") or "",
            } for i, q in enumerate(picked, 1)],
        })
    except Exception:  # noqa: BLE001
        pass
    # 满分显示成整数（13 而不是 13.0），有半分才留一位小数
    total_show = int(total) if float(total).is_integer() else round(total, 1)
    return {"ok": True, "n": len(picked), "total": total_show, "name": name, "paper_id": rid,
            "url": "/download/%s/%s" % (rid, quote(name))}


def _students():
    """当前班的学生名单（登分表用）。库不在就是空。"""
    try:
        p = classes.db_path(classes.current())
        if not os.path.exists(p):
            return []
        con = sqlite3.connect(p)
        try:
            rows = con.execute("SELECT sid, name FROM students ORDER BY sid").fetchall()
        finally:
            con.close()
        return [{"sid": str(r[0]), "name": r[1] or ""} for r in rows]
    except Exception:  # noqa: BLE001
        return []


@app.get("/marks")
def page_marks(request: Request, pid: str = ""):
    _apply_class()
    papers = marks.list_papers(DATA_DIR)
    cur = marks.get_paper(DATA_DIR, pid) if pid else None
    if cur is None and papers:
        cur = papers[0]
    stu = _students()
    rows, chapters, stu_rows, filled = [], [], [], 0
    if cur:
        got = marks.load_marks(DATA_DIR, cur["id"])
        nos = [str(it["no"]) for it in cur["items"]]
        for s in stu:
            cells = got.get(str(s["sid"])) or {}
            if cells:
                filled += 1
            rows.append({
                "sid": s["sid"], "name": s["name"],
                "cells": {n: cells.get(n) for n in nos},
            })
        chapters = marks.chapter_stats(cur, got)
        stu_rows = marks.student_stats(cur, got, stu)
    return _render(request, "marks.html", {
        "nav": "marks",
        "papers": papers,
        "cur": cur,
        "rows": rows,
        "chapters": chapters,
        "stu_rows": stu_rows,
        "n_stu": len(stu),
        "n_filled": filled,
    })


@app.post("/api/marks/save")
async def api_marks_save(request: Request):
    _apply_class()
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": "请求格式不对"}, status_code=400)
    pid = (body.get("paper_id") or "").strip()
    p = marks.get_paper(DATA_DIR, pid)
    if not p:
        return JSONResponse({"ok": False, "error": "这张卷子找不到了，刷新一下"}, status_code=400)
    try:
        clean = marks.save_marks(DATA_DIR, pid, body.get("rows") or {})
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": "存不进去：%s" % e}, status_code=500)
    got = marks.load_marks(DATA_DIR, pid)
    return {"ok": True, "students": len(clean),
            "chapters": marks.chapter_stats(p, got)}


@app.get("/assistant/{view}")
def page_assistant(view: str, request: Request):
    if view not in _ASSISTANT_VIEWS:
        return RedirectResponse("/assistant/single", status_code=303)
    title, sub, tpl = _ASSISTANT_VIEWS[view]
    A = _load_last_analysis()
    ctx = {
        "nav": view,
        "meta": {"title": title, "sub": sub},
        "has_analysis": bool(A),
        "data_json": json.dumps(A, ensure_ascii=False) if A else "",
        "hints": _phrases().get("页面说明", {}).get(title, {}) or {},
    }
    if view == "vs":
        digests = [_class_digest(c) for c in classes.all_classes()]
        cur = classes.current()
        me = next((d for d in digests if d["id"] == cur), None)
        # 对比口径：所有班（含本班）的平均，用户明确要求「需要加上本班的」
        with_data = [d for d in digests if d["subjects"]]
        bucket = {}
        for d in with_data:
            for s, v in d["subjects"].items():
                bucket.setdefault(s, []).append(v)
        peers = {s: round(sum(v) / len(v), 1) for s, v in bucket.items()}
        subjects = sorted((me or {}).get("subjects") or peers)
        peer_label = "全部 %d 个班的平均" % len(with_data) if with_data else "全部班级平均"
        ctx["vs_json"] = json.dumps({
            "me": me, "peers": peers, "peersLabel": peer_label, "subjects": subjects,
            "digests": digests, "cur": cur,
        }, ensure_ascii=False)
        ctx["digests"] = digests
        ctx["cur"] = cur
        ctx["vs"] = {
            "n_classes": len(digests),
            "people": (me or {}).get("people", 0),
            "n_subjects": len(subjects),
            "me_name": (me or {}).get("name") or "当前班级",
            "has_peer": len(with_data) >= 2,
            "peer_label": peer_label,
            "need": not (me and me.get("subjects")),
        }
    return _render(request, tpl, ctx)


@app.get("/settings")
def page_settings(request: Request):
    conf = _load_ai_conf()
    return _render(request, "settings.html", {
        "nav": "settings",
        "ai": {"key": conf.get("key", ""), "model": conf.get("model", "deepseek-chat"),
               "mask": _mask_key(conf.get("key", ""))},
    })


@app.post("/api/ai/save")
def api_ai_save(key: str = Form(default=""), model: str = Form(default="")):
    conf = _load_ai_conf()
    key = (key or "").strip()
    if key:
        conf["key"] = key
    conf["model"] = (model or "").strip() or conf.get("model") or "deepseek-chat"
    _save_ai_conf(conf)
    return RedirectResponse("/settings?saved=1", status_code=303)


@app.post("/api/ai/clear")
def api_ai_clear():
    conf = _load_ai_conf()
    conf["key"] = ""
    _save_ai_conf(conf)
    return JSONResponse({"ok": True})


@app.post("/api/ai/test")
def api_ai_test():
    conf = _load_ai_conf()
    key = conf.get("key", "")
    if not key:
        return JSONResponse({"ok": False, "error": "还没填 key，先保存一个"}, status_code=400)
    payload = {
        "model": conf.get("model") or "deepseek-chat",
        "messages": [{"role": "user", "content": "只回复两个字：可以"}],
        "max_tokens": 12,
        "temperature": 0,
    }
    req = urllib.request.Request(
        "https://api.deepseek.com/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer " + key},
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        reply = data["choices"][0]["message"]["content"].strip().replace("\n", " ")
        return JSONResponse({"ok": True, "reply": reply[:20],
                             "model": data.get("model") or conf.get("model")})
    except urllib.error.HTTPError as e:
        reason = ""
        try:
            body = json.loads(e.read().decode("utf-8"))
            reason = (body.get("error") or {}).get("message") or ""
        except Exception:
            pass
        return JSONResponse({"ok": False, "error": "HTTP %d %s" % (e.code, reason)})
    except Exception as e:
        return JSONResponse({"ok": False, "error": "%s: %s" % (type(e).__name__, e)})


@app.get("/students")
def page_students(request: Request):
    A = _load_last_analysis()
    return _render(request, "students.html", {
        "nav": "portrait",
        "has_analysis": bool(A and A.get("students")),
        "data_json": json.dumps(A, ensure_ascii=False) if A else "",
    })


def _list_runs(limit=120):
    """扫 data/outputs 下的每次运行，新的在前。报告库靠这个出列表。"""
    if not os.path.isdir(OUTPUT_DIR):
        return []
    out = []
    for run_id in sorted(os.listdir(OUTPUT_DIR), reverse=True):
        if run_id.startswith("paper-"):
            continue                       # 组卷生成的文件不进报告库
        d = os.path.join(OUTPUT_DIR, run_id)
        if not os.path.isdir(d):
            continue
        files = []
        for fn in sorted(os.listdir(d)):
            p = os.path.join(d, fn)
            if not os.path.isfile(p) or fn.startswith(("_", ".")):
                continue
            if not fn.lower().endswith((".docx", ".png")):
                continue
            files.append({
                "name": fn,
                "size_kb": round(os.path.getsize(p) / 1024, 1),
                "url": "/download/%s/%s" % (run_id, quote(fn)),
            })
        if not files:
            continue
        exams = []
        try:
            mp = os.path.join(META_DIR, "%s.json" % run_id)
            if os.path.isfile(mp):
                with open(mp, encoding="utf-8") as f:
                    exams = list((json.load(f) or {}).get("考试") or [])
        except (OSError, ValueError):
            exams = []
        try:
            at = datetime.strptime(run_id, "%Y%m%d-%H%M%S").strftime("%Y-%m-%d %H:%M")
        except ValueError:
            at = run_id
        out.append({
            "run_id": run_id,
            "at": at,
            "exams": exams,
            "files": files,
            "total_kb": round(sum(f["size_kb"] for f in files), 1),
            "has_chart": os.path.isfile(os.path.join(d, "analysis.json")),
        })
        if len(out) >= limit:
            break
    return out


@app.get("/reports")
def page_reports(request: Request, tab: str = "report"):
    return _render(request, "reports.html", {
        "nav": "print" if tab == "print" else "report",
        "runs": _list_runs(),
    })


@app.get("/print/{run_id}")
def page_print(request: Request, run_id: str):
    """报告库里的「打印预览」：把这次运行的分析快照渲染成一张可打印的页。"""
    rid = os.path.basename(run_id)
    A = None
    an = os.path.join(OUTPUT_DIR, rid, "analysis.json")
    if os.path.isfile(an):
        try:
            with open(an, encoding="utf-8") as f:
                A = json.load(f)
        except (OSError, ValueError):
            A = None
    prof = _load_profile() or {}
    meta = (A or {}).get("meta") or {}
    exams = list(meta.get("考试") or [])
    klass = (meta.get("班级") or "").strip()
    if not klass:
        klass = " ".join(x for x in (prof.get("grade", ""), prof.get("klass", "")) if x).strip()
    try:
        at = datetime.strptime(rid, "%Y%m%d-%H%M%S").strftime("%Y-%m-%d %H:%M")
    except ValueError:
        at = rid
    return templates.TemplateResponse(request, "print.html", {
        "ver": _START,
        "A": bool(A),
        "data_json": json.dumps(A, ensure_ascii=False) if A else "",
        "klass": klass or "班级",
        "at": at,
        "exams_line": " → ".join(exams),
        "n_exams": len(exams),
        "people": meta.get("人数") or 0,
    })


@app.get("/setup")
def page_setup(request: Request):
    profile = _load_profile()
    stats = {}
    if profile:
        try:
            stats = _db().class_stats()
        except Exception:  # noqa: BLE001  库还没建就当没有
            stats = {}
    return _render(request, "setup.html", {
        "nav": "", "profile": profile, "stats": stats,
    })


@app.post("/api/profile")
def api_profile(grade: str = Form(default=""), klass: str = Form(default=""),
                school: str = Form(default=""), teacher: str = Form(default="")):
    grade = (grade or "").strip()
    klass = (klass or "").strip()
    if not grade or not klass:
        return RedirectResponse("/setup", status_code=303)
    cid = classes.current()
    if cid:
        classes.update(cid, grade=grade, klass=klass, school=school, teacher=teacher)
    else:
        classes.add(grade, klass, school, teacher)
    return RedirectResponse("/setup", status_code=303)


def _class_brief(c):
    """每个班「几名学生 · 几场考试」（直接读那一班的库，不打扰当前班）。"""
    out = {"people": 0, "exams": 0}
    p = classes.db_path(c.get("id", ""))
    if os.path.isfile(p):
        try:
            con = sqlite3.connect(p)
            try:
                out["people"] = con.execute("SELECT COUNT(*) FROM students").fetchone()[0]
                out["exams"] = con.execute("SELECT COUNT(*) FROM exams").fetchone()[0]
            finally:
                con.close()
        except Exception:
            pass
    return out


@app.get("/classes")
def page_classes(request: Request):
    """班级列表：切换、新建、删除。"""
    cur = classes.current()
    items = []
    for c in classes.all_classes():
        b = _class_brief(c)
        bits = [x for x in (c.get("school"), c.get("teacher")) if x]
        items.append({
            "id": c.get("id"),
            "name": classes.display_name(c),
            "meta": " · ".join(bits + ["%d 名学生" % b["people"], "%d 场考试" % b["exams"]]),
        })
    return _render(request, "classes.html", {
        "nav": "", "items": items, "cur": cur,
        "active": classes.get(cur) or {},
    })


@app.post("/api/classes/add")
def api_class_add(grade: str = Form(default=""), klass: str = Form(default=""),
                  school: str = Form(default=""), teacher: str = Form(default="")):
    """新建一个班并切过去（年级班级必填，学校和班主任可空）。"""
    grade = (grade or "").strip()
    klass = (klass or "").strip()
    if not grade or not klass:
        return RedirectResponse("/classes", status_code=303)
    cid = classes.add(grade, klass, school, teacher)
    classes.set_current(cid)
    return RedirectResponse("/classes", status_code=303)


@app.post("/api/classes/switch")
def api_class_switch(cid: str = Form(default="")):
    if classes.set_current((cid or "").strip()):
        return RedirectResponse("/", status_code=303)
    return RedirectResponse("/classes", status_code=303)


@app.post("/api/classes/delete")
def api_class_delete(cid: str = Form(default="")):
    """删掉一个班（连它的成绩库和报告一起删）。只剩最后一个班时不让删。"""
    cid = (cid or "").strip()
    if not cid or len(classes.all_classes()) <= 1:
        return RedirectResponse("/classes", status_code=303)
    classes.remove(cid, drop_files=True)
    return RedirectResponse("/classes", status_code=303)


@app.post("/api/rename-exam")
async def api_rename_exam(request: Request):
    """给库里的一场考试改名（已有数据列表右键触发）。"""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        body = {}
    old = str((body or {}).get("old") or "").strip()
    new = str((body or {}).get("new") or "").strip()
    if not old or not new:
        return JSONResponse({"ok": False, "error": "名字不能空着"}, status_code=400)
    cnt, err = _db().rename_exam(old, new)
    if err:
        return JSONResponse({"ok": False, "error": err}, status_code=400)
    delete_past_cache(old)       # 旧名字的导出缓存没用了
    return {"ok": True, "old": old, "new": new, "renamed": cnt}


@app.post("/api/check")
async def api_check(
    files: list[UploadFile] = File(default=[]),
    file: UploadFile | None = File(default=None),
    past: str = Form(default=""),
):
    """一次收 1~N 个成绩表（M3 多文件；`file` 保留给 M2 前端兼容）。

    所有文件落进**同一个** data/uploads/<stamp>/ 目录，文件名保持原样
    （core_run.py 会拿文件名当场次名），再把目录当数据源跑。
    """
    items = list(files) + ([file] if file else [])
    if not items:
        return JSONResponse({"ok": False, "errors": ["没有收到文件"]}, status_code=400)

    # 先整体校验扩展名与体积，任一不合法直接 400，一个字节都不落盘
    staged = []
    total = 0
    for item in items:
        name = item.filename or "未命名"
        ext = os.path.splitext(name)[1].lower()
        if ext not in ALLOWED_EXT:
            return JSONResponse(
                {"ok": False, "errors": ["只支持 xlsx / csv，收到的是 %s" % (ext or "无扩展名")]},
                status_code=400,
            )
        raw = await item.read()
        if len(raw) > MAX_MB * 1024 * 1024:
            return JSONResponse(
                {"ok": False, "errors": ["文件超过 %d MB，成绩单不应该这么大" % MAX_MB]},
                status_code=400,
            )
        total += len(raw)
        staged.append((name, raw))

    if total > MAX_MB * 2 * 1024 * 1024:
        return JSONResponse(
            {"ok": False, "errors": ["一次最多传 %d MB" % (MAX_MB * 2)]},
            status_code=400,
        )

    # 每次上传单独一个时间戳目录，文件名保持原样。
    # 原因：core_run.py 在没有「考试」列时会拿文件名当场次名，
    # 如果带上 "20261205-135958_" 前缀，报告里就会印出这串数字。
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    sub = os.path.join(UPLOAD_DIR, stamp)
    os.makedirs(sub, exist_ok=True)

    file_results = []
    all_errors = []
    all_warnings = []
    saved_paths = []
    for name, raw in staged:
        base = os.path.basename(name)
        saved = os.path.join(sub, base)
        with open(saved, "wb") as f:
            f.write(raw)
        saved_paths.append(saved)

        try:
            result = check_file(saved)
        except Exception as e:  # noqa: BLE001
            result = {"ok": False, "file": name, "errors": ["读取时出错：%s" % e],
                      "warnings": [], "info": {}}

        entry = {
            "name": result.get("file") or name,
            "size_kb": round(len(raw) / 1024, 1),
            "ok": bool(result.get("ok")),
            "errors": list(result.get("errors") or []),
            "warnings": list(result.get("warnings") or []),
            "info": dict(result.get("info") or {}),
        }
        file_results.append(entry)
        all_errors += ["[%s] %s" % (entry["name"], e) for e in entry["errors"]]
        all_warnings += entry["warnings"]

    # 一张表里有哪些考试（给前端勾选用）。读不出来就是 []，不挡路。
    exams = list_exams_many(saved_paths)

    # 往期成绩：勾了才导出，导出只喂给 core_run，不会重复入库（不调用 import_csv）
    past_names = _parse_past(past)
    past_ok = []
    if past_names:
        extra_exams = []
        for name in past_names:
            if name in exams:
                # 本次表里已经有同一场：新数据优先，不再导一份（否则两场重名）
                past_ok.append({"name": name, "ok": True})
                continue
            try:
                _exported, warn = export_past(name)
            except Exception as e:  # noqa: BLE001 - 单场失败不挡其它场次
                past_ok.append({"name": name, "ok": False})
                all_errors.append("[往期 %s] %s" % (name, str(e) or "导出失败"))
                continue
            entry = {"name": name, "ok": True}
            if warn:
                entry["warn"] = warn
            past_ok.append(entry)
            extra_exams.append(name)
        exams = exams + [n for n in extra_exams if n not in exams]

    ok = all(f["ok"] for f in file_results) and not all_errors
    resp = {
        "ok": ok,
        "count": len(file_results),
        "files": file_results,
        "errors": all_errors,
        "warnings": all_warnings,
        "exams": exams,
    }

    # 同名场次核对：上传的场次里，库里已经有同名的，内容一样就静默覆盖，
    # 不一样要提醒老师「可能不是同一场，可以改名」。
    existing = []
    if ok:
        for name in exams:
            info = check_same_name(saved_paths, name)
            if info.get("status") in ("same", "diff"):
                existing.append({"name": name, **info})
    if existing:
        resp["existing"] = existing
    if past_names:
        resp["past_ok"] = past_ok
    if len(file_results) == 1:
        # 单文件保持 M2 的显示效果：info 合并该文件的 info，saved_as 仍是两段式
        info = {"文件数": "1 个", "总大小": "%.1f KB" % (file_results[0]["size_kb"])}
        info.update(file_results[0]["info"])
        resp["info"] = info
        resp["size_kb"] = file_results[0]["size_kb"]
        resp["file"] = file_results[0]["name"]      # M2 前端/脚本读的顶层字段
        resp["saved_as"] = "%s/%s" % (stamp, os.path.basename(saved_paths[0]))
    else:
        resp["info"] = {"文件数": "%d 个" % len(file_results),
                        "总大小": "%.1f KB" % (total / 1024)}
        resp["saved_as"] = stamp
    return JSONResponse(resp)


@app.get("/api/history")
def api_history():
    """库里已有的往期场次（契约 2.1）。任何异常都 200 + ok:false，别 500。"""
    try:
        return {"ok": True, "exams": history_exams()}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "errors": ["读取往期成绩失败：%s" % e]}


@app.post("/api/delete-exam")
async def api_delete_exam(request: Request):
    """删掉库里一整场（契约 2.2），学生档案保留。"""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 - 空 body / 坏 json 都按没给名字处理
        body = None
    raw = body.get("name") if isinstance(body, dict) else None
    name = raw.strip() if isinstance(raw, str) else ""
    if not name:
        return JSONResponse({"ok": False, "errors": ["要删哪一场？"]}, status_code=400)

    try:
        deleted = delete_exam(name)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"ok": False, "errors": ["删除失败：%s" % e]},
                            status_code=500)
    if not deleted:
        return JSONResponse({"ok": False, "errors": ["库里没有这场：%s" % name]},
                            status_code=404)
    delete_past_cache(name)          # 别让下次再导出一个已删除的场次
    return {"ok": True, "deleted": deleted, "name": name}


def _build_summary(src_path, want_exams=None):
    """从 PROJECT_ROOT/输出/analysis.json 的 meta 里攒出这次运行的 summary。

    只做「告诉前端这次到底分析了什么」，所以整段都是尽力而为：
    文件没生成、JSON 坏了、字段缺失/类型不对，一律当成没有这一项，
    最坏返回 {}，绝不让 /api/run 因为它 500（契约明确要求）。

    want_exams：老师这次勾选的场次（空 = 全选）。用来区分「他自己取消的」
    和「被 4 场上限截断的」，两者文案不一样。
    """
    try:
        analysis = os.path.join(PROJECT_ROOT, "输出", "analysis.json")
        with open(analysis, "r", encoding="utf-8") as f:
            meta = (json.load(f) or {}).get("meta") or {}
        if not isinstance(meta, dict):
            return {}

        summary = {}
        # 直接同名的四项：有才放，值原样透传
        for key in ("班级", "人数", "缺考记录数", "满分"):
            if key in meta and meta[key] is not None:
                summary[key] = meta[key]
        # 考试前端要 join 成「读了 N 场：…」，必须是数组，坏了就当没有
        exams_meta = meta.get("考试")
        if isinstance(exams_meta, (list, tuple)):
            summary["考试"] = list(exams_meta)
        # 科目只报个数（前端 chip 是「N 个科目」，不列全名）
        subjects = meta.get("科目")
        if isinstance(subjects, (list, tuple)):
            summary["科目数"] = len(subjects)

        # 「跳过」只在真的「被丢掉了」时出现，而且要分清是哪一种，文案才不会说错：
        #   a) 老师自己取消了勾选 → 数据源里有、但他没勾
        #   b) 超了「一次最多 4 场」被程序截断 → 没勾选时，数据源里的场次比分析的多
        # 注意：勾选了场次时 core_run 走 --exams 分支，不会触发 4 场上限，
        # 所以这两种情况互斥，用 scope 有没有值就能分开。
        try:
            scope = [str(x).strip() for x in (want_exams or []) if str(x).strip()]
            available = list_exams_many([src_path])
            if scope:
                skipped = [e for e in available if e not in scope]
                reason = "未勾选"
            else:
                skipped = [e for e in available
                           if e not in (summary.get("考试") or [])]
                reason = "上限"
            if skipped:
                summary["跳过"] = skipped
                summary["跳过原因"] = reason
        except Exception:  # noqa: BLE001 - 算不出来就不报跳过，不能影响主流程
            pass

        return summary
    except Exception:  # noqa: BLE001 - 读不到/解析失败都当没有 summary
        return {}


def _resolve_upload(saved_as):
    """把前端回传的 `saved_as` 解析成 data/uploads 下的真实路径。

    一段式 = 目录（多文件，M3），两段式 = 目录/文件名（单文件，M2 兼容）。
    返回 (path, None) 或 (None, 错误文案)，绝不返回 UPLOAD_DIR 之外的东西。
    """
    parts = [os.path.basename(p) for p in str(saved_as or "").replace("\\", "/").split("/") if p]
    if len(parts) not in (1, 2):
        return None, "找不到刚上传的文件，请重新上传"
    if any(p in (".", "..") for p in parts):
        return None, "找不到刚上传的文件，请重新上传"
    path = os.path.join(UPLOAD_DIR, *parts)
    upload_root = os.path.abspath(UPLOAD_DIR)
    if not (os.path.abspath(path) == upload_root
            or os.path.abspath(path).startswith(upload_root + os.sep)):
        return None, "找不到刚上传的文件，请重新上传"
    if not os.path.exists(path):
        return None, "找不到刚上传的文件，请重新上传"
    return path, None


def _run_core_inprocess(run_src, extra_args, env):
    """打包成 exe 之后跑 core_run：没有第二个 python.exe，只能在本进程里按脚本执行。

    返回 (returncode, stdout, stderr)。会临时改 argv / cwd / 环境变量，跑完还原。
    """
    import contextlib
    import io
    import runpy
    import traceback as _tb

    old_argv = list(sys.argv)
    old_cwd = os.getcwd()
    old_env = {k: os.environ.get(k) for k in env}
    buf, err = io.StringIO(), io.StringIO()
    code = 0
    try:
        for k, v in env.items():
            os.environ[k] = str(v)
        sys.argv = ["core_run.py", run_src] + list(extra_args)
        os.chdir(PROJECT_ROOT)
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            runpy.run_path(CORE_RUN, run_name="__main__")
    except SystemExit as e:
        c = getattr(e, "code", 0)
        code = c if isinstance(c, int) else (0 if c is None else 1)
    except Exception:
        err.write(_tb.format_exc())
        code = 1
    finally:
        sys.argv = old_argv
        try:
            os.chdir(old_cwd)
        except OSError:
            pass
        for k, v in old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return code, buf.getvalue(), err.getvalue()


def _run_core(run_src, want_exams):
    """跑一次 core_run 并把产物收进本次运行目录。返回 (payload, status_code)。"""
    extra_args = []
    if want_exams:
        # 目录（多文件）或单个文件都能给出该数据源里所有场次
        available = list_exams_many([run_src])
        missing = [n for n in want_exams if n not in available]
        if missing:
            return {"ok": False, "errors": ["这些场次不在文件里：%s" % "、".join(missing)]}, 400
        # 中文原样拼参数，不做 urlencode、不加引号
        extra_args.append("--exams=%s" % ",".join(want_exams))
        # 勾选的先后就是老师排的顺序：--exams 只负责筛选（保留数据源顺序），
        # 重排必须再给 --order，否则前端调了↑↓报告里还是原顺序
        extra_args.append("--order=%s" % ",".join(want_exams))

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    # 网页版里配的 AI key（优先级低于系统环境变量，不覆盖老师自己设的）
    _cf = _load_ai_conf()
    if _cf.get("key") and not os.environ.get("DEEPSEEK_API_KEY"):
        env["DEEPSEEK_API_KEY"] = _cf["key"]
    if _cf.get("model") and not os.environ.get("DEEPSEEK_MODEL"):
        env["DEEPSEEK_MODEL"] = _cf["model"]
    # 报告封面要印「高二 3 班」这一行：表里没「班级」列时用它兜底
    prof = _load_profile() or {}
    klass_line = " ".join(x for x in (prof.get("grade", ""), prof.get("klass", "")) if x).strip()
    if klass_line:
        env["CLASSDASH_KLASS"] = klass_line
    # 生成必须写进「当前班级」的库，不能落到逻辑层默认的 data/class.db
    cid = classes.current()
    if cid:
        env["CLASSDASH_DB"] = classes.db_path(cid)
    t0 = time.time()
    if getattr(sys, "frozen", False):
        # 打包成 exe 后 sys.executable 就是本 exe，用 --inner 让它「当 python 跑一次脚本」
        env["CLASSDASH_INNER_PY"] = "1"
        _cmd = [sys.executable, "--inner", CORE_RUN, run_src] + extra_args
    else:
        _cmd = [sys.executable, CORE_RUN, run_src] + extra_args

    try:
        proc = subprocess.run(
            _cmd,
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=RUN_TIMEOUT,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return {"ok": False, "errors": [
            "生成超时（超过 %d 秒），数据可能太大了" % RUN_TIMEOUT]}, 504
    _code, _out, _err = proc.returncode, proc.stdout, proc.stderr

    elapsed = round(time.time() - t0, 2)
    log = ((_out or "") + (_err or "")).strip()

    if _code != 0:
        return {"ok": False, "elapsed": elapsed, "log": log[-1500:],
                "errors": ["生成失败，下面是程序输出，可以直接截图给小助手"]}, 500

    # 把 输出/ 里的产物拷进这次运行的目录
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir = os.path.join(OUTPUT_DIR, run_id)
    os.makedirs(run_dir, exist_ok=True)
    out_src = os.path.join(PROJECT_ROOT, "输出")
    files = []
    if os.path.isdir(out_src):
        for fn in sorted(os.listdir(out_src)):
            src = os.path.join(out_src, fn)
            if not os.path.isfile(src):
                continue
            if fn.startswith("cover_"):      # 封面是中间图，不算交付物
                continue
            if fn.lower().endswith((".docx", ".png")):
                shutil.copy2(src, os.path.join(run_dir, fn))
                files.append({
                    "name": fn,
                    "size_kb": round(os.path.getsize(src) / 1024, 1),
                    "url": "/download/%s/%s" % (run_id, quote(fn)),
                })

    # 存档这次的 meta（考试 + 各科满分），往后导出往期时靠它还原满分制
    _archive_meta(run_id)

    # 留一份分析快照：报告库里的「打印/预览」直接读它，不用重跑
    try:
        src_an = os.path.join(out_src, "analysis.json")
        if os.path.isfile(src_an):
            shutil.copy2(src_an, os.path.join(run_dir, "analysis.json"))
    except OSError:
        pass

    # 概览页要用最近一次的完整分析：图表和成绩表都直接吃它，不重新算
    try:
        src_an = os.path.join(out_src, "analysis.json")
        if os.path.isfile(src_an):
            os.makedirs(DATA_DIR, exist_ok=True)
            shutil.copy2(src_an, LAST_ANALYSIS)
    except OSError:
        pass

    return {"ok": True, "run_id": run_id, "elapsed": elapsed,
            "files": files, "log": log[-1500:],
            "summary": _build_summary(run_src, want_exams)}, 200


@app.post("/api/import")
async def api_import(request: Request):
    """只入库，不出报告（M7：导入页只负责导入）。

    body: {"saved_as": "...", "rename": {...}, "confirm_overwrite": [...]}
    """
    try:
        body = await request.json()
    except Exception:            # noqa: BLE001 - 前端只会发 JSON；发成别的就当没给参数
        body = {}
    if not isinstance(body, dict):
        body = {}
    path, err = _resolve_upload(body.get("saved_as"))
    if err:
        return JSONResponse({"ok": False, "errors": [err]}, status_code=400)

    # 同名但内容不同：必须先明确是覆盖还是改名，否则会把库里那一场悄悄盖掉
    _confirm = body.get("confirm_overwrite")
    if isinstance(_confirm, str):
        _confirm = [_confirm]
    confirm_set = {str(x).strip() for x in (_confirm or []) if str(x).strip()}
    rename_map = body.get("rename") if isinstance(body.get("rename"), dict) else {}

    undecided = []
    for name in list_exams_many([path]):
        try:
            same = check_same_name([path], name)
        except Exception:            # noqa: BLE001 - 查不到就当没有历史，不拦人
            continue
        if same.get("status") == "diff" and name not in confirm_set and name not in rename_map:
            undecided.append(name)
    if undecided:
        return JSONResponse(
            {"ok": False, "errors": [
                "「%s」库里已有同名场次但内容不同，请先选「覆盖库里那场」或「换个名字」再导入"
                % "、".join(undecided)]},
            status_code=400,
        )

    # 改名：把上传文件里这一场的「考试」列改掉，库里就不会出现两个同名场次
    if rename_map:
        if os.path.isdir(path):
            targets = [os.path.join(path, fn) for fn in os.listdir(path)
                       if fn.lower().endswith((".xlsx", ".xlsm", ".csv"))]
        else:
            targets = [path]
        for old_name, new_name in rename_map.items():
            old_name = str(old_name or "").strip()
            new_name = str(new_name or "").strip()
            if not old_name or not new_name or old_name == new_name:
                continue
            changed = False
            for f in targets:
                try:
                    if old_name not in list_exams_many([f]):
                        continue
                    rename_exam_in_file(f, old_name, new_name, f)
                    changed = True
                except Exception as e:  # noqa: BLE001
                    return JSONResponse(
                        {"ok": False, "errors": [
                            "[改名 %s→%s] %s" % (old_name, new_name, str(e) or "失败")]},
                        status_code=400,
                    )
            if not changed:
                return JSONResponse(
                    {"ok": False, "errors": ["这份表里没有「%s」这一场，没法改名" % old_name]},
                    status_code=400,
                )

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    try:
        info = ingest(path, stamp)
    except SystemExit as e:          # db.import_csv 用 SystemExit 报业务错误
        return JSONResponse({"ok": False, "errors": [str(e)]}, status_code=400)
    except Exception as e:           # noqa: BLE001
        return JSONResponse({"ok": False, "errors": ["入库失败：%s" % e]}, status_code=500)

    return {"ok": True, **info}


@app.post("/api/run-db")
async def api_run_db(request: Request):
    """从成绩库里选场次生成（M7：生成挪到「已有数据」页）。

    body: {"exams": ["第一次月考", "期中"]}，顺序就是报告里的场次顺序。
    做法：把选中的场次导出成表 → 塞进一个临时目录 → 照常跑 core_run。
    逻辑层零改动，也不依赖「刚上传的那份文件」。
    """
    body = await request.json()
    raw = body.get("exams")
    names = []
    for e in (raw if isinstance(raw, (list, tuple)) else []):
        name = str(e or "").strip()
        if name and name not in names:
            names.append(name)
    if not names:
        return JSONResponse({"ok": False, "errors": ["先勾几场要分析的考试"]},
                            status_code=400)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    tmp_dir = os.path.join(UPLOAD_DIR, "db-" + stamp)
    os.makedirs(tmp_dir, exist_ok=True)

    failed = []
    for name in names:
        try:
            exported, _warn = export_past(name)
            shutil.copy2(exported, os.path.join(tmp_dir, os.path.basename(exported)))
        except Exception as e:  # noqa: BLE001 - 单场失败就把整次停掉，不半跑
            failed.append("[%s] %s" % (name, str(e) or "导出失败"))
    if failed:
        return JSONResponse({"ok": False, "errors": failed}, status_code=400)

    payload, code = _run_core(tmp_dir, names)
    return JSONResponse(payload, status_code=code)


@app.post("/api/run")
async def api_run(request: Request):
    """用已经体检过的数据源跑一次完整流程。

    body: {"saved_as": "目录"}（多文件，M3）或 {"saved_as": "目录/文件名"}（单文件，M2 兼容）
    """
    body = await request.json()
    # saved_as 形如 "20261205-135958" 或 "20261205-135958/03第二次月考.xlsx"
    path, err = _resolve_upload(body.get("saved_as"))
    if err:
        return JSONResponse({"ok": False, "errors": [err]}, status_code=400)

    if not os.path.exists(CORE_RUN):
        return JSONResponse(
            {"ok": False, "errors": ["没找到逻辑层 core_run.py（应该在 %s）" % PROJECT_ROOT]},
            status_code=500,
        )

    # 覆盖确认：库里同名但内容不同的场次，老师必须在体检那一步明确选一个 ——
    # 选「覆盖库里那场」就传 confirm_overwrite=[名字]，选「换个名字」就传 rename。
    # 两个都没有说明他没做选择，这里直接拦住，免得闷头把库里的数据盖掉。
    _confirm = body.get("confirm_overwrite")
    if isinstance(_confirm, str):
        _confirm = [_confirm]
    confirm_set = {str(x).strip() for x in (_confirm or []) if str(x).strip()}
    _rm = body.get("rename") if isinstance(body.get("rename"), dict) else {}
    undecided = []
    for _name in list_exams_many([path]):
        try:
            _same = check_same_name([path], _name)
        except Exception:  # noqa: BLE001 - 查不到就当没有历史，不拦人
            continue
        if _same.get("status") == "diff" and _name not in confirm_set and _name not in _rm:
            undecided.append(_name)
    if undecided:
        return JSONResponse(
            {"ok": False, "errors": [
                "「%s」库里已有同名场次但内容不同，请先在上面选「覆盖库里那场」或「换个名字」再生成"
                % "、".join(undecided)]},
            status_code=400,
        )

    # 改名：体检时提示「库里已有同名但内容不同」，老师选了个新名字。
    # 直接把上传文件里这一场的「考试」列改掉（原地改，目录里不会留下两份同名数据）。
    rename_map = body.get("rename")
    if isinstance(rename_map, dict) and rename_map:
        if os.path.isdir(path):
            targets = [os.path.join(path, fn) for fn in os.listdir(path)
                       if fn.lower().endswith((".xlsx", ".xlsm", ".csv"))]
        else:
            targets = [path]
        for old_name, new_name in rename_map.items():
            old_name = str(old_name or "").strip()
            new_name = str(new_name or "").strip()
            if not old_name or not new_name or old_name == new_name:
                continue
            changed = False
            for f in targets:
                try:
                    if old_name not in list_exams_many([f]):
                        continue
                    rename_exam_in_file(f, old_name, new_name, f)
                    changed = True
                except Exception as e:  # noqa: BLE001 - 改不了就直接告诉老师
                    return JSONResponse(
                        {"ok": False, "errors": ["[改名 %s→%s] %s" % (old_name, new_name, str(e) or "失败")]},
                        status_code=400,
                    )
            if not changed:
                return JSONResponse(
                    {"ok": False, "errors": ["这份表里没有「%s」这一场，没法改名" % old_name]},
                    status_code=400,
                )

    # 往期成绩：导出后复制进这次的数据目录，再照常 scan_dir（多几个文件不影响逻辑层）。
    # 传了往期就必须用目录当数据源，否则单文件模式下 core_run 读不到复制进去的往期表。
    past_names = _parse_past(body.get("past"))
    run_src = path
    if past_names:
        have = list_exams_many([path])
        dst_dir = path if os.path.isdir(path) else os.path.dirname(path)
        past_errors = []
        # 先清掉这个目录里上一次留下的「往期-*.xlsx」：老师可能第一次勾了期中、
        # 不重新体检就把勾选改成期末模拟再生成一次 —— 不清的话期中会留在目录里
        # 被一起读进去（不勾场次时报告里就会莫名多出一场）。
        try:
            for fn in os.listdir(dst_dir):
                if fn.startswith("往期-") and fn.lower().endswith((".xlsx", ".xlsm")):
                    try:
                        os.remove(os.path.join(dst_dir, fn))
                    except OSError:
                        pass
        except OSError:
            pass
        for name in past_names:
            if name in have:
                continue          # 本次表里已有这场，别导两份（重名会被逻辑层改名为「期中（文件名）」）
            try:
                exported, _warn = export_past(name)
                # 导出文件名已经带「往期-」前缀，原样拷进时间戳目录
                shutil.copy2(exported, os.path.join(dst_dir, os.path.basename(exported)))
            except Exception as e:  # noqa: BLE001 - 契约：往期导出失败不半跑
                past_errors.append("[往期 %s] %s" % (name, str(e) or "导出失败"))
        if past_errors:
            return JSONResponse({"ok": False, "errors": past_errors}, status_code=400)
        run_src = dst_dir

    # 可选：只分析老师勾选的场次。缺省 / 空数组 / null 都等于「全部分析」（M1 行为）。
    # 前端把「勾上的往期」也并进 exams 一起传（这样往期能跟着 ↑↓ 排序），
    # 所以以 exams 的顺序为准；past 里没出现在 exams 的补在末尾，
    # 兼容「只传 past 不传 exams」的直接调用。
    want_exams = []
    raw_exams = body.get("exams")
    if not isinstance(raw_exams, (list, tuple)):
        raw_exams = []
    for e in list(raw_exams) + list(past_names):
        name = str(e or "").strip()
        if name and name not in want_exams:
            want_exams.append(name)

    payload, code = _run_core(run_src, want_exams)
    return JSONResponse(payload, status_code=code)


@app.get("/download/{run_id}/{filename}")
def download(run_id: str, filename: str):
    run_dir = os.path.abspath(os.path.join(OUTPUT_DIR, os.path.basename(run_id)))
    target = os.path.abspath(os.path.join(run_dir, os.path.basename(filename)))
    if not target.startswith(run_dir + os.sep) or not os.path.isfile(target):
        return JSONResponse({"ok": False, "errors": ["文件不存在"]}, status_code=404)
    return FileResponse(target, filename=os.path.basename(filename))


@app.post("/api/questions/preview")
async def api_questions_preview(file: UploadFile = File(...)):
    """只解析、不入库：把题纲读成几道题，让老师逐题选难度。"""
    if not file.filename:
        return JSONResponse({"ok": False, "error": "没收到文件"}, status_code=400)
    name = os.path.basename(file.filename)
    if not name.lower().endswith((".json", ".xlsx", ".xlsm")):
        return JSONResponse({"ok": False, "error": "题纲支持 .json 或 .xlsx（题库模板）。"},
                            status_code=400)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst_dir = os.path.join(UPLOAD_DIR, "q-" + stamp)
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, name)
    try:
        with open(dst, "wb") as f:
            f.write(await file.read())
        paper = bank.load_paper_any(dst)
    except SystemExit as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": "读这份题纲时出错：%s" % e}, status_code=500)
    rows = [{
        "i": i,
        "no": str(q.get("no") or i + 1),
        "qtype": q["qtype"],
        "score": q["score"],
        "level": q["level"],
        "summary": bank.summary(q, 52),
        "options": len(q["options"]),
        "subs": len(q["subs"]),
    } for i, q in enumerate(paper["questions"])]
    return JSONResponse({
        "ok": True,
        "saved_as": os.path.join(os.path.basename(dst_dir), name).replace("\\", "/"),
        "paper": {
            "title": paper["title"],
            "subtitle": paper["subtitle"],
            "subject": paper["subject"],
            "grade": paper["grade"],
            "count": len(rows),
            "pitfalls": len(paper["pitfalls"]),
        },
        "questions": rows,
    })


@app.post("/api/questions/ocr")
async def api_questions_ocr(files: List[UploadFile] = File(...)):
    """拍照 / 截图 → 视觉模型 → 拆成题目。

    返回结构和 /api/questions/preview 完全一致（saved_as + paper + questions），
    所以前面的「核对难度 → 入库」流程一行都不用改。
    """
    cf = _load_ai_conf()
    key = (cf.get("key") or "").strip()
    if not key:
        return JSONResponse(
            {"ok": False, "error": "还没配 AI key —— 去「设置」页填一个 DeepSeek 的 key 再回来"},
            status_code=400)
    items = [f for f in files if f and f.filename]
    if not items:
        return JSONResponse({"ok": False, "error": "没收到图片"}, status_code=400)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst_dir = os.path.join(UPLOAD_DIR, "ocr-" + stamp)
    os.makedirs(dst_dir, exist_ok=True)
    all_q, notes, used = [], [], []
    for f in items:
        name = os.path.basename(f.filename or "未命名")
        if not name.lower().endswith(ocr.IMG_EXT):
            notes.append("%s：不是图片（支持 png / jpg / webp / gif）" % name)
            continue
        dst = os.path.join(dst_dir, name)
        try:
            with open(dst, "wb") as fh:
                fh.write(await f.read())
            qs = ocr.read_image(dst, key, model=(cf.get("model") or ocr.MODEL))
        except ocr.OcrError as e:
            notes.append("%s：%s" % (name, e))
            continue
        except Exception as e:  # noqa: BLE001
            notes.append("%s：读图时出错（%s）" % (name, e))
            continue
        if not qs:
            notes.append("%s：这张图里没读出题目（可能太糊，或者不是试卷）" % name)
            continue
        for q in qs:
            q["来源图"] = name
        all_q += qs
        used.append(name)
    if not all_q:
        msg = "这几张图里没读出题目。"
        if notes:
            msg += " " + "；".join(notes[:4])
        return JSONResponse({"ok": False, "error": msg}, status_code=400)
    # 把识别结果落成一份标准题纲，后面的入库直接复用它，不用给 OCR 单开一条路
    spec = {"标题": "识图导入", "副标题": "%d 张图 · %d 道题" % (len(used), len(all_q)),
            "题目": all_q}
    spec_name = "识别结果.json"
    with open(os.path.join(dst_dir, spec_name), "w", encoding="utf-8") as fh:
        json.dump(spec, fh, ensure_ascii=False, indent=1)
    try:
        paper = bank.load_paper_any(os.path.join(dst_dir, spec_name))
    except SystemExit as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": "整理识别结果时出错：%s" % e},
                            status_code=500)
    rows = [{
        "i": i,
        "no": str(q.get("no") or i + 1),
        "qtype": q["qtype"],
        "score": q["score"],
        "level": q["level"],
        "summary": bank.summary(q, 52),
        "options": len(q["options"]),
        "subs": len(q["subs"]),
    } for i, q in enumerate(paper["questions"])]
    return JSONResponse({
        "ok": True,
        "saved_as": os.path.join(os.path.basename(dst_dir), spec_name).replace("\\", "/"),
        "paper": {
            "title": paper["title"],
            "subtitle": paper["subtitle"],
            "subject": paper["subject"],
            "grade": paper["grade"],
            "count": len(rows),
            "pitfalls": len(paper["pitfalls"]),
        },
        "questions": rows,
        "images": used,
        "notes": notes,
    })


@app.post("/api/questions/save")
async def api_questions_save(request: Request):
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError
    except Exception:
        return JSONResponse({"ok": False, "error": "请求体不是 JSON"}, status_code=400)
    path, err = _resolve_upload(str(body.get("saved_as") or ""))
    if err:
        return JSONResponse({"ok": False, "error": err}, status_code=400)
    try:
        r = bank.import_paper(
            path, _bank_path(),
            levels=body.get("levels") or [],
            override={
                "subject": body.get("subject") or "",
                "grade": body.get("grade") or "",
                "term": body.get("term") or "",
                "chapter": body.get("chapter") or "",
            },
        )
    except SystemExit as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": "入库时出错：%s" % e}, status_code=500)
    return JSONResponse({"ok": True, **r})


@app.post("/api/questions/new")
async def api_questions_new(request: Request):
    """网页上手动录一道题。"""
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError
    except Exception:
        return JSONResponse({"ok": False, "error": "请求体不是 JSON"}, status_code=400)
    try:
        r = bank.add_one(_bank_path(), body)
    except SystemExit as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": "存这道题时出错：%s" % e}, status_code=500)
    return JSONResponse({"ok": True, **r})


@app.post("/api/questions/update")
async def api_questions_update(request: Request):
    """改一道题的一个字段（章节、难度、题型…），题库列表里点一下就能改。"""
    body = await request.json()
    body = body if isinstance(body, dict) else {}
    qid = str(body.get("id") or "").strip()
    field = str(body.get("field") or "").strip()
    if not qid or not field:
        return JSONResponse({"ok": False, "error": "缺少 id 或字段名"}, status_code=400)
    try:
        q = bank.set_field(_bank_path(), qid, field, body.get("value", ""))
    except SystemExit as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": "保存失败：%s" % e}, status_code=500)
    return {"ok": True, "id": qid, "field": field, "value": q.get(field)}

@app.post("/api/questions/delete")
async def api_questions_delete(request: Request):
    try:
        body = await request.json()
        qid = str(body.get("id") or "").strip()
    except Exception:
        return JSONResponse({"ok": False, "error": "请求体不是 JSON"}, status_code=400)
    if not qid:
        return JSONResponse({"ok": False, "error": "没给题目编号"}, status_code=400)
    if not bank.delete_question(_bank_path(), qid):
        return JSONResponse({"ok": False, "error": "题库里没有这一道（可能已经删了）"}, status_code=404)
    return JSONResponse({"ok": True})


@app.post("/api/knowledge/import")
async def api_knowledge_import(request: Request, file: UploadFile = File(...),
                               subject: str = Form(""), grade: str = Form(""),
                               term: str = Form("")):
    name = os.path.basename(file.filename or "knowledge.xlsx")
    ext = os.path.splitext(name)[1].lower()
    if ext not in (".xlsx", ".xlsm", ".json"):
        return JSONResponse({"ok": False, "error": "只认 .xlsx / .xlsm / .json 三种文件。"},
                            status_code=400)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    dst_dir = os.path.join(UPLOAD_DIR, "k-" + stamp)
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, name)
    with open(dst, "wb") as f:
        shutil.copyfileobj(file.file, f)
    try:
        rows = knowledge.load_any(dst)
        tree, used = knowledge.rows_to_tree(
            rows,
            {"subject": (subject or "").strip(),
             "grade": (grade or "").strip(),
             "term": (term or "").strip()},
        )
    except SystemExit as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    except Exception as e:
        return JSONResponse({"ok": False, "error": "读不动这个文件：%s" % e}, status_code=500)
    old = knowledge.load()
    merged = knowledge.merge_tree(old, tree)
    knowledge.save(merged)
    return JSONResponse({"ok": True, "used": used, "total": knowledge.count(merged)})


@app.post("/api/knowledge/add")
async def api_knowledge_add(request: Request):
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError
    except Exception:
        return JSONResponse({"ok": False, "error": "请求体不是 JSON"}, status_code=400)
    parts = body.get("path") or []
    if isinstance(parts, str):
        parts = [parts]
    parts = [str(p).strip() for p in parts if str(p).strip()]
    if not parts:
        return JSONResponse({"ok": False, "error": "章节名不能空着。"}, status_code=400)
    d = knowledge.load()
    try:
        knowledge.add_path(d, body.get("subject"), body.get("grade"), body.get("term"), parts)
    except SystemExit as e:
        return JSONResponse({"ok": False, "error": str(e)}, status_code=400)
    knowledge.save(d)
    return JSONResponse({"ok": True, "total": knowledge.count(d)})


@app.post("/api/knowledge/delete")
async def api_knowledge_delete(request: Request):
    try:
        body = await request.json()
        if not isinstance(body, dict):
            raise ValueError
    except Exception:
        return JSONResponse({"ok": False, "error": "请求体不是 JSON"}, status_code=400)
    trail = body.get("trail") or []
    if isinstance(trail, str):
        trail = [x for x in trail.split(" / ") if x]
    d = knowledge.load()
    ok = knowledge.remove_path(d, str(body.get("subject") or ""),
                               str(body.get("zone") or ""), list(trail))
    if not ok:
        return JSONResponse({"ok": False, "error": "没找到这个节点，可能已经删过了。"},
                            status_code=404)
    knowledge.prune(d)
    knowledge.save(d)
    return JSONResponse({"ok": True, "total": knowledge.count(d)})


def _open_browser():
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:8000")


if __name__ == "__main__":
    import uvicorn

    print("=" * 46, flush=True)
    print(" 班级小助手 · 网页版已启动", flush=True)
    print(" 请在浏览器打开： http://127.0.0.1:8000", flush=True)
    print(" 关掉这个窗口 = 关掉服务", flush=True)
    print("=" * 46, flush=True)
    threading.Thread(target=_open_browser, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
