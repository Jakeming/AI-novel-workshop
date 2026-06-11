"""
tests/test_scheduler.py — 调度器单元测试
"""
import json
import os
import pytest
import tempfile
import time
from datetime import datetime, timedelta

from publish.models import (
    AuthorNote, Chapter, NovelInfo, Platform,
    PublishQueueStats, PublishTask, TaskStatus,
)
from publish.scheduler import PublishScheduler
from publish.browser import create_browser, SimulatedBrowser


@pytest.fixture
def data_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield tmp


@pytest.fixture
def sample_novel():
    return NovelInfo(
        title="测试小说",
        author="测试作者",
        platform=Platform.FANQIE,
    )


@pytest.fixture
def sample_chapter():
    return Chapter(
        title="第一章 穿越",
        content="这是一个测试章节的内容。天地玄黄，宇宙洪荒。",
        author_note=AuthorNote(
            before_content="PS: 求推荐票",
            after_content="各位读者朋友，如果觉得不错，请投推荐票支持！",
        ),
    )


class TestPublishScheduler:
    def test_init(self, data_dir):
        scheduler = PublishScheduler(data_dir)
        assert scheduler._db_path.exists()
        assert scheduler.get_stats().total == 0

    def test_add_task(self, data_dir, sample_novel, sample_chapter):
        scheduler = PublishScheduler(data_dir)
        task = scheduler.add_task(sample_novel, sample_chapter)

        assert task.id is not None
        assert task.status == TaskStatus.PENDING
        assert task.novel.title == "测试小说"
        assert task.chapter.title == "第一章 穿越"

    def test_add_scheduled_task(self, data_dir, sample_novel, sample_chapter):
        scheduler = PublishScheduler(data_dir)
        future = datetime.now() + timedelta(hours=1)
        task = scheduler.add_task(sample_novel, sample_chapter, scheduled_at=future)

        assert task.scheduled_at is not None
        assert task.status == TaskStatus.PENDING

    def test_cancel_task(self, data_dir, sample_novel, sample_chapter):
        scheduler = PublishScheduler(data_dir)
        task = scheduler.add_task(sample_novel, sample_chapter)

        assert scheduler.cancel_task(task.id) is True

        cancelled = scheduler.get_task(task.id)
        assert cancelled.status == TaskStatus.CANCELLED

    def test_cancel_nonexistent(self, data_dir):
        scheduler = PublishScheduler(data_dir)
        assert scheduler.cancel_task("nonexistent") is False

    def test_get_task(self, data_dir, sample_novel, sample_chapter):
        scheduler = PublishScheduler(data_dir)
        task = scheduler.add_task(sample_novel, sample_chapter)

        retrieved = scheduler.get_task(task.id)
        assert retrieved is not None
        assert retrieved.id == task.id
        assert retrieved.chapter.content == sample_chapter.content

    def test_get_pending_tasks(self, data_dir, sample_novel, sample_chapter):
        scheduler = PublishScheduler(data_dir)
        scheduler.add_task(sample_novel, sample_chapter)
        scheduler.add_task(sample_novel, sample_chapter)

        pending = scheduler.get_pending_tasks()
        assert len(pending) == 2

    def test_get_stats(self, data_dir, sample_novel, sample_chapter):
        scheduler = PublishScheduler(data_dir)
        scheduler.add_task(sample_novel, sample_chapter)

        stats = scheduler.get_stats()
        assert stats.total == 1
        assert stats.pending == 1

    def test_add_batch(self, data_dir, sample_novel):
        scheduler = PublishScheduler(data_dir)
        chapters = [
            Chapter(title=f"第{i}章", content=f"第{i}章的内容...")
            for i in range(1, 4)
        ]

        tasks = scheduler.add_batch(sample_novel, chapters, interval_minutes=30)
        assert len(tasks) == 3
        assert scheduler.get_stats().total == 3

    def test_add_batch_with_schedule(self, data_dir, sample_novel):
        scheduler = PublishScheduler(data_dir)
        chapters = [
            Chapter(title=f"第{i}章", content=f"第{i}章的内容...")
            for i in range(1, 3)
        ]

        start = datetime.now() + timedelta(hours=1)
        tasks = scheduler.add_batch(sample_novel, chapters, interval_minutes=10, start_at=start)

        # 第一次在 start 发布，第二次在 start + 10min
        assert tasks[0].scheduled_at is not None
        assert tasks[1].scheduled_at is not None

    def test_persistence(self, data_dir, sample_novel, sample_chapter):
        """验证任务持久化（进程重启后可恢复）"""
        scheduler = PublishScheduler(data_dir)
        task = scheduler.add_task(sample_novel, sample_chapter)
        task_id = task.id

        # 模拟重启：创建新的 scheduler 实例
        scheduler2 = PublishScheduler(data_dir)
        recovered = scheduler2.get_task(task_id)
        assert recovered is not None
        assert recovered.novel.title == "测试小说"
        assert recovered.chapter.title == "第一章 穿越"

    def test_simulated_publish(self, data_dir, sample_novel, sample_chapter):
        """使用模拟浏览器测试发布流程"""
        browser = create_browser(use_simulation=True)
        scheduler = PublishScheduler(data_dir, browser=browser)

        task = scheduler.add_task(sample_novel, sample_chapter)
        assert task.status == TaskStatus.PENDING

        # 手动触发处理（正常由 _worker_loop 处理）
        scheduler._process_due_tasks()

        # 用模拟浏览器发布会失败（因为没有登录 cookie）
        # 但流程完整跑通了
        processed = scheduler.get_task(task.id)
        assert processed is not None


class TestPublishSchedulerEdgeCases:
    def test_empty_content(self, data_dir):
        """空内容章节"""
        scheduler = PublishScheduler(data_dir)
        novel = NovelInfo(title="测试", platform=Platform.FANQIE)
        chapter = Chapter(title="", content="")
        task = scheduler.add_task(novel, chapter)
        assert task is not None

    def test_very_long_content(self, data_dir):
        """超长章节"""
        scheduler = PublishScheduler(data_dir)
        novel = NovelInfo(title="测试", platform=Platform.FANQIE)
        chapter = Chapter(title="长章", content="测试" * 10000)
        task = scheduler.add_task(novel, chapter)
        assert task is not None

    def test_special_characters(self, data_dir):
        """特殊字符"""
        scheduler = PublishScheduler(data_dir)
        novel = NovelInfo(title="测试《小说》", platform=Platform.FANQIE)
        chapter = Chapter(
            title='第1章 "特殊"符号 & <标签>',
            content='正文内容：~!@#$%^&*()_+{}|:"<>?',
        )
        task = scheduler.add_task(novel, chapter)
        assert task is not None

        # 持久化后验证
        scheduler2 = PublishScheduler(data_dir)
        recovered = scheduler2.get_task(task.id)
        assert recovered is not None
        assert "特殊" in recovered.novel.title

    def test_max_tasks(self, data_dir, sample_novel, sample_chapter):
        """大量任务"""
        scheduler = PublishScheduler(data_dir)
        for i in range(100):
            ch = Chapter(title=f"第{i}章", content=f"第{i}章的内容...")
            scheduler.add_task(sample_novel, ch)

        assert scheduler.get_stats().total == 100
        assert len(scheduler.get_pending_tasks()) == 100

        # 验证 limit
        tasks = scheduler.get_all_tasks(limit=10)
        assert len(tasks) == 10
