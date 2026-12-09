---
name: web-article-fulltext-fetch-fallback
description: 当需要把新闻/榜单链接抓成可引用的正文原文（含压缩解码、编码修复、超时/SSL/反爬失败回退到 HN 评论或镜像页）时使用，尤其在 Windows 受限 shell 里只能用 python urllib 的场景。
created: 2026-11-30
times_used: 0
success: 0
fail: 0
last_used: null
status: active
---

# 网页正文抓取与失败回退（web-article-fulltext-fetch-fallback）

## 何时用
已有链接列表（如 HN 周榜、周报素材），需要拿到**可引用的正文原文**而不是标题。上游取列表见 `hn-algolia-weekly-news-fetch`。

## 0. 环境前提（先探活，别浪费超时）
- shell 内建/链式命令（`date '+%Y-%m-%d %A'`、`a && b`）可能 60s 超时，但 `echo ok`、`python -c` 正常。**一律用 python 单条命令**做事。
- 取日期：`python -c "import datetime; print(datetime.date.today())"`。
- 联网探活：`python -c "import urllib.request; r=urllib.request.urlopen('https://hn.algolia.com/api/v1/search?query=AI&tags=story&hitsPerPage=1', timeout=15); print(r.status)"`。

## 1. 脚本骨架 tools/fetch_article.py
用法：`python tools/fetch_article.py URL [URL2 ...]`，逐个 URL try/except，**单个失败不中断整批**。

必须包含的四件事（缺一就出乱码或空文）：

```python
import sys, io, re, os, gzip, zlib, hashlib, html, ssl, urllib.request
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')  # Windows 控制台 GBK 必备

req = urllib.request.Request(url, headers={
    'User-Agent': 'Mozilla/5.0',
    'Accept-Encoding': 'gzip, deflate',   # 不要主动要 br，除非确认装了 brotli
})
raw = urllib.request.urlopen(req, timeout=25).read()
enc = resp.headers.get('Content-Encoding', '')
if 'gzip' in enc or raw[:2] == b'\x1f\x8b': raw = gzip.decompress(raw)
elif 'deflate' in enc: raw = zlib.decompress(raw, -zlib.MAX_WBITS)
# br：优先 import brotli；ImportError 就带 'Accept-Encoding: identity' 重抓一次
```

**charset 判定顺序**：Content-Type 的 charset → HTML `<meta charset>` → utf-8 → gb18030 → latin-1(errors='replace')。

**HTML 剥离**：先 `re.sub` 掉 `<script|style|nav|footer|svg ...>...</...>`，再去标签，`html.unescape`，压缩空白。

**落盘**：`tools/data/articles/<md5(url)[:10]>.txt`，首行写原 URL，正文 `encoding='utf-8'` 写入；控制台只 print 前 800~1500 字符，全文用 `read_file` 看。已存在同名文件直接复用，避免重复抓。

## 2. 乱码速查（照着判断，不要瞎改）
- 输出像 `聥 每矛陆茅v脹脠聮` 的二进制汤 → **没解压**，Content-Encoding 是 gzip/br。
- 输出像 `Gemini 鈥 Google DeepMind` → **UTF-8 字节被按 GBK 解**，显式 `raw.decode('utf-8')` + 包 stdout。
- 正文 len 只有几百且全是导航词 → JS 渲染页，走第 3 步回退。

## 3. 失败回退阶梯（实测有效）
1. `TimeoutError(10060)` / 连接无响应：延长 timeout 重试 1 次；仍失败就**换镜像/等价页**（HuggingFace 模型页 → OpenRouter 同名模型页；官网 blog → 官方 newsroom）。
2. `SSLCertVerificationError: unable to get local issuer certificate`：仅对公开只读页用 `ssl._create_unverified_context()` 重试；否则换同题材的其他来源。
3. 403 / 付费墙 / 纯 JS：抓 **HN 讨论**当替代信源（见第 4 步），正文观点用高赞评论补充，并在成稿中标注来源为讨论而非原文。
4. 论文类：直接抓 `arxiv.org/abs/<id>` 页即可拿到标题/作者/摘要，无需 PDF。
5. 全部失败：在产物里显式记 `FETCH FAILED: <原因>`，**不要凭标题编造内容**。

## 4. HN 评论兜底 tools/fetch_hn.py
用法：`python tools/fetch_hn.py ID [ID2 ...]`（ID 来自周榜 JSON 的 objectID）。

```python
u = 'https://hn.algolia.com/api/v1/items/%s' % id
d = json.load(urllib.request.urlopen(u, timeout=25))
# 打印 title/url/points/created_at + story text
# 递归 children：深度<=3，每层取前 8~10 条，按 points/顺序
# 评论 text 是 HTML：html.unescape + 去标签；同样包 utf-8 stdout
```

输出形如 `[author] 评论正文`，缩进表示层级——足够还原争议点、实测反馈与一手细节。

## 5. 限流与稳定性（实测结论）
- 单条 shell 命令有 60s 上限：每 URL timeout≤25s，**一批最多 3-4 个 URL**；单个失败重试不超过 1 次。
- 稳定不可达的站点（FT / HuggingFace / Intel 等）直接走回退，别浪费时间重试。
- HN Algolia 的时间戳用 UTC `datetime.timestamp()`。
- 不要依赖 curl/date 等外部二进制；python 标准库足够。

## 6. 验收
- 每篇正文 `len > 1000` 且首段人类可读，才算抓取成功。
- 批量结束打印一张 `URL → 文件路径 / 失败原因` 清单，作为后续写作的引用索引。
