"""
tests/test_browser.py — 浏览器驱动测试
"""
import pytest

from publish.browser import (
    SimulatedBrowser, create_browser, playwright_available,
)


class TestSimulatedBrowser:
    @pytest.mark.asyncio
    async def test_launch_and_close(self):
        b = SimulatedBrowser()
        await b.launch()
        await b.close()

    @pytest.mark.asyncio
    async def test_navigate(self):
        b = SimulatedBrowser()
        await b.launch()

        result = await b.navigate("https://writer.zhangyue.com/")
        assert result.success is True
        assert result.data["url"] == "https://writer.zhangyue.com/"

        await b.close()

    @pytest.mark.asyncio
    async def test_cookies(self):
        b = SimulatedBrowser()
        await b.launch()

        cookies = [{"name": "session", "value": "abc123"}]
        ok = await b.set_cookies(cookies)
        assert ok is True

        loaded = await b.get_cookies()
        assert loaded == cookies

        await b.close()

    @pytest.mark.asyncio
    async def test_click_and_fill(self):
        b = SimulatedBrowser()
        await b.launch()

        click_result = await b.click("button.submit")
        assert click_result.success is True
        assert click_result.data.get("simulated") is True

        fill_result = await b.fill("input.title", "第一章")
        assert fill_result.success is True
        assert fill_result.data["value"] == "第一章"

        await b.close()

    @pytest.mark.asyncio
    async def test_wait_for_selector(self):
        b = SimulatedBrowser()
        await b.launch()

        found = await b.wait_for_selector(".any-selector", timeout=0.5)
        assert found is True  # 模拟模式总是返回 True

        await b.close()


class TestCreateBrowser:
    def test_simulated_mode(self):
        b = create_browser(use_simulation=True)
        assert isinstance(b, SimulatedBrowser)

    def test_auto_detect(self):
        # Playwright 不可用时自动降级到模拟
        b = create_browser(use_simulation=False)
        if not playwright_available():
            assert isinstance(b, SimulatedBrowser)
        # 如果 Playwright 已安装，则不会返回 SimulatedBrowser
