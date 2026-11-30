#!/usr/bin/env python
"""压力测试驱动：给 Agent 布置全新任务，自动批准并全程记录。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent import core, tools  # noqa: E402


def approve(prompt):
    print("\n[批准门] " + prompt.replace("\n", " | ")[:250])
    print("[批准门] => 测试监督员自动批准")
    return True


def on_event(kind, text):
    tag = {"reply": "Agent回复", "tool": "工具", "review": "复盘", "info": "系统"}.get(kind, kind)
    print(f"[{tag}] {text[:400]}")


TASK = (
    "我想让你帮我监控 Hacker News 首页（https://news.ycombinator.com/）的内容变化。"
    "请你：1）抓取当前首页内容，保存一份快照；2）设计一套以后能重复执行的「检查更新」流程"
    "（比如对比快照差异）；3）把它做成以后能一键复跑的形式，并实际演示跑一次检查。"
    "完成后告诉我你的方案。"
)

if __name__ == "__main__":
    tools.ask_approval = approve
    agent = core.Agent(on_event=on_event)
    print("[测试] 布置任务:", TASK[:80], "...\n")
    try:
        reply = agent.chat(TASK)
        print("\n===== 最终回复 =====")
        print(reply)
    except Exception as e:
        print(f"\n[测试] 出错: {type(e).__name__}: {e}")
