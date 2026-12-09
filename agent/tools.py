"""工具层：文件操作、终端、技能加载与技能起草。

安全设计：
- 所有文件路径限制在项目根目录内（防路径越界）
- shell 命令默认需要人类批准（可用 --yolo 关闭，不推荐）
- draft_skill 只产出草稿，写库必须过批准门
"""
import difflib
import json
import re
import subprocess
import time
from pathlib import Path

from . import skills

ROOT = Path(__file__).resolve().parent.parent

# 由 core 注入的批准回调：ask_approval(prompt) -> bool
ask_approval = None


def _safe_path(p):
    full = (ROOT / p).resolve()
    if full != ROOT and ROOT not in full.parents:
        raise PermissionError(f"路径越界（只允许项目目录内）: {p}")
    return full


def read_file(path):
    return _safe_path(path).read_text(encoding="utf-8")[:8000]


def write_file(path, content, reason=""):
    f = _safe_path(path)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(content, encoding="utf-8")
    return f"已写入 {f.relative_to(ROOT)}"


def list_dir(path="."):
    d = _safe_path(path)
    return "\n".join(sorted(x.name + ("/" if x.is_dir() else "") for x in d.iterdir()))


WHITELIST_FILE = ROOT / "command_whitelist.txt"

# 瞬时故障特征：网络抖动、限流、对端断连——这类失败值得自动重试一次
TRANSIENT_MARKS = ("WinError 10060", "TimeoutError", "timed out", "TIMEOUT",
                   "ConnectionReset", "RemoteDisconnected", "SSLEOFError",
                   "EOF occurred", " 429 ", "429 Too")


def _load_whitelist():
    if not WHITELIST_FILE.exists():
        return []
    return [l.strip() for l in WHITELIST_FILE.read_text(encoding="utf-8").splitlines()
            if l.strip() and not l.startswith("#")]


# 链式/重定向符号：含这些字符的命令一律不走白名单（防 "python tools/x.py && del ..." 绕过）
CHAIN_MARKS = ("&", "|", ";", "`", "$", ">", "<")


def _is_whitelisted(command):
    cmd = command.strip()
    if any(m in cmd for m in CHAIN_MARKS):
        return False
    return any(cmd.startswith(p) for p in _load_whitelist())


def _run_once(command):
    try:
        r = subprocess.run(command, shell=True, cwd=ROOT, capture_output=True,
                           encoding="utf-8", errors="replace", timeout=60)
        return ((r.stdout or "") + (r.stderr or "")).strip()[:6000] or "(无输出)"
    except subprocess.TimeoutExpired:
        return "TIMEOUT: 命令超过 60 秒未完成"


def shell(command, reason=""):
    # P0 白名单：已知无害的命令免审批，把人类的注意力留给陌生/破坏性命令
    if _is_whitelisted(command):
        pass  # 自动放行（仍会记入轨迹）
    elif ask_approval:
        reason_text = reason.strip() or "（Agent 未提供解释，可拒绝并要求它说明）"
        prompt = (
            f"Agent 想执行一条命令\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"📌 它要干嘛：{reason_text}\n"
            f"💻 实际命令：{command}\n"
            f"允许？"
        )
        if not ask_approval(prompt):
            return "（用户拒绝了该命令）"

    # P1 自动重试：命中瞬时故障特征时，隔 2 秒自动重试一次
    result = _run_once(command)
    if any(m in result for m in TRANSIENT_MARKS):
        time.sleep(2)
        retry = _run_once(command)
        if any(m in retry for m in TRANSIENT_MARKS):
            return retry + "\n[已自动重试一次，仍是瞬时故障，建议换方案]"
        return retry + "\n[首次失败为瞬时故障，自动重试已成功]"
    return result


def use_skill(name):
    body = skills.load_skill(name)
    if body:
        skills.record_use(name)  # 打卡：这张卡又被用上了一次
        return body
    return f"技能不存在: {name}，可用目录见系统提示词"


def draft_skill(name, description, body):
    """生成技能草稿并请求人类批准。批准后写入技能库。

    去重规则（防止复盘员入库后 Agent 又重复提交同名技能）：
    - 同名且内容基本相同 → 直接跳过，不打扰人类
    - 同名但有实质差异 → 走「更新」审批，明示这是覆盖已有技能
    """
    safe = skills.sanitize_name(name)
    if skills.skill_exists(safe):
        existing = skills.load_skill(safe) or ""
        ratio = difflib.SequenceMatcher(
            None, re.sub(r"\s+", " ", existing), re.sub(r"\s+", " ", body)
        ).ratio()
        if ratio >= 0.9:
            return f"技能 {safe} 已存在且内容基本相同（相似度 {ratio:.0%}），已跳过重复入库。如需改进请给出实质差异。"
        preview = (
            f"Agent 请求【更新】已有技能：\n  名称: {safe}\n  描述: {description}\n"
            f"  与现有版本差异较大（相似度 {ratio:.0%}），更新后正文:\n{body[:1200]}\n批准覆盖更新？"
        )
    else:
        preview = f"Agent 请求入库新技能：\n  名称: {safe}\n  描述: {description}\n  正文:\n{body[:1200]}\n批准入库？"
    if ask_approval and not ask_approval(preview):
        return "（用户拒绝，技能未保存）"
    path = skills.save_skill(safe, description, body)
    return f"技能已保存: {path.relative_to(ROOT)}"


TOOL_IMPL = {
    "read_file": lambda a: read_file(a["path"]),
    "write_file": lambda a: write_file(a["path"], a["content"], a.get("reason", "")),
    "list_dir": lambda a: list_dir(a.get("path", ".")),
    "shell": lambda a: shell(a["command"], a.get("reason", "")),
    "use_skill": lambda a: use_skill(a["name"]),
    "draft_skill": lambda a: draft_skill(a["name"], a["description"], a["body"]),
}


def _fn(name, desc, props, required):
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": desc,
            "parameters": {
                "type": "object",
                "properties": props,
                "required": required,
            },
        },
    }


TOOL_SCHEMA = [
    _fn("read_file", "读取项目目录内的文件", {"path": {"type": "string", "description": "相对项目根的路径"}}, ["path"]),
    _fn("write_file", "写入项目目录内的文件。必须同时用通俗中文解释这次写入", {
        "path": {"type": "string"},
        "content": {"type": "string"},
        "reason": {"type": "string", "description": "必填。用普通人能看懂的中文说明：要写什么内容到这个文件、为什么写（目的）。禁止只写文件名。"},
    }, ["path", "content", "reason"]),
    _fn("list_dir", "列出目录内容", {"path": {"type": "string", "description": "默认项目根"}}, []),
    _fn("shell", "执行 shell 命令（需人类批准）。必须同时用通俗中文解释这条命令", {
        "command": {"type": "string", "description": "要执行的命令"},
        "reason": {"type": "string", "description": "必填。用普通人能看懂的中文说明：这条命令具体做什么、为什么要做（目的）、会影响哪些文件或数据。禁止照抄命令本身。"},
    }, ["command", "reason"]),
    _fn("use_skill", "按名称加载技能正文到上下文", {"name": {"type": "string"}}, ["name"]),
    _fn("draft_skill", "把刚验证过的可复用流程整理成技能草稿，提交人类批准后入库", {
        "name": {"type": "string", "description": "kebab-case 技能名"},
        "description": {"type": "string", "description": "一句话说明何时用"},
        "body": {"type": "string", "description": "分步骤的 SKILL.md 正文"},
    }, ["name", "description", "body"]),
]


def dispatch(name, args):
    impl = TOOL_IMPL.get(name)
    if not impl:
        return f"未知工具: {name}"
    try:
        r = impl(args)
        return r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
    except Exception as e:
        return f"工具 {name} 执行出错: {type(e).__name__}: {e}"
