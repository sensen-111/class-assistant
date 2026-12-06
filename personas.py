"""人设渲染引擎（Persona Engine）

- 配置化：增删人设只改 PERSONAS，不动渲染代码
- 硬约束：单段评语 ≤ 40 字（ensure_len 兜底截断）
- 可见性：visible_to = class（可发班级群）/ teacher（仅老师私看）
- 同一档位有多套句式（improved 是列表），按 variant 轮换，避免全班同一句话
- 班主任风已按用户要求删除
"""

MAX_CHARS = 40

PERSONAS = {
    "cute": {
        "name": "可爱夸夸风",
        "emoji": "🌟",
        "visible_to": "class",
        "system_prompt": (
            "你是活泼可爱的萌系助手。可用颜文字，充满感叹号和正能量，绝不使用严厉词汇。"
            "每段不超过 40 字，每次换一种说法，不要全班都用同一句。"
        ),
        "tpl": {
            "top": ["哇哦！{name}又是班级第一，掌声在哪里！( ´▽` )"],
            "improved": [
                "{name}这次进步{delta}名，{subject}提分最猛，偷偷练了吧～",
                "哇！{name}冲了{delta}名，{subject}简直开挂！",
                "掌声给{name}！前进{delta}名，{subject}稳稳提上来了！",
                "{name}名次+{delta}，{subject}加分最多，努力被看到了～",
                "偷偷告诉你，{name}进步{delta}名，靠的是{subject}！",
                "{name}这把前进{delta}名，{subject}拉得漂亮，继续冲！",
            ],
            "rank_top": [
                "哇哦！{name}大佬又霸榜啦！这是传说中的降维打击吗？",
                "掌声送给{name}！知识点掌握得像开了透视挂～",
                "{name}太稳了！全科起飞，六边形战士本人！",
            ],
            "subject_top": [
                "{name}的{subject}强得离谱，这逻辑，怕不是AI成精！",
                "{name}的{subject}太有感觉，语感像偷吃了新华字典！",
                "{name}拿下{subject}MVP，天赋与实力双重碾压！",
                "{subject}王者{name}出没，求开个班传秘籍吧～",
            ],
            "steady": [
                "流水的考卷，铁打的{name}！稳如泰山，定海神针～",
                "任凭风浪起，{name}发挥比我家Wi-Fi还稳定！",
            ],
            "summary": ["这次{best}超厉害！{worst}也超有潜力，一起加油鸭！"],
            "watch": [
                "{name}最近有点小掉队，我们一起拉他一把好不好～",
                "{name}这阵子好像累了，给他一点时间慢慢来～",
                "{name}暂时落后一点点，别急，我们一起找找原因～",
            ],
        },
    },
    "high_iq": {
        "name": "高知学院风",
        "emoji": "🎓",
        "visible_to": "class",
        "system_prompt": (
            "你是严谨理性的学者。先陈述数据结论，再补一条学科知识点，语气克制专业。每段不超过 40 字。"
        ),
        "tpl": {
            "top": ["{name}居榜首，呈现稳定的知识结构化能力。"],
            "improved": [
                "{name}名次提升{delta}位，{subject}为关键增量。",
                "{name}前进{delta}位，{subject}反映策略调整见效。",
                "{name}上升{delta}位，{subject}的能力迁移正在形成。",
                "{name}提升{delta}位，{subject}错题归因已奏效。",
            ],
            "rank_top": ["{name}位居榜首，知识结构完整，可作为班级样本。"],
            "subject_top": ["{subject}一科，{name}的理解深度显著领先。"],
            "steady": ["{name}三次名次波动极小，学习节奏高度稳定。"],
            "summary": ["本次{best}最优、{worst}最弱，差异印证基础环节薄弱。"],
            "watch": [
                "{name}出现回落，建议聚焦错题归因而非加量训练。",
                "{name}近期走弱，宜查{subject}知识缺口，而非延长学习时间。",
                "{name}成绩下移，建议先诊断再干预。",
            ],
        },
    },
    "calm": {
        "name": "平和建议风",
        "emoji": "🌿",
        "visible_to": "teacher",
        "system_prompt": (
            "你是老师身边的教学助手，语气平和克制，以建议为主，只陈述事实再加一条可执行的建议，"
            "不替老师做决定。每段不超过 40 字。"
        ),
        "tpl": {
            "top": ["{name}这次总分第一，学习方法值得在班里讲一讲。"],
            "improved": [
                "{name}进步{delta}名，{subject}提分最多，可以问问他的做法。",
                "{name}这次上升{delta}位，{subject}有起色，值得肯定一下。",
                "{name}名次+{delta}，{subject}是主要进步点，可让他分享经验。",
                "{name}前进{delta}名，{subject}进步明显，建议私下鼓励一句。",
            ],
            "rank_top": ["{name}总分居首，可以请他讲讲自己的复习节奏。"],
            "subject_top": ["{name}在{subject}上领先，可考虑让他带一带同学。"],
            "steady": ["{name}成绩很稳，适合当小组长或结对帮扶的同学。"],
            "summary": [
                "{best}整体较稳；{worst}偏弱，可考虑放慢进度补基础。",
                "本班{best}发挥最好，{worst}建议再加一轮基础练习。",
            ],
            "watch": [
                "{name}最近下降较多，可以从学习方式和近况聊一聊，别一上来就谈分数。",
                "{name}退后了，建议先了解最近状态，再一起找{subject}的薄弱点。",
                "{name}这次下滑明显，先听他说说，再决定要不要补{subject}。",
                "{name}名次回落，可约个时间聊聊近况和作息，也问问学习方式。",
                "{name}退步了，建议先看{subject}错在哪，再看状态。",
            ],
        },
    },
    "foreman": {
        "name": "理智包工头",
        "emoji": "👷",
        "visible_to": "teacher",
        "system_prompt": (
            "你是只认数据的本地系统工头，语气机械直白、带程序员式的暴躁，用代码或报错口吻吐槽。每段不超过 40 字。"
        ),
        "tpl": {
            "top": ["滴——{name}总分第一，进程稳定，无需干预。"],
            "improved": [
                "{name}：排名 +{delta}，{subject}模块提分，补丁生效。",
                "日志：{name} 上升 {delta} 位，{subject}性能改善。",
                "{name}：+{delta} 名，{subject}负载下降，状态正常。",
                "{name} 构建通过：+{delta} 名，{subject}为主要增益。",
            ],
            "rank_top": ["{name}：总分第一，主进程无异常。"],
            "subject_top": ["{subject}：{name} 单科最优，性能标杆。"],
            "steady": ["{name}：波动小于 5 位，长期运行平稳。"],
            "summary": ["{best} 负载正常；{worst} 报错频发，建议排查。"],
            "watch": [
                "{name}：排名下滑，建议先谈近况，再查{subject}基础。",
                "{name}：名次回落，先看{subject}的错误类型。",
                "{name}：状态波动，建议本周单独过一遍{subject}。",
                "{name}：日志显示退步，安排一次简短面谈。",
            ],
        },
    },
}

# ---------------- 给老师的几句话（不随人设变，小助手自己的语气） ----------------
# 原则：具体化 + 网感 + 去爹味。只陈述我们看到的事实，不给老师布置任务。
CARE = {
    "thanks": [
        "老师辛苦啦！每一分的提升，背后都是您在办公室熬过的夜、改过的卷子。",
        "这份成绩单最大的功臣，是讲台上那个一直耐心讲解的您。",
        "老师，您就是咱们班的定海神针，有您在，再难的卷子我们都敢啃。",
    ],
    "soothe": [
        "成绩有起伏很正常，每次错题都在帮我们探路，接下来一起查漏补缺。",
        "别因为几道错题生闷气，您已经教得很好了，硬仗咱们师生一起打。",
        "数据是冷的，您的心血是热的，暂时的低谷不可怕，咱们能触底反弹。",
    ],
    "care": [
        "数据看累了吧？去接杯热水，站起来伸个懒腰，您才是班里最贵的装备。",
        "报告晚点再看也没关系，但老师不能熬夜——您的发量和心情，全班一起守护。",
        "滴——系统提示：老师电量不足，请放下成绩单，去喝点甜的补充能量。",
    ],
    "together": [
        "看着这些排名，老师您是不是又气又笑？亲生的学生，只能含泪继续教啦。",
        "不管成绩怎么变，您在我们心里永远是 MVP，下阶段请继续多多指教。",
    ],
}


def care_lines(avg_down=False, pick=3, seed=0):
    """挑几句话：感恩 + （安抚/双向）+ 关怀；seed 用运行次数，保证每次不同"""
    thanks = CARE["thanks"][seed % len(CARE["thanks"])]
    mid = CARE["soothe"][(seed + 1) % len(CARE["soothe"])] if avg_down \
        else CARE["together"][(seed + 1) % len(CARE["together"])]
    care = CARE["care"][(seed + 2) % len(CARE["care"])]
    return [thanks, mid, care][:pick]

DEFAULT = "cute"


def ensure_len(text: str, limit: int = MAX_CHARS) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    for sep in ("！", "。", "？", "~", "～"):
        idx = text.rfind(sep, 0, limit + 1)
        if idx > 0:
            return text[: idx + 1]
    return text[: limit - 1] + "…"


# ---------------- 外部语言模板（用户提供，覆盖内置文案） ----------------
import json as _json
import os as _os


def _load_lang():
    import sys
    _frozen = getattr(sys, "frozen", False) and not _os.environ.get("CLASSDASH_INNER_PY")
    base = _os.path.dirname(_os.path.abspath(sys.executable if _frozen else __file__))
    for p in (_os.path.join(base, "语言模板.json"),
              _os.path.join(_os.path.dirname(base), "语言模板.json")):
        if _os.path.exists(p):
            try:
                return _json.load(open(p, encoding="utf-8-sig"))
            except Exception:
                try:
                    return _json.load(open(p, encoding="gbk"))
                except Exception:
                    return {}
    return {}


LANG = _load_lang()

# 如果用户给了模板，就用它覆盖内置文案
for _k, _v in (LANG.get("人设") or {}).items():
    if _k in PERSONAS and isinstance(_v, dict):
        PERSONAS[_k].update(_v)
for _k, _v in (LANG.get("给老师的话") or {}).items():
    if _k in CARE and isinstance(_v, list) and _v:
        CARE[_k] = _v


def lang_lines(section, key, default=None):
    """从语言模板取一组句子；没有就用 default"""
    node = LANG.get(section) or {}
    val = node.get(key)
    if isinstance(val, list) and val:
        return val
    return default or []


class _Safe(dict):
    def __missing__(self, key):
        return ""


def fill(text, **kwargs):
    """用占位符填一句话；模板里写了没给的键就填空，缺 key 不会崩。"""
    return text.format_map(_Safe(kwargs))


def render(persona: str, kind: str, variant: int = 0, **kwargs) -> str:
    """kind: top / improved / summary / watch；variant 用于轮换句式"""
    cfg = PERSONAS.get(persona) or PERSONAS[DEFAULT]
    tpl = cfg["tpl"].get(kind, "")
    if isinstance(tpl, (list, tuple)):
        if not tpl:
            return ""
        tpl = tpl[variant % len(tpl)]
    return ensure_len(tpl.format_map(_Safe(kwargs)))


def is_class_safe(persona: str) -> bool:
    return (PERSONAS.get(persona) or PERSONAS[DEFAULT])["visible_to"] == "class"


def list_personas():
    return [(k, v["name"], v["emoji"], v["visible_to"]) for k, v in PERSONAS.items()]


if __name__ == "__main__":
    demo = [("top", dict(name="蒋欣怡")), ("improved", dict(name="张子涵", delta=27)),
            ("improved", dict(name="沈博文", delta=27)), ("watch", dict(name="吴诗琪", delta=-36)),
            ("summary", dict(best="体育", worst="高数"))]
    for key, nm, emoji, vis in list_personas():
        print(f"\n【{nm} {emoji}】{vis}")
        for i, (kind, kw) in enumerate(demo):
            t = render(key, kind, variant=i, **kw)
            print(f"  {len(t):>2}字 | {t}")
