"""渲染模块：analysis.json -> Word 报告

两种受众：
  AUDIENCE=teacher 老师版（完整：排名、偏科、缺考、待关注）
  AUDIENCE=class   学生版（只有班级整体 + 亮点 + 进步之星，无排名无退步无点名）
人设：PERSONA=cute|high_iq|foreman|calm（见 personas.py）

用法：
  python3 render_word.py                                   # 老师版
  AUDIENCE=class python3 render_word.py 输出/analysis.json 输出/班级通报.docx
"""
import json
import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

import cover
from personas import CARE, PERSONAS, care_lines, fill, lang_lines, render as persona
from state import runs as run_count

src = sys.argv[1] if len(sys.argv) > 1 else "输出/analysis.json"
AUDIENCE = os.environ.get("AUDIENCE", "teacher")
PERSONA = os.environ.get("PERSONA") or ("calm" if AUDIENCE == "teacher" else "cute")
CLASSONLY = AUDIENCE == "class"
COMPARE_ONLY = os.environ.get("CLASSREPORT_MODE") == "compare"
DST = sys.argv[2] if len(sys.argv) > 2 else (
    "输出/班级学习通报-学生版.docx" if CLASSONLY else "输出/班级分析报告.docx")
CHART_DIR = "输出/charts"
import hashlib


def cached(path, sig):
    """图没变就直接复用，省掉 matplotlib 的 1 秒"""
    key = hashlib.md5(sig.encode()).hexdigest()[:12]
    side = path + ".sig"
    if os.path.exists(path) and os.path.exists(side):
        if open(side).read().strip() == key:
            return path
    open(side, "w").write(key)
    return None
os.makedirs(CHART_DIR, exist_ok=True)

A = json.load(open(src, encoding="utf-8"))
meta, exams = A["meta"], A["meta"]["考试"]
last = exams[-1]
ls = A["exam_stats"][last]
ss = ls["科目"]
subjects = meta["科目"]
if not ss:
    raise SystemExit("这一场没有任何科目分数可以统计：" + last)
# 这一场一分都没有的科目不该进报告。老师的表若换过科目名（「高数」→「高等数学」），
# meta 里会留着前几场的科目，而最后一场是另一套 —— 不收窄的话下面所有 ss[s] 都 KeyError。
subjects = [s for s in subjects if s in ss] or list(ss)
# 各科满分（真实年级表里语文 150、生物 50，不能一律按 100 比大小）
_FULLS = dict(meta.get("各科满分") or {})
for _s in subjects:
    _FULLS.setdefault(_s, (ss.get(_s) or {}).get("满分") or 100)


def _rate(s):
    """得分率（0~1）：跨科比较必须用它，直接比绝对分会把 150 分制的科目排到前面"""
    v = (ss.get(s) or {}).get("平均分") or 0
    return v / (_FULLS.get(s) or 100)


def _sc(s):
    """某一科的分数（带满分说明），写进正文用"""
    return f"{ss[s]['平均分']} 分{'/满分 ' + str(_FULLS[s]) if _FULLS.get(s, 100) != 100 else ''}"


_MIXED = len({_FULLS.get(s, 100) for s in subjects}) > 1
best = max(ss, key=_rate)
# 「最需要补」＝ 及格率最低优先（跨满分可比），并列再看得分率
worst = min(ss, key=lambda s: (ss[s]["及格率"], _rate(s)))

# ---- 多场（≥2 场）专用：趋势口径；单场走原来的单次口径，一个字不改 ----
_TREND = A.get("trend") or []
_N = len(_TREND)
_MULTI = _N >= 2
_NC = "这两次" if _N == 2 else "这几次"          # 两次说「这两次」，三次及以上说「这几次」
_gap = round(_TREND[-1]["总分平均"] - _TREND[0]["总分平均"], 1) if _MULTI else 0.0
if _MULTI:
    _dir = "上升" if _gap >= 5 else ("下降" if _gap <= -5 else "基本持平")
    _feel = {"上升": "同学们最近很努力哦", "下降": "得一起找找原因啦",
             "基本持平": "波动不大，节奏挺稳"}[_dir]
    _span = (f"{_TREND[0]['考试']} {_TREND[0]['总分平均']} 分 → "
             f"{_TREND[-1]['考试']} {_TREND[-1]['总分平均']} 分（{_gap:+.1f} 分）")
    # 各科从头到尾的变化，用来给总结找证据
    _subj_gain = []
    for _s in subjects:
        _a = (_TREND[0].get("各科") or {}).get(_s)
        _b = (_TREND[-1].get("各科") or {}).get(_s)
        if _a is not None and _b is not None:
            _subj_gain.append((_b - _a, _s, _a, _b))
    # 排序按「得分率涨幅」而不是原始分差：语文涨 10 分（满分150）不如生物涨 10 分（满分50）
    _subj_gain.sort(key=lambda t: t[0] / (_FULLS.get(t[1]) or 100), reverse=True)
    _subj_gain_map = {_s: _g for _g, _s, _a, _b in _subj_gain}

CANDIDATES = ["Microsoft YaHei", "微软雅黑", "WenQuanYi Micro Hei", "Noto Sans CJK SC",
              "SimHei", "Source Han Sans SC", "PingFang SC"]
have = {f.name for f in font_manager.fontManager.ttflist}
FONT = next((c for c in CANDIDATES if c in have), None)
if FONT:
    plt.rcParams["font.sans-serif"] = [FONT]
plt.rcParams["axes.unicode_minus"] = False

NAVY, ACCENT, GRAY = "1F3864", "C00000", "595959"
GOLD, INK, GRID = "#C9A227", "#2B2F45", "#E3E7F0"


# ---------------- 图表 ----------------
def chart_subjects():
    names = subjects
    hit = cached(f"{CHART_DIR}/subjects.png", last + json.dumps(ss, sort_keys=True))
    if hit:
        return hit
    # 各科满分不一致时（语文 150 / 生物 50），画绝对分柱状图会误导，改用得分率
    if _MIXED:
        vals = [round(_rate(s) * 100, 1) for s in names]
        top = 105
        _line, _ylab = 60, "得分率（%）"
    else:
        vals = [ss[s]["平均分"] for s in names]
        top = 100
        _line, _ylab = 60, "平均分"
    passes = [ss[s]["及格率"] for s in names]
    fig, ax = plt.subplots(figsize=(7.2, 3.2), dpi=200)
    colors = [GOLD if s2 == best else "#" + NAVY for s2 in names]
    bars = ax.bar(names, vals, color=colors, width=0.55, zorder=3)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + 1.5, f"{v}", ha="center",
                fontsize=10, color="#" + NAVY, fontweight="bold")
    for i, p in enumerate(passes):
        c = INK if names[i] == best else "white"   # 金色柱上白字看不清
        ax.text(i, 4, f"及格率\n{p}%", ha="center", fontsize=8, color=c)
    ax.axhline(_line, color=GOLD, ls="--", lw=1.2, zorder=2)
    ax.set_ylim(0, top)
    ax.set_ylabel(_ylab)
    ax.set_title(f"{last} · 各科{'得分率' if _MIXED else '平均分'}与及格率（金色虚线为及格线）",
                 fontsize=12, color="#" + NAVY, fontweight="bold", pad=12)
    ax.grid(axis="y", ls=":", color=GRID, zorder=0)
    ax.tick_params(colors=INK, labelsize=10)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    p = f"{CHART_DIR}/subjects.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def chart_subject_trend():
    """多场：各科平均分的折线趋势图（只有这张图用折线，其他图不动）"""
    tr = A["trend"]
    hit = cached(f"{CHART_DIR}/subject_trend.png", json.dumps(tr, sort_keys=True))
    if hit:
        return hit
    xs = [t["考试"] for t in tr]
    palette = ["#" + NAVY, "#C00000", "#C9A227", "#2E75B6", "#548235",
               "#7030A0", "#ED7D31", "#808080"]
    fig, ax = plt.subplots(figsize=(7.2, 3.4), dpi=200)
    _ends = []            # 末端标注，稍后统一错开，别叠成一团
    for i, s in enumerate(subjects):
        ys = [(t.get("各科") or {}).get(s) for t in tr]
        if any(y is None for y in ys):
            continue
        if _MIXED:            # 满分不一致时统一画得分率，否则 150 分制的线永远压在 50 分制上面
            ys = [round(y / (_FULLS.get(s) or 100) * 100, 1) for y in ys]
        c = palette[i % len(palette)]
        ax.plot(range(len(xs)), ys, marker="o", ms=5, lw=2.0, color=c,
                label=s, zorder=3)
        _ends.append([ys[-1], c, f"{ys[-1]}"])
    if _ends:
        _ends.sort(key=lambda e: e[0])
        _gap_min = (max(e[0] for e in _ends) - min(e[0] for e in _ends)) or 1
        _step = max(1.6, _gap_min / max(len(_ends) - 1, 1) * 0.42)
        for k in range(1, len(_ends)):
            if _ends[k][0] - _ends[k - 1][0] < _step:
                _ends[k][0] = _ends[k - 1][0] + _step
        for y, c, txt in _ends:
            ax.text(len(xs) - 1 + 0.10, y, txt, fontsize=8, color=c,
                    va="center", fontweight="bold")
    _base = 60 if not _MIXED else 60      # 得分率口径下 60% 正好是及格线
    ax.axhline(_base, color=GOLD, ls="--", lw=1.1, zorder=2)
    ax.set_xticks(range(len(xs)))
    ax.set_xticklabels(xs, fontsize=9)
    _ys = [y for s in subjects for y in
           ([(t.get("各科") or {}).get(s) for t in tr] if not _MIXED else
            [((t.get("各科") or {}).get(s) or 0) / (_FULLS.get(s) or 100) * 100
             for t in tr]) if y is not None]
    _lo = max(0, int(min(_ys + [60]) // 10 * 10) - 5) if _ys else 40
    _hi = min(110, int(max(_ys + [80]) // 10 * 10) + 10)
    ax.set_ylim(_lo, _hi)
    ax.set_ylabel("得分率（%）" if _MIXED else "平均分")
    ax.set_title(f"各科{'得分率' if _MIXED else '平均分'}走势（{xs[0]} → {xs[-1]}，虚线为及格线）",
                 fontsize=12, color="#" + NAVY, fontweight="bold", pad=12)
    ax.grid(axis="y", ls=":", color=GRID, zorder=0)
    ax.tick_params(colors=INK, labelsize=9)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(loc="lower right", fontsize=8, ncol=len(subjects), frameon=False,
              bbox_to_anchor=(1.0, -0.30))
    fig.tight_layout()
    p = f"{CHART_DIR}/subject_trend.png"
    fig.savefig(p, bbox_inches="tight")
    plt.close(fig)
    return p


def chart_dist():
    d = A["dist"]
    hit = cached(f"{CHART_DIR}/dist.png", json.dumps(d, sort_keys=True))
    if hit:
        return hit
    fig, ax = plt.subplots(figsize=(7.2, 2.8), dpi=200)
    top_n = max(x["人数"] for x in d)
    colors = [GOLD if x["人数"] == top_n else "#" + NAVY for x in d]
    ax.bar([x["区间"] for x in d], [x["人数"] for x in d], color=colors, width=0.6, zorder=3)
    for i, x in enumerate(d):
        ax.text(i, x["人数"] + 0.3, str(x["人数"]), ha="center", fontsize=9,
                color="#" + NAVY, fontweight="bold")
    ax.set_title(f"{last} · 总分分布（满分 {meta['满分']}）", fontsize=12,
                 color="#" + NAVY, fontweight="bold", pad=12)
    ax.grid(axis="y", ls=":", color=GRID, zorder=0)
    ax.tick_params(colors=INK, labelsize=10)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    p = f"{CHART_DIR}/dist.png"
    fig.savefig(p)
    plt.close(fig)
    return p


def chart_total_trend():
    """多场：班级总分平均分的折线走势（替代单场的分布柱状图）"""
    tr = A["trend"]
    sig = json.dumps([[t["考试"], t["总分平均"]] for t in tr], ensure_ascii=False)
    hit = cached(f"{CHART_DIR}/total_trend.png", sig)
    if hit:
        return hit
    xs = [t["考试"] for t in tr]
    ys = [t["总分平均"] for t in tr]
    full = meta.get("满分") or 500
    fig, ax = plt.subplots(figsize=(7.2, 3.0), dpi=200)
    ax.plot(range(len(xs)), ys, marker="o", ms=7, lw=2.4, color="#" + NAVY, zorder=3)
    for i, y in enumerate(ys):
        ax.text(i, y + full * 0.015, f"{y}", ha="center", va="bottom",
                fontsize=10, color="#" + NAVY, fontweight="bold")
    ax.axhline(full * 0.6, color=GOLD, ls="--", lw=1.1, zorder=2)
    ax.text(len(xs) - 1, full * 0.6, f"及格线 {int(full * 0.6)}", ha="right", va="bottom",
            fontsize=8, color=GOLD)
    ax.set_xticks(range(len(xs)))
    ax.set_xticklabels(xs, fontsize=10)
    _pad = full * 0.10
    ax.set_ylim(max(0, min(min(ys), full * 0.6) - _pad), min(full, max(ys) + _pad))
    ax.set_ylabel("总分平均分")
    ax.set_title(f"{xs[0]} → {xs[-1]} · 班级总分平均分走势（满分 {full}）",
                 fontsize=12, color="#" + NAVY, fontweight="bold", pad=12)
    ax.grid(axis="y", ls=":", color=GRID, zorder=0)
    ax.tick_params(colors=INK, labelsize=9)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    fig.tight_layout()
    p = f"{CHART_DIR}/total_trend.png"
    fig.savefig(p)
    plt.close(fig)
    return p


# ---------------- Word ----------------
doc = Document()
sec = doc.sections[0]
sec.top_margin = sec.bottom_margin = Cm(2.0)
sec.left_margin = sec.right_margin = Cm(2.2)

normal = doc.styles["Normal"]
normal.font.name = FONT or "微软雅黑"
normal.font.size = Pt(10.5)
normal.element.rPr.rFonts.set(qn("w:eastAsia"), FONT or "微软雅黑")
normal.paragraph_format.space_after = Pt(4)
normal.paragraph_format.line_spacing = 1.25

CN = "一二三四五六七八九十"
_chapter = [0]


def shade(cell, hex_color):
    tcPr = cell._tc.get_or_add_tcPr()
    old = tcPr.find(qn("w:shd"))
    if old is not None:
        tcPr.remove(old)
    el = OxmlElement("w:shd")
    el.set(qn("w:fill"), hex_color)
    tcPr.insert_element_before(el, "w:noWrap", "w:tcMar", "w:textDirection",
                               "w:tcFitText", "w:vAlign", "w:hideMark")


def para(text="", size=10.5, bold=False, color=None, align=None, space_before=0, space_after=4):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    run.font.size = Pt(size)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    if align:
        p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    return p


def tip(text, space_before=10):
    # 模板里如果自己写了前缀，就别再重复一次
    if text.startswith("小助手温馨提示："):
        text = text[len("小助手温馨提示："):]
    p = doc.add_paragraph()
    r1 = p.add_run("小助手温馨提示：")
    r1.bold = True
    r1.font.size = Pt(10)
    r1.font.color.rgb = RGBColor.from_string("2E75B6")
    r2 = p.add_run(text)
    r2.font.size = Pt(10)
    r2.font.color.rgb = RGBColor.from_string("2E75B6")
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(4)
    return p


def heading(text):
    num = CN[_chapter[0]] if _chapter[0] < len(CN) else str(_chapter[0] + 1)
    _chapter[0] += 1
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.left_indent = Cm(0)
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.keep_with_next = True         # 标题不要孤零零留在页底
    # 深蓝粗体 + 左侧短竖条，不用整条色块（色块宽度和表格对不齐，观感割裂）
    bar = p.add_run("▎")
    bar.bold = True
    bar.font.size = Pt(13.5)
    bar.font.color.rgb = RGBColor.from_string(NAVY)
    for t in (f"{num} ", text):
        r = p.add_run(t)
        r.bold = True
        r.font.size = Pt(13.5)
        r.font.color.rgb = RGBColor.from_string(NAVY)
    return p



def _no_borders(tbl):
    tblPr = tbl._tbl.tblPr
    old = tblPr.find(qn("w:tblBorders"))
    if old is not None:
        tblPr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tblPr.insert_element_before(borders, "w:shd", "w:tblLayout", "w:tblCellMar",
                                "w:tblLook", "w:tblCaption", "w:tblDescription")


def _cell_border(cell, edge="bottom", color="D9DEE8", sz=4):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = tcPr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tcPr.insert_element_before(borders, "w:shd", "w:noWrap", "w:tcMar",
                                   "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark")
    el = OxmlElement(f"w:{edge}")
    el.set(qn("w:val"), "single")
    el.set(qn("w:sz"), str(sz))
    el.set(qn("w:color"), color)
    ORDER = ["w:top", "w:left", "w:bottom", "w:right", "w:insideH", "w:insideV"]
    pos = ORDER.index(f"w:{edge}")
    idx = 0
    for child in list(borders):
        if child.tag in ORDER and ORDER.index(child.tag) < pos:
            idx += 1
    borders.insert(idx, el)


def _cell_pad(cell, top=60, bottom=60):
    tcPr = cell._tc.get_or_add_tcPr()
    old = tcPr.find(qn("w:tcMar"))
    if old is not None:
        tcPr.remove(old)
    mar = OxmlElement("w:tcMar")
    for k, v in (("top", top), ("bottom", bottom)):
        el = OxmlElement(f"w:{k}")
        el.set(qn("w:w"), str(v))
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    tcPr.insert_element_before(mar, "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark")


def _keep_together(t, max_rows=12):
    """整张表尽量不跨页：行内允许断字但禁止拆行，非末行与下一行同页。

    max_rows：只有「短表」才强调整表连续；像 52 行的排名附表本来就必然跨页，
    若也要求整表连续，Word 只能把整张表推到下一页，前面留一大片空白。
    """
    rows = t.rows
    whole = len(rows) <= max_rows
    for i, row in enumerate(rows):
        trPr = row._tr.get_or_add_trPr()
        if trPr.find(qn("w:cantSplit")) is None:
            trPr.append(OxmlElement("w:cantSplit"))
        if whole and i < len(rows) - 1:
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.keep_with_next = True


def table(headers, rows, widths=None, font_size=9):
    t = doc.add_table(rows=1, cols=len(headers))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _no_borders(t)
    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].text = ""
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(str(h))
        r.bold = True
        r.font.size = Pt(font_size)
        r.font.color.rgb = RGBColor.from_string("FFFFFF")
        shade(hdr[i], NAVY)
        _cell_pad(hdr[i])
        _cell_border(hdr[i], "bottom", "FFFFFF", 6)
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for ci, v in enumerate(row):
            cells[ci].text = ""
            p = cells[ci].paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ci else WD_ALIGN_PARAGRAPH.LEFT
            r = p.add_run(str(v))
            r.font.size = Pt(font_size)
            _cell_pad(cells[ci], 46, 46)
            if ri % 2 == 1:
                shade(cells[ci], "F2F6FC")
            else:
                shade(cells[ci], "FFFFFF")
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    if len(t.rows) > 12:
        # 长表必然跨页：让表头在每一页重复，翻页也知道列是什么
        _hdr = t.rows[0]._tr.get_or_add_trPr()
        if _hdr.find(qn("w:tblHeader")) is None:
            _hdr.append(OxmlElement("w:tblHeader"))
    _keep_together(t)      # 整表尽量不跨页
    return t


# ---------------- 封面 ----------------
from docx.enum.section import WD_SECTION

title = "班级学习情况通报" if CLASSONLY else "班级学业分析报告"
COVER = f"输出/cover_{'class' if CLASSONLY else 'teacher'}.png"
_exams = meta.get("考试") or []
_cover_sub = (" › ".join(_exams) if 1 < len(_exams) <= 4
              else (f"{_exams[0]} → {_exams[-1]}（共 {len(_exams)} 场）" if len(_exams) > 4 else A["对比区间"]))
cover.make(COVER, title, meta["班级"], _cover_sub, f"生成于 {meta['生成']}",
           note="班级内部材料 · 请勿外传" if not CLASSONLY else "班级内部材料")
sec.paragraph_format if False else None
for m in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
    setattr(sec, m, Cm(0))
p0 = doc.add_paragraph()
p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
p0.paragraph_format.space_before = Pt(0)
p0.paragraph_format.space_after = Pt(0)
p0.add_run().add_picture(COVER, width=Cm(21.0))

# 正文另起一节，恢复页边距
body = doc.add_section(WD_SECTION.NEW_PAGE)
body.top_margin = body.bottom_margin = Cm(2.0)
body.left_margin = body.right_margin = Cm(2.2)
body.header.is_linked_to_previous = False
body.footer.is_linked_to_previous = False
hp = body.header.paragraphs[0]
hp.text = ""
hr = hp.add_run(f"{meta['班级']} · {title}")
hr.font.size = Pt(8)
hr.font.color.rgb = RGBColor.from_string("9AA3B2")
hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
fp = body.footer.paragraphs[0]
fp.text = ""
fr = fp.add_run("第 ")
fr.font.size = Pt(8)
fr.font.color.rgb = RGBColor.from_string("9AA3B2")
from docx.oxml import OxmlElement as _OE
fld = _OE("w:fldSimple")
fld.set(qn("w:instr"), "PAGE")
run_el = _OE("w:r")
rpr = _OE("w:rPr")
sz = _OE("w:sz"); sz.set(qn("w:val"), "16"); rpr.append(sz)
run_el.append(rpr)
t_el = _OE("w:t"); t_el.text = "1"; run_el.append(t_el)
fld.append(run_el)
fp._p.append(fld)
fr2 = fp.add_run(" 页 · 班级小助手")
fr2.font.size = Pt(8)
fr2.font.color.rgb = RGBColor.from_string("9AA3B2")
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
if CLASSONLY:
    para("说明：本版只呈现班级整体情况，不含个人排名。想看自己名次的同学，请找老师单独了解。",
         size=9, color=GRAY, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)
else:
    para("内部材料 · 请勿外传（含学生姓名与个人成绩）", size=9, color=ACCENT,
         align=WD_ALIGN_PARAGRAPH.CENTER, space_after=6)

# ---------------- 首次欢迎 / 熟悉度问候（仅老师版） ----------------
if not CLASSONLY:
    n = run_count()
    n = max(n, 1)
    if n <= 1:
        para("老师你好，我是您的班级小助手 😉", size=15, bold=True, color=ACCENT,
             space_before=10, space_after=2)
        para("我可以为您：", size=10.5, color=GRAY, space_after=2)
        for line in ("1. 分析学生每一次的成绩数据",
                     "2. 帮您生成相似错题",
                     "3. 记住您的每一次错题集",
                     "4. 做您和同学们的学习助手～"):
            para(line, size=10.5, space_before=1, space_after=1)
        para("这是第一份报告，我先按能看懂的排；用几次之后我会更懂您和这个班。",
             size=9, color=GRAY, space_before=4, space_after=6)
    elif n <= 4:
        para(f"老师好，这是第 {n} 次帮您整理，慢慢熟悉起来了 🙂", size=10, color=GRAY,
             space_before=4, space_after=4)
    elif n <= 9:
        para(f"老师，第 {n} 次见面啦，这次的数据我多看了两眼。", size=10, color=GRAY,
             space_before=4, space_after=4)
    else:
        para(f"老师，这是第 {n} 次了，您的班我越来越熟了。", size=10, color=GRAY,
             space_before=4, space_after=4)

# ---------------- 回访：上次点过名的同学，这次怎么样（仅老师版，第 5 次起） ----------------
if not CLASSONLY:
    _rv = A.get("回访") or {}
    _n = max(run_count(), 1)
    if _n >= 5 and _rv.get("状态") == "有" and _rv.get("上次点名"):
        _still = _rv.get("还退着") or []
        _up = _rv.get("回升") or []
        _who = "、".join(x["姓名"] for x in (_still or _up)[:3])
        _d = {"人数": _rv["上次点名"], "剩下": _rv.get("还退着人数", 0),
              "涨幅": abs(round(sum(x["这次变化"] for x in _up[:3]) / len(_up[:3]))) if _up else 0}
        if _still and _up:
            _key = "混合"
        elif _still:
            _key = "还退着"
        elif _up:
            _key = "回升"
        else:
            _key = "持平"
        _tpl = lang_lines("回访", _key, [])
        if _tpl:
            para(fill(_tpl[_n % len(_tpl)], 名单=_who, **_d),
                 size=10, color=GRAY, space_before=2, space_after=4)

# ---------------- 小助手本次总结（放最前面，一眼看到） ----------------
_n_exam = len(meta.get("考试") or [])
prev_avg = A["exam_stats"][exams[-2]]["总分平均"] if len(exams) > 1 else None
para("小助手本次总结", size=12, bold=True, color=ACCENT, space_before=6, space_after=2)
_trend = (A.get("趋势结论") or "").rstrip("。")          # 多场时直接用整体走势的结论
if _MULTI:
    # 多场：只讲整体趋势 + 拿数字当证据（用户 2026-12-03：四场一起拖进来，就该看趋势）
    para(f"老师，{_NC}考试咱们班平均分整体趋势{_dir}啦：{_span}，{_feel}。", size=11, bold=True)
    _ev = []
    if _subj_gain:
        _g0, _s0, _a0, _b0 = _subj_gain[0]
        if _g0 >= 1:
            _ev.append(f"{_s0}成绩进步最明显，平均分从 {_a0} 涨到 {_b0}（{_g0:+.1f} 分）")
        else:
            _ev.append(f"{_s0} 是最稳的一科，平均分一直保持在 {_b0} 分")
        _g1, _s1, _a1, _b1 = _subj_gain[-1]
        _ev.append(f"{_s1}相对还有空间（{_a1} → {_b1}，{_g1:+.1f} 分）")
    _spread = f"{_TREND[0]['总分平均']}、{'、'.join(str(t['总分平均']) for t in _TREND[1:])}"
    if _ev:
        para(f"{'；'.join(_ev)}。{_NC}的单场总分平均依次是 {_spread} 分。", size=10.5)
    else:
        para(f"{_NC}的单场总分平均依次是 {_spread} 分。", size=10.5)
elif _n_exam >= 2 and _trend:
    _tail = (f"；{best} 表现最好（平均 {_sc(best)}），"
             f"{worst} 最需要补（平均 {_sc(worst)}，及格率 {ss[worst]['及格率']}%）。")
    para(f"{_trend}{_tail}", size=11, bold=True)
else:
    para(f"本次 {last} 班级总分平均 {ls['总分平均']} 分{'/满分 ' + str(meta['满分']) if meta.get('满分') else ''}；"
         f"{best} 表现最好（平均 {_sc(best)}），"
         f"{worst} 最需要补（平均 {_sc(worst)}，及格率 {ss[worst]['及格率']}%）。",
         size=11, bold=True)
if CLASSONLY:
    if _MULTI:
        para(f"{_NC}大家的总分平均从 {_TREND[0]['总分平均']} 分{('涨到' if _gap >= 0 else '降到')} "
             f"{_TREND[-1]['总分平均']} 分，{best} 是全班最强的一科（及格率 {ss[best]['及格率']}%），"
             f"{worst} 还有不小空间，我们一起把它拉上来。", size=10, color=GRAY)
    else:
        para(f"这次大家总分平均 {ls['总分平均']} 分，{best} 是全班最强的一科（及格率 {ss[best]['及格率']}%），"
             f"{worst} 还有不小空间，我们一起把它拉上来。", size=10, color=GRAY)
para(persona(PERSONA, "summary", best=best, worst=worst), size=12, bold=True, color=ACCENT)

# ---------------- 第一页：今天先做这三件事（仅老师版） ----------------
if not CLASSONLY:
    down = sorted([x for x in A["students"] if (x.get("较上次") or 0) <= -6],
                  key=lambda x: (x.get("较上次") or 0))[:3]
    worst_subj = min(subjects, key=lambda s: (ss[s]["及格率"], _rate(s)))
    stars = [x["姓名"] for x in A["improved"][:3]]

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(16)
    p.paragraph_format.space_after = Pt(2)
    _titles = ["小助手建议今天可以先做这三件事哦",
               "老师，今天这三件事或许可以先排一排～",
               "小助手理了一下，今天先看这三件就好",
               "今天的重点小助手已经挑好了，就这三件～"]
    r = p.add_run(_titles[n % len(_titles)])
    r.bold = True
    r.font.size = Pt(15)
    r.font.color.rgb = RGBColor.from_string(ACCENT)



    def block(icon, title, body):
        pp = doc.add_paragraph()
        pp.paragraph_format.space_before = Pt(6)
        pp.paragraph_format.space_after = Pt(2)
        r1 = pp.add_run(f"{icon} {title}")
        r1.bold = True
        r1.font.size = Pt(11.5)
        r1.font.color.rgb = RGBColor.from_string(NAVY)
        pb = doc.add_paragraph()
        pb.paragraph_format.space_after = Pt(8)
        pb.paragraph_format.left_indent = Cm(0.5)
        rb = pb.add_run(body)
        rb.font.size = Pt(10.5)
        return pb

    if down:
        # 口径：把"上次"具体到哪一场（用户 2026-12-03：读者不知道"上次"指哪次）
        _base = exams[-2] if len(exams) >= 2 else exams[-1]
        def _who(x):
            k = x.get("连续下滑") or 0
            if k >= 2:
                return f"{x['姓名']}（连续 {k} 场下滑，本场又退 {-x['较上次']} 名）"
            return f"{x['姓名']}（较上一场「{_base}」退后 {-x['较上次']} 名）"
        names = "、".join(_who(x) for x in down)
        if len(exams) >= 3:
            names = f"这 {len(exams)} 场里，" + names   # 报告分析了几场就说几场（用户 2026-12-03）
        _talk = lang_lines("行动清单", "谈心")
        _line = (_talk[n % len(_talk)] if _talk else
                 "{名单}这几位同学最近下降明显，建议先聊聊近况。")
        block("①", "今日必做 · 优先谈心", _line.format(名单=names, 基准=_base))
    else:
        block("①", "今日必做 · 优先谈心", "小助手看了一圈，这次没有明显滑坡的同学，按平常节奏跟进就好啦。")

    if A.get("items"):
        worst_item = min(A["items"], key=lambda x: x["得分率"])
        block("②", "明日课堂 · 建议重讲",
              f"{worst_item['题号']} 题全班得分率仅 {worst_item['得分率']}%，建议明天花 10 分钟重讲这一类。")
    else:
        _review = lang_lines("行动清单", "重讲")
        _st = ss[worst_subj]
        _pass, _exc, _sd = _st["及格率"], _st.get("优秀率", 0), _st.get("标准差", 0)
        # 按数据挑句子：及格率低→补基础；高分少→拔高；分化大→兼顾；都不错→巩固薄弱
        if _pass < 70:
            _idx = 0
        elif _exc < 20:
            _idx = 1
        elif _sd >= 18:
            _idx = 2
        else:
            _idx = 3
        _line2 = (_review[_idx % len(_review)] if _review else
                  f"本次{worst_subj}及格率仅有{_pass}，建议明天上课先花10分钟复习基础。")
        block("②", "明日课堂 · 建议重讲",
              _line2.format(科目=worst_subj, 及格率=f"{_pass}%"))

    _praise = lang_lines("行动清单", "表扬")
    if not stars:
        # 单场（或没人名次上升）时名单是空的，别输出「同学近期进步非常明显」这种没主语的句子
        block("③", "表扬名单 · 建议点名",
              "这次没有名次明显上升的同学，进步本来就需要时间攒。老师可以按平时的表现，"
              "点名夸几位最近作业认真、上课积极的同学～")
    else:
        _line3 = (_praise[n % len(_praise)] if _praise else
                  f"{'、'.join(stars)}，近期进步非常大！建议点名表扬。")
        block("③", "表扬名单 · 建议点名", _line3.format(名单="、".join(stars)))



# ---------------- 关键数字卡片 ----------------
def cards(items, cols=4):
    t = doc.add_table(rows=2, cols=cols)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    _no_borders(t)
    for i, (val, label) in enumerate(items[:cols]):
        for r_i, txt, size, color, bold in ((0, label, 8.5, "C9D6F0", False),
                                            (1, str(val), 20, "FFFFFF", True)):
            c = t.cell(r_i, i)
            c.text = ""
            pp = c.paragraphs[0]
            pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            rr = pp.add_run(txt)
            rr.bold = bold
            rr.font.size = Pt(size)
            rr.font.color.rgb = RGBColor.from_string(color)
            shade(c, NAVY)
            pp.paragraph_format.space_before = Pt(7 if r_i == 0 else 0)
            pp.paragraph_format.space_after = Pt(0 if r_i == 0 else 7)
    _keep_together(t)      # 标签行和数字行不能被分页拆开
    return t


if not CLASSONLY:
    diff_v = (ls["总分平均"] - A["exam_stats"][exams[0]]["总分平均"]) if len(exams) > 1 else 0
    cards([(meta["人数"], "参考人数"),
           (f"{ls['总分平均']}", "总分平均"),
           (f"{ls['总分最高']}", "班级最高"),
           (f"{len(A['improved'])}", "进步人数")])
    para("", size=4, space_after=2)

# ---------------- 多次考试整体走势（仅老师版） ----------------
if not CLASSONLY and len(A.get("trend", [])) > 1:
    heading("这几次考试的整体走势")
    tr = A["trend"]
    rows = []
    for i, t in enumerate(tr):
        prev = tr[i - 1]["总分平均"] if i else None
        diff = f"{t['总分平均'] - prev:+.1f}" if prev is not None else "—"
        rows.append([t["考试"], t["总分平均"], diff])
    table(["考试", "总分平均", "较上一场"], rows, widths=[5.0, 4.0, 4.0], font_size=9)
    if len(tr) >= 3:
        best_exam = max(tr, key=lambda x: x["总分平均"])
        worst_exam = min(tr, key=lambda x: x["总分平均"])
        para(f"最高是{best_exam['考试']}（{best_exam['总分平均']}），"
             f"最低是{worst_exam['考试']}（{worst_exam['总分平均']}）。", size=10, space_before=2)

# ---------------- 总体概况（仅老师版） ----------------
if not CLASSONLY:
    heading("总体概况")
    rows = [["班级人数", f"{meta['人数']} 人"], ["考试场次", " → ".join(exams)],
            ["总分平均", f"{ls['总分平均']} / {meta['满分']}"],
            ["最高 / 最低", f"{ls['总分最高']} / {ls['总分最低']}"],
            ["缺考记录", f"{meta['缺考记录数']} 条（见最后一节）"],
            ["统计口径", meta["口径"]]]
    table(["项目", "内容"], rows, widths=[4.0, 12.0])

# ---------------- 二、各科表现 ----------------
if _MULTI:
    heading(f"{_NC}考试各科表现")
    doc.add_picture(chart_subject_trend(), width=Cm(16.0))
    # 每科从头到尾的变化，放到表里当证据
    table(["科目", "首次平均", "最近平均", "变化", "最近及格率"],
          [[s, _TREND[0]["各科"].get(s, "—"), _TREND[-1]["各科"].get(s, "—"),
            (f"{_subj_gain_map[s]:+.1f}" if s in _subj_gain_map else "—"),
            f"{ss[s]['及格率']}%"] for s in subjects],
          widths=[3.4, 2.6, 2.6, 2.4, 2.6])
    if _subj_gain:
        _g0, _s0 = _subj_gain[0][0], _subj_gain[0][1]
        _g1, _s1 = _subj_gain[-1][0], _subj_gain[-1][1]
        if CLASSONLY:
            para(f"{_NC}里{_s0}进步最明显（{_g0:+.1f} 分），{_s1}相对慢一些（{_g1:+.1f} 分），"
                 f"大家一起把弱项补上就好。", size=10)
        else:
            para(f"看走势：{_s0}是{_NC}里进步最明显的一科（{_g0:+.1f} 分），"
                 f"{_s1}相对偏慢（{_g1:+.1f} 分），可以作为下一阶段的重点。", size=10)
else:
    heading("各科表现")
    doc.add_picture(chart_subjects(), width=Cm(16.0))
    if _MIXED:
        # 各科满分不一样时，必须把满分列出来，否则「语文 100 分」看着像刚及格
        table(["科目", "平均分", "满分", "得分率", "及格率", "最高", "有效人数"],
              [[s, ss[s]["平均分"], _FULLS.get(s, 100), f"{_rate(s) * 100:.0f}%",
                f"{ss[s]['及格率']}%", ss[s]["最高"], ss[s]["人数"]] for s in subjects],
              widths=[2.9, 2.2, 1.8, 2.0, 2.2, 2.0, 2.0])
    else:
        table(["科目", "平均分", "及格率", "最高", "最低", "有效人数"],
              [[s, ss[s]["平均分"], f"{ss[s]['及格率']}%", ss[s]["最高"], ss[s]["最低"], ss[s]["人数"]]
               for s in subjects], widths=[3.4, 2.4, 2.4, 2.0, 2.0, 2.4])
    if CLASSONLY:
        para(f"{best} 是这次表现最亮的一科，及格率 {ss[best]['及格率']}%，平均 {_sc(best)}。", size=10)

# ---------------- 三、成绩分布 ----------------
if _MULTI:
    # 多场：这一章讲「这几次」的总分平均走势，折线图（2026-12-03 老大钦定）
    heading("这几次考试的总分平均走势")
    doc.add_picture(chart_total_trend(), width=Cm(16.0))
    _mx = max(_TREND, key=lambda t: t["总分平均"])
    _mn = min(_TREND, key=lambda t: t["总分平均"])
    para(f"{_NC}班级总分平均从 {_TREND[0]['总分平均']} 分走到 {_TREND[-1]['总分平均']} 分，"
         f"整体{_dir}（{_gap:+.1f} 分）；最高是{_mx['考试']}（{_mx['总分平均']} 分），"
         f"最低是{_mn['考试']}（{_mn['总分平均']} 分）。", size=10.5)
    if CLASSONLY:
        tip(f"{_NC}大家整体{'在往上走' if _gap >= 5 else ('有点回落，别急，一起找找原因' if _gap <= -5 else '很稳')}，"
            f"开学到现在总分平均涨了 {_gap:+.1f} 分，接着保持这个节奏。")
    else:
        _low_n = A.get("低分段人数", 0)
        _extra = []
        if _mn["考试"] != _TREND[-1]["考试"]:
            _extra.append(f"不过 {_mn['考试']} 掉到 {_mn['总分平均']} 分，"
                          f"那一场值得翻出来看看是卷子难还是状态松")
        if _low_n:
            _extra.append(f"另外有 {_low_n} 位同学这几次一直不到满分的 50%，建议单独约一下")
        tip(f"从 {_TREND[0]['考试']} 的 {_TREND[0]['总分平均']} 分到 {_TREND[-1]['考试']} 的 "
            f"{_TREND[-1]['总分平均']} 分，{_NC}整体{_dir}（{_gap:+.1f} 分）。"
            + ("；".join(_extra) + "。" if _extra else ""))
else:
    heading("成绩分布")
    doc.add_picture(chart_dist(), width=Cm(16.0))
    peak = max(A["dist"], key=lambda x: x["人数"])
    if CLASSONLY:
        tip(f"大多数同学集中在 {peak['区间']} 分段（{peak['人数']} 人），"
            f"这一段往前一步就能拉开；也有一部分同学这次没发挥好，我们一起拉一把。")
    else:
        # 按峰值所在分数档选组：<50% 低分段 / 50%–75% 中分段 / >75% 高分段
        def _ratio(rng):
            try:
                lo, hi = str(rng).split("-")
                return ((int(lo) + int(hi)) / 2) / (A.get("满分") or 1)
            except Exception:
                return 0.5

        r = _ratio(peak["区间"])
        _key = "低分段" if r < 0.5 else ("中分段" if r <= 0.75 else "高分段")
        _tpl = lang_lines("提示", _key)
        if _tpl:
            line = _tpl[n % len(_tpl)].format(区间=peak["区间"], 人数=peak["人数"])
        else:
            # 旧模板兼容：没有新分组时退回「峰值/落后」两套
            low_n = A.get("低分段人数", 0)
            peak_tpl = lang_lines("提示", "区间峰值")
            if low_n and A.get("低分段"):
                low_bucket = f'0-{int(A["满分"] * 0.5) - 1}'
                low_tpl = lang_lines("提示", "区间落后")
                if low_tpl:
                    line = low_tpl[n % len(low_tpl)].format(区间=low_bucket, 人数=low_n)
                else:
                    line = f"有 {low_n} 位同学不到满分的 50%，建议先个别聊一聊。"
            elif peak_tpl:
                line = peak_tpl[n % len(peak_tpl)].format(区间=peak["区间"], 人数=peak["人数"])
            else:
                line = f"多数同学集中在 {peak['区间']} 分段（{peak['人数']} 人），这段努努力就能补上。"
        tip(line)




# ---------------- 学生版：本次亮点 ----------------
if CLASSONLY:
    heading("本次亮点")
    # 各科及格率排名
    rank_pass = sorted(subjects, key=lambda s: -ss[s]["及格率"])
    # 相较首次的提升
    first_stats = A["exam_stats"][exams[0]]["科目"]
    gains = sorted(subjects, key=lambda s: -(ss[s]["平均分"] - first_stats[s]["平均分"]))
    top_gain = gains[0]
    g = ss[top_gain]["平均分"] - first_stats[top_gain]["平均分"]
    para(f"· {rank_pass[0]}：全班及格率 {ss[rank_pass[0]]['及格率']}%，是这次最稳的一科。", size=10.5)
    if g > 0:
        para(f"· {top_gain}：比第一次考试平均分提高了 {g:.1f} 分，说明这套方法对路。", size=10.5)
    best_pass_count = round(ss[rank_pass[0]]["及格率"] / 100 * meta["人数"])
    para(f"· {rank_pass[0]} 有 {best_pass_count} 人及格，接近全班——这是可以复制的经验，"
         f"其他科目照着这个节奏来。", size=10.5)
    para("（想更细地知道自己哪道题丢分，可以找老师单独看卷子。）", size=9, color=GRAY)

# ---------------- 学生版：本次优秀学生 ----------------
SUBJ_CAT = [
    (("高数", "数学", "物理", "化学", "程序设计", "计算机", "生物"), 0),   # 理科
    (("语文", "英语", "思政", "历史", "地理", "政治"), 1),                # 文科
    (("体育", "音乐", "美术", "劳动"), 2),                                # 体艺
]


def cat_of(sub):
    for keys, idx in SUBJ_CAT:
        if any(k in sub for k in keys):
            return idx
    return 3


# 奖项名：要有梗、要具象，按科目细分；同一奖项按运行次数轮换，别每次都用同一个
AWARD_TOTAL = ["科举状元", "本届学神", "文曲星下凡·班级限定版"]

AWARD_BY_SUBJECT = [
    # (科目关键词, 奖项池)
    (("高数", "数学"), ["数学界的高斯本人", "解题界的爱因斯坦", "函数图像的支配者"]),
    (("英语",), ["英语组的莎士比亚本人", "牛津词典成精", "长难句的克星"]),
    (("语文",), ["语文界的李白转世", "新华字典成精", "作文纸上的诗人"]),
    (("程序设计", "计算机", "编程"), ["代码世界的 0 号选手", "编译零错误の神", "程序员的浪漫本身"]),
    (("物理",), ["物理组的牛顿转世", "受力分析的人形标尺"]),
    (("化学",), ["化学界的门捷列夫", "元素周期表私藏者"]),
    (("生物",), ["生物课本活页本人", "细胞世界的导游"]),
    (("思政", "政治", "历史", "地理"), ["思政课的灵魂辩手", "时间线里的人形导航"]),
    (("体育",), ["体育界的六边形战士", "操场上的风之子", "奥运金牌预定选手"]),
    (("音乐",), ["五线谱上的自由灵魂"]),
    (("美术",), ["画纸上的调色盘成精"]),
]


def subject_award(sub, seed=0):
    """给某科目挑一个奖项名；没命中就按大类给个通用的"""
    for keys, pool in AWARD_BY_SUBJECT:
        if any(k in sub for k in keys):
            return pool[seed % len(pool)]
    c = cat_of(sub)
    fallback = {
        0: ["理科界的扫地僧", "公式世界的原住民"],
        1: ["文科界的扫地僧", "知识点的人形索引"],
        2: ["体艺界的天花板"],
    }.get(c, [f"{sub}领域的天花板"])
    return fallback[seed % len(fallback)]


def _award_line(award, name, line, idx):
    """奖项在前、夸夸台词在后：一行小标题 + 一行台词"""
    para(f"· {award} · {name}", size=10.5, bold=True, color=NAVY, space_before=6)
    para(f"　{line}", size=10.5, space_before=1)


if CLASSONLY:
    heading("本次优秀学生")
    _nrun = max(run_count(), 1)     # 学生版没有 n（那是老师版问候语用的），单独取一次
    top1 = A.get("总分第一") or (A["students"][0]["姓名"] if A["students"] else "")
    praised = {top1}          # 已经点过名的人，后面不再重复夸同一句
    t = persona(PERSONA, "rank_top", variant=0, name=top1)
    if t:
        _award_line(AWARD_TOTAL[_nrun % len(AWARD_TOTAL)], top1, t, 0)
    for item in A.get("单科第一", []):
        if item["姓名"] == top1:      # 总第一已单独表扬，单科让给别人
            continue
        t = persona(PERSONA, "subject_top", variant=cat_of(item["科目"]),
                    name=item["姓名"], subject=item["科目"])
        if t:
            aw = subject_award(item["科目"], _nrun + cat_of(item["科目"]))
            _award_line(aw, item["姓名"], t, 0)
            praised.add(item["姓名"])
    for i, s2 in enumerate([x for x in A.get("稳健", []) if x["姓名"] not in praised][:2]):
        t = persona(PERSONA, "steady", variant=i, name=s2["姓名"])
        if t:
            _award_line("雷打不动的定海神针", s2["姓名"], t, i)




# ---------------- 进步之星（仅学生版；老师版首页已点名） ----------------
if CLASSONLY:
    heading("进步之星")
    if A["improved"][:3]:
        for i, x in enumerate(A["improved"][:3]):
            para("· " + persona(PERSONA, "improved", variant=i, name=x["姓名"], delta=x["变化"],
                                 subject=x.get("提分科目", "")), size=11, space_before=2)
    else:
        para("· 这次只有一场考试，还看不出谁在往上走。等下一次考完，小助手就能找出进步最快的几位啦。",
             size=10.5, space_before=2)

# ---------------- 给老师的几句话（仅老师版） ----------------
if not CLASSONLY:
    heading("写在最后 · 给老师的几句话")
    avg_down = prev_avg is not None and ls["总分平均"] < prev_avg
    for line in care_lines(avg_down=avg_down, seed=n):
        para(line, size=10.5, space_before=2)

# ---------------- 培优补差建议（规则生成；老师版可用大模型润色，学生版纯规则） ----------------
heading("小助手想对大家说" if CLASSONLY else "培优补差建议")

_ai_lines, _ai_state = None, ""
if not CLASSONLY:
    try:
        import ai_suggest
        _ai_lines, _ai_state = ai_suggest.ai_suggestions(A)
    except Exception as _e:
        _ai_state = f"模块异常：{_e}"

if _ai_lines:
    para("（下面这几条由模型根据统计数字撰写，数字全部来自本地计算；请老师过一眼再采用。）",
         size=9, color=GRAY, space_after=4)
    for i, line in enumerate(_ai_lines, 1):
        mark = "①②③④⑤"[i - 1] if i <= 5 else str(i)
        para(f"{mark} {line}", size=10.5, space_before=4)
    _sugg = []
else:
    _sugg = []

if CLASSONLY:
    # ---- 学生版：温和指出弱项 + 理解 + 鼓励，全程面向学生 ----
    _when = "这几次" if _MULTI else "这次"
    _weak = sorted(subjects, key=lambda s: (ss[s]["及格率"], ss[s]["平均分"]))
    # 「吃力」= 及格率不到 70%，或者平均分只到该科最高分的四分之三（不写死满分，避免非百分制误判）
    _weak = [s for s in _weak
             if ss[s]["及格率"] < 70 or ss[s]["平均分"] / max(ss[s]["最高"], 1) < 0.75]

    _move = ("在往上走" if _gap >= 5 else ("有点回落，别急" if _gap <= -5 else "挺稳")) if _MULTI else "挺稳"
    para(f"先说一句：{_when}考试，大家{_move}，能看出来平时都是有在认真学的，这份努力小助手都看见啦。",
         size=10.5, space_before=4)

    if _weak:
        for s in _weak[:2]:
            para(f"· {s} 这一科，{_when}稍微有点吃力（平均 {_sc(s)}，及格率 {ss[s]['及格率']}%）。",
                 size=10.5, space_before=6)
        para(f"　同学们可以自查一下：是学习方式还不太顺手，还是某几块知识点没太弄清楚？"
             f"有疑问随时找科任老师聊聊，老师最喜欢主动问问题的同学啦。", size=10.5, space_before=1)
        para(f"　发现自己哪里没搞懂，就是进步的开始。慢慢来，一步一步补，肯定能追上来。",
             size=10.5, space_before=1)
    else:
        para(f"· {_when}各科表现都不错，{best} 尤其亮眼（平均 {_sc(best)}，及格率 {ss[best]['及格率']}%）。",
             size=10.5, space_before=6)
        para("　基本的都掌握了，有能力的同学可以努力尝试进军压轴题哦。当然，大家已经很棒了！"
             "建议老师可以给大家一些小奖励哦。", size=10.5, space_before=1)

    if _MULTI and _gap >= 5:
        para(f"　{_when}班级总分平均一共涨了 {_gap:.1f} 分，这个势头很值得骄傲。", size=10.5, space_before=6)
    elif _MULTI and _gap <= -5:
        para(f"　{_when}总分平均有 {abs(_gap):.1f} 分的回落，谁都会有状态不好的时候，别先怀疑自己。",
             size=10.5, space_before=6)

    if meta["缺考记录数"]:
        para(f"　另外提醒一下：{meta['缺考记录数']} 条缺考记录里有你吗？"
             f"如果是有事没能参加，记得找老师确认要不要补考哦。", size=10.5, space_before=6)

    para("大家加油呀，小助手会陪着大家一起加油的！", size=11, bold=True, color=NAVY, space_before=10)
    _ai_lines = None
else:
    # ① 低分段：比加练更该先谈
    low_n = A.get("低分段人数", 0)
    if low_n:
        _sugg.append(f"有 {low_n} 位同学总分不到满分的 50%，建议优先安排一次单独沟通，"
                     f"先弄清楚是没跟上还是状态问题，再决定补什么。")

    # ② 最弱科目
    if ss[worst]["及格率"] < 70:
        _sugg.append(f"{worst} 的及格率是 {ss[worst]['及格率']}%、平均 {_sc(worst)}，"
                     f"建议下次课用 10 分钟重讲基础题，先把及格线以上的人拉稳。")
    else:
        _sugg.append(f"各科及格率都在 70% 以上，{worst} 相对偏弱（{ss[worst]['及格率']}%），"
                     f"可以给它加一轮针对性练习。")

    # ③ 趋势
    if A.get("趋势结论"):
        _sugg.append(A["趋势结论"] +
                     (f" 建议把这{_N}场的卷面难度一起看，别只盯着分数涨跌。"
                      if _MULTI else " 建议结合这两次的卷面难度一起看，别只看分数涨跌。"))

    # ④ 缺考
    if meta["缺考记录数"]:
        _sugg.append(f"本次有 {meta['缺考记录数']} 条缺考记录，建议核对是否需要补考或计入平时分。")

    if not _ai_lines:
        for i, line in enumerate(_sugg, 1):
            mark = "①②③④⑤"[i-1] if i <= 5 else str(i)
            para(f"{mark} {line}", size=10.5, space_before=4)

# ---------------- 附表（仅老师版） ----------------
if not CLASSONLY:
    heading("附表（需要核对时再翻）")

    def subhead(t):
        para(t, size=11, bold=True, color=NAVY, space_before=10, space_after=3)

    # ---------------- 附表内容：对比模式只给缺考，完整模式给全量 ----------------
    if COMPARE_ONLY:
        para("（对比模式：只呈现整体走势与各科变化，不列个人排名。）", size=9.5, color=GRAY)
        subhead("缺考名单（请老师确认）")
        if A["missing"]:
            table(["考试", "姓名", "科目"], [[m["考试"], m["姓名"], m["科目"]] for m in A["missing"]],
                  widths=[5.0, 4.0, 5.0])
        else:
            para("本次无缺考记录。")
    else:
        _single = len(meta.get("考试") or []) < 2
        subhead("总分排名与升降（每次考试的分数都列出来，升降是跟上一场比）" if not _single
                else "总分排名（完整各科分数见名册，此处只列总分）")
        rows = []
        single = _single      # 单场没有「较上次」可言
        exam_list = list(meta.get("考试") or [])
        if single:
            for st in A["students"]:
                rows.append([st["名次"], st["姓名"], st["总分"]])
            table(["名次", "姓名", "总分"], rows, widths=[2.4, 6.4, 4.4], font_size=9)
        else:
            # 多场：每场一列，最后一列是「较上次」名次升降
            for st in A["students"]:
                each = st.get("各场总分") or {}
                up = st.get("较上次")
                if up is None:
                    tag = "—"
                elif up > 0:
                    tag = f"↑{up}"
                elif up < 0:
                    tag = f"↓{-up}"
                else:
                    tag = "—"
                rows.append([st["名次"], st["姓名"]]
                            + [("" if each.get(e) is None else f"{each[e]:g}") for e in exam_list]
                            + [tag])
            n_e = len(exam_list)
            # 姓名要窄一点，各场分数等分剩下的宽度
            name_w = 3.6 if n_e >= 4 else 4.2
            each_w = round((16.0 - 1.7 - name_w - 2.0) / max(n_e, 1), 2)
            table(["名次", "姓名"] + exam_list + ["较上次"],
                  rows, widths=[1.7, name_w] + [each_w] * n_e + [2.0], font_size=8.5)

        subhead("偏科提醒")
        if A["weak"]:
            table(["姓名", "明显强项", "总名次", "单科名次", "差距"],
                  [[w["姓名"], w["强项"], w["总名次"], w["单科名次"], f"+{w['差距']}"] for w in A["weak"]],
                  widths=[3.0, 3.4, 2.6, 3.0, 2.4])
        else:
            para("本次没有明显的单科偏科现象。")

        subhead("缺考名单（请老师确认）")
        if A["missing"]:
            show = A["missing"][:20]
            table(["考试", "姓名", "科目"], [[m["考试"], m["姓名"], m["科目"]] for m in show],
                  widths=[5.0, 4.0, 5.0])
            if len(A["missing"]) > len(show):
                para(f"另有 {len(A['missing']) - len(show)} 条，完整名单见 输出/缺考名单.csv。",
                     size=9, color=GRAY, space_before=2)
        else:
            para("本次无缺考记录。")

# Word 规定表格后面必须有段落，默认会给一整行高，容易多出空白页
_tail = doc.add_paragraph()
_tail.paragraph_format.space_before = Pt(0)
_tail.paragraph_format.space_after = Pt(0)
_tail_run = _tail.add_run("")
_tail_run.font.size = Pt(1)

# Word 规定表格后必须有段落，默认行距会撑出一整页空白：用 1 磅 + 精确行距
_tail = doc.add_paragraph()
_tail.paragraph_format.space_before = Pt(0)
_tail.paragraph_format.space_after = Pt(0)
try:
    from docx.oxml import OxmlElement as _OE2
    _pPr = _tail._p.get_or_add_pPr()
    _sp = _pPr.find(qn("w:spacing"))
    if _sp is None:
        _sp = _OE2("w:spacing")
        _pPr.append(_sp)
    _sp.set(qn("w:line"), "20")          # 20 twips = 1 磅
    _sp.set(qn("w:lineRule"), "exact")
except Exception:
    pass
_tail_run = _tail.add_run("")
_tail_run.font.size = Pt(1)

if A.get("missing"):
    try:
        import csv as _csv
        os.makedirs("输出", exist_ok=True)
        with open("输出/缺考名单.csv", "w", newline="", encoding="utf-8-sig") as _f:
            _w = _csv.writer(_f)
            _w.writerow(["考试", "姓名", "科目"])
            for m in A["missing"]:
                _w.writerow([m["考试"], m["姓名"], m["科目"]])
    except Exception:
        pass

os.makedirs(os.path.dirname(DST) or ".", exist_ok=True)


def _save_safe(doc, path):
    """目标文件被 Word / WPS 打开时 doc.save 会 PermissionError。
    这时先试着删掉旧文件再写；删不掉就另存为「（1）」，保证整个流程不中断。"""
    try:
        doc.save(path)
        return path
    except PermissionError:
        try:
            os.remove(path)
            doc.save(path)
            return path
        except OSError:
            pass
        base, ext = os.path.splitext(path)
        for i in range(1, 20):
            alt = f"{base}（{i}）{ext}"
            try:
                doc.save(alt)
                print(f"⚠️  {os.path.basename(path)} 正被其他程序打开，"
                      f"本次已另存为 {os.path.basename(alt)}")
                return alt
            except PermissionError:
                continue
        raise


DST = _save_safe(doc, DST)


def _clean_theme(path):
    """docx 主题里带着 Courier / MS 明朝 等字体，换台电脑会提示“字体缺失”。
    这里把它们统一换成微软雅黑，并去掉按语言指定的日文字体。"""
    import re
    import shutil
    import zipfile
    tmp = path + ".tmp"
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename.startswith("word/theme/") and item.filename.endswith(".xml"):
                t = data.decode("utf-8")
                t = re.sub(r'<a:font script="[^"]*" typeface="[^"]*"/>', "", t)
                t = re.sub(r'<a:latin typeface="[^"]*"/>', '<a:latin typeface="微软雅黑"/>', t)
                t = re.sub(r'<a:ea typeface="[^"]*"/>', '<a:ea typeface="微软雅黑"/>', t)
                data = t.encode("utf-8")
            zout.writestr(item, data)
    shutil.move(tmp, path)


try:
    _clean_theme(DST)
except Exception as e:
    print("（主题字体清理跳过：%s）" % e)

print("Word ->", DST, "| 受众:", AUDIENCE, "| 人设:", PERSONA, "| 字体:", FONT)
