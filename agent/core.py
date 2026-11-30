"""Agent 主循环：思考 → 调工具 → 观察 → 再思考。

在线学习环路（对应 Hermes 的 in-agent learning loop）：
1. 热记忆（MEMORY.md）+ 技能目录常驻系统提示词
2. 主循环每积累 REVIEW_INTERVAL 个工具步且无新技能入库，
   拉起复盘子智能体审视轨迹（旁观者视角）
3. 复盘产出技能草稿后，必须过人类批准门才写入技能库
"""
import json
import time
from pathlib import Path

from . import config, llm, skills, tools
from .trajectory import Trajectory
from . import reviewer

ROOT = Path(__file__).resolve().parent.parent
MEMORY_FILE = ROOT / "memory" / "MEMORY.md"
STATE_DIR = ROOT / "state"
SESSION_FILE = STATE_DIR / "session.json"

SYSTEM_PROMPT = """你是一个常驻个人智能体，运行在本机项目目录中。

## 记忆
以下是你的长期记忆（热记忆，始终可见）：
{hot_memory}

## 技能目录（程序性记忆，按需用 use_skill 加载正文）
{catalog}

## 行为准则
1. 干活前先扫一眼技能目录，有相关技能先 use_skill 加载再做。
2. 遇到非平凡的多步流程、撞坑后找到的可行路径、或被用户纠正的做法，
   用 draft_skill 把流程整理成技能草稿（需人类批准才入库）。
3. 记住重要的事实用 write_file 追加到 memory/MEMORY.md。
4. 所有文件操作仅限项目目录内。
"""


def _load_hot_memory():
    if MEMORY_FILE.exists():
        return MEMORY_FILE.read_text(encoding="utf-8").strip() or "（空）"
    return "（空）"


class Agent:
    def __init__(self, review_interval=None, on_event=None, restore=None):
        """
        on_event(kind, text)：UI 回调，kind ∈
        reply / tool / review / info，便于 CLI 或未来的其他前端展示。
        restore：peek_checkpoint() 返回的存档 dict，传入则从断点恢复会话。
        """
        self.traj = Trajectory()
        self.steps_since_skill = 0
        self.review_interval = review_interval or config.REVIEW_INTERVAL
        self.on_event = on_event or (lambda kind, text: None)
        # 系统提示词总是重新生成（技能目录可能已更新），只恢复对话历史
        self.messages = [{
            "role": "system",
            "content": SYSTEM_PROMPT.format(
                hot_memory=_load_hot_memory(),
                catalog=skills.catalog_text(),
            ),
        }]
        if restore:
            self.messages.extend(restore.get("messages", []))
            self.steps_since_skill = restore.get("steps_since_skill", 0)

    # ---------- 断点存档 ----------
    def _checkpoint(self):
        """把会话状态落盘。系统提示词不存（恢复时重新生成，保证技能目录最新）。"""
        STATE_DIR.mkdir(exist_ok=True)
        data = {
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "steps_since_skill": self.steps_since_skill,
            "messages": self.messages[1:],
        }
        SESSION_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    @staticmethod
    def peek_checkpoint():
        """查看是否存在可恢复的存档；没有返回 None。"""
        if not SESSION_FILE.exists():
            return None
        try:
            data = json.loads(SESSION_FILE.read_text(encoding="utf-8"))
            return data if data.get("messages") else None
        except (json.JSONDecodeError, OSError):
            return None

    @staticmethod
    def clear_checkpoint():
        """用户选择不恢复时清除存档，避免下次又问。"""
        if SESSION_FILE.exists():
            SESSION_FILE.unlink()

    # ---------- 对外入口 ----------
    def chat(self, user_text):
        self.traj.log("user", user_text)
        self.messages.append({"role": "user", "content": user_text})
        return self._loop()

    # ---------- 主循环 ----------
    def _loop(self):
        while True:
            msg = llm.chat(self.messages, tools=tools.TOOL_SCHEMA)
            # 规范化后入历史，保证下一轮请求的 messages 合法
            record = {"role": "assistant", "content": msg.get("content") or ""}
            if msg.get("tool_calls"):
                record["tool_calls"] = msg["tool_calls"]
            self.messages.append(record)

            if not msg.get("tool_calls"):
                reply = msg.get("content") or ""
                self.traj.log("assistant", reply)
                self.on_event("reply", reply)
                self._checkpoint()  # 每轮结束存档
                return reply

            for call in msg["tool_calls"]:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                self.traj.log("tool_call", f"{name}({json.dumps(args, ensure_ascii=False)[:300]})")
                # 工具展示：有 reason 就显示人话解释，否则只列参数名
                label = args.get("reason") or ", ".join(args.keys())
                self.on_event("tool", f"{name}: {label}")

                result = tools.dispatch(name, args)
                self.traj.log("tool_result", result[:1000], tool=name)

                self.steps_since_skill += 1
                if name == "draft_skill" and "已保存" in result:
                    self.steps_since_skill = 0  # 新技能入库，重置复盘计数

                self.messages.append({
                    "role": "tool",
                    "tool_call_id": call["id"],
                    "content": result,
                })
                self._checkpoint()  # 每个工具结果后存档：崩了也能从这一步恢复

            # 复盘触发：积累足够步骤且期间没有新技能入库
            if self.steps_since_skill >= self.review_interval:
                self._review()
                self.steps_since_skill = 0

    # ---------- 复盘 ----------
    def _review(self):
        self.on_event("review", "复盘子智能体正在审视最近的执行轨迹…")
        proposal = reviewer.review(self.traj.recent_text())
        if not proposal:
            self.traj.log("review", "复盘结果解析失败，跳过")
            return

        self.traj.log("review", json.dumps(proposal, ensure_ascii=False)[:1000])
        if not proposal.get("worth_saving"):
            self.on_event("review", f"复盘结论：暂不固化（{proposal.get('reason', '')}）")
            return

        is_update = skills.skill_exists(proposal.get("name", ""))
        preview = (
            f"复盘员提议{'【更新】已有技能' if is_update else '固化新技能'}：\n"
            f"  名称: {proposal.get('name')}\n"
            f"  描述: {proposal.get('description')}\n"
            f"  理由: {proposal.get('reason')}\n"
            f"  正文:\n{proposal.get('body', '')[:1500]}\n批准入库？"
        )
        if tools.ask_approval and tools.ask_approval(preview):
            path = skills.save_skill(
                proposal["name"], proposal.get("description", ""), proposal.get("body", "")
            )
            self.on_event("info", f"复盘技能已入库: {path.relative_to(ROOT)}")
            self.traj.log("review", f"技能 {proposal['name']} 已批准入库")
            # 技能目录变了，刷新系统提示词
            self.messages[0]["content"] = SYSTEM_PROMPT.format(
                hot_memory=_load_hot_memory(), catalog=skills.catalog_text()
            )
        else:
            self.on_event("info", "复盘技能被拒绝，未入库")
            self.traj.log("review", f"技能 {proposal.get('name')} 被拒绝")
