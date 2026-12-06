"""可选的 AI 建议：只在设置了 DEEPSEEK_API_KEY 时调用，失败自动回退规则。
隐私：只发聚合数字，绝不发学生姓名、学号、班级。
"""
import json
import os
import urllib.error
import urllib.request

API = "https://api.deepseek.com/chat/completions"


def aggregate_for_ai(A):
    """把 analysis 压成"只有数字"的摘要"""
    m = A["meta"]
    ls = A["exam_stats"][m["考试"][-1]]
    return {
        "班级人数": m["人数"],
        "考试场次": m["考试"],
        "最近一次": {
            "名称": m["考试"][-1],
            "总分平均": ls["总分平均"],
            "满分": m["满分"],
            "各科": {k: {"平均分": v["平均分"], "及格率": v["及格率"]} for k, v in ls["科目"].items()},
        },
        "历次总分平均": [{"考试": t["考试"], "总分平均": t["总分平均"]} for t in A.get("trend", [])],
        "低分段人数": A.get("低分段人数", 0),
        "缺考记录数": m["缺考记录数"],
        "进步人数": len(A.get("improved", [])),
        "退步人数": len(A.get("declined", [])),
    }


def _app_dir():
    import sys
    if getattr(sys, "frozen", False) and not os.environ.get("CLASSDASH_INNER_PY"):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def load_key():
    """优先级：环境变量 → 程序目录 .env → 原始数据/../.env"""
    key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if key:
        return key
    here = _app_dir()
    for p in (os.path.join(here, ".env"),
              os.path.join(os.path.dirname(here), ".env")):
        if not os.path.exists(p):
            continue
        for enc in ("utf-8-sig", "gbk", "utf-8"):
            try:
                for line in open(p, encoding=enc):
                    line = line.strip()
                    if not line or line.startswith("#") or "=" not in line:
                        continue
                    k, v = line.split("=", 1)
                    if k.strip().upper() in ("DEEPSEEK_API_KEY", "API_KEY", "KEY"):
                        v = v.strip().strip('"').strip("'")
                        if v:
                            return v
                break
            except UnicodeDecodeError:
                continue
    return ""


def ai_suggestions(A, timeout=25):
    key = load_key()
    if not key:
        return None, "未配置 DEEPSEEK_API_KEY"

    payload = {
        "model": os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        "temperature": 0.4,
        "messages": [
            {"role": "system", "content":
             "你是一位中学教学助手的写手。根据给定的班级统计数据，写 3-4 条「培优补差建议」。"
             "要求：每条不超过 45 字；只说数据支持得出的结论，不编造没有的信息；"
             "不点名任何学生；用平和、建议性的语气（可以用“建议”“可以”“或许”）；"
             "不出现“AI”“数据表明”这类词。直接输出条目，每条一行，不要编号以外的前后缀。"},
            {"role": "user", "content": json.dumps(aggregate_for_ai(A), ensure_ascii=False)},
        ],
    }
    req = urllib.request.Request(
        API,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        text = data["choices"][0]["message"]["content"].strip()
        lines = [ln.strip().lstrip("-·0123456789.、 ") for ln in text.splitlines() if ln.strip()]
        return lines[:5] or None, "ok"
    except urllib.error.HTTPError as e:
        return None, f"HTTP {e.code}"
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"
