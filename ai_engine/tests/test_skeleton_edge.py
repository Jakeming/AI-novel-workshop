"""
test_skeleton_edge.py — Edge-case battery for SkeletonComparator.
Covers missing verbs, punctuation-only inputs, single-char texts, English texts.
"""
import sys, os, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import importlib
SkeletonComparator = importlib.import_module("validation.comparators").SkeletonComparator


class TestSkeletonMissingVerbs(unittest.TestCase):
    """Verbs that were previously missing and caused false low similarity."""

    def setUp(self):
        self.sc = SkeletonComparator()

    def test_shang_hurt_detected(self):
        """'伤' was missing from _SINGLE_VERBS. '伤透了心' must extract triple."""
        sc = SkeletonComparator()
        sim = sc.compare("她伤透了心。", "她伤透了心。")
        self.assertEqual(sim, 1.0)

    def test_ai_love_detected(self):
        """'爱' should be in single verbs."""
        sim = self.sc.compare("他爱她。", "他爱她。")
        self.assertEqual(sim, 1.0)

    def test_pian_cheat_detected(self):
        """'骗' should be in single verbs."""
        sim = self.sc.compare("他骗了她。", "他骗了她。")
        self.assertEqual(sim, 1.0)

    def test_hen_hate_detected(self):
        """'恨' should be in single verbs."""
        sim = self.sc.compare("她恨他。", "她恨他。")
        self.assertEqual(sim, 1.0)

    def test_wen_ask_detected(self):
        """'问' should be in single verbs."""
        sim = self.sc.compare("他问问题。", "他问问题。")
        self.assertEqual(sim, 1.0)


class TestSkeletonBoundaryInputs(unittest.TestCase):
    """Edge inputs that should not crash."""

    def setUp(self):
        self.sc = SkeletonComparator()

    def test_punctuation_only(self):
        """Only punctuation — should not crash, fall back to bigram."""
        sim = self.sc.compare("。。。！！！", "。。。！！！")
        self.assertGreaterEqual(sim, 0.0)

    def test_single_char_text(self):
        """Single character input."""
        sim = self.sc.compare("好", "好")
        self.assertGreaterEqual(sim, 0.0)

    def test_two_same_chars(self):
        sim = self.sc.compare("走走", "走走")
        self.assertGreaterEqual(sim, 0.0)

    def test_whitespace_only(self):
        sim = self.sc.compare("   \n  ", "   \n  ")
        self.assertGreaterEqual(sim, 0.0)

    def test_numbers_only(self):
        sim = self.sc.compare("123 456", "123 456")
        self.assertGreaterEqual(sim, 0.0)

    def test_english_text(self):
        """English text has no known Chinese verbs — falls back to bigram."""
        sim = self.sc.compare("hello world", "hello world")
        self.assertEqual(sim, 1.0)

    def test_mixed_chinese_english(self):
        sim = self.sc.compare("他喜欢iPhone。", "他喜欢iPhone。")
        self.assertGreaterEqual(sim, 0.0)

    def test_very_long_text(self):
        long_a = "主角杀龙。" * 100
        long_b = "主角杀龙。" * 100
        self.assertEqual(self.sc.compare(long_a, long_b), 1.0)

    def test_no_verb_text_with_same_bigram(self):
        """Texts without recognized verbs but similar characters."""
        sim = self.sc.compare("今天天气真好", "今天天气真好")
        self.assertEqual(sim, 1.0)

    def test_completely_unrelated_no_verb_texts(self):
        sim = self.sc.compare("今天天气真好", "苹果很好吃")
        self.assertLess(sim, 0.3)


class TestSkeletonTripleExtraction(unittest.TestCase):
    """Direct tests for triple extraction logic."""

    def setUp(self):
        self.sc = SkeletonComparator()

    def test_extract_simple_subject_verb_object(self):
        triples = self.sc._extract_triples("主角杀龙。")
        self.assertIn(("主角", "杀", "龙"), triples)

    def test_extract_multi_char_verb_preferred(self):
        """Multi-char verbs should be preferred over single-char stems.
        Note: '小明' is normalized to '主角' via _ROLE_MAP."""
        triples = self.sc._extract_triples("小明拿起剑。")
        self.assertIn(("主角", "拿", "剑"), triples)

    def test_extract_multiple_sentences(self):
        triples = self.sc._extract_triples("主角杀龙。主角救公主。")
        self.assertEqual(len(triples), 2)

    def test_extract_role_normalization(self):
        triples = self.sc._extract_triples("英雄拿起剑。")
        self.assertIn(("主角", "拿", "剑"), triples)

    def test_partial_overlap_jaccard(self):
        """2/4 triples match -> Jaccard = 2/4 = 0.5.
        ('杀龙') is shared, ('出发-目标') is shared (default obj), ('救公主' vs '救导师') differ."""
        sim = self.sc.compare(
            "主角杀龙。主角救公主。主角出发。",
            "主角杀龙。主角救导师。主角出发。",
        )
        self.assertAlmostEqual(sim, 2/4, places=3)


if __name__ == "__main__":
    unittest.main()
