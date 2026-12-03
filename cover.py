"""生成 Word 报告的封面图（A4 竖版，Pillow 绘制）"""
import os
import re

from PIL import Image, ImageDraw, ImageFont

FONT_PATHS = [
    "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc",
    "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simsun.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/system/fonts/NotoSansCJK-Regular.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]
FP = next((p for p in FONT_PATHS if os.path.exists(p)), None)


def F(size):
    return ImageFont.truetype(FP, size)


def plain(t):
    # 允许 → › 这类分隔符，否则副标题里的场次箭头会被吞掉
    return re.sub(r"[^\u4e00-\u9fa5A-Za-z0-9，。！？、：；\-—·（）→›\s]", "", t).strip()


def make(path, title, klass, sub, date, note="内部材料 · 请勿外传"):
    W, H = 1240, 1754
    img = Image.new("RGB", (W, H), (20, 24, 52))
    d = ImageDraw.Draw(img)

    # 竖向渐变
    top, bot = (32, 40, 88), (12, 15, 32)
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(3)))

    # 光斑
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    od.ellipse([-260, -300, 520, 480], fill=(64, 110, 255, 40))
    od.ellipse([820, 1180, 1500, 1860], fill=(160, 80, 220, 38))
    img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    d = ImageDraw.Draw(img)

    ACCENT = (255, 210, 120)
    SUB = (170, 182, 214)

    # 顶部标签
    d.rounded_rectangle([90, 110, 90 + 220, 110 + 56], radius=28, fill=(255, 255, 255, 26))
    d.text((116, 124), "班级小助手", font=F(26), fill=(140, 200, 255))

    # 主标题（自动折行）
    tf, size, maxw = None, 76, W - 180
    while size > 40:
        tf = F(size)
        if d.textbbox((0, 0), title, font=tf)[2] <= maxw:
            break
        size -= 4
    y = 620
    if d.textbbox((0, 0), title, font=tf)[2] > maxw:
        # 太长就分两行
        mid = len(title) // 2
        d.text((90, y - 60), title[:mid], font=tf, fill=(255, 255, 255))
        d.text((90, y + 40), title[mid:], font=tf, fill=(255, 255, 255))
        y += 120
    else:
        d.text((90, y), title, font=tf, fill=(255, 255, 255))

    d.line([(92, y + 150), (92 + 130, y + 150)], fill=ACCENT, width=6)
    d.text((92, y + 185), plain(klass), font=F(44), fill=ACCENT)
    d.text((92, y + 265), plain(sub), font=F(26), fill=SUB)
    d.text((92, y + 320), plain(date), font=F(24), fill=SUB)

    # 底部
    d.line([(92, H - 210), (W - 92, H - 210)], fill=(255, 255, 255, 36), width=2)
    d.text((92, H - 180), note, font=F(24), fill=(255, 150, 150))
    d.text((92, H - 140), "数据仅在本机处理，不上传任何第三方平台", font=F(20), fill=SUB)

    img.save(path, quality=94)
    return path


if __name__ == "__main__":
    make("输出/cover_preview.png", "班级学业分析报告", "示例大学 软件工程2班",
         "第二次月考 · 学期数据分析", "生成于 2026-12-01")
    print("ok")
