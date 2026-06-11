"""
models.py — 发布模块数据模型

定义发布相关的所有数据结构：平台、小说、章节、任务、结果等。
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime, timedelta
from enum import Enum
from typing import Optional


# ============================================================
# 平台定义
# ============================================================

class Platform(str, Enum):
    """支持的发布平台"""
    FANQIE = "fanqie"          # 番茄小说 (web)
    QIDIAN = "qidian"          # 起点中文网 (软件)
    QQ_READING = "qqreading"   # QQ阅读 (软件)
    JINJIANG = "jinjiang"      # 晋江文学城 (软件)

    @property
    def display_name(self) -> str:
        names = {
            "fanqie": "番茄小说",
            "qidian": "起点中文网",
            "qqreading": "QQ阅读",
            "jinjiang": "晋江文学城",
        }
        return names.get(self.value, self.value)

    @property
    def publish_type(self) -> str:
        """发布方式: web 或 software"""
        return "web" if self == Platform.FANQIE else "software"


# ============================================================
# Cookie 管理
# ============================================================

@dataclass
class CookieJar:
    """平台 Cookie 数据"""
    platform: Platform
    cookies: list[dict] = field(default_factory=list)
    user_agent: str = ""
    created_at: str = ""
    expires_at: str = ""

    def is_expired(self) -> bool:
        if not self.expires_at:
            return False
        try:
            expiry = datetime.fromisoformat(self.expires_at)
            return datetime.now() > expiry
        except (ValueError, TypeError):
            return False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> CookieJar:
        return cls(
            platform=Platform(data["platform"]),
            cookies=data.get("cookies", []),
            user_agent=data.get("user_agent", ""),
            created_at=data.get("created_at", ""),
            expires_at=data.get("expires_at", ""),
        )


# ============================================================
# 小说与章节
# ============================================================

@dataclass
class AuthorNote:
    """作者有话说"""
    before_content: str = ""   # 章节内容前（PS）
    after_content: str = ""    # 章节内容后（作者有话说）
    tags: list[str] = field(default_factory=list)  # 标签（求票、追读等）

    def is_empty(self) -> bool:
        return not self.before_content and not self.after_content

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Chapter:
    """待发布章节"""
    title: str                 # 章节标题
    content: str               # 章节正文 (纯文本 TXT)
    volume_name: str = ""      # 所属卷名（为空则发布到默认卷）
    author_note: AuthorNote = field(default_factory=AuthorNote)
    order: int = 0             # 章节顺序
    scheduled_time: Optional[datetime] = None  # 定时发布时间

    def to_dict(self) -> dict:
        d = asdict(self)
        if self.scheduled_time:
            d["scheduled_time"] = self.scheduled_time.isoformat()
        return d


@dataclass
class NovelInfo:
    """小说基本信息"""
    title: str
    author: str = ""
    platform: Platform = Platform.FANQIE
    platform_novel_id: str = ""   # 平台侧的小说 ID
    volume_names: list[str] = field(default_factory=list)  # 卷列表

    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================
# 发布任务
# ============================================================

class TaskStatus(str, Enum):
    PENDING = "pending"          # 等待发布
    PUBLISHING = "publishing"    # 发布中
    SUCCESS = "success"          # 发布成功
    FAILED = "failed"            # 发布失败
    SKIPPED = "skipped"          # 跳过（重复等）
    CANCELLED = "cancelled"      # 已取消


@dataclass
class PublishTask:
    """发布任务"""
    id: str                      # 任务 ID
    platform: Platform           # 目标平台
    novel: NovelInfo             # 小说信息
    chapter: Chapter             # 章节内容
    status: TaskStatus = TaskStatus.PENDING
    created_at: str = ""         # ISO timestamp
    scheduled_at: Optional[str] = None  # 定时发布 (ISO timestamp)
    published_at: Optional[str] = None  # 实际发布时间
    error_message: str = ""      # 失败原因
    retry_count: int = 0         # 已重试次数
    max_retries: int = 3         # 最大重试次数

    def can_retry(self) -> bool:
        return self.retry_count < self.max_retries

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PublishResult:
    """发布结果"""
    task_id: str
    platform: Platform
    chapter_title: str
    status: TaskStatus
    platform_url: str = ""       # 平台上的章节链接
    published_at: str = ""
    error_message: str = ""
    elapsed_seconds: float = 0.0

    def to_dict(self) -> dict:
        return asdict(self)


# ============================================================
# 发布队列状态
# ============================================================

@dataclass
class PublishQueueStats:
    """发布队列统计"""
    total: int = 0
    pending: int = 0
    publishing: int = 0
    success: int = 0
    failed: int = 0
    scheduled: int = 0

    @classmethod
    def from_tasks(cls, tasks: list[PublishTask]) -> PublishQueueStats:
        stats = cls()
        stats.total = len(tasks)
        for t in tasks:
            if t.status == TaskStatus.PENDING:
                if t.scheduled_at:
                    stats.scheduled += 1
                else:
                    stats.pending += 1
            elif t.status == TaskStatus.PUBLISHING:
                stats.publishing += 1
            elif t.status == TaskStatus.SUCCESS:
                stats.success += 1
            elif t.status == TaskStatus.FAILED:
                stats.failed += 1
        return stats
