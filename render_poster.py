"""班级长图（Pillow 绘制，纯本地，无浏览器依赖）。默认只出家长群版，班会版已下线。

用法：python3 render_poster.py [analysis.json] [输出png]
产物：1080x1920 竖图，适合发班级群 / 做壁纸
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

import re

from personas import render as persona


def plain(text):
    """长图字体没有颜文字字形，过滤掉，避免出现方块"""
    return re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9，。！？、：；\s]", "", text).strip()

SRC = sys.argv[1] if len(sys.argv) > 1 else "输出/analysis.json"
DST = sys.argv[2] if len(sys.argv) > 2 else "输出/班级战报.png"
PERSONA = os.environ.get("PERSONA", "cute")
SCOPE = os.environ.get("POSTER_SCOPE", "class")  # class=班会用 / parents=家长群

A = json.load(open(SRC, encoding="utf-8"))
meta = A["meta"]
exams = meta["考试"]
last = exams[-1]
first = exams[0]
ls = A["exam_stats"][last]
ss = ls["科目"]
best = max(ss, key=lambda s: ss[s]["平均分"])
worst = min(ss, key=lambda s: ss[s]["平均分"])

FONT_PATHS = [
    "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simsun.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/system/fonts/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]
FP = next((p for p in FONT_PATHS if os.path.exists(p)), None)
if not FP:
    raise SystemExit("找不到中文字体：请确认 C:/Windows/Fonts/msyh.ttc 存在")


def F(size):
    return ImageFont.truetype(FP, size)


W, H = 1080, 1920
img = Image.new("RGB", (W, H), (13, 17, 38))
d = ImageDraw.Draw(img)

# ---------- 渐变背景 ----------
top_c, bot_c = (28, 33, 74), (8, 10, 22)
for y in range(H):
    t = y / H
    d.line([(0, y), (W, y)], fill=tuple(
        int(top_c[i] + (bot_c[i] - top_c[i]) * t) for i in range(3)))

# 光斑
overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
od = ImageDraw.Draw(overlay)
od.ellipse([150 - 340, 220 - 340, 150 + 340, 220 + 340], fill=(64, 92, 220, 38))
od.ellipse([940 - 300, 700 - 300, 940 + 300, 700 + 300], fill=(150, 70, 210, 34))
img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")
d = ImageDraw.Draw(img)

ACCENT = (255, 214, 102)
CYAN = (120, 210, 255)
WHITE = (255, 255, 255)
SUB = (168, 178, 210)


def center(text, y, size, color=WHITE, bold=False):
    f = F(size)
    bbox = d.textbbox((0, 0), text, font=f)
    d.text(((W - (bbox[2] - bbox[0])) / 2, y), text, font=f, fill=color)


# ---------- 头部 ----------
d.rounded_rectangle([64, 84, 64 + 168, 84 + 52], radius=26, fill=(255, 255, 255, 26))
d.text((88, 96), "班级战报" if SCOPE != "parents" else "班级简报", font=F(26), fill=CYAN)
center(meta["班级"], 190, 62)
def _cover_sub():
    tail = " · " + ("学期数据分析" if SCOPE != "parents" else "班级学习情况")
    if len(exams) <= 1:
        return f"{last}" + tail
    if len(exams) <= 4:
        return " › ".join(exams) + tail          # 四场以内直接把场次列全
    return f"{first} › {last}（共 {len(exams)} 场）" + tail


_sub = _cover_sub()
_fs = 34
while _fs > 20 and d.textbbox((0, 0), _sub, font=F(_fs))[2] > W - 120:
    _fs -= 2                                      # 太长就缩字号，别出画面
center(_sub, 274, _fs, SUB)

# 分隔线
d.line([(64, 340), (W - 64, 340)], fill=(255, 255, 255, 40), width=2)

# ---------- 三个大数字 ----------
cards = [(f"{meta['人数']}", "参考人数"), (f"{ls['总分平均']}", "总分平均"),
         (f"{ls['总分最高']}", "班级最高")]
cw, gap = 300, 30
x0 = (W - (cw * 3 + gap * 2)) / 2
for i, (val, label) in enumerate(cards):
    x = x0 + i * (cw + gap)
    d.rounded_rectangle([x, 380, x + cw, 580], radius=28, fill=(255, 255, 255, 16))
    f = F(66)
    bbox = d.textbbox((0, 0), val, font=f)
    d.text((x + (cw - (bbox[2] - bbox[0])) / 2, 408), val, font=f, fill=ACCENT)
    f2 = F(26)
    b2 = d.textbbox((0, 0), label, font=f2)
    d.text((x + (cw - (b2[2] - b2[0])) / 2, 512), label, font=f2, fill=SUB)

# ---------- 各科表现 ----------
d.text((64, 640), "各科表现", font=F(34), fill=WHITE)
y = 706
max_avg = max(v["平均分"] for v in ss.values()) or 1
for s, v in ss.items():
    d.text((64, y), s, font=F(28), fill=SUB)
    bar_x, bar_w = 250, 560
    d.rounded_rectangle([bar_x, y + 6, bar_x + bar_w, y + 30], radius=12, fill=(255, 255, 255, 22))
    fill_w = int(bar_w * min(1.0, v["平均分"] / (v.get("满分") or 100)))
    d.rounded_rectangle([bar_x, y + 6, bar_x + fill_w, y + 30], radius=12, fill=(90, 160, 255))
    d.text((bar_x + bar_w + 16, y), f"{v['平均分']}", font=F(28), fill=WHITE)
    d.text((bar_x + bar_w + 16, y + 38), f"及格 {v['及格率']}%", font=F(18), fill=SUB)
    y += 62

# 及格线
lx = 250 + int(560 * 0.6)
d.line([(lx, 700), (lx, y - 10)], fill=(255, 120, 120, 160), width=2)

# ---------- 进步之星（班会版）/ 班级温度（家长群版） ----------
yy = y + 84
if SCOPE == "parents":
    d.text((64, y + 20), "班级温度", font=F(34), fill=WHITE)
    tips = [
        "本次考试全班平均分 " + str(ls["总分平均"]) + " 分，整体稳定。",
        "最强科目：" + best + "，及格率达到 " + str(ss[best]["及格率"]) + "%。",
        "需要加强：" + worst + "，我们会安排针对性练习。",
        "感谢各位家长配合，孩子最近的作业提交情况明显好转。",
    ]
    for line in tips:
        d.rounded_rectangle([64, yy, W - 64, yy + 76], radius=22, fill=(255, 255, 255, 14))
        d.ellipse([92, yy + 26, 116, yy + 50], fill=(255, 214, 102))
        d.text((136, yy + 24), line, font=F(24), fill=(226, 232, 250))
        yy += 92
else:
    d.text((64, y + 20), "进步之星", font=F(34), fill=WHITE)
    for i, x in enumerate(A["improved"][:3]):
        d.rounded_rectangle([64, yy, W - 64, yy + 108], radius=24, fill=(255, 255, 255, 14))
        d.ellipse([92, yy + 24, 152, yy + 84], fill=(255, 214, 102))
        num = str(i + 1)
        b = d.textbbox((0, 0), num, font=F(34))
        d.text((122 - (b[2] - b[0]) / 2, yy + 32), num, font=F(34), fill=(20, 24, 48))
        d.text((176, yy + 22), f"{x['姓名']}  ↑{x['变化']} 名", font=F(34), fill=WHITE)
        tip = plain(persona(PERSONA, "improved", variant=i, name=x["姓名"], delta=x["变化"]))
        if len(tip) > 30:
            tip = tip[:29] + "…"
        d.text((176, yy + 70), tip, font=F(20), fill=SUB)
        yy += 124

# ---------- 学期走势 ----------
ty = yy + 60
d.text((64, ty), "本学期走势", font=F(34), fill=WHITE)
trend = [(e, A["exam_stats"][e]["总分平均"]) for e in exams]
if len(trend) > 1:
    # 均分画布宽度并留边距：以前是 200 + i*300，4 个点时最后一个落在 x=1100（画布只有 1080）
    left, right = 150, W - 150
    step = (right - left) / (len(trend) - 1)
    xs = [left + i * step for i in range(len(trend))]
    lo = min(v for _, v in trend) - 6
    hi = max(v for _, v in trend) + 6
    for i in range(len(trend) - 1):
        y1 = ty + 150 - (trend[i][1] - lo) / (hi - lo) * 90
        y2 = ty + 150 - (trend[i + 1][1] - lo) / (hi - lo) * 90
        d.line([(xs[i], y1), (xs[i + 1], y2)], fill=CYAN, width=6)
    for i, (name, v) in enumerate(trend):
        yv = ty + 150 - (v - lo) / (hi - lo) * 90
        d.ellipse([xs[i] - 12, yv - 12, xs[i] + 12, yv + 12], fill=ACCENT)
        b = d.textbbox((0, 0), f"{v}", font=F(24))
        d.text((xs[i] - (b[2] - b[0]) / 2, yv - 52), f"{v}", font=F(24), fill=WHITE)
        fs = 18
        while fs > 12 and d.textbbox((0, 0), name, font=F(fs))[2] > step - 8:
            fs -= 2                      # 名字太长就缩字号，别压到相邻标签
        b2 = d.textbbox((0, 0), name, font=F(fs))
        d.text((xs[i] - (b2[2] - b2[0]) / 2, ty + 176), name, font=F(fs), fill=SUB)

# ---------- 底部 ----------
d.line([(64, H - 150), (W - 64, H - 150)], fill=(255, 255, 255, 34), width=2)
footer = f"最强科目：{best}（及格率 {ss[best]['及格率']}%）"
center(footer, H - 128, 26, (200, 210, 235))
center(f"班级小助手 · 本图由本地数据生成 · {meta['生成']}", H - 84, 20, SUB)

os.makedirs(os.path.dirname(DST) or ".", exist_ok=True)
img.save(DST, quality=95)
print("战报长图 ->", DST, f"({img.width}x{img.height})")
