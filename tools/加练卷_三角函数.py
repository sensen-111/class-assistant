"""三角函数综合 专项加练卷（A4 两栏 + 答案页）
原题：初中数学九下《三角函数综合》篇 1
"""
import os

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "宋体"
NAVY = "1F3864"

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.top_margin = sec.bottom_margin = Cm(1.6)
sec.left_margin = sec.right_margin = Cm(1.5)
cols = sec._sectPr.xpath("./w:cols")[0]
cols.set(qn("w:num"), "2")
cols.set(qn("w:space"), "425")

n = doc.styles["Normal"]
n.font.name = FONT
n.font.size = Pt(10.5)
n.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
n.paragraph_format.line_spacing = 1.4


def p(text, size=10.5, bold=False, align=None, before=0, after=4, color=None):
    par = doc.add_paragraph()
    r = par.add_run(text)
    r.bold = bold
    r.font.size = Pt(size)
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    if align:
        par.alignment = align
    par.paragraph_format.space_before = Pt(before)
    par.paragraph_format.space_after = Pt(after)
    return par


def fig(path, width=6.4):
    par = doc.add_paragraph()
    par.alignment = WD_ALIGN_PARAGRAPH.CENTER
    par.paragraph_format.space_before = Pt(2)
    par.paragraph_format.space_after = Pt(2)
    par.add_run().add_picture(path, width=Cm(width))


def blank(lines=4):
    for _ in range(lines):
        doc.add_paragraph("＿" * 14)



p("三角函数综合 · 专项加练", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
p("九年级下 · 共 40 分 · 建议 15 分钟", size=9, align=WD_ALIGN_PARAGRAPH.CENTER, after=2, color="595959")
p("班级 ________　姓名 ________　得分 ______", size=9, align=WD_ALIGN_PARAGRAPH.CENTER, after=8, color="595959")
p("提示：sin²α + cos²α = 1；c² = a² + b² − 2ab·cosC；S = ½ab·sinC", size=9, after=8, color=NAVY)

p("1.（12 分）已知角 α 的终边经过点 P(−5, 12)。", bold=True, after=3)
p("（1）求 r（点 P 到原点的距离）；", after=2)
p("（2）求 sinα、cosα、tanα 的值。", after=2)
blank(5)

p("2.（12 分）已知 cosθ = −3/5，且 θ 是第三象限角。", bold=True, before=6, after=3)
p("（1）求 sinθ 的值；", after=2)
p("（2）求 tanθ 的值。", after=2)
blank(5)

p("3.（16 分）在 △ABC 中，a = 6，b = 8，∠C = 60°。", bold=True, before=6, after=3)
p("（1）用余弦定理求 c 的值；", after=2)
p("（2）求 △ABC 的面积。", after=2)
blank(7)

# ============== 答案页 ==============
s2 = doc.add_section(WD_SECTION.NEW_PAGE)
s2.top_margin = s2.bottom_margin = Cm(1.6)
s2.left_margin = s2.right_margin = Cm(1.8)
s2._sectPr.xpath("./w:cols")[0].set(qn("w:num"), "1")

p("答案与解析（教师用 · 印给学生前请撕下）", size=15, bold=True,
  align=WD_ALIGN_PARAGRAPH.CENTER, after=2, color=NAVY)
p("三题答案均已用符号计算复核。", size=9, align=WD_ALIGN_PARAGRAPH.CENTER, after=8, color="2E7D32")

p("1. 答案：（1）r = 13　（2）sinα = 12/13，cosα = −5/13，tanα = −12/5", bold=True, after=3)
p("解析：r = √[(−5)² + 12²] = √169 = 13。", size=10, after=2)
p("sinα = y/r = 12/13；cosα = x/r = −5/13；tanα = y/x = 12/(−5) = −12/5。", size=10, after=2)
p("注意：tanα 也可由 sinα ÷ cosα 得到，结果同为 −12/5，可用来自查。", size=9, after=8, color="2E7D32")

p("2. 答案：（1）sinθ = −4/5　（2）tanθ = 4/3", bold=True, after=3)
p("解析：sin²θ = 1 − cos²θ = 1 − 9/25 = 16/25，所以 sinθ = ±4/5。", size=10, after=2)
p("因为 θ 在第三象限，sinθ < 0，故 sinθ = −4/5。", size=10, after=2)
p("tanθ = sinθ ÷ cosθ = (−4/5) ÷ (−3/5) = 4/3。", size=10, after=2)
p("注意：第三象限 tan 为正，和答案 4/3 一致，可作为符号自查。", size=9, after=8, color="2E7D32")

p("3. 答案：（1）c = 2√13　（2）S = 12√3", bold=True, after=3)
p("解析：c² = a² + b² − 2ab·cosC = 36 + 64 − 2×6×8×(1/2) = 100 − 48 = 52。", size=10, after=2)
p("故 c = √52 = 2√13 ≈ 7.21。", size=10, after=2)
p("S = ½ab·sinC = ½×6×8×(√3/2) = 24×(√3/2) = 12√3 ≈ 20.78。", size=10, after=6)
p("验算：cosC = (a²+b²−c²)/(2ab) = (36+64−52)/96 = 0.5 ✓", size=9, after=8, color="2E7D32")

p("三个易错点（讲评直接用）", bold=True, before=6, after=3, color="C00000")
p("① 终边在第二象限时，x 取负、y 取正，tanα 是负数，学生常漏符号。", size=10, after=2)
p("② 由 cosθ 求 sinθ 时「±」要靠象限定，第三象限 sin 为负。", size=10, after=2)
p("③ 余弦定理里是 −2ab·cosC，符号丢了会算出 100 而不是 52。", size=10, after=2)

p("—— 班级小助手 · 变式题测试版（第 3 份）——", size=8,
  align=WD_ALIGN_PARAGRAPH.CENTER, before=10, color="999999")

out = "输出/初三数学-三角函数综合-加练卷.docx"
doc.save(out)
print("已生成", out)
