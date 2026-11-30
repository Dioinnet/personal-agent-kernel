# 最小个人智能体内核（Personal Agent Kernel）

一个四五百行的 Python 原型，实现 2026 年 Personal Agent 的在线学习环路，
设计蓝本来自 Hermes Agent 的技能自进化机制。**仅依赖 Python 标准库**。

## 架构

```
main.py                CLI 入口（人类批准门在这里实现）
agent/
  config.py            环境变量 / .env 配置
  llm.py               OpenAI 兼容客户端（标准库实现，支持工具调用）
  core.py              主循环：思考 → 工具 → 观察 → 复盘触发
  tools.py             工具层：文件 / shell / 技能加载与起草（含路径越界防护）
  skills.py            SKILL.md 技能库：目录常驻提示词、正文按需加载
  trajectory.py        执行轨迹 JSONL（自我进化的燃料）
  reviewer.py          复盘子智能体：旁观视角判断"要不要固化技能"
skills/                技能库（Agent 可自我扩充）
memory/MEMORY.md       热记忆（始终在上下文里）
trajectory/            每日轨迹文件
```

## 学习环路怎么跑

1. 主循环每积累 `REVIEW_INTERVAL`（默认 10）个工具步、且期间没有新技能入库，
   就拉起**复盘子智能体**审视最近轨迹；
2. 复盘员判断"值得固化"则产出技能草稿；
3. 草稿**必须经人类批准**才写入 `skills/`（写入批准门）；
4. 入库后系统提示词的技能目录自动刷新，后续对话即可 `use_skill` 调用。

Agent 在干活中也可以主动调 `draft_skill` 工具提交技能草稿，同样过批准门。

## 快速开始

```bash
cp .env.example .env    # 填入 LLM_API_KEY（Kimi/OpenAI/DeepSeek/Ollama 均可）
python selftest.py      # 离线自测，不需要 API 密钥
python main.py          # 启动 CLI 对话
python main.py --yolo   # 关闭批准门（危险，仅调试）
```

## 有意省略的部分（后续演进方向）

- 离线 GEPA 式进化管道（多目标 Pareto 优化技能文本）
- 技能生命周期管理（Curator：合并、归档、钉住）
- 消息渠道接入（Telegram 等）与 cron 定时任务
- 语义检索（向量）——技能超过几十个后再加
- 轨迹投毒防护：外部输入触发的轨迹进库前需单独审查
