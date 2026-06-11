"""
browser.py — 浏览器驱动抽象层

提供统一的浏览器操作接口，支持两种模式：
  1. Playwright 模式：使用 Playwright 控制真实浏览器
  2. 模拟模式：不依赖 Playwright，返回模拟数据（用于测试）

Playwright 作为可选依赖，在 `playwright_available()` 为 True 时启用。
"""
from __future__ import annotations

import json
import logging
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .models import Platform

_log = logging.getLogger(__name__)


# ============================================================
# 检查 Playwright 是否可用
# ============================================================

def playwright_available() -> bool:
    """检查 Playwright 是否已安装"""
    try:
        import playwright  # noqa: F401
        return True
    except ImportError:
        return False


# ============================================================
# 浏览器操作结果
# ============================================================

@dataclass
class PageActionResult:
    """页面操作结果"""
    success: bool
    data: dict = field(default_factory=dict)
    error: str = ""
    screenshot_path: str = ""   # 调试截图路径

    @classmethod
    def ok(cls, **data) -> PageActionResult:
        return cls(success=True, data=data)

    @classmethod
    def fail(cls, error: str, screenshot: str = "") -> PageActionResult:
        return cls(success=False, error=error, screenshot_path=screenshot)


# ============================================================
# 浏览器驱动抽象
# ============================================================

class BrowserDriver(ABC):
    """浏览器驱动抽象基类"""

    @abstractmethod
    async def launch(self, headless: bool = True) -> None:
        """启动浏览器"""
        ...

    @abstractmethod
    async def close(self) -> None:
        """关闭浏览器"""
        ...

    @abstractmethod
    async def navigate(self, url: str) -> PageActionResult:
        """导航到指定 URL"""
        ...

    @abstractmethod
    async def set_cookies(self, cookies: list[dict]) -> bool:
        """设置 Cookie"""
        ...

    @abstractmethod
    async def get_cookies(self) -> list[dict]:
        """获取当前页面的 Cookie"""
        ...

    @abstractmethod
    async def click(self, selector: str) -> PageActionResult:
        """点击元素"""
        ...

    @abstractmethod
    async def fill(self, selector: str, value: str) -> PageActionResult:
        """填写输入框"""
        ...

    @abstractmethod
    async def select(self, selector: str, value: str) -> PageActionResult:
        """选择下拉选项"""
        ...

    @abstractmethod
    async def get_text(self, selector: str) -> str:
        """获取元素文本"""
        ...

    @abstractmethod
    async def hover(self, selector: str) -> PageActionResult:
        """悬停到元素上"""
        ...

    @abstractmethod
    async def get_current_url(self) -> str:
        """获取当前页面 URL"""
        ...

    @abstractmethod
    async def wait_for_selector(self, selector: str, timeout: float = 10.0) -> bool:
        """等待元素出现"""
        ...

    @abstractmethod
    async def wait_for_time(self, seconds: float) -> None:
        """等待指定时间"""
        ...

    @abstractmethod
    async def screenshot(self, path: str = "") -> str:
        """截图，返回路径"""
        ...

    @abstractmethod
    async def evaluate(self, expression: str) -> str:
        """在浏览器中执行 JS 表达式，返回序列化结果"""
        ...

    @abstractmethod
    async def press(self, selector: str, key: str) -> PageActionResult:
        """对元素按下键盘按键（如 Enter、Tab、Control+A）"""
        ...


# ============================================================
# Playwright 驱动实现
# ============================================================

class PlaywrightDriver(BrowserDriver):
    """使用 Playwright 控制 Chromium 浏览器"""

    def __init__(self, debug_dir: str | None = None, storage_state: str | None = None):
        self._debug_dir = debug_dir
        self._storage_state = storage_state
        self._browser = None
        self._context = None
        self._page = None
        self._headless = True
        self._timeout = 8000  # 8秒超时，避免长时间卡死

    async def launch(self, headless: bool = True) -> None:
        """启动 Chromium 浏览器"""
        from playwright.async_api import async_playwright

        self._headless = headless
        p = await async_playwright().start()
        self._browser = await p.chromium.launch(
            headless=headless,
            args=[
                "--disable-blink-features=AutomationControlled",
                "--no-sandbox",
            ],
        )
        ctx_options = {
            "viewport": {"width": 1280, "height": 800},
            "locale": "zh-CN",
            "timezone_id": "Asia/Shanghai",
        }
        if self._storage_state and Path(self._storage_state).exists():
            ctx_options["storage_state"] = self._storage_state
            _log.info("Using storage state: %s", self._storage_state)
        self._context = await self._browser.new_context(**ctx_options)
        self._page = await self._context.new_page()
        self._page.set_default_timeout(self._timeout)
        _log.info("Playwright browser launched (headless=%s, timeout=%dms)", headless, self._timeout)

    async def close(self) -> None:
        if self._browser:
            # 保存 storage state（持久化 Cookie 和 localStorage）
            if self._storage_state and self._context:
                try:
                    state = await self._context.storage_state()
                    with open(self._storage_state, "w") as f:
                        f.write(json.dumps(state))
                    _log.info("Storage state saved to %s", self._storage_state)
                except Exception as e:
                    _log.warning("Failed to save storage state: %s", e)
            await self._browser.close()
            self._browser = None
            self._context = None
            self._page = None
            _log.info("Playwright browser closed")

    async def navigate(self, url: str) -> PageActionResult:
        try:
            await self._page.goto(url, wait_until="domcontentloaded", timeout=30000)
            return PageActionResult.ok(url=url)
        except Exception as e:
            return PageActionResult.fail(str(e))

    async def set_cookies(self, cookies: list[dict]) -> bool:
        try:
            await self._context.add_cookies(cookies)
            return True
        except Exception as e:
            _log.warning("Failed to set cookies: %s", e)
            return False

    async def get_cookies(self) -> list[dict]:
        return await self._context.cookies()

    async def click(self, selector: str) -> PageActionResult:
        try:
            await self._page.click(selector, timeout=3000)
            return PageActionResult.ok(selector=selector)
        except Exception as e:
            return PageActionResult.fail(str(e))

    async def fill(self, selector: str, value: str) -> PageActionResult:
        try:
            await self._page.fill(selector, value, timeout=3000)
            return PageActionResult.ok(selector=selector)
        except Exception as e:
            return PageActionResult.fail(str(e))

    async def select(self, selector: str, value: str) -> PageActionResult:
        try:
            await self._page.select_option(selector, value)
            return PageActionResult.ok(selector=selector, value=value)
        except Exception as e:
            return PageActionResult.fail(str(e))

    async def hover(self, selector: str) -> PageActionResult:
        try:
            await self._page.hover(selector, timeout=3000)
            return PageActionResult.ok(selector=selector)
        except Exception as e:
            return PageActionResult.fail(str(e))

    async def get_text(self, selector: str) -> str:
        try:
            el = await self._page.query_selector(selector)
            if el:
                return await el.inner_text()
            return ""
        except Exception:
            return ""

    async def wait_for_selector(self, selector: str, timeout: float = 10.0) -> bool:
        try:
            await self._page.wait_for_selector(selector, timeout=timeout * 1000)
            return True
        except Exception:
            return False

    async def wait_for_time(self, seconds: float) -> None:
        await self._page.wait_for_timeout(seconds * 1000)

    async def screenshot(self, path: str = "") -> str:
        if not path and self._debug_dir:
            path = os.path.join(self._debug_dir, f"screenshot_{int(time.time())}.png")
        if path:
            await self._page.screenshot(path=path)
            return path
        return ""

    async def get_current_url(self) -> str:
        try:
            return self._page.url
        except Exception:
            return ""

    async def evaluate(self, expression: str) -> str:
        """在浏览器中执行 JS 表达式并返回结果"""
        try:
            result = await self._page.evaluate(expression)
            return str(result) if result is not None else ""
        except Exception as e:
            _log.warning("evaluate failed: %s", e)
            return ""

    async def press(self, selector: str, key: str) -> PageActionResult:
        """对元素按下键盘按键"""
        try:
            await self._page.press(selector, key, timeout=3000)
            return PageActionResult.ok(selector=selector, key=key)
        except Exception as e:
            return PageActionResult.fail(str(e))


# ============================================================
# 模拟浏览器驱动（测试用）
# ============================================================

class SimulatedBrowser(BrowserDriver):
    """模拟浏览器，不依赖 Playwright，用于测试"""

    def __init__(self):
        self._pages: dict[str, str] = {}  # url -> content
        self._current_url = ""
        self._cookies: list[dict] = []
        self._headless = True
        self._is_launched = False

    async def launch(self, headless: bool = True) -> None:
        self._headless = headless
        self._is_launched = True
        _log.info("Simulated browser launched")

    async def close(self) -> None:
        self._is_launched = False
        _log.info("Simulated browser closed")

    async def navigate(self, url: str) -> PageActionResult:
        self._current_url = url
        return PageActionResult.ok(url=url)

    async def set_cookies(self, cookies: list[dict]) -> bool:
        self._cookies = cookies
        return True

    async def get_cookies(self) -> list[dict]:
        return self._cookies

    async def click(self, selector: str) -> PageActionResult:
        return PageActionResult.ok(selector=selector, simulated=True)

    async def fill(self, selector: str, value: str) -> PageActionResult:
        return PageActionResult.ok(selector=selector, value=value[:50], simulated=True)

    async def select(self, selector: str, value: str) -> PageActionResult:
        return PageActionResult.ok(selector=selector, value=value, simulated=True)

    async def get_text(self, selector: str) -> str:
        return "[simulated text]"

    async def hover(self, selector: str) -> PageActionResult:
        return PageActionResult.ok(selector=selector, simulated=True)

    async def wait_for_selector(self, selector: str, timeout: float = 10.0) -> bool:
        return True

    async def wait_for_time(self, seconds: float) -> None:
        _log.debug("Simulated wait for %.1fs", seconds)

    async def screenshot(self, path: str = "") -> str:
        return path or "/tmp/simulated_screenshot.png"
    async def get_current_url(self) -> str:
        return self._current_url

    async def evaluate(self, expression: str) -> str:
        _log.debug("Simulated evaluate: %s", expression[:60])
        return "simulated"

    async def press(self, selector: str, key: str) -> PageActionResult:
        return PageActionResult.ok(selector=selector, key=key, simulated=True)


def create_browser(
    use_simulation: bool = False,
    debug_dir: str | None = None,
    storage_state: str | None = None,
) -> BrowserDriver:
    """创建浏览器驱动实例"""
    if use_simulation:
        return SimulatedBrowser()
    if playwright_available():
        return PlaywrightDriver(debug_dir=debug_dir, storage_state=storage_state)
    _log.warning("Playwright not installed, falling back to simulated browser")
    _log.warning("Install with: pip install playwright && playwright install chromium")
  