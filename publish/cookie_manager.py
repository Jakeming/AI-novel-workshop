"""
cookie_manager.py — Cookie persistent management

Encrypted cookie storage for platform login sessions.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Optional

from cryptography.fernet import Fernet

from .models import CookieJar, Platform

_log = logging.getLogger(__name__)

COOKIE_DIR = ".cookies"
KEY_FILE = ".cookie_key"
COOKIE_FILE_TPL = "{platform}_cookies.json.encrypted"


class CookieManager:
    """Encrypted cookie persistence.

    Usage:
        mgr = CookieManager("/path/to/root")
        mgr.save(Platform.FANQIE, cookies=[...], user_agent="...")
        jar = mgr.load(Platform.FANQIE)
    """

    def __init__(self, storage_dir: str | Path):
        self._storage_dir = Path(storage_dir) / COOKIE_DIR
        self._storage_dir.mkdir(parents=True, exist_ok=True)
        self._key = self._load_or_create_key()

    def save(
        self,
        platform: Platform,
        cookies: list[dict],
        user_agent: str = "",
        expires_at: str = "",
    ) -> None:
        jar = CookieJar(
            platform=platform,
            cookies=cookies,
            user_agent=user_agent,
            created_at=_now_iso(),
            expires_at=expires_at,
        )
        encrypted = self._encrypt(jar.to_dict())
        self._cookie_path(platform).write_text(encrypted)
        _log.info("Cookie saved for %s (%d entries)", platform.value, len(cookies))

    def load(self, platform: Platform) -> Optional[CookieJar]:
        path = self._cookie_path(platform)
        if not path.exists():
            return None
        try:
            encrypted = path.read_text()
            data = self._decrypt(encrypted)
            jar = CookieJar.from_dict(data)
            _log.info("Cookie loaded for %s (expires: %s)", platform.value, jar.expires_at)
            return jar
        except Exception as e:
            _log.warning("Failed to load cookie for %s: %s", platform.value, e)
            return None

    def delete(self, platform: Platform) -> bool:
        path = self._cookie_path(platform)
        if path.exists():
            path.unlink()
            return True
        return False

    def list_platforms(self) -> list[Platform]:
        platforms = []
        for f in self._storage_dir.glob("*_cookies.json.encrypted"):
            name = f.name.replace("_cookies.json.encrypted", "")
            try:
                platforms.append(Platform(name))
            except ValueError:
                pass
        return platforms

    def is_valid(self, platform: Platform) -> bool:
        jar = self.load(platform)
        if jar is None:
            return False
        return not jar.is_expired()

    def clear_all(self) -> int:
        count = 0
        for f in self._storage_dir.glob("*.encrypted"):
            f.unlink()
            count += 1
        return count

    def _load_or_create_key(self) -> bytes:
        key_path = self._storage_dir / KEY_FILE
        if key_path.exists():
            return key_path.read_bytes()
        key = Fernet.generate_key()
        key_path.write_bytes(key)
        _log.info("New encryption key created at %s", key_path)
        return key

    def _cookie_path(self, platform: Platform) -> Path:
        return self._storage_dir / COOKIE_FILE_TPL.format(platform=platform.value)

    def _encrypt(self, data: dict) -> str:
        f = Fernet(self._key)
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        return f.encrypt(raw).decode("utf-8")

    def _decrypt(self, encrypted: str) -> dict:
        f = Fernet(self._key)
        raw = f.decrypt(encrypted.encode("utf-8"))
        return json.loads(raw.decode("utf-8"))


def _now_iso() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()
