# 给阿木：逻辑层与 GUI 外壳如何对接

## 一、谁覆盖谁

**可以覆盖（逻辑层，全部来自手机端最新版）**
```
compute.py  loader.py  personas.py  render_word.py  render_poster.py
cover.py  db.py  state.py  ai_suggest.py  paper.py  自检.py
语言模板.json
```

**不要覆盖（外壳层，是你自己的成果）**
```
run.py        ← 带勾选框弹窗、run.log、参数校验的那版
run.bat       ← 双击入口
出卷.bat      ← 出卷入口
```

## 二、你的 GUI 需要把勾选转成什么

逻辑层认三个参数（全部可选，不传就是默认行为）：

| 勾选 | 传给逻辑层 |
|---|---|
| 分析报告（老师版） | `--only=report` |
| 学生版通报 | `--only=student` |
| ~~班会战报长图~~ | ~~`--only=poster`~~（2026-12-03 下线，`poster` 现在等同 `parents`） |
| 家长群简报 | `--only=parents` |
| 多选用逗号 | `--only=report,poster` |

另外两个（历史对比用，将来做网页时用得上）：
- `--last=2` 只分析最近两场；
- `--exams=期中,期末模拟` 只分析指定考试；`--compare` 表示对比模式（附表不列全量排名）。

## 三、调用方式（推荐）

不要让 GUI 直接 import 逻辑模块，**用子进程调**，出错好隔离：

```python
cmd = [sys.executable, "core_run.py", f"--only={','.join(checked)}"]
if last_n:  cmd.append(f"--last={last_n}")
if exams:   cmd.append(f"--exams={','.join(exams)}")
if compare: cmd.append("--compare")
subprocess.run(cmd, cwd=APP_DIR, capture_output=True, text=True)
```

包里的 `core_run.py` 就是纯逻辑入口（没有界面、没有弹窗），专供你的 GUI 调用。

## 四、你的 GUI 还要做的三件事

1. 把 `subprocess` 的 stderr 写进 `输出\run.log`（无控制台模式必须靠它定位）；
2. 判断成功：看 `输出\analysis.json` 的生成时间，别只看 returncode；
3. 成功后读同一份 json，把「考试场次」「人数」显示在完成弹窗里——**让老师一眼看到它读对了数据**。

## 五、验证清单（覆盖后按顺序跑）

```bat
python db.py reset
python core_run.py 演示数据\主演示 --only=report
python core_run.py 演示数据\主演示 --only=poster
python core_run.py 演示数据\主演示 --last=2
python core_run.py 演示数据\主演示 --exams=期中,期末模拟 --compare
```

注意：`--exams` 里的名字必须和数据里真实存在的考试名一致，
写错会直接报「这些考试名找不到：xxx」并列出可选值（不会静默跳过）。
用 `python core_run.py --list` 可以先看库里有哪些场次。
四条都过，再重新打 exe。

## 六、变更记录

| 日期 | 变更 | 影响外壳吗 |
|---|---|---|
| 2026-12-02 | 新增「回访」：第 5 次使用起，老师版问候语下面多一行「上次点名的同学这次怎么样」；`analysis.json` 多一个 `回访` 键 | 不影响，外壳不用改 |
| 2026-12-02 | `语言模板.json` 新增 `回访` 段；`personas.py` 新增 `fill()` | 不影响 |

## 七、协作约定（2026-12-03 起：用户在电脑上直接找你改 bug）

用户测试中发现 bug 会直接在电脑上找你改，改完再统一交给手机端对接。为了不互相覆盖，定三条：

### 1. 一个文件同一时间只有一个负责人
- **你负责**：`run.py`（GUI）、`run.bat`、`出卷.bat`、`*.exe` / `dist` / `_internal`
- **我负责**：逻辑层（`compute.py` / `loader.py` / `render_word.py` / `render_poster.py` / `personas.py` / `ai_suggest.py` / `paper.py` / `db.py` / `state.py` / `cover.py` / `core_run.py` / `自检.py` / `语言模板.json`）
- **例外**：修 bug 需要动逻辑层时，可以改，但必须满足下面第 2 条，并**只做最小改动**（不改结构、不重构、不换命名）。大改动仍然交回手机端。

### 2. 每次改完必须留证据（三样）
1. `git commit`，message 用 `fix: 一句话说清改了什么`（例：`fix: 单场时附表不再出现「较首次」列`）
2. 告诉我**改了哪几个文件 + commit 前 7 位**（例：`render_word.py, core_run.py  ffd88e6`）
3. 一句**复现步骤**：怎么操作会触发、改完应该看到什么

有这三样，手机端就不用猜，也不用重放你的操作。

### 3. 改坏了用 git 回滚，别现场救
`git log --oneline -5` 找到上一个好的版本，`git revert <hash>` 或 `git checkout <hash> -- 文件名`。
改到一半发现方向不对就停下来，别硬修——提交一个坏 commit 比不提交更难收拾。

### 交付给手机端的格式（任选）
- **最省事**：`git diff <上一个好commit> -- 改动文件 > 修复.patch`，把 patch 发过来
- 或者直接说明「文件 + commit hash」，手机端按同样方式改并做 md5 比对
- 别直接发整个目录或整个 zip——那会把外壳层的东西一起带过去
