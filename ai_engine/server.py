"""
server.py — FastAPI server for Deconstruct Studio AI Engine.
Uses configurable DB (SQLite dev / PostgreSQL prod).
"""
import os, logging, urllib.request, json, re, random, sys, asyncio
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

# 确保项目根目录在 sys.path 中（兼容 uvicorn 和直接运行两种方式）
_project_root = str(Path(__file__).resolve().parent.parent)
if _project_root not in sys.path:
    sys.path.insert(0, _project_root)
_ai_engine_root = str(Path(__file__).resolve().parent)
if _ai_engine_root not in sys.path:
    sys.path.insert(0, _ai_engine_root)

from models.schemas import Stage, SimilarityInput
from validation.service import ValidationService
from core.llm import LLM
import tasks.prompts  # noqa: F401 — loads @register_prompt decorators
from core.db import db_from_config
from core.chunker import ChunkedProcessor, CHUNK_SIZE
from probe.context import ProbeContextLoader, ProbeContext
from probe.context import RejectionLoopProbe, InspirationPollutionProbe
from probe.context import SkeletonDiversityProbe, AbuseProbe, RateLimitProbe

# 发布模块集成
try:
    from publish.server import (
        init_publish_module,
        start_scheduler,
        stop_scheduler,
        publish_router,
    )
    _PUBLISH_ENABLED = True
except ImportError:
    _PUBLISH_ENABLED = False
    _log = logging.getLogger(__name__)
    _log.warning("Publish module not available (publish/ directory missing?)")

_log = logging.getLogger(__name__)
app = FastAPI(title="Deconstruct Studio AI Engine", version="0.2.0")

# --- Sentence splitting (respects quoted dialogue) ---

def _split_sentences(text: str) -> list[str]:
    """Split text into sentences, preserving quoted dialogue integrity.

    Periods / exclamation / question marks inside "" (Chinese double quotes)
    are treated as part of the quoted speech, NOT as sentence boundaries.
    Newlines and unquoted delimiters still split normally.
    """
    if not text:
        return []

    sentences = []
    start = 0
    in_quotes = False
    quote_chars = {'"', '\u201c', '\u201d'}  # " and ""

    for i, ch in enumerate(text):
        if ch in quote_chars:
            # \u201c = left double quote (enters quote), \u201d = right (exits);
            # plain " toggles for compatibility
            if ch == '\u201c':
                in_quotes = True
            elif ch == '\u201d':
                in_quotes = False
            else:
                in_quotes = not in_quotes
            continue

        if ch in '。！？\n.!?' and not in_quotes:
            sent = text[start:i].strip()
            if sent:
                sentences.append(sent)
            start = i + 1

    # Last segment
    if start < len(text):
        last = text[start:].strip()
        if last:
            sentences.append(last)

    return sentences


# --- Dynamic fallback: generates input-aware mock data ---

def _generate_fallback_dict(task_name: str, original_text: str) -> dict:
    """Generate fallback data that varies based on input text characteristics.

    This allows the frontend to demonstrate dynamic behavior even without
    an LLM API key. The output reflects the input's length, sentence structure,
    and keywords — not just static template text.
    """
    if not original_text:
        return dict(FALLBACK.get(task_name, {}))

    text = original_text.strip()
    char_count = len(text)
    sents = _split_sentences(text)
    sent_count = max(len(sents), 1)

    first_sent = sents[0][:80] if sents else ""
    has_dialogue = "说" in text or "道" in text

    # Guess genre from keywords
    genre_keywords = {
        "科幻": ["未来", "科技", "星际", "AI", "机器", "量子", "宇宙", "飞船"],
        "奇幻": ["魔法", "龙", "精灵", "剑", "巫师", "咒语", "传说", "神"],
        "都市": ["城市", "公司", "办公室", "地铁", "咖啡", "手机", "电脑", "职场"],
        "古风": ["皇宫", "将军", "皇上", "殿下", "公子", "小姐", "江湖"],
        "悬疑": ["谋杀", "侦探", "线索", "尸体", "凶手", "秘密", "消失"],
        "言情": ["爱", "喜欢", "心", "吻", "拥抱", "眼泪", "思念"],
    }
    detected_genres = [g for g, kws in genre_keywords.items() if any(kw in text for kw in kws)]
    primary_genre = detected_genres[0] if detected_genres else "都市"

    # Emotion curve: distribute points across text
    random.seed(hash(text) % (2**31))  # deterministic from text content
    positions = sorted(set([0] + random.sample(range(0, max(1, char_count)), min(7, char_count)) + [char_count - 1]))[:10]
    emotion_curve = []
    for i, p in enumerate(positions):
        v = round(random.uniform(-0.8, 0.9), 2)
        a = round(random.uniform(0.2, 1.0), 2)
        emotion_curve.append({"position": p, "valence": v, "arousal": a})

    # Hooks at key positions
    hook_types = ["悬念", "冲突爆发", "情感冲击", "反转", "伏笔", "高潮"]
    step = max(1, sent_count // 6)
    hooks = []
    for i in range(step, sent_count, step):
        si = min(i, sent_count - 1)
        pos = text.find(sents[si])
        if pos > 0:
            hooks.append({"position": pos, "type": hook_types[len(hooks) % len(hook_types)]})

    # Internet memes from dialogue or genre defaults
    internet_memes = []
    for phrase in re.findall(r'[""]([^""]{4,20})[""]', text)[:3]:
        pos = text.find(phrase)
        if pos > 0:
            internet_memes.append({"term": phrase[:10], "position": pos,
                "explanation": f"角色关键台词，反映{primary_genre}题材语言风格", "type": "文本热梗"})
    if not internet_memes:
        gm = {"科幻": [{"term": "降维打击", "type": "跨作品梗"}],
              "古风": [{"term": "意难平", "type": "网络热词"}],
              "都市": [{"term": "破防了", "type": "社会热梗"}]}
        internet_memes = gm.get(primary_genre, [{"term": "我太难了", "type": "社会热梗"}])

    # Story framework
    frameworks = {
        "科幻": "赛博朋克式觉醒：日常→异常发现→系统对抗→真相揭露",
        "奇幻": "英雄之旅变形版：以'突变'开场切入核心冲突",
        "都市": "都市现实向：日常切片→危机触发→挣扎求存→和解/突围",
        "古风": "古典叙事：起（命运转折）→承（暗流）→转（生死抉择）→合（因果）",
        "悬疑": "多线叙事：案件调查→主角秘密→交会爆发→反转结局",
        "言情": "情感递进：相遇→冲突→误解→和解→升华",
    }
    story_framework = frameworks.get(primary_genre, "经典三幕式：建置→对抗→解决")

    # Character arcs
    chars = list(set(re.findall(r'[（(]?([一-鿿]{2,4})[）)]', text)))[:3] or ["主角", "配角"]
    character_arcs = [{"character": c, "arc_type": t,
        "description": f"从{random.choice(['迷茫','天真','逃避'])}到{random.choice(['坚定','成熟','担当'])}"}
        for c, t in zip(chars, ["成长弧", "救赎弧", "蜕变弧"])]

    word_count = len(text.replace(" ", ""))
    first_30 = first_sent[:30]

    if task_name == "deep_read":
        return {
            "summary": f"本文共{word_count}字，风格偏向{primary_genre}题材。"
                       f"以「{first_30}」开篇，{has_dialogue and '含大量对话' or '以叙述为主'}。"
                       f"核心围绕{detected_genres[0] if detected_genres else '人性'}主题展开。",
            "emotion_curve": emotion_curve,
            "hooks": hooks[:6],
            "internet_memes": internet_memes[:3],
            "story_framework": story_framework,
            "character_arcs": character_arcs[:3],
            "core_setting": {"type": primary_genre, "name": f"{primary_genre}世界观",
                "description": f"基于{primary_genre}题材的核心设定"},
            "opening_hook": {"type": random.choice(["冲突直击", "悬念设问", "氛围渲染"]),
                "description": f"开篇以「{first_30}」切入", "effectiveness": random.choice(["强", "较强"])},
            "commercial_rhythm": {
                "climax_spacing": f"每{max(200, char_count // 5)}字小高潮",
                "satisfaction_points": [f"{primary_genre}爽点", "身份揭露", "实力碾压"],
                "cliffhanger_density": "密集" if sent_count > 6 else "适中",
                "climax_density": f"{max(2, char_count // 3000)}-{max(3, char_count // 1500)}次/万字",
                "satisfaction_pattern": random.choice(["压抑-释放循环", "阶梯式升级"]),
                "cliffhanger_technique": random.choice(["章末必有未解谜题", "预告式威胁铺垫"]),
            },
        }
    elif task_name == "deconstruct":
        portable = [f"{primary_genre}题材典型开局手法",
            f"{'对话驱动' if has_dialogue else '叙事驱动'}的情节推进"]
        if len(chars) > 1:
            portable.append("多角色视角切换")
        specific = [s[:25] + "..." for s in sents[:3] if len(s) > 8]
        while len(specific) < 3:
            specific.append(f"{primary_genre}典型场景：第{len(specific)+1}段提炼")
        return {
            "intent": f"通过{primary_genre}框架探讨{random.choice(['命运与选择','成长代价','真相谎言'])}",
            "structure": f"开篇（{sents[0][:20] if sents else '引入'}）→ "
                        f"高潮（{sents[len(sents)//2][:20] if sents else '转折'}）→ "
                        f"收束（{sents[-1][:20] if sents else '闭环'}）",
            "portable_logic": portable[:6], "specific_elements": specific[:6],
            "internet_memes": internet_memes[:3], "story_framework": story_framework,
            "character_arcs": character_arcs[:3],
            "core_setting": {"type": primary_genre, "design_logic": f"以「{first_30}」为核心切入点",
                "uniqueness": random.choice(["蝴蝶效应连锁", "多时间线交织", "微观折射宏大"])},
            "opening_analysis": {"hook_type": random.choice(["冲突直击", "悬念设问"]),
                "mechanism": f"以「{first_30}」为引，{random.choice(['零铺垫冲突', '细节揭示背景', '对话代入'])}",
                "effectiveness": random.choice(["强", "较强"]),
                "portable_technique": random.choice(["先果后因悬念法", "日常→异常渐进法", "第一人称代入法"])},
            "commercial_rhythm": {
                "climax_density": f"{max(2, char_count//3000)}-{max(3, char_count//1500)}次/万字",
                "satisfaction_pattern": random.choice(["压抑-释放", "阶梯升级"]),
                "cliffhanger_technique": random.choice(["章末谜题", "预告铺垫"]),
            },
        }
    elif task_name == "map_skeleton":
        return {
            "text_skeleton": f"触发（{sents[0][:15] if sents else '开头'}）→ "
                           f"发展（{sents[len(sents)//3][:15] if len(sents)>2 else '推进'}）→ "
                           f"转折（{sents[2*len(sents)//3][:15] if len(sents)>4 else '冲突'}）→ "
                           f"闭环（{sents[-1][:15] if sents else '结局'}）",
            "mermaid_code": f"graph TD\n  A[{sents[0][:12] if sents else '开端'}] -->"
                          f" B[{sents[len(sents)//3][:12] if len(sents)>2 else '发展'}] -->"
                          f" C[{sents[2*len(sents)//3][:12] if len(sents)>4 else '高潮'}] -->"
                          f" D[结局]\n",
        }
    elif task_name == "strip_test":
        return {"test_cases": [
            {"genre": "科幻", "rewritten": f"量子网络失效瞬间，{first_30}发现自己被困在多重宇宙裂缝中。"},
            {"genre": "校园", "rewritten": f"高考倒计时，{first_30}在考场外遇到改变命运的人。"},
            {"genre": "古风", "rewritten": f"御书房内，圣旨宣读：{first_30}被赐婚敌国质子。"},
        ]}
    return dict(FALLBACK.get(task_name, {}))


# --- Static fallback data for dev/demo mode (no API key) ---
FALLBACK = {
    "deep_read": {
        "summary": "本文讲述了一个出身卑微的年轻人，在历经家族覆灭、挚爱离世等重大打击后，凭借坚韧意志一步步崛起，最终在乱世中建立新秩序的故事。核心立意是：在极端逆境中，人性的选择比能力更能决定命运走向。",
        "emotion_curve": [
            {"position": 0, "valence": 0.3, "arousal": 0.4},
            {"position": 500, "valence": -0.6, "arousal": 0.7},
            {"position": 1000, "valence": 0.1, "arousal": 0.5},
            {"position": 1500, "valence": -0.8, "arousal": 0.9},
            {"position": 2000, "valence": -0.3, "arousal": 0.6},
            {"position": 2500, "valence": 0.5, "arousal": 0.5},
            {"position": 3000, "valence": 0.8, "arousal": 0.3},
        ],
        "hooks": [
            {"position": 50, "type": "悬念"},
            {"position": 800, "type": "冲突爆发"},
            {"position": 1500, "type": "情感冲击"},
            {"position": 2800, "type": "反转"},
        ],
        "internet_memes": [
            {"term": "我太难了", "position": 200, "explanation": "网络流行语梗，增加人物亲和力", "type": "社会热梗"},
            {"term": "降维打击", "position": 1500, "explanation": "跨作品梗，源自《三体》，增强戏剧张力", "type": "跨作品梗"},
        ],
        "story_framework": "英雄之旅变形版：省略了'召唤冒险'环节，直接以'突变'开场切入核心冲突",
        "character_arcs": [
            {"character": "主角", "arc_type": "成长弧", "description": "从天真少年到铁血领袖，经历三次重大价值观崩塌"},
            {"character": "导师", "arc_type": "救赎弧", "description": "从逃避到挺身而出，完成自我和解"},
        ],
        "core_setting": {"type": "重生", "name": "记忆回溯", "description": "主角保留前世记忆重生，利用先知先觉改变命运轨迹"},
        "opening_hook": {"type": "冲突直击", "description": "开篇即家族被灭门，瞬间制造强烈情绪冲击", "effectiveness": "强"},
        "commercial_rhythm": {"climax_spacing": "每800字一个小高潮，每3000字一个大高潮", "satisfaction_points": ["打脸逆袭", "身份揭露", "实力碾压"], "cliffhanger_density": "密集"},
    },
    "deconstruct": {
        "intent": "通过极端逆境中的人性选择，探讨命运走向的核心驱动力",
        "structure": "起（家族荣耀）→ 承（突遭变故）→ 转（绝境崛起）→ 合（新秩序建立）",
        "portable_logic": [
            "主角遭受不公后奋起反抗",
            "误会经过多重铺垫后解除",
            "底层人物通过坚持获得认可",
            "绝境中遇到关键导师",
        ],
        "specific_elements": [
            "在玄武门之变当天被赐婚",
            "用ChatGPT生成一封分手信",
            "在末日前夜收到母亲的信",
            "穿越到唐朝成为御厨",
        ],
        "internet_memes": [
            {"term": "我太难了", "type": "社会热梗", "portable": False, "explanation": "时代绑定强，脱离当下语境会失效"},
            {"term": "降维打击", "type": "跨作品梗", "portable": True, "explanation": "已固化为通用表达，跨题材可用"},
        ],
        "story_framework": "英雄之旅变形：省略了'试炼阶段'，用'突变+倒叙'替代，节奏更快",
        "character_arcs": [
            {"character": "主角", "arc_type": "成长弧", "completeness": "完整", "portable_design": "三次信念崩塌的设计逻辑可复用"},
            {"character": "导师", "arc_type": "救赎弧", "completeness": "部分", "portable_design": "工具人属性较强，可删减"},
        ],
        "core_setting": {"type": "重生", "design_logic": "以'先知先觉'为核心驱动，每次危机都是主角已知但无法完全改变的历史事件", "uniqueness": "融合蝴蝶效应——主角改变一件事引发连锁反噬"},
        "opening_analysis": {"hook_type": "冲突直击", "mechanism": "零铺垫直接进入高潮场景，利用认知差（读者不知道前情）制造解谜动力", "effectiveness": "强", "portable_technique": "'先展示结果再回溯原因'的悬念手法可跨题材复用"},
        "commercial_rhythm": {"climax_density": "3-4次/万字", "satisfaction_pattern": "压抑-释放循环，每次释放升级读者预期", "cliffhanger_technique": "章节结尾必有未解谜题或预告威胁"},
    },
    "skeleton": {
        "text_skeleton": "触发（家族被灭）→ 逃亡（遇到导师）→ 隐忍修炼（3年）→ 首次反击（失败受重伤）→ 低谷（挚爱离世）→ 觉醒（发现真相）→ 决战（推翻旧秩序）→ 闭环（建立新秩序）",
        "mermaid_code": "graph TD\n  A[家族被灭] --> B[逃亡遇导师]\n  B --> C[隐忍修炼3年]\n  C --> D[首次反击失败]\n  D --> E[挚爱离世低谷]\n  E --> F[觉醒发现真相]\n  F --> G[决战推翻旧秩序]\n  G --> H[建立新秩序闭环]",
    },
    "strip_test": {
        "test_cases": [
            {"genre": "科幻", "rewritten": "宇航员在量子传送失败后，发现自己被困在时间裂缝中，每次醒来都是同一天的不同版本。"},
            {"genre": "校园", "rewritten": "高三学生在模拟考作弊被发现后，面临退学处分。班主任给了他一张空白答题卡，让他用一个月重新证明自己。"},
            {"genre": "宫廷", "rewritten": "宫女因在御前打碎茶杯被贬入冷宫，却在冷宫中发现了一道密道，通向先皇的秘密档案室。"},
        ],
    },
    "map_skeleton": {
        "text_skeleton": "触发（家族被灭）→ 逃亡（遇到导师）→ 隐忍修炼（3年）→ 首次反击（失败受重伤）→ 低谷（挚爱离世）→ 觉醒（发现真相）→ 决战（推翻旧秩序）→ 闭环（建立新秩序）",
        "mermaid_code": "graph TD\n  A[家族被灭] --> B[逃亡遇导师]\n  B --> C[隐忍修炼3年]\n  C --> D[首次反击失败]\n  D --> E[挚爱离世低谷]\n  E --> F[觉醒发现真相]\n  F --> G[决战推翻旧秩序]\n  G --> H[建立新秩序闭环]",
    },
}


# --- AI response schema normalization ---

_ARRAY_FIELDS_DEEPREAD = {
    "hooks", "internet_memes", "character_arcs", "emotion_curve", "paragraph_functions", "key_insights",
}
_ARRAY_FIELDS_DECONSTRUCT = {
    "portable_framework",           # 新五层架构：可复用创作范式
    "plot_outline",                 # 本书专属：情节主线大纲
    "highlight_scenes",             # 本书专属：名场面
    "internet_memes",               # 本书专属：网络梗/标志性语言
    "author_craft_notes",           # 本书专属：写作技法笔记
    # backward-compat fields:
    "portable_logic", "specific_elements",
}
_ARRAY_FIELDS_SKELETON = set()
_ARRAY_FIELDS_STRIPTEST = {"test_cases"}

# macro_analysis v2.0 — 9大板块均为 object，内部 arrays 不需要顶层归一化
_ARRAY_FIELDS_MACRO_ANALYSIS = set()

# chapter_deconstruct v2.0 — chapters 数组 + batch_patterns 数组
_ARRAY_FIELDS_CHAPTER_DECONSTRUCT = {"chapters", "batch_patterns"}

_TASK_ARRAY_FIELDS = {
    "deep_read": _ARRAY_FIELDS_DEEPREAD,
    "deconstruct": _ARRAY_FIELDS_DECONSTRUCT,
    "map_skeleton": _ARRAY_FIELDS_SKELETON,
    "strip_test": _ARRAY_FIELDS_STRIPTEST,
    "macro_analysis": _ARRAY_FIELDS_MACRO_ANALYSIS,
    "chapter_deconstruct": _ARRAY_FIELDS_CHAPTER_DECONSTRUCT,
}

def _normalize_schema(task_name: str, data: dict) -> dict:
    """Normalize AI response data to ensure frontend-safe types.

    Converts string→array for known array fields, fills missing keys with
    empty defaults, and ensures nested structures like commercial_rhythm
    have the expected sub-fields.
    """
    result = dict(data)

    # 1. Ensure known array fields are always arrays
    array_fields = _TASK_ARRAY_FIELDS.get(task_name, set())
    for field in array_fields:
        val = result.get(field)
        if val is None:
            result[field] = []
        elif isinstance(val, str):
            result[field] = [s.strip() for s in re.split(r'[,、，]\s*', val) if s.strip()]
        elif not isinstance(val, list):
            result[field] = [str(val)]

    # 2. Normalize commercial_rhythm sub-fields (shared across task types)
    rhythm = result.get("commercial_rhythm")
    if isinstance(rhythm, dict):
        sp = rhythm.get("satisfaction_points")
        if sp is not None and not isinstance(sp, list):
            if isinstance(sp, str):
                rhythm["satisfaction_points"] = [s.strip() for s in re.split(r'[,、，]\s*', sp) if s.strip()]
            else:
                rhythm["satisfaction_points"] = [str(sp)]
    elif rhythm is None:
        pass  # optional field, leave as-is

    # 3. Normalize hooks (each item needs type + position)
    hooks = result.get("hooks")
    if isinstance(hooks, list):
        for i, h in enumerate(hooks):
            if isinstance(h, str):
                hooks[i] = {"position": i * 50, "type": h}

    # 4. Normalize test_cases for strip-test
    tcs = result.get("test_cases")
    if isinstance(tcs, list):
        for tc in tcs:
            if isinstance(tc, str):
                pass  # plain string test cases are fine

    # 5. Strip internal metadata fields (not needed by frontend)
    _internal_keys = {
        "_chunk_count", "_chunk_size", "_total_chars", "_synthesized",
        # deep_read internal
        "story_frameworks", "core_settings", "opening_hooks", "commercial_rhythms",
        # deconstruct internal
        "core_intents", "skeletons", "opening_analyses", "core_settings", "commercial_rhythms",
        # macro_analysis internal
        "positioning_all", "narrative_logic_all", "formula_system_all",
        "framework_rhythm_all", "opening_system_all", "worldbuilding_all",
    }
    for k in list(result.keys()):
        if k in _internal_keys:
            del result[k]

    return result


def _run_ai_task(task_name: str, ctx: dict, llm_config: dict | None = None) -> dict:
    """Try LLM call with chunked processing; return input-aware fallback if unavailable.

    If llm_config is provided (from request), a per-request LLM client
    is used instead of the global `llm` instance.
    """
    original_text = ctx.get("original_text", "")

    # Build LLM instance (per-request override or global)
    llm_inst = None
    if llm_config and isinstance(llm_config, dict):
        try:
            from core.llm import LLM as LLMCls
            cfg_client = None
            if llm_config.get("api_key"):
                import openai
                cfg_client = openai.OpenAI(
                    api_key=llm_config.get("api_key"),
                    base_url=llm_config.get("base_url") or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
                )
            llm_inst = LLMCls(client=cfg_client, model=llm_config.get("model"))
        except Exception as e:
            _log.warning("Per-request LLM init failed (%s), using global/fallback", e)

    active_llm = llm_inst if llm_inst else llm

    if active_llm is None:
        return _generate_fallback_dict(task_name, original_text)

    # Chunked processing: only for tasks that analyze full-text content
    _chunked_tasks = {"deep_read", "deconstruct", "macro_analysis", "chapter_deconstruct"}
    if len(original_text) > CHUNK_SIZE and task_name in _chunked_tasks:
        synthesis_map = {
            "deep_read": "deep_read_synthesis",
            "deconstruct": "deconstruct_synthesis",
            "macro_analysis": "macro_analysis_synthesis",
            "chapter_deconstruct": "chapter_deconstruct_synthesis",
        }
        synthesis = synthesis_map.get(task_name)
        processor = ChunkedProcessor(active_llm)
        try:
            result = processor.process(task_name, original_text, ctx,
                                       synthesis_task=synthesis)
            _log.info("Chunked %s done: %d chunks, %d total chars, synthesized=%s",
                      task_name, result.get("_chunk_count", 0), len(original_text),
                      result.get("_synthesized", False))
            return result
        except Exception as e:
            _log.warning("Chunked %s failed (%s), falling back to single-pass", task_name, e)

    # Single-chunk path (also fallback after chunking failure)
    try:
        return active_llm.call(task_name, ctx)
    except Exception as e:
        _log.warning("LLM %s failed (%s), trying browser_llm fallback...", task_name, e)
        if os.getenv("LLM_MODE") == "browser" or (llm_config and llm_config.get("mode") == "browser"):
            try:
                _log.info("Using browser_llm for %s...", task_name)
                from testing.browser_llm import ask_free_ai
                prompt_text = ctx.get("original_text", ctx.get("specific_element", ""))[:2000]
                site = os.getenv("FREE_AI_SITE", "deepseek")
                result_text = ask_free_ai(prompt_text, site, headless=True)
                _log.info("browser_llm %s returned %d chars", task_name, len(result_text))
                return {"_browser_llm": True, "raw": result_text[:500], "task": task_name}
            except Exception as be:
                _log.warning("browser_llm also failed (%s)", be)
        _log.warning("Falling back to generated data for %s", task_name)
        return _generate_fallback_dict(task_name, original_text)
# --- Serve frontend SPA at /app ---
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
if frontend_dir.exists():
    app.mount("/app", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
    _log.info("Frontend mounted at /app from %s", frontend_dir)

# --- Dependencies (lazy-init LLM to allow graceful fallback) ---
db = db_from_config()
try:
    llm = LLM()
except Exception as e:
    _log.warning("LLM not available (%s), using fallback data for all AI tasks", e)
    llm = None
val_service = ValidationService()
probe_loader = ProbeContextLoader(db)
_probes = [
    RejectionLoopProbe(), InspirationPollutionProbe(),
    SkeletonDiversityProbe(), AbuseProbe(), RateLimitProbe(),
]

# 发布模块初始化
_data_dir = Path(__file__).resolve().parent.parent / "data"
_data_dir.mkdir(exist_ok=True)
if _PUBLISH_ENABLED:
    init_publish_module(str(_data_dir))
    if publish_router:
        app.include_router(publish_router)
    _log.info("Publish module mounted at /api/publish")

def get_db():
    return db

# --- Request schemas ---

class TaskRequest(BaseModel):
    task: str = ""
    stage: str = "novice"
    original_text: str = ""
    imitation_text: str = ""
    specific_element: str = ""
    user_answers: dict = {}
    previous_failures: int = 0
    allow_threshold_relaxation: bool = False
    user_id: int = 1
    session_id: int = 0
    source_title: str = ""
    llm_config: dict = {}  # per-request LLM override (api_key, base_url, model)

class TaskResponse(BaseModel):
    task: str
    status: str
    data: dict
    elapsed_ms: float = 0
    session_id: int = 0


# --- DB-backed endpoints ---

@app.post("/session/start")
def start_session(req: TaskRequest, db=Depends(get_db)):
    """Start a new deconstruction session."""
    user = db.get_user(req.user_id)
    if not user:
        db.create_user(f"user_{req.user_id}")
    sid = db.create_session(req.user_id, req.source_title)
    return {"session_id": sid, "status": "created"}


@app.post("/session/{session_id}/node/{node}")
def complete_node(session_id: int, node: int, db=Depends(get_db)):
    """Mark a workflow node as complete."""
    if node < 1 or node > 7:
        raise HTTPException(400, "Node must be 1-7")
    db.update_session_node(session_id, node)
    return {"session_id": session_id, "node": node, "status": "completed"}


@app.post("/validate", response_model=dict)
def validate(req: TaskRequest, db=Depends(get_db)):
    """Run similarity validation. Saves result to DB."""
    try:
        stage = Stage(req.stage)
    except ValueError:
        raise HTTPException(422, f"Invalid stage: {req.stage}")
    sim_input = SimilarityInput(
        original_text=req.original_text,
        imitation_text=req.imitation_text,
        user_answers=req.user_answers,
        stage=stage,
        previous_failures=req.previous_failures,
        allow_threshold_relaxation=req.allow_threshold_relaxation,
    )
    result = val_service.check(sim_input)
    # Persist
    session = db.get_session(req.session_id) if req.session_id else None
    if session:
        db.update_session_verdict(req.session_id, result.verdict.value)
        db.save_draft(req.session_id, req.imitation_text[:500], result.verdict.value)
    return result.__dict__


@app.post("/probe/run")
def run_probes(user_id: int = 1, db=Depends(get_db)):
    """Run all guardian probes for a user."""
    ctx = probe_loader.load(str(user_id))
    alerts = []
    for probe in _probes:
        alert = probe.run(ctx)
        if alert:
            alerts.append({"probe": alert.probe, "severity": alert.severity, "message": alert.message})
    return {"user_id": user_id, "alerts": alerts, "context": {
        "consecutive_failures_2h": ctx.consecutive_failures_2h,
    }}


@app.get("/session/{session_id}")
def get_session(session_id: int, db=Depends(get_db)):
    """Get full session details."""
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(404, "Session not found")
    drafts = db.get_drafts(session_id)
    return {"session": session, "drafts": drafts}


# --- AI task endpoints ---

@app.post("/api/deep-read")
def api_deep_read(req: TaskRequest):
    """Node 2: AI deep reading analysis."""
    ctx = {"original_text": req.original_text, "stage": req.stage}
    return _normalize_schema("deep_read", _run_ai_task("deep_read", ctx, req.llm_config))


@app.post("/api/deconstruct")
def api_deconstruct(req: TaskRequest):
    """Node 3: Layered deconstruction."""
    ctx = {"original_text": req.original_text, "stage": req.stage}
    return _normalize_schema("deconstruct", _run_ai_task("deconstruct", ctx, req.llm_config))


@app.post("/api/map-skeleton")
def api_map_skeleton(req: TaskRequest):
    """Node 5: Generate narrative skeleton."""
    ctx = {
        "original_text": req.original_text,
        "user_answers": req.user_answers,
    }
    result = _run_ai_task("map_skeleton", ctx, req.llm_config)
    return _normalize_schema("map_skeleton", result)


@app.post("/api/strip-test")
def api_strip_test(req: TaskRequest):
    """Node 4: Cross-genre strip test for a specific element."""
    ctx = {"specific_element": req.specific_element}
    return _normalize_schema("strip_test", _run_ai_task("strip_test", ctx, req.llm_config))


# --- SSE streaming endpoints (real-time chunk progress) ---

@app.post("/api/deep-read/stream")
async def api_deep_read_stream(req: TaskRequest):
    """Node 2 with SSE progress: streams chunk-level progress events."""
    return _stream_ai_task("deep_read",
        {"original_text": req.original_text, "stage": req.stage}, req.llm_config)


@app.post("/api/deconstruct/stream")
async def api_deconstruct_stream(req: TaskRequest):
    """Node 3 with SSE progress: streams chunk-level progress events."""
    return _stream_ai_task("deconstruct",
        {"original_text": req.original_text, "stage": req.stage}, req.llm_config)


# --- v2.0 新两步拆解体系端点 ---

@app.post("/api/macro-analysis")
def api_macro_analysis(req: TaskRequest):
    """v2.0 Step 1: 全书宏观骨架解析（9大维度 + 分卷成长阶段）."""
    ctx = {"original_text": req.original_text, "stage": req.stage}
    return _normalize_schema("macro_analysis", _run_ai_task("macro_analysis", ctx, req.llm_config))


@app.post("/api/macro-analysis/stream")
async def api_macro_analysis_stream(req: TaskRequest):
    """v2.0 Step 1 with SSE progress: streams chunk-level progress for macro analysis."""
    return _stream_ai_task("macro_analysis",
        {"original_text": req.original_text, "stage": req.stage}, req.llm_config)


@app.post("/api/chapter-deconstruct")
def api_chapter_deconstruct(req: TaskRequest):
    """v2.0 Step 2: 逐章精细化细节解析（7大维度量化拆解）."""
    ctx = {"original_text": req.original_text, "stage": req.stage}
    return _normalize_schema("chapter_deconstruct", _run_ai_task("chapter_deconstruct", ctx, req.llm_config))


@app.post("/api/chapter-deconstruct/stream")
async def api_chapter_deconstruct_stream(req: TaskRequest):
    """v2.0 Step 2 with SSE progress: streams chunk-level progress for chapter deconstruct."""
    return _stream_ai_task("chapter_deconstruct",
        {"original_text": req.original_text, "stage": req.stage}, req.llm_config)


def _stream_ai_task(task_name: str, ctx: dict, llm_config: dict | None):
    """Build an SSE StreamingResponse that yields progress events during chunked processing."""
    original_text = ctx.get("original_text", "")
    progress_q: asyncio.Queue = asyncio.Queue()

    def _run():
        """Execute in thread pool — synchronous LLM calls won't block event loop."""
        try:
            # Build LLM instance (same logic as _run_ai_task)
            llm_inst = None
            if llm_config and isinstance(llm_config, dict):
                try:
                    from core.llm import LLM as LLMCls
                    import openai
                    cfg_client = None
                    if llm_config.get("api_key"):
                        cfg_client = openai.OpenAI(
                            api_key=llm_config.get("api_key"),
                            base_url=llm_config.get("base_url") or os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
                        )
                    llm_inst = LLMCls(client=cfg_client, model=llm_config.get("model"))
                except Exception as e:
                    _log.warning("Stream LLM init failed: %s", e)

            active_llm = llm_inst if llm_inst else llm

            if active_llm is None:
                result = _generate_fallback_dict(task_name, original_text)
                progress_q.put_nowait({"type": "done", "data": _normalize_schema(task_name, result)})
                return

            if len(original_text) > CHUNK_SIZE and task_name in ("deep_read", "deconstruct",
                                                                    "macro_analysis", "chapter_deconstruct"):
                processor = ChunkedProcessor(active_llm)

                def on_progress(idx, total, start, end):
                    progress_q.put_nowait({
                        "type": "progress",
                        "chunk": idx,
                        "total": total,
                        "start": start,
                        "end": end,
                    })

                # Notify frontend about synthesis phase
                synthesis_map = {
                    "deep_read": "deep_read_synthesis",
                    "deconstruct": "deconstruct_synthesis",
                    "macro_analysis": "macro_analysis_synthesis",
                    "chapter_deconstruct": "chapter_deconstruct_synthesis",
                }
                synthesis = synthesis_map.get(task_name)
                result = processor.process(task_name, original_text, ctx,
                                           on_progress=on_progress, synthesis_task=synthesis)
                result = _normalize_schema(task_name, result)
                progress_q.put_nowait({"type": "done", "data": result})
            else:
                # Short text: still yield a "processing" event for consistency
                progress_q.put_nowait({"type": "progress", "chunk": 1, "total": 1, "start": 0, "end": len(original_text)})
                result = active_llm.call(task_name, ctx)
                result = _normalize_schema(task_name, result)
                progress_q.put_nowait({"type": "done", "data": result})
        except Exception as e:
            _log.error("Stream %s failed: %s", task_name, e)
            progress_q.put_nowait({"type": "error", "message": str(e)})

    async def _generate():
        loop = asyncio.get_event_loop()
        loop.run_in_executor(None, _run)
        while True:
            try:
                event = await asyncio.wait_for(progress_q.get(), timeout=120)
                yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                if event["type"] in ("done", "error"):
                    break
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'type': 'error', 'message': '处理超时'})}\n\n"
                break

    return StreamingResponse(
        _generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class FetchURLRequest(BaseModel):
    url: str


@app.post("/api/fetch-url")
def api_fetch_url(req: FetchURLRequest):
    """Fetch text content from a URL (CORS proxy for frontend)."""
    url = req.url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.read()
            try:
                text = raw.decode("utf-8")
            except UnicodeDecodeError:
                text = raw.decode("utf-8", errors="replace")
            # Strip HTML tags for HTML content
            if "text/html" in content_type:
                import re
                text = re.sub(r"<[^>]+>", "", text)
                text = re.sub(r"\s+", " ", text).strip()
            return {"url": url, "content": text[:50000], "truncated": len(text) > 50000}
    except Exception as e:
        raise HTTPException(400, f"Failed to fetch URL: {e}")


@app.on_event("startup")  # noqa
async def startup():
    """应用启动时启动发布调度器"""
    if _PUBLISH_ENABLED:
        await start_scheduler()
        _log.info("Publish scheduler started")


@app.on_event("shutdown")
def shutdown():
    """应用关闭时停止发布调度器"""
    if _PUBLISH_ENABLED:
        stop_scheduler()
        _log.info("Publish scheduler stopped")


@app.get("/")
def root():
    return {
        "service": "Deconstruct Studio AI Engine",
        "version": "0.2.0",
        "frontend": "/app",
        "docs": "/docs",
        "health": "/health",
        "status": "running",
    }


@app.get("/health")
def health():
    return {"status": "ok", "service": "ai-engine", "version": "0.2.0"}


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run(app, host="0.0.0.0", port=port)
