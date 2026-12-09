"""把项目里的周报发布到 Hexo 博客。

用法（在项目根目录执行）：
  python tools/publish_weekly.py                 # 处理最新一期周报：复制+更新列表，不部署
  python tools/publish_weekly.py 2026-W49        # 指定期数
  python tools/publish_weekly.py 2026-W49 --deploy   # 追加执行 hexo clean/generate/deploy 上线
  python tools/publish_weekly.py 2026-W49 --dry-run  # 只预演打印动作，不写任何文件

日期约定（2026-12-08 按用户要求修改）：
- 周报页面的 date = 覆盖周结束日（周日）的次日周一 09:00:00，
  即"交付这期周报的那个周一"，而不是运行脚本的当天。
  例：W49 覆盖 11-30~12-06 → date 2026-12-07 09:00:00。
- 覆盖周从文件名解析（2026-W49_1130-1206.md → 12-06），
  没有日期后缀时按 ISO 周号推算周日。
- 已带 front matter 的旧页面重跑时，date 也会被统一修正为该周一。

链接约定（2026-12-08 修复）：
- source/weekly/reports/*.md 是 Hexo 的"页面"（page），生成的是
  weekly/reports/2026-W42.html 单文件，**没有** 2026-W42/index.html，
  所以列表链接必须用 /weekly/reports/{week}.html，目录式链接会 404。
- 重跑时自动把旧的目录式链接迁移为 .html 形式。

设计说明（安全边界）：
- Agent 的文件工具被 _safe_path 限制在项目目录内，本脚本是唯一经过审查的
  "出目录"通道：只写博客的 source/weekly/ 目录，行为可预测、可审计。
- 不带 --deploy 时绝不碰线上；--deploy 才会执行 hexo 三连（在脚本内部逐步
  执行并检查返回码，避免 && 链式命令绕过审批）。
"""
import re
import shutil
import subprocess
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT / "reports" / "weekly"
BLOG_DIR = Path(r"C:\Users\Aurick\blog")
BLOG_REPORTS = BLOG_DIR / "source" / "weekly" / "reports"
BLOG_INDEX = BLOG_DIR / "source" / "weekly" / "index.md"

PLACEHOLDER = "- 暂无周报，等待第一期推送。"
# index.md 里"新周报插在这行注释之后"的锚点（时间倒序，新条目插最前）
ANCHOR_RE = re.compile(r"^(<!-- .*? -->)\s*$", re.M)


def find_report(week=None):
    """按周数定位项目里的周报文件；不传则取文件名排序的最后一期。"""
    if week:
        hits = sorted(REPORTS_DIR.glob(f"{week}_*.md")) or [REPORTS_DIR / f"{week}.md"]
        hits = [p for p in hits if p.exists()]
        if not hits:
            sys.exit(f"找不到 {week} 的周报：{REPORTS_DIR}/{week}*.md 不存在")
        return hits[0]
    files = sorted(p for p in REPORTS_DIR.glob("20*-W*_*.md"))
    if not files:
        sys.exit(f"{REPORTS_DIR} 下没有周报文件")
    return files[-1]


def delivery_monday(src, week):
    """周报的交付周一 = 覆盖周结束日（周日）+ 1 天。

    优先用文件名里的日期后缀（2026-W49_1130-1206.md 的 1206），
    没有后缀时按 ISO 周号推算该周周日。
    """
    year = int(week[:4])
    m = re.search(r"_(\d{4})-(\d{4})\.md$", src.name)
    if m:
        end = date(year, int(m.group(2)[:2]), int(m.group(2)[2:]))
    else:
        wn = int(week.split("W")[1])
        end = date.fromisocalendar(year, wn, 7)  # 该 ISO 周的周日
    monday = end + timedelta(days=1)
    if monday.weekday() != 0:
        print(f"警告：{src.name} 的结束日 {end} 不是周日，推算的 {monday} 不是周一，请人工核对")
    return monday


def build_page(src):
    """读周报正文，规范文件名，补/修正 Hexo front matter，返回 (week, 页面文本)。

    date 统一取交付周一 09:00:00；已有 front matter 时只修正 date 行，
    其余字段（title 等）尊重原样。
    """
    m = re.match(r"(20\d\d-W\d\d)", src.name)
    if not m:
        sys.exit(f"文件名不含周数（期望形如 2026-W49_*.md）: {src.name}")
    week = m.group(1)
    body = src.read_text(encoding="utf-8").strip()
    stamp = delivery_monday(src, week).strftime("%Y-%m-%d") + " 09:00:00"
    if body.startswith("---"):  # 已有 front matter：只统一修正 date
        end = body.find("\n---", 3)
        if end == -1:
            sys.exit(f"{src.name} 的 front matter 没有闭合的 ---，请检查格式")
        head, rest = body[:end], body[end:]
        if re.search(r"^date:", head, re.M):
            head = re.sub(r"^date:.*$", f"date: {stamp}", head, count=1, flags=re.M)
        else:
            head += f"\ndate: {stamp}"
        return week, head + rest + "\n"
    head = f"---\ntitle: AI 国际周报 {week}\ndate: {stamp}\n---\n\n"
    return week, head + body + "\n"


def update_index(week, dry_run):
    """在 index.md 周报列表插入新条目（时间倒序、去重、清占位行）。

    链接用 .html 形式（Hexo page 不生成目录式 permalink）；
    发现旧的目录式链接时自动迁移。
    """
    link = f"- [AI 国际周报 {week}](/weekly/reports/{week}.html)"
    text = BLOG_INDEX.read_text(encoding="utf-8")
    old = f"/weekly/reports/{week}/)"
    changed = False
    if old in text:  # 迁移旧目录式链接
        text = text.replace(old, f"/weekly/reports/{week}.html)")
        changed = True
        print(f"index.md 旧链接已迁移为 .html 形式: {week}")
    if f"/weekly/reports/{week}.html" in text:
        if changed and not dry_run:
            BLOG_INDEX.write_text(text, encoding="utf-8")
        elif not changed:
            print(f"index.md 已包含 {week} 条目，跳过（去重）")
        return changed
    m = ANCHOR_RE.search(text)
    if not m:
        sys.exit("index.md 里找不到列表锚点注释，请检查格式")
    new = text.replace(PLACEHOLDER + "\n", "").replace(PLACEHOLDER, "")
    new = new[:m.end()] + "\n\n" + link + new[m.end():]
    if dry_run:
        print(f"[预演] 将在 index.md 锚点后插入: {link}")
        return True
    BLOG_INDEX.write_text(new, encoding="utf-8")
    print(f"index.md 已追加: {link}")
    return True


def deploy():
    """hexo clean → generate → deploy，逐步执行，任何一步失败即中止。"""
    for step in ("clean", "generate", "deploy"):
        print(f"\n>>> hexo {step} ...")
        r = subprocess.run(f"hexo {step}", shell=True, cwd=BLOG_DIR,
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=600)
        out = ((r.stdout or "") + (r.stderr or "")).strip()
        print(out[-2000:] or "(无输出)")
        if r.returncode != 0:
            sys.exit(f"hexo {step} 失败（返回码 {r.returncode}），已中止，未继续后续步骤")
    print("\n部署完成，博客已上线。")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    do_deploy = "--deploy" in sys.argv
    dry_run = "--dry-run" in sys.argv

    src = find_report(args[0] if args else None)
    week, page = build_page(src)
    print(f"周报源文件: {src.relative_to(ROOT)}  →  博客页面: source/weekly/reports/{week}.md")
    print(f"页面日期（交付周一）: {delivery_monday(src, week)} 09:00:00")
    print(f"线上地址: /weekly/reports/{week}.html")

    if not BLOG_REPORTS.exists():
        sys.exit(f"博客目录不存在: {BLOG_REPORTS}")

    if dry_run:
        print(f"[预演] 将写入 {BLOG_REPORTS / (week + '.md')}（{len(page)} 字符）")
        update_index(week, dry_run=True)
        print(f"[预演] 部署步骤{'将执行 hexo 三连' if do_deploy else '不执行（未加 --deploy）'}")
        return

    (BLOG_REPORTS / f"{week}.md").write_text(page, encoding="utf-8")
    print(f"已写入博客: {BLOG_REPORTS / (week + '.md')}")
    update_index(week, dry_run=False)

    if do_deploy:
        deploy()
    else:
        print("\n文件已就绪但未部署。确认无误后执行：python tools/publish_weekly.py "
              f"{week} --deploy（会重新写一遍文件再上线，幂等无害）")


if __name__ == "__main__":
    main()
