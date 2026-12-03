"""一键出全套（秒出）：成绩表 -> Word老师版/学生版 + 长图家长群版

命令行用法（给演示和发展用）：
  python run.py                                    # 全部产物
  python run.py --only=report,student              # 只出选中的产物
  python run.py --last=2                           # 只分析最近 2 场考试
  python run.py --exams=第一次月考,期中            # 只分析指定考试
  python run.py --quiet                            # 不弹任何窗（自动化测试用）

产物代号：report=老师版报告 student=学生版通报 parents=家长群长图
（班会版长图已于 2026-12-03 下线，`--only=poster` 仍可写，按家长群版处理）

打包成 exe 后：双击先弹勾选框，选完点「生成」，出完成提示并自动打开「输出」文件夹。
"""
import os
import subprocess
import sys
import time

VERSION = "0.9"
FROZEN = getattr(sys, "frozen", False)

# 产物代号：命令行 --only 与 GUI 勾选框共用这一套
ONLY_KEYS = ("report", "student", "parents")
ONLY_LABELS = {
    "report": "分析报告（老师版）",
    "student": "学生版通报",
    "parents": "家长群简报",
}
ONLY_FILES = {
    "report": "班级分析报告.docx（老师版报告）",
    "student": "班级学习通报-学生版.docx（学生版通报）",
    "parents": "班级简报-家长群.png（家长群简报 1080x1920）",
}


def app_dir():
    """打包成 exe 后 __file__ 在临时目录，必须用 exe 所在目录"""
    if FROZEN:
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


_HERE = app_dir()
os.chdir(_HERE)          # 一律以程序所在目录为工作目录，避免路径错位

# 打包后 db.py 的 __file__ 在 _internal\app 里，会把 class.db 写进程序内部目录；
# 用 db.py 已经支持的 CLASSDASH_DB 环境变量把数据库钉在 exe 旁边。
os.environ.setdefault("CLASSDASH_DB", os.path.join(_HERE, "data", "class.db"))
os.makedirs(os.path.join(_HERE, "data"), exist_ok=True)

# 同理，matplotlib 默认在进程 CWD（=exe 旁边）建 tmpXXXXXXXX 缓存目录，
# 跑几次就在老师桌面上堆几个垃圾文件夹。钉到 data 下，并让它在启动时就建好。
_MPL_DIR = os.path.join(_HERE, "data", "mplcache")
os.environ.setdefault("MPLCONFIGDIR", _MPL_DIR)
try:
    os.makedirs(_MPL_DIR, exist_ok=True)
except Exception:
    pass

# 打包后脚本被塞进 exe 内部（_MEIPASS/app）；未打包时就在本目录。
SCRIPT_DIR = os.path.join(getattr(sys, "_MEIPASS", _HERE), "app") if FROZEN else _HERE
sys.path.insert(0, SCRIPT_DIR)

# --noconsole 打包时没有控制台：sys.stdout 不是 None 而是被丢弃的流，
# 无条件用 Tee 同时写一份到 输出\run.log，否则老师出问题时两眼一抹黑。
LOG_PATH = os.path.join(_HERE, "输出", "run.log")
if FROZEN:
    import io

    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    _log = io.open(LOG_PATH, "w", encoding="utf-8", errors="replace")

    class _Tee:
        def __init__(self, *streams):
            self.streams = [s for s in streams if s is not None]

        def write(self, s):
            for st in self.streams:
                try:
                    st.write(s)
                    st.flush()
                except Exception:
                    pass
            try:
                _log.write(s)
                _log.flush()
            except Exception:
                pass
            return len(s)

        def flush(self):
            for st in self.streams:
                try:
                    st.flush()
                except Exception:
                    pass
            try:
                _log.flush()
            except Exception:
                pass

        def isatty(self):
            return False

    sys.stdout = _Tee(sys.stdout)
    sys.stderr = _Tee(sys.stderr)

import state  # noqa: E402  (必须在 sys.path 就绪后)


def newest_in(folder, exts=(".xlsx", ".xlsm", ".csv")):
    if not os.path.isdir(folder):
        return None
    cands = [os.path.join(folder, f) for f in os.listdir(folder)
             if f.lower().endswith(exts) and not f.startswith("~$")]
    return max(cands, key=os.path.getmtime) if cands else None


def _boot_data():
    """首次运行时，把示例数据和语言模板从 exe 内部复制到 exe 旁边，方便老师照着改。
    语言模板必须落在 exe 同级——personas.py 就是在那里找它的。"""
    if not FROZEN:
        return

    def _copy_if_missing(src, dst):
        if not os.path.exists(src) or os.path.exists(dst):
            return
        try:
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(src, "rb") as fi, open(dst, "wb") as fo:
                fo.write(fi.read())
        except Exception:
            pass

    _copy_if_missing(os.path.join(SCRIPT_DIR, "data", "fake_scores.csv"),
                     os.path.join(_HERE, "data", "fake_scores.csv"))
    _copy_if_missing(os.path.join(SCRIPT_DIR, "语言模板.json"),
                     os.path.join(_HERE, "语言模板.json"))
    # 演示数据：整个目录拷一次（老师照着 演示数据\主演示 的格式填自己的）
    src_demo = os.path.join(SCRIPT_DIR, "演示数据")
    dst_demo = os.path.join(_HERE, "演示数据")
    if os.path.isdir(src_demo) and not os.path.isdir(dst_demo):
        try:
            import shutil
            shutil.copytree(src_demo, dst_demo)
        except Exception:
            pass


# 优先用「原始数据」整个目录（支持多个 Excel 自动合并）
# 位置参数可以写在任意位置（--quiet 前面或后面都行），与 core_run.py 行为一致
_cli = [a for a in sys.argv[1:] if not a.startswith("--")]
SRC = _cli[0] if _cli else None
if SRC is None:
    SRC = "原始数据" if (os.path.isdir("原始数据") and os.listdir("原始数据")) else "data/fake_scores.csv"

# 渲染步骤：代号、日志名、脚本、参数、环境变量
TASKS = [
    ("report", "Word 老师版", "render_word.py",
     ["输出/analysis.json", "输出/班级分析报告.docx"], {"AUDIENCE": "teacher"}),
    ("student", "Word 学生版", "render_word.py",
     ["输出/analysis.json", "输出/班级学习通报-学生版.docx"], {"AUDIENCE": "class"}),
    ("parents", "长图 家长群版", "render_poster.py",
     ["输出/analysis.json", "输出/班级简报-家长群.png"], {"POSTER_SCOPE": "parents"}),
]

# --quiet：不弹任何窗、不自动开文件夹（给自动化测试和批处理用）
QUIET = "--quiet" in sys.argv[1:] or os.environ.get("CLASSDASH_QUIET") == "1"

# 一次最多分析几场考试（多了老师也看不过来，报告会糊成一片）
MAX_EXAMS = 4


def _scan_exams(src):
    """扫描数据源里出现的考试名（按自然排序去重）；读不了就返回空列表"""
    try:
        import loader
        old = os.environ.get("DSH_NOWARN")
        os.environ["DSH_NOWARN"] = "1"        # 只是探一下场次，别把重名警告提前打出来
        try:
            if os.path.isdir(src):
                files = loader.scan_dir(src)
                if not files:
                    return []
                rows = loader.load_many(files)
            else:
                rows = loader.load_rows(src)
        finally:
            if old is None:
                os.environ.pop("DSH_NOWARN", None)
            else:
                os.environ["DSH_NOWARN"] = old
    except Exception:
        return []
    names, seen = [], set()
    for r in rows:
        e = (r.get("考试") or "").strip()
        if e and e not in seen:
            seen.add(e)
            names.append(e)
    return names


class ArgError(Exception):
    """给老师看的参数错误（不用堆栈，直接弹窗说明）"""


def _parse_args():
    """解析 --last / --exams / --only / --compare / --order / --max
    返回 (only 列表或 None, compute 的附加参数, 是否对比模式)"""
    only, extra = None, []
    last_v, exams_v = None, None
    compare = False
    for a in sys.argv[1:]:
        if a == "--compare":
            compare = True
            continue
        if a.startswith("--last="):
            v = a.split("=", 1)[1].strip()
            if not v.isdigit() or int(v) <= 0:
                raise ArgError(f"--last 要写正整数，比如 --last=2\n现在写的是：{v}")
            last_v = int(v)
        elif a.startswith("--exams="):
            v = [x.strip() for x in a.split("=", 1)[1].split(",") if x.strip()]
            if not v:
                raise ArgError("--exams 后面要写考试名字，比如 --exams=第一次月考,期中")
            exams_v = v
        elif a.startswith("--order="):
            v = [x.strip() for x in a.split("=", 1)[1].split(",") if x.strip()]
            if not v:
                raise ArgError("--order 后面要写考试名字，比如 --order=期中,第一次月考")
            extra.append("--order=" + ",".join(v))
        elif a.startswith("--max="):
            v = a.split("=", 1)[1].strip()
            if not v.isdigit() or int(v) <= 0:
                raise ArgError(f"--max 要写正整数，比如 --max=4\n现在写的是：{v}")
            extra.append(f"--max={int(v)}")
        elif a.startswith("--only="):
            v = [x.strip().lower() for x in a.split("=", 1)[1].split(",") if x.strip()]
            if not v:
                raise ArgError("--only 后面至少写一项\n可选：" + "、".join(ONLY_KEYS))
            # 班会版长图已下线，老参数 --only=poster 按家长群版处理
            v = ["parents" if x == "poster" else x for x in v]
            bad = [x for x in v if x not in ONLY_KEYS]
            if bad:
                raise ArgError(
                    "不认识的产物：" + "、".join(bad) + "\n可选：" + "、".join(ONLY_KEYS))
            only = [k for k in ONLY_KEYS if k in v]   # 按固定顺序去重
        elif a.startswith("--"):
            if a not in ("--quiet",):
                raise ArgError(f"不认识的参数：{a}")
    if last_v and exams_v:
        raise ArgError("--last 和 --exams 不能同时用，选一个即可")
    if last_v:
        extra.append(f"--last={last_v}")
    if exams_v:
        extra.append("--exams=" + ",".join(exams_v))
    return only, extra, compare


def _msgbox(text, title, icon=0x10):
    """tkinter 不可用时的兜底弹窗"""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, str(text)[:1800], title, icon)
    except Exception:
        pass


def _ui(icon_char, title_text, body, buttons=("好",)):
    """自绘小窗：能控制按钮文字和 emoji，MessageBoxW 只能用系统的「确定」"""
    import re
    import tkinter as tk

    root = tk.Tk()
    root.title("班级小助手")          # 标题栏保持朴素，大标题画在正文里，避免重复两遍
    root.resizable(False, False)
    root.configure(bg="#ffffff")
    try:
        root.iconbitmap(default=os.path.join(_HERE, "班级小助手.ico"))
    except Exception:
        pass

    wrap = tk.Frame(root, bg="#ffffff", padx=26, pady=20)
    wrap.pack(fill="both", expand=True)

    head = tk.Frame(wrap, bg="#ffffff")
    head.pack(anchor="w", pady=(0, 12))
    tk.Label(head, text=icon_char, font=("Segoe UI Emoji", 20), bg="#ffffff").pack(side="left")
    plain = re.sub(r"^[^\w\u4e00-\u9fa5]+", "", title_text.split("·")[-1].strip())
    tk.Label(head, text=plain, font=("Microsoft YaHei UI", 15, "bold"),
             bg="#ffffff", fg="#1f2328").pack(side="left", padx=(8, 0))

    tk.Label(wrap, text=body, font=("Microsoft YaHei UI", 10), bg="#ffffff",
             fg="#3b3f45", justify="left", anchor="w", wraplength=430).pack(anchor="w")

    bar = tk.Frame(wrap, bg="#ffffff")
    bar.pack(fill="x", pady=(18, 0))
    holder = {"v": 0}

    def close(v=0):
        holder["v"] = v
        root.destroy()

    for i, txt in enumerate(buttons):
        b = tk.Button(bar, text=txt, width=12, font=("Microsoft YaHei UI", 10),
                      bg="#1a7f64", fg="white", activebackground="#15654f",
                      activeforeground="white", relief="flat", cursor="hand2",
                      command=lambda i=i: close(i))
        b.pack(side="right", padx=(8, 0))
        if i == 0:
            b.focus_set()
            root.bind("<Return>", lambda _e: close(0))

    root.update_idletasks()
    w, h = root.winfo_reqwidth(), root.winfo_reqheight()
    x = max(0, (root.winfo_screenwidth() - w) // 2)
    y = max(0, (root.winfo_screenheight() - h) // 3)
    root.geometry(f"{w}x{h}+{x}+{y}")
    root.minsize(w, h)
    root.attributes("-topmost", True)
    root.mainloop()
    return holder["v"]


def _ask_only():
    """启动勾选框，返回 (选中的代号列表, 数据文件夹或 None, 手动排序后的考试列表或 None)；
    点「取消」返回 (None, None, None)"""
    import tkinter as tk

    root = tk.Tk()
    root.title("班级小助手 · 选择要生成的内容")
    root.resizable(False, False)
    root.configure(bg="#ffffff")
    wrap = tk.Frame(root, bg="#ffffff", padx=28, pady=22)
    wrap.pack(fill="both", expand=True)

    tk.Label(wrap, text="班级小助手", font=("Microsoft YaHei UI", 17, "bold"),
             bg="#ffffff", fg="#1f2328").pack(anchor="w")
    tk.Label(wrap, text=f"选择这次要生成的内容（默认全选）　v{VERSION}",
             font=("Microsoft YaHei UI", 9), bg="#ffffff", fg="#6b7280").pack(anchor="w", pady=(2, 14))

    vars_ = {}
    box = tk.Frame(wrap, bg="#ffffff")
    box.pack(fill="x")
    for k in ONLY_KEYS:
        v = tk.BooleanVar(value=True)
        vars_[k] = v
        cb = tk.Checkbutton(box, text=ONLY_LABELS[k], variable=v, bg="#ffffff",
                            font=("Microsoft YaHei UI", 11), anchor="w",
                            activebackground="#ffffff", selectcolor="#ffffff",
                            cursor="hand2")
        cb.pack(anchor="w", pady=3)

    tk.Label(wrap, text="成绩单放进「原始数据」文件夹，没有就先用 data 里的示例数据。",
             font=("Microsoft YaHei UI", 8), bg="#ffffff", fg="#9aa1a9").pack(anchor="w", pady=(14, 0))

    # ---- 数据文件夹：不选就用「原始数据」，选了就只读那一个文件夹 ----
    src_box = tk.Frame(wrap, bg="#ffffff")
    src_box.pack(fill="x", pady=(10, 0))
    tk.Label(src_box, text="这次读哪个文件夹：", font=("Microsoft YaHei UI", 9),
             bg="#ffffff", fg="#3b3f45").pack(side="left")
    src_v = {"v": None}

    def _src_text():
        if src_v["v"]:
            return os.path.basename(src_v["v"]) or src_v["v"]
        _d = os.path.join(_HERE, "原始数据")
        _fake = os.path.join(_HERE, "data", "fake_scores.csv")
        if SRC and os.path.exists(SRC) and os.path.abspath(SRC) != os.path.abspath(_fake):
            b = os.path.basename(SRC.rstrip("\\/")) or SRC
            return (b + "（默认）") if os.path.abspath(SRC) == os.path.abspath(_d) else (b + "（命令行指定）")
        if os.path.isdir(_d) and os.listdir(_d):
            return "原始数据（默认）"
        return "示例数据 data\\fake_scores.csv"

    src_btn = tk.Label(src_box, text="", font=("Microsoft YaHei UI", 9, "bold"),
                       bg="#ffffff", fg="#1a7f64", cursor="hand2")
    src_btn.pack(side="left")

    def _src_text_refresh():
        src_btn.config(text=_src_text())

    def pick_src():
        from tkinter import filedialog
        d = filedialog.askdirectory(title="选择这次要读的成绩文件夹", initialdir=_HERE)
        if d:
            src_v["v"] = d
            _src_text_refresh()
            try:
                _load_exams()
            except Exception:
                pass

    src_btn.bind("<Button-1>", lambda _e: pick_src())
    tk.Button(src_box, text="选择…", width=7, font=("Microsoft YaHei UI", 9),
              bg="#f1f3f5", fg="#3b3f45", activebackground="#e5e8eb",
              relief="flat", cursor="hand2", command=pick_src).pack(side="left", padx=(8, 0))
    _src_text_refresh()

    # ---- 考试顺序：默认按文件名自然排序（一 中 三 末），不满意可以手动调 ----
    ex_wrap = tk.Frame(wrap, bg="#ffffff")
    ex_wrap.pack(fill="x", pady=(10, 0))
    ex_state = {"all": [], "order": [], "open": False}

    ex_sum = tk.Label(ex_wrap, text="", font=("Microsoft YaHei UI", 9), bg="#ffffff",
                      fg="#3b3f45", justify="left", anchor="w", wraplength=430)
    ex_sum.pack(anchor="w")
    ex_link = tk.Label(ex_wrap, text="", font=("Microsoft YaHei UI", 8, "underline"),
                       bg="#ffffff", fg="#1a7f64", cursor="hand2", anchor="w")
    ex_link.pack(anchor="w")
    ex_note = tk.Label(ex_wrap, text="", font=("Microsoft YaHei UI", 8), bg="#ffffff",
                       fg="#c2410c", justify="left", anchor="w", wraplength=430)
    ex_note.pack(anchor="w")
    # 考试可能很多，列表放进带滚动条的画布，固定最大高度，展开后不会顶出屏幕
    ex_canvas = tk.Canvas(ex_wrap, bg="#ffffff", highlightthickness=0, height=0)
    ex_scroll = tk.Scrollbar(ex_wrap, orient="vertical", command=ex_canvas.yview)
    ex_canvas.configure(yscrollcommand=ex_scroll.set)
    ex_list = tk.Frame(ex_canvas, bg="#ffffff")
    ex_win = ex_canvas.create_window((0, 0), window=ex_list, anchor="nw")

    def _list_conf(_e=None):
        ex_canvas.configure(scrollregion=ex_canvas.bbox("all"))
        need = ex_list.winfo_reqheight()
        cap = 168
        want = min(need, cap) if need else 0
        ex_canvas.config(height=want)
        if need > cap:
            ex_scroll.pack(side="right", fill="y")
            ex_canvas.pack(side="left", fill="x", expand=True)
        else:
            ex_scroll.pack_forget()
            ex_canvas.pack(fill="x")

    ex_list.bind("<Configure>", _list_conf)
    ex_canvas.bind("<Configure>", lambda e: ex_canvas.itemconfig(ex_win, width=e.width))

    def _default_src():
        if src_v["v"]:
            return src_v["v"]
        # 命令行/拖拽给过文件夹，就以它为准，别退到示例数据
        if SRC and os.path.exists(SRC):
            return SRC
        d = os.path.join(_HERE, "原始数据")
        if os.path.isdir(d) and os.listdir(d):
            return d
        return os.path.join(_HERE, "data", "fake_scores.csv")

    def _render_list():
        for w in ex_list.winfo_children():
            w.destroy()
        order = ex_state["order"]
        if not (ex_state["open"] and len(order) > 1):
            return
        for i, name in enumerate(order):
            rowf = tk.Frame(ex_list, bg="#ffffff")
            rowf.pack(fill="x", pady=1)
            tk.Label(rowf, text=f"{i + 1}. {name}", font=("Microsoft YaHei UI", 9),
                     bg="#ffffff", fg="#3b3f45", width=20, anchor="w").pack(side="left")
            for txt, d in (("↑", -1), ("↓", 1)):
                tk.Button(rowf, text=txt, width=2, font=("Microsoft YaHei UI", 8),
                          bg="#f1f3f5", fg="#3b3f45", relief="flat", cursor="hand2",
                          command=lambda i=i, d=d: _move(i, d)).pack(side="left", padx=(2, 0))

    def _move(i, d):
        j = i + d
        o = ex_state["order"]
        if 0 <= j < len(o):
            o[i], o[j] = o[j], o[i]
            _refresh_sum()

    def _toggle():
        ex_state["open"] = not ex_state["open"]
        _refresh_sum()

    def _recenter():
        """展开/收起排序列表后窗口高度会变，重新量一次并居中，免得超出屏幕底部"""
        root.update_idletasks()
        w = max(root.winfo_reqwidth(), root.winfo_width())
        h = root.winfo_reqheight()
        x = max(0, (root.winfo_screenwidth() - w) // 2)
        y = max(0, (root.winfo_screenheight() - h) // 3)
        root.geometry(f"{w}x{h}+{x}+{y}")
        root.minsize(w, h)

    def _refresh_sum():
        order = ex_state["order"]
        if not order:
            ex_sum.config(text="这次没读到成绩，先确认数据文件夹里放了 .xlsx / .csv")
            ex_link.config(text="")
            ex_note.config(text="")
        elif len(order) == 1:
            ex_sum.config(text=f"这次只有一场考试：{order[0]}")
            ex_link.config(text="")
            ex_note.config(text="")
        else:
            ex_sum.config(text="考试顺序：" + " → ".join(order))
            ex_link.config(text="（收起）" if ex_state["open"]
                           else "（默认顺序是按文件名排的，需要手动排序点这里）")
            if len(order) > MAX_EXAMS:
                ex_note.config(
                    text=f"⚠ 这次读到 {len(order)} 场，一次最多分析 {MAX_EXAMS} 场，"
                         f"会只算最后 {MAX_EXAMS} 场。想换就调顺序，或者只放想看的几个文件。")
            else:
                ex_note.config(text="")
        _render_list()
        _recenter()

    def _load_exams():
        names = _scan_exams(_default_src())
        ex_state["all"] = names
        ex_state["order"] = names[:]
        ex_state["open"] = False
        _refresh_sum()

    ex_link.bind("<Button-1>", lambda _e: _toggle())

    bar = tk.Frame(wrap, bg="#ffffff")
    bar.pack(fill="x", pady=(14, 0))
    out = {"v": None, "order": None}

    def go():
        picked = [k for k in ONLY_KEYS if vars_[k].get()]
        if not picked:
            _msgbox("三项都没勾，至少选一项再点「生成」。", "还没选", 0x30)
            return
        order = ex_state["order"]
        if len(order) > MAX_EXAMS:
            keep = order[-MAX_EXAMS:]
            ok = _ui("⚠", "⚠ 考试太多了",
                     f"这次读到 {len(order)} 场考试，一次最多分析 {MAX_EXAMS} 场。\n\n"
                     f"将只分析最后 {MAX_EXAMS} 场：\n" + "\n".join("· " + k for k in keep) +
                     f"\n\n想换哪几场，就把想要的调到后面；或者只放想看的几个文件。",
                     buttons=("继续", "返回调整"))
            if ok != 0:
                return
            order = keep
        elif len(order) <= 1:
            order = None
        out["v"] = picked
        out["order"] = order
        root.destroy()

    def cancel():
        out["v"] = None
        root.destroy()

    tk.Button(bar, text="生成", width=14, font=("Microsoft YaHei UI", 11, "bold"),
              bg="#1a7f64", fg="white", activebackground="#15654f", activeforeground="white",
              relief="flat", cursor="hand2", command=go).pack(side="right")
    tk.Button(bar, text="取消", width=8, font=("Microsoft YaHei UI", 10),
              bg="#f1f3f5", fg="#3b3f45", activebackground="#e5e8eb",
              relief="flat", cursor="hand2", command=cancel).pack(side="right", padx=(0, 8))

    root.bind("<Return>", lambda _e: go())
    try:
        _load_exams()
    except Exception:
        pass
    root.update_idletasks()
    # 用内容需求尺寸显式定窗格：只给 +x+y 时，高 DPI 下常算矮一截，按钮会被裁掉
    w, h = root.winfo_reqwidth(), root.winfo_reqheight()
    x = max(0, (root.winfo_screenwidth() - w) // 2)
    y = max(0, (root.winfo_screenheight() - h) // 3)
    root.geometry(f"{w}x{h}+{x}+{y}")
    root.minsize(w, h)
    root.attributes("-topmost", True)
    root.lift()
    root.mainloop()
    return out["v"], src_v["v"], out["order"]


def _read_analysis():
    """读完 analysis.json，拿「人数 / 场次」放进完成弹窗——让老师一眼看到读对了数据"""
    import json
    p = os.path.join(_HERE, "输出", "analysis.json")
    try:
        with open(p, encoding="utf-8") as f:
            a = json.load(f)
        m = a.get("meta") or {}
        return m.get("人数"), m.get("考试") or []
    except Exception:
        return None, []


def _show_ok(picked):
    lines = ["报告已生成，已为你打开文件夹", ""]
    for k in ONLY_KEYS:
        if k in picked:
            lines.append("· " + ONLY_FILES[k])
    n_people, exams = _read_analysis()
    if n_people:
        span = f"{len(exams)} 场" if exams else "?"
        lines += ["", f"数据：{n_people} 人 · {span}" + (f"（{exams[0]} → {exams[-1]}）" if len(exams) > 1 else "")]
    lines += ["", f"位置：{os.path.join(_HERE, '输出')}", "",
              f"班级小助手 v{VERSION} · 全部在本机完成，不联网"]
    body = "\n".join(lines)
    print("\n" + body)          # 非 exe 模式（开发调试）只在控制台看
    if QUIET or not FROZEN:
        return
    try:
        _ui("✅", "✅ 处理完成", body)
    except Exception:
        _msgbox(body, "✅ 处理完成", 0x40)


def _log_tail(n=18):
    """取 run.log 最后几行——报错信息太短时用来补现场证据"""
    import io
    try:
        with io.open(LOG_PATH, "r", encoding="utf-8", errors="replace") as f:
            lines = [ln.rstrip() for ln in f if ln.strip()]
        return "\n".join(lines[-n:])
    except Exception:
        return ""


def _show_fail(detail):
    detail = (detail or "").strip()
    body = "已记录到 输出\\run.log，请把这一段截图发给小助手\n\n"
    if detail:
        body += "—— 简要原因 ——\n" + detail
    # 报错只有一句时（比如路径不对、文件读不了），把日志尾部一起给出来，
    # 老师对着截图就能说清「读到哪个文件夹、第几步断的」
    tail = _log_tail()
    if tail and (not detail or len(detail) < 120):
        body += "\n\n—— 日志最后几行 ——\n" + tail
    print("\n[FAIL] " + detail)      # 无控制台时这句进 run.log，是唯一的现场证据
    if QUIET or not FROZEN:
        return
    try:
        _ui("⚠", "⚠ 出错了", body)
    except Exception:
        _msgbox(body, "⚠ 出错了", 0x10)


def _run_in_process(script, args, env):
    """在 exe 进程内执行脚本（打包后没有独立 python.exe 可用）"""
    import runpy
    old_argv = sys.argv[:]
    backup = {k: os.environ.get(k) for k in env}
    try:
        sys.argv = [script] + list(args)
        os.environ.update(env)
        runpy.run_path(os.path.join(SCRIPT_DIR, script), run_name="__main__")
    finally:
        sys.argv = old_argv
        for k, v in backup.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _run_subprocess(script, args, env):
    e = dict(os.environ)
    e.update(env)
    e.setdefault("PYTHONIOENCODING", "utf-8")   # 子进程输出统一 utf-8，免得分支机上是 gbk
    return subprocess.run([sys.executable, os.path.join(SCRIPT_DIR, script)] + list(args),
                          env=e, cwd=_HERE, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def _step(script, args, env):
    """跑一步，返回 (rc, 错误文本)"""
    try:
        if FROZEN:
            _run_in_process(script, args, env)
            return 0, ""
        r = _run_subprocess(script, args, env)
        if r.returncode != 0:
            tail = ((r.stdout or "") + "\n" + (r.stderr or "")).strip()
            return r.returncode, tail[-1500:]
        return 0, ""
    except SystemExit as ex:
        code = ex.code
        rc = code if isinstance(code, int) else (0 if code is None else 1)
        return rc, ("" if rc == 0 else str(code))
    except Exception as ex:
        import traceback
        return 1, f"{ex}\n{traceback.format_exc()[-1200:]}"


def main():
    global SRC
    print(f"班级小助手 v{VERSION}  |  文件名={os.path.basename(sys.executable) if FROZEN else 'run.py'}"
          f"  |  开始 {time.strftime('%Y-%m-%d %H:%M:%S')}")

    # --list：看看库里现在有哪些考试、各多少人（对接说明里的自检命令）
    if "--list" in sys.argv[1:]:
        os.makedirs(os.path.join(_HERE, "输出"), exist_ok=True)
        import db as _db
        try:
            rows = _db.exam_trend()
        except Exception as ex:
            print(f"[读取数据库失败] {ex}")
            return 1
        print("数据库里已有的考试：")
        for e in rows:
            print(f"   - {e['考试']}（{e['人数']} 人，总分平均 {e['总分平均']}）")
        if not rows:
            print("   （空——先跑一次，或 python run.py --only=report）")
        return 0

    try:
        only, extra, compare = _parse_args()
    except ArgError as ex:
        print(f"[参数错误] {ex}")
        _show_fail(str(ex))
        return 2

    # 勾选框：只有在 exe、非 --quiet、且命令行没显式给 --only 时才弹，
    # 保证命令行参数和 GUI 不互相干扰；GUI 的选择等价于 --only=...
    picked_src = None
    picked_order = None
    if only is None:
        if FROZEN and not QUIET:
            try:
                picked, picked_src, picked_order = _ask_only()
            except Exception as ex:
                print(f"[提示] 勾选框打不开（{ex}），按全选出图")
                picked, picked_src, picked_order = list(ONLY_KEYS), None, None
            if picked is None:
                print("用户点了取消，什么都没做。")
                return 0
            only = picked
        else:
            only = list(ONLY_KEYS)
    # 老师在勾选框里选了文件夹，就以它为准（覆盖默认的「原始数据」）
    if picked_src:
        SRC = picked_src
    if picked_order:
        # 勾选框里手动排过序，等价于命令行 --order=...
        extra = list(extra) + ["--order=" + ",".join(picked_order)]
    print(f"参数：--only={','.join(only)}" + (f" {' '.join(extra)}" if extra else ""))

    _boot_data()
    print(f"数据：{os.path.abspath(SRC)}")
    # 读的是几个文件/几场，先打出来——老师一眼能看出「读到的是不是我想测的那批」
    if os.path.isdir(SRC):
        _fs = [f for f in os.listdir(SRC) if f.lower().endswith((".xlsx", ".xlsm", ".csv"))
               and not f.startswith("~$")]
        print(f"读取数据源：{SRC}（{len(_fs)} 个文件）")
    if not os.path.exists(SRC):
        detail = (f"找不到数据文件：{os.path.abspath(SRC)}\n"
                  f"请把成绩单（.xlsx / .csv）放进「原始数据」文件夹，\n"
                  f"或者放进「data」文件夹（里面现在有示例数据可先试试）。")
        _show_fail(detail)
        return 1

    n = state.bump()
    print(f"这是第 {n} 次运行")
    t0 = time.time()

    # 场次上限：命令行模式下也提醒一次（GUI 已在勾选框里拦过）
    if not any(a.startswith(("--exams=", "--last=", "--max=")) for a in extra):
        _all_exams = _scan_exams(SRC)
        if len(_all_exams) > MAX_EXAMS:
            print(f"⚠️  这次读到 {len(_all_exams)} 场考试，一次最多分析 {MAX_EXAMS} 场，"
                  f"只分析最后 {MAX_EXAMS} 场：" + "、".join(_all_exams[-MAX_EXAMS:])
                  + "\n    想换的话用 --exams=考试名,考试名 指定。")

    steps = [("db", "入库 SQLite", "db.py", ["import", SRC], {}),
             ("compute", "计算 analysis.json", "compute.py", [SRC, "输出/analysis.json"] + extra, {})]
    steps += [t for t in TASKS if t[0] in only]
    if compare:
        # 对比模式：附表不列全量排名，只给整体走势与各科变化（render_word.py 认这个环境变量）
        steps[2:] = [(k, n, s, a, dict(e, CLASSREPORT_MODE="compare")) for (k, n, s, a, e) in steps[2:]]

    done, ok = [], True
    for i, (key, name, script, args, env) in enumerate(steps, 1):
        t = time.time()
        rc, err = _step(script, args, env)
        print(f"[{'OK ' if rc == 0 else 'FAIL'}] {i}/{len(steps)} {name}  {time.time()-t:.2f}s")
        if rc != 0:
            ok = False
            _show_fail(f"{name} 没跑通\n{err}".strip())
            break
        done.append(key)

    if ok:
        print(f"\n总耗时 {time.time()-t0:.2f}s -> 输出/")
        if FROZEN and not QUIET:
            try:
                os.startfile(os.path.join(_HERE, "输出"))
            except Exception:
                pass
        _show_ok(only)
    print(f"结束 {time.strftime('%Y-%m-%d %H:%M:%S')}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
