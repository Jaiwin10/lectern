"""One small client for three LLM providers, using plain HTTP.

Every call goes through `complete`, which handles rate limiting, retries on
temporary failures (429 / 5xx / timeouts) and turns provider errors into one
readable `LLMError`.
"""

from __future__ import annotations

from contextvars import ContextVar
import json
import logging
import re
import time
from typing import Any, Callable

import httpx

from . import answers, pace
from .config import settings


log = logging.getLogger("lectern.llm")


class LLMError(RuntimeError):
    """A failure the instructor can read and act on (usually: retry)."""


class AllowanceUsed(LLMError):
    """Every free model we may use is finished for today. `resets_at` is when the first comes back."""

    def __init__(self, resets_at: float):
        self.resets_at = resets_at
        hours = max(1, round((resets_at - time.time()) / 3600))
        super().__init__(f"Today's free AI allowance is used up. It resets in about {hours} hour{'s' if hours > 1 else ''}.")


class _DailyLimit(Exception):
    def __init__(self, seconds: float):
        super().__init__("daily free allowance used up")
        self.seconds = seconds


class _Retryable(Exception):
    def __init__(self, message: str, retry_after: float | None = None, stalled: bool = False):
        super().__init__(message)
        self.retry_after = retry_after
        self.stalled = stalled


JSON_ATTEMPTS = 3
LONG_WAIT = 600  # seconds; asked to wait longer than this, we treat the allowance as finished for now
ATTEMPTS = 7  # about 3 minutes of patience: overloaded models usually recover, and jobs run in the background
_RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504, 529}
# Input tokens a minute that free accounts may send, for models where that is the limit that bites.
_TOKENS_A_MINUTE = {"gemma-": 16_000}


def _allowance(model: str) -> int | None:
    return next((n for start, n in _TOKENS_A_MINUTE.items() if model.startswith(start)), None)


def _size(text: str) -> int:
    """Roughly how many tokens a text takes. Scripts such as Hindi or Chinese need about one per character."""
    plain = sum(c < "\u0250" for c in text)
    return plain * 2 // 7 + (len(text) - plain)


def _fits(model: str, text: str) -> bool:
    most = _allowance(model)
    return most is None or _size(text) < 0.95 * most


def _throttle(model: str, text: str = "") -> None:
    """Space out requests to a model. Provider limits are per model."""
    gap = 60.0 / settings.llm_rpm if settings.llm_rpm > 0 else 0.0
    most = _allowance(model)
    if most:  # a long request uses up more of the minute than a short one
        gap = max(gap, 60.0 * _size(text) / (0.9 * most))
    if gap:
        pace.wait_turn(f"model:{model}", gap)


def _key() -> str:
    return {
        "gemini": settings.gemini_api_key,
        "openai": settings.openai_api_key,
        "ollama": "local",
    }.get(settings.llm_provider, "")


def is_configured() -> bool:
    return bool(_key())


def _first_back(times: list[float], models: int) -> float | None:
    """When the first writer comes back, if every one of them is used up."""
    return min(times) if times and len(times) == models else None


def describe() -> dict[str, Any]:
    return {
        "provider": settings.llm_provider,
        "model": settings.llm_model,
        "qc_model": settings.qc_model,
        "configured": is_configured(),
        # Only a local model keeps text on this computer. A free Gemini key lets Google use what is sent.
        "stays_here": settings.llm_provider == "ollama",
        "waiting_until": _first_back([t for t in (_resting.get(n, 0) for n in settings.llm_chain) if t > time.time()], len(settings.llm_chain)),
    }


def _post(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float) -> dict[str, Any]:
    try:
        resp = httpx.post(url, headers=headers, json=payload, timeout=timeout)
    except httpx.TimeoutException as exc:
        raise _Retryable("the request timed out", stalled=True) from exc
    except httpx.TransportError as exc:
        raise _Retryable(f"network error: {exc}") from exc
    if resp.status_code == 429:
        # The reply names every limit, daily ones included, even when only a short pause is needed.
        # The wait it asks for is what tells them apart.
        asked = re.search(r'"retryDelay":\s*"(\d+)', resp.text)
        seconds = float(asked.group(1)) if asked else 0.0
        if seconds > LONG_WAIT or (not asked and "PerDay" in resp.text):
            raise _DailyLimit(seconds or 3600.0)
        raise _Retryable(f"HTTP 429: {_error_text(resp)}", seconds + 1 if asked else None)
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
    if reason and re.match(r"gemini-[3-9]|gemma-[4-9]", model):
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
        # Of 189 answers from a lightweight model, 99% came within 39 seconds and none took over 56. The stronger ones took
        # up to 131. A request that is silent for longer has never been seen to answer. Gemma is slow, not silent.
        timeout=_patience.get() or (60 if "-lite" in model else 300 if model.startswith("gemma") else 150),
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
        timeout=_patience.get() or 300,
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
    quick: bool = False,
    glance: bool = False,
) -> str:
    """`reason` lets the model think before answering. Slower, but it catches more when checking facts.
    `quick` is for when a teacher is waiting: the best model gets one minute, then the lightweight ones take over.
    `glance` is for a question worth a few seconds and no more. Each lightweight model is asked once."""
    provider = settings.llm_provider
    caller = _CALLERS.get(provider)
    if caller is None:
        raise LLMError(f"Unknown LLM_PROVIDER '{provider}'. Use gemini, openai or ollama.")
    if not is_configured():
        raise LLMError(f"No API key is set for {provider}. Add it to .env and restart the server.")
    chain = _chain(model or settings.llm_model)
    if quick:
        chain = _quick(chain)
    if glance and provider == "ollama":
        raise LLMError("A model on this computer is too slow to ask while the teacher waits.")
    overloaded: _Retryable | None = None
    too_long = False
    for place, name in enumerate(chain):
        if min(_resting.get(name, 0), _look_again.get(name, 0)) > time.time():
            continue
        if _busy.get(name, 0) > time.time() and any(_resting.get(n, 0) <= time.time() for n in chain[place + 1:]):
            continue  # it was overloaded a moment ago, and another can answer
        if not _fits(name, system + prompt):
            too_long = True
            continue
        try:
            # With another model to turn to, don't wait long for a busy one.
            tries = 1 if glance else ATTEMPTS if place == len(chain) - 1 else min(ATTEMPTS, 2)
            _patience.set(GLANCE if glance else QUICK if quick and place < len(chain) - 1 else None)
            text = _ask(caller, name, tries, system, prompt, json_mode, max_tokens, temperature, reason, wait=not glance)
            _resting.pop(name, None)
            return text
        except _DailyLimit as exc:
            log.warning("%s: %s, back in %.1f hours", name, exc, exc.seconds / 3600)
            _resting[name] = time.time() + exc.seconds
            _look_again[name] = time.time() + LOOK_AGAIN
        except _Retryable as exc:
            overloaded = exc
            _busy[name] = time.time() + BUSY_REST
    if overloaded is not None:
        raise LLMError(f"The AI models are overloaded right now ({overloaded}). Retry in a few minutes.")
    waits = [_resting[n] for n in chain if _resting.get(n, 0) > time.time()]
    if waits:
        raise AllowanceUsed(min(waits))
    raise LLMError("This is too long for the free AI model." if too_long else "No AI model is available right now. Retry in a few minutes.")


# When each model's daily allowance comes back, as the provider reported it.
_resting: dict[str, float] = {}
BUSY_REST = 120  # seconds before trying an overloaded model again while others can answer
_busy: dict[str, float] = {}
# Google once said "23 hours" and the model answered 13 minutes later. Asking again costs nothing.
LOOK_AGAIN = 1800
_look_again: dict[str, float] = {}
# The benchmark turns this on: one named model, no stand-ins and no remembered answers.
PURE = False


QUICK = 60  # seconds
GLANCE = 7
_patience: ContextVar[int | None] = ContextVar("lectern_patience", default=None)


def _quick(chain: tuple[str, ...]) -> tuple[str, ...]:
    """The best model that isn't resting or overloaded, then the lightweight ones."""
    now = time.time()
    light = tuple(n for n in chain if "-lite" in n)
    free = [n for n in chain if n not in light and max(_resting.get(n, 0), _busy.get(n, 0)) <= now]
    return (*free[:1], *light) if light else chain


def _chain(model: str) -> tuple[str, ...]:
    if not PURE:
        for chain in (settings.llm_chain, settings.qc_chain):
            if chain and model == chain[0]:
                return chain
    return (model,)


def name_for(model: str) -> str:
    """The model that is answering for `model` at the moment, for the record on a review."""
    now = time.time()
    names = [n for n in _chain(model) if _resting.get(n, 0) <= now]
    names.sort(key=lambda n: _busy.get(n, 0) > now)  # stable, so the best free one stays first
    return f"{settings.llm_provider}/{names[0] if names else model}"


def _ask(caller, model, tries, system, prompt, json_mode, max_tokens, temperature, reason, wait=True) -> str:
    for attempt in range(tries):
        if wait:  # a glance can't queue behind a lesson that is being written
            _throttle(model, system + prompt)
        try:
            started = time.monotonic()
            text = caller(system, prompt, model, json_mode, max_tokens, temperature, reason)
            log.info("%s answered in %.0fs (%d characters in, %d out)", model, time.monotonic() - started, len(system) + len(prompt), len(text))
            text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
            if not text:
                raise LLMError("The model returned an empty answer. Retry this step.")
            return text
        except _Retryable as exc:
            log.warning("%s failed, attempt %d: %s", model, attempt + 1, exc)
            if attempt == tries - 1 or exc.stalled and tries < ATTEMPTS:
                raise  # a silent model isn't asked twice when another can answer
            if exc.stalled:
                reason = False  # reasoning sometimes never ends; a plain answer beats none
            time.sleep(min(exc.retry_after or 4 * (attempt + 1) ** 2, 45))
    raise AssertionError("unreachable")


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


def complete_json(system: str, prompt: str, *, list_key: str | None = None, remember: bool = False, **kwargs: Any) -> dict[str, Any]:
    """`remember` reuses the answer when exactly the same question is asked again within a week."""
    known = answers.key(system, prompt, kwargs.get("model"), kwargs.get("reason")) if remember and not PURE else None
    if known and (kept := answers.get(known)) is not None:
        return kept
    ask = prompt
    for attempt in range(JSON_ATTEMPTS):
        text = complete(system, ask, json_mode=True, **kwargs)
        try:
            data = parse_json(text, list_key)
            if known:
                answers.put(known, data)
            return data
        except LLMError:
            log.warning("answer was not valid JSON (attempt %d, %d characters, ends %r)", attempt + 1, len(text), text[-60:])
            if attempt == JSON_ATTEMPTS - 1 or kwargs.get("glance"):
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
        except _DailyLimit as exc:
            raise LLMError("Today's free allowance for meaning-based search is used up.") from exc
        except _Retryable as exc:
            last = exc
            if attempt < 2:
                time.sleep(min(exc.retry_after or 3 * (attempt + 1), 30))
    raise LLMError(f"Embeddings kept failing ({last}).")
