---
name: batch-fetch-print-output-truncation-and-empty-save
description: 当批量抓取脚本（如 tools/fetch_hn.py / fetch_article.py）只打印不落盘、单次工具输出被截断，或出现"saved 但 len 极小"的假成功时，用来把全部条目读全并正确判定失败、避免重复抓取。
created: 2026-12-08
times_used: 0
success: 0
fail: 0
last_used: null
status: active
---

# 批量抓取：只打印脚本的输出截断与假成功处理

适用：Windows 受限 shell，只能用 `python tools/xxx.py` 或 `python -c` 一行命令；工具结果有长度上限。

## 1. 先确认脚本的 I/O 契约，别凭文件名假设落盘
- 看到 `fetch_article.py` 会打印 `saved: tools/data/articles/<hash>.txt`，**不要**推断 `fetch_hn.py` 也会写 `tools/data/hn_comments_<id>.txt`。
- 校验方式（只读、零风险）：
  ```
  python -c "import io,sys,glob,os; sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding='utf-8',errors='replace'); fs=sorted(glob.glob('tools/data/**/*',recursive=True),key=os.path.getmtime)[-25:]; [print(f, os.path.getsize(f)) for f in fs]"
  ```
  无输出 / 没有目标文件 → 直接 `read_file` 脚本源码确认有无 `open(...,'w')`。
- 结论只有两种：**落盘型**（后续用 python -c 读文件切片）或 **只打印型**（进入第 2 步）。

## 2. 只打印型脚本：小批量 + 重叠滑窗读全
- 每批 **3–4 个 ID**，不要一次传 10+ 个（输出必被截断，等于白抓）。
- 相邻批次**重叠 2 个 ID**，让上一批被截断的尾部在下一批开头重新出现：
  ```
  python tools/fetch_hn.py A B C D
  python tools/fetch_hn.py C D E F
  python tools/fetch_hn.py E F G H
  python tools/fetch_hn.py G H I J
  ```
- 截断判据：结果在句子中间断掉，或 `==================== <id>` 分隔块只出现 1–2 个（少于本批 ID 数）→ 视为截断，未读到的 ID 放进下一批开头。
- Algolia 接口重复抓取成本低，重叠重跑优于"猜内容"。

## 3. 需要跨轮引用时，先补落盘再抓
- 若这批评论要在后续多轮/多期里反复引用，别靠滑窗重复抓：给脚本加写文件（`tools/data/hn_comments_<id>.txt`），或用 `python -c` 包一层把 stdout 同时写文件。
- 落盘后即可用 `t[i:j]` 精确切片引用，不再受输出截断限制。

## 4. 识别"假成功"：saved 但正文为空
- `saved: ... len: 10`、`len: 1` 之类（例：`hy.tencent.ai` 只得到 "Tencent Hy"）= JS SPA 外壳，**等同抓取失败**，绝不可当正文引用。
- 经验阈值：`len < 200` 一律按失败处理；`len` 正常但开头全是导航/登录/订阅提示（IEEE Spectrum 的 "CREATE AN ACCOUNT SIGN IN"）时，用 `t.find('关键词')` 定位后再切片，跳过站点样板。
- GitHub 项目页仍是原始 HTML 时，先 `re.search(r'<article[^>]*>(.*?)</article>', t, re.S)` 再 `re.sub(r'<[^>]+>',' ',...)`。

## 5. 失败分类与后续动作
- **瞬时失败**：`URLError(TimeoutError(10060))`、`ConnectionResetError(10054)` → 下一轮小批量（4 个以内）补抓一次，常能成功。
- **硬失败**：`HTTPError 403`（calmatters、部分政府/媒体站）、反复超时的 huggingface / reddit / mistral → 不再重试，直接 `fetch_hn.py <id>` 取社区讨论作佐证。
- 只有 HN 讨论、无原文的条目，在成稿中显式标注"未核验"。

## 6. 顺手固定证据映射
- 每条记录 `id → url → points → date`（fetch_hn.py 首行已给出），用于核验新闻是否落在本期周区间内，避免跨周误收。
- 所有 python -c 一律先 `sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding='utf-8',errors='replace')`，否则中文/emoji 触发 UnicodeEncodeError。
