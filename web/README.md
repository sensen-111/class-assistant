# 班级小助手 · 网页版（M1）

已经能用：**上传成绩表 → 体检 → 生成三份产物 → 下载**。

## 在电脑上跑起来（3 步）

1. 装 Python 3.11+（安装时勾 **Add python.exe to PATH**）
2. 在本目录命令行里装依赖：
   ```
   pip install -r requirements.txt
   ```
3. 双击 **`启动网页版.bat`** —— 浏览器会自动打开 `127.0.0.1:8000`

关掉黑窗口 = 关掉服务。

## 能做什么

**体检**（`validate.py`，不跑就不知道表有没有问题）
- 缺「考试」列 → 提示会用文件名当场次名，不报错
- 找不到表头 → 指出前 30 行没有「学号/姓名」
- 分数格里混进文字 → 报出具体格子（`缺`/`缺考`/`—` 视为缺考标记，不算错）
- 学号重复 → 只在同一场考试内判定
- 只有等第没有分数 → 明确说做不了总分和排名

**生成**（`/api/run` → 子进程调上一级的 `core_run.py`）
- 产物：`班级分析报告.docx`（老师版）、`班级学习通报-学生版.docx`、`班级简报-家长群.png`
- 每次生成放在 `data/outputs/<运行号>/`，页面直接给下载链接
- 封面图 `cover_*.png` 是中间图，不列出来
- 失败时把程序输出（最后 1500 字）显示在页面上，方便截图反馈

## 目录

```
web/
  app.py              FastAPI 入口（首页 /api/check /api/run /download）
  validate.py         体检逻辑（纯 stdlib + openpyxl，可单独跑）
  templates/index.html
  static/style.css
  启动网页版.bat      UTF-8 + CRLF + chcp 65001
  requirements.txt
  data/               运行时生成（uploads/ outputs/），不入 git
```

单独试体检：`python validate.py 某份成绩表.xlsx`

注意：`web/` **不再要求和 `core_run.py` 同级**。程序会自动往上找：
1. 环境变量 `CLASSDASH_PROJECT_ROOT`（优先级最高，兜底用）
2. `web/` 的上一级（仓库布局：`<项目根>/web/`）
3. 上一级的 `班级小助手/` 子目录（交付布局：`D:\班级小助手\web\` → `D:\班级小助手\班级小助手\core_run.py`）
4. 上一级下任意含 `core_run.py` 的子目录

找不到时 `/api/run` 会返回明确的错误，并打印它认为的项目根在哪。

## 已知问题

- UI 是临时版本，用户评价「明显的 AI 味」，等 M2 之后重做（先线框再写样式）
- 页面还没有「库内选场次对比」，M2 再做
- 上传会真的入库（SQLite 增加场次），测试时建议用演示数据

## 下一步（M2）

库内场次列表 + 勾选对比 + `--compare` 参数。
