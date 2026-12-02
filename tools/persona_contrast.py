"""人设对照单页：同一份数据，5 种人设各写一遍（给用户挑语气用）
用法：python3 persona_contrast.py
"""
import json
import os as _os
import sys as _sys

_sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

from personas import PERSONAS, is_class_safe, render

A = json.load(open("输出/analysis.json", encoding="utf-8"))
meta = A["meta"]
exam = meta["考试"][-1]
ls = A["exam_stats"][exam]
ss = ls["科目"]
best = max(ss, key=lambda s: ss[s]["平均分"])
worst = min(ss, key=lambda s: ss[s]["平均分"])
top = A["improved"][0]
mid = A["improved"][1] if len(A["improved"]) > 1 else top
down = A["declined"][0] if A["declined"] else {"姓名": "某同学", "变化": -5}

doc = Document()
sec = doc.sections[0]
sec.left_margin = sec.right_margin = Cm(1.8)
n = doc.styles["Normal"]
n.font.name = "微软雅黑"
n.font.size = Pt(10)
n.element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")

p = doc.add_paragraph()
r = p.add_run("人设对照单 · 同一份数据，五种说法")
r.bold = True
r.font.size = Pt(18)
r.font.color.rgb = RGBColor.from_string("1F3864")
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
para = doc.add_paragraph()
rr = para.add_run(f"{meta['班级']} · {exam}　（评语全部 ≤40 字，可塞进模板文本框）")
rr.font.size = Pt(9)
rr.font.color.rgb = RGBColor.from_string("595959")
para.alignment = WD_ALIGN_PARAGRAPH.CENTER

t = doc.add_table(rows=1, cols=5)
t.style = "Table Grid"
t.alignment = WD_TABLE_ALIGNMENT.CENTER
heads = ["人设", "班级总评", "进步之星①", "进步之星②", "待关注（仅老师）"]
for i, h in enumerate(heads):
    c = t.rows[0].cells[i]
    c.text = ""
    run = c.paragraphs[0].add_run(h)
    run.bold = True
    run.font.size = Pt(9)
    run.font.color.rgb = RGBColor.from_string("FFFFFF")
    tcPr = c._tc.get_or_add_tcPr()
    el = OxmlElement("w:shd")
    el.set(qn("w:fill"), "1F3864")
    tcPr.append(el)

for key, cfg in PERSONAS.items():
    cells = t.add_row().cells
    cells[0].text = ""
    r0 = cells[0].paragraphs[0].add_run(f"{cfg['emoji']} {cfg['name']}")
    r0.bold = True
    r0.font.size = Pt(9)
    tag = cells[0].paragraphs[0].add_run("\n可进班级群" if is_class_safe(key) else "\n仅老师私看")
    tag.font.size = Pt(7)
    tag.font.color.rgb = RGBColor.from_string("2E7D32" if is_class_safe(key) else "C00000")
    texts = [
        render(key, "summary", best=best, worst=worst),
        render(key, "improved", variant=0, name=top["姓名"], delta=top["变化"]),
        render(key, "improved", variant=1, name=mid["姓名"], delta=mid["变化"]),
        render(key, "watch", name=down["姓名"], delta=down["变化"]),
    ]
    for i, txt in enumerate(texts, start=1):
        c = cells[i]
        c.text = ""
        rr2 = c.paragraphs[0].add_run(txt)
        rr2.font.size = Pt(9)

for row in t.rows:
    row.cells[0].width = Cm(2.6)
    for i in range(1, 5):
        row.cells[i].width = Cm(3.6)

note = doc.add_paragraph()
nr = note.add_run("说明：foreman（包工头）只给老师看，发班级群会被架构层拦掉；班主任风已删除。")
nr.font.size = Pt(8)
nr.font.color.rgb = RGBColor.from_string("C00000")

doc.save("输出/人设对照单.docx")
print("已生成 输出/人设对照单.docx")
