# -*- coding: utf-8 -*-
"""迷你调度器：让 Agent 从「被动响应」进化到「主动工作」。

用法：
    python scheduler.py           常驻循环，按 jobs.json 里的计划跑任务
    python scheduler.py --once    把所有到期任务跑一遍就退出（测试用）
    python scheduler.py --status  查看任务列表和下次运行时间

工作原理：
- jobs.json 定义任务：跑什么命令、隔多久跑一次、输出匹配什么模式算「值得通知」
- 命中通知模式 → 写入 inbox/YYYYMMDD.md（Agent 对话时能读到）+ 尝试 Windows 桌面弹窗
- 上次运行时间存在 scheduler_state.json，重启不丢
- 仅依赖标准库
"""
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
JOBS_FILE = ROOT / "jobs.json"
STATE_FILE = ROOT / "scheduler_state.json"
INBOX_DIR = ROOT / "inbox"
LOG_FILE = ROOT / "scheduler.log"


def log(msg):
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line)
    with LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def load_state():
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {}


def save_state(state):
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=1), encoding="utf-8")


def notify(title, detail):
    """通知 = 收件箱落盘（可靠）+ 桌面弹窗（尽力而为）。"""
    INBOX_DIR.mkdir(exist_ok=True)
    inbox_file = INBOX_DIR / f"{datetime.now():%Y%m%d}.md"
    with inbox_file.open("a", encoding="utf-8") as f:
        f.write(f"\n## {datetime.now():%H:%M} {title}\n\n{detail}\n")
    log(f"已通知 → {inbox_file.relative_to(ROOT)}")

    # Windows 桌面气泡通知（失败静默，不影响主流程）
    try:
        ps = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            "$n = New-Object System.Windows.Forms.NotifyIcon; "
            "$n.Icon = [System.Drawing.SystemIcons]::Information; "
            f"$n.ShowBalloonTip(8000, '{title}', '{detail[:200].replace(chr(39), ' ')}', 'Info'); "
            "$n.Visible = $true; Start-Sleep 9; $n.Dispose()"
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       capture_output=True, timeout=20)
    except Exception:
        pass


def run_job(job):
    """执行一个任务，命中通知模式则推送。返回是否通知。"""
    log(f"运行任务 {job['name']}: {job['command']}")
    try:
        r = subprocess.run(job["command"], shell=True, cwd=ROOT,
                           capture_output=True, encoding="utf-8", errors="replace",
                           timeout=300)
        output = ((r.stdout or "") + (r.stderr or "")).strip()
    except Exception as e:
        log(f"任务 {job['name']} 执行异常: {type(e).__name__}: {e}")
        return False

    short = output[-800:]
    log(f"任务 {job['name']} 输出尾部: {short[-200:]}")

    patterns = job.get("notify_on_regex", [])
    if any(re.search(p, output) for p in patterns):
        notify(f"定时任务 {job['name']} 有新动态", f"```\n{short}\n```")
        return True
    log(f"任务 {job['name']} 无重大变化，不打扰")
    return False


def due_jobs(jobs, state, force=False):
    now = datetime.now()
    for job in jobs:
        if not job.get("enabled", True):
            continue
        last = state.get(job["name"])
        if force or not last:
            yield job
        else:
            next_run = datetime.fromisoformat(last) + timedelta(minutes=job["interval_minutes"])
            if now >= next_run:
                yield job


def status(jobs, state):
    now = datetime.now()
    for job in jobs:
        mark = "启用" if job.get("enabled", True) else "停用"
        last = state.get(job["name"], "从未运行")
        if last != "从未运行":
            next_run = datetime.fromisoformat(last) + timedelta(minutes=job["interval_minutes"])
            wait = max(timedelta(0), next_run - now)
            print(f"- {job['name']} [{mark}] 每 {job['interval_minutes']} 分钟 | "
                  f"上次: {last[:19]} | 下次: {next_run:%H:%M}（{wait.seconds // 60} 分钟后）")
        else:
            print(f"- {job['name']} [{mark}] 每 {job['interval_minutes']} 分钟 | 从未运行")
        print(f"    {job.get('comment', '')}")


def main():
    jobs = json.loads(JOBS_FILE.read_text(encoding="utf-8"))["jobs"]
    state = load_state()

    if "--status" in sys.argv:
        status(jobs, state)
        return

    if "--once" in sys.argv:
        for job in due_jobs(jobs, state, force=True):
            run_job(job)
            state[job["name"]] = datetime.now().isoformat()
        save_state(state)
        log("本轮完成（--once）")
        return

    log(f"调度器启动，共 {sum(1 for j in jobs if j.get('enabled', True))} 个启用任务")
    status(jobs, state)
    while True:
        for job in due_jobs(jobs, state):
            run_job(job)
            state[job["name"]] = datetime.now().isoformat()
            save_state(state)
        time.sleep(30)  # 每 30 秒检查一次有没有到期任务


if __name__ == "__main__":
    main()
