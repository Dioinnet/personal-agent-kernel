"""SKILL.md 技能库：Agent 的程序性记忆。

设计原则（对应 Hermes Agent 的做法）：
- 技能是纯文本文件，YAML 头（name/description）+ Markdown 正文
- 头部描述常驻系统提示词（目录），正文按需加载——上下文是稀缺资源
- 文件系统天然可读、可 diff、可 git 管理，人和 Agent 都能审计
"""
import re
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"

_FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.S)


def _parse(text):
    m = _FM_RE.match(text)
    if not m:
        return None
    meta = {}
    for line in m.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip()] = v.strip()
    meta["body"] = m.group(2).strip()
    return meta


def list_skills():
    """返回技能目录：[{name, description, path}]"""
    out = []
    if not SKILLS_DIR.exists():
        return out
    for p in sorted(SKILLS_DIR.glob("*.md")):
        meta = _parse(p.read_text(encoding="utf-8"))
        if meta and "name" in meta:
            out.append({
                "name": meta["name"],
                "description": meta.get("description", ""),
                "path": str(p),
            })
    return out


def load_skill(name):
    """按需加载某个技能的正文。"""
    for s in list_skills():
        if s["name"] == name:
            return _parse(Path(s["path"]).read_text(encoding="utf-8"))["body"]
    return None


def catalog_text():
    """技能目录文本，注入系统提示词用。"""
    items = list_skills()
    if not items:
        return "（技能库为空）"
    return "\n".join(f"- {s['name']}: {s['description']}" for s in items)


def sanitize_name(name):
    """技能名规范化：与落盘文件名保持一致。"""
    return re.sub(r"[^a-z0-9\-_]", "-", name.lower()).strip("-") or "unnamed"


def skill_exists(name):
    """按规范化名称判断技能是否已在库中。"""
    safe = sanitize_name(name)
    return any(s["name"] == safe for s in list_skills())


def save_skill(name, description, body):
    """技能落盘。注意：调用前必须已经过了人类批准门。"""
    SKILLS_DIR.mkdir(exist_ok=True)
    safe = sanitize_name(name)
    path = SKILLS_DIR / f"{safe}.md"
    path.write_text(
        f"---\nname: {safe}\ndescription: {description}\n---\n\n{body}\n",
        encoding="utf-8",
    )
    return path
