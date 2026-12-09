---
name: hn-algolia-weekly-news-fetch
description: 当需要按日期区间抓取真实、可溯源的科技/AI 新闻原始素材（如逐周回溯多期周报），尤其是在 shell 内建命令超时、需要判断环境是否可用的受限执行环境里时使用。
created: 2026-11-30
times_used: 0
success: 0
fail: 0
last_used: null
status: active
---

# 按周抓取真实新闻素材（HN Algolia + 受限 shell 排障）

## 何时使用
- 要产出「回溯最近 N 周」或「每周一期」的行业周报/新闻综述，需要**真实、带日期、可溯源**的原始条目，而不是凭模型记忆编造。
- 执行环境里 shell 命令疑似不可用（超时），需要先判定到底是环境坏了还是个别命令坏了。

## 0. 先给 shell 探活，别急着宣布环境不可用
```bash
echo ok
```
- 返回 `ok` ⇒ shell 本身可用，**不要**据此得出「无法联网/无法确认日期」的结论，更不要把问题甩回给用户让其三选一。
- 经验坑：`date '+%Y-%m-%d %A'` 这类命令、以及把 `date` 和多个 `curl` 用 `&&`/`;` 串成一条长命令，会触发 60s TimeoutExpired。
- 规则：**一次 shell 调用只跑一条短命令**；每条命令自带超时（网络请求 timeout=15），避免整条调用被 60s 上限吃掉。

## 1. 用 Python 拿当前日期（替代 `date`）
```bash
python -c "import datetime; print(datetime.date.today())"
```
以打印出的真实日期为锚点倒推周区间，不要用训练知识里的"今天"。

## 2. 用 Python urllib 探网（替代 curl）
```bash
python -c "import urllib.request; r=urllib.request.urlopen('https://hn.algolia.com/api/v1/search?query=AI&tags=story&hitsPerPage=1', timeout=15); print(r.status); print(r.read(300))"
```
看到 `200` + JSON 片段即确认外网可达。

## 3. 按日期区间取数：Algolia search_by_date
关键参数：
- 端点 `https://hn.algolia.com/api/v1/search_by_date?tags=story`
- `numericFilters=created_at_i>{start_ts},created_at_i>{end_ts}` 用 Unix 秒切片（END 取**开区间**，避免相邻周重复）
- 再加 `points>120`（或 150）过滤噪声；`hitsPerPage=100`，必要时翻页 `page=0,1,2...`
- 每条命中保留：`created_at`、`points`、`objectID`、`title`、`url` —— objectID 可拼 `https://news.ycombinator.com/item?id={objectID}` 作为溯源链接。

先用一条 `python -c` 打通全链路（打印 nbHits 和前几条），确认字段和量级后再脚本化。

## 4. 沉淀成可复用脚本，别每次重写长 one-liner
落盘 `tools/fetch_week.py`：
```
Usage: python tools/fetch_week.py START END [min_points]
Dates: YYYY-MM-DD (END exclusive)
```
职责：拼 URL → urllib 拉取（timeout=15，失败重试/降级）→ 原始 JSON 存 `tools/data/hn_{START}_{END}.json` → stdout 打印 `total=N saved=...` 和按 points 排序的 `日期 分数 id | 标题 | url` 列表。

**原始 JSON 必须落盘**：后续写稿、核对、去重都读本地文件，不重复打网络。

## 5. 逐周循环
```bash
python tools/fetch_week.py 2026-10-12 2026-10-19 120
python tools/fetch_week.py 2026-10-19 2026-10-26 120
python tools/fetch_week.py 2026-10-26 2026-11-02 120
...
```
- 一周一条命令，串行执行，每条通常 5~60s；单周命中量参考：points>120 时约 260~300 条。
- 某周超时不要重跑整批，只补那一周；必要时调高 min_points 或分页缩小单次负载。

## 6. 从原始池到周报素材
- 按标题/域名筛 AI/Agent 相关（deepmind.google、anthropic.com、huggingface.co、mistral.ai、openai.com、sec.gov、wsj.com 等），剔除纯生活/政治/怀旧帖。
- HN 只是**入口和热度信号**，不是事实来源：正式引用前回到官方公告/原文核实关键数字与日期。
- HN 偏英文技术圈，硬件、各国政策、中国市场覆盖不足，需另行补源（官方博客、监管公告）。
- 每条最终成稿保留：原始链接 + 日期 + 摘要 + 技术原理 + 意义发散（正文结构见 ai-international-weekly-report 技能）。

## 红线
- 拿不到真实数据时**不要凭记忆写"近期新闻"**；但也不要在 `echo ok` 已成功的情况下就宣称环境不可用——先按上面第 0~2 步逐层排障。
