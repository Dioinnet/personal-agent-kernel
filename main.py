#!/usr/bin/env python
"""CLI 入口：python main.py [--yolo]

--yolo：关闭 shell 命令与技能入库的人类批准门（不推荐，仅供调试）。
"""
import argparse
import sys

from agent import core, tools


def main():
    parser = argparse.ArgumentParser(description="最小个人智能体内核")
    parser.add_argument("--yolo", action="store_true", help="关闭人类批准门（危险）")
    args = parser.parse_args()

    # ---- 人类批准门 ----
    if args.yolo:
        tools.ask_approval = None
        print("[警告] 已关闭人类批准门，Agent 可直接执行命令和写入技能")
    else:
        def approve(prompt):
            print("\n" + "=" * 60)
            print(prompt)
            print("=" * 60)
            return input("批准？[y/N] ").strip().lower() in ("y", "yes")
        tools.ask_approval = approve

    # ---- 事件展示 ----
    def on_event(kind, text):
        if kind == "tool":
            print(f"  [工具] {text}")
        elif kind == "review":
            print(f"\n  [复盘] {text}")
        elif kind == "info":
            print(f"  [系统] {text}")
        # reply 由主流程打印

    # ---- 断点恢复 ----
    restore_data = None
    saved = core.Agent.peek_checkpoint()
    if saved:
        n_msgs = len(saved.get("messages", []))
        print(f"检测到未完成的会话存档（{saved.get('saved_at', '?')} 保存，{n_msgs} 条消息）")
        ans = input("从断点恢复上次的对话？[y/N] ").strip().lower()
        if ans in ("y", "yes"):
            restore_data = saved
            print("已从断点恢复。\n")
        else:
            core.Agent.clear_checkpoint()
            print("已清除存档，开始全新会话。\n")

    agent = core.Agent(on_event=on_event, restore=restore_data)
    print("最小个人智能体已启动。输入 exit 退出。\n")

    while True:
        try:
            user_text = input("你: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user_text:
            continue
        if user_text.lower() in ("exit", "quit"):
            break
        try:
            reply = agent.chat(user_text)
        except Exception as e:
            print(f"Agent 出错: {type(e).__name__}: {e}\n")
            continue
        print(f"\nAgent: {reply}\n")


if __name__ == "__main__":
    sys.exit(main())
