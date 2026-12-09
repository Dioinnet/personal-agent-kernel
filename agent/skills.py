"""SKILL.md 技能库：Agent 的程序性记忆。

设计原则（对应 Hermes Agent 的做法）：
- 技能是纯文本文件，YAML 头（name/description）+ Markdown 正文
- 头部描述常驻系统提示词（目录），正文按需加载——上下文是稀缺资源
- 文件系统天然可读、可 diff、可 git 管理，人和 Agent 都能审计
"""
import re
from datetime import date
from pathlib import Path

SKILLS_DIR = Path(__file__).resolve().parent.parent / "skills"

_FM_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)$", re.S)

# 考勤字段（P0）：每张卡的战绩记录，按固定顺序写回头部
# probation_success/probation_fail 只在进入留岗察看时出现（当时的战绩快照，
# 用来判断"察看期内有没有新增功过"）
STAT_KEYS = ("created", "times_used", "success", "fail", "last_used", "status",
             "probation_success", "probation_fail")

# P1 状态机阈值
STALE_DAYS = 60        # 超过这么久没上岗且战绩平平 → 留岗察看
PROBATION_FAIL_MIN = 3 # 记过达到此数且失败率过半 → 留岗察看
REHAB_SUCCESS = 2      # 察看期内净记功达到此数且无新记过 → 复职 active

RETIRE_DIR = SKILLS_DIR / "_retired"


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


def _dump(meta):
    """把元数据+正文序列化回 SKILL.md 文本。头部字段顺序固定，方便 git diff。"""
    lines = [f"name: {meta['name']}", f"description: {meta.get('description', '')}"]
    for k in STAT_KEYS:
        if k in meta:
            lines.append(f"{k}: {meta[k]}")
    return "---\n" + "\n".join(lines) + "\n---\n\n" + meta.get("body", "") + "\n"


def _to_int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _find(name):
    """按名字找到技能，返回 (meta, path)；找不到返回 (None, None)。"""
    for s in list_skills():
        if s["name"] == name:
            p = Path(s["path"])
            return _parse(p.read_text(encoding="utf-8")), p
    return None, None


def list_skills():
    """返回技能目录：[{name, description, path, status}]（retired 已移到 _retired/，天然不在列）"""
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
                "status": meta.get("status", "active"),
            })
    return out


def load_skill(name):
    """按需加载某个技能的正文。"""
    for s in list_skills():
        if s["name"] == name:
            return _parse(Path(s["path"]).read_text(encoding="utf-8"))["body"]
    return None


def catalog_text():
    """技能目录文本，注入系统提示词用。留岗察看的卡带 ⚠️ 标注，退休的不在列。"""
    items = list_skills()
    if not items:
        return "（技能库为空）"
    lines = []
    for s in items:
        mark = " ⚠️待观察（近期战绩不佳，谨慎参考）" if s["status"] == "probation" else ""
        lines.append(f"- {s['name']}: {s['description']}{mark}")
    return "\n".join(lines)


def sanitize_name(name):
    """技能名规范化：与落盘文件名保持一致。"""
    return re.sub(r"[^a-z0-9\-_]", "-", name.lower()).strip("-") or "unnamed"


def skill_exists(name):
    """按规范化名称判断技能是否已在库中。"""
    safe = sanitize_name(name)
    return any(s["name"] == safe for s in list_skills())


def save_skill(name, description, body):
    """技能落盘。注意：调用前必须已经过了人类批准门。

    更新已有技能时保留其考勤记录（战绩是历史，不随正文覆盖而清零）。
    """
    SKILLS_DIR.mkdir(exist_ok=True)
    safe = sanitize_name(name)
    path = SKILLS_DIR / f"{safe}.md"
    meta = {"name": safe, "description": description, "body": body}
    if path.exists():
        old = _parse(path.read_text(encoding="utf-8")) or {}
        for k in STAT_KEYS:
            if k in old:
                meta[k] = old[k]
    meta.setdefault("created", date.today().isoformat())
    meta.setdefault("times_used", "0")
    meta.setdefault("success", "0")
    meta.setdefault("fail", "0")
    meta.setdefault("last_used", "null")
    meta.setdefault("status", "active")
    path.write_text(_dump(meta), encoding="utf-8")
    return path


def record_use(name):
    """打卡：use_skill 成功加载时调用，times_used+1 并刷新 last_used。"""
    meta, path = _find(name)
    if not meta:
        return
    meta.setdefault("created", date.today().isoformat())
    meta.setdefault("success", "0")
    meta.setdefault("fail", "0")
    meta.setdefault("status", "active")
    meta["times_used"] = str(_to_int(meta.get("times_used")) + 1)
    meta["last_used"] = date.today().isoformat()
    path.write_text(_dump(meta), encoding="utf-8")


def record_feedback(name, outcome):
    """记功过：复盘员判断技能用后效果。outcome ∈ success / fail。"""
    if outcome not in ("success", "fail"):
        return
    meta, path = _find(name)
    if not meta:
        return
    meta[outcome] = str(_to_int(meta.get(outcome)) + 1)
    path.write_text(_dump(meta), encoding="utf-8")


# ---------- P1：状态机（active ⇄ probation → retired） ----------

def _parse_date(v):
    try:
        return date.fromisoformat(str(v))
    except (TypeError, ValueError):
        return None


def _fail_rate(meta):
    s, f = _to_int(meta.get("success")), _to_int(meta.get("fail"))
    return f / (s + f) if (s + f) else 0.0


def _demote(meta, path, reason):
    """active → probation：留在原处，目录标注 ⚠️，并拍下当时的战绩快照。"""
    meta["status"] = "probation"
    meta["probation_success"] = str(_to_int(meta.get("success")))
    meta["probation_fail"] = str(_to_int(meta.get("fail")))
    path.write_text(_dump(meta), encoding="utf-8")
    return (meta["name"], "active", "probation", reason)


def _retire(meta, path, reason):
    """→ retired：不是删除，挪进 _retired/ 归档，正文与战绩完整保留。"""
    meta["status"] = "retired"
    RETIRE_DIR.mkdir(exist_ok=True)
    path.write_text(_dump(meta), encoding="utf-8")
    path.rename(RETIRE_DIR / path.name)
    return (meta["name"], "probation", "retired", reason)


def evaluate_transitions(today=None):
    """技能状态巡检（P1）。纯本地文本判断，不调用模型。

    规则：
    - active → probation：fail≥3 且失败率过半；或超过 STALE_DAYS 天没上岗且战绩平平
    - probation → retired：察看期内出现新的记过
    - probation → active：察看期内净记功 ≥ REHAB_SUCCESS 且无新记过（复职）
    返回 [(name, from_status, to_status, reason)]，调用方负责记轨迹/刷新目录。
    """
    today = today or date.today()
    transitions = []
    for s in list_skills():
        meta, path = _find(s["name"])
        if not meta:
            continue
        status = meta.get("status", "active")
        success, fail = _to_int(meta.get("success")), _to_int(meta.get("fail"))

        if status == "active":
            if fail >= PROBATION_FAIL_MIN and _fail_rate(meta) > 0.5:
                transitions.append(_demote(
                    meta, path,
                    f"记过 {fail} 次且失败率 {_fail_rate(meta):.0%} 过半，经验可能已失效"))
                continue
            last = _parse_date(meta.get("last_used"))
            if last and (today - last).days > STALE_DAYS and success <= fail:
                transitions.append(_demote(
                    meta, path,
                    f"超过 {STALE_DAYS} 天未上岗且战绩平平（功 {success} 过 {fail}）"))

        elif status == "probation":
            base_s = _to_int(meta.get("probation_success"))
            base_f = _to_int(meta.get("probation_fail"))
            if fail > base_f:
                transitions.append(_retire(
                    meta, path,
                    f"察看期内新增记过（{base_f} → {fail}），改判退休归档"))
            elif success - base_s >= REHAB_SUCCESS:
                meta["status"] = "active"
                meta.pop("probation_success", None)
                meta.pop("probation_fail", None)
                path.write_text(_dump(meta), encoding="utf-8")
                transitions.append((meta["name"], "probation", "active",
                                    f"察看期内净记功 {success - base_s} 次且无新记过，复职"))
    return transitions
