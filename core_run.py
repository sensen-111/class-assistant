"""一键出全套（秒出）：成绩表 -> Word老师版/学生版 + 长图家长群版
用法：python3 run.py [成绩.csv]
"""
import os
import subprocess
import state
import sys
import time

def app_dir():
    """打包成 exe 后 __file__ 在临时目录，必须用 exe 所在目录。

    例外：网页版把本 exe 当 python 用（exe --inner core_run.py），exe 在根目录、
    脚本在 app/ 子目录，这时 __file__ 才是对的——用 CLASSDASH_INNER_PY 区分。
    """
    if os.environ.get("CLASSDASH_INNER_PY"):
        return os.path.dirname(os.path.abspath(__file__))
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


_HERE = app_dir()
os.chdir(_HERE)          # 一律以程序所在目录为工作目录，避免路径错位


def newest_in(folder, exts=(".xlsx", ".xlsm", ".csv")):
    if not os.path.isdir(folder):
        return None
    cands = [os.path.join(folder, f) for f in os.listdir(folder)
             if f.lower().endswith(exts) and not f.startswith("~$")]
    return max(cands, key=os.path.getmtime) if cands else None


# 优先用「原始数据」整个目录（支持多个 Excel 自动合并）；
# 也可以用 --last=N 只分析最近 N 场考试
SRC = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else None
if SRC is None:
    SRC = "原始数据" if (os.path.isdir("原始数据") and os.listdir("原始数据")) else "data/fake_scores.csv"
EXTRA = [a for a in sys.argv[1:] if a.startswith("--")]

if any(a == "--list" for a in sys.argv[1:]):
    import db as _db
    print("数据库里已有的考试：")
    for e in _db.exam_trend():
        print(f"   - {e['考试']}（{e['人数']} 人，总分平均 {e['总分平均']}）")
    print("\n用法：python core_run.py --exams=期中,第二次月考   ← 只对比这两场")
    print("      （老师和双击用的入口是 run.py，参数完全一样）")
    sys.exit(0)

COMPARE = any(a == "--compare" for a in sys.argv[1:])
ONLY = None
for a in sys.argv[1:]:
    if a.startswith("--only="):
        ONLY = {x.strip() for x in a.split("=", 1)[1].split(",") if x.strip()}


def want(*keys):
    """没给 --only 就全出；给了就只出勾选的"""
    return ONLY is None or bool(ONLY & set(keys))
if not os.path.exists(SRC):
    sys.exit(f"找不到数据文件：{os.path.abspath(SRC)}\n用法：python core_run.py <成绩单.xlsx 或 文件夹>")
# 把「读的是哪个数据」打出来，避免双击时误以为在测单场
try:
    if os.path.isdir(SRC):
        _n = len([f for f in os.listdir(SRC) if f.lower().endswith((".xlsx", ".xlsm", ".csv"))])
        print(f"读取数据源：{SRC}（{_n} 个文件）")
    else:
        print(f"读取数据源：{SRC}")
except Exception:
    pass

if os.environ.get("CLASSDASH_INNER_PY"):
    # 网页版 exe 把自己当 python 用：exe --inner db.py import xxx.xlsx
    _PY = [sys.executable, "--inner"]
else:
    _PY = [sys.executable]
STEPS = [
    ("入库 SQLite", _PY + ["db.py", "import", SRC]),
    ("计算 analysis.json", _PY + ["compute.py", SRC, "输出/analysis.json"] + EXTRA),
    ("Word 老师版", _PY + ["render_word.py"]),
    ("Word 学生版", _PY + ["render_word.py", "输出/analysis.json", "输出/班级学习通报-学生版.docx"]),
    ("长图 家长群版", _PY + ["render_poster.py", "输出/analysis.json", "输出/班级简报-家长群.png"]),
]

n = state.runs() + 1
print(f"这是第 {n} 次运行")
t0 = time.time()
done = 0
for i, (name, cmd) in enumerate(STEPS, 1):
    tag = None
    if "老师版" in name:
        tag = ("report",)
    elif "学生版" in name:
        tag = ("student",)
    elif "家长群版" in name:
        tag = ("parents", "poster_parents", "poster")
    if tag and not want(*tag):
        print(f"⏭  跳过 {name}")
        continue
    env = dict(os.environ)
    env.setdefault("PYTHONIOENCODING", "utf-8")   # 子进程统一输出 UTF-8，否则 GBK 中文解码会炸
    if "入库" in name:
        env["DSH_NOWARN"] = "1"     # 同一警告只在计算那步打一次
    if "学生版" in name:
        env["AUDIENCE"] = "class"
    if COMPARE:
        env["CLASSREPORT_MODE"] = "compare"
    if "家长群" in name:
        env["POSTER_SCOPE"] = "parents"
    t = time.time()
    r = subprocess.run(cmd, env=env, capture_output=True, text=True, encoding="utf-8")
    ok = "✅" if r.returncode == 0 else "❌"
    done += 1
    print(f"{ok} {done} {name}  {time.time()-t:.2f}s")
    # 子进程里打的警告（如同名考试、缺表头提示）要透出来，别被吞掉
    for line in (r.stdout or "").splitlines():
        if line.startswith("⚠️") or line.strip().startswith("建议") or line.strip().startswith("更省事"):
            print("   " + line.strip())
    if r.returncode != 0:
        print((r.stdout or "")[-800:], (r.stderr or "")[-800:])
        sys.exit(1)
state.bump()          # 全流程成功才计数
print(f"\n总耗时 {time.time()-t0:.2f}s -> 输出/")
