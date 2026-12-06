# 班级小助手

![Python](https://img.shields.io/badge/python-3.10%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![No upload](https://img.shields.io/badge/data-stays%20local-brightgreen)

把老师的成绩 Excel 丢进去，几秒后出来三份能直接发给不同人的东西：**老师版分析报告、学生版通报、家长群简报**（班会用的 PPT 由电脑端另行生成）。

也可以用**本机网页版**：多页界面，导入成绩 → 挑场次排序 → 概览看板 / 学生画像 / 报告库，报告直接在浏览器里打印成 PDF。

不需要联网、不需要注册、不需要上传数据到任何服务器——所有计算都在本机完成。

> 面向的场景很具体：一位班主任手上有一学期四五次考试的成绩表，想快速看出「这个班整体是进步还是退步」「哪几个孩子需要聊聊」「家长群里发点什么」。市面上的工具要么太贵，要么要上传学生成绩。

## 效果

| 家长群简报（无姓名） | 效果预览 |
|---|---|
| ![家长群简报](docs/screenshots/家长群简报.png) | 长图 1080×1920，可直接发群 |

产物一览：

| 产物 | 给谁看 | 内容 |
|---|---|---|
| `班级分析报告.docx` | 老师 | 整体走势、排名、偏科、缺考、谈心名单 |
| `班级学习通报-学生版.docx` | 全班 | 只有班级整体与正面信息，无排名无退步 |
| `班级简报-家长群.png` | 家长群 | 只有班级整体数据，**不出现任何姓名** |

## 5 分钟跑起来

```bash
pip install -r requirements.txt
python core_run.py 演示数据/主演示
```

跑完打开 `输出/` 就能看到三份产物（还有一份缺考名单 csv）。

其他用法：

```bash
python core_run.py --list                          # 看库里有哪些考试
python core_run.py 演示数据/主演示 --last=2         # 只看最近两场
python core_run.py 演示数据/主演示 --exams=期中,期末模拟 --compare   # 指定场次对比
python core_run.py 演示数据/主演示 --only=parents   # 只出家长群简报
python db.py reset                                 # 清空成绩库
```

Windows 下也可以双击 `run.bat`（带勾选界面）；`出卷.bat` 是另一个功能：按题纲 JSON 生成 A4 两栏练习卷。

### 网页版

```bash
cd web
pip install -r requirements.txt
python app.py          # 或 Windows 下双击 启动网页版.bat
```

打开 `http://127.0.0.1:8000`。只监听本机，不联外网（详见 [web/README.md](web/README.md)）。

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
render_poster.py   长图（默认只出家长群版；班会版已下线，PPT 替代）
cover.py           封面图
personas.py        人设与评语句式（读 语言模板.json 覆盖）
ai_suggest.py      可选 AI 建议（无 key 自动回退规则）
paper.py           出卷：题纲 JSON → A4 两栏卷面
db.py  state.py    SQLite 成绩库 / 使用次数
自检.py            单文件自查
语言模板.json       所有面向老师/学生的措辞都在这里，改文件即生效
web/               本机网页版（FastAPI + 多页界面），只用逻辑层、不改逻辑层
演示数据/          合成数据（random.seed 生成，与任何真实班级无关）
tools/             一次性脚本：造演示数据、出卷示例、PPT 渲染等
docs/              截图与说明
```

## 关于演示数据

`演示数据/主演示/` 是 4 场考试、52 人的**合成数据**，用 `random.seed(20261201)` 生成，人名都是假的（故意用欧阳、司马这类复姓，一眼能看出来）。里面还故意造了坑：整场缺考、超长姓名、表头不在第一行——用来验证真实数据的兼容性。

## Roadmap

| 版本 | 内容 | 状态 |
|---|---|---|
| **V1.0** | 成绩单分析与多模态报告生成：Word 老师版 / 学生通报 / 家长群简报，含整体走势、偏科、缺考、谈心名单、可选 AI 建议 | ✅ 已发布 |
| **V1.1** | 本机网页版（`web/`，FastAPI + 多页界面）：导入只管入库、已有数据挑场次排序、概览看板、学生画像、报告库 + 浏览器打印、课表 | ✅ 主体完成，见下方「还剩什么」 |
| **V1.2** | 变式题：试题库（课本目录 + 典型题，分基础/中档/难）→ 错题生成加练卷 | ⬜ 最后做 |

### V1.1 现在到哪一步

**能用了**：

- **数据小仓库**：导入数据（成绩/试题两个页签，目前只做成绩）／已有数据（勾选 + ↑↓ 排序 + 右键改名 + 删除 + 生成）／课表（Excel 模板导入或网页逐格填）
- **概览（仪表盘）**：小助手三条建议（取 `语言模板.json` 的「行动清单」，非 AI 生成）＋ 总分走势 ＋ 各科平均 ＋ 52 人成绩总表（退步红/进步绿），右栏是排名榜和当天课表
- **学生画像**：左侧名单可搜，右侧本人的总分走势 vs 班级平均、各科得分率；缺考显示「缺考」不显示 0%；可单独打印
- **成绩报告单**：每次生成留一份 `analysis.json` 快照，能重新下载，也能进「打印预览」页直接打印成 PDF（A4 竖版，含四指标 + 两张图 + 成绩总表）
- **同名场次**：先扫库逐格比「学号 × 科目 × 分数」，完全一致静默覆盖，有差异必须显式选「覆盖」或「改名」

**还剩什么**（左栏里标「待开发」的）：成绩分析 / 进步曲线 / 潜力生挖掘三个视图、班级对对碰的真实对比（现在只列出已添加的班级）、试题库。

### V1.2 为什么最后做

题型与知识点跨学段差异极大（小学到高中，每个学段、每个科目的题型都不一样），硬做出来的结构大概率不对。等老师把「一道题该长什么样」定下来（课本目录 + 典型题 + 基础/中档/难），再单独开一轮。

**已经有的底子**：`paper.py` 能按题纲 JSON 排 A4 两栏卷面 + 答案页 + 易错点，0.28 秒出卷，三道真题验证过（初三化学·化学式计算、几何旋转与费马点、三角函数），几何图按真实坐标绘制。缺的不是排版，是「题目数据从哪来」——从老师拍的原题到题纲 JSON 这一步不做 AI 自动读题（读错一个数字整张卷子就废了）。

### 网页版的一条底线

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

Python 3.10+, deps in `requirements.txt`, MIT licensed. Two front ends: a desktop GUI (`run.bat`) and a local web UI (`web/`, `python app.py` → 127.0.0.1:8000). Roadmap: V1.0 shipped (reports), V1.1 shipped (local web UI: import → pick exams → dashboard / student profiles / report library with browser printing), V1.2 last (question bank → variant worksheets). Run `python core_run.py 演示数据/主演示` with the bundled synthetic data to try it.
</details>
