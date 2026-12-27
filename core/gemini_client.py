from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable


GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta"

_MODEL_CACHE: dict[str, tuple[float, list[str]]] = {}
_SESSION_MODEL: dict[str, str] = {}
_DEAD_MODELS: set[str] = set()
_CACHE_TTL_SECONDS = 86400

MAX_CONTEXT_TOKENS = 8192
MAX_HISTORY_CHARS = 28000

_EXCLUDED_KEYWORDS = (
    "embedding", "aqa", "imagen", "image", "veo", "tts", "audio",
    "whisper", "transcribe", "nano-banana", "robotics", "computer-use",
    "learnlm", "moderation",
)


def _disk_cache_path():
    try:
        from core.config import get_data_dir
        return get_data_dir() / "last_working_model.txt"
    except Exception:
        return None


def _load_cached_model() -> str | None:
    p = _disk_cache_path()
    if p and p.exists():
        try:
            val = p.read_text(encoding="utf-8").strip()
            if val and val not in _DEAD_MODELS:
                return val
        except Exception:
            pass
    return None


def _save_cached_model(model: str) -> None:
    p = _disk_cache_path()
    if p and model:
        try:
            p.write_text(model.strip(), encoding="utf-8")
        except Exception:
            pass


def _score_model(model_name: str) -> tuple[int, int, int, float]:
    name = model_name.lower()
    if any(bad in name for bad in _EXCLUDED_KEYWORDS):
        return (-1, 0, 0, 0.0)
    is_gemini = 1 if "gemini" in name else 0
    ver_match = re.search(r"gemini-(\d+(?:\.\d+)?)", name)
    version = float(ver_match.group(1)) if ver_match else 0.0
    is_stable = 0 if any(tag in name for tag in ("exp", "preview", "alpha", "beta")) else 1
    if "flash-lite" in name:
        variant = 3  # Fastest & most reliable for desktop chat
    elif "flash" in name:
        variant = 2
    elif "pro" in name:
        variant = 1
    else:
        variant = 0
    return (is_gemini, is_stable, variant, version)


def get_session_model(api_key: str) -> str | None:
    return _SESSION_MODEL.get((api_key or "").strip())


def reset_session_model(api_key: str | None = None) -> None:
    if api_key is None:
        _SESSION_MODEL.clear()
        _MODEL_CACHE.clear()
        _DEAD_MODELS.clear()
    else:
        k = api_key.strip()
        _SESSION_MODEL.pop(k, None)
        _MODEL_CACHE.pop(k, None)
        _DEAD_MODELS.clear()


def trim_history_to_context_window(
    history: list[dict[str, str]] | None,
    max_chars: int = MAX_HISTORY_CHARS,
) -> list[dict[str, str]]:
    if not history:
        return []
    kept: list[dict[str, str]] = []
    used = 0
    for item in reversed(history):
        text = (item.get("text") or "").strip()
        if not text:
            continue
        cost = len(text) + 16
        if kept and (used + cost) > max_chars:
            break
        kept.append({"role": item.get("role", "user"), "text": text})
        used += cost
    kept.reverse()
    return kept


def discover_best_models(api_key: str, timeout: int = 10) -> list[str]:
    api_key = (api_key or "").strip()
    if not api_key:
        return []
    now = time.time()
    cached = _MODEL_CACHE.get(api_key)
    if cached and (now - cached[0]) < _CACHE_TTL_SECONDS and cached[1]:
        return cached[1]

    url = f"{GEMINI_API_BASE}/models?key={api_key}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except Exception:
        return cached[1] if cached else []

    candidates = []
    for item in body.get("models") or []:
        if "generateContent" not in (item.get("supportedGenerationMethods") or []):
            continue
        short_name = (item.get("name") or "").strip().replace("models/", "", 1)
        if short_name and _score_model(short_name)[0] > 0:
            candidates.append(short_name)

    ranked = sorted(set(candidates), key=_score_model, reverse=True)
    if ranked:
        _MODEL_CACHE[api_key] = (now, ranked)
    return ranked


def _ordered_models(api_key: str) -> list[str]:
    pinned = _SESSION_MODEL.get(api_key) or _load_cached_model()
    models = _MODEL_CACHE.get(api_key, (0, []))[1]
    if not pinned:
        models = discover_best_models(api_key)
    out = []
    if pinned and pinned not in _DEAD_MODELS:
        out.append(pinned)
    for m in models:
        if m != pinned and m not in _DEAD_MODELS:
            out.append(m)
    if not out:
        models = discover_best_models(api_key)
        out = [m for m in models if m not in _DEAD_MODELS]
    return out


def _post_generate(api_key: str, model: str, payload: dict[str, Any], timeout: int) -> tuple[dict | None, str | None, bool]:
    """Returns (json_body, error_msg, should_rotate)."""
    url = f"{GEMINI_API_BASE}/models/{model}:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8")), None, False
    except urllib.error.HTTPError as exc:
        try:
            err_body = json.loads(exc.read().decode("utf-8"))
            detail = err_body.get("error", {}).get("message", "")
        except Exception:
            detail = str(exc.reason)
        msg = f"API error ({exc.code}): {detail or 'request failed'}"
        return None, msg, exc.code in (400, 404, 429, 500, 503)
    except (urllib.error.URLError, TimeoutError) as exc:
        return None, f"Network error: {exc}", True
    except Exception as exc:
        return None, f"Request failed: {exc}", True


def generate_gemini_with_tools(
    api_key: str,
    user_text: str,
    *,
    system_instruction: str = "",
    history: list[dict[str, str]] | None = None,
    search_fn: Callable[[str], str] | None = None,
    timeout: int = 12,
) -> tuple[str | None, str | None, bool, str | None]:
    """Single-call native Gemini function-calling loop.

    Gemini understands FULL chat context and calls web_search(query) ONLY when live facts are needed.
    Returns (reply_text, model_used, used_web_search, error_message).
    """
    api_key = (api_key or "").strip()
    if not api_key:
        return None, None, False, "Backend AI service key is not configured."

    trimmed_history = trim_history_to_context_window(history, max_chars=MAX_HISTORY_CHARS)
    contents: list[dict[str, Any]] = []
    for item in trimmed_history:
        role = item.get("role", "user")
        api_role = "model" if role in ("model", "assistant", "mizu") else "user"
        contents.append({"role": api_role, "parts": [{"text": item["text"]}]})
    contents.append({"role": "user", "parts": [{"text": user_text.strip()}]})

    tools_decl = None
    if search_fn is not None:
        tools_decl = [{
            "functionDeclarations": [{
                "name": "web_search",
                "description": (
                    "Search the live web for ANY current, changing, or real-time fact: current officeholders "
                    "(president, prime minister, education minister, CM, CEO, governor, etc.), follow-up questions "
                    "asking 'who' about a role, weather, news, prices, stocks, crypto, sports scores, releases, or elections. "
                    "Always include the current year in the query when helpful."
                ),
                "parameters": {
                    "type": "OBJECT",
                    "properties": {
                        "query": {
                            "type": "STRING",
                            "description": "Concise English web search query to find the exact current answer.",
                        }
                    },
                    "required": ["query"],
                },
            }]
        }]

    last_error = "No model responded."
    cached_web_result: str | None = None
    for model in _ordered_models(api_key):
        used_search = False
        conv = list(contents)
        payload: dict[str, Any] = {
            "contents": conv,
            "generationConfig": {"temperature": 0.4, "maxOutputTokens": 700},
        }
        if system_instruction and system_instruction.strip():
            payload["system_instruction"] = {"parts": [{"text": system_instruction.strip()}]}
        if cached_web_result:
            grounded = ((system_instruction.strip() + "\n\n") if system_instruction else "") + "USE THESE LIVE WEB RESULTS TO ANSWER DIRECTLY:\n" + cached_web_result
            payload["system_instruction"] = {"parts": [{"text": grounded}]}
        elif tools_decl:
            payload["tools"] = tools_decl

        body, err, rotate = _post_generate(api_key, model, payload, timeout=timeout)
        if err:
            last_error = err
            if rotate:
                _DEAD_MODELS.add(model)
                if model == _SESSION_MODEL.get(api_key):
                    _SESSION_MODEL.pop(api_key, None)
                continue
            return None, model, False, err

        candidates = (body or {}).get("candidates") or []
        if not candidates:
            last_error = "Empty response from model."
            continue
        content = candidates[0].get("content") or {}
        parts = content.get("parts") or []

        # Check if Gemini requested web_search
        fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
        if fn_calls and search_fn is not None:
            fc = fn_calls[0]
            if fc.get("name") == "web_search":
                q = str((fc.get("args") or {}).get("query") or user_text).strip()
                used_search = True
                web_result = cached_web_result if cached_web_result is not None else search_fn(q)
                cached_web_result = web_result
                conv.append({"role": "model", "parts": parts})
                conv.append({
                    "role": "user",
                    "parts": [{
                        "functionResponse": {
                            "name": "web_search",
                            "response": {"result": web_result},
                        }
                    }],
                })
                payload2 = {
                    "contents": conv,
                    "generationConfig": {"temperature": 0.3, "maxOutputTokens": 700},
                }
                if tools_decl:
                    payload2["tools"] = tools_decl
                if system_instruction and system_instruction.strip():
                    payload2["system_instruction"] = {"parts": [{"text": system_instruction.strip()}]}
                body2, err2, _rotate2 = _post_generate(api_key, model, payload2, timeout=timeout)
                parts = []
                if body2 and (body2.get("candidates") or []):
                    parts = (body2["candidates"][0].get("content") or {}).get("parts") or []

                reply = "".join(pt.get("text", "") for pt in parts).strip()
                if not reply:
                    # Guaranteed direct grounded reply fallback (works on every Gemini model)
                    grounded_sys = (
                        (system_instruction.strip() + "\n\n") if system_instruction else ""
                    ) + "USE THESE LIVE WEB RESULTS TO ANSWER DIRECTLY:\n" + web_result
                    payload3 = {
                        "contents": contents,
                        "system_instruction": {"parts": [{"text": grounded_sys}]},
                        "generationConfig": {"temperature": 0.3, "maxOutputTokens": 700},
                    }
                    body3, err3, rotate3 = _post_generate(api_key, model, payload3, timeout=timeout)
                    if body3 and (body3.get("candidates") or []):
                        p3 = (body3["candidates"][0].get("content") or {}).get("parts") or []
                        reply = "".join(pt.get("text", "") for pt in p3).strip()
                    elif err3:
                        last_error = err3
                        if rotate3:
                            _DEAD_MODELS.add(model)
                            continue
                if reply:
                    _SESSION_MODEL[api_key] = model
                    _save_cached_model(model)
                    return reply, model, True, None
                last_error = err2 or "Empty response after search."
                continue

        reply = "".join(p.get("text", "") for p in parts).strip()
        if reply:
            _SESSION_MODEL[api_key] = model
            _save_cached_model(model)
            return reply, model, (used_search or cached_web_result is not None), None
        last_error = "Model returned no text."

    return None, None, False, last_error


def generate_gemini_reply(
    api_key: str,
    user_text: str,
    *,
    system_instruction: str = "",
    history: list[dict[str, str]] | None = None,
    timeout: int = 12,
) -> tuple[str | None, str | None, str | None]:
    reply, model, _used, err = generate_gemini_with_tools(
        api_key, user_text, system_instruction=system_instruction, history=history, search_fn=None, timeout=timeout
    )
    return reply, model, err
