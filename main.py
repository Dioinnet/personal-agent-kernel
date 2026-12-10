#!/usr/bin/env python
"""CLI 入口：python main.py [--yolo]

--yolo：关闭 shell 命令与技能入库的人类批准门（不推荐，仅供调试）。

界面设计：
- 等模型、跑工具、复盘分析时都有转圈动画 + 已用秒数（不再有空白期）
- ANSI 颜色区分角色：你=绿、Agent=青、工具=蓝、复盘=黄、系统=灰
- 符号按控制台编码自动降级（GBK 老终端用 ASCII 替代，不出现乱码）
"""
import argparse
import os
import sys
import threading
import time
import unicodedata

if os.name == "nt":
    os.system("")  # Win10+ 控制台启用 ANSI 转义序列（老终端自动忽略）

from agent import config, core, skills, tools  # noqa: E402

# ---------- 颜色 ----------
RESET = "\033[0m"
DIM = "\033[2m"
BOLD = "\033[1m"
GREEN = "\033[32m"
CYAN = "\033[36m"
BLUE = "\033[34m"
YELLOW = "\033[33m"
RED = "\033[31m"


def _supports(ch):
    try:
        ch.encode(sys.stdout.encoding or "utf-8")
        return True
    except (UnicodeEncodeError, LookupError):
        return False


# 符号表：优先用好看的，控制台编码不支持就降级
SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏" if _supports("⠋") else "|/-\\"
BAR = "│" if _supports("│") else "|"
TOP_L, TOP_R = ("┌", "┐") if _supports("┌") else ("+", "+")
BOT_L, BOT_R = ("└", "┘") if _supports("┘") else ("+", "+")
LINE = "─" if _supports("─") else "-"
TICK = "√" if _supports("√") else "[done]"
DIAMOND = "◆" if _supports("◆") else "*"
ARROW = "→" if _supports("→") else "->"


class Spinner:
    """单行转圈动画：等待期间持续提示「正在进行什么 + 已用几秒」。"""

    def __init__(self):
        self._stop = threading.Event()
        self._thread = None
        self._label = ""

    def start(self, label):
        self.stop()
        self._label = label
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        t0 = time.time()
        i = 0
        while not self._stop.is_set():
            frame = SPINNER[i % len(SPINNER)]
            elapsed = time.time() - t0
            sys.stdout.write(f"\r{DIM}{frame} {self._label}… {elapsed:.0f}s{RESET}  ")
            sys.stdout.flush()
            i += 1
            self._stop.wait(0.12)

    def stop(self):
        if self._thread:
            self._stop.set()
            self._thread.join()
            self._thread = None
            sys.stdout.write("\r" + " " * 50 + "\r")  # 清掉转圈行
            sys.stdout.flush()


def _w(s):
    """显示宽度：中文等宽字符在终端占 2 格，len() 只算 1，边框对齐必须用它。"""
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


def print_reply(text):
    """Agent 回复：顶部标题行 + 左侧竖线引用的开放样式。

    不画底框——回复长度不可控，固定宽度的闭合边框必然被长行冲破，
    开放引用式排版（Claude Code 同款）长文短文都整齐。
    """
    print(f"\n{CYAN}{TOP_L}{LINE * 2} {BOLD}Agent{RESET}")
    for ln in text.splitlines() or [""]:
        print(f"{CYAN}{BAR}{RESET} {ln}")
    print()  # 结尾空行代替底框，视觉上自然收尾


def print_panel(title, text, color):
    """带边框的闭合面板，用于审批提示等短文本。宽度按内容显示宽度自适应。"""
    lines = text.splitlines() or [""]
    width = min(76, max(_w(ln) for ln in lines + [title]) + 2)
    pad = max(2, width - _w(title) - 3)
    print(f"\n{color}{TOP_L}{LINE * 2} {BOLD}{title}{RESET}{color} {LINE * pad}{TOP_R}{RESET}")
    for ln in lines:
        print(f"{color}{BAR}{RESET} {ln}")
    print(f"{color}{BOT_L}{LINE * (width + 1)}{BOT_R}{RESET}\n")


def main():
    parser = argparse.ArgumentParser(description="最小个人智能体内核")
    parser.add_argument("--yolo", action="store_true", help="关闭人类批准门（危险）")
    args = parser.parse_args()

    spinner = Spinner()

    # ---- 人类批准门 ----
    if args.yolo:
        tools.ask_approval = None
        print(f"{YELLOW}[警告] 已关闭人类批准门，Agent 可直接执行命令和写入技能{RESET}")
    else:
        def approve(prompt):
            spinner.stop()
            print_panel("等待你的批准", prompt, YELLOW)
            ans = input(f"{YELLOW}批准？[y/N] {RESET}").strip().lower()
            ok = ans in ("y", "yes")
            print(f"{DIM}{'已批准' if ok else '已拒绝'}{RESET}")
            return ok
        tools.ask_approval = approve

    # ---- 事件展示 ----
    def on_event(kind, text):
        spinner.stop()
        if kind == "thinking":
            spinner.start("思考中")
            return
        if kind == "tool":
            print(f"  {BLUE}{ARROW} [工具] {text}{RESET}")
            spinner.start("执行工具")
        elif kind == "tool_done":
            print(f"  {DIM}{TICK} {text}{RESET}")
            spinner.start("思考中")
        elif kind == "review":
            print(f"\n  {YELLOW}{DIAMOND} [复盘] {text}{RESET}")
            spinner.start("复盘员分析中")
        elif kind == "info":
            print(f"  {DIM}· [系统] {text}{RESET}")
            spinner.start("工作中")
        elif kind == "usage":
            print(f"  {DIM}· [用量] {text}{RESET}")
            # 不重启 spinner：usage 事件在回合结束时发出，主流程马上要打印回复
        # reply 由主流程打印

    # ---- 断点恢复 ----
    restore_data = None
    saved = core.Agent.peek_checkpoint()
    if saved:
        n_msgs = len(saved.get("messages", []))
        print(f"{CYAN}检测到未完成的会话存档（{saved.get('saved_at', '?')} 保存，{n_msgs} 条消息）{RESET}")
        ans = input("从断点恢复上次的对话？[y/N] ").strip().lower()
        if ans in ("y", "yes"):
            restore_data = saved
            print(f"{DIM}已从断点恢复。{RESET}\n")
        else:
            core.Agent.clear_checkpoint()
            print(f"{DIM}已清除存档，开始全新会话。{RESET}\n")

    agent = core.Agent(on_event=on_event, restore=restore_data)

    # ---- 启动横幅（宽度按显示宽度算，中文占 2 格） ----
    n_skills = len(skills.list_skills())
    banner = f"个人智能体 · {config.MODEL} · 技能 {n_skills} 张"
    w = _w(banner)
    print(f"{CYAN}{TOP_L}{LINE * (w + 4)}{TOP_R}{RESET}")
    print(f"{CYAN}{BAR}{RESET}  {BOLD}{banner}{RESET}  {CYAN}{BAR}{RESET}")
    print(f"{CYAN}{BOT_L}{LINE * (w + 4)}{BOT_R}{RESET}")
    print(f"{DIM}输入 exit 退出{RESET}\n")

    while True:
        try:
            user_text = input(f"{GREEN}{BOLD}你 {ARROW}{RESET} ").strip()
        except (EOFError, KeyboardInterrupt):
            spinner.stop()
            print()
            break
        if not user_text:
            continue
        if user_text.lower() in ("exit", "quit"):
            break
        try:
            spinner.start("思考中")
            reply = agent.chat(user_text)
        except Exception as e:
            spinner.stop()
            print(f"\n{RED}Agent 出错: {type(e).__name__}: {e}{RESET}\n")
            continue
        spinner.stop()
        print_reply(reply)


if __name__ == "__main__":
    sys.exit(main())
