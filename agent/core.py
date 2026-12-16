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
from . import compaction, reviewer, usage

ROOT = Path(__file__).resolve().parent.parent
MEMORY_FILE = ROOT / "memory" / "MEMORY.md"
STATE_DIR = ROOT / "state"
SESSION_FILE = STATE_DIR / "session.json"

# 交卷检查提示词：模型宣布"完成"时被强制注入，核对通过才算真完成
FINAL_CHECK_PROMPT = """【交卷前强制检查】先别宣布完成，按流程核对：
1. 重读一遍最初的任务要求，逐条列出它要求的最终状态（文件位置、文件名、内容、格式、数量）。
2. 用工具实际验证每一条（不要凭印象，要看真实状态）。
3. 检查有没有你产生的、任务没要求的中间产物（临时文件、编译产物、备份等），有就清理。
4. 发现不符或多余：立即用工具修正，修正后重新从第 1 步核对。
全部确认无误后，再回复最终结论（开头写"核对完成"）。"""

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
        self.usage = usage.UsageTracker()
        self._turn_start = (0, 0)  # 本轮对话开始时的 (输入, 输出) token 快照
        self.steps_since_skill = 0
        self.skills_used_recent = []  # 本复盘区间内 use_skill 成功加载的技能名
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
            self.skills_used_recent = restore.get("skills_used_recent", [])

    # ---------- 断点存档 ----------
    def _checkpoint(self):
        """把会话状态落盘。系统提示词不存（恢复时重新生成，保证技能目录最新）。"""
        STATE_DIR.mkdir(exist_ok=True)
        data = {
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "steps_since_skill": self.steps_since_skill,
            "skills_used_recent": self.skills_used_recent,
            "messages": self.messages[1:],
        }
        # 存档瘦身（2026-12-10）：旧工具结果截断后再落盘。
        # 存档只用于恢复对话；大输出原文在 trajectory 可查，不必重复保存。
        slim = []
        for m in data["messages"]:
            c = m.get("content") or ""
            if m.get("role") == "tool" and isinstance(c, str) and len(c) > 1500:
                m = dict(m, content=c[:1500] + "\n[存档截断：原文见 trajectory]")
            slim.append(m)
        data["messages"] = slim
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
        self._skill_housekeeping()
        self.traj.log("user", user_text)
        self.messages.append({"role": "user", "content": user_text})
        self._turn_start = (self.usage.prompt_tokens, self.usage.completion_tokens)
        self._turn_had_tools = False      # 本轮是否干过真活（触发过工具）
        self._final_check_done = False    # 本轮交卷检查是否已做（每轮只做一次）
        return self._loop()

    # ---------- 技能状态巡检（P1） ----------
    _STATUS_LABEL = {"probation": "留岗察看", "retired": "退休归档", "active": "复职"}

    def _skill_housekeeping(self):
        """每轮对话入口和复盘落账后巡检技能状态。纯本地判断，不调模型。
        有状态变化则写轨迹、提示用户、刷新系统提示词里的技能目录。"""
        try:
            transitions = skills.evaluate_transitions()
        except Exception as e:
            self.traj.log("skill", f"技能状态巡检出错: {type(e).__name__}: {e}")
            return
        for name, frm, to, reason in transitions:
            self.traj.log("skill", f"技能 {name}: {frm} → {to}（{reason}）")
            self.on_event("info", f"技能卡 {name} 已{self._STATUS_LABEL.get(to, to)}：{reason}")
        if transitions:
            self.messages[0]["content"] = SYSTEM_PROMPT.format(
                hot_memory=_load_hot_memory(), catalog=skills.catalog_text()
            )

    # ---------- 主循环 ----------
    def _loop(self):
        while True:
            # 外部中止信号（如考场收卷）：立刻停，防止幽灵线程继续调工具
            if getattr(self, "_stop_requested", False):
                self.traj.log("info", "收到外部停止信号，主循环中止")
                return "（已被外部中止）"
            self.on_event("thinking", "")  # 通知前端：开始等模型，可以转圈了
            self._compact_context()
            msg = llm.chat(self.messages, tools=tools.TOOL_SCHEMA)
            # 把本次 API 返回的 token 用量记账；pop 掉避免 _usage 混进对话历史发回 API
            self.usage.record(msg.pop("_usage", None))
            # 规范化后入历史，保证下一轮请求的 messages 合法
            record = {"role": "assistant", "content": msg.get("content") or ""}
            if msg.get("tool_calls"):
                record["tool_calls"] = msg["tool_calls"]
            self.messages.append(record)

            if not msg.get("tool_calls"):
                # 交卷检查硬机制（2026-12-16，Terminal-Bench 双框架同错教训：
                # 提示词里写"记得检查"无效，必须在流程上强制）
                # 触发条件：本轮干过真活（用过工具）且还没做过交卷检查
                if self._turn_had_tools and not self._final_check_done:
                    self._final_check_done = True
                    self.traj.log("check", "交卷检查：要求模型核对最终状态后再宣布完成")
                    self.on_event("info", "交卷前强制检查：核对最终状态…")
                    self.messages.append({"role": "user", "content": FINAL_CHECK_PROMPT})
                    continue  # 再走一轮主循环，这次检查通过才算完
                reply = msg.get("content") or ""
                # 本轮（含中间所有工具步）的 token 增量，回合结束时展示
                dp = self.usage.prompt_tokens - self._turn_start[0]
                dc = self.usage.completion_tokens - self._turn_start[1]
                self.on_event(
                    "usage",
                    f"本轮 token：输入 {dp} / 输出 {dc}；会话累计 {self.usage.total_tokens}{self.usage.cost_text()}",
                )
                self.traj.log("assistant", reply)
                self.on_event("reply", reply)
                self._checkpoint()  # 每轮结束存档
                return reply

            for call in msg["tool_calls"]:
                self._turn_had_tools = True
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                self.traj.log("tool_call", f"{name}({json.dumps(args, ensure_ascii=False)[:300]})")
                # 工具展示：有 reason 就显示人话解释，否则只列参数名
                label = args.get("reason") or ", ".join(args.keys())
                self.on_event("tool", f"{name}: {label}")

                t0 = time.time()
                result = tools.dispatch(name, args)
                self.on_event("tool_done", f"{name} 耗时 {time.time() - t0:.1f}s")
                self.traj.log("tool_result", result[:1000], tool=name)
                if name == "use_skill" and not result.startswith("技能不存在"):
                    self.skills_used_recent.append(args.get("name", ""))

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

    # ---------- 上下文压缩 ----------
    def _compact_context(self):
        """每次呼叫模型前检查工作台体积，超阈值就两层压缩。失败静默（不阻塞对话）。"""
        size = compaction.estimate_chars(self.messages)
        if size <= config.CTX_EVICT_CHARS:
            return
        traj_name = self.traj.path.name
        n = compaction.evict_tool_results(self.messages, traj_name)
        if n:
            self.traj.log("context", f"上下文 {size} 字符超阈值，回收 {n} 条旧工具结果")
            self.on_event("info", f"上下文压缩：回收 {n} 条旧工具结果（原文在 trajectory 可查）")
            size = compaction.estimate_chars(self.messages)
        if size <= config.CTX_SUMMARY_CHARS:
            return
        try:
            r = compaction.summarize_history(self.messages, traj_name)
        except Exception as e:
            self.traj.log("context", f"历史摘要失败: {type(e).__name__}: {e}")
            return
        if r:
            self.messages, summary = r
            self.traj.log("context", f"历史摘要压缩完成（{len(summary)} 字符）: {summary[:500]}")
            self.on_event("info", "上下文压缩：早期对话已压缩为摘要（原文在 trajectory 可查）")

    # ---------- 复盘 ----------
    def _review(self):
        self.on_event("review", "复盘子智能体正在审视最近的执行轨迹…")
        proposal = reviewer.review(self.traj.recent_text(), used_skills=self.skills_used_recent)
        if not proposal:
            self.traj.log("review", "复盘结果解析失败，跳过")
            self.skills_used_recent = []
            return

        self.traj.log("review", json.dumps(proposal, ensure_ascii=False)[:1000])

        # 技能功过落账：复盘员对本区间用过的卡逐个打分（P0 反馈环）
        feedback = proposal.get("skill_feedback") or []
        recorded = 0
        for item in feedback:
            if isinstance(item, dict) and item.get("outcome") in ("success", "fail"):
                skills.record_feedback(item.get("name", ""), item["outcome"])
                self.traj.log(
                    "review",
                    f"技能反馈 {item.get('name')}: {item['outcome']} — {item.get('note', '')}",
                )
                recorded += 1
        if recorded:
            self.on_event("info", f"复盘员已给 {recorded} 张用过的技能卡记功过（见卡片头部战绩）")
            self._skill_housekeeping()  # 记功过可能触发升降级，立即巡检
        self.skills_used_recent = []

        # 周报量规检查（2026-12-10 接入 _REVIEW.md）：复盘员按十项量规
        # 逐条判定本区间的周报工作，结果展示给用户并写轨迹留痕。
        check = proposal.get("rubric_check")
        if isinstance(check, dict) and check.get("applicable"):
            items = check.get("items") or {}
            judged = {k: v for k, v in items.items() if v in (0, 1)}
            got = sum(judged.values())
            fails = sorted((k for k, v in judged.items() if v == 0), key=int)
            summary = f"周报量规检查：可判定 {len(judged)} 项，达标 {got} 项"
            if fails:
                summary += f"；违反第 {'、'.join(fails)} 项"
            worst = check.get("worst_issue") or ""
            if worst:
                summary += f"。最刺眼问题：{worst}"
            self.on_event("review", summary)
            self.traj.log("review", f"rubric_check: {json.dumps(check, ensure_ascii=False)[:600]}")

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
