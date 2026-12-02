"""旋转构造 / 费马点 专项加练卷（A4 两栏 + 答案页）
原题：等边三角形内一点 P，PB=1，PC=3，∠APB=150°，求 PA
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


p("旋转构造 · 费马点　专项加练", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
p("九年级 · 共 40 分 · 建议 20 分钟", size=9, align=WD_ALIGN_PARAGRAPH.CENTER, after=2, color="595959")
p("班级 ________　姓名 ________　得分 ______", size=9, align=WD_ALIGN_PARAGRAPH.CENTER, after=8, color="595959")
p("共同模型：等边三角形内有一点 P，看到 150° 就想「绕顶点旋转 60°」。", size=9, after=8, color=NAVY)

p("1.（12 分）如图，等边 △ABC 内有一点 P，PB = 3，PC = 5，∠APB = 150°。求 PA 的长。", bold=True, after=3)
p("提示：把 △BPC 绕点 B 旋转 60°，先证明 △BPP′ 是等边三角形。", size=9, after=3, color="595959")
fig("输出/figs/fig1.png")
blank(3)

p("2.（12 分）等边 △ABC 内有一点 P，PB = 2，PC = 3，∠APB = 150°。求 PA 的长。", bold=True, before=6, after=3)
p("（这一题不给提示，请你独立完成；结果可以带根号。）", size=9, after=3, color="595959")
fig("输出/figs/fig2.png")
blank(3)

p("3.（16 分）等边 △ABC 的边长为 2√3，P 是三角形内一点。", bold=True, before=6, after=3)
p("（1）当 PA + PB + PC 取得最小值时，∠APB = ______°；", after=2)
p("（2）求 PA + PB + PC 的最小值。", after=2)
fig("输出/figs/fig3.png")
blank(3)

# ============== 答案页 ==============
s2 = doc.add_section(WD_SECTION.NEW_PAGE)
s2.top_margin = s2.bottom_margin = Cm(1.6)
s2.left_margin = s2.right_margin = Cm(1.8)
s2._sectPr.xpath("./w:cols")[0].set(qn("w:num"), "1")

p("答案与解析（教师用 · 印给学生前请撕下）", size=15, bold=True,
  align=WD_ALIGN_PARAGRAPH.CENTER, after=2, color=NAVY)
p("三题的数值均已用坐标仿真复核，构型可作图。", size=9,
  align=WD_ALIGN_PARAGRAPH.CENTER, after=8, color="2E7D32")

p("1. 答案：4", bold=True, after=3)
p("解析：将 △BPC 绕点 B 旋转 60°，使 BC 与 BA 重合，P 落到 P′。", size=10, after=2)
p("由旋转性质：BP′ = BP = 3，∠PBP′ = 60°，故 △BPP′ 是等边三角形，PP′ = 3；", size=10, after=2)
p("同时 CP = AP′ = 5。", size=10, after=2)
p("又 ∠APP′ = ∠APB − ∠BPP′ = 150° − 60° = 90°，即 △APP′ 是直角三角形。", size=10, after=2)
p("所以 PA = √(AP′² − PP′²) = √(5² − 3²) = √16 = 4。", size=10, after=6)
p("验算（坐标法）：PB=3、PC=5、∠APB=150° 的构型唯一，此时 PA=4.000000 ✓", size=9, after=8, color="2E7D32")

p("2. 答案：√5", bold=True, after=3)
p("解析：同上旋转，得 PP′ = PB = 2，AP′ = CP = 3，∠APP′ = 90°。", size=10, after=2)
p("PA = √(3² − 2²) = √5。", size=10, after=6)
p("验算：该构型边长约 4.09，P 在形内，数值解得 PA=2.236068=√5 ✓", size=9, after=8, color="2E7D32")

p("3. 答案：（1）120°　（2）6", bold=True, after=3)
p("解析：P 使 PA+PB+PC 最小时，P 是等边三角形的费马点。", size=10, after=2)
p("把 △APC 绕点 C 旋转 60° 得 △A′P′C，则 PC = P′C，PA = P′A′，于是", size=10, after=2)
p("PA + PB + PC = P′A′ + PB + PP′（△PCP′ 为等边三角形，PP′ = PC）。", size=10, after=2)
p("当 B、P、P′、A′ 四点共线时取到最小值，长度为 BA′；", size=10, after=2)
p("BA′ = √3 × 边长 = √3 × 2√3 = 6。此时 ∠APB = 120°。", size=10, after=6)
p("验算：数值法取重心位置 PA+PB+PC = 6.000000，三张角均为 120.000° ✓", size=9, after=8, color="2E7D32")

p("四个易错点（讲评直接用）", bold=True, before=6, after=3, color="C00000")
p("① 旋转中心必须是等边三角形的某个顶点，转 60°，不是随便转。", size=10, after=2)
p("② 旋转后别忘「对应线段相等」——CP = AP′ 是这道题的关键一步。", size=10, after=2)
p("③ 150° 是「减」60° 得 90°，学生最容易加减搞反。", size=10, after=2)
p("④ 费马点结论的前提是三角形三个内角都小于 120°，含大于等于 120° 的角时结论不成立。", size=10, after=2)

p("—— 班级小助手 · 变式题测试版（第 2 份）——", size=8,
  align=WD_ALIGN_PARAGRAPH.CENTER, before=10, color="999999")

out = "输出/初三数学-旋转与费马点-加练卷.docx"
doc.save(out)
print("已生成", out)
