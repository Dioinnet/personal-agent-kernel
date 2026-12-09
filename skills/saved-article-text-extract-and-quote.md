---
name: saved-article-text-extract-and-quote
description: 当已抓下保存的网页文本仍是原始 HTML（如 GitHub 项目页）或长达数十万字符、需要从中提取正文并精确截取可引用段落时使用，尤其在 Windows 受限 shell 只能用 python -c 一行命令的场景。
created: 2026-11-30
times_used: 0
success: 0
fail: 0
last_used: null
status: active
---

# 已保存网页文本的正文提取与精确引用

上游：`hn-algolia-weekly-news-fetch`（取 story 列表）→ `web-article-fulltext-fetch-fallback`（抓正文、解压、编码修复、失败回退）。
本技能处理**抓到之后**的两类问题：保存下来的还是原始 HTML；文本太长需要精确取段。

## 0. 先判断症状（不要急着重抓）

看 `fetch_article.py` 的输出头部与 `len`：

| 症状 | 判定 | 处理 |
|---|---|---|
| `len` 极大（>100k）且开头是 `<!DOCTYPE html>` / 满屏标签 | HTML 剥离失效（GitHub、部分 SSR 站点常见） | 走第 1 步容器提取 |
| `len` 正常（几千~几万）但只想要某一段 | 正常，需要定位 | 走第 2 步关键词切片 |
| 输出 `FETCH FAILED: TimeoutError / SSLCertVerificationError` | 抓取失败，不属于本技能 | 回到 `web-article-fulltext-fetch-fallback`，或 `python tools/fetch_hn.py <ID>` 用 HN 评论佐证并在报告里标注 |

文件已在 `tools/data/articles/<hash>.txt`，**不要 `read_file` 全文**，也**不要重复抓同一个 URL**。

## 1. 原始 HTML → 正文容器提取

Windows cmd 下外层双引号、内层单引号；正则必须带 `(?s)` 才能跨行匹配。

```
python -c "import io,sys,re,html; sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding='utf-8',errors='replace'); t=open('tools/data/articles/HASH.txt',encoding='utf-8').read(); m=re.search(r'(?s)<article[^>]*>(.*?)</article>',t) or re.search(r'(?s)<main[^>]*>(.*?)</main>',t); s=re.sub(r'<[^>]+>',' ',m.group(1)) if m else t; s=html.unescape(s); s=re.sub(r'\s+',' ',s); print(s[:4000])"
```

要点：
- 容器优先级 `<article>` → `<main>` → 全文兜底；GitHub README 在 `<article>` 里，一次就能拿到干净正文。
- `html.unescape` 必须做，否则 `&amp;` / `&#39;` 会污染引用。
- `re.sub(r'\s+',' ',s)` 压掉标签剥离留下的大量空白。
- 若容器提取后仍全是导航/页脚，说明该页正文由 JS 渲染：改抓 `raw.githubusercontent.com/<owner>/<repo>/HEAD/README.md`（GitHub 场景）或镜像页，否则退回 HN 评论。

## 2. 长文本 → 关键词锚定切片（取原文引用）

```
python -c "import io,sys,re; sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding='utf-8',errors='replace'); t=open('tools/data/articles/HASH.txt',encoding='utf-8').read(); i=t.find('Claude found the seeds'); print(t[i:i+3500])"
```

- 锚点选**正文里独特的小标题或短句**，不要选可能出现在导航里的通用词。
- `find` 返回 -1 时：换更短的片段、或先 `print(t.lower().find('keyword'.lower()))` 定位，再按索引切片。
- 每次只打印 **2000–4000 字符**；不够就把窗口往后挪（`t[i+3500:i+7000]`），绝不整文件进上下文。

## 3. 编码残留的处理

- 所有 inline 命令都必须先 `sys.stdout=io.TextIOWrapper(sys.stdout.buffer,encoding='utf-8',errors='replace')`，否则 Windows 控制台 GBK 会把正文变成 `鈥檚` 这类二次乱码，甚至直接抛 UnicodeEncodeError。
- 若文件本身已含 mojibake，可试 `s.encode('gbk',errors='ignore').decode('utf-8',errors='ignore')` 修一轮；修不回来就以英文原文关键词为准，不影响事实引用。
- 报错信息里的中文乱码（如 `TimeoutError(10060, '鐢变簬...')`）只是控制台编码问题，本质就是**连接超时**，不要误判为脚本 bug。

## 4. 落到产出

- 每条结论保留：来源 URL + 本地 `articles/<hash>.txt` + 截取到的原文短句，便于周报逐条附链接与复核。
- 只有 HN 讨论、没拿到官方原文的条目，在报告中显式标注「未能抓取原文，以 HN 讨论佐证」。
- 同一批 URL 一次命令传多个（`fetch_article.py URL1 URL2 ...`），失败的单独重试或走回退，不要为一条失败阻塞整批。
