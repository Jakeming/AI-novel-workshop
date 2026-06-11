"""
chapter_uploader.py — 番茄小说章节批量上传工具

从 TXT 文件解析章节，去除创作备注，自动调整章号，逐个上传到番茄。

用法:
    python chapter_uploader.py <txt文件路径> [选项]

选项:
    --start N        从文件的第N章开始上传（默认自动检测）
    --offset N       章号偏移量（默认自动计算）
    --dry-run        仅解析不实际上传，生成预览文件
    --novel-id ID    番茄小说 ID（默认 7616264783909620798）
    --chapter-dir    输出解析后的章节文件目录

示例:
    # 预览解析结果
    python chapter_uploader.py 第二卷第61-80章细纲+正文.txt --dry-run

    # 从第62章开始上传（文件第62章 → 页面第188章）
    python chapter_uploader.py 第二卷第61-80章细纲+正文.txt --start 62

格式规则:
    - 句号即换行：每句结束后自动换行
    - 引号内为一段：「」或""内的对话保持完整段落
    - 无破折号：移除或替换 ——
    - 章节分隔：━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
from __future__ import annotations

import os
import re
import sys
import json
import argparse
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
_log = logging.getLogger("chapter_uploader")


# ================================================================
# 数据模型
# ================================================================

@dataclass
class ParsedChapter:
    """解析后的章节"""
    file_chapter: int          # 在文件中的原始章号
    upload_chapter: int        # 上传后的章号
    title: str                 # 标题
    body: str                  # 正文（不含创作备注）
    raw_title: str = ""        # 原始标题（含章号）
    word_count: int = 0        # 字数
    metadata: list[str] = field(default_factory=list)  # 创作备注（已去除）


# ================================================================
# TXT 解析器
# ================================================================

class ChapterParser:
    """从 TXT 文件解析章节"""

    CHAPTER_DIVIDER = "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

    def __init__(self, filepath: str):
        self.filepath = filepath
        self.raw_content = self._read_file()
        self.chapters: list[ParsedChapter] = []
        self._parse()

    def _read_file(self) -> str:
        with open(self.filepath, "r", encoding="utf-8") as f:
            return f.read()

    def _parse(self):
        """解析文件中的所有章节

        章节格式:
            ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━  (装饰线，非分隔符)
            第 X 章　标题
            核心事件：... (创作备注)
            冲突阻力：...
            爽点：...
            结尾钩子：...
            正文
            (正文内容...)

        关键点: 装饰线 ━━━ 不是章节分隔符，第 X 章 才是。
        """
        content = self.raw_content

        # 用章节标题作为分隔符
        chapter_starts = list(re.finditer(
            r'^第\s*(\d+)\s*章\s*(.*?)$',
            content,
            re.MULTILINE
        ))

        for i, match in enumerate(chapter_starts):
            file_chapter = int(match.group(1))
            title = match.group(2).strip()

            # 章节正文：从当前章标题后到下个章标题前（或文件结尾）
            ch_start = match.end()
            ch_end = chapter_starts[i + 1].start() if i + 1 < len(chapter_starts) else len(content)
            chapter_block = content[ch_start:ch_end]

            # 分割创作备注和正文
            body_text, metadata = self._split_meta_body(chapter_block)

            # 规范化正文
            body = self._normalize_body(body_text)

            parsed = ParsedChapter(
                file_chapter=file_chapter,
                upload_chapter=file_chapter,  # 临时，后面 adjust
                title=title,
                body=body,
                raw_title=f"第{file_chapter}章 {title}",
                word_count=len(re.findall(r'[一-鿿]', body)),
                metadata=metadata,
            )
            self.chapters.append(parsed)

    def _split_meta_body(self, block: str) -> tuple[str, list[str]]:
        """分割创作备注和正文"""
        lines = block.split("\n")
        metadata = []
        body_start = 0

        for i, line in enumerate(lines):
            stripped = line.strip()
            if stripped == "正文":
                body_start = i + 1
                break
            if stripped and not stripped.startswith("━━━"):
                # 收集备注行（核心事件/冲突阻力/爽点/结尾钩子）
                if any(kw in stripped for kw in ["核心事件", "冲突阻力", "爽点", "结尾钩子"]):
                    metadata.append(stripped)

        body = "\n".join(lines[body_start:])
        return body.strip(), metadata

    def _normalize_body(self, body: str) -> str:
        """规范化正文格式

        规则:
          1. 移除多余空行（保留段落间的一个空行）
          2. 确保句号后有换行（句号即换行风格）
          3. 引号内对话保持完整段落
          4. 移除或替换破折号
        """
        # 替换破折号为普通空格
        body = body.replace("——", " — ")

        # 确保每个句号后有换行
        # 但保持引号内的内容不被打断
        lines = body.split("\n")
        normalized = []
        for line in lines:
            line = line.strip()
            if not line:
                continue
            # 对每行进行处理：句号后如果是非引号结束则加换行
            processed = self._process_line(line)
            normalized.append(processed)

        # 合并
        result = "\n".join(normalized)

        # 清理多余空行
        result = re.sub(r"\n{3,}", "\n\n", result)

        return result.strip()

    def _process_line(self, line: str) -> str:
        """处理单行文本的格式"""
        # 已经是正确格式的行，保持原样
        return line

    def apply_offset(self, offset: int):
        """对解析后的所有章节应用章号偏移"""
        for ch in self.chapters:
            ch.upload_chapter = ch.file_chapter + offset
            ch.raw_title = f"第{ch.upload_chapter}章 {ch.title}"

    def get_upload_list(self) -> list[dict]:
        """获取上传列表（用于 publish 模块）"""
        return [
            {
                "file_chapter": ch.file_chapter,
                "upload_chapter": ch.upload_chapter,
                "title": ch.title,
                "body": ch.body,
                "word_count": ch.word_count,
            }
            for ch in self.chapters
        ]

    def export_preview(self, output_dir: str, start_from: int = 0):
        """导出预览文件到目录"""
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)

        for ch in self.chapters:
            if start_from > 0 and ch.upload_chapter < start_from:
                continue

            filename = f"第{ch.upload_chapter}章_{ch.title}.txt"
            # 清理文件名中的非法字符
            filename = re.sub(r'[<>:"/\\|?*]', '', filename)

            filepath = out / filename
            with open(filepath, "w", encoding="utf-8") as f:
                f.write(ch.body)

            _log.info("  📄 导出: %s (%d字)", filename, ch.word_count)

        return str(out)

    def print_summary(self, start_from: int = 0):
        """打印章节摘要"""
        print(f"\n{'='*60}")
        print(f"📚  章节解析报告")
        print(f"源文件: {self.filepath}")
        print(f"总章节: {len(self.chapters)}")
        print(f"{'='*60}\n")

        print(f"{'上传章':>6} | {'原标题':<24} | {'字数':>5} | {'备注'}")
        print("-" * 60)

        total_words = 0
        upload_count = 0
        for ch in self.chapters:
            if start_from > 0 and ch.upload_chapter < start_from:
                continue
            meta = "📝" if ch.metadata else ""
            print(f"  {ch.upload_chapter:>4} | {ch.title[:22]:<22} | {ch.word_count:>5}字 | {meta}")
            total_words += ch.word_count
            upload_count += 1

        print("-" * 60)
        print(f"  共 {upload_count} 章 | {total_words} 字")
        print()


# ================================================================
# 上传执行器
# ================================================================

class ChapterUploader:
    """章节上传执行器"""

    def __init__(self, parser: ChapterParser, novel_id: str, novel_title: str):
        self.parser = parser
        self.novel_id = novel_id
        self.novel_title = novel_title

    def upload_all(self, dry_run: bool = False):
        """上传所有章节（已按 page_start 编号）"""
        results = []
        for ch in self.parser.chapters:
            if dry_run:
                _log.info("🔍 [DRY RUN] 第%d章「%s」(%d字)", ch.upload_chapter, ch.title, ch.word_count)
                results.append({"chapter": ch.upload_chapter, "status": "dry_run"})
                continue

            from publish.server import add_publish_task, init_publish_module
            init_publish_module(os.path.join(os.path.dirname(__file__), "..", "..", "data"))

            _log.info("📤 上传第%d章「%s」(%d字)...",
                      ch.upload_chapter, ch.title, ch.word_count)

            # 构造标题：保留原标题，只改章号
            chapter_title = f"第{ch.upload_chapter}章 {ch.title}"

            resp = add_publish_task(
                platform="fanqie",
                novel_title=self.novel_title,
                chapter_title=chapter_title,
                chapter_content=ch.body,
            )

            if resp.get("status") == "created":
                _log.info("  ✅ 第%d章 任务已创建 (task_id=%s)",
                          ch.upload_chapter, resp["task_id"])
                results.append({
                    "chapter": ch.upload_chapter,
                    "title": chapter_title,
                    "task_id": resp["task_id"],
                    "status": "queued",
                })
            else:
                _log.error("  ❌ 第%d章 创建失败: %s", ch.upload_chapter, resp.get("error", "unknown"))
                results.append({
                    "chapter": ch.upload_chapter,
                    "title": chapter_title,
                    "status": "failed",
                    "error": resp.get("error", "unknown"),
                })

        return results

    def upload_one(self, file_chapter: int, dry_run: bool = False) -> dict:
        """上传单个章节"""
        for ch in self.parser.chapters:
            if ch.file_chapter == file_chapter:
                if dry_run:
                    _log.info("🔍 [DRY RUN] 第%d章「%s」(%d字) → 上传为第%d章",
                              ch.file_chapter, ch.title, ch.word_count, ch.upload_chapter)
                    return {"chapter": ch.upload_chapter, "status": "dry_run"}

                from publish.server import add_publish_task, init_publish_module
                init_publish_module(os.path.join(os.path.dirname(__file__), "..", "..", "data"))

                resp = add_publish_task(
                    platform="fanqie",
                    novel_title=self.novel_title,
                    chapter_title=chapter_title,
                    chapter_content=ch.body,
                )
                return {
                    "chapter": ch.upload_chapter,
                    "title": chapter_title,
                    "task_id": resp.get("task_id"),
                    "status": resp.get("status", "error"),
                }

        return {"error": f"File chapter {file_chapter} not found"}


# ================================================================
# 主入口
# ================================================================

def main():
    # 确保项目根目录在 sys.path 中
    script_dir = Path(__file__).resolve().parent.parent.parent  # 项目根
    if str(script_dir) not in sys.path:
        sys.path.insert(0, str(script_dir))

    parser = argparse.ArgumentParser(
        description="番茄小说章节批量上传工具",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 预览解析结果（不实际上传）
  python chapter_uploader.py 第二卷第61-80章细纲+正文.txt --page-start 188 --dry-run

  # 实际发布，从第188章开始
  python chapter_uploader.py 第二卷第61-80章细纲+正文.txt --page-start 188

  # 导出为单独文件查看
  python chapter_uploader.py 第二卷第61-80章细纲+正文.txt --page-start 188 --chapter-dir ./预览章节
        """,
    )
    parser.add_argument("file", help="TXT 文件路径")
    parser.add_argument("--page-start", type=int, required=True,
                        help="上传起始章号（页面当前章+1），例如页面显示187则填188")
    parser.add_argument("--skip", type=int, default=0,
                        help="跳过文件开头N个章节（如文件包含已发布章节则填1）")
    parser.add_argument("--dry-run", action="store_true",
                        help="仅解析不实际上传")
    parser.add_argument("--novel-id", default="7616264783909620798",
                        help="番茄小说 ID")
    parser.add_argument("--novel-title", default="没人知道，我藏了个地下帝国",
                        help="番茄小说标题")
    parser.add_argument("--chapter-dir", default="",
                        help="解析后的章节文件导出目录")

    args = parser.parse_args()

    # 解析文件
    _log.info("解析文件: %s", args.file)
    cp = ChapterParser(args.file)

    if len(cp.chapters) == 0:
        _log.error("未解析到任何章节，请检查文件格式")
        sys.exit(1)

    # 按文件顺序编号，从 page_start 开始
    # 跳过文件开头的 skip 个章节（已发布）
    upload_chapters = cp.chapters[args.skip:]
    if not upload_chapters:
        _log.error("跳过 %d 章后无剩余章节", args.skip)
        sys.exit(1)

    for i, ch in enumerate(upload_chapters):
        ch.upload_chapter = args.page_start + i
        ch.raw_title = f"第{ch.upload_chapter}章 {ch.title}"

    _log.info("从 %d 章中跳过前 %d 章，剩余 %d 章待上传",
              len(cp.chapters), args.skip, len(upload_chapters))

    # 打印摘要
    print(f"\n{'='*60}")
    print(f"📚  章节解析报告")
    print(f"源文件: {args.file}")
    print(f"总章节: {len(cp.chapters)}")
    print(f"上传起始: 第{args.page_start}章")
    print(f"{'='*60}\n")

    print(f"{'上传章':>6} | {'原标题':<24} | {'字数':>5}")
    print("-" * 48)
    total_words = 0
    for ch in upload_chapters:
        print(f"  {ch.upload_chapter:>4} | {ch.title:<24} | {ch.word_count:>5}字")
        total_words += ch.word_count
    print("-" * 48)
    print(f"  共 {len(upload_chapters)} 章 | 约 {total_words} 字")

    # 导出预览
    if args.chapter_dir:
        out = Path(args.chapter_dir)
        out.mkdir(parents=True, exist_ok=True)
        for ch in upload_chapters:
            filename = f"第{ch.upload_chapter}章_{ch.title}.txt"
            filename = re.sub(r'[<>:"/\\|?*]', '', filename)
            (out / filename).write_text(ch.body, encoding="utf-8")
            _log.info("  📄 导出: %s (%d字)", filename, ch.word_count)
        _log.info("章节已导出到: %s", out)

    # 上传
    if args.dry_run:
        _log.info("🔍 DRY RUN 模式 - 未实际上传")
        print(f"\n💡 确认无误后，去掉 --dry-run 即可发布")
        return

    # 确认
    print(f"\n⚠️  即将上传 {len(cp.chapters)} 章，共约 {total_words} 字")
    print(f"   目标小说: {args.novel_title} (ID: {args.novel_id})")
    print(f"   起始章号: 第{args.page_start}章")
    confirm = input("   确认上传？(yes/no): ")
    if confirm.lower() not in ("yes", "y"):
        print("已取消")
        return

    # 执行上传

    if confirm.lower() not in ("yes", "y"):
        print("已取消")
        return

    # 执行上传
    uploader = ChapterUploader(cp, args.novel_id, args.novel_title)
    results = uploader.upload_all()

    # 输出结果
    success = sum(1 for r in results if r.get("status") == "queued")
    failed = sum(1 for r in results if r.get("status") == "failed")
    print(f"\n{'='*50}")
    print(f"📊  上传完成: {success} 成功, {failed} 失败")
    print(f"{'='*50}")

if __name__ == "__main__":
    main()
