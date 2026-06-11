"""
test_embedding.py — TDD for EmbeddingComparator.
Tests _dummy_embed, _cosine, and compare().
"""
import sys, os, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import importlib
EmbeddingComparator = importlib.import_module("validation.comparators").EmbeddingComparator


class TestCosineSimilarity(unittest.TestCase):
    """Direct tests for static _cosine method."""

    def setUp(self):
        self.ec = EmbeddingComparator()

    def test_identical_vectors(self):
        sim = self.ec._cosine([1.0, 2.0], [1.0, 2.0])
        self.assertAlmostEqual(sim, 1.0)

    def test_opposite_vectors(self):
        sim = self.ec._cosine([1.0, 0.0], [-1.0, 0.0])
        self.assertAlmostEqual(sim, -1.0)

    def test_orthogonal_vectors(self):
        sim = self.ec._cosine([1.0, 0.0], [0.0, 1.0])
        self.assertAlmostEqual(sim, 0.0)

    def test_zero_vector(self):
        sim = self.ec._cosine([0.0, 0.0], [1.0, 0.0])
        self.assertEqual(sim, 0.0)

    def test_both_zero_vectors(self):
        sim = self.ec._cosine([0.0, 0.0], [0.0, 0.0])
        self.assertEqual(sim, 0.0)


class TestDummyEmbed(unittest.TestCase):
    """Tests for the fallback embedding function."""

    def setUp(self):
        self.ec = EmbeddingComparator()

    def test_returns_single_element_list(self):
        emb = self.ec._dummy_embed("hello")
        self.assertEqual(len(emb), 1)
        self.assertGreaterEqual(emb[0], 0.0)
        self.assertLessEqual(emb[0], 1.0)

    def test_deterministic_same_input(self):
        e1 = self.ec._dummy_embed("test text")
        e2 = self.ec._dummy_embed("test text")
        self.assertEqual(e1, e2)

    def test_different_inputs_different_embeddings(self):
        e1 = self.ec._dummy_embed("hello")
        e2 = self.ec._dummy_embed("world")
        self.assertNotEqual(e1, e2)

    def test_empty_string(self):
        emb = self.ec._dummy_embed("")
        self.assertEqual(len(emb), 1)


class TestEmbeddingCompare(unittest.TestCase):
    """End-to-end tests for compare method.
    Note: default _dummy_embed uses 1D hash which always gives cos=1.0
    for positive values. Use custom embed for meaningful comparison."""

    def setUp(self):
        def multi_dim_embed(text):
            h = hash(text)
            return [1.0, float(h % 1000) / 500.0 - 1.0, 0.5]
        self.ec = EmbeddingComparator(embed_fn=multi_dim_embed)

    def test_identical_texts(self):
        sim = self.ec.compare("考研落榜", "考研落榜")
        self.assertAlmostEqual(sim, 1.0)

    def test_very_different_texts(self):
        sim = self.ec.compare("aaaa", "bbbb")
        self.assertLess(sim, 1.0)


class TestDefaultDummyEmbed(unittest.TestCase):
    """Document the behavior of the default dummy embed."""

    def test_dummy_embed_always_returns_1_for_positive(self):
        """Known limitation: 1D hash embed always gives cos=1.0 for any
        non-zero positive inputs because dot/(norm_a*norm_b) = 1.0."""
        ec = EmbeddingComparator()
        sim = ec.compare("anything", "completely different")
        self.assertAlmostEqual(sim, 1.0)


class TestEmbeddingCustomFn(unittest.TestCase):
    """Tests with custom embedding function injection."""

    def test_custom_embed_fn(self):
        def fake_embed(text):
            return [1.0, 0.0] if text == "same" else [0.0, 1.0]
        ec = EmbeddingComparator(embed_fn=fake_embed)
        sim_same = ec.compare("same", "same")
        sim_diff = ec.compare("same", "different")
        self.assertAlmostEqual(sim_same, 1.0)
        self.assertEqual(sim_diff, 0.0)


if __name__ == "__main__":
    unittest.main()
