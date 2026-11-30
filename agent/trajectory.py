"""执行轨迹：每一步追加写入 JSONL。

轨迹是自我进化的燃料——复盘、失败分析、离线进化全部建立在
"每一步的思考/工具调用/结果都被完整记录"这个前提上。
"""
import json
import time
from pathlib import Path

TRAJ_DIR = Path(__file__).resolve().parent.parent / "trajectory"


class Trajectory:
    def __init__(self):
        TRAJ_DIR.mkdir(exist_ok=True)
        self.path = TRAJ_DIR / (time.strftime("%Y%m%d") + ".jsonl")
        self.records = []

    def log(self, kind, content, **extra):
        rec = {
            "ts": time.strftime("%Y-%m-%d %H:%M:%S"),
            "kind": kind,  # user / assistant / tool_call / tool_result / review
            "content": content,
            **extra,
        }
        self.records.append(rec)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    def recent_text(self, limit=40):
        """最近 N 条轨迹的紧凑文本，喂给复盘子智能体。"""
        lines = []
        for r in self.records[-limit:]:
            c = r["content"]
            if not isinstance(c, str):
                c = json.dumps(c, ensure_ascii=False)
            lines.append(f"[{r['ts']} {r['kind']}] {c[:500]}")
        return "\n".join(lines)
