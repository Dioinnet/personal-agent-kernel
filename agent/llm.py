"""极简 OpenAI 兼容客户端：仅依赖标准库，支持工具调用。"""
import json
import urllib.request

from . import config


class LLMError(RuntimeError):
    pass


def chat(messages, tools=None, model=None, temperature=0.3, timeout=180):
    """发送一轮对话，返回 message 对象（可能含 tool_calls）。"""
    if not config.API_KEY:
        raise LLMError("未配置 LLM_API_KEY，请复制 .env.example 为 .env 并填入密钥")

    body = {
        "model": model or config.MODEL,
        "messages": messages,
        "temperature": temperature,
    }
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"

    req = urllib.request.Request(
        config.BASE_URL + "/chat/completions",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.API_KEY}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise LLMError(f"LLM 请求失败 {e.code}: {e.read().decode('utf-8', 'ignore')[:500]}") from e

    msg = data["choices"][0]["message"]
    # 把本次用量捎带出来（core 记录后会摘掉，不会发回给 API）
    msg["_usage"] = data.get("usage") or {}
    return msg
