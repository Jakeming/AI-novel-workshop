"""
scheduler.py — 发布任务队列与定时调度

功能：
  - 任务队列管理（添加、取消、重试）
  - 定时发布（指定时间+每日限量）
  - 批量发布
  - 持久化任务状态（SQLite）
  - 状态回调通知
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta, date
from pathlib import Path
from typing import Callable, Optional

from .browser import BrowserDriver, create_browser
from .models import (
    AuthorNote, Chapter, NovelInfo, Platform,
    PublishQueueStats, PublishResult, PublishTask, TaskStatus,
)
from .platforms import PlatformAdapter

_log = logging.getLogger(__name__)

DEFAULT_DB_NAME = "publish_queue.db"


class PublishScheduler:
    """发布任务调度器

    用法:
        scheduler = PublishScheduler("./data", max_daily=3)
        await scheduler.start()
        task = scheduler.add_task(novel, chapter)
    """

    def __init__(
        self,
        data_dir: str | Path,
        browser: Optional[BrowserDriver] = None,
        max_daily: int = 0,  # 0 = 不限
    ):
        self._data_dir = Path(data_dir)
        self._data_dir.mkdir(parents=True, exist_ok=True)
        self._db_path = self._data_dir / DEFAULT_DB_NAME
        self._browser = browser
        self._max_daily = max_daily
        self._running = False
        self._worker_thread: Optional[threading.Thread] = None
        self._lock = threading.Lock()
        self._cancelling: set[str] = set()  # 正在取消中的任务 ID
        self._on_status_change: Optional[Callable[[PublishTask], None]] = None
        self._init_db()

    # ============================================================
    # 配置
    # ============================================================

    def set_max_daily(self, n: int):
        """设置每日最大发布数（0=不限）"""
        self._max_daily = n
        _log.info("Daily publish limit set to %d", n)

    # ============================================================
    # 生命周期
    # ============================================================

    async def start(self):
        self._running = True
        self._worker_thread = threading.Thread(
            target=self._worker_loop, daemon=True, name="publish-worker"
        )
        self._worker_thread.start()
        _log.info("Publish scheduler started (max_daily=%s)", self._max_daily or "unlimited")

    def stop(self):
        self._running = False
        _log.info("Publish scheduler stopped")

    def set_status_callback(self, callback: Callable[[PublishTask], None]):
        self._on_status_change = callback

    # ============================================================
    # 任务管理
    # ============================================================

    def add_task(
        self,
        novel: NovelInfo,
        chapter: Chapter,
        scheduled_at: Optional[datetime] = None,
    ) -> PublishTask:
        task = PublishTask(
            id=str(uuid.uuid4()),
            platform=novel.platform,
            novel=novel,
            chapter=chapter,
            status=TaskStatus.PENDING,
            created_at=datetime.now().isoformat(),
            scheduled_at=scheduled_at.isoformat() if scheduled_at else None,
        )
        self._save_task(task)
        _log.info("Task added: %s -> %s", task.id, chapter.title)
        return task

    def add_batch(
        self,
        novel: NovelInfo,
        chapters: list[Chapter],
        interval_minutes: int = 0,
        start_at: Optional[datetime] = None,
    ) -> list[PublishTask]:
        tasks = []
        for i, ch in enumerate(chapters):
            scheduled = None
            if start_at and interval_minutes > 0:
                scheduled = start_at + timedelta(minutes=interval_minutes * i)
            elif start_at and i == 0:
                scheduled = start_at
            tasks.append(self.add_task(novel, ch, scheduled_at=scheduled))
        _log.info("Batch: %d chapters (interval=%dmin)", len(chapters), interval_minutes)
        return tasks

    def cancel_task(self, task_id: str) -> bool:
        with self._lock:
            task = self._get_task(task_id)
            if not task:
                return False

            if task.status == TaskStatus.PUBLISHING:
                # 标记取消（worker 会检测这个标记）
                self._cancelling.add(task_id)
                task.status = TaskStatus.CANCELLED
                self._save_task(task)
                _log.info("Task cancelled (was publishing): %s", task_id)
                return True

            if task.status in (TaskStatus.PENDING,):
                task.status = TaskStatus.CANCELLED
                self._save_task(task)
                _log.info("Task cancelled: %s", task_id)
                return True

            return False

    def clear_tasks(self, task_ids: Optional[list[str]] = None) -> int:
        """清除任务

        Args:
            task_ids: 要清除的任务ID列表，None=清除所有已完成/失败/已取消的任务

        Returns:
            清除的任务数量
        """
        if task_ids:
            placeholders = ",".join("?" for _ in task_ids)
            with sqlite3.connect(str(self._db_path)) as conn:
                conn.execute(
                    f"DELETE FROM publish_tasks WHERE id IN ({placeholders})",
                    task_ids,
                )
                conn.commit()
                count = len(task_ids)
        else:
            with sqlite3.connect(str(self._db_path)) as conn:
                cur = conn.execute(
                    "DELETE FROM publish_tasks WHERE status IN (?, ?, ?)",
                    (TaskStatus.SUCCESS.value, TaskStatus.FAILED.value, TaskStatus.CANCELLED.value),
                )
                conn.commit()
                count = cur.rowcount
        _log.info("Cleared %d tasks", count)
        return count

    
    def get_task(self, task_id: str) -> Optional[PublishTask]:
        return self._get_task(task_id)

    def get_pending_tasks(self) -> list[PublishTask]:
        return self._query_tasks("WHERE status = ? ORDER BY created_at", (TaskStatus.PENDING.value,))

    def get_all_tasks(self, limit: int = 100) -> list[PublishTask]:
        return self._query_tasks("ORDER BY created_at DESC LIMIT ?", (limit,))

    def get_stats(self, limit: int = 10000) -> PublishQueueStats:
        return PublishQueueStats.from_tasks(self.get_all_tasks(limit=limit))

    def get_daily_count(self) -> int:
        """获取今日已发布数量"""
        today = date.today().isoformat()
        rows = self._query_raw(
            "SELECT COUNT(*) as c FROM publish_tasks WHERE status = ? AND published_at >= ?",
            (TaskStatus.SUCCESS.value, today),
        )
        return rows[0][0] if rows else 0

    # ============================================================
    # 工作循环
    # ============================================================

    def _worker_loop(self):
        while self._running:
            try:
                self._process_due_tasks()
            except Exception as e:
                _log.error("Worker error: %s", e)
            time.sleep(5)

    def _process_due_tasks(self):
        now = datetime.now().isoformat()

        # 检查每日上限
        if self._max_daily > 0:
            today_count = self.get_daily_count()
            if today_count >= self._max_daily:
                return  # 已达上限，今天不再发布

        due_tasks = self._query_tasks(
            "WHERE status = ? AND (scheduled_at IS NULL OR scheduled_at <= ?) "
            "ORDER BY created_at ASC LIMIT 1",
            (TaskStatus.PENDING.value, now),
        )

        for task in due_tasks:
            # 检查是否已被取消
            if task.id in self._cancelling:
                self._cancelling.discard(task.id)
                continue

            # 每日上限检查（逐任务检查）
            if self._max_daily > 0 and self.get_daily_count() >= self._max_daily:
                _log.info("Daily limit reached (%d), deferring remaining tasks", self._max_daily)
                break

            # 标记为发布中
            task.status = TaskStatus.PUBLISHING
            self._save_task(task)
            self._notify(task)

            # 再次检查是否在标记过程中被取消
            if task.id in self._cancelling:
                task.status = TaskStatus.CANCELLED
                self._save_task(task)
                self._cancelling.discard(task.id)
                self._notify(task)
                continue

            # 执行发布（捕获所有异常，确保不会卡死）
            try:
                result = self._execute_publish(task)

                # 检查是否在发布过程中被取消
                if task.id in self._cancelling:
                    task.status = TaskStatus.CANCELLED
                    self._cancelling.discard(task.id)
                else:
                    task.status = result.status
                    task.published_at = result.published_at or datetime.now().isoformat()
                    if result.error_message:
                        task.error_message = result.error_message
                self._save_task(task)
                self._notify(task)
            except Exception as e:
                _log.exception("Task %s failed with exception", task.id)
                task.status = TaskStatus.FAILED
                task.error_message = str(e)
                self._save_task(task)
                self._notify(task)

    def _execute_publish(self, task: PublishTask) -> PublishResult:
        """执行单个发布任务（同步包装异步）"""
        import asyncio
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                result = loop.run_until_complete(self._async_publish(task))
                return result
            finally:
                loop.close()
        except Exception as e:
            _log.exception("Publish failed: %s", e)
            return PublishResult(
                task_id=task.id, platform=task.platform,
                chapter_title=task.chapter.title,
                status=TaskStatus.FAILED, error_message=str(e),
            )

    async def _async_publish(self, task: PublishTask) -> PublishResult:
        """异步执行发布"""
        browser = self._browser or create_browser()

        if task.platform == Platform.FANQIE:
            from .platforms.fanqie import FanqieAdapter
            adapter: PlatformAdapter = FanqieAdapter(browser)
        else:
            return PublishResult(
                task_id=task.id, platform=task.platform,
                chapter_title=task.chapter.title,
                status=TaskStatus.FAILED,
                error_message=f"Platform {task.platform.value} not yet implemented",
            )

        await browser.launch(headless=True)
        try:
            result = await adapter.publish_chapter(task.novel, task.chapter)
            result.task_id = task.id
            return result
        finally:
            await browser.close()

    # ============================================================
    # 数据库
    # ============================================================

    def _init_db(self):
        with sqlite3.connect(str(self._db_path)) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS publish_tasks (
                    id TEXT PRIMARY KEY,
                    platform TEXT NOT NULL,
                    novel_json TEXT NOT NULL,
                    chapter_json TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT,
                    scheduled_at TEXT,
                    published_at TEXT,
                    error_message TEXT DEFAULT '',
                    retry_count INTEGER DEFAULT 0,
                    max_retries INTEGER DEFAULT 3
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_publish_tasks_status
                ON publish_tasks(status)
            """)
            conn.commit()

    def _save_task(self, task: PublishTask):
        with sqlite3.connect(str(self._db_path)) as conn:
            conn.execute(
                """INSERT OR REPLACE INTO publish_tasks
                   (id, platform, novel_json, chapter_json, status,
                    created_at, scheduled_at, published_at,
                    error_message, retry_count, max_retries)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (task.id, task.platform.value,
                 json.dumps(task.novel.to_dict(), ensure_ascii=False),
                 json.dumps(task.chapter.to_dict(), ensure_ascii=False),
                 task.status.value, task.created_at, task.scheduled_at,
                 task.published_at, task.error_message,
                 task.retry_count, task.max_retries),
            )
            conn.commit()

    def _get_task(self, task_id: str) -> Optional[PublishTask]:
        with sqlite3.connect(str(self._db_path)) as conn:
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT * FROM publish_tasks WHERE id = ?", (task_id,)
            ).fetchone()
            return self._row_to_task(row) if row else None

    def _query_tasks(self, where_sql: str, params: tuple) -> list[PublishTask]:
        with sqlite3.connect(str(self._db_path)) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                f"SELECT * FROM publish_tasks {where_sql}", params
            ).fetchall()
            return [self._row_to_task(row) for row in rows]

    def _query_raw(self, sql: str, params: tuple) -> list:
        with sqlite3.connect(str(self._db_path)) as conn:
            return conn.execute(sql, params).fetchall()

    def _row_to_task(self, row: sqlite3.Row) -> PublishTask:
        nd = json.loads(row["novel_json"])
        cd = json.loads(row["chapter_json"])
        novel = NovelInfo(
            title=nd.get("title", ""), author=nd.get("author", ""),
            platform=Platform(nd.get("platform", "fanqie")),
            platform_novel_id=nd.get("platform_novel_id", ""),
            volume_names=nd.get("volume_names", []),
        )
        ad = cd.get("author_note", {}) or {}
        author_note = AuthorNote(
            before_content=ad.get("before_content", ""),
            after_content=ad.get("after_content", ""),
            tags=ad.get("tags", []),
        )
        chapter = Chapter(
            title=cd.get("title", ""), content=cd.get("content", ""),
            volume_name=cd.get("volume_name", ""),
            author_note=author_note, order=cd.get("order", 0),
        )
        return PublishTask(
            id=row["id"], platform=Platform(row["platform"]),
            novel=novel, chapter=chapter,
            status=TaskStatus(row["status"]),
            created_at=row["created_at"] or "",
            scheduled_at=row["scheduled_at"],
            published_at=row["published_at"],
            error_message=row["error_message"] or "",
            retry_count=row["retry_count"] or 0,
            max_retries=row["max_retries"] or 3,
        )

    def _notify(self, task: PublishTask):
        if self._on_status_change:
            try:
                self._on_status_change(task)
            except Exception as e:
                _log.warning("Status callback error: %s", e)
