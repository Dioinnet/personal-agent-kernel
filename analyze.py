# -*- coding: utf-8 -*-
"""离线复盘分析：把 trajectory/*.jsonl 变成一份"Agent 体检报告"。

回答四个问题：
1. 技能有没有被复用？（自我进化有没有产生复利）
2. 复盘员判断准不准？（固化/拒绝的比例与后续表现）
3. 工具哪里失败最多？（下一个该建的模块信号）
4. 人类批准门的负担有多重？（自动化空间在哪）

用法：python analyze.py [--save]
"""
import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TRAJ_DIR = ROOT / "trajectory"

# 自测产生的噪声记录（selftest.py 的模拟轨迹），统计时剔除
TEST_MARKERS = ("测试输入", "帮我建一个文件", "reviewed-skill", "演示流程",
                "dup-skill", "测试批准门", "复盘出的步骤")


def load_records():
    records = []
    for f in sorted(TRAJ_DIR.glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return records


def is_noise(r):
    c = str(r.get("content", ""))
    return any(m in c for m in TEST_MARKERS)


def parse_ts(r):
    try:
        return datetime.strptime(r["ts"], "%Y-%m-%d %H:%M:%S")
    except Exception:
        return None


def main():
    records = load_records()
    real = [r for r in records if not is_noise(r)]
    noise_n = len(records) - len(real)

    out = []
    def p(s=""):
        print(s)
        out.append(s)

    p("# 🧠 Agent 离线复盘报告")
    p(f"生成时间：{datetime.now():%Y-%m-%d %H:%M}　轨迹记录：{len(real)} 条（剔除自测噪声 {noise_n} 条）")

    # ---------- 0. 总览 ----------
    kinds = Counter(r["kind"] for r in real)
    sessions = sum(1 for r in real if r["kind"] == "user")
    p("\n## 0. 总览")
    p(f"- 用户对话轮次：{sessions}　工具调用：{kinds.get('tool_call', 0)}　复盘事件：{kinds.get('review', 0)}")

    # ---------- 1. 技能复用 ----------
    p("\n## 1. 技能复用（自我进化是否产生复利）")
    use_calls = [r for r in real if r["kind"] == "tool_call" and "use_skill" in r["content"]]
    skill_uses = Counter()
    for r in use_calls:
        m = re.search(r'"name":\s*"([^"]+)"', r["content"])
        if m:
            skill_uses[m.group(1)] += 1
    lib = {s.stem for s in (ROOT / "skills").glob("*.md")}
    used = set(skill_uses)
    p(f"- use_skill 调用 {len(use_calls)} 次，分布：{dict(skill_uses) or '无'}")
    p(f"- 技能库 {len(lib)} 张卡片，被复用过 {len(used & lib)} 张，未被复用：{sorted(lib - used) or '无'}")
    reuse_rate = len(used & lib) / len(lib) * 100 if lib else 0
    p(f"- **技能复用率：{reuse_rate:.0f}%**")

    # ---------- 2. 复盘员表现 ----------
    p("\n## 2. 复盘员判断质量")
    proposals = []
    for r in real:
        if r["kind"] != "review":
            continue
        c = r["content"]
        if "已批准入库" in c or "被拒绝" in c:
            continue  # 审批结果记录，下面单独统计
        m = re.search(r'"worth_saving":\s*(true|false)', c)
        if m:
            name_m = re.search(r'"name":\s*"([^"]*)"', c)
            proposals.append((r["ts"], m.group(1) == "true",
                              name_m.group(1) if name_m else "?"))
    approved = [r for r in real if r["kind"] == "review" and "已批准入库" in r["content"]]
    rejected = [r for r in real if r["kind"] == "review" and "被拒绝" in r["content"]]
    yes = [x for x in proposals if x[1]]
    no = [x for x in proposals if not x[1]]
    p(f"- 复盘触发 {len(proposals)} 次：提议固化 {len(yes)} 次，主动拒绝 {len(no)} 次")
    if no:
        p(f"  拒绝记录（防膨胀）：{[x[2] or '(未命名)' for x in no]}")
    p(f"- 人类审批：批准 {len(approved)} 次，拒绝 {len(rejected)} 次")
    # 提议固化的技能后来有没有被复用（质量信号）
    for ts, _, name in yes:
        reused = skill_uses.get(name, 0)
        p(f"  · {name}：入库后被 use_skill 调用 {reused} 次")

    # ---------- 3. 工具失败分布 ----------
    p("\n## 3. 工具失败分布（下一个模块的信号）")
    fail_marks = ("出错", "失败", "超时", "Timeout", "Error", "拒绝", "FAIL")
    fails = Counter()
    calls = Counter()
    last_tool = {}
    for r in real:
        if r["kind"] == "tool_call":
            m = re.match(r"(\w+)\(", r["content"])
            if m:
                calls[m.group(1)] += 1
                last_tool[id(r)] = m.group(1)
        elif r["kind"] == "tool_result":
            tool = r.get("tool", "?")
            if any(mk in r["content"] for mk in fail_marks):
                fails[tool] += 1
    p("- 调用次数：" + (", ".join(f"{k} {v}" for k, v in calls.most_common()) or "无"))
    p("- 失败/异常分布：" + (", ".join(f"{k} {v}" for k, v in fails.most_common()) or "无"))
    if calls:
        total_fail = sum(fails.values())
        p(f"- 工具总失败率：{total_fail}/{sum(calls.values())} = {total_fail / sum(calls.values()) * 100:.0f}%")

    # ---------- 4. 批准门负担 ----------
    p("\n## 4. 人类批准门负担")
    refused = sum(1 for r in real if r["kind"] == "tool_result" and "用户拒绝" in r["content"])
    shell_calls = calls.get("shell", 0)
    p(f"- shell 命令审批 {shell_calls} 次，其中被拒绝 {refused} 次")
    p(f"- 若全部自动批准可省去 {shell_calls} 次打断；可考虑把高频无害命令（如 python tools/*.py）加白名单")

    # ---------- 5. 活动时间线 ----------
    p("\n## 5. 活动时间线")
    by_hour = Counter()
    for r in real:
        t = parse_ts(r)
        if t:
            by_hour[t.strftime("%m-%d %H时")] += 1
    for slot, n in sorted(by_hour.items()):
        p(f"- {slot} {'█' * min(n // 5, 40)} {n}")

    report = "\n".join(out) + "\n"
    if "--save" in sys.argv:
        out_dir = ROOT / "reports"
        out_dir.mkdir(exist_ok=True)
        path = out_dir / f"agent-review-{datetime.now():%Y%m%d-%H%M}.md"
        path.write_text(report, encoding="utf-8")
        print(f"\n已保存: {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
