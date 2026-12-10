"""上下文压缩（compaction）：工作台快满时，把旧内容收回抽屉。

两层策略（对应 Claude Code 的 context editing + compaction 思想）：
1. 工具结果回收：较早的 tool 消息替换为占位符（原文在 trajectory/ 可溯源，
   工具结果"用过即贬值、可以再生"，是体积大头，最先回收）
2. 历史摘要：回收后仍超阈值时，把早期整轮对话交给模型压缩成摘要消息

红线：永远不拆散 assistant.tool_calls 与对应 tool 消息的配对，
压缩单位是"完整对话轮次"（从一条 user 消息到下一条 user 消息之前）。
"""
import json

from . import config, llm

EVICT_MARK = "[旧工具输出已回收"
KEEP_RECENT_TOOL_RESULTS = 6   # 最近几个工具结果保留原文
KEEP_RECENT_TURNS = 4          # 摘要时保留最近几轮完整对话
MIN_EVICT_LEN = 200            # 短结果不值得回收
SUMMARY_INPUT_CAP = 60000      # 送进摘要模型的文本上限

SUMMARY_PROMPT = """你是上下文压缩器。下面的对话历史即将从 Agent 的工作记忆中移除，请压缩成摘要，供 Agent 后续参考。

必须保留：
- 用户的明确需求、偏好、纠正过的做法
- 已做出的决定及其理由
- 关键结论、数据、文件路径、URL
- 未完成的待办和下一步计划

必须丢弃：寒暄、重复过程、已被后续覆盖的中间结论。

对话历史（原文见 trajectory/{traj_name}）：
{transcript}

直接输出摘要正文（分条列出），不要任何额外说明。"""


def estimate_chars(messages):
    """估算消息总体积（字符数）。粗算 3 字符 ≈ 1 token，够用于阈值判断。"""
    total = 0
    for m in messages:
        c = m.get("content")
        if isinstance(c, str):
            total += len(c)
        if m.get("tool_calls"):
            total += len(json.dumps(m["tool_calls"], ensure_ascii=False))
    return total


def evict_tool_results(messages, traj_name):
    """第一层：回收旧工具结果。就地修改，返回回收条数。"""
    tool_idx = [i for i, m in enumerate(messages) if m.get("role") == "tool"]
    old = tool_idx[:-KEEP_RECENT_TOOL_RESULTS] if len(tool_idx) > KEEP_RECENT_TOOL_RESULTS else []
    n = 0
    for i in old:
        c = messages[i].get("content") or ""
        if len(c) >= MIN_EVICT_LEN and not c.startswith(EVICT_MARK):
            messages[i]["content"] = (
                f"{EVICT_MARK}（原 {len(c)} 字符）]"
                f"该步输出已从上下文移除以节省空间；原文见 trajectory/{traj_name}，"
                f"如需内容请重新执行工具或查阅轨迹。"
            )
            n += 1
    return n


def _turn_starts(messages):
    """每轮对话的起始下标（user 消息处）。messages[0] 是 system，不参与切分。"""
    return [i for i, m in enumerate(messages) if i > 0 and m.get("role") == "user"]


def _render(msgs):
    """把待压缩的消息渲染成可读文本供摘要（每条截断，防输入过长）。"""
    lines = []
    for m in msgs:
        c = m.get("content") or ""
        if m.get("tool_calls"):
            calls = "、".join(t["function"]["name"] for t in m["tool_calls"])
            c = (c + " " if c else "") + f"[调用工具: {calls}]"
        lines.append(f"[{m.get('role')}] {c[:1500]}")
    return "\n".join(lines)


def summarize_history(messages, traj_name):
    """第二层：早期整轮对话 → 一条摘要消息。

    返回 (新消息列表, 摘要文本)；轮次不足或摘要失败返回 None。
    切割点永远在 user 消息边界上，保证 tool_calls/tool 配对不被拆散。
    """
    starts = _turn_starts(messages)
    if len(starts) <= KEEP_RECENT_TURNS:
        return None
    cut = starts[-KEEP_RECENT_TURNS]
    head, tail = messages[1:cut], messages[cut:]
    if not head:
        return None
    prompt = SUMMARY_PROMPT.format(
        traj_name=traj_name, transcript=_render(head)[:SUMMARY_INPUT_CAP]
    )
    msg = llm.chat([{"role": "user", "content": prompt}], temperature=0.2)
    summary = (msg.get("content") or "").strip()
    if not summary:
        return None
    summary_msg = {
        "role": "user",
        "content": (f"【前情摘要】以下是系统把早期 {len(head)} 条消息压缩成的摘要"
                    f"（原文见 trajectory/{traj_name}）：\n\n{summary}"),
    }
    return [messages[0], summary_msg] + tail, summary
