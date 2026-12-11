"""Free-tier LLM providers with automatic fallback and usage accounting.

Only free options are used at runtime:
  * Google Gemini API free tier (key from Google AI Studio)
  * Groq free tier (OpenAI-compatible endpoint, open-weight models)
Every call is counted (requests + approximate tokens) so the app can show
the real cost of one run in the AI disclosure panel.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field

import requests

DEFAULT_GEMINI_MODELS = ["gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.6-flash", "gemini-3.8-flash"]
DEFAULT_GROQ_MODELS = ["openai/gpt-oss-120b", "llama-3.3-70b-versatile"]


class LLMError(RuntimeError):
    pass


@dataclass
class Usage:
    calls: int = 0
    prompt_tokens: int = 0
    output_tokens: int = 0
    log: list = field(default_factory=list)

    def add(self, provider: str, model: str, step: str, p_tok: int, o_tok: int, seconds: float):
        self.calls += 1
        self.prompt_tokens += p_tok
        self.output_tokens += o_tok
        self.log.append({"step": step, "provider": provider, "model": model,
                         "prompt_tokens": p_tok, "output_tokens": o_tok,
                         "seconds": round(seconds, 2)})


def _approx_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, models: list[str] | None = None):
        self.api_key = api_key
        env_model = os.getenv("GEMINI_MODEL")
        self.models = [env_model] if env_model else (models or DEFAULT_GEMINI_MODELS)

    def complete(self, system: str, user: str, model: str) -> tuple[str, int, int]:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"},
        }
        r = requests.post(url, params={"key": self.api_key}, json=body, timeout=40)
        if r.status_code != 200:
            raise LLMError(f"gemini {model} HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        meta = data.get("usageMetadata", {})
        return text, meta.get("promptTokenCount", _approx_tokens(system + user)), \
            meta.get("candidatesTokenCount", _approx_tokens(text))


class GroqProvider:
    name = "groq"

    def __init__(self, api_key: str, models: list[str] | None = None):
        self.api_key = api_key
        env_model = os.getenv("GROQ_MODEL")
        self.models = [env_model] if env_model else (models or DEFAULT_GROQ_MODELS)

    def complete(self, system: str, user: str, model: str) -> tuple[str, int, int]:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.api_key}"},
            json={"model": model, "temperature": 0.2,
                  "response_format": {"type": "json_object"},
                  "messages": [{"role": "system", "content": system},
                               {"role": "user", "content": user}]},
            timeout=40,
        )
        if r.status_code != 200:
            raise LLMError(f"groq {model} HTTP {r.status_code}: {r.text[:200]}")
        data = r.json()
        text = data["choices"][0]["message"]["content"]
        u = data.get("usage", {})
        return text, u.get("prompt_tokens", _approx_tokens(system + user)), \
            u.get("completion_tokens", _approx_tokens(text))


def parse_json(text: str):
    """Parse model output as JSON, tolerating code fences or leading prose."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"(\{.*\}|\[.*\])", text, re.S)
        if not m:
            raise
        return json.loads(m.group(1))


class LLM:
    """Tries each provider/model in order; first valid JSON answer wins."""

    def __init__(self, providers: list, usage: Usage | None = None):
        if not providers:
            raise LLMError("No free-tier API key configured (GEMINI_API_KEY or GROQ_API_KEY).")
        self.providers = providers
        self.usage = usage or Usage()

    @classmethod
    def from_env(cls, gemini_key: str | None = None, groq_key: str | None = None):
        gemini_key = gemini_key or os.getenv("GEMINI_API_KEY")
        groq_key = groq_key or os.getenv("GROQ_API_KEY")
        providers = []
        if gemini_key:
            providers.append(GeminiProvider(gemini_key))
        if groq_key:
            providers.append(GroqProvider(groq_key))
        return cls(providers)

    def json(self, system: str, user: str, step: str):
        errors = []
        for p in self.providers:
            for model in p.models:
                for attempt in range(2):
                    t0 = time.time()
                    try:
                        text, pt, ot = p.complete(system, user, model)
                        result = parse_json(text)
                        self.usage.add(p.name, model, step, pt, ot, time.time() - t0)
                        print(f"[proofpilot] {step} ok {p.name}/{model} {time.time()-t0:.1f}s", flush=True)
                        return result
                    except (LLMError, requests.RequestException, KeyError,
                            IndexError, json.JSONDecodeError) as e:
                        errors.append(str(e)[:160])
                        print(f"[proofpilot] {step} fail {p.name}/{model} {time.time()-t0:.1f}s: {str(e)[:200]}", flush=True)
                        if ("429" in str(e) or "503" in str(e)) and attempt == 0:
                            time.sleep(4)
                            continue
                        break
        raise LLMError("All free providers failed: " + " | ".join(errors[-4:]))
