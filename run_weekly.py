# -*- coding: utf-8 -*-
"""每周定时周报驱动：由 scheduler.py 的 weekly-report 任务触发，也可手动跑。

和 run_w49.py 的区别：周区间自动按「上一 ISO 周（周一~周日）」计算，
无需逐周改驱动文件；成稿已存在则跳过（幂等，重复触发不会重写）。

批准门由 AI 监督员代管（无头运行没有真人在场）：
- 含危险命令字眼（del/format/rmdir/shutdown 等）→ 一律拒绝
- 其余（基本是白名单内的 python tools/* 抓取脚本和技能入库）→ 打印后批准
全程打印，便于事后审计；轨迹照常写入 trajectory/。
"""
import io
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parent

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


def last_iso_week(anchor=None):
    """返回锚定日期的上一 ISO 周：(周一, 周日, ISO 年, ISO 周号)。"""
    today = anchor or date.today()
    this_monday = today - timedelta(days=today.weekday())
    start = this_monday - timedelta(days=7)
    end = this_monday - timedelta(days=1)
    iso_year, iso_week, _ = start.isocalendar()
    return start, end, iso_year, iso_week


def main():
    start, end, iso_year, iso_week = last_iso_week()
    week_id = f"{iso_year}-W{iso_week:02d}"
    out = ROOT / "reports" / "weekly" / f"{week_id}_{start:%m%d}-{end:%m%d}.md"
    if out.exists():
        print(f"{week_id} 周报已存在（{out.name}），跳过。无新内容。")
        return

    prev_start, _, prev_year, prev_week = last_iso_week(start)
    prev_id = f"{prev_year}-W{prev_week:02d}"
    prev_file = f"reports/weekly/{prev_id}_{prev_start:%m%d}-{(start - timedelta(days=1)):%m%d}.md"

    task = (
        f"请生成本期 AI 国际周报：{week_id}，覆盖 {start} ~ {end}"
        f"（END 排他日期 {end + timedelta(days=1)}）。"
        "先 use_skill 加载 ai-international-weekly-report 技能并严格照做；"
        f"取数命令：python tools/fetch_week.py {start} {end + timedelta(days=1)} 120。"
        f"成稿存到 {out.relative_to(ROOT)}，按 _TEMPLATE.md 五栏目，逐条附信源；"
        f"结尾「展望与思考」之前先回看验证上期（{prev_file}）埋的伏笔，并埋下本期伏笔。"
        "完成后更新 memory/MEMORY.md 的项目状态。"
        "不要发布到博客（发布需用户另行确认）。最后告诉我本期主线判断。"
    )

    tools.ask_approval = approve
    agent = core.Agent(on_event=on_event)
    print(f"[驱动] 自动周报任务：{week_id}（{start} ~ {end}）\n", flush=True)
    try:
        reply = agent.chat(task)
        print("\n===== 最终回复 =====")
        print(reply)
    except Exception as e:
        print(f"\n[驱动] 出错: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
