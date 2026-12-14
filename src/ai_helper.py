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

CURATED_MODELS: dict[str, list[dict[str, Any]]] = {
    "gemini": [
        {"id": "gemini-2.5-flash", "label": "gemini-2.5-flash (Önerilen - Ücretsiz, hızlı ve Türkçe çok iyi)", "recommended": True},
        {"id": "gemini-2.5-flash-lite", "label": "gemini-2.5-flash-lite (En hafif, yüksek günlük kota)", "recommended": False},
        {"id": "gemini-2.5-pro", "label": "gemini-2.5-pro (Daha derin CV ve ilan analizi)", "recommended": False},
    ],
    "groq": [
        {"id": "llama-3.3-70b-versatile", "label": "llama-3.3-70b-versatile (Önerilen - Ücretsiz, çok hızlı ve dengeli)", "recommended": True},
        {"id": "qwen/qwen3-32b", "label": "qwen/qwen3-32b (Türkçe ve yapılandırılmış çıktı güçlü)", "recommended": False},
        {"id": "llama-3.1-8b-instant", "label": "llama-3.1-8b-instant (En hızlı, yüksek kota)", "recommended": False},
    ],
    "openai": [
        {"id": "gpt-4o-mini", "label": "gpt-4o-mini (Önerilen - En iyi fiyat/performans)", "recommended": True},
        {"id": "gpt-4.1-mini", "label": "gpt-4.1-mini (Güncel hızlı model)", "recommended": False},
        {"id": "gpt-4o", "label": "gpt-4o (Yüksek analiz kalitesi)", "recommended": False},
    ],
    "ollama": [
        {"id": "llama3.2", "label": "llama3.2 (Önerilen - Hafif ve hızlı)", "recommended": True},
        {"id": "qwen2.5:7b", "label": "qwen2.5:7b (Türkçe çok güçlü)", "recommended": False},
        {"id": "gemma3:4b", "label": "gemma3:4b (Düşük RAM dostu)", "recommended": False},
    ],
}


def fetch_available_models(
    provider: str,
    api_key: str = "",
    ollama_url: str = "http://127.0.0.1:11434",
) -> dict[str, Any]:
    """Seçilen AI sağlayıcısı için uygun modelleri getirir; anahtar geçerliyse canlı API'den doğrular ve önerileni işaretler."""
    prov = (provider or "none").strip().lower()
    if prov == "none" or prov not in CURATED_MODELS:
        return {"provider": prov, "live": False, "models": []}

    cfg = load_settings(mask_secrets=False)
    key = (api_key or "").strip() or (cfg.get("ai_api_key") or "").strip()
    base_ollama = (ollama_url or cfg.get("ollama_url") or "http://127.0.0.1:11434").rstrip("/")
    curated = [dict(m) for m in CURATED_MODELS[prov]]
    curated_ids = {m["id"]: m for m in curated}

    live_ids: list[str] = []
    live_ok = False
    try:
        if prov == "gemini" and key:
            r = requests.get(
                "https://generativelanguage.googleapis.com/v1beta/models",
                headers={"x-goog-api-key": key},
                timeout=8,
            )
            if r.status_code == 200:
                live_ok = True
                for m in (r.json().get("models") or []):
                    methods = m.get("supportedGenerationMethods") or []
                    name = str(m.get("name") or "").replace("models/", "")
                    if "generateContent" in methods and "gemini" in name.lower() and not any(x in name.lower() for x in ("embedding", "aqa", "vision-only", "tts", "image")):
                        live_ids.append(name)

        elif prov in ("groq", "openai") and key:
            url = "https://api.groq.com/openai/v1/models" if prov == "groq" else "https://api.openai.com/v1/models"
            r = requests.get(url, headers={"Authorization": f"Bearer {key}"}, timeout=8)
            if r.status_code == 200:
                live_ok = True
                for m in (r.json().get("data") or []):
                    mid = str(m.get("id") or "")
                    low = mid.lower()
                    if any(skip in low for skip in ("whisper", "tts", "dall-e", "embedding", "moderation", "guard", "audio", "transcribe", "realtime", "sora")):
                        continue
                    if prov == "openai" and not (low.startswith("gpt-4") or low.startswith("gpt-5") or low.startswith("o3") or low.startswith("o4")):
                        continue
                    live_ids.append(mid)

        elif prov == "ollama":
            r = requests.get(f"{base_ollama}/api/tags", timeout=4)
            if r.status_code == 200:
                live_ok = True
                for m in (r.json().get("models") or []):
                    name = str(m.get("name") or "")
                    if name:
                        live_ids.append(name)
    except Exception:
        live_ok = False

    if live_ok and live_ids:
        ordered: list[dict[str, Any]] = []
        seen: set[str] = set()
        # Önce küratörlü (bu iş için en uygun) modellerden canlı hesapta bulunanları öne al
        for cm in curated:
            if cm["id"] in live_ids:
                ordered.append(cm)
                seen.add(cm["id"])
        # Canlı hesaptaki diğer uygun modelleri ekle
        for mid in sorted(live_ids):
            if mid not in seen:
                ordered.append({"id": mid, "label": mid, "recommended": False})
                seen.add(mid)
            if len(ordered) >= 12:
                break
        # Hiç önerilen işaretlenmediyse ilk modeli önerilen yap
        if ordered and not any(m.get("recommended") for m in ordered):
            ordered[0]["recommended"] = True
            ordered[0]["label"] = f"{ordered[0]['id']} (Önerilen)"
        return {"provider": prov, "live": True, "models": ordered}

    return {"provider": prov, "live": False, "models": curated}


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

