"""
tests/test_models.py — 数据模型单元测试
"""
import json
import pytest
from datetime import datetime, timedelta

from publish.models import (
    AuthorNote, Chapter, CookieJar, NovelInfo,
    Platform, PublishQueueStats, PublishResult,
    PublishTask, TaskStatus,
)


class TestPlatform:
    def test_display_name(self):
        assert Platform.FANQIE.display_name == "番茄小说"
        assert Platform.QIDIAN.display_name == "起点中文网"
        assert Platform.QQ_READING.display_name == "QQ阅读"
        assert Platform.JINJIANG.display_name == "晋江文学城"

    def test_publish_type(self):
        assert Platform.FANQIE.publish_type == "web"
        assert Platform.QIDIAN.publish_type == "software"


class TestAuthorNote:
    def test_default_empty(self):
        note = AuthorNote()
        assert note.is_empty() is True

    def test_with_content(self):
        note = AuthorNote(before_content="PS: 求推荐票")
        assert note.is_empty() is False

    def test_to_dict(self):
        note = AuthorNote(before_content="PS", after_content="作者说两句", tags=["求票"])
        d = note.to_dict()
        assert d["before_content"] == "PS"
        assert d["after_content"] == "作者说两句"
        assert d["tags"] == ["求票"]


class TestChapter:
    def test_basic(self):
        ch = Chapter(title="第一章 穿越", content="天地玄黄...")
        assert ch.title == "第一章 穿越"
        assert ch.content == "天地玄黄..."
        assert ch.volume_name == ""
        assert ch.author_note.is_empty()

    def test_with_author_note(self):
        note = AuthorNote(before_content="PS: 求票")
        ch = Chapter(title="第二章", content="...", author_note=note)
        assert ch.author_note.before_content == "PS: 求票"

    def test_to_dict(self):
        ch = Chapter(
            title="第1章",
            content="正文",
            volume_name="第一卷",
            order=1,
            scheduled_at=datetime(2026, 6, 1, 10, 0),
        )
        d = ch.to_dict()
        assert d["title"] == "第1章"
        assert "scheduled_time" in d


class TestCookieJar:
    def test_not_expired_when_no_expiry(self):
        jar = CookieJar(platform=Platform.FANQIE)
        assert jar.is_expired() is False

    def test_expired(self):
        jar = CookieJar(
            platform=Platform.FANQIE,
            expires_at=(datetime.now() - timedelta(days=1)).isoformat(),
        )
        assert jar.is_expired() is True

    def test_not_expired(self):
        jar = CookieJar(
            platform=Platform.FANQIE,
            expires_at=(datetime.now() + timedelta(days=30)).isoformat(),
        )
        assert jar.is_expired() is False

    def test_round_trip(self):
        jar = CookieJar(
            platform=Platform.FANQIE,
            cookies=[{"name": "session", "value": "abc"}],
            user_agent="Mozilla/5.0",
        )
        d = jar.to_dict()
        jar2 = CookieJar.from_dict(d)
        assert jar2.platform == Platform.FANQIE
        assert jar2.cookies[0]["value"] == "abc"


class TestPublishTask:
    def test_defaults(self):
        task = PublishTask(
            id="test-1",
            platform=Platform.FANQIE,
            novel=NovelInfo(title="测试小说"),
            chapter=Chapter(title="第1章", content="正文"),
        )
        assert task.status == TaskStatus.PENDING
        assert task.retry_count == 0
        assert task.can_retry() is True

    def test_cannot_retry(self):
        task = PublishTask(
            id="test-2",
            platform=Platform.FANQIE,
            novel=NovelInfo(title="测试"),
            chapter=Chapter(title="第1章", content="正文"),
            max_retries=3,
            retry_count=3,
        )
        assert task.can_retry() is False


class TestPublishResult:
    def test_success_result(self):
        result = PublishResult(
            task_id="t1",
            platform=Platform.FANQIE,
            chapter_title="第1章",
            status=TaskStatus.SUCCESS,
            platform_url="https://fanqienovel.com/...",
        )
        assert result.status == TaskStatus.SUCCESS
        assert result.platform_url


class TestPublishQueueStats:
    def test_from_tasks(self):
        tasks = [
            PublishTask(id="1", platform=Platform.FANQIE,
                        novel=NovelInfo(title="T"), chapter=Chapter(title="C1", content=""), status=TaskStatus.SUCCESS),
            PublishTask(id="2", platform=Platform.FANQIE,
                        novel=NovelInfo(title="T"), chapter=Chapter(title="C2", content=""), status=TaskStatus.PENDING),
            PublishTask(id="3", platform=Platform.FANQIE,
                        novel=NovelInfo(title="T"), chapter=Chapter(title="C3", content=""), status=TaskStatus.PENDING,
                        scheduled_at="2026-06-01T10:00:00"),
            PublishTask(id="4", platform=Platform.FANQIE,
                        novel=NovelInfo(title="T"), chapter=Chapter(title="C4", content=""), status=TaskStatus.FAILED),
        ]
        stats = PublishQueueStats.from_tasks(tasks)
        assert stats.total == 4
        assert stats.success == 1
        assert stats.pending == 1
        assert stats.scheduled == 1
        assert stats.failed == 1
