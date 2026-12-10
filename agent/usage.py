"""token 用量与成本记录：每次 API 调用的消耗落盘 + 会话内累计。

API 每次响应都带 usage（prompt_tokens/completion_tokens），这里接住它：
- 追加写入 state/usage.jsonl（长期账本，可离线分析每周烧了多少）
- 会话内累计，每轮结束展示"本轮消耗 + 累计"

费用估算需要在 .env 里配单价（不同模型价格不同，不配就只显示 token）：
    LLM_PRICE_IN_PER_M=40    # 输入每百万 token 多少元
    LLM_PRICE_OUT_PER_M=80   # 输出每百万 token 多少元
"""
import json
import os
import time
from pathlib import Path

USAGE_FILE = Path(__file__).resolve().parent.parent / "state" / "usage.jsonl"

PRICE_IN = float(os.getenv("LLM_PRICE_IN_PER_M", "0"))
PRICE_OUT = float(os.getenv("LLM_PRICE_OUT_PER_M", "0"))


class UsageTracker:
    def __init__(self):
        self.calls = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    def record(self, usage):
        """记录一次 API 调用的用量（落盘 + 累计）。"""
        if not usage:
            return
        p = int(usage.get("prompt_tokens", 0))
        c = int(usage.get("completion_tokens", 0))
        self.calls += 1
        self.prompt_tokens += p
        self.completion_tokens += c
        USAGE_FILE.parent.mkdir(exist_ok=True)
        with USAGE_FILE.open("a", encoding="utf-8") as f:
            f.write(json.dumps({
                "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
                "prompt_tokens": p, "completion_tokens": c,
            }, ensure_ascii=False) + "\n")

    @property
    def total_tokens(self):
        return self.prompt_tokens + self.completion_tokens

    def cost_text(self, prompt=None, completion=None):
        """配了单价就返回费用文本，否则空字符串。"""
        if not (PRICE_IN or PRICE_OUT):
            return ""
        p = self.prompt_tokens if prompt is None else prompt
        c = self.completion_tokens if completion is None else completion
        cost = p * PRICE_IN / 1e6 + c * PRICE_OUT / 1e6
        return f"，约 ¥{cost:.3f}"
