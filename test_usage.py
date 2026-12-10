# -*- coding: utf-8 -*-
"""成本仪表盘测试：模拟 API 返回 token 用量，验证记账、事件展示、落盘、不污染对话历史。"""
import json
from pathlib import Path
from agent import core, usage

USAGE_FILE = Path("state/usage.jsonl")
before_lines = len(USAGE_FILE.read_text(encoding="utf-8").splitlines()) if USAGE_FILE.exists() else 0

events = []
def on_event(kind, text):
    events.append((kind, text))

agent = core.Agent(on_event=on_event)

# 打桩：假装模型直接回了句 "ok"，并带回了用量数据（模拟真实 API 的 usage 字段）
def fake_chat(messages, tools=None):
    return {"content": "ok", "_usage": {"prompt_tokens": 100, "completion_tokens": 20}}

orig = core.llm.chat
core.llm.chat = fake_chat
try:
    agent.chat("hi")
finally:
    core.llm.chat = orig

usage_events = [t for k, t in events if k == "usage"]
assert usage_events, "没有发出 usage 事件"
assert "输入 100" in usage_events[0] and "输出 20" in usage_events[0], f"用量数字不对: {usage_events[0]}"
print(f"[通过] usage 事件内容: {usage_events[0]}")

after_lines = len(USAGE_FILE.read_text(encoding="utf-8").splitlines()) if USAGE_FILE.exists() else 0
assert after_lines == before_lines + 1, "usage.jsonl 没有新增记录"
last = json.loads(USAGE_FILE.read_text(encoding="utf-8").splitlines()[-1])
assert last["prompt_tokens"] == 100 and last["completion_tokens"] == 20
print(f"[通过] usage.jsonl 已落盘: {last}")

for m in agent.messages:
    assert "_usage" not in str(m.get("content", "")), "对话历史里残留了 _usage"
    if m.get("tool_calls"):
        for c in m["tool_calls"]:
            assert "_usage" not in json.dumps(c)
print("[通过] 对话历史无 _usage 残留")

# 再调一次，验证「本轮增量」只算本轮
events.clear()
def fake_chat2(messages, tools=None):
    return {"content": "ok2", "_usage": {"prompt_tokens": 50, "completion_tokens": 5}}
core.llm.chat = fake_chat2
try:
    agent.chat("again")
finally:
    core.llm.chat = orig
u2 = [t for k, t in events if k == "usage"][0]
assert "输入 50" in u2, f"第二轮增量算错了: {u2}"
print(f"[通过] 第二轮只算本轮增量: {u2}")
print("全部通过 ✓")
