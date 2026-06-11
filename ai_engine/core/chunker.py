"""
chunker.py — Chunked text processing for long-form deconstruction.

Splits long texts into overlapping segments, processes each through LLM,
and merges results into a coherent whole.

Usage:
    processor = ChunkedProcessor(llm)
    result = processor.process("deep_read", full_text, {"stage": "novice"})
    # → merged dict with emotion_curve/hooks/paragraph_functions

Chapter-aware chunking (recommended for deconstruct):
    chunker = ChapterAwareChunker(chapters_per_chunk=20)
    chunks = chunker.split(full_text)
    # Each chunk aligns to chapter boundaries, default 20 chapters per chunk.
    # Test results (《贵人》 934章):
    #   10章/块 → 94块 ~28min | 8.0范式/块 | 描述23字
    #   20章/块 → 47块 ~13min | 8.7范式/块 | 描述18字  ← RECOMMENDED
    #   30章/块 → 32块 ~10min | 8.0范式/块 | 描述27字
"""
import re
import logging

_log = logging.getLogger(__name__)

# Default chunk size (chars). Start at 10万 for MVP testing.
CHUNK_SIZE = 100_000
# Overlap between consecutive chunks to preserve context continuity
CHUNK_OVERLAP = 2_000

# Chapter-aware chunking: recommended 20 chapters per chunk for deconstruct task
# (balanced between quality 8.7 patterns/chunk and efficiency 47 total chunks)
CHAPTERS_PER_CHUNK = 20

# Chapter header pattern (matches 第N章 / 第N卷 style headers)
_CHAPTER_PATTERN = re.compile(r'^第\d+[章卷节回]\S*', re.MULTILINE)


class TextChunker:
    """Split long text into overlapping segments with position metadata."""

    def __init__(self, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP):
        self.chunk_size = chunk_size
        self.overlap = overlap

    def split(self, text: str) -> list[dict]:
        """Split text into N chunks.

        Returns list of dicts:
            {text, start, end, index, total}
            text  — the chunk content
            start — char offset in the original text
            end   — end offset (exclusive)
            index — 0-based chunk number
            total — total chars of original text
        """
        if not text:
            return []
        chunks = []
        pos = 0
        total = len(text)
        step = self.chunk_size - self.overlap
        if step <= 0:
            step = self.chunk_size  # overlap >= chunk_size → no overlap
        while pos < total:
            end = min(pos + self.chunk_size, total)
            chunks.append({
                "text": text[pos:end],
                "start": pos,
                "end": end,
                "index": len(chunks),
                "total": total,
            })
            if end == total:
                break
            pos += step
        return chunks


class ChapterAwareChunker:
    """Split text by chapter boundaries instead of raw character count.

    Aligns chunk boundaries to chapter headers (第N章), ensuring each chunk
    contains complete chapters. This is preferred for deconstruct tasks because:
    - Each chunk maps to a clean narrative arc (e.g. 第1-20章)
    - Avoids cutting mid-chapter which confuses pacing analysis
    - 20 chapters/chunk is the recommended default (see module docstring)

    Falls back to TextChunker if no chapter headers are detected.
    """

    def __init__(self, chapters_per_chunk: int = CHAPTERS_PER_CHUNK):
        self.chapters_per_chunk = chapters_per_chunk

    def _parse_chapters(self, text: str) -> list[tuple[str, int, int]]:
        """Return list of (title, start_offset, end_offset) tuples."""
        matches = list(_CHAPTER_PATTERN.finditer(text))
        if not matches:
            return []
        chapters = []
        for i, m in enumerate(matches):
            start = m.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            title = m.group().strip()
            chapters.append((title, start, end))
        return chapters

    def split(self, text: str) -> list[dict]:
        """Split text into chapter-aligned chunks.

        Returns same format as TextChunker.split() with extra fields:
            chapter_range  — e.g. "第1-20章"
            chapter_count  — number of chapters in this chunk
            chapter_titles — list of chapter title strings
        """
        if not text:
            return []

        chapters = self._parse_chapters(text)
        if not chapters:
            _log.warning("No chapter headers found, falling back to TextChunker")
            return TextChunker().split(text)

        total = len(text)
        chunks = []
        n = self.chapters_per_chunk

        for batch_start in range(0, len(chapters), n):
            batch = chapters[batch_start: batch_start + n]
            start_offset = batch[0][1]
            end_offset = batch[-1][2]
            chunk_text = text[start_offset:end_offset]

            # Chapter range label
            first_num = re.search(r'\d+', batch[0][0])
            last_num = re.search(r'\d+', batch[-1][0])
            first_n = first_num.group() if first_num else str(batch_start + 1)
            last_n = last_num.group() if last_num else str(batch_start + len(batch))
            chapter_range = f"第{first_n}-{last_n}章"

            chunks.append({
                "text": chunk_text,
                "start": start_offset,
                "end": end_offset,
                "index": len(chunks),
                "total": total,
                "chapter_range": chapter_range,
                "chapter_count": len(batch),
                "chapter_titles": [t for t, _, _ in batch],
            })

        _log.info(
            "ChapterAwareChunker: %d chapters → %d chunks (%d chap/chunk)",
            len(chapters), len(chunks), n,
        )
        return chunks


class ResultMerger:
    """Merge LLM results from multiple chunks into one coherent output."""

    @staticmethod
    def merge_deep_read(chunks: list[dict], results: list[dict | None]) -> dict:
        """Concatenate deep_read arrays with position offset correction.
        Global fields (story_framework, core_setting, etc.) collect all non-empty values
        for synthesis pass instead of taking first-only."""
        merged = {
            "summary": "",
            "emotion_curve": [],
            "hooks": [],
            "paragraph_functions": [],
            "internet_memes": [],
            "story_framework": "",
            "story_frameworks": [],     # collect all non-empty for synthesis
            "character_arcs": [],
            "core_setting": {},
            "core_settings": [],        # collect all non-empty for synthesis
            "opening_hook": {},
            "opening_hooks": [],        # collect all non-empty for synthesis
            "commercial_rhythm": {},
            "commercial_rhythms": [],   # collect all non-empty for synthesis
        }
        summaries = []
        seen_memes = set()
        seen_chars: dict[str, dict] = {}  # char_name -> merged arc dict
        for chunk, result in zip(chunks, results):
            if not result:
                continue
            offset = chunk["start"]
            if result.get("summary"):
                summaries.append(f"[段{chunk['index']+1}] {result['summary']}")
            for ec in result.get("emotion_curve", []):
                merged["emotion_curve"].append({
                    "position": ec.get("position", 0) + offset,
                    "valence": ec.get("valence", 0),
                    "arousal": ec.get("arousal", 0),
                })
            for h in result.get("hooks", []):
                merged["hooks"].append({
                    "position": h.get("position", 0) + offset,
                    "type": h.get("type", ""),
                    "description": h.get("description", ""),
                })
            for pf in result.get("paragraph_functions", []):
                merged["paragraph_functions"].append({
                    "start": pf.get("start", 0) + offset,
                    "end": pf.get("end", 0) + offset,
                    "function": pf.get("function", ""),
                })
            # Internet memes: deduplicate by term
            for m in result.get("internet_memes", []):
                term = m.get("term", "")
                if term and term not in seen_memes:
                    seen_memes.add(term)
                    merged["internet_memes"].append({
                        "term": term,
                        "position": m.get("position", 0) + offset,
                        "explanation": m.get("explanation", ""),
                        "type": m.get("type", ""),
                    })
            # Story framework: first non-empty wins for display, collect all for synthesis
            fw = result.get("story_framework", "")
            if fw:
                if not merged["story_framework"]:
                    merged["story_framework"] = fw
                merged["story_frameworks"].append(f"[段{chunk['index']+1}] {fw}")
            # Character arcs: merge by character name, concatenate descriptions
            for ca in result.get("character_arcs", []):
                char = ca.get("character", "")
                if not char:
                    continue
                if char in seen_chars:
                    # Append description from this chunk
                    desc = ca.get("description", "")
                    if desc:
                        old_desc = seen_chars[char].get("description", "")
                        if old_desc:
                            seen_chars[char]["description"] = old_desc + "；" + desc
                        else:
                            seen_chars[char]["description"] = desc
                else:
                    seen_chars[char] = dict(ca)
            # Core setting: collect all for synthesis
            cs = result.get("core_setting")
            if cs and isinstance(cs, dict):
                if not merged["core_setting"]:
                    merged["core_setting"] = cs
                merged["core_settings"].append(f"[段{chunk['index']+1}] {cs.get('name','')}: {cs.get('description','')}")
            # Opening hook: collect all for synthesis
            oh = result.get("opening_hook")
            if oh and isinstance(oh, dict):
                if not merged["opening_hook"]:
                    merged["opening_hook"] = oh
                merged["opening_hooks"].append(f"[段{chunk['index']+1}] {oh.get('type','')}: {oh.get('description','')}")
            # Commercial rhythm: collect all for synthesis
            cr = result.get("commercial_rhythm")
            if cr and isinstance(cr, dict):
                if not merged["commercial_rhythm"]:
                    merged["commercial_rhythm"] = cr
                merged["commercial_rhythms"].append(f"[段{chunk['index']+1}] {cr.get('climax_spacing','')} / {cr.get('cliffhanger_density','')}")
        merged["summary"] = "\n\n".join(s for s in summaries if s)
        merged["character_arcs"] = list(seen_chars.values())
        return merged

    @staticmethod
    def merge_deconstruct(chunks: list[dict], results: list[dict | None]) -> dict:
        """Merge five-layer deconstruct results from multiple chunks."""
        merged = {
            "core_intent": {},
            "core_intents": [],         # collect all for synthesis
            "skeleton": {
                "act_breakdown": [],
                "paragraph_functions": [],
                "hook_nodes": [],
                "pacing": {},
                "portable_structure": "",
            },
            "skeletons": [],            # collect all portable_structure for synthesis
            "content_layer": {
                "characters": [],
                "character_relationships": [],
                "conflict_design": {},
                "satisfaction_nodes": [],
                "foreshadowing": [],
            },
            "expression_layer": {
                "sentence_patterns": [],
                "rhetoric": [],
                "key_phrases": [],
                "style_adaptation": "",
            },
            "opening_analysis": {},
            "opening_analyses": [],     # collect all for synthesis
            "core_setting": {},
            "core_settings": [],        # collect all for synthesis
            "commercial_rhythm": {},
            "commercial_rhythms": [],   # collect all for synthesis
            "portable_framework": [],
            # ── 本书专属内容层 (book-specific, non-portable but equally valuable) ──
            "plot_outline": [],         # 情节主线大纲（按顺序累积）
            "highlight_scenes": [],     # 名场面/高光时刻
            "internet_memes": [],       # 网络梗与标志性语言
            "author_craft_notes": [],   # 写作技法笔记
            # backward-compat fields (for fallback/mock data that might use old schema)
            "intent": "",
            "structure": "",
            "portable_logic": [],
            "specific_elements": [],
        }
        seen_patterns = set()
        seen_chars: dict[str, dict] = {}
        seen_phrases = set()
        seen_rhetoric = set()
        seen_sp_patterns = set()
        seen_memes = set()
        seen_scenes = set()
        seen_craft_notes = set()

        for chunk, result in zip(chunks, results):
            if not result:
                continue
            offset = chunk["start"]
            cidx = chunk["index"] + 1

            # ── Core Intent ──────────────────────────────────────────
            ci = result.get("core_intent")
            if ci and isinstance(ci, dict):
                if not merged["core_intent"]:
                    merged["core_intent"] = dict(ci)
                merged["core_intents"].append(
                    f"[段{cidx}] 立意:{ci.get('thesis','')} | 锚点:{ci.get('anchor','')}"
                )
            # backward-compat
            if result.get("intent") and not merged["intent"]:
                merged["intent"] = result["intent"]

            # ── Skeleton ──────────────────────────────────────────────
            sk = result.get("skeleton")
            if sk and isinstance(sk, dict):
                # paragraph_functions: offset-correct
                for pf in sk.get("paragraph_functions", []):
                    merged["skeleton"]["paragraph_functions"].append({
                        "start": pf.get("start", 0) + offset,
                        "end": pf.get("end", 0) + offset,
                        "function": pf.get("function", ""),
                    })
                # hook_nodes: offset-correct
                for h in sk.get("hook_nodes", []):
                    merged["skeleton"]["hook_nodes"].append({
                        "position": h.get("position", 0) + offset,
                        "type": h.get("type", ""),
                        "description": h.get("description", ""),
                        "reuse_logic": h.get("reuse_logic", ""),
                    })
                # act_breakdown: first chunk wins
                if sk.get("act_breakdown") and not merged["skeleton"]["act_breakdown"]:
                    merged["skeleton"]["act_breakdown"] = sk["act_breakdown"]
                # pacing: first wins
                if sk.get("pacing") and not merged["skeleton"]["pacing"]:
                    merged["skeleton"]["pacing"] = sk["pacing"]
                # portable_structure: collect all
                ps = sk.get("portable_structure", "")
                if ps:
                    if not merged["skeleton"]["portable_structure"]:
                        merged["skeleton"]["portable_structure"] = ps
                    merged["skeletons"].append(f"[段{cidx}] {ps}")
            # backward-compat
            if result.get("structure"):
                sep = " | " if merged["structure"] else ""
                merged["structure"] += sep + result["structure"]

            # ── Content Layer ─────────────────────────────────────────
            cl = result.get("content_layer")
            if cl and isinstance(cl, dict):
                # characters: 兼容 LLM 可能返回 dict 的情况
                raw_chars = cl.get("characters", [])
                if isinstance(raw_chars, dict):
                    raw_chars = list(raw_chars.values())
                # characters: merge by name
                for c in raw_chars:
                    name = c.get("name", "")
                    if not name:
                        continue
                    if name in seen_chars:
                        # extend arc/motivation if present
                        old = seen_chars[name]
                        if c.get("motivation") and not old.get("motivation"):
                            old["motivation"] = c["motivation"]
                    else:
                        seen_chars[name] = dict(c)
                # character_relationships: append all (deduplicate by from+to pair)
                seen_rel = set()
                for rel in cl.get("character_relationships", []):
                    rel_key = (rel.get("from", ""), rel.get("to", ""))
                    if rel_key not in seen_rel and rel_key[0]:
                        seen_rel.add(rel_key)
                        merged["content_layer"]["character_relationships"].append(rel)
                # conflict_design: first wins
                if cl.get("conflict_design") and not merged["content_layer"]["conflict_design"]:
                    merged["content_layer"]["conflict_design"] = cl["conflict_design"]
                # satisfaction_nodes: offset and append
                for sn in cl.get("satisfaction_nodes", []):
                    merged["content_layer"]["satisfaction_nodes"].append({
                        "type": sn.get("type", ""),
                        "position": sn.get("position", 0) + offset,
                        "design_logic": sn.get("design_logic", ""),
                    })
                # foreshadowing: append all
                merged["content_layer"]["foreshadowing"].extend(cl.get("foreshadowing", []))
            # backward-compat portable_logic
            for pl in result.get("portable_logic", []):
                if pl not in seen_patterns:
                    seen_patterns.add(pl)
                    merged["portable_logic"].append(pl)
            merged["specific_elements"].extend(result.get("specific_elements", []))

            # ── Expression Layer ───────────────────────────────────────
            el_data = result.get("expression_layer")
            if el_data and isinstance(el_data, dict):
                for sp in el_data.get("sentence_patterns", []):
                    if sp and sp not in seen_sp_patterns:
                        seen_sp_patterns.add(sp)
                        merged["expression_layer"]["sentence_patterns"].append(sp)
                for r in el_data.get("rhetoric", []):
                    key = r.get("device", "")
                    if key and key not in seen_rhetoric:
                        seen_rhetoric.add(key)
                        merged["expression_layer"]["rhetoric"].append(r)
                for kp in el_data.get("key_phrases", []):
                    text = kp.get("text", "")
                    if text and text not in seen_phrases:
                        seen_phrases.add(text)
                        merged["expression_layer"]["key_phrases"].append(kp)
                if el_data.get("style_adaptation") and not merged["expression_layer"]["style_adaptation"]:
                    merged["expression_layer"]["style_adaptation"] = el_data["style_adaptation"]

            # ── Opening Analysis ────────────────────────────────────────
            oa = result.get("opening_analysis")
            if oa and isinstance(oa, dict):
                if not merged["opening_analysis"]:
                    merged["opening_analysis"] = dict(oa)
                merged["opening_analyses"].append(
                    f"[段{cidx}] {oa.get('hook_type','')}：{oa.get('mechanism','')[:60]}"
                )

            # ── Core Setting ────────────────────────────────────────────
            cs = result.get("core_setting")
            if cs and isinstance(cs, dict):
                if not merged["core_setting"]:
                    merged["core_setting"] = dict(cs)
                merged["core_settings"].append(
                    f"[段{cidx}] {cs.get('type','')}·{cs.get('name','')}：{cs.get('core_fantasy','')[:60]}"
                )

            # ── Commercial Rhythm ───────────────────────────────────────
            cr = result.get("commercial_rhythm")
            if cr and isinstance(cr, dict):
                if not merged["commercial_rhythm"]:
                    merged["commercial_rhythm"] = dict(cr)
                merged["commercial_rhythms"].append(
                    f"[段{cidx}] {cr.get('climax_density','')} | {cr.get('emotion_oscillation','')[:40]}"
                )

            # ── Portable Framework ──────────────────────────────────────
            for pf in result.get("portable_framework", []):
                pat = pf.get("pattern", "")
                if pat and pat not in seen_patterns:
                    seen_patterns.add(pat)
                    merged["portable_framework"].append(pf)

            # ── 本书专属内容层：按顺序累积，不去重（每chunk内容不重复）──

            # plot_outline: 带章节提示，按顺序追加
            for po in result.get("plot_outline", []):
                if isinstance(po, dict) and po.get("event"):
                    merged["plot_outline"].append(po)
                elif isinstance(po, str) and po:
                    merged["plot_outline"].append({"chapter_hint": f"段{cidx}", "event": po, "significance": ""})

            # highlight_scenes: 按标题去重
            for hs in result.get("highlight_scenes", []):
                if not isinstance(hs, dict):
                    continue
                title = hs.get("title", "")
                if title and title not in seen_scenes:
                    seen_scenes.add(title)
                    merged["highlight_scenes"].append(hs)

            # internet_memes: 按term去重
            for im in result.get("internet_memes", []):
                if not isinstance(im, dict):
                    continue
                term = im.get("term", "")
                if term and term not in seen_memes:
                    seen_memes.add(term)
                    merged["internet_memes"].append(im)

            # author_craft_notes: 按technique去重
            for cn in result.get("author_craft_notes", []):
                if not isinstance(cn, dict):
                    continue
                tech = cn.get("technique", "")
                if tech and tech not in seen_craft_notes:
                    seen_craft_notes.add(tech)
                    merged["author_craft_notes"].append(cn)

        merged["content_layer"]["characters"] = list(seen_chars.values())
        return merged

    @staticmethod
    def merge_macro_analysis(chunks: list[dict], results: list[dict | None]) -> dict:
        """Merge macro_analysis results from multiple chunks.

        Strategy:
        - positioning / narrative_logic / formula_system / framework_rhythm / worldbuilding:
          first-wins for top-level fields, collect all for synthesis
        - character_system.supporting_characters: deduplicate by name, accumulate
        - growth_stages.stages: accumulate in order (each chunk covers a portion of the book)
        - conflict_system.conflict_tiers: accumulate unique tiers
        """
        merged: dict = {
            "positioning": {},
            "positioning_all": [],
            "narrative_logic": {},
            "narrative_logic_all": [],
            "formula_system": {},
            "formula_system_all": [],
            "framework_rhythm": {},
            "framework_rhythm_all": [],
            "character_system": {
                "protagonist": {},
                "supporting_characters": [],
                "relationship_architecture": {},
                "character_craft": {},
            },
            "opening_system": {},
            "opening_system_all": [],
            "conflict_system": {
                "conflict_tiers": [],
                "conflict_generation": {},
                "conflict_resolution": {},
            },
            "worldbuilding": {},
            "worldbuilding_all": [],
            "growth_stages": {
                "growth_path_type": "",
                "path_rationale": "",
                "stages": [],
                "stage_structure_rule": {},
            },
        }
        seen_char_names: dict[str, dict] = {}
        seen_tier_names: set[str] = set()
        seen_stage_names: set[str] = set()

        for chunk, result in zip(chunks, results):
            if not result:
                continue
            cidx = chunk["index"] + 1

            # positioning: first-wins + collect all
            pos = result.get("positioning")
            if pos and isinstance(pos, dict):
                if not merged["positioning"]:
                    merged["positioning"] = dict(pos)
                merged["positioning_all"].append(f"[段{cidx}] {pos.get('style_definition', {}).get('core_style', '')}")

            # narrative_logic: first-wins + collect all
            nl = result.get("narrative_logic")
            if nl and isinstance(nl, dict):
                if not merged["narrative_logic"]:
                    merged["narrative_logic"] = dict(nl)
                main_line = nl.get("main_line", {})
                if isinstance(main_line, dict):
                    merged["narrative_logic_all"].append(
                        f"[段{cidx}] 主线:{main_line.get('core_drive', '')} | 金规:{main_line.get('golden_rule', '')[:40]}"
                    )

            # formula_system: first-wins + collect all
            fs = result.get("formula_system")
            if fs and isinstance(fs, dict):
                if not merged["formula_system"]:
                    merged["formula_system"] = dict(fs)
                core = fs.get("core_formula", {})
                if isinstance(core, dict):
                    merged["formula_system_all"].append(
                        f"[段{cidx}] {core.get('formula_type', '')} | 变种:{core.get('variant', '')[:40]}"
                    )

            # framework_rhythm: first-wins + collect all
            fr = result.get("framework_rhythm")
            if fr and isinstance(fr, dict):
                if not merged["framework_rhythm"]:
                    merged["framework_rhythm"] = dict(fr)
                rf = fr.get("rhythm_formula", {})
                if isinstance(rf, dict):
                    merged["framework_rhythm_all"].append(
                        f"[段{cidx}] {rf.get('core_pattern', '')[:60]}"
                    )

            # character_system: protagonist first-wins, supporting_characters accumulated
            cs = result.get("character_system")
            if cs and isinstance(cs, dict):
                if cs.get("protagonist") and not merged["character_system"]["protagonist"]:
                    merged["character_system"]["protagonist"] = dict(cs["protagonist"])
                if cs.get("relationship_architecture") and not merged["character_system"]["relationship_architecture"]:
                    merged["character_system"]["relationship_architecture"] = dict(cs["relationship_architecture"])
                if cs.get("character_craft") and not merged["character_system"]["character_craft"]:
                    merged["character_system"]["character_craft"] = dict(cs["character_craft"])
                for char in cs.get("supporting_characters", []):
                    if not isinstance(char, dict):
                        continue
                    name = char.get("name", "")
                    if name and name not in seen_char_names:
                        seen_char_names[name] = dict(char)
                    # merge additional data if same character appears in later chunks
                    elif name and name in seen_char_names:
                        existing = seen_char_names[name]
                        for key in ("function", "template", "category"):
                            if char.get(key) and not existing.get(key):
                                existing[key] = char[key]

            # opening_system: first-wins + collect all
            os_data = result.get("opening_system")
            if os_data and isinstance(os_data, dict):
                if not merged["opening_system"]:
                    merged["opening_system"] = dict(os_data)
                sp = os_data.get("selling_points", {})
                if isinstance(sp, dict):
                    merged["opening_system_all"].append(
                        f"[段{cidx}] 核心卖点:{sp.get('core_unique', '')[:40]}"
                    )

            # conflict_system: conflict_tiers accumulated by tier name
            conf = result.get("conflict_system")
            if conf and isinstance(conf, dict):
                if conf.get("conflict_generation") and not merged["conflict_system"]["conflict_generation"]:
                    merged["conflict_system"]["conflict_generation"] = dict(conf["conflict_generation"])
                if conf.get("conflict_resolution") and not merged["conflict_system"]["conflict_resolution"]:
                    merged["conflict_system"]["conflict_resolution"] = dict(conf["conflict_resolution"])
                for tier in conf.get("conflict_tiers", []):
                    if not isinstance(tier, dict):
                        continue
                    tier_name = tier.get("tier", "")
                    if tier_name and tier_name not in seen_tier_names:
                        seen_tier_names.add(tier_name)
                        merged["conflict_system"]["conflict_tiers"].append(tier)

            # worldbuilding: first-wins + collect all
            wb = result.get("worldbuilding")
            if wb and isinstance(wb, dict):
                if not merged["worldbuilding"]:
                    merged["worldbuilding"] = dict(wb)
                fw = wb.get("framework", {})
                if isinstance(fw, dict):
                    merged["worldbuilding_all"].append(
                        f"[段{cidx}] 等级:{fw.get('level_system', '')[:40]}"
                    )

            # growth_stages: path_type first-wins, stages accumulated by stage name
            gs = result.get("growth_stages")
            if gs and isinstance(gs, dict):
                if gs.get("growth_path_type") and not merged["growth_stages"]["growth_path_type"]:
                    merged["growth_stages"]["growth_path_type"] = gs["growth_path_type"]
                if gs.get("path_rationale") and not merged["growth_stages"]["path_rationale"]:
                    merged["growth_stages"]["path_rationale"] = gs["path_rationale"]
                if gs.get("stage_structure_rule") and not merged["growth_stages"]["stage_structure_rule"]:
                    merged["growth_stages"]["stage_structure_rule"] = dict(gs["stage_structure_rule"])
                for stage in gs.get("stages", []):
                    if not isinstance(stage, dict):
                        continue
                    stage_name = stage.get("stage_name", "")
                    if stage_name and stage_name not in seen_stage_names:
                        seen_stage_names.add(stage_name)
                        merged["growth_stages"]["stages"].append(stage)

        # Finalize accumulated lists
        merged["character_system"]["supporting_characters"] = list(seen_char_names.values())
        return merged

    @staticmethod
    def merge_chapter_deconstruct(chunks: list[dict], results: list[dict | None]) -> dict:
        """Merge chapter_deconstruct results from multiple chunks.

        Each result contains:
          - chapters: list of per-chapter analysis dicts
          - batch_patterns: cross-chapter patterns for this batch

        Strategy:
        - chapters: simply accumulate all chapters in order
        - batch_patterns: collect all batches + build global stats
        """
        merged: dict = {
            "chapters": [],
            "batch_patterns": [],
            "global_stats": {
                "total_chapters": 0,
                "total_chars": 0,
                "rhythm_distribution": {},
                "avg_satisfaction_per_chapter": 0.0,
                "avg_suspense_per_chapter": 0.0,
            },
        }
        total_satisfaction = 0
        total_suspense = 0
        chapter_count = 0
        rhythm_counts: dict[str, int] = {}

        for chunk, result in zip(chunks, results):
            if not result:
                continue
            cidx = chunk["index"] + 1

            # Accumulate per-chapter analyses
            for chap in result.get("chapters", []):
                if not isinstance(chap, dict):
                    continue
                merged["chapters"].append(chap)
                chapter_count += 1
                # Accumulate stats
                qd = chap.get("quantitative_data", {})
                if isinstance(qd, dict):
                    total_chars = qd.get("total_chars", 0)
                    if isinstance(total_chars, int):
                        merged["global_stats"]["total_chars"] += total_chars
                    rhythm_type = qd.get("rhythm_type", "")
                    if rhythm_type:
                        rhythm_counts[rhythm_type] = rhythm_counts.get(rhythm_type, 0) + 1
                    cd = qd.get("content_density", {})
                    if isinstance(cd, dict):
                        sp = cd.get("satisfaction_points", 0)
                        sq = cd.get("suspense_points", 0)
                        if isinstance(sp, int):
                            total_satisfaction += sp
                        if isinstance(sq, int):
                            total_suspense += sq

            # Collect batch patterns
            bp = result.get("batch_patterns")
            if bp and isinstance(bp, dict):
                merged["batch_patterns"].append({
                    "batch": cidx,
                    "chapter_range": chunk.get("chapter_range", f"段{cidx}"),
                    **bp,
                })

        # Compute global stats
        merged["global_stats"]["total_chapters"] = chapter_count
        if chapter_count > 0:
            merged["global_stats"]["avg_satisfaction_per_chapter"] = round(total_satisfaction / chapter_count, 1)
            merged["global_stats"]["avg_suspense_per_chapter"] = round(total_suspense / chapter_count, 1)
        # Convert rhythm_counts to percentages
        if chapter_count > 0:
            merged["global_stats"]["rhythm_distribution"] = {
                k: f"{round(v / chapter_count * 100)}%"
                for k, v in sorted(rhythm_counts.items(), key=lambda x: -x[1])
            }
        return merged

    @staticmethod
    def merge(task_name: str, chunks: list[dict], results: list[dict | None]) -> dict:
        """Route to the correct merge function by task name."""
        if task_name == "deep_read":
            return ResultMerger.merge_deep_read(chunks, results)
        elif task_name == "deconstruct":
            return ResultMerger.merge_deconstruct(chunks, results)
        elif task_name == "macro_analysis":
            return ResultMerger.merge_macro_analysis(chunks, results)
        elif task_name == "chapter_deconstruct":
            return ResultMerger.merge_chapter_deconstruct(chunks, results)
        else:
            # Unknown task: return first successful result
            for r in results:
                if r:
                    return dict(r)
            return {}


class ChunkedProcessor:
    """Orchestrate chunked LLM processing for long texts.

    Usage:
        processor = ChunkedProcessor(llm)
        result = processor.process("deep_read", full_text, {"stage": "novice"})
    """

    def __init__(self, llm, chunk_size: int = CHUNK_SIZE, overlap: int = CHUNK_OVERLAP,
                 chapters_per_chunk: int = CHAPTERS_PER_CHUNK):
        self.llm = llm
        self.chunker = TextChunker(chunk_size, overlap)
        self.chapter_chunker = ChapterAwareChunker(chapters_per_chunk)
        self.merger = ResultMerger()

    def process(self, task_name: str, full_text: str, ctx: dict,
                on_progress=None, synthesis_task: str | None = None) -> dict:
        """Process text in chunks and return merged result.

        For deconstruct / macro_analysis / chapter_deconstruct tasks:
            uses ChapterAwareChunker (20 chapters/chunk by default) to align chunk
            boundaries to chapter breaks. Falls back to TextChunker if no chapter
            headers detected.

        For other tasks (deep_read etc.): uses TextChunker (char-based).

        For text shorter than chunk_size, falls through to single LLM call.
        For multi-chunk texts, processes each chunk sequentially and merges.
        Failed chunks are skipped (returned as None) — the merger handles gaps.

        on_progress: optional callback(chunk_index, total_chunks, chunk_start, chunk_end)
        synthesis_task: optional task name for a final synthesis pass after chunk merging.
                        The merged results are fed into this task to produce a comprehensive report.
        """
        # Choose chunker based on task type
        _chapter_tasks = {"deconstruct", "macro_analysis", "chapter_deconstruct"}
        if task_name in _chapter_tasks:
            chunks = self.chapter_chunker.split(full_text)
        else:
            chunks = self.chunker.split(full_text)

        # Short text: single call, no chunking overhead
        if len(chunks) <= 1:
            # Still inject chunk context for consistency
            single_ctx = {**ctx, "original_text": full_text}
            if full_text:
                single_ctx.update({
                    "_chunk_index": 1, "_chunk_total": 1,
                    "_chunk_start": 0, "_chunk_end": len(full_text),
                    "_total_chars": len(full_text),
                    "_chunk_chars": len(full_text),
                })
            return self.llm.call(task_name, single_ctx)

        # Determine effective chunk size for logging
        _chapter_tasks = {"deconstruct", "macro_analysis", "chapter_deconstruct"}
        if task_name in _chapter_tasks:
            avg_chars = int(sum(len(c["text"]) for c in chunks) / len(chunks)) if chunks else 0
            chunk_size_label = f"~{avg_chars}字/块 ({self.chapter_chunker.chapters_per_chunk}章/块)"
        else:
            chunk_size_label = f"{self.chunker.chunk_size}字/块"
        _log.info("Chunked %s: %d chunks [%s] (total %d chars)",
                  task_name, len(chunks), chunk_size_label, len(full_text))

        results: list[dict | None] = []
        for chunk in chunks:
            try:
                # Inject chunk metadata into context for prompt builder
                chunk_ctx = {
                    **ctx,
                    "original_text": chunk["text"],
                    "_chunk_index": chunk["index"] + 1,
                    "_chunk_total": len(chunks),
                    "_chunk_start": chunk["start"],
                    "_chunk_end": chunk["end"],
                    "_total_chars": chunk["total"],
                    "_chunk_chars": len(chunk["text"]),
                    # Chapter-aware extra fields (present when ChapterAwareChunker is used)
                    "_chapter_range": chunk.get("chapter_range", ""),
                    "_chapter_count": chunk.get("chapter_count", 0),
                }
                result = self.llm.call(task_name, chunk_ctx)
                results.append(result)
                _log.info("  chunk %d/%d done", chunk["index"] + 1, len(chunks))
            except Exception as e:
                _log.warning("  chunk %d/%d failed: %s", chunk["index"] + 1, len(chunks), e)
                results.append(None)
            if on_progress:
                on_progress(chunk["index"] + 1, len(chunks), chunk["start"], chunk["end"])

        merged = self.merger.merge(task_name, chunks, results)
        merged["_chunk_count"] = len(chunks)
        merged["_chunk_size"] = (
            self.chapter_chunker.chapters_per_chunk
            if task_name in {"deconstruct", "macro_analysis", "chapter_deconstruct"}
            else self.chunker.chunk_size
        )
        merged["_total_chars"] = len(full_text)

        # Synthesis pass: produce comprehensive report from chunk summaries
        if synthesis_task and len(chunks) > 1:
            synthesis_data = self._build_synthesis_data(merged, chunks, results, task_name)
            synthesis_ctx = {
                **ctx,
                "synthesis_data": synthesis_data,
                "_total_chars": len(full_text),
                "_chunk_count": len(chunks),
            }
            try:
                _log.info("Synthesis pass: %s", synthesis_task)
                synthesis_result = self.llm.call(synthesis_task, synthesis_ctx)
                if synthesis_result and not synthesis_result.get("_parse_error"):
                    # Replace global fields with synthesis output
                    for key in ("summary", "story_framework", "core_setting",
                                "opening_hook", "commercial_rhythm", "key_insights"):
                        if synthesis_result.get(key):
                            merged[key] = synthesis_result[key]
                    # Replace character_arcs with synthesis if provided
                    if synthesis_result.get("character_arcs"):
                        merged["character_arcs"] = synthesis_result["character_arcs"]
                    # Replace internet_memes with synthesis if provided
                    if synthesis_result.get("internet_memes"):
                        merged["internet_memes"] = synthesis_result["internet_memes"]
                    # Deconstruct synthesis: update five-layer fields
                    if task_name == "deconstruct":
                        for key in ("core_intent", "skeleton", "content_layer",
                                    "expression_layer", "opening_analysis",
                                    "core_setting", "commercial_rhythm", "portable_framework"):
                            if synthesis_result.get(key):
                                merged[key] = synthesis_result[key]
                        # 本书专属内容层：synthesis 结果追加到分块累积的内容上（不替换）
                        # plot_outline: synthesis 可能有更完整的大纲，追加非重复项
                        syn_plots = synthesis_result.get("plot_outline", [])
                        if syn_plots and isinstance(syn_plots, list):
                            existing_events = {p.get("event", "") for p in merged.get("plot_outline", [])}
                            for po in syn_plots:
                                if isinstance(po, dict) and po.get("event") not in existing_events:
                                    merged["plot_outline"].append(po)
                        # highlight_scenes: 追加 synthesis 新增的场面
                        syn_scenes = synthesis_result.get("highlight_scenes", [])
                        if syn_scenes and isinstance(syn_scenes, list):
                            existing_titles = {s.get("title", "") for s in merged.get("highlight_scenes", [])}
                            for hs in syn_scenes:
                                if isinstance(hs, dict) and hs.get("title") not in existing_titles:
                                    merged["highlight_scenes"].append(hs)
                        # internet_memes: 追加 synthesis 补充的梗
                        syn_memes = synthesis_result.get("internet_memes", [])
                        if syn_memes and isinstance(syn_memes, list):
                            existing_terms = {m.get("term", "") for m in merged.get("internet_memes", [])}
                            for im in syn_memes:
                                if isinstance(im, dict) and im.get("term") not in existing_terms:
                                    merged["internet_memes"].append(im)
                        # author_craft_notes: 追加 synthesis 总结的技法
                        syn_notes = synthesis_result.get("author_craft_notes", [])
                        if syn_notes and isinstance(syn_notes, list):
                            existing_techs = {n.get("technique", "") for n in merged.get("author_craft_notes", [])}
                            for cn in syn_notes:
                                if isinstance(cn, dict) and cn.get("technique") not in existing_techs:
                                    merged["author_craft_notes"].append(cn)
                        # 归一化：synthesis LLM 可能把 characters 返回为 dict 或字符串列表
                        cl = merged.get("content_layer", {})
                        chars = cl.get("characters")
                        if isinstance(chars, dict):
                            cl["characters"] = list(chars.values())
                        if isinstance(chars, list):
                            normalized = []
                            for c in chars:
                                if isinstance(c, dict):
                                    # 确保有 name 字段（LLM 可能用 character/name/角色 等不同 key）
                                    if "name" not in c:
                                        for alt_key in ("character", "角色", "人物"):
                                            if alt_key in c:
                                                c["name"] = c[alt_key]
                                                break
                                        else:
                                            # 取第一个值作为 name
                                            for v in c.values():
                                                if isinstance(v, str) and v:
                                                    c["name"] = v[:20]
                                                    break
                                    if "name" not in c:
                                        c["name"] = "未知"
                                    normalized.append(c)
                                elif isinstance(c, str):
                                    normalized.append({"name": c, "role": "", "motivation": "", "arc": "", "portable_archetype": ""})
                            if normalized:
                                cl["characters"] = normalized
                        # 归一化 portable_framework：确保每条有 pattern 字段
                        pfs = merged.get("portable_framework")
                        if isinstance(pfs, list):
                            for pf in pfs:
                                if isinstance(pf, dict):
                                    if "pattern" not in pf:
                                        for alt_key in ("范式名称", "名称", "title", "name", "范式", "framework"):
                                            if alt_key in pf:
                                                pf["pattern"] = pf[alt_key]
                                                break
                                    if "description" not in pf:
                                        for alt_key in ("描述", "用法", "usage"):
                                            if alt_key in pf:
                                                pf["description"] = pf[alt_key]
                                                break
                                    if "example_adaptation" not in pf:
                                        for alt_key in ("换题材示例", "example", "adaptation"):
                                            if alt_key in pf:
                                                pf["example_adaptation"] = pf[alt_key]
                                                break
                        # 归一化 opening_analysis：确保有 hook_type/mechanism 字段
                        oa = merged.get("opening_analysis")
                        if isinstance(oa, dict):
                            if "hook_type" not in oa:
                                for alt_key in ("类型", "综合开篇", "hook", "开篇策略", "综合"):
                                    if alt_key in oa:
                                        oa["hook_type"] = oa[alt_key]
                                        break
                            if "mechanism" not in oa:
                                for alt_key in ("机制", "开篇钩子", "mechanism", "开篇效果"):
                                    if alt_key in oa:
                                        oa["mechanism"] = oa[alt_key]
                                        break
                    # macro_analysis synthesis: replace all 9 top-level sections
                    elif task_name == "macro_analysis":
                        for key in ("positioning", "narrative_logic", "formula_system",
                                    "framework_rhythm", "character_system", "opening_system",
                                    "conflict_system", "worldbuilding", "growth_stages"):
                            if synthesis_result.get(key):
                                merged[key] = synthesis_result[key]
                    # chapter_deconstruct synthesis: replace global stats and craft library
                    elif task_name == "chapter_deconstruct":
                        for key in ("chapter_summary_stats", "universal_chapter_formula",
                                    "motivation_patterns", "tension_system",
                                    "craft_library", "material_pool", "replication_manual"):
                            if synthesis_result.get(key):
                                merged[key] = synthesis_result[key]
                    merged["_synthesized"] = True
                    _log.info("Synthesis complete")
            except Exception as e:
                _log.warning("Synthesis failed, using merged chunk results: %s", e)

        return merged

    @staticmethod
    def _build_synthesis_data(merged: dict, chunks: list[dict],
                              results: list[dict | None], task_name: str = "deep_read") -> str:
        """Build synthesis input data from chunk results. Routes by task_name."""
        if task_name == "deconstruct":
            return ChunkedProcessor._build_deconstruct_synthesis_data(merged, chunks)
        elif task_name == "macro_analysis":
            return ChunkedProcessor._build_macro_analysis_synthesis_data(merged, chunks)
        elif task_name == "chapter_deconstruct":
            return ChunkedProcessor._build_chapter_deconstruct_synthesis_data(merged, chunks)
        # default: deep_read
        parts = []
        parts.append(f"=== 全书基本信息 ===")
        parts.append(f"全文总字数: {merged.get('_total_chars', 0):,}")
        parts.append(f"分段数量: {merged.get('_chunk_count', len(chunks))}")
        parts.append(f"每段约: {merged.get('_chunk_size', 0):,} 字符")
        parts.append("")

        # Chunk summaries
        parts.append("=== 各段摘要 ===")
        summary = merged.get("summary", "")
        if summary:
            parts.append(summary)
        parts.append("")

        # Story frameworks from all chunks
        fws = merged.get("story_frameworks", [])
        if fws:
            parts.append("=== 各段叙事框架 ===")
            parts.extend(fws)
            parts.append("")

        # Character arcs
        chars = merged.get("character_arcs", [])
        if chars:
            parts.append("=== 人物弧光汇总 ===")
            for ca in chars:
                parts.append(f"- {ca.get('character','')}: {ca.get('arc_type','')} / {ca.get('role','')} / {ca.get('description','')[:100]}")
            parts.append("")

        # Core settings
        css = merged.get("core_settings", [])
        if css:
            parts.append("=== 核心设定 ===")
            parts.extend(css)
            parts.append("")

        # Opening hooks
        ohs = merged.get("opening_hooks", [])
        if ohs:
            parts.append("=== 开篇分析 ===")
            parts.extend(ohs)
            parts.append("")

        # Commercial rhythms
        crs = merged.get("commercial_rhythms", [])
        if crs:
            parts.append("=== 商业节奏 ===")
            parts.extend(crs)
            parts.append("")

        # Internet memes
        memes = merged.get("internet_memes", [])
        if memes:
            parts.append(f"=== 网络梗 ({len(memes)}个) ===")
            for m in memes:
                parts.append(f"- {m.get('term','')}: {m.get('explanation','')[:50]}")
            parts.append("")

        # Hooks summary
        hooks = merged.get("hooks", [])
        if hooks:
            hook_types: dict[str, int] = {}
            for h in hooks:
                t = h.get("type", "未知")
                hook_types[t] = hook_types.get(t, 0) + 1
            parts.append("=== 钩子统计 ===")
            for t, c in sorted(hook_types.items(), key=lambda x: -x[1]):
                parts.append(f"- {t}: {c}个")
            parts.append(f"总计钩子: {len(hooks)}个")
            parts.append("")

        return "\n".join(parts)

    @staticmethod
    def _build_deconstruct_synthesis_data(merged: dict, chunks: list[dict]) -> str:
        """Build synthesis input for deconstruct task."""
        parts = []
        parts.append("=== 全书基本信息 ===")
        parts.append(f"全文总字数: {merged.get('_total_chars', 0):,}")
        parts.append(f"分段数量: {len(chunks)}")
        parts.append("")

        # Core intents
        cis = merged.get("core_intents", [])
        if cis:
            parts.append("=== 各段核心立意 ===")
            parts.extend(cis)
            parts.append("")

        # Skeletons
        sks = merged.get("skeletons", [])
        if sks:
            parts.append("=== 各段骨架结构 ===")
            parts.extend(sks)
            parts.append("")

        # Characters
        chars = merged.get("content_layer", {}).get("characters", [])
        if chars:
            parts.append("=== 人物汇总 ===")
            for c in chars:
                parts.append(f"- {c.get('name','')}: {c.get('role','')} / {c.get('arc','')} / 动机:{c.get('motivation','')[:50]}")
            parts.append("")

        # Core settings
        css = merged.get("core_settings", [])
        if css:
            parts.append("=== 核心设定 ===")
            parts.extend(css)
            parts.append("")

        # Opening analyses
        oас = merged.get("opening_analyses", [])
        if oас:
            parts.append("=== 开篇分析 ===")
            parts.extend(oас)
            parts.append("")

        # Commercial rhythms
        crs = merged.get("commercial_rhythms", [])
        if crs:
            parts.append("=== 商业节奏 ===")
            parts.extend(crs)
            parts.append("")

        # Portable framework already extracted
        pfs = merged.get("portable_framework", [])
        if pfs:
            parts.append(f"=== 已提炼可复用范式（{len(pfs)}条）===")
            for pf in pfs:
                parts.append(f"- {pf.get('pattern','')}: {pf.get('description','')[:80]}")
            parts.append("")

        # Hook nodes summary
        hooks = merged.get("skeleton", {}).get("hook_nodes", [])
        if hooks:
            hook_types: dict[str, int] = {}
            for h in hooks:
                t = h.get("type", "未知")
                hook_types[t] = hook_types.get(t, 0) + 1
            parts.append(f"=== 钩子节点统计（共{len(hooks)}个）===")
            for t, c in sorted(hook_types.items(), key=lambda x: -x[1]):
                parts.append(f"- {t}: {c}个")
            parts.append("")

        # Key phrases from expression layer
        kps = merged.get("expression_layer", {}).get("key_phrases", [])
        if kps:
            parts.append(f"=== 金句（共{len(kps)}条，以下为样本）===")
            for kp in kps[:15]:
                parts.append(f"- 「{kp.get('text','')[:60]}」：{kp.get('why_effective','')[:40]}")
            parts.append("")

        # Plot outline collected so far
        plots = merged.get("plot_outline", [])
        if plots:
            parts.append(f"=== 情节大纲（已收录{len(plots)}个节点）===")
            for po in plots:
                parts.append(f"- [{po.get('chapter_hint','')}] {po.get('event','')[:80]}")
            parts.append("")

        # Highlight scenes
        scenes = merged.get("highlight_scenes", [])
        if scenes:
            parts.append(f"=== 名场面（已收录{len(scenes)}个）===")
            for hs in scenes:
                parts.append(f"- 【{hs.get('title','')}】{hs.get('description','')[:80]}")
            parts.append("")

        # Internet memes
        memes = merged.get("internet_memes", [])
        if memes:
            parts.append(f"=== 网络梗/标志性语言（已收录{len(memes)}个）===")
            for m in memes:
                parts.append(f"- 「{m.get('term','')}」({m.get('frequency','')})：{m.get('explanation','')[:60]}")
            parts.append("")

        # Author craft notes
        notes = merged.get("author_craft_notes", [])
        if notes:
            parts.append(f"=== 写作技法笔记（已收录{len(notes)}条）===")
            for n in notes:
                parts.append(f"- {n.get('technique','')}: {n.get('observation','')[:60]}")
            parts.append("")

        return "\n".join(parts)

    @staticmethod
    def _build_macro_analysis_synthesis_data(merged: dict, chunks: list[dict]) -> str:
        """Build synthesis input for macro_analysis task."""
        parts = []
        parts.append("=== 全书基本信息 ===")
        parts.append(f"全文总字数: {merged.get('_total_chars', 0):,}")
        parts.append(f"分段数量: {len(chunks)}")
        parts.append("")

        # Positioning summaries
        pos_all = merged.get("positioning_all", [])
        if pos_all:
            parts.append("=== 各段风格定位 ===")
            parts.extend(pos_all)
            parts.append("")
        # Final positioning
        pos = merged.get("positioning", {})
        if pos and isinstance(pos, dict):
            track = pos.get("track", {})
            if isinstance(track, dict):
                parts.append(f"当前赛道定位: {track.get('primary','')}/{track.get('secondary','')}/{track.get('tertiary','')}")
                parts.append(f"受众画像: {track.get('target_audience','')[:80]}")
                parts.append("")

        # Narrative logic summaries
        nl_all = merged.get("narrative_logic_all", [])
        if nl_all:
            parts.append("=== 各段行文逻辑 ===")
            parts.extend(nl_all)
            parts.append("")

        # Formula system summaries
        fs_all = merged.get("formula_system_all", [])
        if fs_all:
            parts.append("=== 各段套路体系 ===")
            parts.extend(fs_all)
            parts.append("")

        # Framework rhythm summaries
        fr_all = merged.get("framework_rhythm_all", [])
        if fr_all:
            parts.append("=== 各段节奏体系 ===")
            parts.extend(fr_all)
            parts.append("")

        # Character system
        cs = merged.get("character_system", {})
        if isinstance(cs, dict):
            protagonist = cs.get("protagonist", {})
            if isinstance(protagonist, dict) and protagonist.get("core_tags"):
                ct = protagonist.get("core_tags", {})
                if isinstance(ct, dict):
                    parts.append(f"=== 主角人设 ===")
                    parts.append(f"身份:{ct.get('identity','')} | 性格:{ct.get('personality','')} | 目标:{ct.get('ultimate_goal','')[:40]}")
                    parts.append("")
            chars = cs.get("supporting_characters", [])
            if chars:
                parts.append(f"=== 配角体系（已收录{len(chars)}个）===")
                for c in chars:
                    parts.append(f"- {c.get('name','')}: {c.get('category','')} / {c.get('function','')[:40]}")
                parts.append("")

        # Opening system summaries
        os_all = merged.get("opening_system_all", [])
        if os_all:
            parts.append("=== 各段开篇卖点 ===")
            parts.extend(os_all)
            parts.append("")

        # Conflict tiers
        conf = merged.get("conflict_system", {})
        if isinstance(conf, dict):
            tiers = conf.get("conflict_tiers", [])
            if tiers:
                parts.append(f"=== 冲突层级（已识别{len(tiers)}层）===")
                for t in tiers:
                    parts.append(f"- {t.get('tier','')}: {t.get('description','')[:60]}")
                parts.append("")

        # Growth stages
        gs = merged.get("growth_stages", {})
        if isinstance(gs, dict):
            parts.append(f"=== 主角成长路径 ===")
            parts.append(f"路径类型: {gs.get('growth_path_type','')}")
            parts.append(f"判断依据: {gs.get('path_rationale','')[:100]}")
            stages = gs.get("stages", [])
            if stages:
                parts.append(f"已识别{len(stages)}个成长阶段:")
                for s in stages:
                    ps = s.get("protagonist_state", {})
                    state_str = ""
                    if isinstance(ps, dict):
                        state_str = f" | 实力:{ps.get('power_level','')[:20]} | 心态:{ps.get('mentality','')[:20]}"
                    parts.append(f"  [{s.get('stage_name','')}] {s.get('volume_scope','')} | 核心任务:{s.get('core_task','')[:40]}{state_str}")
            parts.append("")

        return "\n".join(parts)

    @staticmethod
    def _build_chapter_deconstruct_synthesis_data(merged: dict, chunks: list[dict]) -> str:
        """Build synthesis input for chapter_deconstruct task."""
        parts = []
        stats = merged.get("global_stats", {})
        parts.append("=== 全书章节统计 ===")
        parts.append(f"总章节数: {stats.get('total_chapters', 0)}")
        parts.append(f"累计字数: {stats.get('total_chars', 0):,}")
        parts.append(f"平均爽点/章: {stats.get('avg_satisfaction_per_chapter', 0)}")
        parts.append(f"平均悬念/章: {stats.get('avg_suspense_per_chapter', 0)}")
        rhythm_dist = stats.get("rhythm_distribution", {})
        if rhythm_dist:
            parts.append("节奏类型分布:")
            for rtype, pct in rhythm_dist.items():
                parts.append(f"  {rtype}: {pct}")
        parts.append("")

        # Batch patterns summary
        batch_patterns = merged.get("batch_patterns", [])
        if batch_patterns:
            parts.append(f"=== 各批次规律（共{len(batch_patterns)}批）===")
            for bp in batch_patterns:
                parts.append(f"[{bp.get('chapter_range','批次'+str(bp.get('batch','')))}]")
                parts.append(f"  节奏分布: {bp.get('rhythm_pattern','')[:60]}")
                parts.append(f"  结构公式: {bp.get('structure_formula','')[:80]}")
                rts = bp.get("recurring_techniques", [])
                if rts:
                    parts.append(f"  高频技法: {' | '.join(str(t)[:30] for t in rts[:3])}")
            parts.append("")

        # Sample chapters with high satisfaction
        chapters = merged.get("chapters", [])
        if chapters:
            # Find chapters with most satisfaction points
            def get_sp(c):
                qd = c.get("quantitative_data", {})
                if isinstance(qd, dict):
                    cd = qd.get("content_density", {})
                    if isinstance(cd, dict):
                        return cd.get("satisfaction_points", 0)
                return 0
            top_chapters = sorted(chapters, key=get_sp, reverse=True)[:5]
            parts.append(f"=== 高爽点章节样本（共{len(chapters)}章，取Top5）===")
            for c in top_chapters:
                qd = c.get("quantitative_data", {})
                cd = qd.get("content_density", {}) if isinstance(qd, dict) else {}
                sp = cd.get("satisfaction_points", 0) if isinstance(cd, dict) else 0
                parts.append(f"- {c.get('chapter_id','')} 《{c.get('chapter_title','')[:20]}》 爽点:{sp}")
                td = c.get("tension_design", {})
                if isinstance(td, dict):
                    for sn in td.get("satisfaction_nodes", [])[:2]:
                        if isinstance(sn, dict):
                            parts.append(f"  ▸ {sn.get('type','')}/{sn.get('tier','')}: {sn.get('buildup_process','')[:40]}")
            parts.append("")

            # Ending hook types distribution
            hook_types: dict[str, int] = {}
            for c in chapters:
                ed = c.get("ending_design", {})
                if isinstance(ed, dict):
                    ht = ed.get("hook_type", "")
                    if ht:
                        hook_types[ht] = hook_types.get(ht, 0) + 1
            if hook_types:
                parts.append("=== 章末钩子类型分布 ===")
                for ht, cnt in sorted(hook_types.items(), key=lambda x: -x[1]):
                    parts.append(f"- {ht}: {cnt}章 ({round(cnt/len(chapters)*100)}%)")
                parts.append("")

        return "\n".join(parts)
