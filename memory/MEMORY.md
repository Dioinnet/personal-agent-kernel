# 长期记忆（热记忆）

## 环境事实（2026-11-30 更新）
- shell 工具已恢复可用，但**外部二进制（date/curl 等）仍超时**；`python -c` 与 `python 脚本.py` 正常。
- 本机为 Windows，控制台 GBK 编码：python 输出中文/特殊字符需 `io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')`。
- 联网可用（urllib）：HN Algolia API、多数新闻站可达；HF/FT/部分官网超时或反爬（403/SSL/429）。
- **news.ycombinator.com HTML 直抓超时（WinError 10060）**；HN 数据走 API：Algolia `tags=front_page`（首页 30 条元数据）+ Firebase `topstories.json`（权威排名）均实测可达。
- 抓取要点：必须处理 gzip（否则乱码）、charset 检测；GitHub 页面正文在 <article> 标签内。
- 工具脚本（已验证）：tools/fetch_week.py（按周抓 HN 高分帖）、tools/fetch_article.py（抓正文）、tools/fetch_hn.py（抓 HN 评论佐证）、**tools/hn_frontpage_monitor.py（首页快照+diff 监控，一键复跑）**。原始数据在 tools/data/。
- **fetch_hn.py 只打印不落盘**（2026-12-08 确认）：输出会被工具截断，一次最多跑 3-4 个 ID，分批跑；别去文件系统找它的"保存文件"。
- 命令白名单在 command_whitelist.txt：`python tools/` 等前缀免审批；含 `&& ; | > < $` 等链式符号的命令一律需人工审批（防绕过）。shell 瞬时故障（超时/10060/429 等）会自动重试一次。
- 抓取失败名录（W49 实测）：NSA 官网 403、Reuters/NewRepublic/dwarkesh/HF/mistral.ai 超时、Reddit 10054、nextplatform 反爬、腾讯 hy.tencent.ai JS 渲染为空、calmatters 403。WSJ 付费墙可用 HN 评论里的 SEC 文件引文佐证。

## 当前项目状态
- AI 国际周报：**8 期已完成**（2026-10-12 ~ 2026-12-06），存于 reports/weekly/2026-W42..W49_*.md，待用户逐周审查。
- **第 8 期（W49，2026-12-08 编制）主线**：密码学危机周（NSA"立即迁移 PQC"2780 分 + Anthropic/OpenAI 联合声明承认未发布模型发现 ECC 弱点 + CIRG"galactic"降温评估）；开源回摆一周兑现（Amazon Ergo 首次开源 1.1T/55B、Qwen4-35B、MiniMax-M4、欧洲 Prelude 9B 全开放、Cloudflare Clairic）；NVIDIA 内控失守（国会证词"蓄意盲目"+季报延迟+Lutnick 报道）；订阅信任危机深化（Weli 封号、IEEE 越狱、token 税、GCP $76K 账单）。
- W49 回看 W48 伏笔：LeCun vs Dario ✅升级（NSA 考虑管制 AI 密码研究）；订阅信任 ✅深化（加州人工客服法案）；开源回摆 ✅强兑现（但主力变为云厂商商业策略，商品层/前沿层分裂）；模型行为审计 🔶部分（方法论扩散未成行业）；NVIDIA 政治背书判断被部分证伪（已记录修正）。
- **W49 埋的伏笔（第 9 期回看）**：①密码管制将以私下 MOU 而非立法落地（2027Q1 前）；②OpenAI 四维庞加莱反例两周内（12-19 前）见形式化或反驳；③NVIDIA 若重述收入则 AI 板块再定价；④内部模型能力披露惯例 vs pacing 协议成为不披露外衣。
- 模板：reports/weekly/_TEMPLATE.md（五栏目+技术原理+对比表+发散思考+信源标注）。
- 周报方法论：HN Algolia 按周检索（points>120）→ 关键词过滤 → 抓原文核验 → 抓不到用 HN 评论佐证并标注"未核验" → 逐条附信源；跨周伏笔回看验证。
- **HN 首页监控已上线（2026-11-30）**：`python tools/hn_frontpage_monitor.py` 一键抓取+对比+出报告；基准与历史快照、报告在 tools/data/hn_frontpage/（latest.json 为对比基准，--dry-run 不覆盖基准）。已实跑演示：70 秒内检测到 #27/#28 排名互换。
- 今天日期：2026-12-08（python datetime 确认）。inbox/20261130.md 的监控通知已在 W49 对话中汇报并纳入周报。

## 用户偏好
- 周报要求：分类清晰、面向国际、有对比性、合理摘要、技术原理总结、发散思考意义拓展；逐周生成供审查。
- 用户倾向让 agent 自行联网解决问题（"修复执行环境，要求你自行联网搜索"）。
- 用户看不懂原始命令，shell/write_file 调用必须带 reason 通俗解释（已内建于工具）。

## 定时任务与收件箱（2026-11-30 建立）
- `python scheduler.py` 常驻运行迷你调度器；任务定义在 jobs.json，状态在 scheduler_state.json，日志 scheduler.log。
- 当前任务：hn-monitor 每小时跑 tools/hn_frontpage_monitor.py，命中「新上榜 / 排名变动≥5」才通知。
- 通知写入 inbox/YYYYMMDD.md。**对话开始时先查看 inbox/ 今天是否有未读通知，有则主动汇报给用户。**

## 技能目录（程序性记忆，按需用 use_skill 加载正文）
- ai-international-weekly-report: AI 国际周报全流程（取数→核验→撰写→跨周伏笔）
- hn-algolia-weekly-news-fetch: 按日期区间抓 HN 高分帖原始素材
- web-article-fulltext-fetch-fallback: 网页正文抓取、乱码修复、失败回退、限流
- saved-article-text-extract-and-quote: 已保存网页的正文提取与精确引用
- hn-frontpage-snapshot-diff-monitor: HN 首页快照-差异监控（HTML 失败回退 Firebase+Algolia，一键复跑）
- batch-fetch-print-output-truncation-and-empty-save: 批量抓取只打印不落盘/输出截断/假成功的判定与分批策略
（2026-11-30 Curator 清理：删除测试残留 demo-skill/reviewed-skill，合并重复技能 ai-weekly-report-pipeline、windows-python-web-fetch）

## 行为准则
1. 干活前先扫技能目录，相关技能先 use_skill 加载。
2. 非平凡流程/撞坑路径/被纠正做法 → draft_skill 固化（需人类批准）。
3. 重要事实 write_file 追加到 memory/MEMORY.md。
4. 文件操作仅限项目目录内。
5. 新闻类内容禁止编造：抓不到原文就标注"未核验"，指控类信息注明证据状态。