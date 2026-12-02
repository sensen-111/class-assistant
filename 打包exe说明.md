# 打包成 exe（给阿木）

目标：老师双击一个 `.exe` 就能用，不装 Python、不敲命令。

## 一、准备

```bat
python -m pip install pyinstaller
```
确认 `run.py`、`compute.py`、`personas.py`、`render_word.py`、`render_poster.py`、`cover.py`、`db.py`、`state.py`、`paper.py` 都在同一目录。

## 二、打包命令

```bat
pyinstaller --onedir --noconsole --name 班级小助手 ^
  --collect-data matplotlib ^
  run.py
```

- **`--onedir`（推荐）**：生成一个文件夹，启动快、杀软误报少；
- `--onefile`：单文件好看，但首次启动要解压 5–15 秒，且更容易被 360 报毒；
- `--noconsole`：不弹黑窗；**调试阶段先去掉它**，方便看报错。

## 三、打包后必须做的三件事

1. **把 exe 目录挪出去**：`dist\班级小助手\` 整个拷到你想要的位置（比如 `D:\班级小助手\`）；
2. **建两个空目录**：`原始数据\`、`输出\`（程序会自己建，但先建好更直观）；
3. **放一份示例数据**：`data\fake_scores.csv` 一起带上，老师可以先试跑。

## 四、必须在干净机器验证

打包机的 Python 环境有几百个包，**你在这台机器上永远测不出缺依赖**。至少要在：
- 一台没装过 Python 的电脑，或
- 一个全新 Windows 虚拟机

跑一次「双击 → 出三份文件」。这一步不做，等于没打包。

## 五、已知坑

| 现象 | 原因 | 处理 |
|---|---|---|
| 360/火绒报毒 | PyInstaller 打包的程序常被误判 | 提交误报申诉；或先给「文件夹版」让她自己信任 |
| 双击闪退 | 缺 matplotlib 数据 | 加 `--collect-data matplotlib` |
| 中文乱码 | 控制台编码 | 已用 `chcp 65001` + UTF-8 写入 |
| 第一次启动慢 | onefile 解压 | 用 `--onedir` |
| 输出文件夹找不到 | 程序以 exe 所在目录为准 | 说明里写清「输出在你放 exe 的那个文件夹里」 |

## 六、版本号

建议在 `run.py` 顶部加一个 `VERSION = "0.9"`，打印在开场，方便老师反馈时说“我这是 0.9 版”。
