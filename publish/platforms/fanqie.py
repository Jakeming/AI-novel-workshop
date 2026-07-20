"""Fanqie novel platform adapter."""
from __future__ import annotations
import logging, re
from datetime import datetime, timezone, timedelta
from typing import Optional

from ..browser import BrowserDriver, PageActionResult
from ..models import (
    AuthorNote, Chapter, CookieJar, NovelInfo, Platform,
    PublishResult, TaskStatus,
)
from . import PlatformAdapter

_log = logging.getLogger(__name__)


class FanqieAdapter(PlatformAdapter):
    """番茄小说平台适配器"""

    def __init__(self, browser: BrowserDriver):
        super().__init__(browser, Platform.FANQIE)
        self._base_url = "https://fanqienovel.com/main/writer/"

    def set_base_url(self, url: str):
        """设置基础地址，自动规范化"""
        m = re.match(r'(https?://[^/]+/main/writer/)', url)
        if m:
            self._base_url = m.group(1)
        else:
            self._base_url = url.rstrip("/") + "/"
        _log.info("Fanqie: base URL set to %s", self._base_url)

    # ============================================================
    # 登录
    # ============================================================

    async def login(self, cookie_jar: CookieJar) -> tuple[bool, list[dict]]:
        """登录番茄作家后台

        Returns:
            (是否登录成功, 当前浏览器中的cookies)
        """
        _log.info("Fanqie: logging in...")

        # 确保每个 cookie 都有 path
        for c in cookie_jar.cookies:
            if "path" not in c:
                c["path"] = "/"

        await self.browser.set_cookies(cookie_jar.cookies)
        result = await self.browser.navigate(self._base_url)
        if not result.success:
            return False, []

        await self.browser.wait_for_time(3)
        ok = await self._check_login_status()

        if ok:
            # Cookie 有效，直接登录成功
            cookies = await self.browser.get_cookies()
            _log.info("Fanqie: logged in with cookies (%d cookies)", len(cookies))
            return True, cookies

        # Cookie 无效，检查是否跳转到登录页
        current_url = await self.browser.get_current_url()
        _log.info("Fanqie: current URL: %s", current_url)

        if "login" in current_url or "passport" in current_url:
            _log.info("=" * 50)
            _log.info("Fanqie: 请在打开的浏览器中手动登录（最长等待60秒）")
            _log.info("Fanqie: 登录完成后系统会自动继续")
            _log.info("=" * 50)

            # 等待用户手动登录（最多60秒）
            for i in range(60):
                await self.browser.wait_for_time(1)
                ok = await self._check_login_status()
                if ok:
                    _log.info("Fanqie: 手动登录成功（%ds）", i + 1)
                    cookies = await self.browser.get_cookies()
                    return True, cookies
                # 每5秒检查一次URL是否变化
                if i % 5 == 0 and i > 0:
                    cur = await self.browser.get_current_url()
                    if "login" not in cur and "passport" not in cur:
                        _log.info("Fanqie: URL changed to %s, assuming logged in", cur)
                        cookies = await self.browser.get_cookies()
                        return True, cookies

            _log.warning("Fanqie: 手动登录超时（60s）")
            return False, []

        # 既未登录也未跳转到登录页 - 尝试直接发布
        _log.warning("Fanqie: 未知页面状态（%s），尝试继续", current_url)
        return True, await self.browser.get_cookies()

    async def _check_login_status(self) -> bool:
        for sel in [".slogin-user-avatar", ".muye-header-user"]:
            if await self.browser.wait_for_selector(sel, timeout=5.0):
                return True
        name = await self.browser.get_text(".slogin-user-avatar__info__name")
        if name and name.strip():
            return True
        zone = await self.browser.get_text(".muye-header-logo-content")
        return "作家专区" in zone

    # ============================================================
    # 发布章节（核心流程）
    # ============================================================

    async def publish_chapter(self, novel: NovelInfo, chapter: Chapter) -> PublishResult:
        """完整流程: 导航→填章节号→填标题→填正文→作者有话说→下一步→错别字弹窗→全面检测→弹窗→AI→定时→确认"""
        _log.info("Fanqie: publishing '%s' (title length: %d)", chapter.title, len(chapter.title))
        start = datetime.now()

        try:
            # 1. 导航到创建章节页
            url = f"{self._base_url}{novel.platform_novel_id or '7616264783909620798'}/publish/"
            r = await self.browser.navigate(url)
            if not r.success:
                return PublishResult("", self.platform, chapter.title, TaskStatus.FAILED, error_message=f"导航失败: {r.error}")
            await self.browser.wait_for_time(4)

            # 2. 填章节号
            _log.info("Fanqie: Extracting chapter number from title: '%s'", chapter.title)
            ch_num = re.search(r'\d+', chapter.title)
            if ch_num:
                _log.info("Fanqie: Found chapter number: '%s'", ch_num.group())
                success = await self._fill_field(ch_num.group(), ['input.serial-input.byte-input'])
                if success:
                    _log.info("Fanqie: chapter number filled: %s", ch_num.group())
                    # 验证是否填写成功
                    await self.browser.wait_for_time(0.5)
                    filled_value = await self.browser.evaluate(
                        "document.querySelector('input.serial-input.byte-input')?.value || ''"
                    )
                    _log.info("Fanqie: Input field value after fill: '%s'", filled_value)
                    if filled_value != ch_num.group():
                        _log.warning(
                            "Fanqie: chapter number mismatch! Expected '%s', got '%s'. Retrying...",
                            ch_num.group(), filled_value
                        )
                        # 重试一次
                        await self._fill_field(ch_num.group(), ['input.serial-input.byte-input'])
                else:
                    _log.error("Fanqie: failed to fill chapter number")
            else:
                _log.error("Fanqie: NO chapter number found in title '%s' - THIS IS THE BUG!", chapter.title)
            await self.browser.wait_for_time(1)

            # 3. 填标题(去章号)
            title_clean = re.sub(r'^第\s*\d+\s*章[\s　]*', '', chapter.title).strip() or chapter.title
            await self._fill_title(title_clean)
            await self.browser.wait_for_time(1)

            # 4. 填正文
            if not await self._fill_content(chapter.content):
                await self.browser.screenshot()
                return PublishResult("", self.platform, chapter.title, TaskStatus.FAILED,
                                     error_message="找不到正文编辑器（截图已保存）")

            # 5. 作者有话说
            # 作者有话说（容错）
            if chapter.author_note and not chapter.author_note.is_empty():
                try:
                    await self._fill_author_note_modal(chapter.author_note)
                except Exception as e:
                    _log.warning("Fanqie: author note failed: %s", e)

            # 6. 点击下一步
            await self._click_next()
            await self.browser.wait_for_time(2)

            # 7. 错别字弹窗处理
            text = await self.browser.get_text("div.arco-modal-content")
            if "错别字" in text or "确定提交" in text:
                await self._click_text("提交")
                await self.browser.wait_for_time(2)

            # 8. 处理"请选择内容检测方式"弹窗 → 点"全面检测"
            modal_title = await self.browser.get_text("div.arco-modal-title")
            if "选择内容检测" in modal_title or "全面检测" in modal_title:
                # 弹窗中有"仅基础检测"和"全面检测"两个按钮
                for sel2 in [
                    "button:has-text('全面检测')",
                    "div.check-modal-confirm-btns button.arco-btn-primary",
                    "text=全面检测",
                ]:
                    if (await self.browser.click(sel2)).success:
                        break
                _log.info("Fanqie: content check modal handled")
                await self.browser.wait_for_time(3)

            # 9. AI选项
            await self._set_ai_yes()

            # 10. 定时发布
            if chapter.scheduled_time:
                await self._enable_timed_publish(chapter.scheduled_time.isoformat())
            else:
                await self._disable_timed_publish()

            # 11. 确认发布
            if not await self._click_confirm():
                return PublishResult("", self.platform, chapter.title, TaskStatus.FAILED, error_message="找不到确认发布按钮")
            await self.browser.wait_for_time(3)

            elapsed = (datetime.now() - start).total_seconds()
            return PublishResult("", self.platform, chapter.title, TaskStatus.SUCCESS,
                                 published_at=datetime.now().isoformat(), elapsed_seconds=elapsed)
        except Exception as e:
            _log.exception("Publish failed")
            return PublishResult("", self.platform, chapter.title, TaskStatus.FAILED, error_message=str(e))

    # ============================================================
    # 内部方法
    # ============================================================

    async def _fill_title(self, title: str) -> bool:
        for sel in ['div.serial-editor-input-hint input.serial-input']:
            if (await self.browser.fill(sel, title)).success:
                _log.info("Fanqie: title filled using selector: %s", sel)
                return True

        # 备用策略：使用更精确的选择器，避开章节号输入框
        for sel in ['input.serial-input:not(.byte-input)', 'input[placeholder*="标题"]']:
            if (await self.browser.fill(sel, title)).success:
                _log.info("Fanqie: title filled using fallback selector: %s", sel)
                return True

        _log.warning("Fanqie: failed to fill title")
        return False

    async def _fill_content(self, content: str) -> bool:
        """填写正文 - 尝试多种选择器"""
        # 策略1: 点击syl-editor容器再填充
        for click_sel in ["div.syl-editor", "div.syl-editor-container",
                          ".syl-editor", ".serial-editor-content",
                          ".editor div[contenteditable]"]:
            r = await self.browser.click(click_sel)
            if r.success:
                await self.browser.wait_for_time(1)
                break

        # 策略2: 尝试填充各种可能的编辑器元素
        for fill_sel in ["div.syl-editor div[contenteditable='true']",
                         "div.ProseMirror",
                         ".syl-editor div[contenteditable]",
                         ".serial-editor-content div[contenteditable]",
                         "div[contenteditable='true']"]:
            r = await self.browser.fill(fill_sel, content)
            if r.success:
                return True

        # 策略3: 尝试用textarea（某些页面模式）
        for ta_sel in ["textarea", ".serial-editor-content textarea"]:
            r = await self.browser.fill(ta_sel, content)
            if r.success:
                return True

        return False

    async def _fill_author_note_modal(self, note: AuthorNote) -> None:
        """填写作者有话说"""
        _log.info("Fanqie: filling author note...")
        note_text = note.after_content or note.before_content or ""
        if not note_text:
            return

        # 步骤1: hover触发tooltip → 点击"添加图文"→ 填写 → 保存
        # 先检查是否已展开
        if await self.browser.wait_for_selector(
            "div.author-speak-input div[contenteditable]", timeout=1.0
        ):
            _log.info("Fanqie: panel already open")
        else:
            # hover触发tooltip
            for sel in ["div.author-speak-empty-btn", "div.author-speak"]:
                r = await self.browser.hover(sel)
                if r.success:
                    _log.info("Fanqie: hovered on add btn")
                    await self.browser.wait_for_time(1)
                    break
            # 点击"添加图文"
            for sel in ["text=添加图文", "div.author-speak-input"]:
                r = await self.browser.click(sel)
                if r.success:
                    _log.info("Fanqie: image-text mode activated")
                    await self.browser.wait_for_time(1)
                    break
            await self.browser.wait_for_time(1)

        # 填写（限定在author-speak-input内）
        for sel in [
            "div.author-speak-input div.syl-editor div[contenteditable='true']",
            "div.author-speak-input div[contenteditable]",
            "textarea",
        ]:
            r = await self.browser.fill(sel, note_text)
            if r.success:
                _log.info("Fanqie: author note text entered")
                await self.browser.wait_for_time(1)
                break

        # 保存（轮询）
        _log.info("Fanqie: waiting for save button...")
        for attempt in range(5):
            await self.browser.wait_for_time(1)
            for sel in [
                "button:has-text('保存')",
                "text=保存",
                "div.author-speak-title-btn button:last-child",
            ]:
                r = await self.browser.click(sel)
                if r.success:
                    _log.info("Fanqie: author note saved (attempt %d)", attempt + 1)
                    await self.browser.wait_for_time(1)
                    return
        _log.warning("Fanqie: save button not found")

    
    async def _click_next(self) -> bool:
        for sel in ['button.publish-button', 'button.auto-editor-next']:
            if (await self.browser.click(sel)).success:
                return True
        return await self._click_text("下一步")

    async def _click_text(self, text: str) -> bool:
        for sel in [f"text={text}", f"//*[text()='{text}']"]:
            if (await self.browser.click(sel)).success:
                return True
        return False

    async def _set_ai_yes(self) -> None:
        for sel in [
            "div.publish-confirm-card label.arco-radio:first-child",
            "label.arco-radio:first-child",
            "text=是",
        ]:
            r = await self.browser.click(sel)
            if r.success:
                _log.info("Fanqie: AI set to 是")
                await self.browser.wait_for_time(1)
                return
        _log.warning("Fanqie: could not set AI option")

    
    async def _enable_timed_publish(self, scheduled_at: str) -> None:
        """开启定时发布并设置日期和时间"""
        # 第1步：点击开关打开定时发布（恢复原始逻辑：直接 click）
        for sel in ["button[role='switch']:not(.arco-switch-checked)", "button[role='switch']"]:
            r = await self.browser.click(sel)
            if r.success:
                _log.info("Fanqie: timed switch toggled ON")
                await self.browser.wait_for_time(2)
                break

        try:
            CST = timezone(timedelta(hours=8))
            # 先按 UTC 解析，再转到北京时间
            dt_utc = datetime.fromisoformat(scheduled_at.replace('Z', '+00:00'))
            if dt_utc.tzinfo is not None:
                dt = dt_utc.astimezone(CST)
            else:
                # 缺时区时假定已是北京时间
                dt = dt_utc
            date_str = dt.strftime("%Y-%m-%d")
            time_str = dt.strftime("%H:%M")

            # 第2步：设置日期
            date_sel = "input[placeholder='请选择日期']"
            r = await self.browser.fill(date_sel, date_str)
            if r.success:
                await self.browser.wait_for_time(0.5)
                await self.browser.press(date_sel, "Enter")
                _log.info("Fanqie: date set to %s", date_str)
            else:
                _log.warning("Fanqie: date fill failed: %s", r.error)

            # 第3步：设置时间
            time_sel = "input[placeholder='请选择时间']"
            r = await self.browser.fill(time_sel, time_str)
            if r.success:
                await self.browser.wait_for_time(0.5)
                await self.browser.press(time_sel, "Enter")
                _log.info("Fanqie: time set to %s", time_str)
            else:
                _log.warning("Fanqie: time fill failed: %s", r.error)

            _log.info("Fanqie: timed publish configured %s %s CST", date_str, time_str)
        except Exception as e:
            _log.warning("Fanqie: timed publish config error: %s", e)

    async def _disable_timed_publish(self) -> None:
        """关闭定时发布"""
        for sel in ["button[role='switch'].arco-switch-checked", "button[role='switch']"]:
            if (await self.browser.click(sel)).success:
                await self.browser.wait_for_time(1)
                _log.info("Fanqie: timed switch toggled OFF")
                return

    async def _click_confirm(self) -> bool:
        for sel in ["text=确认发布", "div.arco-modal-footer button.arco-btn-primary"]:
            if (await self.browser.click(sel)).success:
                return True
        return False

    async def _fill_field(self, value: str, selectors: list[str]) -> bool:
        for sel in selectors:
            if (await self.browser.fill(sel, value)).success:
                return True
        return False

    async def create_novel(self, novel: NovelInfo) -> dict:
        return {"platform": "fanqie", "status": "not_implemented"}

    async def create_volume(self, novel: NovelInfo, volume_name: str) -> dict:
        return {"platform": "fanqie", "status": "not_implemented"}

    async def add_author_note(self, novel: NovelInfo, chapter_title: str, note: AuthorNote) -> bool:
        return False
