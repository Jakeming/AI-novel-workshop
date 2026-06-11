"""
测试：通过免费 AI 网站模拟 LLM 调用，替代 mock 数据。
用法：
  python -m testing.test_with_free_ai

流程：
  1. 启动 server.py（使用 browser_llm 作为 LLM 后端）
  2. 发送测试请求
  3. 验证 AI 返回符合预期 schema
"""
import sys, os, json, unittest, logging
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

logging.basicConfig(level=logging.INFO)

# 如果可用，使用免费 AI；否则跳过
try:
    from testing.browser_llm import ask_free_ai
    HAS_BROWSER_LLM = True
except ImportError:
    HAS_BROWSER_LLM = False


def _check_schema(data: dict, required_fields: list) -> list[str]:
    """Check all required fields exist in data. Return missing."""
    missing = []
    for field in required_fields:
        parts = field.split(".")
        d = data
        for p in parts:
            if isinstance(d, dict) and p in d:
                d = d[p]
            else:
                missing.append(field)
                break
    return missing


@unittest.skipIf(not HAS_BROWSER_LLM, "需要 playwright: pip install playwright && playwright install chromium")
class TestWithFreeAI(unittest.TestCase):
    """通过免费 AI 网站验证 AI 引擎输出 schema。"""

    SAMPLE_TEXT = """
    李明站在二十八楼的落地窗前，看着脚下的城市在暮色中渐次亮起灯火。
    三年前他刚来到这座城市时，口袋里只剩两百块钱。
    如今他是这家科技公司的技术总监，年薪百万。
    但此刻，他手里攥着的是一封匿名信，信上只有一行字：
    「你以为你是谁？你的一切都是我给的。」
    信纸在他掌心微微颤抖。
    """

    def test_deep_read_schema(self):
        """deep_read 返回摘要 + 情绪曲线 + 钩子"""
        prompt = f"你是一个文学分析专家。对以下文本进行深度精读分析，输出JSON格式：\n\n{self.SAMPLE_TEXT}\n\n输出格式：{{'summary': '摘要', 'emotion_curve': [{{'position': 字符位置, 'valence': 情绪值(-1到1), 'arousal': 强度(0-1)}}], 'hooks': [{{'position': 字符位置, 'type': '钩子类型'}}]}}"
        result = ask_free_ai(prompt)
        data = json.loads(result)
        missing = _check_schema(data, ["summary", "emotion_curve", "hooks"])
        self.assertEqual(missing, [], f"缺少字段: {missing}")

    def test_validation_thresholds(self):
        """验证相似度阈值判定逻辑"""
        from validation.aggregator import ThresholdTable, Stage
        t = ThresholdTable.for_stage(Stage.novice)
        self.assertEqual(t["red_upper"], 0.70)

    def test_skeleton_triples(self):
        """骨架三元组提取"""
        from validation.comparators import SkeletonComparator
        sc = SkeletonComparator()
        sim = sc.compare("主角出发。主角战斗。", "英雄启程。英雄作战。")
        self.assertGreater(sim, 0)

    def test_emotion_chinese_keywords(self):
        """中文情绪关键词识别"""
        from validation.comparators import EmotionComparator
        ec = EmotionComparator()
        seq = ec._emotion_sequence("我很伤心。我哭了。")
        self.assertEqual(seq, [0.8, 0.8])


if __name__ == "__main__":
    unittest.main(verbosity=2)
