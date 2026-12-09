---
name: hn-frontpage-snapshot-diff-monitor
description: 当需要监控 HN 首页（或同类榜单页）的内容变化：抓快照、建立基准、做可一键复跑的差异检查并出报告时使用，尤其在 Windows 受限 shell 里 HTML 直抓失败需回退 Algolia/Firebase API 的场景。
created: 2026-11-30
times_used: 0
success: 0
fail: 0
last_used: null
status: active
---

# HN 首页快照-差异监控（hn-frontpage-snapshot-diff-monitor）

## 何时用
用户要求"监控某榜单页变化 / 存快照 / 以后重复检查更新"。已验证实现：`tools/hn_frontpage_monitor.py`，产物在 `tools/data/hn_frontpage/`。

## 一键复跑
```
python tools/hn_frontpage_monitor.py            # 抓取+存快照+对比上次+出报告
python tools/hn_frontpage_monitor.py --dry-run  # 只对比，不覆盖 latest 基准
```
首次运行自动建立基准（latest.json），之后每次输出：新增/掉出/排名变动/热度变动，并写 `report_<UTC>.md`。

## 关键设计（照抄可迁移到其他榜单页）
1. **数据源回退阶梯**（本机实测 news.ycombinator.com HTML 直抓 WinError 10060 超时）：
   - 首选 HTML 直抓（timeout 12s，gzip/deflate 解码，正则按 `<tr class='athing' id=...>` 切块解析 rank/title/url/score/comments）；
   - 回退 API：`hacker-news.firebaseio.com/v0/topstories.json` 取前 30 定**权威排名** + `hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=30` 一次请求补 title/points/num_comments，按 objectID 拼接；索引滞后的个别条目用 `/v0/item/<id>.json` 单条补抓（限 5 条防 shell 60s 超时）。
   - 快照里记录 `source` 字段，报告注明实际来源，保证可溯源。
2. **快照结构**：`{fetched_at(UTC), source, count, items:[{rank,id,title,url,points,comments}]}`；以 **id 为主键**做 diff（标题会改、rank 会变，id 稳定）。
3. **diff 四类**：新增（新 id）、掉出（旧 id 消失）、排名变动（rank 差，按幅度排序取前 10）、热度变动（points 差）。
4. **防御**：解析结果 <10 条视为结构变化/反爬，exit(2) 且**不写任何文件**，避免坏快照污染基准。
5. **落盘三件套**：历史 `snapshot_<ts>.json`（可回溯任意两次）、`latest.json`（下次基准）、`report_<ts>.md`（人读报告）。控制台只打摘要。

## Windows 受限 shell 注意
- 只用 `python 脚本.py` 单条命令；stdout 包 `io.TextIOWrapper(..., encoding='utf-8', errors='replace')`，否则 GBK 乱码。
- 每 URL timeout≤15s，总耗时留余量（shell 60s 上限）。
- 演示 diff：间隔 1-2 分钟重跑一次即可看到真实排名互换（Algolia points 有索引滞后，热度变动可能延迟显示，属正常）。

## 验收
- 首次运行打印 BASELINE 且 latest.json 有 ≥30 条真实标题；
- 第二次运行打印 DIFF 摘要且 report_*.md 四类栏目齐全；
- 全部数据来自真实抓取，无任何编造条目。
