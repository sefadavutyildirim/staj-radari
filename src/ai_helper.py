"""İsteğe bağlı yapay zeka istemcisi (Gemini, Groq, OpenAI, Ollama).
Anahtar girilmemişse None döner ve sistem dahili Türkçe kural/şablon motoruyla çalışır.
"""
from __future__ import annotations

import json
import re
from typing import Any

import requests

from .config import load_settings


DEFAULT_MODELS = {
    "gemini": "gemini-2.5-flash",
    "groq": "llama-3.3-70b-versatile",
    "openai": "gpt-4o-mini",
    "ollama": "llama3.2",
}


def ai_is_configured(settings: dict[str, Any] | None = None) -> bool:
    cfg = settings or load_settings(mask_secrets=False)
    provider = (cfg.get("ai_provider") or "none").strip().lower()
    if provider == "none":
        return False
    if provider == "ollama":
        return bool((cfg.get("ollama_url") or "").strip())
    return bool((cfg.get("ai_api_key") or "").strip())


def generate_text(
    prompt: str,
    system_prompt: str = "Sen Türkiye'deki üniversite öğrencilerinin staj bulmasına yardım eden pratik bir kariyer uzmanısın. Kısa, net ve doğal Türkçe yaz.",
    timeout: int = 25,
) -> str | None:
    """Yapılandırılmış sağlayıcıdan metin alır; kapalıysa veya hata oluşursa None döner."""
    cfg = load_settings(mask_secrets=False)
    if not ai_is_configured(cfg):
        return None

    provider = (cfg.get("ai_provider") or "none").strip().lower()
    api_key = (cfg.get("ai_api_key") or "").strip()
    model = (cfg.get("ai_model") or "").strip() or DEFAULT_MODELS.get(provider, "")

    try:
        if provider == "gemini":
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            resp = requests.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json={
                    "system_instruction": {"parts": [{"text": system_prompt}]},
                    "contents": [{"parts": [{"text": prompt}]}],
                    "generationConfig": {"temperature": 0.4},
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            candidates = data.get("candidates") or []
            if candidates:
                parts = candidates[0].get("content", {}).get("parts") or []
                return "".join(p.get("text", "") for p in parts).strip() or None

        elif provider in ("groq", "openai"):
            base_url = (
                "https://api.groq.com/openai/v1/chat/completions"
                if provider == "groq"
                else "https://api.openai.com/v1/chat/completions"
            )
            resp = requests.post(
                base_url,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": model,
                    "temperature": 0.4,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            choices = data.get("choices") or []
            if choices:
                return (choices[0].get("message", {}).get("content") or "").strip() or None

        elif provider == "ollama":
            base = (cfg.get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")
            resp = requests.post(
                f"{base}/api/chat",
                json={
                    "model": model,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=timeout,
            )
            resp.raise_for_status()
            data = resp.json()
            return (data.get("message", {}).get("content") or "").strip() or None
    except Exception:
        return None

    return None


def generate_json(
    prompt: str,
    system_prompt: str = "Yalnız geçerli bir JSON nesnesi döndür. Başka açıklama veya markdown kod bloğu yazma.",
    timeout: int = 35,
) -> dict[str, Any] | None:
    """Yapılandırılmış JSON yanıtı alır; AI kapalıysa veya ayrıştırılamazsa None döner."""
    raw = generate_text(prompt, system_prompt=system_prompt, timeout=timeout)
    if not raw:
        return None
    cleaned = raw.strip()
    # ```json ... ``` sarmalayıcısı varsa temizle
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, re.S)
    if fence:
        cleaned = fence.group(1)
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        return None

