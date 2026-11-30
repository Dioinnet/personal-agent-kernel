#!/usr/bin/env python
"""离线自测：不依赖 LLM API，验证内核各模块与完整学习环路。

运行：python selftest.py
原理：把 agent.llm.chat 替换为脚本化的假模型，
模拟 "用户提问 → Agent 调用工具 → 复盘触发 → 技能入库" 全链路。
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from agent import skills, tools, core, llm  # noqa: E402
from agent.trajectory import Trajectory  # noqa: E402

PASS, FAIL = "\033[32mPASS\033[0m", "\033[31mFAIL\033[0m"


def check(name, cond):
    print(f"  [{PASS if cond else FAIL}] {name}")
    return cond


def main():
    ok = True

    print("== 1. 技能库：保存 / 目录 / 按需加载 ==")
    skills.save_skill("demo-skill", "演示技能：何时使用它", "第一步……\n第二步……")
    catalog = skills.catalog_text()
    ok &= check("技能入库后出现在目录", "demo-skill" in catalog)
    body = skills.load_skill("demo-skill")
    ok &= check("按需加载正文", body and "第一步" in body)

    print("== 2. 轨迹记录 ==")
    traj = Trajectory()
    traj.log("user", "测试输入")
    traj.log("tool_call", "list_dir()")
    text = traj.recent_text()
    ok &= check("轨迹可回放", "测试输入" in text and "list_dir" in text)
    ok &= check("轨迹已落盘 JSONL", traj.path.exists())

    print("== 3. 工具层安全：路径越界拦截 ==")
    try:
        tools.read_file("../../windows/system32/drivers/etc/hosts")
        ok &= check("路径越界应抛错", False)
    except PermissionError:
        ok &= check("路径越界被拦截", True)

    print("== 4. 完整学习环路（模拟 LLM）==")
    # 脚本化假模型：第一轮要求写文件，第二轮直接回复；复盘返回"值得固化"
    state = {"round": 0}
    tool_call_msg = {
        "role": "assistant",
        "content": "",
        "tool_calls": [{
            "id": "call_1",
            "type": "function",
            "function": {"name": "write_file",
                         "arguments": json.dumps({"path": "notes/hello.txt",
                                                  "content": "hello agent",
                                                  "reason": "测试：创建一个示例文本文件验证写入流程"})},
        }],
    }

    def fake_chat(messages, tools=None, **kw):
        if tools is None:  # 复盘调用（无工具）
            return {"role": "assistant", "content": json.dumps({
                "worth_saving": True, "name": "reviewed-skill",
                "description": "复盘固化的测试技能",
                "reason": "演示流程", "body": "复盘出的步骤……"})}
        state["round"] += 1
        return tool_call_msg if state["round"] == 1 else \
            {"role": "assistant", "content": "任务完成"}

    llm.chat = fake_chat  # 打补丁
    tools.ask_approval = lambda prompt: True  # 自动批准

    events = []
    agent = core.Agent(review_interval=1, on_event=lambda k, t: events.append((k, t)))
    reply = agent.chat("帮我建一个文件")
    ok &= check("主循环跑通并返回回复", reply == "任务完成")
    ok &= check("工具确实写入了文件", (ROOT / "notes" / "hello.txt").exists())
    ok &= check("复盘触发并固化了技能", skills.load_skill("reviewed-skill") is not None)
    ok &= check("轨迹记录了复盘事件", "review" in agent.traj.recent_text())
    tool_events = [t for k, t in events if k == "tool"]
    ok &= check("write_file 的解释显示在事件流",
                any("测试：创建一个示例文本文件" in t for t in tool_events))

    print("== 5. 批准门拒绝路径 ==")
    tools.ask_approval = lambda prompt: False
    result = tools.dispatch("draft_skill", {"name": "x", "description": "y", "body": "z"})
    ok &= check("拒绝后技能不入库", "拒绝" in result and skills.load_skill("x") is None)

    print("== 6. 技能去重 ==")
    tools.ask_approval = lambda prompt: True
    r1 = tools.dispatch("draft_skill", {"name": "dup-skill", "description": "d", "body": "步骤一二三"})
    ok &= check("首次入库成功", "已保存" in r1 and skills.load_skill("dup-skill") is not None)
    r2 = tools.dispatch("draft_skill", {"name": "dup-skill", "description": "y", "body": "步骤一二三"})
    ok &= check("相同内容重复提交被跳过", "跳过重复入库" in r2)
    r3 = tools.dispatch("draft_skill", {"name": "dup-skill", "description": "y",
                                      "body": "完全不同的内容：先做甲再做乙然后丙最后丁"})
    ok &= check("实质差异走更新审批", "已保存" in r3 and "甲" in (skills.load_skill("dup-skill") or ""))
    p = skills.SKILLS_DIR / "dup-skill.md"
    if p.exists():
        p.unlink()

    print("== 7. shell 批准门带人话解释 ==")
    captured = {}
    tools.ask_approval = lambda prompt: captured.setdefault("p", prompt) or True
    tools.dispatch("shell", {"command": "curl https://example.com",
                             "reason": "测试批准门：抓取示例网页验证网络，不修改任何文件"})
    ok &= check("批准弹窗包含解释", "测试批准门" in captured.get("p", ""))
    ok &= check("批准弹窗包含命令", "curl https://example.com" in captured.get("p", ""))

    print("== 8. 命令白名单 + 瞬时故障识别 ==")
    ok &= check("白名单命中 tools 脚本", tools._is_whitelisted("python tools/fetch_week.py 2026-11-01 2026-11-08"))
    ok &= check("白名单命中注释忽略", tools._is_whitelisted("echo hello"))
    ok &= check("破坏性命令不在白名单", not tools._is_whitelisted("python tools/x.py && del /q *"))
    ok &= check("陌生命令不在白名单", not tools._is_whitelisted("curl https://example.com"))
    ok &= check("瞬时故障识别：超时", tools._is_whitelisted.__module__ and any("WinError 10060" in m for m in tools.TRANSIENT_MARKS))
    ok &= check("瞬时故障识别：限流", any("429" in m for m in tools.TRANSIENT_MARKS))
    # 白名单命令不触发批准门
    def forbidden_approve(prompt):
        raise AssertionError("白名单命令不该弹批准门")
    tools.ask_approval = forbidden_approve
    r = tools.dispatch("shell", {"command": "echo whitelist-test", "reason": "验证白名单免审批"})
    ok &= check("白名单命令免审批执行", "whitelist-test" in r)
    tools.ask_approval = lambda prompt: True

    print("== 9. 断点存档与恢复 ==")
    saved = core.Agent.peek_checkpoint()
    ok &= check("对话后存档已生成", saved is not None and len(saved["messages"]) >= 3)
    if saved:
        restored_agent = core.Agent(on_event=lambda k, t: None, restore=saved)
        roles = [m["role"] for m in restored_agent.messages]
        ok &= check("恢复后系统提示词重建且历史完整",
                    roles[0] == "system" and roles[1] == "user"
                    and len(roles) == len(saved["messages"]) + 1)
        ok &= check("恢复的消息内容一致",
                    restored_agent.messages[1]["content"] == saved["messages"][0]["content"])
    core.Agent.clear_checkpoint()
    ok &= check("清除存档后不再有待恢复会话", core.Agent.peek_checkpoint() is None)

    print("\n" + ("全部通过 ✅" if ok else "存在失败项 ❌"))

    # 清理自测产物，避免污染真实技能库
    import shutil
    for f in ("demo-skill.md", "reviewed-skill.md"):
        p = skills.SKILLS_DIR / f
        if p.exists():
            p.unlink()
    shutil.rmtree(ROOT / "notes", ignore_errors=True)
    core.Agent.clear_checkpoint()  # 不留下测试会话存档

    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
