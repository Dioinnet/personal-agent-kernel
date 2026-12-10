# -*- coding: utf-8 -*-
"""W49 周报驱动：启动 Agent 布置 W49 任务，AI 监督员代管批准门。

批准策略（写死，不接受 Agent 辩解）：
- 含危险命令字眼（del/format/rmdir/shutdown 等）→ 一律拒绝
- 其余（基本是白名单内的 python tools/* 抓取脚本和技能入库）→ 打印后批准
全程打印，便于事后审计。
"""
import io
import re
import sys
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import core, tools  # noqa: E402

DANGER = re.compile(r"\b(del|erase|format|rmdir|rd|shutdown|reg\s|net\s+user|mkfs)\b", re.I)


def approve(prompt):
    print("\n[批准门] " + prompt.replace("\n", " | ")[:300])
    m = re.search(r"💻 实际命令：(.+)", prompt)
    cmd = m.group(1).strip() if m else ""
    if cmd and DANGER.search(cmd):
        print("[批准门] => 监督员拒绝：含危险命令")
        return False
    print("[批准门] => 监督员批准")
    return True


def on_event(kind, text):
    if kind == "thinking":
        return  # 无头运行不需要转圈提示
    if kind == "usage":
        print(f"[用量] {text}", flush=True)
        return
    if kind == "tool_done":
        print(f"[工具] {text}", flush=True)
        return
    tag = {"reply": "Agent回复", "tool": "工具", "review": "复盘", "info": "系统"}.get(kind, kind)
    print(f"[{tag}] {text[:500]}", flush=True)


TASK = (
    "请生成本期 AI 国际周报：第 8 期（2026-W49），覆盖 2026-11-30 ~ 2026-12-06（END 排他日期 2026-12-07）。"
    "先 use_skill 加载 ai-international-weekly-report 技能并严格照做；"
    "取数命令：python tools/fetch_week.py 2026-11-30 2026-12-07 120。"
    "成稿存到 reports/weekly/2026-W49_1130-1206.md，按 _TEMPLATE.md 五栏目，逐条附信源，"
    "结尾「展望与思考」之前先回看验证上期（reports/weekly/2026-W48_1123-1129.md）埋的伏笔"
    "（LeCun vs Dario、订阅信任危机、开源回摆、模型行为审计等）。"
    "完成后更新 memory/MEMORY.md 的项目状态，最后告诉我本期主线判断。"
)

if __name__ == "__main__":
    tools.ask_approval = approve
    agent = core.Agent(on_event=on_event)
    print("[驱动] 布置任务:", TASK[:80], "...\n", flush=True)
    try:
        reply = agent.chat(TASK)
        print("\n===== 最终回复 =====")
        print(reply)
    except Exception as e:
        print(f"\n[驱动] 出错: {type(e).__name__}: {e}")
