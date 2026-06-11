"""
llm.py — Deep LLM client module.

Interface: llm.call(task_name, ctx) -> dict
Hides: prompt templates, retry, fallback, token tracking, structured output parsing.
"""
import json, time, logging, os
from functools import lru_cache
from typing import Any

import openai  # pip install openai

_log = logging.getLogger(__name__)

# --- prompt registry — one entry per task task_name ---
_PROMPTS = {}

def register_prompt(name: str):
    """Decorator: register prompt builder for task `name`."""
    def wrap(fn):
        _PROMPTS[name] = fn
        return fn
    return wrap

def _default_client():
    return openai.OpenAI(
        api_key=os.getenv("LLM_API_KEY"),
        base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
    )

class LLM:
    """Deep module: one public method, hides all LLM plumbing."""

    def __init__(self, client=None, model: str | None = None):
        self._client = client or _default_client()
        self._model = model or os.getenv("LLM_MODEL", "gpt-4o")
        self._stats = {"calls": 0, "tokens": 0, "errors": 0}

    def call(self, task_name: str, ctx: dict[str, Any], **kw) -> dict[str, Any]:
        """
        Single entry point.
        task_name — matches a registered prompt builder.
        ctx — vars injected into prompt template.
                     May include '_llm_config' key for per-request override.
        Returns parsed JSON dict.

        Prompt builder may return:
          - str: plain user message (backward compatible)
          - dict: {"system": "...", "user": "..."} for system+user messages
        """
        # Per-request LLM config override (from frontend settings)
        llm_config = ctx.get("_llm_config")
        if llm_config and isinstance(llm_config, dict):
            override_client = self._build_client(llm_config)
            override_model = llm_config.get("model") or self._model
            prompt = self._build_prompt(task_name, ctx)
            raw = self._chat_with_client(override_client, override_model, prompt, **kw)
            return self._parse(task_name, raw)

        builder = _PROMPTS.get(task_name)
        if not builder:
            raise KeyError(f"Unknown task: {task_name}. Registered: {list(_PROMPTS)}")

        prompt = builder(ctx)
        raw = self._chat(prompt, **kw)
        return self._parse(task_name, raw)

    def _build_client(self, cfg: dict):
        """Build openai client from llm_config dict."""
        return openai.OpenAI(
            api_key=cfg.get("api_key") or os.getenv("LLM_API_KEY"),
            base_url=cfg.get("base_url") or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
        )

    def _build_prompt(self, task_name: str, ctx: dict) -> str:
        """Build prompt (extract config before passing to builder)."""
        clean_ctx = {k: v for k, v in ctx.items() if k != "_llm_config"}
        builder = _PROMPTS.get(task_name)
        if not builder:
            raise KeyError(f"Unknown task: {task_name}")
        return builder(clean_ctx)

    def _chat_with_client(self, client, model, prompt: str | dict, max_retries=2, **kw) -> str:
        """_chat logic extracted to support client override.
        prompt can be str (user msg only) or dict {"system": ..., "user": ...}."""
        messages = self._build_messages(prompt)
        last_err = None
        for attempt in range(max_retries + 1):
            try:
                kwargs = dict(
                    model=model,
                    messages=messages,
                    temperature=kw.get("temperature", 0.3),
                )
                if os.getenv("LLM_JSON_MODE", "1") == "1":
                    kwargs["response_format"] = {"type": "json_object"}
                resp = client.chat.completions.create(**kwargs)
                self._stats["calls"] += 1
                usage = resp.usage
                if usage:
                    self._stats["tokens"] += usage.total_tokens
                return resp.choices[0].message.content
            except (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError) as e:
                _log.warning("LLM attempt %d failed: %s", attempt + 1, e)
                last_err = e
                if attempt < max_retries:
                    time.sleep(2 ** attempt)
        self._stats["errors"] += 1
        raise last_err or RuntimeError("LLM call failed")

    @staticmethod
    def _build_messages(prompt: str | dict) -> list[dict]:
        """Convert prompt to messages list.
        str  -> [{"role": "user", "content": ...}]
        dict -> [{"role": "system", "content": ...}, {"role": "user", "content": ...}]
        """
        if isinstance(prompt, dict):
            msgs = []
            sys_msg = prompt.get("system", "")
            if sys_msg:
                msgs.append({"role": "system", "content": sys_msg})
            msgs.append({"role": "user", "content": prompt.get("user", "")})
            return msgs
        return [{"role": "user", "content": prompt}]

    # --- internals ---

    def _chat(self, prompt: str | dict, max_retries=2, **kw) -> str:
        messages = self._build_messages(prompt)
        last_err = None
        for attempt in range(max_retries + 1):
            try:
                kwargs = dict(
                    model=self._model,
                    messages=messages,
                    temperature=kw.get("temperature", 0.3),
                )
                # response_format=json_object is OpenAI-only; DeepSeek and others may not support it
                if os.getenv("LLM_JSON_MODE", "1") == "1":
                    kwargs["response_format"] = {"type": "json_object"}
                resp = self._client.chat.completions.create(**kwargs)
                self._stats["calls"] += 1
                usage = resp.usage
                if usage:
                    self._stats["tokens"] += usage.total_tokens
                return resp.choices[0].message.content
            except (openai.RateLimitError, openai.APITimeoutError, openai.APIConnectionError) as e:
                _log.warning("LLM attempt %d failed: %s", attempt + 1, e)
                last_err = e
                if attempt < max_retries:
                    time.sleep(2 ** attempt)  # exponential backoff
        self._stats["errors"] += 1
        raise last_err or RuntimeError("LLM call failed")

    def _parse(self, task_name: str, raw: str) -> dict:
        """Extract JSON from LLM output (may have markdown fences)."""
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            _log.error("JSON parse failed for %s. Raw: %.200s", task_name, raw)
            # fallback: return raw under "error" key so caller can decide
            return {"_parse_error": True, "raw": raw}

    def stats(self) -> dict:
        return {**self._stats}

    def reset_stats(self):
        self._stats = {"calls": 0, "tokens": 0, "errors": 0}

# --- convenience shortcut (lazy init, callable) ---
def _call_lazy(task_name: str, ctx: dict, **kw) -> dict:
    """Lazy LLM shortcut — defers client init until first call."""
    return LLM().call(task_name, ctx, **kw)
