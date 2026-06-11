"""
platforms/__init__.py — 平台适配器基类

所有平台适配器实现统一的接口，便于扩展新平台。
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Optional

from ..browser import BrowserDriver, PageActionResult
from ..models import (
    AuthorNote, Chapter, CookieJar, NovelInfo, Platform,
    PublishResult, TaskStatus,
)


class PlatformAdapter(ABC):
    """平台适配器抽象基类

    子类需要实现：
      - login()     — 使用 Cookie 登录
      - create_novel()  — 创建新小说
      - create_volume() — 创建卷
      - publish_chapter() — 发布章节
      - add_author_note() — 添加作者有话说
    """

    def __init__(self, browser: BrowserDriver, platform: Platform):
        self.browser = browser
        self.platform = platform

    @abstractmethod
    async def login(self, cookie_jar: CookieJar) -> bool:
        """使用 Cookie 登录平台"""
        ...

    @abstractmethod
    async def create_novel(self, novel: NovelInfo) -> dict:
        """在平台上创建新小说，返回平台侧信息"""
        ...

    @abstractmethod
    async def create_volume(self, novel: NovelInfo, volume_name: str) -> dict:
        """创建新卷"""
        ...

    @abstractmethod
    async def publish_chapter(self, novel: NovelInfo, chapter: Chapter) -> PublishResult:
        """发布单个章节"""
        ...

    @abstractmethod
    async def add_author_note(
        self, novel: NovelInfo, chapter_title: str, note: AuthorNote
    ) -> bool:
        """为已发布章节添加作者有话说"""
        ...

    async def batch_publish(
        self, novel: NovelInfo, chapters: list[Chapter]
    ) -> list[PublishResult]:
        """批量发布章节"""
        results = []
        for ch in chapters:
            result = await self.publish_chapter(novel, ch)
            results.append(result)
        return results
