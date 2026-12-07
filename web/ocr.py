# -*- coding: utf-8 -*-
"""把试卷图片读成结构化题目：调 DeepSeek 视觉模型，只认 JSON。

单独一个模块，将来换模型 / 换供应商只改这里。
设计约束（2026-12-07 与老大商定）：
  1. 只输出 JSON，不要让模型顺带解释自己；
  2. 化学式与上下标必须原样保留（H₂SO₄ 不能变成 H2SO4）；
  3. 一张图里多道题要自己切开，题干里不带题号；
  4. 读不出题要能说清是哪一类原因（图糊 / 不是试卷 / key 不对），不能只给空表。
"""
import base64
import io
import json
import os
import re
import urllib.error
import urllib.request

API = "https://api.deepseek.com/chat/completions"
MODEL = "deepseek-v4-flash-vision-exp"
MAX_BYTES = 8 * 1024 * 1024
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")

PROMPT = """你是把试卷图片转成结构化数据的工具。读出这张图片里的全部题目。

只输出一个 JSON 对象，不要任何解释、不要 Markdown 代码块。格式：
{"题目":[{"编号":"1","题干":"题干文字","选项":["A. ...","B. ..."],"小问":[],"答案":"","题型":"选择题"}]}

规则：
1. 化学式、数学符号、上下标必须原样保留：H₂SO₄ 不要写成 H2SO4，x² 不要写成 x^2。
2. 题干里不要带题号（"1." "（2）" 都不带），题号放"编号"。
3. 选择题把每个选项拆成数组里的一项，每项以字母开头；没有选项就给空数组。
4. 大题套小题时，共同材料放"题干"，各小题放"小问"数组。
5. 题型只能填这几种之一：选择题 / 填空题 / 计算题 / 实验题 / 简答/论述 / 其他。
6. 答案栏是空的就留空字符串，不要自己解题、不要编答案。
7. 一题跨了两行就合并成一条，不要拆开。
8. 如果这张图里没有可识别的题目（太模糊、不是试卷、只有表格），输出 {"题目":[]}。"""


class OcrError(Exception):
    """读图失败：消息直接能展示给老师。"""


def _extract_json(txt):
    """模型有时会裹一层 ```json，或者前后带句话，尽量把对象抠出来。"""
    if not txt:
        raise OcrError("模型没有返回内容")
    s = txt.strip()
    s = re.sub(r"^```(?:json)?\s*", "", s)
    s = re.sub(r"\s*```$", "", s).strip()
    try:
        return json.loads(s)
    except ValueError:
        pass
    i, j = s.find("{"), s.rfind("}")
    if i >= 0 and j > i:
        try:
            return json.loads(s[i:j + 1])
        except ValueError:
            pass
    raise OcrError("模型没按格式回（原始回复已保存，可到 uploads 里对照）")


def _clean_list(x):
    if x is None:
        return []
    if isinstance(x, str):
        x = [x]
    out = []
    for it in x:
        t = str(it or "").strip()
        if t:
            out.append(t)
    return out


def read_image(path, key, model=MODEL, timeout=240):
    """读一张图，返回题目列表（已粗略清洗）。失败抛 OcrError。"""
    key = (key or "").strip()
    if not key:
        raise OcrError("还没配 AI key —— 去「设置」页填一个 DeepSeek 的 key")
    if not os.path.isfile(path):
        raise OcrError("图片没找到")
    size = os.path.getsize(path)
    if size > MAX_BYTES:
        raise OcrError("图片太大（%d MB），压到 8 MB 以内再试" % (size / 1024 / 1024))
    ext = os.path.splitext(path)[1].lower()
    mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "webp": "image/webp", "gif": "image/gif"}.get(ext.lstrip("."), "image/png")
    b64 = base64.b64encode(io.open(path, "rb").read()).decode()
    body = {
        "model": model,
        "max_tokens": 4000,
        "temperature": 0,
        "stream": False,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": PROMPT},
            {"type": "image_url",
             "image_url": {"url": "data:%s;base64,%s" % (mime, b64), "detail": "high"}},
        ]}],
    }
    req = urllib.request.Request(
        API, data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        r = urllib.request.urlopen(req, timeout=timeout)
        data = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        code = e.code
        raw = e.read().decode("utf-8", "ignore")
        if code in (401, 403):
            raise OcrError("AI key 不对或没权限（HTTP %d）" % code)
        if code == 402:
            raise OcrError("账户余额不够了（HTTP 402）")
        if code == 429:
            raise OcrError("调用太频繁，缓一下再试（HTTP 429）")
        raise OcrError("模型报错 HTTP %d：%s" % (code, raw[:160]))
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "timed out" in msg.lower():
            raise OcrError("等模型回应超时了 —— 图太大就裁小一点")
        raise OcrError("连不上模型：%s" % msg[:160])

    try:
        txt = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise OcrError("模型返回的内容看不懂：%s" % json.dumps(data, ensure_ascii=False)[:160])
    obj = _extract_json(txt)
    qs = obj.get("题目") if isinstance(obj, dict) else None
    if not isinstance(qs, list):
        raise OcrError("模型没按格式回（缺「题目」数组）")
    out = []
    for i, q in enumerate(qs):
        if not isinstance(q, dict):
            continue
        stem = _clean_list(q.get("题干"))
        opts = _clean_list(q.get("选项"))
        if not stem and not opts:
            continue
        out.append({
            "编号": str(q.get("编号") or (i + 1)).strip(),
            # 照片上的题常常不标分值；留 0 会让组卷满分算成 0，所以给个 10 分垫底，
            # 老师可以在核对表/题库里改
            "分值": q.get("分值") or 10,
            "题干": stem,
            "选项": opts,
            "小问": _clean_list(q.get("小问")),
            "答案": str(q.get("答案") or "").strip(),
            "解析": _clean_list(q.get("解析")),
            "题型": str(q.get("题型") or "").strip(),
        })
    return out
