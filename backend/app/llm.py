"""One small client for three LLM providers, using plain HTTP.

Every call goes through `complete`, which handles rate limiting, retries on
temporary failures (429 / 5xx / timeouts) and turns provider errors into one
readable `LLMError`.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Any, Callable

import httpx

from . import pace
from .config import settings


log = logging.getLogger("lectern.llm")


class LLMError(RuntimeError):
    """A failure the instructor can read and act on (usually: retry)."""


class _Retryable(Exception):
    def __init__(self, message: str, retry_after: float | None = None, stalled: bool = False):
        super().__init__(message)
        self.retry_after = retry_after
        self.stalled = stalled


JSON_ATTEMPTS = 3
ATTEMPTS = 7  # about 3 minutes of patience: overloaded models usually recover, and jobs run in the background
_RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}
def _throttle(model: str) -> None:
    """Space out requests to a model. Provider limits are per model."""
    if settings.llm_rpm > 0:
        pace.wait_turn(f"model:{model}", 60.0 / settings.llm_rpm)


def _key() -> str:
    return {
        "gemini": settings.gemini_api_key,
        "openai": settings.openai_api_key,
        "ollama": "local",
    }.get(settings.llm_provider, "")


def is_configured() -> bool:
    return bool(_key())


def describe() -> dict[str, Any]:
    return {
        "provider": settings.llm_provider,
        "model": settings.llm_model,
        "qc_model": settings.qc_model,
        "configured": is_configured(),
    }


def _post(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    try:
        resp = httpx.post(url, headers=headers, json=payload, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise _Retryable("the request timed out", stalled=True) from exc
    except httpx.TransportError as exc:
        raise _Retryable(f"network error: {exc}") from exc
    if resp.status_code == 429 and "PerDay" in resp.text:
        raise LLMError(
            "Today's free allowance for this AI model is used up. It resets within 24 hours. "
            "To continue now, choose another model in .env or turn on billing for your key."
        )
    if resp.status_code in _RETRYABLE_STATUS:
        retry_after = resp.headers.get("retry-after")
        raise _Retryable(
            f"HTTP {resp.status_code}: {_error_text(resp)}",
            float(retry_after) if retry_after and retry_after.isdigit() else None,
            stalled=resp.status_code in (502, 504),
        )
    if resp.status_code >= 400:
        raise LLMError(f"{settings.llm_provider} rejected the request (HTTP {resp.status_code}): {_error_text(resp)}")
    return resp.json()


def _error_text(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        err = body.get("error", body)
        if isinstance(err, dict):
            return str(err.get("message") or err)[:300]
        return str(err)[:300]
    except ValueError:
        return resp.text[:300]


def _gemini(system: str, prompt: str, model: str, json_mode: bool, max_tokens: int, temperature: float, reason: bool = False) -> str:
    config: dict[str, Any] = {"maxOutputTokens": max_tokens}
    if reason and re.match(r"gemini-[3-9]", model):
        config["thinkingConfig"] = {"thinkingLevel": "high"}
    # Google advises leaving Gemini 3 at its default temperature.
    if not model.startswith("gemini-3"):
        config["temperature"] = temperature
    if json_mode:
        config["responseMimeType"] = "application/json"
    data = _post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        {"x-goog-api-key": settings.gemini_api_key},
        {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": config,
        },
        timeout=120 if reason else 300,
    )
    candidates = data.get("candidates") or []
    if not candidates:
        reason = (data.get("promptFeedback") or {}).get("blockReason", "no reason given")
        raise LLMError(f"Gemini returned no answer ({reason}).")
    cand = candidates[0]
    if cand.get("finishReason") == "MAX_TOKENS":
        raise LLMError("The model's answer was cut off because it hit the length limit. Retry this step.")
    parts = (cand.get("content") or {}).get("parts") or []
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def _openai(system: str, prompt: str, model: str, json_mode: bool, max_tokens: int, temperature: float, reason: bool = False) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "max_completion_tokens": max_tokens,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    data = _post(
        "https://api.openai.com/v1/chat/completions",
        {"Authorization": f"Bearer {settings.openai_api_key}"},
        payload,
        timeout=300,
    )
    choice = (data.get("choices") or [{}])[0]
    if choice.get("finish_reason") == "length":
        raise LLMError("The model's answer was cut off because it hit the length limit. Retry this step.")
    return (choice.get("message") or {}).get("content") or ""


def _ollama(system: str, prompt: str, model: str, json_mode: bool, max_tokens: int, temperature: float, reason: bool = False) -> str:
    payload: dict[str, Any] = {
        "model": model,
        "stream": False,
        "think": reason,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "options": {"temperature": temperature, "num_ctx": 32768, "num_predict": max_tokens},
    }
    if json_mode:
        payload["format"] = "json"
    data = _post(f"{settings.ollama_url}/api/chat", {}, payload, timeout=1200)
    return (data.get("message") or {}).get("content") or ""


_CALLERS: dict[str, Callable[..., str]] = {
    "gemini": _gemini,
    "openai": _openai,
    "ollama": _ollama,
}


def complete(
    system: str,
    prompt: str,
    *,
    json_mode: bool = False,
    model: str | None = None,
    max_tokens: int = 32000,
    temperature: float = 0.3,
    reason: bool = False,
) -> str:
    """`reason` lets the model think before answering. Slower, but it catches more when checking facts."""
    provider = settings.llm_provider
    caller = _CALLERS.get(provider)
    if caller is None:
        raise LLMError(f"Unknown LLM_PROVIDER '{provider}'. Use gemini, openai or ollama.")
    if not is_configured():
        raise LLMError(f"No API key is set for {provider}. Add it to .env and restart the server.")
    model = model or settings.llm_model
    last: Exception | None = None
    for attempt in range(ATTEMPTS):
        _throttle(model)
        try:
            started = time.monotonic()
            text = caller(system, prompt, model, json_mode, max_tokens, temperature, reason)
            log.info("%s answered in %.0fs (%d characters in, %d out)", model, time.monotonic() - started, len(system) + len(prompt), len(text))
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
            if not text:
                raise LLMError("The model returned an empty answer. Retry this step.")
            return text
        except _Retryable as exc:
            last = exc
            log.warning("%s failed, attempt %d: %s", model, attempt + 1, exc)
            if exc.stalled:
                reason = False  # reasoning sometimes never ends; a plain answer beats none
            if attempt < ATTEMPTS - 1:
                time.sleep(min(exc.retry_after or 4 * (attempt + 1) ** 2, 45))
    raise LLMError(f"{provider} kept failing after {ATTEMPTS} attempts ({last}). The model may be overloaded. Retry in a few minutes.")


# LaTeX commands whose first letter also makes a JSON escape: \\frac would otherwise become a form feed + "rac".
_LATEX = re.compile(
    r"(?<!\\)\\(?=(?:frac|forall|flat|times|theta|tan|text\w*|to|tfrac|tau|triangle\w*|top|beta|bar|begin|binom|bmod|boxed|big\w*|bullet|"
    r"nabla|neq|notin|rho|right\w*|rangle|rm|rfloor|rceil|bf|bot|backslash)(?![a-z]))"
)
_BAD_ESCAPE = re.compile(r'(?<!\\)((?:\\\\)*)\\(?!["\\/bfnrtu])')


def parse_json(text: str, list_key: str | None = None) -> dict[str, Any]:
    """`list_key` names the wrapper to add when a model returns only the list inside it."""
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    for candidate in (cleaned, cleaned[cleaned.find("{") : cleaned.rfind("}") + 1]):
        if not candidate:
            continue
        try:
            value = json.loads(_BAD_ESCAPE.sub(r"\1\\\\", _LATEX.sub(r"\\\\", candidate)), strict=False)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
        if isinstance(value, list) and list_key:
            return {list_key: value}
    raise LLMError("The model's answer was not valid JSON. Retry this step.")


def complete_json(system: str, prompt: str, *, list_key: str | None = None, **kwargs: Any) -> dict[str, Any]:
    ask = prompt
    for attempt in range(JSON_ATTEMPTS):
        text = complete(system, ask, json_mode=True, **kwargs)
        try:
            return parse_json(text, list_key)
        except LLMError:
            log.warning("answer was not valid JSON (attempt %d, %d characters, ends %r)", attempt + 1, len(text), text[-60:])
            if attempt == JSON_ATTEMPTS - 1:
                raise
            ask = prompt + "\n\nYour previous answer was not valid JSON. Reply with one valid JSON object only."
    raise AssertionError("unreachable")


# ---------------------------------------------------------------- embeddings

EMBEDDERS = {"gemini": "gemini-embedding-001", "openai": "text-embedding-3-small", "ollama": "nomic-embed-text"}


def embedder() -> str:
    return EMBEDDERS.get(settings.llm_provider, "")


def embed(texts: list[str], *, query: bool = False) -> list[list[float]]:
    """768 numbers per text that capture its meaning, for finding related passages."""
    model, out = embedder(), []
    for start in range(0, len(texts), 100):
        out += _embed_batch(model, texts[start:start + 100], query)
    return out


def _embed_batch(model: str, texts: list[str], query: bool) -> list[list[float]]:
    last: Exception | None = None
    for attempt in range(3):
        try:
            if settings.llm_provider == "gemini":
                task = "RETRIEVAL_QUERY" if query else "RETRIEVAL_DOCUMENT"
                data = _post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:batchEmbedContents",
                    {"x-goog-api-key": settings.gemini_api_key},
                    {"requests": [
                        {"model": f"models/{model}", "content": {"parts": [{"text": t}]}, "taskType": task, "outputDimensionality": 768}
                        for t in texts]},
                    timeout=60,
                )
                return [e["values"] for e in data["embeddings"]]
            if settings.llm_provider == "openai":
                data = _post(
                    "https://api.openai.com/v1/embeddings", {"Authorization": f"Bearer {settings.openai_api_key}"},
                    {"model": model, "input": texts, "dimensions": 768}, timeout=60,
                )
                return [e["embedding"] for e in sorted(data["data"], key=lambda e: e["index"])]
            if settings.llm_provider == "ollama":
                return _post(f"{settings.ollama_url}/api/embed", {}, {"model": model, "input": texts}, timeout=120)["embeddings"]
            raise LLMError("This provider has no embedding model.")
        except _Retryable as exc:
            last = exc
            if attempt < 2:
                time.sleep(min(exc.retry_after or 3 * (attempt + 1), 30))
    raise LLMError(f"Embeddings kept failing ({last}).")
