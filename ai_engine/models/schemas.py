"""
schemas.py — Shared data models for all AI tasks.
One source of truth for I/O shapes.
"""
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class Stage(str, Enum):
    novice = "novice"
    growing = "growing"
    mature = "mature"


class Verdict(str, Enum):
    green = "green"
    yellow = "yellow"
    red = "red"


# --- AI task outputs ---

@dataclass
class DeepReadOutput:
    summary: str
    emotion_curve: list[dict]          # [{"position": int, "valence": float, "arousal": float}]
    hooks: list[dict]                  # [{"position": int, "type": str}]
    paragraph_functions: list[dict]    # [{"start": int, "end": int, "function": str}]
    # 网文专项拆解维度（issue #3）
    internet_memes: list[dict] = field(default_factory=list)
    # [{"term": str, "position": int, "explanation": str, "type": str}]
    story_framework: str = ""           # 故事框架类型：英雄之旅/救猫咪/锁链式/多线叙事等
    character_arcs: list[dict] = field(default_factory=list)
    # [{"character": str, "arc_type": str, "description": str}]
    core_setting: dict = field(default_factory=dict)
    # {"type": "金手指"|"核心设定", "name": str, "description": str}
    opening_hook: dict = field(default_factory=dict)
    # {"type": "悬念/反差/冲突/痛点直击", "description": str, "effectiveness": str}
    commercial_rhythm: dict = field(default_factory=dict)
    # {"climax_spacing": str, "satisfaction_points": list[str], "cliffhanger_density": str}


@dataclass
class DeconstructOutput:
    intent: str
    structure: str
    plot: list[str]
    language: str
    portable_logic: list[str]
    specific_elements: list[str]
    # 网文专项拆解维度（issue #3）
    internet_memes: list[dict] = field(default_factory=list)
    # [{"term": str, "type": str, "portable": bool, "explanation": str}]
    story_framework: str = ""           # 框架类型及变形分析
    character_arcs: list[dict] = field(default_factory=list)
    # [{"character": str, "arc_type": str, "completeness": str, "portable_design": str}]
    core_setting: dict = field(default_factory=dict)
    # {"type": "金手指"|"核心设定", "design_logic": str, "uniqueness": str}
    opening_analysis: dict = field(default_factory=dict)
    # {"hook_type": str, "mechanism": str, "effectiveness": str, "portable_technique": str}
    commercial_rhythm: dict = field(default_factory=dict)
    # {"climax_density": str, "satisfaction_pattern": str, "cliffhanger_technique": str}


@dataclass
class SkeletonOutput:
    text_skeleton: str
    mermaid_code: str


@dataclass
class SimilarityInput:
    original_text: str
    imitation_text: str
    user_answers: dict                    # {conflict_cause, motivation, value_core}
    stage: Stage
    previous_failures: int = 0
    allow_threshold_relaxation: bool = False


@dataclass
class SimilarityOutput:
    conflict_similarity: float
    motivation_similarity: float
    value_similarity: float
    verdict: Verdict
    similar_segments: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    # NO cooldown fields — that's rule-engine's job


@dataclass
class StripTestOutput:
    original: str
    test_cases: list[dict]               # [{"genre": str, "rewritten": str}]


@dataclass
class ReflectionOutput:
    questions: list[str]


@dataclass
class NarrativeCheckOutput:
    inconsistencies: list[dict]          # [{"type": "critical"|"advisory", "description": str}]
