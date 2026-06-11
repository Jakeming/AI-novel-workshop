"""
test_deconstruct_guiren.py — 用《贵人》前N章测试五层拆解体系。

用法:
  python test_deconstruct_guiren.py [--chapters N] [--mode single|chunked]
  --chapters N: 取前N章（默认5）
  --mode: single=单chunk直接调用, chunked=模拟分块处理
"""
import os, sys, json, argparse, logging, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# 确保路径
_ai_root = os.path.join(os.path.dirname(__file__), "ai_engine")
_project_root = os.path.dirname(__file__)
sys.path.insert(0, _project_root)
sys.path.insert(0, _ai_root)

# 触发 prompt 注册
import tasks.prompts  # noqa: F401

os.environ["LLM_API_KEY"] = "sk-9465dc0350d04939b0e1e8c836cad26a"
os.environ["LLM_BASE_URL"] = "https://api.deepseek.com/v1"
os.environ["LLM_MODEL"] = "deepseek-chat"
os.environ["LLM_JSON_MODE"] = "0"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)


def split_chapters(text: str, max_chapters: int) -> str:
    """从txt文本中提取前N章内容。"""
    import re
    lines = text.split("\n")

    # 找到章节标题行
    chapter_positions = []
    for i, line in enumerate(lines):
        if re.match(r"^第\d+章\s+\S+", line.strip()):
            chapter_positions.append(i)

    if not chapter_positions:
        log.warning("未找到章节标题，返回前50000字符")
        return text[:50000]

    # 取前N章
    end_positions = chapter_positions[1:max_chapters + 1]
    end_positions.append(len(lines))  # 最后一章到文件末尾

    result_lines = lines[:chapter_positions[0]]  # 头部信息（书名、作者等）
    for i in range(min(max_chapters, len(chapter_positions))):
        start = chapter_positions[i]
        end = end_positions[i]
        result_lines.extend(lines[start:end])

    return "\n".join(result_lines)


def validate_result(result: dict) -> dict:
    """验证五层输出完整性（含本书专属内容层）。"""
    required_fields = [
        "core_intent", "skeleton", "content_layer",
        "expression_layer", "opening_analysis",
        "core_setting", "commercial_rhythm", "portable_framework",
    ]
    book_specific_fields = ["plot_outline", "highlight_scenes", "internet_memes", "author_craft_notes"]
    skeleton_sub = ["paragraph_functions", "hook_nodes", "pacing", "portable_structure"]
    content_sub = ["characters", "conflict_design", "satisfaction_nodes", "foreshadowing"]
    expression_sub = ["sentence_patterns", "rhetoric", "key_phrases", "style_adaptation"]

    report = {"passed": True, "issues": [], "stats": {}}

    # 检查顶层字段
    for field in required_fields:
        if field not in result:
            report["issues"].append(f"缺少顶层字段: {field}")
            report["passed"] = False
        elif not result[field]:
            report["issues"].append(f"顶层字段为空: {field}")

    # 检查本书专属内容层（warn，不fail）
    for field in book_specific_fields:
        if field not in result:
            report["issues"].append(f"[WARN] 缺少本书专属字段: {field}")
        elif not result[field]:
            report["issues"].append(f"[WARN] 本书专属字段为空: {field}")

    # 检查parse error
    if result.get("_parse_error"):
        report["issues"].append("JSON解析失败!")
        report["passed"] = False
        report["raw_snippet"] = result.get("raw", "")[:500]
        return report

    # skeleton 子字段
    sk = result.get("skeleton", {})
    for sub in skeleton_sub:
        if sub not in sk:
            report["issues"].append(f"skeleton 缺少: {sub}")

    # content_layer 子字段
    cl = result.get("content_layer", {})
    for sub in content_sub:
        if sub not in cl:
            report["issues"].append(f"content_layer 缺少: {sub}")

    # expression_layer 子字段（仅warn，不fail——synthesis可能不返回所有子字段）
    el = result.get("expression_layer", {})
    for sub in expression_sub:
        if sub not in el:
            report["issues"].append(f"[WARN] expression_layer 缺少: {sub}")

    # 统计（含新字段）
    report["stats"] = {
        "portable_framework_count": len(result.get("portable_framework", [])),
        "characters_count": len(cl.get("characters", [])),
        "hook_nodes_count": len(sk.get("hook_nodes", [])),
        "paragraph_functions_count": len(sk.get("paragraph_functions", [])),
        "key_phrases_count": len(el.get("key_phrases", [])),
        "satisfaction_nodes_count": len(cl.get("satisfaction_nodes", [])),
        "foreshadowing_count": len(cl.get("foreshadowing", [])),
        "core_intent_thesis_len": len(str(result.get("core_intent", {}).get("thesis", ""))),
        "portable_structure_len": len(str(sk.get("portable_structure", ""))),
        # 本书专属内容层统计
        "plot_outline_count": len(result.get("plot_outline", [])),
        "highlight_scenes_count": len(result.get("highlight_scenes", [])),
        "internet_memes_count": len(result.get("internet_memes", [])),
        "author_craft_notes_count": len(result.get("author_craft_notes", [])),
        "character_relationships_count": len(cl.get("character_relationships", [])),
    }

    # 质量检查
    if report["stats"]["portable_framework_count"] < 3:
        report["issues"].append(f"portable_framework仅{report['stats']['portable_framework_count']}条，期望≥3")
    if report["stats"]["characters_count"] < 1:
        report["issues"].append("未识别到任何人物")
    if report["stats"]["hook_nodes_count"] < 1:
        report["issues"].append("未识别到钩子节点")

    if report["passed"] and not report["issues"]:
        report["issues"].append("ALL CHECKS PASSED")

    return report


def main():
    parser = argparse.ArgumentParser(description="测试五层拆解体系")
    parser.add_argument("--chapters", type=int, default=5, help="取前N章")
    parser.add_argument("--mode", choices=["single", "chunked"], default="single")
    parser.add_argument("--chars", type=int, default=0, help="直接取前N字符（优先于--chapters）")
    args = parser.parse_args()

    # 读取文件
    txt_path = r"E:/xiaoshuo/贵人.txt"
    with open(txt_path, "r", encoding="utf-8") as f:
        full_text = f.read()
    log.info("原始文本: %d 字符", len(full_text))

    # 切取文本
    if args.chars > 0:
        chunk_text = full_text[:args.chars]
        log.info("取前 %d 字符", args.chars)
    else:
        chunk_text = split_chapters(full_text, args.chapters)
        log.info("取前 %d 章: %d 字符", args.chapters, len(chunk_text))

    # LLM 调用
    from core.llm import LLM
    from core.chunker import ChunkedProcessor, CHUNK_SIZE

    llm = LLM()

    if args.mode == "single":
        log.info("=== 单chunk模式 ===")
        ctx = {
            "original_text": chunk_text,
            "_chunk_index": 1, "_chunk_total": 1,
            "_chunk_start": 0, "_chunk_end": len(chunk_text),
            "_total_chars": len(chunk_text),
            "_chunk_chars": len(chunk_text),
        }
        result = llm.call("deconstruct", ctx)
    else:
        log.info("=== 分块模式 (chunk_size=%d) ===", CHUNK_SIZE)
        processor = ChunkedProcessor(llm)
        result = processor.process(
            "deconstruct", chunk_text,
            {"original_text": chunk_text},
            synthesis_task="deconstruct_synthesis"
        )

    # 验证
    report = validate_result(result)

    # 输出结果
    print("\n" + "=" * 60)
    print(f"验证结果: {'PASS' if report['passed'] else 'FAIL'}")
    print("=" * 60)
    for issue in report["issues"]:
        print(f"  [OK] {issue}")
        print(f"  [FAIL] {issue}")

    print("\n统计:")
    for k, v in report["stats"].items():
        print(f"  {k}: {v}")

    # 保存完整结果
    out_path = os.path.join(os.path.dirname(__file__), "test_result_guiren.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    log.info("完整结果已保存到: %s", out_path)

    # 打印核心亮点
    ci = result.get("core_intent", {})
    if ci:
        print(f"\n核心立意: {ci.get('thesis', 'N/A')}")
        print(f"核心锚点: {ci.get('anchor', 'N/A')[:100]}")

    pfs = result.get("portable_framework", [])
    if pfs:
        print(f"\n可复用范式 ({len(pfs)}条):")
        for i, pf in enumerate(pfs[:5], 1):
            if isinstance(pf, dict):
                pat = pf.get('pattern', pf.get('范式名称', pf.get('title', '???')))
                desc = pf.get('description', pf.get('描述', ''))[:60]
                print(f"  {i}. [{pat}] {desc}...")
            else:
                print(f"  {i}. {pf}")

    sk = result.get("skeleton", {})
    ps = sk.get("portable_structure", "")
    if ps:
        print(f"\n可复用骨架: {ps[:200]}...")

    chars = result.get("content_layer", {}).get("characters", [])
    if chars:
        print(f"\n人物 ({len(chars)}个):")
        for c in chars:
            if isinstance(c, dict):
                name = c.get("name", c.get("character", "未知"))
                print(f"  - {name} ({c.get('role', '')}): {c.get('motivation', c.get('动机', ''))}")
            else:
                print(f"  - {c}")

    oa = result.get("opening_analysis", {})
    if oa and isinstance(oa, dict):
        hook_type = oa.get("hook_type", oa.get("类型", "N/A"))
        mechanism = oa.get("mechanism", oa.get("机制", ""))
        print(f"\n开篇分析: [{hook_type}] {str(mechanism)[:100]}")
    elif oa:
        print(f"\n开篇分析: {str(oa)[:150]}")

    # ── 本书专属内容层 ─────────────────────────────────────────────
    print("\n" + "─" * 60)
    print("【本书专属内容层】")

    plots = result.get("plot_outline", [])
    if plots:
        print(f"\n情节主线大纲 ({len(plots)}个节点):")
        for po in plots[:8]:
            if isinstance(po, dict):
                print(f"  [{po.get('chapter_hint','')}] {po.get('event','')[:70]}")
            else:
                print(f"  - {str(po)[:70]}")
        if len(plots) > 8:
            print(f"  ... 还有{len(plots)-8}个节点（见JSON）")

    scenes = result.get("highlight_scenes", [])
    if scenes:
        print(f"\n名场面 ({len(scenes)}个):")
        for hs in scenes[:4]:
            if isinstance(hs, dict):
                print(f"  【{hs.get('title','')}】{hs.get('description','')[:60]}...")
                dlg = hs.get("dialogue_sample", "")
                if dlg:
                    print(f"    台词: 「{dlg[:60]}」")
            else:
                print(f"  - {str(hs)[:80]}")

    memes = result.get("internet_memes", [])
    if memes:
        print(f"\n网络梗/标志性语言 ({len(memes)}条):")
        for m in memes[:6]:
            if isinstance(m, dict):
                print(f"  「{m.get('term','')}」({m.get('frequency','')}) {m.get('explanation','')[:50]}")
            else:
                print(f"  - {str(m)[:60]}")

    kps = result.get("expression_layer", {}).get("key_phrases", [])
    if kps:
        print(f"\n金句 ({len(kps)}条):")
        for kp in kps[:6]:
            if isinstance(kp, dict):
                print(f"  「{kp.get('text','')[:60]}」")
            else:
                print(f"  - {str(kp)[:60]}")
        if len(kps) > 6:
            print(f"  ... 还有{len(kps)-6}条（见JSON）")

    notes = result.get("author_craft_notes", [])
    if notes:
        print(f"\n写作技法笔记 ({len(notes)}条):")
        for n in notes[:4]:
            if isinstance(n, dict):
                print(f"  [{n.get('technique','')}] {n.get('takeaway','')[:60]}")
            else:
                print(f"  - {str(n)[:60]}")

    # 返回退出码
    sys.exit(0 if report["passed"] else 1)


if __name__ == "__main__":
    main()
