"""
server.py — 发布模块 API
FastAPI 路由，集成到 Deconstruct Studio 主服务中。
Version: 2026-06-01
Changes:
  - execute_publish_now: scheduled_at/author_note/storage_state
Rollback: python publish/tools/backup.py restore latest
"""
from __future__ import annotations
import logging
from datetime import datetime
from typing import Optional

from .cookie_manager import CookieManager
from .models import (
    AuthorNote, Chapter, CookieJar, NovelInfo, Platform,
    PublishQueueStats, PublishResult, PublishTask, TaskStatus,
)
from .scheduler import PublishScheduler

_log = logging.getLogger(__name__)

_scheduler: Optional[PublishScheduler] = None
_cookie_mgr: Optional[CookieManager] = None


def init_publish_module(data_dir, scheduler=None, cookie_mgr=None):
    global _scheduler, _cookie_mgr
    _cookie_mgr = cookie_mgr or CookieManager(data_dir)
    _scheduler = scheduler or PublishScheduler(data_dir)
    _log.info("Publish module initialized (data_dir=%s)", data_dir)


async def start_scheduler():
    if _scheduler:
        await _scheduler.start()


def stop_scheduler():
    if _scheduler:
        _scheduler.stop()


def add_publish_task(platform, novel_title, chapter_title, chapter_content,
                     author_note_before="", author_note_after="",
                     volume_name="", scheduled_at=None):
    if not _scheduler:
        return {"error": "Not initialized", "status": "error"}
    novel = NovelInfo(title=novel_title, platform=Platform(platform))
    note = AuthorNote(before_content=author_note_before, after_content=author_note_after)
    chapter = Chapter(title=chapter_title, content=chapter_content, volume_name=volume_name, author_note=note)
    sd = None
    if scheduled_at:
        try:
            sd = datetime.fromisoformat(scheduled_at)
        except ValueError:
            pass
    task = _scheduler.add_task(novel, chapter, scheduled_at=sd)
    return {"task_id": task.id, "status": "created"}


def add_batch_tasks(platform, novel_title, chapters, interval_minutes=0, start_at=None):
    if not _scheduler:
        return {"error": "Not initialized", "status": "error"}
    novel = NovelInfo(title=novel_title, platform=Platform(platform))
    clist = []
    for ch in chapters:
        note = AuthorNote(
            before_content=ch.get("author_note_before", ""),
            after_content=ch.get("author_note_after", ""),
        )
        clist.append(Chapter(title=ch.get("title", ""), content=ch.get("content", ""),
                             volume_name=ch.get("volume_name", ""), author_note=note))
    sd = None
    if start_at:
        try:
            sd = datetime.fromisoformat(start_at)
        except ValueError:
            pass
    tasks = _scheduler.add_batch(novel, clist, interval_minutes, sd)
    return {"task_ids": [t.id for t in tasks], "count": len(tasks), "status": "created"}


def cancel_task(task_id):
    if not _scheduler:
        return {"error": "Not initialized", "status": "error"}
    ok = _scheduler.cancel_task(task_id)
    return {"task_id": task_id, "cancelled": ok, "status": "ok" if ok else "not_found"}


def get_task_status(task_id):
    if not _scheduler:
        return {"error": "Not initialized", "status": "error"}
    task = _scheduler.get_task(task_id)
    if not task:
        return {"error": "Not found", "status": "not_found"}
    return {"task_id": task.id, "chapter_title": task.chapter.title,
            "status": task.status.value, "error_message": task.error_message}


def get_queue_stats():
    if not _scheduler:
        return {"error": "Not initialized", "status": "error"}
    s = _scheduler.get_stats()
    return {"total": s.total, "pending": s.pending, "publishing": s.publishing,
            "success": s.success, "failed": s.failed, "scheduled": s.scheduled}


def list_tasks(limit=50):
    if not _scheduler:
        return []
    tasks = _scheduler.get_all_tasks(limit=limit)
    return [{"task_id": t.id, "chapter_title": t.chapter.title,
             "status": t.status.value, "created_at": t.created_at,
             "error_message": t.error_message[:100] if t.error_message else ""}
            for t in tasks]


def clear_tasks(task_ids=None):
    if not _scheduler:
        return {"error": "Not initialized", "status": "error"}
    count = _scheduler.clear_tasks(task_ids)
    return {"cleared": count, "status": "ok"}


def _record_task(platform, novel_title, chapter_title, chapter_content,
                 author_note_before, author_note_after, status, error_message="",
                 published_at=None):
    """在调度器中创建/更新任务记录，同步到发布队列"""
    if not _scheduler:
        return
    novel = NovelInfo(title=novel_title, platform=Platform(platform))
    note = AuthorNote(before_content=author_note_before, after_content=author_note_after)
    chapter = Chapter(title=chapter_title, content=chapter_content, author_note=note)
    task = _scheduler.add_task(novel, chapter)
    task.status = status
    task.error_message = error_message
    task.published_at = published_at or ""
    _scheduler._save_task(task)
    return task


def execute_publish_now(platform, novel_title, chapter_title, chapter_content,
                        author_note_before="", author_note_after="",
                        scheduled_at=None):
    """直接执行发布（不经过调度器）"""
    import asyncio, time

    if not _cookie_mgr:
        return {"chapter_title": chapter_title, "status": "failed",
                "error_message": "Cookie 管理器未初始化"}

    jar = _cookie_mgr.load(Platform(platform))
    if not jar or not jar.cookies:
        return {"chapter_title": chapter_title, "status": "failed",
                "error_message": "未找到 Cookie"}

    from .browser import playwright_available
    if not playwright_available():
        return {"chapter_title": chapter_title, "status": "failed",
                "error_message": "Playwright 未安装"}

    from .platforms.fanqie import FanqieAdapter
    novel = NovelInfo(title=novel_title, platform=Platform(platform))
    note = AuthorNote(before_content=author_note_before, after_content=author_note_after)

    # 解析定时时间
    scheduled_dt = None
    if scheduled_at:
        try:
            scheduled_dt = datetime.fromisoformat(str(scheduled_at).replace('Z', '+00:00'))
        except (ValueError, AttributeError):
            pass

    chapter = Chapter(title=chapter_title, content=chapter_content,
                      author_note=note, scheduled_time=scheduled_dt)

    start = time.time()
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            result = loop.run_until_complete(
                _async_do_publish(novel, chapter, jar.cookies, jar.user_agent)
            )
            elapsed = time.time() - start
            now = datetime.now().isoformat()
            # 记录到发布队列
            _record_task(platform, novel_title, chapter_title, chapter_content,
                         author_note_before, author_note_after,
                         result.status, result.error_message, now)
            return {
                "chapter_title": chapter_title,
                "status": "success" if result.status.value == "success" else "failed",
                "error_message": result.error_message,
                "elapsed_seconds": round(elapsed, 1),
            }
        finally:
            loop.close()
    except Exception as e:
        elapsed = round(time.time() - start, 1)
        now = datetime.now().isoformat()
        _record_task(platform, novel_title, chapter_title, chapter_content,
                     author_note_before, author_note_after,
                     TaskStatus.FAILED, str(e), now)
        return {"chapter_title": chapter_title, "status": "failed",
                "error_message": str(e), "elapsed_seconds": elapsed}


async def _async_do_publish(novel, chapter, cookies, base_url=""):
    from .browser import create_browser
    from .platforms.fanqie import FanqieAdapter
    from pathlib import Path

    # 持久化存储状态文件（保持 Cookie 登录态）
    data_dir = Path(__file__).resolve().parent.parent / "data"
    data_dir.mkdir(exist_ok=True)
    storage_file = str(data_dir / "fanqie_storage.json")

    browser = create_browser(storage_state=storage_file)
    await browser.launch(headless=False)  # headed模式方便调试
    try:
        adapter = FanqieAdapter(browser)
        if base_url and base_url.startswith("http"):
            adapter.set_base_url(base_url)
        cj = CookieJar(platform=Platform.FANQIE, cookies=cookies)
        ok, new_cookies = await adapter.login(cj)
        if not ok:
            return PublishResult("", Platform.FANQIE, chapter.title,
                                 TaskStatus.FAILED, error_message="Cookie 登录失败，请手动登录后重试")

        # 如果登录后获得了新 cookie（手动登录），保存到 cookie 管理器
        if new_cookies:
            _log.info("Fanqie: saving %d new cookies from manual login", len(new_cookies))
            try:
                from .cookie_manager import CookieManager
                if _cookie_mgr:
                    _cookie_mgr.save(Platform.FANQIE, new_cookies, base_url)
            except Exception as e:
                _log.warning("Fanqie: failed to save cookies: %s", e)

        return await adapter.publish_chapter(novel, chapter)
    finally:
        await browser.close()


# ============================================================
# Cookie 管理
# ============================================================

def save_cookies(platform, cookies, user_agent="", expires_at=""):
    if not _cookie_mgr:
        return {"error": "Not initialized", "status": "error"}
    try:
        _cookie_mgr.save(Platform(platform), cookies, user_agent, expires_at)
        return {"platform": platform, "status": "saved"}
    except Exception as e:
        return {"error": str(e), "status": "error"}


def get_cookies(platform):
    if not _cookie_mgr:
        return None
    jar = _cookie_mgr.load(Platform(platform))
    if not jar:
        return None
    return {"platform": jar.platform.value, "cookie_count": len(jar.cookies),
            "has_user_agent": bool(jar.user_agent), "is_expired": jar.is_expired()}


def check_cookie_valid(platform):
    if not _cookie_mgr:
        return {"error": "Not initialized", "status": "error"}
    try:
        jar = _cookie_mgr.load(Platform(platform))
        if jar is None:
            return {"platform": platform, "valid": False,
                    "detail": "cookie_file_not_found", "message": "未找到 Cookie"}
        expired = jar.is_expired()
        return {"platform": platform, "valid": not expired and len(jar.cookies) > 0,
                "cookie_count": len(jar.cookies), "is_expired": expired,
                "detail": "expired" if expired else "ok" if len(jar.cookies) > 0 else "empty",
                "message": "Cookie 有效" if not expired and len(jar.cookies) > 0
                           else "Cookie 已过期" if expired else "Cookie 列表为空"}
    except Exception as e:
        return {"platform": platform, "valid": False, "detail": str(e),
                "message": f"检查失败: {e}"}


# ============================================================
# FastAPI 路由器
# ============================================================

try:
    from fastapi import APIRouter, HTTPException, Query
    from pydantic import BaseModel

    publish_router = APIRouter(prefix="/api/publish", tags=["publish"])

    class PublishRequest(BaseModel):
        platform: str = "fanqie"
        novel_title: str
        chapter_title: str
        chapter_content: str
        author_note_before: str = ""
        author_note_after: str = ""
        scheduled_at: str | None = None

    class BatchPublishRequest(BaseModel):
        platform: str = "fanqie"
        novel_title: str
        chapters: list[dict]
        interval_minutes: int = 0
        start_at: str | None = None

    class CookieSaveRequest(BaseModel):
        platform: str
        cookies: list[dict]
        user_agent: str = ""
        expires_at: str = ""

    @publish_router.post("/execute")
    def api_execute(req: PublishRequest):
        return execute_publish_now(
            platform=req.platform, novel_title=req.novel_title,
            chapter_title=req.chapter_title, chapter_content=req.chapter_content,
            author_note_before=req.author_note_before,
            author_note_after=req.author_note_after,
            scheduled_at=req.scheduled_at,
        )

    @publish_router.post("/tasks")
    def api_add_task(req: PublishRequest):
        return add_publish_task(
            platform=req.platform, novel_title=req.novel_title,
            chapter_title=req.chapter_title, chapter_content=req.chapter_content,
            author_note_before=req.author_note_before,
            author_note_after=req.author_note_after,
        )

    @publish_router.post("/batch")
    def api_add_batch(req: BatchPublishRequest):
        return add_batch_tasks(
            platform=req.platform, novel_title=req.novel_title,
            chapters=req.chapters, interval_minutes=req.interval_minutes,
            start_at=req.start_at,
        )

    @publish_router.post("/tasks/{task_id}/cancel")
    def api_cancel_task(task_id: str):
        return cancel_task(task_id)

    @publish_router.post("/tasks/clear")
    def api_clear_tasks(body: dict = {}):
        ids = body.get("ids") if body else None
        return clear_tasks(ids)

    @publish_router.post("/tasks/{task_id}/delete")
    def api_delete_task(task_id: str):
        return clear_tasks([task_id])

    @publish_router.get("/tasks/{task_id}")
    def api_get_task(task_id: str):
        result = get_task_status(task_id)
        if result.get("status") == "not_found":
            raise HTTPException(404, "Task not found")
        return result

    @publish_router.get("/tasks")
    def api_list_tasks(limit: int = Query(50, le=200)):
        return list_tasks(limit=limit)

    @publish_router.get("/stats")
    def api_queue_stats():
        return get_queue_stats()

    @publish_router.post("/cookies")
    def api_save_cookies(req: CookieSaveRequest):
        return save_cookies(req.platform, req.cookies, req.user_agent, req.expires_at)

    @publish_router.get("/cookies/{platform}")
    def api_get_cookies(platform: str):
        result = get_cookies(platform)
        if result is None:
            raise HTTPException(404, "No cookies found")
        return result

    @publish_router.get("/cookies/{platform}/valid")
    def api_check_cookie(platform: str):
        return check_cookie_valid(platform)

    @publish_router.get("/debug")
    def api_debug():
        info = {"cookie_mgr_initialized": _cookie_mgr is not None}
        if _cookie_mgr:
            import os
            d = str(_cookie_mgr._storage_dir)
            info["cookie_storage_dir"] = d
            info["cookie_storage_exists"] = os.path.isdir(d)
            cf = os.path.join(d, "fanqie_cookies.json.encrypted")
            info["cookie_file_exists"] = os.path.isfile(cf)
   
except ImportError:
    _log.info("FastAPI not available, publish router not created")
    publish_router = None
