---
name: publish-weekly-report-to-blog
description: 周报审查通过后发布到 Hexo 博客（复制+front matter+更新列表+hexo 部署，两阶段需用户确认）
created: 2026-12-09
times_used: 1
success: 1
fail: 0
last_used: 2026-12-09
status: active
---

# 周报发布到 Hexo 博客

何时用：周报已写完、保存在 reports/weekly/，用户审查后说「发布/推送/上线」时。

## 步骤

1. 确认周报名（如 2026-W49），对应源文件 reports/weekly/2026-W49_*.md。
2. 准备文件（不写线上）：
   python tools/publish_weekly.py 2026-W49
   - 脚本自动：规范文件名 → 补 Hexo front matter（title/date）→ 复制到
     博客 source/weekly/reports/2026-W49.md → 在 source/weekly/index.md
     周报列表锚点后插入链接（时间倒序、自动去重、自动清占位行）。
3. 把脚本输出报告给用户，等用户确认要上线。
4. 用户明确同意后部署：
   python tools/publish_weekly.py 2026-W49 --deploy
   - 内部逐步执行 hexo clean → generate → deploy，任何一步失败自动中止。
   - 重新跑是幂等的（文件重写、列表去重），可放心重复。
5. 部署成功后把博客周报页地址（/weekly/reports/2026-W49/）告诉用户。

## 注意

- 不传期数时脚本自动取 reports/weekly/ 里最新一期。
- --dry-run 可预演全部动作不写文件，不确定时先预演。
- 部署 = 公开发布到互联网，绝不能跳过用户确认（第 3 步）。
- 博客目录默认 C:/Users/Aurick/blog，在脚本顶部 BLOG_DIR 常量可改。
- 脚本不写项目目录外的任何其他位置；index.md 锚点注释被删会报错，
  此时提醒用户检查 index.md 格式，不要手工乱改。
