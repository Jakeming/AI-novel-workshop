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
        _log.info(f"📄 文件内容长度: {len(content)} 字符")

        # 🔍 调试：检查文件开头的1000字符
        _log.info(f"📄 文件开头: {repr(content[:1000])}")

        # ChapterParser._parse 内替换正则
        chapter_starts = list(re.finditer(
            r'[ \t\u3000]*第\s*([0-9一二三四五六七八九十百零]+)\s*章[ \t\u3000]*([^\n【]*?)(?=\s*(?:【|$|\n))',
            content,
            re.MULTILINE
        ))

        _log.info(f"🔍 正则匹配到 {len(chapter_starts)} 个章节标题")

        def _cn_num(s):
            if s.isdigit(): return int(s)
            m = re.match(r"^[零一二三四五六七八九十百]+$", str(s))
            if not m: return 0
            cn = {"零":0,"一":1,"二":2,"三":3,"四":4,"五":5,"六":6,"七":7,"八":8,"九":9,"十":10,"百":100}
            total, tmp = 0, 0
            for ch in str(s):
                v = cn.get(ch, 0)
                if v >= 10: total += tmp * v if tmp else v; tmp = 0
                else: tmp += v
            return total + tmp

        # 解析所有候选章节
        candidates = []
        for i, match in enumerate(chapter_starts):
            raw = match.group(1)
            fc = _cn_num(raw)
            if fc == 0: continue
            title = match.group(2).strip()
            candidates.append((fc, title, match.start(), match.end()))

        # 过滤：计算中位数，只保留偏离 < 100 的章节
        if not candidates:
            return
        nums = sorted([c[0] for c in candidates])
        median = nums[len(nums)//2]
        filtered = [c for c in candidates if abs(c[0] - median) < 100]

        _log.info(f"🔍 过滤后保留 {len(filtered)} 个章节 (中位数={median})")

        # 预计算 ends 列表
        ch_ends = [c[2] for c in filtered]  # match.start() of each chapter
        for idx, (fc, title, start, end) in enumerate(filtered):
            file_chapter = fc

            # 章节正文：从当前章标题后到下个章标题前（或文件结尾）
            ch_start = end  # end of current match
            ch_end = ch_ends[idx + 1] if idx + 1 < len(ch_ends) else len(content)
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
        """分割创作备注和正文

        按优先级依次尝试以下标记：
          1. 【正文】  — 带方括号的标准标记
          2. 正文      — 不带方括号的裸标记（独占一行或行首出现）
          3. 无标记    — 自动检测正文起点（跳过细纲/备注行）
        """
        metadata = []

        # ---- 优先级 1: 【正文】 ----
        m = re.search(r'【正文】', block)
        if m:
            meta_part = block[:m.start()]
            body_text = block[m.end():]
            for line in meta_part.split('\n'):
                s = line.strip()
                if s and not s.startswith('━━━'):
                    metadata.append(s)
            return body_text.strip(), metadata

        # ---- 优先级 2: 裸 "正文"（独占一行，或行首出现） ----
        #    匹配 "正文" 单独成行，或者 "正文" 后紧跟内容
        m = re.search(r'(?:^|\n)\s*正文[　\s]*', block)
        if m:
            meta_part = block[:m.start()]
            body_text = block[m.end():]
            for line in meta_part.split('\n'):
                s = line.strip()
                if s and not s.startswith('━━━'):
                    if any(kw in s for kw in ['核心事件', '冲突阻力', '爽点', '结尾钩子', '细纲']):
                        metadata.append(s)
            return body_text.strip(), metadata

        # ---- 优先级 3: 无标记，自动检测正文起点 ----
        #    跳过标题残留、细纲行、分隔线，找到第一段"正常正文"
        lines = block.split('\n')
        body_start = 0
        skip_keywords = ['核心事件', '冲突阻力', '爽点', '结尾钩子', '细纲', '【细纲】', '【大纲】']

        for i, line in enumerate(lines):
            s = line.strip()
            if not s:
                continue
            if s.startswith('━━━'):
                continue
            # 如果是细纲/备注行，记录并跳过
            if any(kw in s for kw in skip_keywords):
                metadata.append(s)
                continue
            # 到这里说明是第一行正文内容
            body_start = i
            break

        body_text = '\n'.join(lines[body_start:])
        return body_text.strip(), metadata

    def _normalize_body(self, body: str) -> str:
        """规范化正文格式"""
        # 1. 删除 ━━━ 分隔线
        body = re.sub(r'[━\-=]{10,}', '', body)

        # 2. 删除残留的标记符号（【正文】和裸"正文"行）
        body = re.sub(r'【细纲】|【正文】|【大纲】', '', body)
        body = re.sub(r'^\s*正文\s*$', '', body, flags=re.MULTILINE)

        # 3. 删除细纲行（向后兼容）
        body = re.sub(r'^.*?细纲[：:].*$', '', body, flags=re.MULTILINE)

        # 4. 替换破折号
        body = body.replace('——', ' — ')

        # 5. 合并引号内被换行打断的对话
        body = self._merge_quoted_lines(body)

        # 6. 压缩连续空行
        body = re.sub(r'\n{3,}', '\n\n', body)

        # 7. 删除仅由空白组成的行
        body = re.sub(r'^\s+$', '', body, flags=re.MULTILINE)

        return body.strip()

    def _merge_quoted_lines(self, text: str) -> str:
        """合并引号内被换行打断的内容
        
        处理场景:
          1. "内容\n内容" → "内容内容"
          2. "内容\n\n内容" → "内容内容"  
          3. 孤立引号行: \n" → 删除
          4. 中文引号「」和英文引号 ""
        """
        # 策略1: 处理成对引号内的换行（支持多行）
        # 匹配模式：开引号 + 内容(含换行) + 闭引号
        for quote_pair in [('"', '"'), ('"', '"'), ('「', '」'), ('『', '』')]:
            open_q, close_q = quote_pair
            
            # 转义特殊字符用于正则
            open_esc = re.escape(open_q)
            close_esc = re.escape(close_q)
            
            # 匹配开引号到闭引号之间的所有换行并删除
            # 使用 DOTALL 让 . 匹配换行符
            pattern = f'{open_esc}([^{open_esc}{close_esc}]*?){close_esc}'
            
            def replace_newlines(match):
                content = match.group(1)
                # 删除内容中的所有换行符（包括 \r\n 和 \n）
                cleaned = re.sub(r'\r?\n\s*', '', content)
                return f'{open_q}{cleaned}{close_q}'
            
            text = re.sub(pattern, replace_newlines, text, flags=re.DOTALL)
        
        # 策略2: 处理孤立的引号行（只有引号+空白+换行）
        # 例如: \n"  或  \n「  这样的孤立引号
        text = re.sub(r'^\s*[""「『]\s*$', '', text, flags=re.MULTILINE)
        
        # 策略3: 处理引号后紧跟换行的情况（如果下一行不是闭合引号）
        # 这种情况通常是排版错误，删除多余换行
        for quote in ['"', '"', '「', '』']:
            # 如果引号后面是换行，且下一行开头不是文字，则删除换行
            text = re.sub(
                f'({re.escape(quote)})\r?\n(\s*$)',
                r'\1',
                text,
                flags=re.MULTILINE
            )
        
        return text

    def _process_line(self, line: str) -> str:
        """处理单行文本的格式"""
        # 已经是正确格式的行，保持原样
        return line

    def apply_offset(self, offset: int):
        """对解析后的所有章节应用章号偏移"""
        for ch in self.chapters:
            ch.upload_chapter = ch.file_chapter + offset
            ch.raw_title = f"第{ch.upload_chapter}章 {ch.title}"

    def get_upload_list(self, limit=None):
        if limit is None:
            return self.chapters  # 返回全部
        return self.chapters[:limit]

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
                    chapter_title=ch.title,
                    chapter_content=ch.body,
                )
                return {
                    "chapter": ch.upload_chapter,
                    "title": ch.title,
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
