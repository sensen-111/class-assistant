# -*- coding: utf-8 -*-
"""班级小助手 · 网页版（M1：上传 → 体检 → 生成三份产物）

流程：
1. 打开首页，看到“支持什么文件”的小字提示
2. 上传成绩表，先做格式/内容体检，把问题直接说给老师看
3. 体检通过 → 点「开始生成」→ 子进程调 core_run.py → 拿到三份产物
4. 页面给下载链接（文件存 data/outputs/<运行号>/）

用法：python app.py    然后浏览器会自动打开 127.0.0.1:8000
"""

import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from urllib.parse import quote

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from store import list_exams
from validate import check_file

BASE = os.path.dirname(os.path.abspath(__file__))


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
CORE_RUN = os.path.join(PROJECT_ROOT, "core_run.py")

DATA_DIR = os.path.join(BASE, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
OUTPUT_DIR = os.path.join(DATA_DIR, "outputs")
for d in (UPLOAD_DIR, OUTPUT_DIR):
    os.makedirs(d, exist_ok=True)

ALLOWED_EXT = (".xlsx", ".xlsm", ".csv")
MAX_MB = 30
RUN_TIMEOUT = 180

app = FastAPI(title="班级小助手")
app.mount("/static", StaticFiles(directory=os.path.join(BASE, "static")), name="static")
templates = Jinja2Templates(directory=os.path.join(BASE, "templates"))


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


@app.get("/")
def index(request: Request):
    return templates.TemplateResponse(
        request, "index.html", {"uploads": _recent_uploads()}
    )


@app.post("/api/check")
async def api_check(file: UploadFile = File(...)):
    name = file.filename or "未命名"
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_EXT:
        return JSONResponse(
            {"ok": False, "errors": ["只支持 xlsx / csv，收到的是 %s" % (ext or "无扩展名")]},
            status_code=400,
        )

    raw = await file.read()
    if len(raw) > MAX_MB * 1024 * 1024:
        return JSONResponse(
            {"ok": False, "errors": ["文件超过 %d MB，成绩单不应该这么大" % MAX_MB]},
            status_code=400,
        )

    # 每次上传单独一个时间戳目录，文件名保持原样。
    # 原因：core_run.py 在没有「考试」列时会拿文件名当场次名，
    # 如果带上 "20261205-135958_" 前缀，报告里就会印出这串数字。
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    sub = os.path.join(UPLOAD_DIR, stamp)
    os.makedirs(sub, exist_ok=True)
    base = os.path.basename(name)
    saved = os.path.join(sub, base)
    with open(saved, "wb") as f:
        f.write(raw)

    try:
        result = check_file(saved)
    except Exception as e:  # noqa: BLE001
        result = {"ok": False, "file": name, "errors": ["读取时出错：%s" % e],
                  "warnings": [], "info": {}}

    result["saved_as"] = "%s/%s" % (stamp, base)
    result["size_kb"] = round(len(raw) / 1024, 1)
    # 这张表里有哪些考试（给前端勾选用）。读不出来就是 []，不挡路。
    result["exams"] = list_exams(saved)
    return JSONResponse(result)


@app.post("/api/run")
async def api_run(request: Request):
    """用已经体检过的文件跑一次完整流程。body: {"saved_as": "目录/文件名"}"""
    body = await request.json()
    saved_as = str(body.get("saved_as") or "")
    # saved_as 形如 "20261205-135958/03第二次月考.xlsx"，逐段 basename 防路径穿越
    parts = [os.path.basename(p) for p in saved_as.replace("\\", "/").split("/") if p]
    if len(parts) != 2:
        return JSONResponse({"ok": False, "errors": ["找不到刚上传的文件，请重新上传"]},
                            status_code=400)
    path = os.path.join(UPLOAD_DIR, parts[0], parts[1])
    if not os.path.isfile(path):
        return JSONResponse({"ok": False, "errors": ["找不到刚上传的文件，请重新上传"]},
                            status_code=400)

    if not os.path.exists(CORE_RUN):
        return JSONResponse(
            {"ok": False, "errors": ["没找到逻辑层 core_run.py（应该在 %s）" % PROJECT_ROOT]},
            status_code=500,
        )

    # 可选：只分析老师勾选的场次。缺省 / 空数组 / null 都等于「全部分析」（M1 行为）。
    want_exams = []
    raw_exams = body.get("exams")
    if isinstance(raw_exams, (list, tuple)):
        for e in raw_exams:
            name = str(e or "").strip()
            if name and name not in want_exams:
                want_exams.append(name)

    extra_args = []
    if want_exams:
        available = list_exams(path)
        missing = [n for n in want_exams if n not in available]
        if missing:
            return JSONResponse(
                {"ok": False, "errors": ["这些场次不在文件里：%s" % "、".join(missing)]},
                status_code=400,
            )
        # 中文原样拼一个参数，不做 urlencode、不加引号
        extra_args.append("--exams=%s" % ",".join(want_exams))

    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    t0 = time.time()
    try:
        proc = subprocess.run(
            [sys.executable, CORE_RUN, path] + extra_args,
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=RUN_TIMEOUT,
            env=env,
        )
    except subprocess.TimeoutExpired:
        return JSONResponse(
            {"ok": False, "errors": ["生成超时（超过 %d 秒），数据可能太大了" % RUN_TIMEOUT]},
            status_code=504,
        )

    elapsed = round(time.time() - t0, 2)
    log = ((proc.stdout or "") + (proc.stderr or "")).strip()

    if proc.returncode != 0:
        return JSONResponse(
            {"ok": False, "elapsed": elapsed, "log": log[-1500:],
             "errors": ["生成失败，下面是程序输出，可以直接截图给小助手"]},
            status_code=500,
        )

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

    return JSONResponse({"ok": True, "run_id": run_id, "elapsed": elapsed,
                         "files": files, "log": log[-1500:]})


@app.get("/download/{run_id}/{filename}")
def download(run_id: str, filename: str):
    run_dir = os.path.abspath(os.path.join(OUTPUT_DIR, os.path.basename(run_id)))
    target = os.path.abspath(os.path.join(run_dir, os.path.basename(filename)))
    if not target.startswith(run_dir + os.sep) or not os.path.isfile(target):
        return JSONResponse({"ok": False, "errors": ["文件不存在"]}, status_code=404)
    return FileResponse(target, filename=os.path.basename(filename))


def _open_browser():
    time.sleep(1.5)
    webbrowser.open("http://127.0.0.1:8000")


if __name__ == "__main__":
    import uvicorn

    print("=" * 46)
    print(" 班级小助手 · 网页版已启动")
    print(" 请在浏览器打开： http://127.0.0.1:8000")
    print(" 关掉这个窗口 = 关掉服务")
    print("=" * 46)
    threading.Thread(target=_open_browser, daemon=True).start()
    uvicorn.run(app, host="127.0.0.1", port=8000, log_level="warning")
