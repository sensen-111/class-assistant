# 班级小助手

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![No upload](https://img.shields.io/badge/data-stays%20local-brightgreen)

把老师的成绩 Excel 丢进去，几秒后出来四份能直接发给不同人的东西：**老师版分析报告、学生版通报、班会战报长图、家长群简报**。

不需要联网、不需要注册、不需要上传数据到任何服务器——所有计算都在本机完成。

> 面向的场景很具体：一位班主任手上有一学期四五次考试的成绩表，想快速看出「这个班整体是进步还是退步」「哪几个孩子需要聊聊」「家长群里发点什么」。市面上的工具要么太贵，要么要上传学生成绩。

## 效果

| 家长群简报（无姓名） | 班会战报长图 |
|---|---|
| ![家长群简报](docs/screenshots/家长群简报.png) | ![班会长图](docs/screenshots/班会长图.png) |

产物一览：

| 产物 | 给谁看 | 内容 |
|---|---|---|
| `班级分析报告.docx` | 老师 | 整体走势、排名、偏科、缺考、谈心名单 |
| `班级学习通报-学生版.docx` | 全班 | 只有班级整体与正面信息，无排名无退步 |
| `班级战报.png` | 班会 | 1080×1920 长图，表扬名单、班级氛围 |
| `班级简报-家长群.png` | 家长群 | 只有班级整体数据，**不出现任何姓名** |

## 5 分钟跑起来

```bash
pip install -r requirements.txt
python core_run.py 演示数据/主演示
```

跑完打开 `输出/` 就能看到四份产物（还有一份缺考名单 csv）。

其他用法：

```bash
python core_run.py --list                          # 看库里有哪些考试
python core_run.py 演示数据/主演示 --last=2         # 只看最近两场
python core_run.py 演示数据/主演示 --exams=期中,期末模拟 --compare   # 指定场次对比
python core_run.py 演示数据/主演示 --only=parents   # 只出家长群简报
python db.py reset                                 # 清空成绩库
```

Windows 下也可以双击 `run.bat`（带勾选界面）；`出卷.bat` 是另一个功能：按题纲 JSON 生成 A4 两栏练习卷。

## 数据与隐私

- 处理全在本地：读 Excel → 算 `analysis.json` → 生成文档，**不发起任何网络请求**。
- 唯一的联网是**可选**的「培优补差建议」：只有在设置了 `DEEPSEEK_API_KEY` 并启用时才会调用，而且**只发送聚合数字**（科目平均分、及格率、名次分布），姓名和学号永远不出本机。不配 key 就用内置规则生成，功能完整。
- 「不上传数据」是这个项目存在的理由，不是可选项。

## 目录结构

```
core_run.py        逻辑入口（无界面，适合被 GUI/脚本调用）
run.py  run.bat    Windows 勾选界面（外壳层，可单独替换）
compute.py         成绩表 → analysis.json（唯一中间层）
loader.py          统一读表：csv/xlsx、多文件合并、自然排序
render_word.py     Word（老师版 / 学生版）
render_poster.py   长图（班会 / 家长群）
cover.py           封面图
personas.py        人设与评语句式（读 语言模板.json 覆盖）
ai_suggest.py      可选 AI 建议（无 key 自动回退规则）
paper.py           出卷：题纲 JSON → A4 两栏卷面
db.py  state.py    SQLite 成绩库 / 使用次数
自检.py            单文件自查
语言模板.json       所有面向老师/学生的措辞都在这里，改文件即生效
演示数据/          合成数据（random.seed 生成，与任何真实班级无关）
tools/             一次性脚本：造演示数据、出卷示例、PPT 渲染等
docs/              截图与说明
```

## 关于演示数据

`演示数据/主演示/` 是 4 场考试、52 人的**合成数据**，用 `random.seed(20261201)` 生成，人名都是假的（故意用欧阳、司马这类复姓，一眼能看出来）。里面还故意造了坑：整场缺考、超长姓名、表头不在第一行——用来验证真实数据的兼容性。

## Roadmap

| 版本 | 内容 | 状态 |
|---|---|---|
| **V1.0** | 成绩单分析与多模态报告生成：Word 老师版 / 学生通报 / 班会长图 / 家长群简报，含整体走势、偏科、缺考、谈心名单、可选 AI 建议 | ✅ 已完成 |
| **V1.1** | [单题变式生成与课后加练卷](https://github.com/sensen-111/class-assistant/milestone/1) | 🚧 开发中 |
| **V1.2** | 网页端 UI（FastAPI / Streamlit，本地运行） | ⬜ 计划中 |

### V1.1 现在到哪一步

- **已完成**：题纲 JSON → `paper.py` 排 A4 两栏卷面 + 答案页 + 易错点，0.28 秒出卷；三道真题验证过（初三化学·化学式计算、几何旋转与费马点、三角函数），几何图按真实坐标绘制。
- **仍是人工**：从「老师拍的原题」到「题纲 JSON」这一步不做 AI 自动读题——读错一个数字，整张卷子就废了，得不偿失。
- **下一步**：等老师提供电路图，补一套电路布局模板。

### V1.2 的一条底线

网页端只在**老师自己的电脑上运行**（`127.0.0.1`），不做公网多用户服务。一旦放到云端，学生成绩就离开了「数据不出本机」这条底线——这条底线不能为了「看起来更像产品」而让。

## 一个人做这件事的取舍

- **AI 只做建议，不写正文**：报告里的每一句话都来自模板，AI 只参与「培优补差」那一节，且失败自动回退。老师最怕的是「AI 记错人名」，所以架构上就不给它这个机会。
- **分层**：同一份代码被两个人维护过（一个在手机改逻辑、一个在 Windows 做 GUI），所以逻辑入口 `core_run.py` 和外壳 `run.py` 严格分开，外壳用子进程调用逻辑。
- **模板化文案**：所有措辞在 `语言模板.json`，学校的老师可以自己改成自己说话的口气，不用碰代码。

## License

MIT，见 [LICENSE](LICENSE)。图表由 matplotlib 渲染，遵循其 PSF 许可。

---

<details>
<summary>English summary</summary>

**Class Assistant** turns a teacher's grade spreadsheet into four ready-to-share artifacts in seconds: a teacher report (.docx), a class announcement (.docx), a class-meeting poster (.png), and a parent-group briefing (.png, no student names).

Everything runs locally — no upload, no account. The only optional network call is an AI-generated "who needs attention" paragraph, which sends **aggregated numbers only**, never names or student IDs.

Python 3.10+, deps in `requirements.txt`, MIT licensed. Roadmap: V1.0 shipped, V1.1 (per-question variant worksheets) in progress, V1.2 (local web UI) planned. Run `python core_run.py 演示数据/主演示` with the bundled synthetic data to try it.
</details>
