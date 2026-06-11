"""
run_all.py — 发布模块一键测试

按分层依次执行：
  L0: 编译验证     → 所有 .py 文件语法检查
  L1: 单元测试     → Models / Browser 驱动
  L2: 组件测试     → CookieManager / Scheduler
  L3: 集成测试     → Server API 全端点

用法:
    python publish/tests/run_all.py           # 全部测试
    python publish/tests/run_all.py --level 0 # 仅编译
    python publish/tests/run_all.py --level 1 # 编译+单元
"""
import sys
import os
import time
from pathlib import Path

# 将项目根加入 path
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

PASS = 0
FAIL = 0
ERRORS = []
LEVEL = 0  # 0=compile, 1=unit, 2=component, 3=integration


def log_pass(msg):
    global PASS
    PASS += 1
    print(f"  ✅ {msg}")


def log_fail(msg, detail=""):
    global FAIL
    FAIL += 1
    ERRORS.append((msg, detail))
    print(f"  ❌ {msg}" + (f": {detail}" if detail else ""))


# ================================================================
# L0: 编译验证
# ================================================================

def test_l0_compile():
    """验证所有 .py 文件语法正确"""
    print("\n" + "=" * 50)
    print("L0: 编译验证")
    print("=" * 50)

    publish_dir = Path(__file__).resolve().parent.parent
    files = list(publish_dir.rglob("*.py"))

    for f in files:
        try:
            compile(f.read_text(encoding="utf-8"), str(f), "exec")
            log_pass(f"{f.relative_to(publish_dir.parent)}")
        except SyntaxError as e:
            log_fail(f"{f.relative_to(publish_dir.parent)}", str(e))


def test_l0_file_integrity():
    """验证文件无 null 字节、关键函数存在、非空"""
    print("\n--- 文件完整性 ---")

    publish_dir = Path(__file__).resolve().parent.parent

    # 检查所有 .py 文件中是否有 null 字节
    for f in publish_dir.rglob("*.py"):
        raw = f.read_bytes()
        nulls = raw.count(b"\x00")
        if nulls > 0:
            log_fail(f"{f.name} 包含 {nulls} 个 null 字节")

    # 检查关键文件非空且有关键词
    checks = {
        "__init__.py": "__version__",
        "models.py": "class PublishTask",
        "cookie_manager.py": "class CookieManager",
        "browser.py": "class PlaywrightDriver",
        "scheduler.py": "class PublishScheduler",
        "server.py": "def execute_publish_now",
        "platforms/fanqie.py": "class FanqieAdapter",
    }
    for name, keyword in checks.items():
        f = publish_dir / name
        if not f.exists():
            log_fail(f"{name} 文件不存在")
            continue
        if keyword not in f.read_text(encoding="utf-8"):
            log_fail(f"{name} 缺少关键词: {keyword}")
            continue
        log_pass(f"{name} 存在且包含 {keyword}")


# ================================================================
# L1: 单元测试
# ================================================================

def test_l1_models():
    """Models 数据模型"""
    print("\n" + "=" * 50)
    print("L1: 单元测试 - Models")
    print("=" * 50)

    from publish.models import (
        Platform, AuthorNote, Chapter, CookieJar,
        NovelInfo, PublishTask, PublishResult, TaskStatus, PublishQueueStats
    )

    # Platform
    try:
        assert Platform.FANQIE.display_name == "番茄小说"
        assert Platform.QIDIAN.publish_type == "software"
        assert Platform.QQ_READING.publish_type == "software"
        log_pass("Platform: 枚举、display_name、publish_type")
    except AssertionError as e:
        log_fail("Platform", str(e))

    # AuthorNote
    try:
        assert AuthorNote().is_empty() == True
        assert AuthorNote(before_content="PS").is_empty() == False
        d = AuthorNote(before_content="PS", after_content="嘿").to_dict()
        assert d["before_content"] == "PS"
        assert d["after_content"] == "嘿"
        log_pass("AuthorNote: 空/非空/序列化")
    except AssertionError as e:
        log_fail("AuthorNote", str(e))

    # Chapter
    try:
        ch = Chapter(title="第1章", content="正文")
        assert ch.title == "第1章"
        assert ch.volume_name == ""
        assert ch.author_note.is_empty()
        ch2 = Chapter(title="T", content="C", volume_name="V1",
                      author_note=AuthorNote(before_content="PS"))
        assert ch2.volume_name == "V1"
        assert ch2.author_note.before_content == "PS"
        log_pass("Chapter: 构造/默认值/带备注")
    except AssertionError as e:
        log_fail("Chapter", str(e))

    # CookieJar expiration
    from datetime import datetime, timedelta
    try:
        assert CookieJar(platform=Platform.FANQIE).is_expired() == False
        future = (datetime.now() + timedelta(days=30)).isoformat()
        assert CookieJar(platform=Platform.FANQIE, expires_at=future).is_expired() == False
        past = (datetime.now() - timedelta(days=1)).isoformat()
        assert CookieJar(platform=Platform.FANQIE, expires_at=past).is_expired() == True
        log_pass("CookieJar: 过期检测(无/未过期/已过期)")
    except AssertionError as e:
        log_fail("CookieJar: 过期检测", str(e))

    # CookieJar roundtrip
    try:
        jar = CookieJar(platform=Platform.FANQIE,
                        cookies=[{"name": "sid", "value": "abc"}],
                        user_agent="Mozilla")
        d = jar.to_dict()
        jar2 = CookieJar.from_dict(d)
        assert jar2.platform == Platform.FANQIE
        assert jar2.cookies[0]["value"] == "abc"
        assert jar2.user_agent == "Mozilla"
        log_pass("CookieJar: 序列化往返")
    except AssertionError as e:
        log_fail("CookieJar: 序列化往返", str(e))

    # PublishTask
    try:
        task = PublishTask(id="t1", platform=Platform.FANQIE,
                           novel=NovelInfo(title="T"),
                           chapter=Chapter(title="C", content=""))
        assert task.status == TaskStatus.PENDING
        assert task.can_retry() == True
        task2 = PublishTask(id="t2", platform=Platform.FANQIE,
                            novel=NovelInfo(title="T"),
                            chapter=Chapter(title="C", content=""),
                            retry_count=3, max_retries=3)
        assert task2.can_retry() == False
        log_pass("PublishTask: 状态/重试逻辑")
    except AssertionError as e:
        log_fail("PublishTask", str(e))

    # PublishResult
    try:
        r = PublishResult(task_id="t1", platform=Platform.FANQIE,
                          chapter_title="C", status=TaskStatus.SUCCESS)
        assert r.status == TaskStatus.SUCCESS, f"Expected SUCCESS, got {r.status}"
        log_pass("PublishResult: 构造")
    except AssertionError as e:
        log_fail("PublishResult", str(e))

    # PublishQueueStats
    try:
        tasks = [
            PublishTask(id="1", platform=Platform.FANQIE, novel=NovelInfo(title="T"),
                        chapter=Chapter(title="C", content=""), status=TaskStatus.SUCCESS),
            PublishTask(id="2", platform=Platform.FANQIE, novel=NovelInfo(title="T"),
                        chapter=Chapter(title="C", content=""), status=TaskStatus.PENDING),
            PublishTask(id="3", platform=Platform.FANQIE, novel=NovelInfo(title="T"),
                        chapter=Chapter(title="C", content=""), status=TaskStatus.FAILED),
            PublishTask(id="4", platform=Platform.FANQIE, novel=NovelInfo(title="T"),
                        chapter=Chapter(title="C", content=""), status=TaskStatus.PUBLISHING),
        ]
        stats = PublishQueueStats.from_tasks(tasks)
        assert stats.total == 4
        assert stats.success == 1
        assert stats.pending == 1
        assert stats.failed == 1
        assert stats.publishing == 1
        log_pass("PublishQueueStats: 统计计算")
    except AssertionError as e:
        log_fail("PublishQueueStats", str(e))

    # Chapter scheduled_time
    try:
        ch = Chapter(title="T", content="C",
                     scheduled_time=datetime(2026, 6, 1, 18, 0))
        d = ch.to_dict()
        assert "scheduled_time" in d
        log_pass("Chapter: scheduled_time 序列化")
    except AssertionError as e:
        log_fail("Chapter: scheduled_time", str(e))


def test_l1_browser():
    """模拟浏览器驱动"""
    print("\n--- SimulatedBrowser ---")
    import asyncio
    from publish.browser import SimulatedBrowser, create_browser

    async def run():
        b = SimulatedBrowser()
        await b.launch()
        r = await b.navigate("https://fanqienovel.com/main/writer/")
        assert r.success
        assert "fanqienovel" in r.data["url"]

        await b.set_cookies([{"name": "sid", "value": "abc"}])
        c = await b.get_cookies()
        assert c[0]["value"] == "abc"

        assert (await b.click("button.x")).success
        assert (await b.fill("input.x", "test")).data.get("simulated")

        text = await b.get_text(".title")
        assert text == "[simulated text]"

        found = await b.wait_for_selector(".any", timeout=0.5)
        assert found

        await b.close()

        # Factory
        sb = create_browser(use_simulation=True)
        assert isinstance(sb, SimulatedBrowser)

    asyncio.run(run())
    log_pass("SimulatedBrowser 全流程")


# ================================================================
# L2: 组件测试
# ================================================================

def test_l2_cookie_manager():
    """CookieManager 组件"""
    print("\n" + "=" * 50)
    print("L2: 组件测试 - CookieManager")
    print("=" * 50)

    import tempfile
    tmpdir = tempfile.mkdtemp()
    from publish.cookie_manager import CookieManager
    from publish.models import Platform

    mgr = CookieManager(tmpdir)

    # Save & Load
    try:
        mgr.save(Platform.FANQIE, [{"name": "sid", "value": "abc"}],
                 user_agent="Mozilla")
        jar = mgr.load(Platform.FANQIE)
        assert jar is not None
        assert jar.cookies[0]["value"] == "abc"
        assert jar.user_agent == "Mozilla"
        log_pass("保存/加载")
    except Exception as e:
        log_fail("保存/加载", str(e))

    # Load nonexistent
    try:
        assert mgr.load(Platform.QIDIAN) is None
        log_pass("加载不存在的平台 → None")
    except Exception as e:
        log_fail("加载不存在的平台", str(e))

    # Is valid
    try:
        assert mgr.is_valid(Platform.FANQIE) == True
        assert mgr.is_valid(Platform.QIDIAN) == False
        log_pass("有效性检测")
    except Exception as e:
        log_fail("有效性检测", str(e))

    # Multi-platform independence
    try:
        mgr.save(Platform.FANQIE, [{"name": "f", "value": "1"}])
        mgr.save(Platform.QIDIAN, [{"name": "q", "value": "2"}])
        assert mgr.load(Platform.FANQIE).cookies[0]["value"] == "1"
        assert mgr.load(Platform.QIDIAN).cookies[0]["value"] == "2"
        log_pass("多平台独立")
    except Exception as e:
        log_fail("多平台独立", str(e))

    # List platforms
    try:
        platforms = mgr.list_platforms()
        assert len(platforms) == 2
        assert Platform.FANQIE in platforms
        assert Platform.QIDIAN in platforms
        log_pass("平台列表")
    except Exception as e:
        log_fail("平台列表", str(e))

    # Delete
    try:
        assert mgr.delete(Platform.QIDIAN) == True
        assert mgr.load(Platform.QIDIAN) is None
        assert mgr.delete(Platform.QIDIAN) == False
        log_pass("删除")
    except Exception as e:
        log_fail("删除", str(e))

    # Clear all
    try:
        count = mgr.clear_all()
        assert count >= 1
        assert len(mgr.list_platforms()) == 0
        log_pass("清空全部")
    except Exception as e:
        log_fail("清空全部", str(e))

    # Encryption
    try:
        import json, os
        mgr.save(Platform.FANQIE, [{"name": "secret", "value": "my_token"}])
        cookie_dir = Path(tmpdir) / ".cookies"
        for f in cookie_dir.glob("*.encrypted"):
            raw = f.read_text()
            assert "secret" not in raw
            assert "my_token" not in raw
        log_pass("加密：无明文 Cookie")
    except Exception as e:
        log_fail("加密", str(e))


def test_l2_scheduler():
    """PublishScheduler 组件"""
    print("\n--- PublishScheduler ---")
    import tempfile
    import json
    from datetime import datetime, timedelta, date
    from publish.scheduler import PublishScheduler
    from publish.models import NovelInfo, Chapter, Platform, TaskStatus

    novel = NovelInfo(title="测试小说", platform=Platform.FANQIE)

    def make_sched():
        return PublishScheduler(tempfile.mkdtemp())

    # Add & Get
    try:
        s = make_sched()
        t = s.add_task(novel, Chapter(title="第1章", content="内容1"))
        assert t.id is not None
        assert t.status == TaskStatus.PENDING
        t2 = s.get_task(t.id)
        assert t2.chapter.title == "第1章"
        log_pass("添加/查询任务")
    except Exception as e:
        log_fail("添加/查询任务", str(e))

    # Cancel
    try:
        s = make_sched()
        t = s.add_task(novel, Chapter(title="T", content="c"))
        assert s.cancel_task(t.id) == True
        assert s.get_task(t.id).status == TaskStatus.CANCELLED
        assert s.cancel_task("nonexistent") == False
        log_pass("取消任务/不存在")
    except Exception as e:
        log_fail("取消任务", str(e))

    # Cancel publishing
    try:
        s = make_sched()
        t = s.add_task(novel, Chapter(title="T", content="c"))
        t.status = TaskStatus.PUBLISHING
        s._save_task(t)
        assert s.cancel_task(t.id) == True
        assert s.get_task(t.id).status == TaskStatus.CANCELLED
        log_pass("取消发布中的任务")
    except Exception as e:
        log_fail("取消发布中的任务", str(e))

    # Pending list
    try:
        s = make_sched()
        s.add_task(novel, Chapter(title="T1", content="c1"))
        s.add_task(novel, Chapter(title="T2", content="c2"))
        pending = s.get_pending_tasks()
        assert len(pending) == 2
        log_pass("待处理任务列表")
    except Exception as e:
        log_fail("待处理任务列表", str(e))

    # Stats
    try:
        s = make_sched()
        s.add_task(novel, Chapter(title="T", content="c"))
        stats = s.get_stats()
        assert stats.total == 1
        log_pass("队列统计")
    except Exception as e:
        log_fail("队列统计", str(e))

    # Batch add
    try:
        s = make_sched()
        chapters = [Chapter(title=f"第{i}章", content=f"c{i}") for i in range(3)]
        tasks = s.add_batch(novel, chapters, interval_minutes=30)
        assert len(tasks) == 3
        log_pass("批量添加")
    except Exception as e:
        log_fail("批量添加", str(e))

    # Persistence (SQLite)
    try:
        persist_dir = tempfile.mkdtemp()
        s1 = PublishScheduler(persist_dir)
        t = s1.add_task(novel, Chapter(title="持久化测试", content="重启后恢复"))
        s2 = PublishScheduler(persist_dir)
        t2 = s2.get_task(t.id)
        assert t2 is not None
        assert t2.chapter.title == "持久化测试"
        log_pass("SQLite 持久化")
    except Exception as e:
        log_fail("SQLite 持久化", str(e))

    # Daily count
    try:
        s = make_sched()
        for i in range(3):
            task = s.add_task(novel, Chapter(title=f"已完成{i}", content="x"))
            task.status = TaskStatus.SUCCESS
            task.published_at = datetime.now().isoformat()
            s._save_task(task)
        count = s.get_daily_count()
        assert count == 3
        log_pass("每日发布统计")
    except Exception as e:
        log_fail("每日发布统计", str(e))

    # Clear tasks
    try:
        s = make_sched()
        t1 = s.add_task(novel, Chapter(title="A", content="a"))
        t1.status = TaskStatus.SUCCESS
        t1.published_at = datetime.now().isoformat()
        s._save_task(t1)
        t2 = s.add_task(novel, Chapter(title="B", content="b"))
        t2.status = TaskStatus.FAILED
        s._save_task(t2)
        cleared = s.clear_tasks()  # 清除已完成/失败的
        assert cleared >= 2
        log_pass("清除任务")
    except Exception as e:
        log_fail("清除任务", str(e))


# ================================================================
# L3: 集成测试
# ================================================================

def test_l3_server_api():
    """Server API 全链路"""
    print("\n" + "=" * 50)
    print("L3: 集成测试 - Server API")
    print("=" * 50)

    import tempfile
    tmpdir = tempfile.mkdtemp()
    from publish.server import (
        init_publish_module, add_publish_task, add_batch_tasks,
        get_task_status, cancel_task, get_queue_stats, list_tasks,
        save_cookies, get_cookies, check_cookie_valid,
        execute_publish_now, clear_tasks, list_tasks,
    )

    init_publish_module(tmpdir)

    # Task API
    try:
        r = add_publish_task("fanqie", "测试小说", "第1章", "正文")
        assert r["status"] == "created", f"Expected created, got {r}"
        tid = r["task_id"]
        r2 = get_task_status(tid)
        assert r2["chapter_title"] == "第1章"
        log_pass("add_publish_task + get_task_status")
    except Exception as e:
        log_fail("add_publish_task", str(e))

    try:
        r3 = cancel_task(tid)
        assert r3["cancelled"] == True
        log_pass("cancel_task")
    except Exception as e:
        log_fail("cancel_task", str(e))

    try:
        stats = get_queue_stats()
        assert stats["total"] >= 1
        log_pass("get_queue_stats")
    except Exception as e:
        log_fail("get_queue_stats", str(e))

    try:
        tasks = list_tasks()
        assert len(tasks) >= 1
        log_pass("list_tasks")
    except Exception as e:
        log_fail("list_tasks", str(e))

    try:
        r = add_batch_tasks("fanqie", "T", [{"title": "A", "content": "a"}])
        assert r["count"] == 1
        log_pass("add_batch_tasks")
    except Exception as e:
        log_fail("add_batch_tasks", str(e))

    # Cookie API
    try:
        r = save_cookies("fanqie", [{"name": "ttwid", "value": "1|abc"}])
        assert r["status"] == "saved"
        r2 = get_cookies("fanqie")
        assert r2["cookie_count"] == 1
        log_pass("save_cookies + get_cookies")
    except Exception as e:
        log_fail("save_cookies", str(e))

    try:
        r = check_cookie_valid("fanqie")
        assert r["valid"] == True
        r2 = check_cookie_valid("qidian")
        assert r2["valid"] == False
        assert r2["detail"] == "cookie_file_not_found"
        log_pass("check_cookie_valid")
    except Exception as e:
        log_fail("check_cookie_valid", str(e))

    try:
        r = get_cookies("qidian")
        assert r is None
        log_pass("get_cookies 不存在的平台 → None")
    except Exception as e:
        log_fail("get_cookies", str(e))

    # Execute API (simulated - no Playwright in sandbox)
    try:
        r = execute_publish_now("fanqie", "T", "测试章", "内容")
        assert r["status"] == "failed"
        assert "Playwright" in r.get("error_message", "")
        log_pass("execute_publish_now (模拟 = Playwright 未安装)")
    except Exception as e:
        log_fail("execute_publish_now", str(e))

    # Clear tasks
    try:
        r = clear_tasks()
        assert r["status"] == "ok"
        log_pass("clear_tasks")
    except Exception as e:
        log_fail("clear_tasks", str(e))


def test_l3_router():
    """FastAPI 路由注册"""
    print("\n--- FastAPI 路由 ---")
    from publish.server import publish_router
    if publish_router is None:
        log_pass("FastAPI 未安装，路由为 None（正常降级）")
        return
    routes = [r.path for r in publish_router.routes]
    expected = ["/api/publish/execute", "/api/publish/tasks",
                "/api/publish/stats", "/api/publish/cookies",
                "/api/publish/debug"]
    for ep in expected:
        if ep in routes:
            log_pass(f"路由 {ep} 已注册")
        else:
            log_fail(f"路由 {ep} 缺失")


# ================================================================
# 主入口
# ================================================================

def main():
    global LEVEL
    import argparse

    parser = argparse.ArgumentParser(description="发布模块一键测试")
    parser.add_argument("--level", type=int, default=3,
                        help="0=编译, 1=单元, 2=组件, 3=全部")
    args = parser.parse_args()
    LEVEL = args.level

    start = time.time()

    # L0: 编译验证（始终执行）
    test_l0_compile()
    test_l0_file_integrity()

    if LEVEL >= 1:
        test_l1_models()
        test_l1_browser()

    if LEVEL >= 2:
        test_l2_cookie_manager()
        test_l2_scheduler()

    if LEVEL >= 3:
        test_l3_server_api()
        test_l3_router()

    # 汇总
    elapsed = time.time() - start
    total = PASS + FAIL
    print("\n" + "=" * 50)
    print(f"📊  测试报告")
    print(f"  运行级别: L{LEVEL}")
    print(f"  总用例:   {total}")
    print(f"  通过:     {PASS} ✅")
    print(f"  失败:     {FAIL} ❌")
    print(f"  耗时:     {elapsed:.1f}s")
    print("=" * 50)

    if ERRORS:
        print("\n失败详情:")
        for name, detail in ERRORS:
            print(f"  ❌ {name}")
            if detail:
                print(f"     {detail[:200]}")

    print()
    return 0 if FAIL == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
    sys.exit(main())
