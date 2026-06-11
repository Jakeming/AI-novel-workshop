"""
test_db.py — TDD for SqliteDB adapter.
Tests user CRUD, session CRUD, draft save/get, skeleton save, inspiration save.
Uses temporary SQLite databases cleaned up after each test.
"""
import sys, os, unittest, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import importlib
SqliteDB = importlib.import_module("core.db").SqliteDB


class TempDbMixin:
    """Mixin that creates a temporary DB and cleans up even on Windows."""

    def setUp(self):
        self.tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
        self.tmp.close()
        self.db = SqliteDB(self.tmp.name)

    def tearDown(self):
        try:
            self.db._conn.close()
        except Exception:
            pass
        for _ in range(10):
            try:
                os.unlink(self.tmp.name)
                for ext in ("-wal", "-shm"):
                    p = self.tmp.name + ext
                    if os.path.exists(p):
                        os.unlink(p)
                return
            except PermissionError:
                time.sleep(0.05)


class TestSqliteDBUser(TempDbMixin, unittest.TestCase):
    """User CRUD operations."""

    def test_create_and_get_user(self):
        uid = self.db.create_user("test_user")
        user = self.db.get_user(uid)
        self.assertIsNotNone(user)
        self.assertEqual(user["username"], "test_user")
        self.assertEqual(user["stage"], "novice")

    def test_get_nonexistent_user(self):
        user = self.db.get_user(9999)
        self.assertIsNone(user)

    def test_create_duplicate_username_raises(self):
        self.db.create_user("unique")
        with self.assertRaises(Exception):
            self.db.create_user("unique")

    def test_update_user_stage(self):
        uid = self.db.create_user("stage_test")
        self.db.update_user_stage(uid, "growing")
        user = self.db.get_user(uid)
        self.assertEqual(user["stage"], "growing")

    def test_get_user_by_username(self):
        self.db.create_user("find_me")
        user = self.db.get_user_by_username("find_me")
        self.assertIsNotNone(user)
        self.assertEqual(user["username"], "find_me")


class TestSqliteDBSession(TempDbMixin, unittest.TestCase):
    """Session CRUD operations."""

    def setUp(self):
        super().setUp()
        self.uid = self.db.create_user("session_tester")

    def test_create_session(self):
        sid = self.db.create_session(self.uid, "测试文章")
        self.assertGreater(sid, 0)

    def test_get_session(self):
        sid = self.db.create_session(self.uid, "My Novel")
        session = self.db.get_session(sid)
        self.assertIsNotNone(session)
        self.assertEqual(session["source_title"], "My Novel")
        self.assertEqual(session["user_id"], self.uid)

    def test_get_nonexistent_session(self):
        session = self.db.get_session(9999)
        self.assertIsNone(session)

    def test_update_session_node(self):
        sid = self.db.create_session(self.uid, "Node Test")
        self.db.update_session_node(sid, 1)
        session = self.db.get_session(sid)
        self.assertIsNotNone(session["node1_completed_at"])

    def test_update_all_7_nodes(self):
        sid = self.db.create_session(self.uid, "Full Run")
        for n in range(1, 8):
            self.db.update_session_node(sid, n)
        session = self.db.get_session(sid)
        for n in range(1, 8):
            col = f"node{n}_completed_at"
            self.assertIsNotNone(session[col], f"{col} should not be None")

    def test_update_session_verdict(self):
        sid = self.db.create_session(self.uid, "Verdict Test")
        self.db.update_session_verdict(sid, "green")
        session = self.db.get_session(sid)
        self.assertEqual(session["last_verdict"], "green")

    def test_update_session_ai_output(self):
        sid = self.db.create_session(self.uid, "AI Output")
        output = {"summary": "test", "emotion_curve": []}
        self.db.update_session_ai_output(sid, "deep_read_result", output)
        session = self.db.get_session(sid)
        import json
        saved = json.loads(session["deep_read_result"])
        self.assertEqual(saved["summary"], "test")

    def test_update_session_ai_output_rejects_invalid_field(self):
        sid = self.db.create_session(self.uid, "Bad Field")
        with self.assertRaises(ValueError):
            self.db.update_session_ai_output(sid, "invalid_field", {})


class TestSqliteDBDraft(TempDbMixin, unittest.TestCase):
    """Draft save/get operations."""

    def setUp(self):
        super().setUp()
        self.uid = self.db.create_user("draft_tester")
        self.sid = self.db.create_session(self.uid, "Draft Test")

    def test_get_drafts_empty(self):
        drafts = self.db.get_drafts(self.sid)
        self.assertEqual(len(drafts), 0)

    def test_save_draft(self):
        did = self.db.save_draft(self.sid, "仿写内容测试")
        self.assertGreater(did, 0)

    def test_save_and_get_draft(self):
        self.db.save_draft(self.sid, "第一版内容")
        drafts = self.db.get_drafts(self.sid)
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["content"], "第一版内容")

    def test_save_draft_with_verdict(self):
        self.db.save_draft(self.sid, "red draft", "red")
        drafts = self.db.get_drafts(self.sid)
        self.assertEqual(drafts[0]["verdict"], "red")

    def test_multiple_drafts_increment_version(self):
        self.db.save_draft(self.sid, "v1")
        self.db.save_draft(self.sid, "v2")
        self.db.save_draft(self.sid, "v3")
        drafts = self.db.get_drafts(self.sid)
        self.assertEqual(len(drafts), 3)
        self.assertEqual(drafts[0]["version"], 1)
        self.assertEqual(drafts[2]["version"], 3)


class TestSqliteDBSkeleton(TempDbMixin, unittest.TestCase):
    """Skeleton save operations."""

    def setUp(self):
        super().setUp()
        self.uid = self.db.create_user("skeleton_tester")
        self.sid = self.db.create_session(self.uid, "Skeleton Test")

    def test_save_skeleton(self):
        kid = self.db.save_skeleton(self.sid, "触发→战斗→结局", "graph TD\nA-->B")
        self.assertGreater(kid, 0)


class TestSqliteDBInspiration(TempDbMixin, unittest.TestCase):
    """Inspiration save operations."""

    def setUp(self):
        super().setUp()
        self.uid = self.db.create_user("inspiration_tester")
        self.sid = self.db.create_session(self.uid, "Inspiration Test")

    def test_save_inspiration(self):
        iid = self.db.save_inspiration(self.uid, self.sid, "原文段落", "可迁移手法")
        self.assertGreater(iid, 0)


class TestSqliteDBProbeContext(TempDbMixin, unittest.TestCase):
    """Probe context loader."""

    def setUp(self):
        super().setUp()
        self.uid = self.db.create_user("probe_tester")

    def test_get_probe_context_for_new_user(self):
        ctx = self.db.get_probe_context(self.uid)
        self.assertIn("consecutive_failures_2h", ctx)
        self.assertEqual(ctx["consecutive_failures_2h"], 0)

    def test_get_probe_context_nonexistent_user(self):
        ctx = self.db.get_probe_context(9999)
        self.assertEqual(ctx, {})


if __name__ == "__main__":
    unittest.main()
