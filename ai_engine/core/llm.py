"""
llm.py — Deep LLM client module.
Interface: llm.call(task_name, ctx) -> dict
Hides: prompt templates, retry, fallback, token tracking, structured output parsing.
v0.2.1: Lazy client initialization — server starts without API key.
"""
import json, time, logging, os
from typing import Any
try:
    import openai  # pip install openai
    _OPENAI_AVAILABLE = True
except ImportError:
    _OPENAI_AVAILABLE = False
    openai = None  # type: ignore
_log = logging.getLogger(__name__)
# --- prompt registry — one entry per task task_name ---
_PROMPTS = {}
def register_prompt(name: str):
    """Decorator: register prompt builder for task `name`."""
    def wrap(fn):
        _PROMPTS[name] = fn
        return fn
    return wrap
class LLM:
    """Deep module: one public method, hides all LLM plumbing.
    延迟初始化：__init__ 不创建 openai 客户端，也不读环境变量。
    真正发起请求时（client 属性 / call 方法）才创建客户端。
    因此没有 API key 也能正常实例化，服务可无 key 启动。
    """
    def __init__(self, client=None, model=None):
        self._client = client  # 可能是 None，稍后延迟创建
        self.model = model or os.getenv("LLM_MODEL", "gpt-4o-mini")
        self._stats = {"calls": 0, "tokens": 0, "errors": 0}
        # 判断是否“可用”：显式传了 client，或环境变量里有任意一个 key
        self._available = client is not None or bool(
            os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY")
        )
    # ---- 可用性 ----
    @property
    def available(self) -> bool:
        """是否配置了 API key，能否发起真实调用。"""
        return self._available
    # ---- 延迟客户端 ----
    @property
    def client(self):
        if self._client is None:
            if not _OPENAI_AVAILABLE:
                raise RuntimeError("openai 包未安装，无法发起 LLM 调用")
            api_key = os.getenv("OPENAI_API_KEY") or os.getenv("LLM_API_KEY")
            if not api_key:
                raise RuntimeError(
                    "OPENAI_API_KEY / LLM_API_KEY 均未设置，"
                    "请配置环境变量或在请求中携带 llm_config"
                )
            self._client = openai.OpenAI(
                api_key=api_key,
                base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
            )
            _log.info("LLM client lazily initialized: model=%s, base_url=%s",
                      self.model, os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"))
        return self._client
    # ============================================================
    #  公开入口
    # ============================================================
    def call(self, task_name: str, ctx: dict[str, Any], **kw) -> dict[str, Any]:
        """
        Single entry point.
        task_name — matches a registered prompt builder.
        ctx — vars injected into prompt template.
              May include '_llm_config' key for per-request override.
        Returns parsed JSON dict.
        """
        # 每请求覆盖（前端 settings 传来的 llm_config）
        llm_config = ctx.get("_llm_config")
        if llm_config and isinstance(llm_config, dict) and llm_config.get("api_key"):
            override_client = self._build_client(llm_config)
            override_model = llm_config.get("model") or self.model
            prompt = self._build_prompt(task_name, ctx)
            raw = self._chat_with_client(override_client, override_model, prompt, **kw)
            return self._parse(task_name, raw)
        builder = _PROMPTS.get(task_name)
        if not builder:
            raise KeyError(f"Unknown task: {task_name}. Registered: {list(_PROMPTS)}")
        prompt = builder(ctx)
        raw = self._chat(prompt, **kw)
        return self._parse(task_name, raw)
    # ============================================================
    #  内部
    # ============================================================
    def _build_client(self, cfg: dict):
        """Build openai client from llm_config dict."""
        if not _OPENAI_AVAILABLE:
            raise RuntimeError("openai 包未安装")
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
    def _chat_with_client(self, client, model, prompt, max_retries=2, **kw) -> str:
        """_chat logic extracted to support client override."""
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
            except (openai.RateLimitError, openai.APITimeoutError,
                    openai.APIConnectionError) as e:
                _log.warning("LLM attempt %d failed: %s", attempt + 1, e)
                last_err = e
                if attempt < max_retries:
                    time.sleep(2 ** attempt)
        self._stats["errors"] += 1
        raise last_err or RuntimeError("LLM call failed")
    @staticmethod
    def _build_messages(prompt) -> list[dict]:
        if isinstance(prompt, dict):
            msgs = []
            sys_msg = prompt.get("system", "")
            if sys_msg:
                msgs.append({"role": "system", "content": sys_msg})
            msgs.append({"role": "user", "content": prompt.get("user", "")})
            return msgs
        return [{"role": "user", "content": prompt}]
    def _chat(self, prompt, max_retries=2, **kw) -> str:
        """走全局 client（延迟初始化）。"""
        # 注意：这里用 self.client（property）而不是 self._client，
        # 这样无 key 时会在第一次真实调用时才抛 RuntimeError，
        # 而不是在服务启动时就失败。
        return self._chat_with_client(self.client, self.model, prompt,
                                      max_retries=max_retries, **kw)
    def _parse(self, task_name: str, raw: str) -> dict:
        """Extract JSON from LLM output (may have markdown fences)."""
        raw = raw.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[-1].rsplit("```", 1)[0].strip()
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            _log.error("JSON parse failed for %s. Raw: %.200s", task_name, raw)
            return {"_parse_error": True, "raw": raw}
    def stats(self) -> dict:
        return {**self._stats}
    def reset_stats(self):
        self._stats = {"calls": 0, "tokens": 0, "errors": 0}
# --- convenience shortcut (lazy init, callable) ---
def _call_lazy(task_name: str, ctx: dict, **kw) -> dict:
    """Lazy LLM shortcut — defers client init until first call."""
    return LLM().call(task_name, ctx, **kw)