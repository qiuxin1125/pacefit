"""LLM 客户端：Claude 主、豆包(ARK)兜底、无 Key 离线降级（PRD §6.2 决策1 + 风险表）。

调用方拿到 None 时自动走规则引擎，全链路无 Key 可跑。
.env 读取项目根目录（与 recut 同约定）。
"""
import json
import os
import re
from pathlib import Path

import httpx

_ENV_LOADED = False


def _load_env():
    global _ENV_LOADED
    if _ENV_LOADED:
        return
    env_path = Path(__file__).resolve().parents[2] / ".env"
    if env_path.exists():
        for line in env_path.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    _ENV_LOADED = True


def available_engine() -> str:
    """返回当前可用的解析引擎：'claude' | 'doubao' | 'rule'。"""
    _load_env()
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "claude"
    if os.environ.get("ARK_API_KEY"):
        return "doubao"
    return "rule"


def _extract_json(text: str):
    """从模型输出中提取第一个 JSON 对象（容忍 ```json 包裹）。"""
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)
    raw = m.group(1) if m else None
    if raw is None:
        start = text.find("{")
        if start == -1:
            return None
        depth = 0
        for i in range(start, len(text)):
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
                if depth == 0:
                    raw = text[start : i + 1]
                    break
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def chat_json(system: str, user: str, max_tokens: int = 4000):
    """调用可用 LLM 并返回解析后的 JSON dict；不可用或失败返回 None。"""
    engine = available_engine()
    try:
        if engine == "claude":
            resp = httpx.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": os.environ["ANTHROPIC_API_KEY"],
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": os.environ.get("CLAUDE_MODEL", "claude-sonnet-4-6"),
                    "max_tokens": max_tokens,
                    "system": system,
                    "messages": [{"role": "user", "content": user}],
                },
                timeout=60,
            )
            resp.raise_for_status()
            text = "".join(b.get("text", "") for b in resp.json()["content"])
            return _extract_json(text)
        if engine == "doubao":
            resp = httpx.post(
                "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
                headers={"Authorization": f"Bearer {os.environ['ARK_API_KEY']}"},
                json={
                    "model": os.environ.get("ARK_MODEL", "doubao-seed-1-6-250615"),
                    "messages": [
                        {"role": "system", "content": system},
                        {"role": "user", "content": user},
                    ],
                    "max_tokens": max_tokens,
                },
                timeout=60,
            )
            resp.raise_for_status()
            return _extract_json(resp.json()["choices"][0]["message"]["content"])
    except Exception:
        return None
    return None
