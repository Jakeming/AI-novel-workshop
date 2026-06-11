"""
章节分块策略测试脚本
目标：测试不同"每块N章"配置，评估：
1. 每章是否都有解析输出（核心问题）
2. 各块的 portable_framework 质量
3. LLM 输出字段完整率
4. Token 效率

用法：
  python test_chapter_chunking.py --test-size 30 --n-per-chunk 10
  python test_chapter_chunking.py --test-size 30 --n-per-chunk 15
  python test_chapter_chunking.py --compare   # 自动对比 10/15/20 章/块
"""
import os, sys, json, re, time, argparse, logging, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8', errors='replace')
sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8', errors='replace')

# 路径设置
_ai_root = os.path.join(os.path.dirname(__file__), "ai_engine")
_project_root = os.path.dirname(__file__)
sys.path.insert(0, _project_root)
sys.path.insert(0, _ai_root)

import tasks.prompts  # noqa: F401 — 触发 prompt 注册

os.environ["LLM_API_KEY"] = "sk-9465dc0350d04939b0e1e8c836cad26a"
os.environ["LLM_BASE_URL"] = "https://api.deepseek.com/v1"
os.environ["LLM_MODEL"] = "deepseek-chat"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
log = logging.getLogger("chapter_chunk_test")

# ── 章节解析 ─────────────────────────────────────────────────────────────────

def parse_chapters(text: str) -> list[tuple[str, str]]:
    """返回 [(chapter_title, chapter_content), ...]"""
    parts = re.split(r'(第\d+章[^\n]*\n)', text)
    chap_list = []
    current_title = ""
    current_content = ""
    for part in parts:
        if re.match(r'^第\d+章', part):
            if current_title and current_content:
                chap_list.append((current_title.strip(), current_content))
            current_title = part.rstrip('\n')
            current_content = ""
        else:
            current_content += part
    if current_title and current_content:
        chap_list.append((current_title.strip(), current_content))
    return chap_list


def build_chunks_by_chapter(chapters: list[tuple[str, str]], n_per_chunk: int) -> list[dict]:
    """将章节列表按 n_per_chunk 分块，每块保留章节标题和内容。
    
    返回:
      [{"text": ..., "chapter_range": "第1-10章", "chapter_count": 10, 
        "chapter_titles": [...], "start_idx": 0, "end_idx": 9}]
    """
    chunks = []
    i = 0
    while i < len(chapters):
        batch = chapters[i : i + n_per_chunk]
        # 构建chunk文本：保留每章标题
        text_parts = []
        for title, content in batch:
            text_parts.append(f"{title}\n{content}")
        chunk_text = "\n\n".join(text_parts)
        
        start_title = batch[0][0]
        end_title = batch[-1][0]
        
        # 提取章节号
        start_num = re.search(r'\d+', start_title)
        end_num = re.search(r'\d+', end_title)
        start_n = int(start_num.group()) if start_num else i + 1
        end_n = int(end_num.group()) if end_num else i + n_per_chunk
        
        chunks.append({
            "text": chunk_text,
            "chapter_range": f"第{start_n}-{end_n}章",
            "chapter_count": len(batch),
            "chapter_titles": [t for t, _ in batch],
            "start_idx": i,
            "end_idx": i + len(batch) - 1,
            "chars": len(chunk_text),
        })
        i += n_per_chunk
    return chunks


# ── LLM 调用 ──────────────────────────────────────────────────────────────────

def call_deconstruct_llm(chunk: dict, chunk_idx: int, total_chunks: int) -> dict | None:
    """对单个块调用拆解LLM，返回解析后的JSON"""
    from core.llm import LLM

    llm = LLM()
    
    # 构建context — 与 chunker.py 中保持一致
    ctx = {
        "text": chunk["text"],
        "_chunk_chars": chunk["chars"],
        "_chunk_index": chunk_idx,
        "_total_chunks": total_chunks,
        "_chapter_range": chunk["chapter_range"],
    }
    
    log.info("调用LLM: %s (%d字 / ~%d tokens)",
             chunk["chapter_range"], chunk["chars"], chunk["chars"] // 4)
    
    t0 = time.time()
    try:
        result = llm.call("deconstruct", ctx)
        elapsed = time.time() - t0
        log.info("LLM返回: %.1fs", elapsed)
        
        if not result:
            log.error("LLM返回空响应")
            return None
        
        result["_chunk_range"] = chunk["chapter_range"]
        result["_chunk_idx"] = chunk_idx
        result["_elapsed"] = round(elapsed, 2)
        return result
        
    except Exception as e:
        log.error("LLM调用失败: %s", e)
        return None


# ── 质量评估 ──────────────────────────────────────────────────────────────────

REQUIRED_FIELDS = [
    "core_intent", "skeleton", "content_layer", "expression_layer",
    "opening_analysis", "core_setting", "commercial_rhythm", "portable_framework"
]

def evaluate_chunk_result(result: dict, chunk: dict) -> dict:
    """评估单个chunk的输出质量"""
    if not result:
        return {"status": "FAIL", "score": 0, "issues": ["LLM返回None"]}
    
    issues = []
    score = 0
    total_points = 0
    
    # 1. 必填字段检查（每个2分）
    for field in REQUIRED_FIELDS:
        total_points += 2
        if result.get(field):
            score += 2
        else:
            issues.append(f"缺少字段: {field}")
    
    # 2. portable_framework 数量（最重要）
    pfs = result.get("portable_framework", [])
    total_points += 10
    pf_count = len(pfs) if isinstance(pfs, list) else 0
    if pf_count >= 5:
        score += 10
    elif pf_count >= 3:
        score += 6
        issues.append(f"portable_framework仅{pf_count}条（期望5+）")
    else:
        score += pf_count
        issues.append(f"portable_framework严重不足: {pf_count}条")
    
    # 3. characters 数量
    chars = result.get("content_layer", {}).get("characters", [])
    total_points += 4
    char_count = len(chars) if isinstance(chars, list) else 0
    if char_count >= 2:
        score += 4
    elif char_count >= 1:
        score += 2
        issues.append(f"characters仅{char_count}个")
    else:
        issues.append("characters为空")
    
    # 4. skeleton.hook_nodes 数量
    hooks = result.get("skeleton", {}).get("hook_nodes", [])
    total_points += 4
    hook_count = len(hooks) if isinstance(hooks, list) else 0
    expected_hooks = max(3, chunk["chars"] // 15000)
    if hook_count >= expected_hooks:
        score += 4
    elif hook_count >= 1:
        score += 2
        issues.append(f"hook_nodes仅{hook_count}个（期望{expected_hooks}+）")
    else:
        issues.append("hook_nodes为空")
    
    # 5. core_intent.thesis 非空
    total_points += 4
    thesis = result.get("core_intent", {}).get("thesis", "")
    if thesis and len(thesis) > 10:
        score += 4
    else:
        issues.append("core_intent.thesis 过短或为空")
    
    pct = round(score / total_points * 100) if total_points > 0 else 0
    status = "PASS" if pct >= 70 else ("WARN" if pct >= 50 else "FAIL")
    
    return {
        "status": status,
        "score": score,
        "total_points": total_points,
        "pct": pct,
        "pf_count": pf_count,
        "char_count": char_count,
        "hook_count": hook_count,
        "elapsed": result.get("_elapsed", 0),
        "issues": issues,
    }


def run_test(chapters: list, n_per_chunk: int, max_chunks: int = None) -> dict:
    """执行一次分块策略测试"""
    chunks = build_chunks_by_chapter(chapters, n_per_chunk)
    if max_chunks:
        chunks = chunks[:max_chunks]
    
    log.info("=== 开始测试：每块%d章 / 共%d块（测试前%d块）===",
             n_per_chunk, len(build_chunks_by_chapter(chapters, n_per_chunk)), len(chunks))
    
    results = []
    evaluations = []
    
    for i, chunk in enumerate(chunks):
        log.info("--- 处理第%d/%d块: %s ---", i+1, len(chunks), chunk["chapter_range"])
        result = call_deconstruct_llm(chunk, i, len(chunks))
        
        if result:
            eval_result = evaluate_chunk_result(result, chunk)
            evaluations.append(eval_result)
            results.append(result)
            log.info("  质量评分: %d/%d (%d%%) [%s] | 范式:%d 人物:%d 钩子:%d",
                     eval_result["score"], eval_result["total_points"],
                     eval_result["pct"], eval_result["status"],
                     eval_result["pf_count"], eval_result["char_count"],
                     eval_result["hook_count"])
            if eval_result["issues"]:
                for issue in eval_result["issues"]:
                    log.warning("  [!] %s", issue)
        else:
            evaluations.append({"status": "FAIL", "score": 0, "pct": 0, "issues": ["LLM失败"]})
            log.error("  第%d块失败！", i+1)
    
    # 汇总统计
    pass_cnt = sum(1 for e in evaluations if e["status"] == "PASS")
    warn_cnt = sum(1 for e in evaluations if e["status"] == "WARN")
    fail_cnt = sum(1 for e in evaluations if e["status"] == "FAIL")
    avg_pct = sum(e.get("pct", 0) for e in evaluations) / len(evaluations) if evaluations else 0
    avg_elapsed = sum(e.get("elapsed", 0) for e in evaluations) / len(evaluations) if evaluations else 0
    total_pf = sum(e.get("pf_count", 0) for e in evaluations)
    
    # 每章解析覆盖率（核心指标）
    tested_chapters = sum(c["chapter_count"] for c in chunks)
    covered_chapters = sum(
        chunks[i]["chapter_count"]
        for i, e in enumerate(evaluations)
        if e["status"] in ("PASS", "WARN")
    )
    coverage = round(covered_chapters / tested_chapters * 100) if tested_chapters > 0 else 0
    
    summary = {
        "n_per_chunk": n_per_chunk,
        "chunks_tested": len(chunks),
        "chapters_covered": f"{covered_chapters}/{tested_chapters}章 ({coverage}%)",
        "chapter_coverage_pct": coverage,
        "pass": pass_cnt,
        "warn": warn_cnt,
        "fail": fail_cnt,
        "avg_quality_pct": round(avg_pct),
        "avg_elapsed_s": round(avg_elapsed, 1),
        "total_portable_frameworks": total_pf,
        "avg_pf_per_chunk": round(total_pf / len(chunks), 1) if chunks else 0,
        "chunk_chars_range": f"{min(c['chars'] for c in chunks)}-{max(c['chars'] for c in chunks)}字",
        "evaluations": evaluations,
    }
    
    return summary, results


# ── 对比报告输出 ───────────────────────────────────────────────────────────────

def print_comparison(summaries: list[dict]):
    """输出对比报告"""
    print("\n" + "="*70)
    print("章节分块策略对比报告")
    print("="*70)
    
    header = f"{'策略':^12}{'章节覆盖率':^14}{'平均质量':^10}{'PASS/WARN/FAIL':^16}{'范式/块':^8}{'avg耗时':^8}{'字符/块':^18}"
    print(header)
    print("-"*70)
    
    for s in summaries:
        row = (
            f"{s['n_per_chunk']}章/块".center(12) +
            f"{s['chapters_covered']}".center(14) +
            f"{s['avg_quality_pct']}%".center(10) +
            f"{s['pass']}/{s['warn']}/{s['fail']}".center(16) +
            f"{s['avg_pf_per_chunk']}".center(8) +
            f"{s['avg_elapsed_s']}s".center(8) +
            f"{s['chunk_chars_range']}".center(18)
        )
        print(row)
    
    print("="*70)
    
    # 推荐
    best = max(summaries, key=lambda s: (s["chapter_coverage_pct"], s["avg_quality_pct"], -s["n_per_chunk"]))
    print(f"\n[推荐配置] 每块 {best['n_per_chunk']} 章")
    print(f"  理由: 章节覆盖率{best['chapter_coverage_pct']}% | 平均质量{best['avg_quality_pct']}%")
    print(f"  全书({934}章)预计需要 {-(-934 // best['n_per_chunk'])} 个chunk")
    print()


# ── 主入口 ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="章节分块策略测试")
    parser.add_argument("--test-size", type=int, default=30, help="测试前N章")
    parser.add_argument("--n-per-chunk", type=int, default=0, help="每块N章（单次测试）")
    parser.add_argument("--compare", action="store_true", help="对比多种配置")
    parser.add_argument("--configs", type=str, default="10,20,30", help="对比的章节数配置，逗号分隔")
    args = parser.parse_args()
    
    # 读取文件
    txt_path = r"E:/xiaoshuo/贵人.txt"
    with open(txt_path, "r", encoding="utf-8") as f:
        full_text = f.read()
    
    all_chapters = parse_chapters(full_text)
    log.info("全书章节数: %d | 平均字数: %d",
             len(all_chapters), sum(len(c) for _, c in all_chapters) // len(all_chapters))
    
    # 取测试用的章节
    test_chapters = all_chapters[:args.test_size]
    log.info("本次测试: 前%d章", len(test_chapters))
    
    if args.compare:
        configs = [int(x) for x in args.configs.split(",")]
        all_summaries = []
        all_results = {}
        
        for n in configs:
            max_chunks_per_config = min(3, -(-args.test_size // n))  # 最多3块
            log.info("\n\n### 策略: 每块%d章 (测试%d块) ###", n, max_chunks_per_config)
            summary, results = run_test(test_chapters, n_per_chunk=n, max_chunks=max_chunks_per_config)
            all_summaries.append(summary)
            all_results[f"{n}_per_chunk"] = results
        
        # 输出对比
        print_comparison(all_summaries)
        
        # 保存结果
        out_path = "E:/AI小说/chunk_strategy_comparison.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({
                "summaries": all_summaries,
                "results": all_results,
            }, f, ensure_ascii=False, indent=2)
        log.info("对比结果已保存: %s", out_path)
        
    elif args.n_per_chunk > 0:
        max_chunks = -(-args.test_size // args.n_per_chunk)
        summary, results = run_test(test_chapters, n_per_chunk=args.n_per_chunk, max_chunks=max_chunks)
        
        print(f"\n=== 单策略测试结果: 每块{args.n_per_chunk}章 ===")
        print(f"章节覆盖率: {summary['chapters_covered']}")
        print(f"平均质量: {summary['avg_quality_pct']}%")
        print(f"PASS/WARN/FAIL: {summary['pass']}/{summary['warn']}/{summary['fail']}")
        print(f"范式总数: {summary['total_portable_frameworks']}条")
        
        out_path = f"E:/AI小说/chunk_test_{args.n_per_chunk}per.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump({"summary": summary, "results": results}, f, ensure_ascii=False, indent=2)
        log.info("结果已保存: %s", out_path)
    
    else:
        print("请指定 --n-per-chunk N 或 --compare")
        print("示例:")
        print("  python test_chapter_chunking.py --test-size 30 --n-per-chunk 10")
        print("  python test_chapter_chunking.py --compare --test-size 60 --configs 10,20,30")


if __name__ == "__main__":
    main()
