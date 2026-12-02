"""生成「化学式计算」专项加练卷（A4 两栏 + 答案页）
用法：python3 加练卷_化学式.py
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

# 两栏
cols = sec._sectPr.xpath("./w:cols")[0]
cols.set(qn("w:num"), "2")
cols.set(qn("w:space"), "425")

n = doc.styles["Normal"]
n.font.name = FONT
n.font.size = Pt(10.5)
n.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
n.paragraph_format.line_spacing = 1.4


def p(text, size=10.5, bold=False, align=None, before=0, after=4, color=None, indent=0):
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
    if indent:
        par.paragraph_format.left_indent = Cm(indent)
    return par


def blank(lines=3):
    for _ in range(lines):
        doc.add_paragraph("＿" * 14)


# ================= 第一页：试卷 =================
p("化学式计算 · 专项加练（基础）", size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
p("九年级 · 元素质量分数 / 化学式互推 · 时间 15 分钟 · 满分 30 分",
  size=9, align=WD_ALIGN_PARAGRAPH.CENTER, after=2, color="595959")
p("班级 ________　姓名 ________　得分 ______", size=9,
  align=WD_ALIGN_PARAGRAPH.CENTER, after=8, color="595959")

p("提示：相对原子质量 H-1　C-12　N-14　O-16　Ca-40", size=9, after=6, color=NAVY)

# 第1题
p("1.（10 分）硝酸铵（NH₄NO₃）是常见的氮肥。", bold=True, after=3)
p("（1）它的相对分子质量是 ________。", after=2)
p("（2）其中氮元素的质量分数是 ________。", after=2)
p("（3）多少克硝酸铵中含 14 g 氮元素？（写出计算过程）", after=2)
blank(4)

# 第2题
p("2.（10 分）尿素 [CO(NH₂)₂] 是含氮量很高的固体氮肥。", bold=True, before=6, after=3)
p("（1）它的相对分子质量是 ________。", after=2)
p("（2）氮元素的质量分数是 ________（保留到 0.1%）。", after=2)
p("（3）100 g 尿素中含氮元素多少克？", after=2)
blank(4)

# 第3题
p("3.（10 分）某氮的氧化物中，氧元素的质量分数为 69.6%。", bold=True, before=6, after=3)
p("（1）通过计算确定该氧化物的化学式。", after=2)
p("（2）求该氧化物中氮、氧元素的质量比。", after=2)
blank(5)

# ================= 第二页：答案 =================
ans_sec = doc.add_section(WD_SECTION.NEW_PAGE)
ans_sec.top_margin = ans_sec.bottom_margin = Cm(1.6)
ans_sec.left_margin = ans_sec.right_margin = Cm(1.8)
acols = ans_sec._sectPr.xpath("./w:cols")[0]
acols.set(qn("w:num"), "1")

p("答案与解析（教师用 · 印给学生前请撕下）", size=15, bold=True,
  align=WD_ALIGN_PARAGRAPH.CENTER, after=8, color=NAVY)

p("1. 答案：（1）80　（2）35%　（3）40 g", bold=True, after=3)
p("解析：M(NH₄NO₃) = 14×2 + 1×4 + 16×3 = 80。", size=10, after=2)
p("氮元素质量分数 = (14×2) ÷ 80 × 100% = 28 ÷ 80 = 35%。", size=10, after=2)
p("设需硝酸铵质量为 x：x × 35% = 14 g，x = 14 ÷ 0.35 = 40 g。", size=10, after=2)
p("验算：40 g × 35% = 14 g ✓", size=9, after=8, color="2E7D32")

p("2. 答案：（1）60　（2）46.7%　（3）46.7 g", bold=True, after=3)
p("解析：M[CO(NH₂)₂] = 12 + 16 + (14 + 1×2)×2 = 60。", size=10, after=2)
p("氮元素质量分数 = (14×2) ÷ 60 × 100% ≈ 46.7%。", size=10, after=2)
p("100 g × 46.7% = 46.7 g。", size=10, after=2)
p("验算：28 ÷ 60 = 0.4667 ✓", size=9, after=8, color="2E7D32")

p("3. 答案：（1）NO₂　（2）m(N)∶m(O) = 7∶16", bold=True, after=3)
p("解析：设化学式为 NₓOᵧ。", size=10, after=2)
p("16y ÷ (14x + 16y) = 0.696", size=10, after=2)
p("16y = 9.744x + 11.136y → 4.864y = 9.744x → y ÷ x ≈ 2，取 x=1、y=2，即 NO₂。", size=10, after=2)
p("质量比 = (14×1) ∶ (16×2) = 14 ∶ 32 = 7 ∶ 16。", size=10, after=2)
p("验算：32 ÷ (14 + 32) = 32 ÷ 46 = 69.6% ✓", size=9, after=8, color="2E7D32")

p("三处易错点（讲评时重点提醒）", bold=True, before=6, after=3, color="C00000")
p("① 相对分子质量漏算括号外的数字：CO(NH₂)₂ 里 N、H 各要乘 2。", size=10, after=2)
p("② 质量分数的分母永远是相对分子质量，不是元素的质量。", size=10, after=2)
p("③ 反推化学式要取最简整数比（NO₂）。本题若答 N₂O₄ 也是同一质量比，需向学生说明：无相对分子质量信息时，一律写最简式。", size=10, after=2)

p("—— 班级小助手 · 变式题测试版（第 1 份）——", size=8,
  align=WD_ALIGN_PARAGRAPH.CENTER, before=10, color="999999")

os.makedirs("输出", exist_ok=True)
out = "输出/初三化学-化学式计算-加练卷.docx"
doc.save(out)
print("已生成", out)
