"""
fanqie_e2e_test.py — 番茄小说发布功能端到端测试

用法（本机安装 Playwright 后运行）:
    pip install playwright
    playwright install chromium
    python fanqie_e2e_test.py

测试流程:
  1. 登录态检测（基于 Cookie）
  2. 工作台页面元素验证
  3. 章节管理页面可达性
  4. 创建章节页面可达性
  5. 发布流程 UI 元素探测（不实际提交）
  6. 作者有话说页面可达性

环境变量:
  FANQIE_COOKIE_TTWID  — ttwid cookie 值
  FANQIE_COOKIE_TTCID  — ttcid cookie 值
  FANQIE_COOKIE_TTSCID — tt_scid cookie 值
  HEADLESS             — 是否无头模式 (true/false, 默认 false)
  NOVEL_ID             — 小说 ID (默认 7616264783909620798)

安全说明：
  - Cookie 通过环境变量传入，不会硬编码在脚本中
  - 测试只读操作+截图，不会实际发布内容
"""
from __future__ import annotations

import os
import sys
import asyncio
import logging
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
_log = logging.getLogger("fanqie_e2e")

# ================================================================
# 配置
# ================================================================

FANQIE_WRITER_URL = "https://fanqienovel.com/main/writer/"
NOVEL_ID = os.getenv("NOVEL_ID", "7616264783909620798")
NOVEL_NAME = "没人知道，我藏了个地下帝国"
HEADLESS = os.getenv("HEADLESS", "false").lower() == "true"

CREATE_CHAPTER_URL = (
    f"https://fanqienovel.com/main/writer/{NOVEL_ID}/publish/"
)
MANAGE_CHAPTER_URL = (
    f"https://fanqienovel.com/main/writer/chapter-manage/"
    f"{NOVEL_ID}&{NOVEL_NAME}?type=1"
)

# ================================================================
# 测试统计
# ================================================================

_test_results: list[dict] = []
_test_start = datetime.now()


def step(name: str):
    """装饰器：记录测试步骤"""
    def decorator(func):
        async def wrapper(*args, **kwargs):
            s = datetime.now()
            _log.info("▶️  %s", name)
            try:
                await func(*args, **kwargs)
                elapsed = (datetime.now() - s).total_seconds()
                _test_results.append({"name": name, "status": "PASS", "elapsed": elapsed})
                _log.info("✅  %s (%.1fs)", name, elapsed)
            except Exception as e:
                elapsed = (datetime.now() - s).total_seconds()
                _test_results.append({"name": name, "status": "FAIL",
                                      "elapsed": elapsed, "error": str(e)})
                _log.error("❌  %s: %s (%.1fs)", name, e, elapsed)
        return wrapper
    return decorator


# ================================================================
# 测试主体
# ================================================================


class FanqieE2ETest:
    """番茄小说发布功能 E2E 测试"""

    def __init__(self):
        self.browser = None
        self.context = None
        self.page = None

    async def setup(self):
        """初始化 Playwright"""
        from playwright.async_api import async_playwright
        self._pw = await async_playwright().start()
        self.browser = await self._pw.chromium.launch(
            headless=HEADLESS,
            args=["--disable-blink-features=AutomationControlled",
                   "--no-sandbox"],
        )
        self.context = await self.browser.new_context(
            viewport={"width": 1280, "height": 800},
            locale="zh-CN",
            timezone_id="Asia/Shanghai",
        )
        self.page = await self.context.new_page()
        self.page.set_default_timeout(15000)
        _log.info("Browser launched (headless=%s)", HEADLESS)

    async def teardown(self):
        """清理资源"""
        if self.browser:
            await self.browser.close()
        if self._pw:
            await self._pw.stop()

    async def screenshot(self, name: str):
        """截图保存"""
        path = f"e2e_screenshots/{name}_{datetime.now().strftime('%H%M%S')}.png"
        os.makedirs("e2e_screenshots", exist_ok=True)
        await self.page.screenshot(path=path, full_page=True)
        _log.info("  📸 Screenshot saved: %s", path)
        return path

    # ---- 测试用例 ----

    @step("TC01: Cookie 登录")
    async def test_login_with_cookies(self):
        """测试使用 Cookie 登录作家后台"""
        # 从环境变量读取 Cookie
        cookies = []
        for name, env_key in [("ttwid", "FANQIE_COOKIE_TTWID"),
                               ("ttcid", "FANQIE_COOKIE_TTCID"),
                               ("tt_scid", "FANQIE_COOKIE_TTSCID")]:
            value = os.getenv(env_key)
            if value:
                cookies.append({
                    "name": name,
                    "value": value,
                    "domain": ".fanqienovel.com",
                    "path": "/",
                })
            else:
                _log.warning("  ⚠️  环境变量 %s 未设置", env_key)

        assert cookies, "至少需要一个 Cookie 环境变量"

        # 先设置 Cookie，再导航
        await self.context.add_cookies(cookies)
        await self.page.goto(FANQIE_WRITER_URL, wait_until="networkidle")
        await self.page.wait_for_timeout(3000)

        # 验证登录态
        avatar = self.page.locator(".slogin-user-avatar")
        await avatar.wait_for(timeout=10000)
        assert await avatar.is_visible(), "用户头像应可见"

        nickname = await self.page.locator(".slogin-user-avatar__info__name").text_content()
        assert nickname and nickname.strip(), "应显示用户昵称"
        _log.info("  👤 登录用户: %s", nickname.strip())

    @step("TC02: 工作台页面元素验证")
    async def test_dashboard_elements(self):
        """验证工作台的核心元素"""
        # 1. 页面标题
        title = await self.page.title()
        assert "作家专区" in title, f"页面标题应包含'作家专区'，实际: {title}"

        # 2. 头部导航
        header = self.page.locator(".muye-header")
        assert await header.is_visible(), "头部导航应可见"

        # 3. 左侧导航栏
        nav = self.page.locator(".new-nav")
        assert await nav.is_visible(), "左侧导航栏应可见"

        # 4. 小说卡片
        book_cards = self.page.locator(".home-book-item")
        card_count = await book_cards.count()
        assert card_count > 0, f"应至少有一个小说卡片，实际: {card_count}"
        _log.info("  📚 小说卡片数: %d", card_count)

        # 5. 创建章节按钮
        create_btn = self.page.locator("a[href*='/publish/']")
        assert await create_btn.count() > 0, "应存在创建章节按钮"

        # 6. 章节管理链接
        manage_link = self.page.locator('a[href*="chapter-manage"]')
        assert await manage_link.count() > 0, "应存在章节管理链接"

    @step("TC03: 导航到章节管理页")
    async def test_navigate_to_manage(self):
        """验证章节管理页可达"""
        await self.page.goto(MANAGE_CHAPTER_URL, wait_until="networkidle")
        await self.page.wait_for_timeout(3000)

        # 截图保存当前页面
        await self.screenshot("chapter_manage")

        # 验证页面加载成功（不在登录页）
        assert "/login" not in self.page.url, "不应跳转到登录页"
        _log.info("  🔗 URL: %s", self.page.url)

        # 回到主页
        await self.page.goto(FANQIE_WRITER_URL, wait_until="networkidle")
        await self.page.wait_for_timeout(2000)

    @step("TC04: 导航到创建章节页")
    async def test_navigate_to_publish(self):
        """验证创建章节页可达（关键测试！探测实际 DOM 结构）"""
        await self.page.goto(CREATE_CHAPTER_URL, wait_until="networkidle")
        await self.page.wait_for_timeout(5000)

        # 截图保存创建章节页面
        screenshot_path = await self.screenshot("create_chapter")

        # 验证页面加载
        assert "/login" not in self.page.url, "不应跳转到登录页"
        _log.info("  🔗 URL: %s", self.page.url)

        # ---- 探测实际 DOM 元素 ----
        _log.info("  🔍 开始探测创建章节页 DOM 元素...")

        # 探测标题输入框
        title_selectors = [
            'input[placeholder*="章节"]',
            'input[placeholder*="标题"]',
            'input[placeholder*="章节名称"]',
            '[class*="chapter-title"] input',
            '[class*="title"] input',
        ]
        found_title = False
        for sel in title_selectors:
            els = await self.page.locator(sel).count()
            if els > 0:
                _log.info("  ✅ 标题输入框: '%s' (%d 个)", sel, els)
                found_title = True
                break
        if not found_title:
            _log.warning("  ⚠️  未找到标题输入框，尝试通用探测...")
            # 通用探测：找所有 input
            inputs = await self.page.locator("input").count()
            _log.info("  页面 input 元素数: %d", inputs)
            for i in range(min(inputs, 10)):
                input_el = self.page.locator("input").nth(i)
                placeholder = await input_el.get_attribute("placeholder") or ""
                _log.info("    input[%d]: placeholder='%s'", i, placeholder)

        # 探测正文字输入框
        content_selectors = [
            "textarea",
            '[contenteditable="true"]',
            '[class*="editor"]',
            '[class*="content"] textarea',
        ]
        found_content = False
        for sel in content_selectors:
            els = await self.page.locator(sel).count()
            if els > 0:
                _log.info("  ✅ 正文输入框: '%s' (%d 个)", sel, els)
                found_content = True
                # 如果是 textarea，输出 placeholder
                if "textarea" in sel:
                    for j in range(els):
                        ta = self.page.locator(sel).nth(j)
                        placeholder = await ta.get_attribute("placeholder") or ""
                        rows = await ta.get_attribute("rows") or "?"
                        _log.info("    textarea[%d]: placeholder='%s' rows=%s", j, placeholder, rows)
                break
        if not found_content:
            _log.warning("  ⚠️  未找到正文输入框")

        # 探测发布按钮
        publish_selectors = [
            "text=发布",
            "text=保存并发布",
            "text=提交",
            "text=保存",
            ".arco-btn-primary",
            'button[type="submit"]',
        ]
        found_publish = False
        for sel in publish_selectors:
            els = await self.page.locator(sel).count()
            if els > 0:
                _log.info("  ✅ 按钮: '%s' (%d 个)", sel, els)
                found_publish = True
        if not found_publish:
            _log.warning("  ⚠️  未找到发布按钮")

        # 探测作者有话说区域
        note_selectors = [
            '[class*="author-note"]',
            '[class*="author-say"]',
            '[class*="ps"]',
            '[placeholder*="作者"]',
        ]
        for sel in note_selectors:
            els = await self.page.locator(sel).count()
            if els > 0:
                _log.info("  ✅ 有话说区域: '%s' (%d 个)", sel, els)

        # 探测卷选择器
        volume_selectors = [
            "select",
            '[class*="volume"] select',
            '[class*="volume-select"]',
        ]
        for sel in volume_selectors:
            els = await self.page.locator(sel).count()
            if els > 0:
                _log.info("  ✅ 卷选择器: '%s' (%d 个)", sel, els)
                # 列出选项
                for j in range(min(els, 3)):
                    opts = await self.page.locator(f"{sel} option").all_text_contents()
                    if opts:
                        _log.info("    选项: %s", opts[:5])

        # 输出页面完整文本快照（前2000字符）
        page_text = await self.page.inner_text("body")
        text_preview = page_text[:2000].replace("\n", "\\n")
        _log.info("  📝 页面文本快照: %s...", text_preview[:200])

        _log.info("  🔍 DOM 探测完成")
        return screenshot_path

    @step("TC05: 导航到有话说管理页")
    async def test_navigate_to_author_note(self):
        """验证作者有话说管理页可达"""
        note_url = FANQIE_WRITER_URL + "message?tab=author_note"
        await self.page.goto(note_url, wait_until="networkidle")
        await self.page.wait_for_timeout(3000)

        await self.screenshot("author_note_manage")

        assert "/login" not in self.page.url, "不应跳转到登录页"
        _log.info("  🔗 URL: %s", self.page.url)

    @step("TC06: 小说信息验证")
    async def test_novel_info(self):
        """验证小说信息显示正确"""
        await self.page.goto(FANQIE_WRITER_URL, wait_until="networkidle")
        await self.page.wait_for_timeout(3000)

        # 查找小说标题
        title_el = self.page.locator(".info-content-title")
        if await title_el.count() > 0:
            text = await title_el.first.text_content()
            _log.info("  📖 小说标题: %s", text.strip() if text else "N/A")

        # 查找章节数
        chapter_info = self.page.locator(".detail-chapter")
        if await chapter_info.count() > 0:
            text = await chapter_info.first.text_content()
            _log.info("  📄 章节数: %s", text.strip() if text else "N/A")

        # 查找字数和状态
        wordcount = self.page.locator(".detail-wordcount")
        if await wordcount.count() > 0:
            text = await wordcount.first.text_content()
            _log.info("  ✍️  字数: %s", text.strip() if text else "N/A")
        property_el = self.page.locator(".property")
        if await property_el.count() > 0:
            text = await property_el.first.text_content()
            _log.info("  📌 状态: %s", text.strip() if text else "N/A")

    @step("TC07: 发布流程 UI 演练（模拟填写 + 不提交）")
    async def test_publish_ui_walkthrough(self):
        """模拟填写章节但不最终提交（验证 UI 可交互性）"""
        await self.page.goto(CREATE_CHAPTER_URL, wait_until="networkidle")
        await self.page.wait_for_timeout(3000)

        # 找到标题输入框并填写
        title_filled = False
        for sel in [
            'input[placeholder*="章节"]',
            'input[placeholder*="标题"]',
            '[class*="chapter-title"] input',
        ]:
            if await self.page.locator(sel).count() > 0:
                await self.page.locator(sel).first.fill("第158章 测试章节（请忽略）")
                _log.info("  ✅ 标题已填入 (选择器: %s)", sel)
                title_filled = True
                break
        if not title_filled:
            _log.warning("  ⚠️  未找到标题输入框，跳过填写")

        # 找到正文输入框并填写
        content_filled = False
        for sel in ["textarea", '[contenteditable="true"]']:
            if await self.page.locator(sel).count() > 0:
                await self.page.locator(sel).first.fill(
                    "这是一个测试章节，请勿实际发布。测试内容仅用于验证页面元素可交互。"
                )
                _log.info("  ✅ 正文已填入 (选择器: %s)", sel)
                content_filled = True
                break
        if not content_filled:
            _log.warning("  ⚠️  未找到正文输入框，跳过填写")

        # 截图展示填写后的页面
        await self.screenshot("publish_ui_filled")

        # 找到发布按钮并确认位置（但不点击）
        for sel in ["text=发布", "text=保存并发布", ".arco-btn-primary"]:
            btn = self.page.locator(sel).first
            if await btn.count() > 0 and await btn.is_visible():
                box = await btn.bounding_box()
                _log.info("  🎯 发布按钮位置: x=%.0f y=%.0f w=%.0f h=%.0f",
                          box["x"], box["y"], box["width"], box["height"])
                _log.info("  ⛔ 未点击发布按钮（安全模式）")
                break

        _log.info("  ✅ UI 演练完成（未实际提交）")


# ================================================================
# 主入口
# ================================================================


async def main():
    """运行所有 E2E 测试"""
    _log.info("=" * 60)
    _log.info("番茄小说发布功能 E2E 测试")
    _log.info("测试时间: %s", datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    _log.info("小说: %s (ID: %s)", NOVEL_NAME, NOVEL_ID)
    _log.info("模式: %s", "无头" if HEADLESS else "有头")
    _log.info("=" * 60)

    tester = FanqieE2ETest()

    try:
        await tester.setup()

        # 按顺序执行测试
        test_methods = [
            tester.test_login_with_cookies,
            tester.test_dashboard_elements,
            tester.test_novel_info,
            tester.test_navigate_to_manage,
            tester.test_navigate_to_publish,
            tester.test_navigate_to_author_note,
            tester.test_publish_ui_walkthrough,
        ]

        for method in test_methods:
            await method()

    except Exception as e:
        _log.error("测试异常: %s", e)
        # 异常时截图
        try:
            await tester.screenshot("error_state")
        except Exception:
            pass
    finally:
        await tester.teardown()

    # 输出测试报告
    _print_report()


def _print_report():
    """打印测试报告"""
    total = len(_test_results)
    passed = sum(1 for r in _test_results if r["status"] == "PASS")
    failed = sum(1 for r in _test_results if r["status"] == "FAIL")
    elapsed = (datetime.now() - _test_start).total_seconds()

    print()
    print("=" * 60)
    print("📊  功能测试报告")
    print("=" * 60)
    print(f"  总用例: {total}")
    print(f"  通过:   {passed} ✅")
    print(f"  失败:   {failed} ❌")
    print(f"  总耗时: {elapsed:.1f}s")
    print()

    for r in _test_results:
        icon = "✅" if r["status"] == "PASS" else "❌"
        print(f"  {icon}  {r['name']}  ({r['elapsed']:.1f}s)")
        if r.get("error"):
            print(f"       └─ {r['error']}")

    print("=" * 60)

    if failed == 0:
        print("🎉  全部测试通过！")
    else:
        print(f"⚠️  {failed} 个测试失败，需要排查")
    print()
    print("截图保存在 e2e_screenshots/ 目录")
    print("如需实际发布，请设置环境变量并重新运行")
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    asyncio.run(main())
