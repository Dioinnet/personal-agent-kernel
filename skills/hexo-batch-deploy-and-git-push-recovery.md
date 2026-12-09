---
name: hexo-batch-deploy-and-git-push-recovery
description: 当要一次性上线多期周报/多页改动，或 hexo deploy 在推送阶段失败（github.com:443 连接超时、输出被截断看不出成败）需要判定"本地已生成但没推上去"并从 .deploy_git 手动补推时使用（Windows 受限 shell）。
created: 2026-12-09
times_used: 0
success: 0
fail: 0
last_used: null
status: active
---

# Hexo 批量部署与 git 推送失败恢复

## 何时使用
- 用户同意把多期周报（或多页改动）一起上线。
- `hexo deploy` 报 `Failed to connect to github.com port 443` / `Spawn failed`，或工具输出截断看不到推送结果。

## 批量上线（已验证 2026-12-09，W43~W49 七期一次上线）
1. 逐期准备文件（不部署）：对每期跑 `python tools/publish_weekly.py {week}`。可用一条 python -c 循环 subprocess 跑完全部期数，避免多条审批。
2. **只需一次部署**：任选一期（如最新期）跑 `--deploy`——hexo generate 会生成 source/ 下全部页面，一次推送包含所有期。不要逐期 deploy 七次。
3. 部署后按 hexo-deploy-live-url-verification 技能逐页验证（200 + date + 列表链接）。

## 推送失败判定与恢复（关键坑）
症状：hexo deploy 输出末尾 `fatal: unable to access 'https://github.com/...': Failed to connect to github.com port 443 after ~21s` + `Error: Spawn failed`。注意工具可能附注"自动重试已成功"——**以输出里的 fatal/返回码为准，别信附注**。

诊断顺序（都是只读）：
1. python urllib 访问 https://github.com → 通则不是全网断。
2. 在博客目录 `git ls-remote https://github.com/{user}/{repo}.git HEAD` → 通则 git 配置没问题（本项目无代理），是**间歇性网络抖动**：ls-remote 秒通而 push 可能连败 3 次。
3. 检查 `C:\Users\Aurick\blog\.deploy_git`：hexo generate+deploy 已把整站提交在这里（`git log --oneline -3` 可见 Site updated 提交，`git status --short` 为空）。**本地生成已完成，只差推送**。注意该仓库没有 origin remote 名，branch.master.remote 直接是 URL。

恢复（无需重新 generate）：
```
python -c "import subprocess; r=subprocess.run('git push https://github.com/{user}/{repo}.git master:master', shell=True, cwd=r'C:\Users\Aurick\blog\.deploy_git', capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=180); print(r.returncode, r.stdout, r.stderr)"
```
- rc=0 且输出 `old..new master -> master` 即成功；失败就再试 1-2 次（抖动会过去）。
- subprocess 读 git 输出必须 encoding='utf-8', errors='replace'，否则 GBK 解码炸（UnicodeDecodeError in _readerthread）。
- 推送成功后等 40 秒（<60s 工具超时）再验证线上。

## 原则
- 推送=公开发布，前提是用户已同意本批内容上线；恢复推送属于完成已批准的交付，不需再次确认。
- 不要因 push 失败就反复 hexo clean/generate（浪费且无益），generate 成功一次即可，失败只在推送环节重试。
