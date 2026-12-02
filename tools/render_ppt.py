"""用「潮流风」PPT 模板生成上课版报告（占位符替换 + 图表插图）

用法：python3 render_ppt.py [analysis.json] [输出pptx]
模板：模板/潮流风模板.pptx（需自行放入，仓库里不含该文件，版权原因）
"""
import copy
import json
import os
import sys

from pptx import Presentation
from pptx.util import Emu

SRC = sys.argv[1] if len(sys.argv) > 1 else "输出/analysis.json"
DST = sys.argv[2] if len(sys.argv) > 2 else "输出/班级报告-潮流风.pptx"
TPL = "模板/潮流风模板.pptx"
CHART = "输出/charts/subjects.png"

A = json.load(open(SRC, encoding="utf-8"))
meta, exams = A["meta"], A["meta"]["考试"]
last = exams[-1]
ls = A["exam_stats"][last]
ss = ls["科目"]
best = max(ss, key=lambda s: ss[s]["平均分"])
worst = min(ss, key=lambda s: ss[s]["平均分"])

prs = Presentation(TPL)

# ---------- 只留 7 页：封面/目录/概况/各科/进步/关键数字/结尾 ----------
KEEP = [0, 1, 5, 8, 9, 18, 19]
kept = [prs.slides[i] for i in KEEP]
xml_slides = prs.slides._sldIdLst
sld_list = list(xml_slides)
for i in range(len(sld_list) - 1, -1, -1):
    if i not in KEEP:
        rId = sld_list[i].get(
            "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        prs.part.drop_rel(rId)
        xml_slides.remove(sld_list[i])

cover, toc, overview, subjects_pg, star_pg, metric_pg, end_pg = kept


def shapes_of(slide):
    return [sh for sh in slide.shapes]


def set_text(shape, text):
    """替换整段文字但保留第一个 run 的字体样式"""
    tf = shape.text_frame
    p = tf.paragraphs[0]
    if p.runs:
        p.runs[0].text = text
        for r in list(p.runs)[1:]:
            r._r.getparent().remove(r._r)
    else:
        p.add_run().text = text
    for extra in list(tf.paragraphs[1:]):
        extra._p.getparent().remove(extra._p)


def fill_placeholders(slide, texts):
    """把该页里含「请在此处添加具体内容」的文本框按顺序填掉；多出来的清空"""
    boxes = [sh for sh in shapes_of(slide)
             if sh.has_text_frame and "请在此处添加具体内容" in sh.text_frame.text]
    for i, box in enumerate(boxes):
        set_text(box, texts[i] if i < len(texts) else "")
    return len(boxes)


def replace_text(slide, old, new):
    hit = 0
    for sh in shapes_of(slide):
        if sh.has_text_frame and old in sh.text_frame.text:
            set_text(sh, sh.text_frame.text.replace(old, new).strip())
            hit += 1
    return hit


# ---------- 封面 ----------
replace_text(cover, "互联网行业项目汇报PPT", "班级学业分析报告")
fill_placeholders(cover, [f"{meta['班级']} · {A['对比区间']}"])
replace_text(cover, "汇报人：创客贴", "制作：班级小助手")
replace_text(cover, "2022.4.10", meta["生成"])

# ---------- 目录 ----------
for old, new in [("项目介绍", "统计概况"), ("项目作用", "各科表现")]:
    replace_text(toc, old, new)
fill_placeholders(toc, [
    "01 统计概况　02 各科表现　03 进步之星　04 学情建议",
])
# 目录页里第二、三个条目文字（项目背景/项目作用）
for old, new in [("项目背景", "进步之星")]:
    replace_text(toc, old, new)

# ---------- 概况 ----------
para1 = (f"本次 {last} 共 {meta['人数']} 人参加，总分平均 {ls['总分平均']} 分（满分 {meta['满分']}），"
         f"最高 {ls['总分最高']}、最低 {ls['总分最低']}。缺考记录 {meta['缺考记录数']} 条，已单独列出待确认。")
para2 = (f"{best} 表现最好，平均 {ss[best]['平均分']} 分、及格率 {ss[best]['及格率']}%；"
         f"{worst} 最需要补，平均 {ss[worst]['平均分']} 分、及格率 {ss[worst]['及格率']}%。")
fill_placeholders(overview, [para1, para2])
replace_text(overview, "项目概况", "统计概况")
replace_text(overview, "PROJECT  PLAN", "CLASS  REPORT")

# ---------- 各科表现（一个文本框换成图） ----------
boxes = [sh for sh in shapes_of(subjects_pg)
         if sh.has_text_frame and "请在此处添加具体内容" in sh.text_frame.text]
if boxes:
    target = boxes[0]
    left, top, width, height = target.left, target.top, target.width, target.height
    target._element.getparent().remove(target._element)
    if os.path.exists(CHART):
        subjects_pg.shapes.add_picture(CHART, left, top, width=width)
fill_placeholders(subjects_pg, [
    f"讲评重点：{worst}（平均 {ss[worst]['平均分']}，及格率 {ss[worst]['及格率']}%），"
    f"基础题优先补；{best} 可作示范。",
])
replace_text(subjects_pg, "团队分工", "各科表现")

# ---------- 进步之星（只表扬，不点名退步） ----------
stars = [f"{i+1}. {x['姓名']} ↑{x['变化']} 名"
         for i, x in enumerate(A["improved"][:3])]
fill_placeholders(star_pg, stars)
replace_text(star_pg, "团队分工", "进步之星")

# ---------- 关键数字 ----------
nums = [f"{meta['人数']}", f"{ls['总分平均']}", f"{ss[best]['及格率']}%", f"{len(A['improved'])}"]
placeholders = ["96%", "96%", "24%", "26%"]
for ph, val in zip(placeholders, nums):
    replace_text(metric_pg, ph, val)
fill_placeholders(metric_pg, [
    f"人数 {meta['人数']}｜总分平均 {ls['总分平均']}｜{best}及格率 {ss[best]['及格率']}%｜"
    f"进步 {len(A['improved'])} 人",
])
replace_text(metric_pg, "预估效果", "关键数字")

# ---------- 结尾 ----------
replace_text(end_pg, "谢谢您的观看", "本次分析结束")
replace_text(end_pg, "汇报人：创客贴", "班级小助手 · 数据本地处理")

os.makedirs(os.path.dirname(DST) or ".", exist_ok=True)
prs.save(DST)
print("PPT ->", DST, "| 页数", len(prs.slides.__iter__.__self__._sldIdLst))
