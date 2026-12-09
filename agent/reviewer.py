"""复盘子智能体：旁观视角审视执行轨迹，决定是否值得固化技能。

关键思想（来自 Hermes Agent）：判断"要不要学"被外包给一个
独立的旁观者，而不是让干活的 Agent 边干边想——干活和复盘
是两种认知模式，拆开做质量更高，也缓解"自我表扬"偏差。
"""
import json

from . import llm, skills

REVIEW_PROMPT = """你是一个"复盘员"，独立于正在干活的 Agent。阅读它最近的执行轨迹，判断是否存在值得固化的可复用经验。

值得固化的信号：
- 完成了一个非平凡的多步流程，未来大概率重复
- 撞了坑（报错、走弯路）又找到了可行路径
- 用户纠正了它的做法

不值得固化的：一次性琐事、纯闲聊、已在技能目录覆盖的流程。

已知技能目录：
{catalog}

最近执行轨迹：
{trace}

第一项任务：判断要不要固化新技能（上面的标准）。

第二项任务：给用过的技能记功过。
本区间 Agent 用 use_skill 加载过的技能：{used_skills}
逐一回顾每张卡加载之后的轨迹：
- success：卡片经验明显帮上了忙（直接复用流程、避开了已知的坑、效率明显高于从头摸索）
- fail：照做之后仍踩了同一个坑，或卡片内容已明显过时/误导
- 拿不准的不要列，宁缺毋滥。

只输出 JSON，不要任何多余文字：
{{"worth_saving": true 或 false,
  "name": "kebab-case 技能名",
  "description": "一句话说明何时使用",
  "reason": "为什么值得/不值得",
  "body": "若值得：SKILL.md 正文，分步骤、可直接照做；若不值得则空字符串",
  "skill_feedback": [{{"name": "用过的技能名", "outcome": "success 或 fail", "note": "一句话依据"}}]，
  没有可判断的则给空列表 []}}"""


def review(trace_text, used_skills=None):
    """返回复盘结论 dict；解析失败返回 None。used_skills：本区间加载过的技能名列表。"""
    used = "、".join(used_skills) if used_skills else "（本区间没有加载任何技能）"
    prompt = REVIEW_PROMPT.format(catalog=skills.catalog_text(), trace=trace_text, used_skills=used)
    msg = llm.chat([{"role": "user", "content": prompt}], temperature=0.2)
    text = msg.get("content") or ""
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
