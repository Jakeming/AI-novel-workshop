"""
tests/test_cookie_manager.py — Cookie 管理器测试
"""
import json
import os
import pytest
import tempfile
from pathlib import Path

from publish.models import CookieJar, Platform
from publish.cookie_manager import CookieManager


@pytest.fixture
def cookie_dir():
    with tempfile.TemporaryDirectory() as tmp:
        yield tmp


class TestCookieManager:
    def test_save_and_load(self, cookie_dir):
        mgr = CookieManager(cookie_dir)
        cookies = [{"name": "session_id", "value": "abc123"}]
        mgr.save(Platform.FANQIE, cookies, user_agent="Mozilla/5.0")

        jar = mgr.load(Platform.FANQIE)
        assert jar is not None
        assert jar.platform == Platform.FANQIE
        assert len(jar.cookies) == 1
        assert jar.cookies[0]["value"] == "abc123"
        assert jar.user_agent == "Mozilla/5.0"

    def test_load_nonexistent(self, cookie_dir):
        mgr = CookieManager(cookie_dir)
        jar = mgr.load(Platform.QIDIAN)
        assert jar is None

    def test_delete(self, cookie_dir):
        mgr = CookieManager(cookie_dir)
        mgr.save(Platform.FANQIE, [{"name": "x", "value": "y"}])

        assert mgr.load(Platform.FANQIE) is not None
        assert mgr.delete(Platform.FANQIE) is True
        assert mgr.load(Platform.FANQIE) is None

    def test_delete_nonexistent(self, cookie_dir):
        mgr = CookieManager(cookie_dir)
        assert mgr.delete(Platform.QIDIAN) is False

    def test_is_valid(self, cookie_dir):
        mgr = CookieManager(cookie_dir)
        # 未保存时 invalid
        assert mgr.is_valid(Platform.FANQIE) is False

        # 保存后（无过期时间）valid
        mgr.save(Platform.FANQIE, [{"name": "x", "value": "y"}])
        assert mgr.is_valid(Platform.FANQIE) is True

    def test_list_platforms(self, cookie_dir):
        mgr = CookieManager(cookie_dir)
        assert mgr.list_platforms() == []

        mgr.save(Platform.FANQIE, [{"name": "x", "value": "y"}])
        mgr.save(Platform.QIDIAN, [{"name": "x", "value": "y"}])

        platforms = mgr.list_platforms()
        assert len(platforms) == 2
        assert Platform.FANQIE in platforms
        assert Platform.QIDIAN in platforms

    def test_clear_all(self, cookie_dir):
        mgr = CookieManager(cookie_dir)
        mgr.save(Platform.FANQIE, [{"name": "x", "value": "y"}])
        mgr.save(Platform.QIDIAN, [{"name": "x", "value": "y"}])

        count = mgr.clear_all()
        assert count == 2
        assert mgr.list_platforms() == []

    def test_encryption_integrity(self, cookie_dir):
        """验证加密存储的内容无法直接明文读取"""
        mgr = CookieManager(cookie_dir)
        mgr.save(Platform.FANQIE, [{"name": "token", "value": "secret123"}])

        # 直接读取加密文件，不应包含明文
        cookie_files = list(Path(cookie_dir).rglob("*.encrypted"))
        assert len(cookie_files) == 1

        raw = cookie_files[0].read_text()
        assert "secret123" not in raw
        assert "token" not in raw

    def test_multi_platform_independence(self, cookie_dir):
        """多平台 Cookie 互不影响"""
        mgr = CookieManager(cookie_dir)
        mgr.save(Platform.FANQIE, [{"name": "fanqie_token", "value": "f_val"}])
        mgr.save(Platform.QIDIAN, [{"name": "qidian_token", "value": "q_val"}])

        fanqie_jar = mgr.load(Platform.FANQIE)
        assert fanqie_jar.cookies[0]["name"] == "fanqie_token"

        qidian_jar = mgr.load(Platform.QIDIAN)
        assert qidian_jar.cookies[0]["name"] == "qidian_token"
