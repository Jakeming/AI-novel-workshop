"""
test_chunker.py — Comprehensive unit tests for core/chunker.py.

Covers:
  - TextChunker: split logic, overlap, edge cases
  - ResultMerger: deep_read, deconstruct, routing, new fields
  - ChunkedProcessor: orchestration with mock LLM
"""
import json, unittest
from core.chunker import TextChunker, ResultMerger, ChunkedProcessor, CHUNK_SIZE, CHUNK_OVERLAP


# =============================================================================
# TextChunker tests
# =============================================================================

class TestTextChunker(unittest.TestCase):

    def setUp(self):
        self.chunker = TextChunker(chunk_size=100, overlap=10)

    def test_empty_text(self):
        """Empty text returns empty list."""
        chunks = self.chunker.split("")
        self.assertEqual(chunks, [])

    def test_short_text_single_chunk(self):
        """Text shorter than chunk_size → single chunk."""
        chunks = self.chunker.split("Hello World")
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0]["text"], "Hello World")
        self.assertEqual(chunks[0]["start"], 0)
        self.assertEqual(chunks[0]["end"], 11)
        self.assertEqual(chunks[0]["index"], 0)
        self.assertEqual(chunks[0]["total"], 11)

    def test_exact_chunk_size_single_chunk(self):
        """Text exactly chunk_size → single chunk."""
        text = "a" * 100
        chunks = self.chunker.split(text)
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0]["text"], text)
        self.assertEqual(chunks[0]["end"], 100)

    def test_long_text_multiple_chunks(self):
        """Text > chunk_size splits into correct count."""
        text = "a" * 250
        chunks = self.chunker.split(text)
        step = 100 - 10  # 90
        expected = 1 + (250 - 100 + step - 1) // step  # ceil((250-100)/90) + 1
        # manual: chunk0: 0-100, chunk1: 90-190, chunk2: 180-250
        self.assertEqual(len(chunks), 3)
        self.assertEqual(chunks[0]["start"], 0)
        self.assertEqual(chunks[0]["end"], 100)
        self.assertEqual(chunks[1]["start"], 90)
        self.assertEqual(chunks[1]["end"], 190)
        self.assertEqual(chunks[2]["start"], 180)
        self.assertEqual(chunks[2]["end"], 250)
        self.assertEqual(chunks[-1]["index"], len(chunks) - 1)

    def test_overlap_preserved(self):
        """Consecutive chunks share overlap region."""
        text = "x" * 200
        chunker = TextChunker(chunk_size=50, overlap=10)
        chunks = chunker.split(text)
        self.assertEqual(len(chunks), 5)  # 50-10=40 step, ceil(200/40)=5
        # chunk1 starts at 40, chunk0 ends at 50 → 10 chars overlap
        self.assertEqual(chunks[1]["start"], 40)
        self.assertEqual(chunks[0]["end"], 50)

    def test_no_overlap_when_overlap_ge_chunk_size(self):
        """When overlap >= chunk_size, no overlap is applied."""
        chunker = TextChunker(chunk_size=50, overlap=60)
        text = "x" * 200
        chunks = chunker.split(text)
        # overlap reduced to 0, step = 50
        self.assertEqual(len(chunks), 4)  # ceil(200/50) = 4
        self.assertEqual(chunks[1]["start"], 50)

    def test_last_chunk_end_equals_total(self):
        """Last chunk's end always equals total chars."""
        text = "a" * 237
        chunks = self.chunker.split(text)
        self.assertEqual(chunks[-1]["end"], 237)
        self.assertEqual(chunks[-1]["total"], 237)

    def test_custom_chunk_size(self):
        """Custom chunk_size and overlap are respected."""
        chunker = TextChunker(chunk_size=30, overlap=5)
        text = "abcdefghijklmnopqrstuvwxyz" * 5  # 130 chars
        chunks = chunker.split(text)
        step = 30 - 5  # 25
        expected_count = 1 + (130 - 30 + step - 1) // step  # 5
        self.assertEqual(len(chunks), expected_count)
        for i, c in enumerate(chunks[:-1]):
            self.assertEqual(len(c["text"]), 30)

    def test_default_constants(self):
        """Default CHUNK_SIZE and CHUNK_OVERLAP match expectations."""
        self.assertEqual(CHUNK_SIZE, 100_000)
        self.assertEqual(CHUNK_OVERLAP, 2_000)


# =============================================================================
# ResultMerger tests — deep_read
# =============================================================================

class TestResultMergerDeepRead(unittest.TestCase):

    def setUp(self):
        self.chunks = [
            {"start": 0, "end": 100, "index": 0, "total": 250},
            {"start": 90, "end": 190, "index": 1, "total": 250},
            {"start": 180, "end": 250, "index": 2, "total": 250},
        ]

    def test_both_chunks_none(self):
        """All None results → empty merged."""
        merged = ResultMerger.merge_deep_read(self.chunks, [None, None, None])
        self.assertEqual(merged["summary"], "")
        self.assertEqual(merged["emotion_curve"], [])
        self.assertEqual(merged["hooks"], [])
        self.assertEqual(merged["internet_memes"], [])
        self.assertEqual(merged["character_arcs"], [])
        self.assertEqual(merged["story_framework"], "")
        self.assertEqual(merged["core_setting"], {})
        self.assertEqual(merged["opening_hook"], {})
        self.assertEqual(merged["commercial_rhythm"], {})

    def test_summary_concat(self):
        """Summaries joined by separator."""
        results = [
            {"summary": "Part 1 summary.", "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            {"summary": "Part 2 summary.", "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertIn("Part 1 summary.", merged["summary"])
        self.assertIn("Part 2 summary.", merged["summary"])

    def test_emotion_curve_position_offset(self):
        """emotion_curve positions are offset by chunk start."""
        results = [
            {"emotion_curve": [{"position": 50, "valence": 0.5, "arousal": 0.3}],
             "hooks": [], "paragraph_functions": []},
            {"emotion_curve": [{"position": 30, "valence": -0.2, "arousal": 0.7}],
             "hooks": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(merged["emotion_curve"][0]["position"], 50)    # 0 + 50
        self.assertEqual(merged["emotion_curve"][1]["position"], 120)   # 90 + 30

    def test_hooks_position_offset(self):
        """hooks positions are offset."""
        results = [
            {"hooks": [{"position": 30, "type": "悬念"}],
             "emotion_curve": [], "paragraph_functions": []},
            {"hooks": [{"position": 50, "type": "反转"}],
             "emotion_curve": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(merged["hooks"][0]["position"], 30)
        self.assertEqual(merged["hooks"][1]["position"], 140)  # 90 + 50

    def test_paragraph_functions_offset(self):
        """paragraph_functions start/end offset."""
        results = [
            {"paragraph_functions": [{"start": 10, "end": 80, "function": "背景"}],
             "emotion_curve": [], "hooks": []},
            {"paragraph_functions": [{"start": 20, "end": 70, "function": "发展"}],
             "emotion_curve": [], "hooks": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(merged["paragraph_functions"][0]["start"], 10)
        self.assertEqual(merged["paragraph_functions"][0]["end"], 80)
        self.assertEqual(merged["paragraph_functions"][1]["start"], 110)  # 90 + 20
        self.assertEqual(merged["paragraph_functions"][1]["end"], 160)    # 90 + 70

    # --- New fields (issue #3) ---

    def test_internet_memes_dedup_and_offset(self):
        """internet_memes deduplicated by term, positions offset."""
        results = [
            {"internet_memes": [{"term": "梗A", "position": 10, "explanation": "EA", "type": "社会"}],
             "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            {"internet_memes": [
                {"term": "梗A", "position": 50, "explanation": "dup", "type": "社会"},  # duplicate
                {"term": "梗B", "position": 80, "explanation": "EB", "type": "跨作品"},
             ], "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(len(merged["internet_memes"]), 2)
        self.assertEqual(merged["internet_memes"][0]["position"], 10)     # 0 + 10
        self.assertEqual(merged["internet_memes"][1]["position"], 170)   # 90 + 80
        self.assertEqual(merged["internet_memes"][0]["explanation"], "EA")

    def test_story_framework_first_wins(self):
        """story_framework takes first non-empty value."""
        results = [
            {"story_framework": "英雄之旅", "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            {"story_framework": "救猫咪", "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(merged["story_framework"], "英雄之旅")

    def test_story_framework_empty_first(self):
        """story_framework takes later chunk if first is empty."""
        results = [
            {"story_framework": "", "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            {"story_framework": "救猫咪", "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(merged["story_framework"], "救猫咪")

    def test_character_arcs_dedup_by_name(self):
        """character_arcs deduplicated by character name."""
        results = [
            {"character_arcs": [{"character": "主角", "arc_type": "成长弧", "description": "A"}],
             "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            {"character_arcs": [
                {"character": "主角", "arc_type": "成长弧", "description": "dup"},
                {"character": "配角", "arc_type": "工具人", "description": "B"},
             ], "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(len(merged["character_arcs"]), 2)
        self.assertEqual(merged["character_arcs"][0]["character"], "主角")
        self.assertEqual(merged["character_arcs"][1]["character"], "配角")

    def test_core_setting_first_wins(self):
        """core_setting takes first non-empty value."""
        results = [
            {"core_setting": {"type": "重生", "name": "回溯"}, "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            {"core_setting": {"type": "穿越", "name": "穿唐"}, "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(merged["core_setting"]["type"], "重生")

    def test_opening_hook_first_wins(self):
        """opening_hook takes first non-empty."""
        results = [
            {"opening_hook": {"type": "冲突", "effectiveness": "强"}, "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            {"opening_hook": {"type": "悬念", "effectiveness": "中"}, "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(merged["opening_hook"]["type"], "冲突")

    def test_commercial_rhythm_first_wins(self):
        """commercial_rhythm takes first non-empty."""
        results = [
            {"commercial_rhythm": {"climax_spacing": "密集"}, "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            {"commercial_rhythm": {"climax_spacing": "稀疏"}, "emotion_curve": [], "hooks": [], "paragraph_functions": []},
            None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(merged["commercial_rhythm"]["climax_spacing"], "密集")

    def test_new_fields_absent_in_result(self):
        """Missing new fields → merged still has default values."""
        results = [
            {"emotion_curve": [], "hooks": [], "paragraph_functions": []},
            None, None,
        ]
        merged = ResultMerger.merge_deep_read(self.chunks, results)
        self.assertEqual(merged["internet_memes"], [])
        self.assertEqual(merged["character_arcs"], [])
        self.assertEqual(merged["core_setting"], {})

    def test_single_chunk_passthrough(self):
        """Single chunk → merge works correctly without dedup issues."""
        chunks = [{"start": 0, "end": 100, "index": 0, "total": 100}]
        results = [{
            "summary": "Only chunk",
            "emotion_curve": [{"position": 40, "valence": 0.2, "arousal": 0.5}],
            "hooks": [], "paragraph_functions": [],
            "internet_memes": [{"term": "梗", "position": 20, "explanation": "E", "type": "社会"}],
            "story_framework": "英雄之旅",
        }]
        merged = ResultMerger.merge_deep_read(chunks, results)
        self.assertEqual(merged["summary"], "[段1] Only chunk")
        self.assertEqual(len(merged["emotion_curve"]), 1)
        self.assertEqual(merged["emotion_curve"][0]["position"], 40)
        self.assertEqual(len(merged["internet_memes"]), 1)
        self.assertEqual(merged["story_framework"], "英雄之旅")


# =============================================================================
# ResultMerger tests — deconstruct
# =============================================================================

class TestResultMergerDeconstruct(unittest.TestCase):

    def setUp(self):
        self.chunks = [
            {"start": 0, "end": 100, "index": 0, "total": 250},
            {"start": 90, "end": 190, "index": 1, "total": 250},
        ]

    def test_intent_first_wins(self):
        """intent takes first non-empty."""
        results = [
            {"intent": "First intent", "structure": "", "plot": [], "portable_logic": [], "specific_elements": []},
            {"intent": "Second intent", "structure": "", "plot": [], "portable_logic": [], "specific_elements": []},
        ]
        merged = ResultMerger.merge_deconstruct(self.chunks, results)
        self.assertEqual(merged["intent"], "First intent")

    def test_structure_concat(self):
        """structure concatenated with separator."""
        results = [
            {"intent": "", "structure": "起→承", "plot": [], "portable_logic": [], "specific_elements": []},
            {"intent": "", "structure": "转→合", "plot": [], "portable_logic": [], "specific_elements": []},
        ]
        merged = ResultMerger.merge_deconstruct(self.chunks, results)
        self.assertIn("起→承", merged["structure"])
        self.assertIn("转→合", merged["structure"])

    def test_plot_dedup(self):
        """plot field removed from new schema — backward-compat: should not crash, just not present."""
        results = [
            {"intent": "", "structure": "", "plot": ["事件A", "事件B"], "portable_logic": [], "specific_elements": []},
            {"intent": "", "structure": "", "plot": ["事件B", "事件C"], "portable_logic": [], "specific_elements": []},
        ]
        merged = ResultMerger.merge_deconstruct(self.chunks, results)
        # plot is no longer a top-level field in new schema; just ensure no crash
        self.assertIsInstance(merged, dict)
        self.assertIn("portable_framework", merged)

    def test_portable_logic_dedup(self):
        """portable_logic deduplicated."""
        results = [
            {"intent": "", "structure": "", "plot": [], "portable_logic": ["逻辑1", "逻辑2"], "specific_elements": []},
            {"intent": "", "structure": "", "plot": [], "portable_logic": ["逻辑2", "逻辑3"], "specific_elements": []},
        ]
        merged = ResultMerger.merge_deconstruct(self.chunks, results)
        self.assertEqual(len(merged["portable_logic"]), 3)

    def test_specific_elements_concat(self):
        """specific_elements concatenated (no dedup)."""
        results = [
            {"intent": "", "structure": "", "plot": [], "portable_logic": [], "specific_elements": ["元素A", "元素B"]},
            {"intent": "", "structure": "", "plot": [], "portable_logic": [], "specific_elements": ["元素B", "元素C"]},
        ]
        merged = ResultMerger.merge_deconstruct(self.chunks, results)
        self.assertEqual(len(merged["specific_elements"]), 4)  # all appended

    def test_internet_memes_dedup(self):
        """internet_memes deduplicated: new schema stores in content_layer area, but backward compat top-level may vary.
        Test that old-schema input doesn't crash and result is accessible."""
        results = [
            {"internet_memes": [{"term": "梗X", "type": "社会", "portable": False}],
             "intent": "", "structure": "", "plot": [], "portable_logic": [], "specific_elements": []},
            {"internet_memes": [{"term": "梗X", "type": "社会", "portable": False}, {"term": "梗Y", "type": "跨作品", "portable": True}],
             "intent": "", "structure": "", "plot": [], "portable_logic": [], "specific_elements": []},
        ]
        merged = ResultMerger.merge_deconstruct(self.chunks, results)
        # new merge doesn't process top-level internet_memes from old schema, just check no crash
        self.assertIsInstance(merged, dict)

    def test_character_arcs_dedup(self):
        """character_arcs (new schema: content_layer.characters) deduplicated by name."""
        results = [
            {"content_layer": {"characters": [{"name": "主角", "arc": "成长弧", "role": "主角"}], "conflict_design": {}, "satisfaction_nodes": [], "foreshadowing": []},
             "intent": "", "structure": "", "plot": [], "portable_logic": [], "specific_elements": []},
            {"content_layer": {"characters": [{"name": "主角", "arc": "成长弧", "role": "主角"}, {"name": "配角", "arc": "工具人", "role": "配角"}], "conflict_design": {}, "satisfaction_nodes": [], "foreshadowing": []},
             "intent": "", "structure": "", "plot": [], "portable_logic": [], "specific_elements": []},
        ]
        merged = ResultMerger.merge_deconstruct(self.chunks, results)
        chars = merged["content_layer"]["characters"]
        self.assertEqual(len(chars), 2)

    def test_new_fields_absent(self):
        """Missing new fields → defaults."""
        results = [
            {"intent": "", "structure": "", "plot": [], "portable_logic": [], "specific_elements": []},
            None,
        ]
        merged = ResultMerger.merge_deconstruct(self.chunks, results)
        self.assertEqual(merged["portable_framework"], [])
        self.assertEqual(merged["content_layer"]["characters"], [])
        self.assertEqual(merged["core_setting"], {})


# =============================================================================
# ResultMerger routing tests
# =============================================================================

class TestResultMergerRouting(unittest.TestCase):

    def test_route_deep_read(self):
        """merge('deep_read') calls merge_deep_read."""
        result = ResultMerger.merge("deep_read", [], [None])
        self.assertIn("emotion_curve", result)
        self.assertIn("internet_memes", result)

    def test_route_deconstruct(self):
        """merge('deconstruct') calls merge_deconstruct."""
        result = ResultMerger.merge("deconstruct", [], [None])
        self.assertIn("core_intent", result)
        self.assertIn("portable_framework", result)

    def test_route_unknown_first_successful(self):
        """merge('unknown') returns first successful result."""
        chunks = [{"start": 0, "end": 10, "index": 0, "total": 10}]
        results = [None, {"custom_key": "value"}, None]
        result = ResultMerger.merge("unknown_task", chunks, results)
        self.assertEqual(result.get("custom_key"), "value")

    def test_route_unknown_all_none(self):
        """merge('unknown') with all None → empty dict."""
        result = ResultMerger.merge("unknown_task", [], [None, None])
        self.assertEqual(result, {})


# =============================================================================
# ChunkedProcessor tests (with mock LLM)
# =============================================================================

class MockLLM:
    """Mock LLM that returns configurable results."""
    def __init__(self, result_template=None, fail_on=None):
        self.result_template = result_template or {"summary": "mock", "emotion_curve": [], "hooks": [], "paragraph_functions": []}
        self.fail_on = fail_on or set()
        self.call_count = 0
        self.calls = []

    def call(self, task_name, ctx):
        self.call_count += 1
        self.calls.append((task_name, ctx.get("original_text", "")[:20]))
        if self.call_count in self.fail_on:
            raise RuntimeError(f"Simulated failure on call {self.call_count}")
        return dict(self.result_template)


class TestChunkedProcessor(unittest.TestCase):

    def test_short_text_single_call(self):
        """Text shorter than chunk_size → single LLM call."""
        llm = MockLLM()
        processor = ChunkedProcessor(llm, chunk_size=100, overlap=10)
        result = processor.process("deep_read", "Short text", {"stage": "novice"})
        self.assertEqual(llm.call_count, 1)
        self.assertNotIn("_chunk_count", result)  # single-chunk path

    def test_long_text_multiple_chunks(self):
        """Long text → chunked calls + merged result."""
        llm = MockLLM()
        processor = ChunkedProcessor(llm, chunk_size=50, overlap=5)
        text = "Hello World. " * 20  # 260 chars
        result = processor.process("deep_read", text, {"stage": "growing"})
        self.assertGreater(llm.call_count, 1)
        self.assertIn("_chunk_count", result)
        self.assertEqual(result["_chunk_count"], llm.call_count)
        self._check_chunk_metadata(result, len(text))

    def test_chunked_with_failures(self):
        """Failed chunks produce None and merger handles gaps."""
        llm = MockLLM(fail_on={2})  # 2nd call fails
        processor = ChunkedProcessor(llm, chunk_size=50, overlap=5)
        text = "x" * 200
        result = processor.process("deep_read", text, {"stage": "novice"})
        self.assertGreater(llm.call_count, 1)
        self.assertIn("_chunk_count", result)
        # Merger should still produce valid output
        self.assertEqual(result["_chunk_count"], llm.call_count)

    def test_chunked_metadata(self):
        """Chunked result contains metadata keys."""
        llm = MockLLM()
        processor = ChunkedProcessor(llm, chunk_size=50, overlap=5)
        text = "x" * 200
        result = processor.process("deep_read", text, {"stage": "novice"})
        self.assertIn("_chunk_count", result)
        self.assertIn("_chunk_size", result)
        self.assertIn("_total_chars", result)
        self.assertEqual(result["_total_chars"], len(text))
        self.assertEqual(result["_chunk_size"], 50)

    def test_processor_deconstruct_task(self):
        """Processor handles deconstruct task with merged output.

        When no chapter headers are found, ChapterAwareChunker falls back to TextChunker.
        With chapter headers, it splits by chapter boundaries.
        This test uses chapter-header text to exercise multi-chunk path.
        """
        llm = MockLLM(result_template={
            "core_intent": {"thesis": "test"}, "skeleton": {}, "content_layer": {},
            "expression_layer": {}, "portable_framework": [],
            # backward-compat fields
            "intent": "test", "structure": "s", "plot": [],
            "portable_logic": [], "specific_elements": [],
        })
        # Build text with chapter headers so ChapterAwareChunker activates
        # 3 chapters → 1 chunk with default 20 chap/chunk → single call (no _chunk_count)
        # Use chapters_per_chunk=1 to force multi-chunk path
        processor = ChunkedProcessor(llm, chunk_size=50000, overlap=5,
                                     chapters_per_chunk=1)
        chap_text = "第1章 开始\n" + "x" * 100 + "\n第2章 中段\n" + "x" * 100 + "\n第3章 结尾\n" + "x" * 100
        result = processor.process("deconstruct", chap_text, {"stage": "novice"})
        # Multi-chunk path should populate _chunk_count
        self.assertIn("_chunk_count", result)
        self.assertEqual(result["_chunk_count"], 3)
        # Core field from new schema
        self.assertIn("core_intent", result)

    def _check_chunk_metadata(self, result, expected_total):
        self.assertGreater(result["_chunk_count"], 0)
        self.assertEqual(result["_total_chars"], expected_total)


# =============================================================================
# Edge cases
# =============================================================================

class TestChunkerEdgeCases(unittest.TestCase):

    def test_whitespace_only_text(self):
        """Whitespace-only text is treated same as any other text."""
        chunker = TextChunker(chunk_size=50, overlap=5)
        chunks = chunker.split("   \n  \t  ")
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0]["total"], 9)

    def test_unicode_text(self):
        """Unicode/CJK text splits correctly."""
        chunker = TextChunker(chunk_size=10, overlap=2)
        text = "你好世界，这是一段中文测试文本用于验证分段逻辑"
        chunks = chunker.split(text)
        # Each chunk should contain valid substrings
        for c in chunks:
            self.assertGreater(len(c["text"]), 0)
        # All chunks concatenated should reconstruct original order
        reconstructed = ""
        for c in chunks:
            reconstructed += c["text"]
        self.assertIn("你好世界", reconstructed)

    def test_single_char_text(self):
        """Single character returns one chunk."""
        chunker = TextChunker(chunk_size=100, overlap=10)
        chunks = chunker.split("A")
        self.assertEqual(len(chunks), 1)
        self.assertEqual(chunks[0]["text"], "A")

    def test_overlap_exact_edge(self):
        """Overlap at exact chunk boundary is handled."""
        chunker = TextChunker(chunk_size=10, overlap=0)  # no overlap
        text = "0123456789ABCDEF"  # 16 chars
        chunks = chunker.split(text)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0]["text"], "0123456789")
        self.assertEqual(chunks[1]["text"], "ABCDEF")
        # no overlap means chunk[1].start == chunk[0].end
        self.assertEqual(chunks[1]["start"], 10)


if __name__ == "__main__":
    unittest.main()
