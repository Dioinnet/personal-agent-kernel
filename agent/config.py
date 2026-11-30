"""配置：从环境变量（或 .env）读取 LLM 接入信息。"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _load_dotenv():
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_dotenv()

BASE_URL = os.getenv("LLM_BASE_URL", "https://api.moonshot.cn/v1").rstrip("/")
API_KEY = os.getenv("LLM_API_KEY", "")
MODEL = os.getenv("LLM_MODEL", "kimi-k2.5")

# 复盘触发间隔：主循环每积累多少工具步、且没有新技能入库，就拉起复盘子智能体
REVIEW_INTERVAL = int(os.getenv("REVIEW_INTERVAL", "10"))
