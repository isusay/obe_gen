"""
Lapisan abstraksi pemanggilan LLM untuk fitur "Isi Otomatis (AI)".
====================================================================
Mendukung dua keluarga API sehingga provider apa pun bisa dipakai lewat
konfigurasi saja, tanpa ubah kode:

  - "anthropic": Anthropic Messages API (Claude).
  - "openai": protokol Chat Completions yang kompatibel dengan OpenAI —
    dipakai juga oleh OpenAI, Groq, DeepSeek, OpenRouter, Together,
    Ollama lokal, dan sebagian besar provider lain.

Konfigurasi lewat environment variable (bisa ditaruh di berkas `.env`):

  RPS_AI_PROVIDER   anthropic | openai            (wajib)
  RPS_AI_API_KEY    kunci API provider             (wajib, kecuali Ollama lokal)
  RPS_AI_MODEL      nama model, mis. claude-sonnet-5 / gpt-4o / deepseek-chat
  RPS_AI_BASE_URL   override endpoint (opsional; wajib untuk provider selain
                    OpenAI resmi ketika memilih provider "openai", mis.
                    https://api.groq.com/openai/v1)
"""
from __future__ import annotations

import os

import requests

DEFAULT_ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_OPENAI_URL = "https://api.openai.com/v1/chat/completions"


class KonfigurasiAIError(Exception):
    pass


class PanggilanAIError(Exception):
    pass


def muat_konfigurasi() -> dict:
    provider = os.environ.get("RPS_AI_PROVIDER", "").strip().lower()
    if provider not in ("anthropic", "openai"):
        raise KonfigurasiAIError(
            "RPS_AI_PROVIDER belum diset (isi 'anthropic' atau 'openai' di berkas .env)")

    api_key = os.environ.get("RPS_AI_API_KEY", "").strip()
    base_url = os.environ.get("RPS_AI_BASE_URL", "").strip()
    model = os.environ.get("RPS_AI_MODEL", "").strip()

    if not model:
        raise KonfigurasiAIError("RPS_AI_MODEL belum diset di berkas .env")
    lokal = "localhost" in base_url or "127.0.0.1" in base_url
    if not api_key and not (provider == "openai" and lokal):
        raise KonfigurasiAIError("RPS_AI_API_KEY belum diset di berkas .env")

    return {"provider": provider, "api_key": api_key, "base_url": base_url, "model": model}


def panggil(
    system: str,
    user: str,
    *,
    max_tokens: int = 8000,
    temperature: float = 0.4,
    response_format: dict | None = None,
) -> str:
    """Kirim prompt ke provider yang dikonfigurasi, kembalikan teks jawaban."""
    cfg = muat_konfigurasi()
    if cfg["provider"] == "anthropic":
        return _panggil_anthropic(system, user, cfg, max_tokens, temperature)
    return _panggil_openai(
        system, user, cfg, max_tokens, temperature,
        response_format=response_format,
    )


def _panggil_anthropic(system, user, cfg, max_tokens, temperature) -> str:
    url = cfg["base_url"] or DEFAULT_ANTHROPIC_URL
    try:
        r = requests.post(
            url,
            headers={
                "x-api-key": cfg["api_key"],
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": cfg["model"],
                "max_tokens": max_tokens,
                "temperature": temperature,
                "system": system,
                "messages": [{"role": "user", "content": user}],
            },
            timeout=120,
        )
    except requests.RequestException as x:
        raise PanggilanAIError(f"gagal menghubungi Anthropic: {x}") from x
    if r.status_code != 200:
        raise PanggilanAIError(f"Anthropic mengembalikan {r.status_code}: {r.text[:500]}")
    data = r.json()
    potongan = data.get("content", [])
    teks = "".join(p.get("text", "") for p in potongan if p.get("type") == "text")
    if not teks:
        raise PanggilanAIError(f"respons Anthropic tidak berisi teks: {data}")
    return teks


def _panggil_openai(
    system, user, cfg, max_tokens, temperature, response_format=None
) -> str:
    url = cfg["base_url"] or DEFAULT_OPENAI_URL
    headers = {"content-type": "application/json"}
    if cfg["api_key"]:
        headers["authorization"] = f"Bearer {cfg['api_key']}"
    payload = {
        "model": cfg["model"],
        "max_tokens": max_tokens,
        "temperature": temperature,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    }
    if response_format is not None:
        payload["response_format"] = response_format
        # OpenRouter dapat memilih beberapa endpoint untuk satu model.
        # Batasi ke endpoint yang benar-benar mendukung parameter schema.
        if "openrouter.ai" in url.lower():
            payload["provider"] = {"require_parameters": True}
    try:
        r = requests.post(
            url,
            headers=headers,
            json=payload,
            timeout=120,
        )
    except requests.RequestException as x:
        raise PanggilanAIError(f"gagal menghubungi provider: {x}") from x
    if r.status_code != 200:
        raise PanggilanAIError(f"provider mengembalikan {r.status_code}: {r.text[:500]}")
    data = r.json()
    try:
        teks = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError) as x:
        raise PanggilanAIError(f"respons provider tidak dikenali: {data}") from x
    if not teks:
        raise PanggilanAIError(f"respons provider kosong: {data}")
    return teks
