"""对账脚本：把 GitHub 上的仓库快照和本地目录逐文件比对。

用法：python tools/对账.py [owner/repo]
默认仓库：sensen-111/class-assistant

输出四类：
  1. 已对齐      两边 md5 一致
  2. 需要推送    本地比远端新（或远端没有）—— 该交给电脑端 commit+push
  3. 远端更新    远端比本地新 —— 本地那份旧了，别去覆盖人家
  4. 别覆盖      外壳层/配置，即使不同也以对方为准
"""
import hashlib
import io
import os
import sys
import tarfile
import urllib.request

REPO = sys.argv[1] if len(sys.argv) > 1 else "sensen-111/class-assistant"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = "/tmp/duizhang"

# 这些文件以对方为准：各自维护，方向不同不算错
THEIRS = {"run.py", ".gitignore", "README.md"}
SKIP_DIRS = {"__pycache__", ".git", "输出", "原始数据", "报告", "模板", TMP}
SKIP_FILES = {"usage.json"}
# 内部工作文件：不属仓库内容，对账时忽略
INTERNAL_PREFIX = ("说明-", "给阿木-")
INTERNAL = {"项目状态交接.md", "开源体检报告-2026-12-02.md", "明天测试清单.md",
            "当面演示清单.md", "明天开场白.txt", "验收清单-计算机老师.md",
            "长期形态与可行性.md"}


def md5(path):
    return hashlib.md5(open(path, "rb").read()).hexdigest()[:8]


def walk(root):
    out = {}
    for dirpath, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if (f in SKIP_FILES or f in INTERNAL or f.startswith(INTERNAL_PREFIX)
                    or f.endswith((".pptx", ".db"))):
                continue
            rel = os.path.relpath(os.path.join(dirpath, f), root).replace("\\", "/")
            out[rel] = md5(os.path.join(dirpath, f))
    return out


def fetch():
    os.system(f"rm -rf {TMP} && mkdir -p {TMP}")
    url = f"https://codeload.github.com/{REPO}/tar.gz/refs/heads/main"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = urllib.request.urlopen(req, timeout=90).read()
    try:
        tarfile.open(fileobj=io.BytesIO(data), mode="r:gz").extractall(TMP, filter="data")
    except TypeError:      # 老版本 Python 没有 filter 参数
        tarfile.open(fileobj=io.BytesIO(data), mode="r:gz").extractall(TMP)
    sub = [d for d in os.listdir(TMP) if os.path.isdir(os.path.join(TMP, d))]
    return os.path.join(TMP, sub[0])


def main():
    gh = fetch()
    remote, local = walk(gh), walk(ROOT)
    same = [f for f in local if f in remote and local[f] == remote[f]]
    ahead = sorted(f for f in local if f in remote and local[f] != remote[f] and f not in THEIRS)
    only_local = sorted(f for f in local if f not in remote and f not in THEIRS)
    behind = sorted(f for f in remote if f in local and local[f] != remote[f] and f in THEIRS)
    only_remote = sorted(f for f in remote if f not in local)

    print(f"仓库：{REPO}")
    print(f"已对齐 {len(same)} 个文件\n")

    print(f"【要推送】本地较新或远端没有（{len(ahead) + len(only_local)}）")
    for f in ahead:
        print(f"  改  {f}")
    for f in only_local:
        print(f"  缺  {f}")

    print(f"\n【远端更新】以对方为准，本地别拿去覆盖（{len(behind)}）")
    for f in behind:
        print(f"  {f}")

    if only_remote:
        print(f"\n【只在远端】本地没有（{len(only_remote)}）")
        for f in only_remote:
            print(f"  {f}")

    if not ahead and not only_local:
        print("\n✅ 代码与文档已完全对齐")


if __name__ == "__main__":
    main()
