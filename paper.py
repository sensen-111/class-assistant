"""把一份「题纲 JSON」排成可直接打印的加练卷（A4 两栏 + 答案页）

用法：
    python paper.py 题纲.json                 -> 输出/<标题>.docx
    python paper.py 题纲.json 输出/xxx.docx

题纲 JSON 结构：
{
  "标题": "化学式计算 · 专项加练（基础）",
  "副标题": "九年级 · 15 分钟 · 满分 30 分",
  "提示": "相对原子质量 H-1 C-12 N-14 O-16 Ca-40",
  "题目": [
    {"编号": 1, "分值": 10, "标签": "题干",
     "题干": ["硝酸铵（NH₄NO₃）是常见的氮肥。"],
     "小问": ["（1）它的相对分子质量是 ______。", "（2）多少克硝酸铵中含 14 g 氮元素？"],
     "留白": 4,
     "答案": "（1）80　（2）40 g",
     "解析": ["M = 14×2 + 1×4 + 16×3 = 80。", "设需 x g：x × 35% = 14，x = 40 g。"],
     "验算": "40 × 0.35 = 14 ✓"}
  ],
  "易错点": ["相对分子质量漏算括号外的数字。"]
}
"""
import json
import os
import sys

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FONT = "宋体"
NAVY = "1F3864"


def build(spec, out):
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

    def blank(lines):
        for _ in range(lines):
            doc.add_paragraph("＿" * 14)

    # ---------- 卷面 ----------
    p(spec["标题"], size=16, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
    p(spec.get("副标题", ""), size=9, align=WD_ALIGN_PARAGRAPH.CENTER, after=2, color="595959")
    p("班级 ________　姓名 ________　得分 ______", size=9,
      align=WD_ALIGN_PARAGRAPH.CENTER, after=8, color="595959")
    if spec.get("提示"):
        p("提示：" + spec["提示"], size=9, after=8, color=NAVY)

    for q in spec["题目"]:
        head = f'{q["编号"]}.（{q.get("分值", 10)} 分）'
        p(head + q.get("标签", ""), bold=True, after=2, before=6)
        for line in q.get("题干", []):
            p(line, after=2)
        for sub in q.get("小问", []):
            p(sub, after=2)
        blank(q.get("留白", 3))

    # ---------- 答案页 ----------
    s2 = doc.add_section(WD_SECTION.NEW_PAGE)
    s2.top_margin = s2.bottom_margin = Cm(1.6)
    s2.left_margin = s2.right_margin = Cm(1.8)
    s2._sectPr.xpath("./w:cols")[0].set(qn("w:num"), "1")

    p("答案与解析（教师用 · 印给学生前请撕下）", size=15, bold=True,
      align=WD_ALIGN_PARAGRAPH.CENTER, after=8, color=NAVY)

    for q in spec["题目"]:
        p(f'{q["编号"]}. 答案：{q.get("答案", "")}', bold=True, after=3)
        for line in q.get("解析", []):
            p("解析：" + line if line is q["解析"][0] else line, size=10, after=2)
        if q.get("验算"):
            p("验算：" + q["验算"], size=9, after=8, color="2E7D32")

    if spec.get("易错点"):
        p("易错点（讲评直接用）", bold=True, before=6, after=3, color="C00000")
        for i, line in enumerate(spec["易错点"], 1):
            p(f"{'①②③④⑤⑥'[i-1] if i <= 6 else i}. {line}", size=10, after=2)

    p("—— 班级小助手 · 加练卷自动排版 ——", size=8,
      align=WD_ALIGN_PARAGRAPH.CENTER, before=10, color="999999")

    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    doc.save(out)
    return out


def pick_spec():
    """没给参数时：扫「题纲」目录，一个就用它，多个就让用户选序号"""
    if len(sys.argv) > 1:
        return sys.argv[1]
    folder = "题纲"
    if os.path.isdir(folder):
        cands = sorted(f for f in os.listdir(folder) if f.lower().endswith(".json"))
        if len(cands) == 1:
            return os.path.join(folder, cands[0])
        if len(cands) > 1:
            print("找到 %d 份题纲：" % len(cands))
            for i, f in enumerate(cands, 1):
                print("  %d. %s" % (i, f))
            try:
                idx = int(input("\n输入序号后回车：").strip())
                return os.path.join(folder, cands[idx - 1])
            except Exception:
                raise SystemExit("序号不对，已退出")
    if os.path.exists("题纲示例.json"):
        return "题纲示例.json"
    raise SystemExit("没找到题纲：把 .json 放进「题纲」文件夹，或直接拖到本程序上")


if __name__ == "__main__":
    src = pick_spec()
    spec = json.load(open(src, encoding="utf-8"))
    dst = sys.argv[2] if len(sys.argv) > 2 else f'输出/{spec["标题"]}.docx'
    print("已生成", build(spec, dst))
