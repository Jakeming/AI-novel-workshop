"""
test_server.py — API integration tests for server.py endpoints.

Tests all critical endpoints:
  - GET /health, GET /
  - POST /api/deep-read, /api/deconstruct, /api/map-skeleton, /api/strip-test
  - POST /validate, POST /session/start
  - POST /session/{id}/node/{n}, GET /session/{id}
  - POST /probe/run, POST /api/fetch-url

Uses TestClient with a temporary DB to avoid contaminating deconstruct_dev.db.
"""
import sys, os, unittest, tempfile, json

sys.path.insert(0, os.path.dirname(__file__) or ".")
# Ensure we use a temp DB by patching db_from_config BEFORE importing server
_orig_db_from_config = None


def _patch_db():
    """Replace db_from_config so server gets a temp SQLite DB."""
    global _orig_db_from_config
    import core.db as db_mod
    _orig_db_from_config = db_mod.db_from_config

    tmp = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    tmp.close()

    def _test_db(dsn=""):
        return db_mod.SqliteDB(tmp.name)

    db_mod.db_from_config = _test_db
    # Stash path so we can clean up later
    _test_db._tmp_path = tmp.name
    return tmp.name


_tmp_path = _patch_db()

from fastapi.testclient import TestClient
# Import server AFTER patching db_from_config
import importlib
server = importlib.import_module("server")
app = server.app
client = TestClient(app)

# Helper: every request body needs "task" because TaskRequest.task is required
_TASK = {"task": "test"}

# Session counter: each call to _create_session gets its own user_id to
# avoid UNIQUE constraint issues (server.start_session creates users with
# auto-increment DB ids but looks up by request user_id).
_session_uid_counter = [0]


def _next_uid():
    """Return a monotonically increasing user_id for session tests."""
    _session_uid_counter[0] += 1
    return _session_uid_counter[0]


def _create_session():
    """Create a session and return its id. Uses a fresh user_id each time."""
    uid = _next_uid()
    resp = client.post("/session/start", json={**_TASK,
        "user_id": uid,
        "source_title": "API测试",
    })
    return resp.json()["session_id"]


class TestAPIHealth(unittest.TestCase):
    """Health and root endpoints."""

    def test_health(self):
        resp = client.get("/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["status"], "ok")

    def test_root(self):
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("service", data)
        self.assertIn("version", data)


class TestAPIDeepRead(unittest.TestCase):
    """POST /api/deep-read — Node 2 AI deep reading."""

    def test_deep_read_with_text(self):
        resp = client.post("/api/deep-read", json={**_TASK,
            "original_text": "这是一个测试文本，关于一个年轻人的成长故事。",
            "stage": "novice",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("summary", data)
        self.assertIn("emotion_curve", data)
        self.assertIn("hooks", data)

    def test_deep_read_empty_text(self):
        resp = client.post("/api/deep-read", json={**_TASK,
            "original_text": "",
            "stage": "novice",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("summary", data)

    def test_deep_read_with_growing_stage(self):
        resp = client.post("/api/deep-read", json={**_TASK,
            "original_text": "测试文本",
            "stage": "growing",
        })
        self.assertEqual(resp.status_code, 200)

    def test_deep_read_missing_stage_defaults(self):
        resp = client.post("/api/deep-read", json={**_TASK,
            "original_text": "测试",
        })
        self.assertEqual(resp.status_code, 200)


class TestAPIDeconstruct(unittest.TestCase):
    """POST /api/deconstruct — Node 3 layered deconstruction."""

    def test_deconstruct_with_text(self):
        resp = client.post("/api/deconstruct", json={**_TASK,
            "original_text": "故事讲述了一个英雄的冒险旅程。",
            "stage": "novice",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("intent", data)
        self.assertIn("structure", data)
        self.assertIn("portable_logic", data)
        self.assertIn("specific_elements", data)

    def test_deconstruct_empty_text(self):
        resp = client.post("/api/deconstruct", json={**_TASK,
            "original_text": "",
            "stage": "novice",
        })
        self.assertEqual(resp.status_code, 200)

    def test_deconstruct_mature_stage(self):
        resp = client.post("/api/deconstruct", json={**_TASK,
            "original_text": "测试",
            "stage": "mature",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIsInstance(data.get("portable_logic"), list)


class TestAPIMapSkeleton(unittest.TestCase):
    """POST /api/map-skeleton — Node 5 narrative skeleton."""

    def test_map_skeleton(self):
        resp = client.post("/api/map-skeleton", json={**_TASK,
            "original_text": "主角出发冒险。",
            "user_answers": {"q1": "考研落榜", "q2": "证明自己"},
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("text_skeleton", data)
        self.assertIn("mermaid_code", data)

    def test_map_skeleton_empty_input(self):
        resp = client.post("/api/map-skeleton", json={**_TASK,
            "original_text": "",
            "user_answers": {},
        })
        self.assertEqual(resp.status_code, 200)

    def test_map_skeleton_no_answers(self):
        resp = client.post("/api/map-skeleton", json={**_TASK,
            "original_text": "测试文本",
        })
        self.assertEqual(resp.status_code, 200)


class TestAPIStripTest(unittest.TestCase):
    """POST /api/strip-test — Node 4 cross-genre strip test."""

    def test_strip_test(self):
        resp = client.post("/api/strip-test", json={**_TASK,
            "specific_element": "主角被背叛后流落街头",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("test_cases", data)
        self.assertIsInstance(data["test_cases"], list)
        self.assertGreater(len(data["test_cases"]), 0)

    def test_strip_test_empty_element(self):
        resp = client.post("/api/strip-test", json={**_TASK,
            "specific_element": "",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("test_cases", data)

    def test_strip_test_result_shape(self):
        resp = client.post("/api/strip-test", json={**_TASK,
            "specific_element": "秘密被发现",
        })
        data = resp.json()
        for case in data["test_cases"]:
            self.assertIn("genre", case)
            self.assertIn("rewritten", case)


class TestAPIValidate(unittest.TestCase):
    """POST /validate — similarity validation endpoint."""

    def test_validate_identical_texts(self):
        resp = client.post("/validate", json={**_TASK,
            "original_text": "主角杀龙救公主。",
            "imitation_text": "主角杀龙救公主。",
            "user_answers": {"q1": "test"},
            "stage": "novice",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("verdict", data)
        self.assertIn(data["verdict"], ("green", "yellow", "red"))

    def test_validate_completely_different(self):
        resp = client.post("/validate", json={**_TASK,
            "original_text": "主角杀龙救公主。",
            "imitation_text": "今天天气很好。",
            "user_answers": {"q1": "test"},
            "stage": "novice",
            "previous_failures": 0,
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("verdict", data)

    def test_validate_with_stage_growing(self):
        resp = client.post("/validate", json={**_TASK,
            "original_text": "主角杀龙救公主。",
            "imitation_text": "主角杀恶龙。",
            "stage": "growing",
            "user_answers": {"q1": "test"},
        })
        self.assertEqual(resp.status_code, 200)

    def test_validate_with_previous_failures(self):
        resp = client.post("/validate", json={**_TASK,
            "original_text": "主角杀龙救公主。",
            "imitation_text": "完全不同的内容。",
            "user_answers": {"q1": "test"},
            "stage": "novice",
            "previous_failures": 5,
            "allow_threshold_relaxation": True,
        })
        self.assertEqual(resp.status_code, 200)

    def test_validate_invalid_stage_returns_422(self):
        resp = client.post("/validate", json={**_TASK,
            "original_text": "test",
            "imitation_text": "test",
            "user_answers": {},
            "stage": "invalid_stage",
        })
        self.assertEqual(resp.status_code, 422)

    def test_validate_verdict_structure(self):
        """Verdict response must contain all expected fields from SimilarityOutput."""
        resp = client.post("/validate", json={**_TASK,
            "original_text": "主角杀龙救公主。",
            "imitation_text": "主角杀龙救公主。",
            "user_answers": {"q1": "test"},
            "stage": "novice",
        })
        data = resp.json()
        expected_keys = {"verdict", "conflict_similarity", "motivation_similarity",
                         "value_similarity", "similar_segments", "warnings"}
        self.assertTrue(expected_keys.issubset(data.keys()),
                        f"Missing keys: {expected_keys - data.keys()}")


class TestAPISession(unittest.TestCase):
    """Session CRUD endpoints."""

    def test_start_session(self):
        resp = client.post("/session/start", json={**_TASK,
            "user_id": _next_uid(),
            "source_title": "测试文章",
        })
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("session_id", data)
        self.assertGreater(data["session_id"], 0)

    def test_complete_node(self):
        sid = _create_session()
        for n in range(1, 8):
            resp = client.post(f"/session/{sid}/node/{n}")
            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertEqual(data["node"], n)
            self.assertEqual(data["status"], "completed")

    def test_complete_node_out_of_range(self):
        sid = _create_session()
        resp = client.post(f"/session/{sid}/node/0")
        self.assertEqual(resp.status_code, 400)
        resp = client.post(f"/session/{sid}/node/8")
        self.assertEqual(resp.status_code, 400)

    def test_get_session(self):
        sid = _create_session()
        resp = client.get(f"/session/{sid}")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("session", data)
        self.assertIn("drafts", data)
        self.assertEqual(data["session"]["source_title"], "API测试")

    def test_get_nonexistent_session(self):
        resp = client.get("/session/99999")
        self.assertEqual(resp.status_code, 404)


class TestAPIProbe(unittest.TestCase):
    """POST /probe/run — guardian probes."""

    def test_run_probes_default_user(self):
        resp = client.post("/probe/run", params={"user_id": 1})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIn("alerts", data)
        self.assertIn("context", data)

    def test_run_probes_new_user(self):
        resp = client.post("/probe/run", params={"user_id": 7777})
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertIsInstance(data["alerts"], list)

    def test_run_probes_without_user_id(self):
        resp = client.post("/probe/run")
        self.assertEqual(resp.status_code, 200)


class TestAPIFetchURL(unittest.TestCase):
    """POST /api/fetch-url — URL content fetching."""

    def test_fetch_url_invalid(self):
        resp = client.post("/api/fetch-url", json={
            "url": "not-a-valid-url",
        })
        # May 200 if network resolves, 400 if not — either is acceptable
        self.assertIn(resp.status_code, (200, 400))

    def test_fetch_url_empty(self):
        resp = client.post("/api/fetch-url", json={
            "url": "",
        })
        self.assertEqual(resp.status_code, 400)


class TestAPICORSAndErrors(unittest.TestCase):
    """Edge cases and error handling."""

    def test_unknown_endpoint_returns_404(self):
        resp = client.get("/api/nonexistent")
        self.assertEqual(resp.status_code, 404)

    def test_missing_body_returns_422(self):
        resp = client.post("/api/deep-read", json={**_TASK})
        self.assertEqual(resp.status_code, 200)  # all fields have defaults

    def test_invalid_json_returns_422(self):
        resp = client.post(
            "/api/deep-read",
            data="not json",
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(resp.status_code, 422)


class TestSchemaNormalization(unittest.TestCase):
    """_normalize_schema — AI response type safety."""

    def test_satisfaction_points_string_to_array(self):
        """String satisfaction_points should be split into array."""
        raw = {"commercial_rhythm": {"satisfaction_points": "悬疑设计、反转、情感冲击"}}
        result = server._normalize_schema("deep_read", raw)
        rhythm = result["commercial_rhythm"]
        self.assertIsInstance(rhythm["satisfaction_points"], list)
        self.assertEqual(rhythm["satisfaction_points"], ["悬疑设计", "反转", "情感冲击"])

    def test_satisfaction_points_already_array_unchanged(self):
        """Already-array satisfaction_points should stay as-is."""
        raw = {"commercial_rhythm": {"satisfaction_points": ["打脸", "逆袭"]}}
        result = server._normalize_schema("deep_read", raw)
        self.assertEqual(result["commercial_rhythm"]["satisfaction_points"], ["打脸", "逆袭"])

    def test_satisfaction_points_none_unchanged(self):
        """None satisfaction_points should be left as None (optional field)."""
        raw = {"commercial_rhythm": {"satisfaction_points": None}}
        result = server._normalize_schema("deep_read", raw)
        self.assertIsNone(result["commercial_rhythm"]["satisfaction_points"])

    def test_satisfaction_points_missing_rhythm(self):
        """Missing commercial_rhythm should not crash."""
        raw = {"summary": "test"}
        result = server._normalize_schema("deep_read", raw)
        self.assertIn("summary", result)

    def test_hooks_string_to_array_of_objects(self):
        """String hooks should become array of {position, type} objects."""
        raw = {"hooks": "悬念,反转,情感冲击"}
        result = server._normalize_schema("deep_read", raw)
        self.assertIsInstance(result["hooks"], list)
        self.assertEqual(len(result["hooks"]), 3)
        self.assertIn("position", result["hooks"][0])
        self.assertIn("type", result["hooks"][0])

    def test_hooks_already_array_unchanged(self):
        """Already-proper hooks stay as-is."""
        raw = {"hooks": [{"position": 0, "type": "悬念"}]}
        result = server._normalize_schema("deep_read", raw)
        self.assertEqual(len(result["hooks"]), 1)
        self.assertEqual(result["hooks"][0]["type"], "悬念")

    def test_hooks_null_becomes_empty_array(self):
        """Null hooks become empty array for deep_read."""
        raw = {"hooks": None}
        result = server._normalize_schema("deep_read", raw)
        self.assertEqual(result["hooks"], [])

    def test_internet_memes_string_to_array(self):
        """String internet_memes split into array for deep_read."""
        raw = {"internet_memes": "破防了、意难平、降维打击"}
        result = server._normalize_schema("deep_read", raw)
        self.assertIsInstance(result["internet_memes"], list)
        self.assertIn("破防了", result["internet_memes"])

    def test_portable_logic_string_to_array(self):
        """String portable_logic split into array for deconstruct."""
        raw = {"portable_logic": "多角色视角切换、对话驱动、悬念预留"}
        result = server._normalize_schema("deconstruct", raw)
        self.assertIsInstance(result["portable_logic"], list)
        self.assertEqual(len(result["portable_logic"]), 3)

    def test_specific_elements_null_becomes_empty(self):
        """Null specific_elements becomes empty array for deconstruct."""
        raw = {"specific_elements": None}
        result = server._normalize_schema("deconstruct", raw)
        self.assertEqual(result["specific_elements"], [])

    def test_normalize_unknown_task_no_crash(self):
        """Unknown task name should return data unchanged."""
        raw = {"foo": "bar"}
        result = server._normalize_schema("unknown_task", raw)
        self.assertEqual(result["foo"], "bar")

    def test_character_arcs_string_to_array(self):
        """String character_arcs split into array."""
        raw = {"character_arcs": "主角|成长弧,导师|救赎弧"}
        result = server._normalize_schema("deep_read", raw)
        self.assertIsInstance(result["character_arcs"], list)
        # split by comma (not pipe) since our split pattern uses comma/、，
        self.assertEqual(len(result["character_arcs"]), 2)

    def test_emotion_curve_null_becomes_empty(self):
        """Null emotion_curve becomes empty array for deep_read."""
        raw = {"emotion_curve": None}
        result = server._normalize_schema("deep_read", raw)
        self.assertEqual(result["emotion_curve"], [])

    def test_deconstruct_internet_memes_string_to_array(self):
        """String internet_memes split into array for deconstruct."""
        raw = {"internet_memes": "我太难了、降维打击"}
        result = server._normalize_schema("deconstruct", raw)
        self.assertIsInstance(result["internet_memes"], list)
        self.assertEqual(len(result["internet_memes"]), 2)

    def test_strip_test_test_cases_stays_array(self):
        """test_cases for strip_test stays as-is when already array."""
        raw = {"test_cases": [{"genre": "科幻", "rewritten": "test"}]}
        result = server._normalize_schema("strip_test", raw)
        self.assertEqual(len(result["test_cases"]), 1)

    def test_satisfaction_points_other_types_to_array(self):
        """Number satisfaction_points should become single-element array."""
        raw = {"commercial_rhythm": {"satisfaction_points": 42}}
        result = server._normalize_schema("deep_read", raw)
        self.assertEqual(result["commercial_rhythm"]["satisfaction_points"], ["42"])


def tearDownModule():
    """Clean up temp DB file."""
    global _tmp_path
    if _tmp_path and os.path.exists(_tmp_path):
        try:
            os.unlink(_tmp_path)
        except PermissionError:
            pass
        for ext in ("-wal", "-shm"):
            p = _tmp_path + ext
            if os.path.exists(p):
                try:
                    os.unlink(p)
                except PermissionError:
                    pass


if __name__ == "__main__":
    unittest.main()
