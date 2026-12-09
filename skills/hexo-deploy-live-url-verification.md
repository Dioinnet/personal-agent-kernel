---
name: hexo-deploy-live-url-verification
description: 当 hexo deploy 之后要验证博客页面是否真的上线，遇到目录式 URL 404、GitHub Pages 构建延迟、或等待命令触发 shell 60 秒超时时使用（含 .html permalink 修正与列表旧链接幂等迁移）。
created: 2026-12-09
times_used: 0
success: 0
fail: 0
last_used: null
status: active
---

# Hexo 部署后线上验证与 404 排查

## 何时使用
`python tools/publish_weekly.py {week} --deploy` 成功后，验证页面是否真的可访问；或线上出现 404 需要定位原因时。

## 已验证事实（2026-12-08，dioinnet.github.io）
1. **Hexo page 的 permalink 是 .html 单文件**：`source/weekly/reports/2026-W42.md` 生成 `weekly/reports/2026-W42.html`，**没有** `2026-W42/index.html`。目录式 URL `/weekly/reports/2026-W42/` 必然 404——这不是发布失败，是链接形式错了。只有 posts（_posts）才有目录式 permalink。
2. **GitHub Pages 推送后约 1~2 分钟生效**：deploy 成功（git push 完成）≠ 线上立即可见。刚部署完抓到 404/旧内容先等待重试，不要急着判失败或重复部署。
3. **等待命令要 <60 秒**：shell 工具 60 秒超时，`time.sleep(60)` 会被杀。用 `python -c "import time; time.sleep(40); print('waited')"`。

## 验证步骤
1. 抓周报页：`python tools/fetch_article.py https://dioinnet.github.io/weekly/reports/{week}.html`——确认标题、正文、date（交付周一）都在。
2. 抓列表页 `https://dioinnet.github.io/weekly/`，确认条目出现。
3. **核对链接 href 而不只是文字**：列表页文字出现≠链接正确。用 python 在 HTML 源码里定位 `reports/{week}` 前后文，确认 href 是 `.html` 形式。注意：正则匹配 href 可能因属性顺序/编码漏配，直接 find 子串打印上下文更可靠。
4. 全部通过才向用户报告"已上线+地址"。

## 修复路径（链接 404 时）
- publish_weekly.py（2026-12-08 版）已内置：列表链接用 `/weekly/reports/{week}.html`；重跑时自动把旧目录式链接 `/{week}/)` 迁移为 `.html)`，幂等。
- 修复后需再次 `--deploy`（用户已同意上线的前提下，修链接属于同一交付，可直接重部署；新增内容仍需确认）。
- 部署后按上面步骤重新验证，等 40 秒再抓。

## 坑
- Windows GBK 控制台：python -c 里复杂引号嵌套易翻车（`ϵͳҲ...` 乱码报错=命令解析失败），简化引号、用 find+切片代替复杂正则。
- 验证抓取会覆盖 tools/data/articles/ 同名缓存文件，属正常行为。
