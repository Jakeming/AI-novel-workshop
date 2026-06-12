/**
 * api.ts — Typed API client for Deconstruct Studio backend.
 *
 * All methods are async, return typed response objects, and gracefully
 * fall back to null on network/server errors (the caller handles the fallback).
 */

// ── Request / Response types ──

export interface DeepReadRequest {
  original_text: string;
  stage?: "novice" | "growing" | "mature";
}

export interface DeepReadResponse {
  summary: string;
  emotion_curve: EmotionPoint[];
  hooks: Hook[];
  paragraph_functions?: string[];
  internet_memes?: Meme[];
  story_framework?: string;
  character_arcs?: CharacterArc[];
  core_setting?: CoreSetting;
  opening_hook?: OpeningHook;
  commercial_rhythm?: CommercialRhythm;
}

export interface DeconstructRequest {
  original_text: string;
  stage?: "novice" | "growing" | "mature";
}

export interface DeconstructResponse {
  intent: string;
  structure: string;
  portable_logic: string[];
  specific_elements: string[];
  internet_memes?: Meme[];
  story_framework?: string;
  character_arcs?: CharacterArc[];
  core_setting?: CoreSetting;
  opening_analysis?: OpeningAnalysis;
  commercial_rhythm?: CommercialRhythm;
}

export interface MapSkeletonRequest {
  original_text: string;
  user_answers?: Record<string, string>;
}

export interface MapSkeletonResponse {
  text_skeleton: string;
  mermaid_code: string;
}

export interface StripTestRequest {
  specific_element: string;
}

export interface StripTestResponse {
  test_cases: StripTestCase[];
}

export interface ValidateRequest {
  original_text: string;
  imitation_text: string;
  user_answers: Record<string, string>;
  stage: "novice" | "growing" | "mature";
  previous_failures?: number;
  allow_threshold_relaxation?: boolean;
}

export interface ValidateResponse {
  verdict: "green" | "yellow" | "red";
  conflict_similarity: number;
  motivation_similarity: number;
  value_similarity: number;
  similar_segments: string[];
  warnings: string[];
}

// ── Shared sub-types ──

export interface EmotionPoint {
  position: number;
  valence: number;
  arousal: number;
}

export interface Hook {
  position: number;
  type: string;
}

export interface Meme {
  term: string;
  type?: string;
  portable?: boolean;
  explanation?: string;
}

export interface CharacterArc {
  character: string;
  arc_type: string;
  description?: string;
  completeness?: string;
  portable_design?: string;
}

export interface CoreSetting {
  type?: string;
  name?: string;
  description?: string;
  design_logic?: string;
  uniqueness?: string;
}

export interface OpeningHook {
  type?: string;
  description?: string;
  effectiveness?: string;
}

export interface OpeningAnalysis {
  hook_type?: string;
  mechanism?: string;
  effectiveness?: string;
  portable_technique?: string;
}

export interface CommercialRhythm {
  climax_spacing?: string;
  climax_density?: string;
  satisfaction_points?: string[];
  satisfaction_pattern?: string;
  cliffhanger_density?: string;
  cliffhanger_technique?: string;
}

export interface StripTestCase {
  genre: string;
  rewritten: string;
  text?: string;
}

// ── StartSession types ──

export interface StartSessionRequest {
  user_id: number | string;
  source_title: string;
}

export interface StartSessionResponse {
  session_id: number;
}

// ── v2.0 新两步拆解体系类型定义 ──────────────────────────────────────────────

export interface MacroAnalysisRequest {
  original_text: string;
  stage?: "novice" | "growing" | "mature";
}

// 宏观分析 9大板块顶层 schema（简化版，前端展示用）
export interface MacroAnalysisResponse {
  positioning?: {
    track?: { primary?: string; secondary?: string; tertiary?: string; track_type?: string; target_audience?: string; core_appeal?: string };
    business_model?: { monetization_core?: string; template_type?: string; appeal_density?: string };
    style_definition?: { core_style?: string; language_tone?: string; narrative_rhythm_base?: string };
  };
  narrative_logic?: {
    main_line?: { core_drive?: string; progression?: string; golden_rule?: string };
    sub_lines?: Array<{ name?: string; type?: string; insertion_rhythm?: string }>;
    narration?: { perspective?: string; sequence?: string };
    self_consistency?: { consistency_rules?: string };
  };
  formula_system?: {
    core_formula?: { formula_type?: string; variant?: string };
    reuse_template?: { startup_process?: string; buildup_process?: string; explosion_process?: string; closure_process?: string; formula?: string };
    innovation?: { innovation_points?: string[]; implementation?: string };
    anti_formula?: { avoided_cliches?: string[] };
  };
  framework_rhythm?: {
    chapter_framework?: Array<{ phase?: string; chapter_range?: string; volume_ratio?: string; core_task?: string; rhythm_key?: string }>;
    rhythm_formula?: { core_pattern?: string; slow_fast_logic?: string };
    satisfaction_rhythm?: { density_baseline?: string; tier_rules?: Array<{ tier?: string; frequency?: string }> };
    suspense_rhythm?: { long_suspense?: string; mid_suspense?: string };
    valley_peak_ratio?: { flat_ratio?: string; climax_ratio?: string; balance_method?: string };
  };
  character_system?: {
    protagonist?: { core_tags?: Record<string, string>; arc_logic?: Record<string, string>; appeal_design?: { cheat_logic?: string; likable_points?: string[] } };
    supporting_characters?: Array<{ name?: string; category?: string; function?: string; template?: string }>;
    relationship_architecture?: { network_overview?: string };
  };
  opening_system?: {
    golden_three_chapters?: { chapter1?: Record<string, string>; chapter2?: Record<string, string>; chapter3?: Record<string, string> };
    selling_points?: { core_unique?: string; basic_selling?: string };
    pain_point_targeting?: { emotions_hit?: string[] };
    retention_hooks?: { short_hooks?: string; mid_hooks?: string; long_hooks?: string };
  };
  conflict_system?: {
    conflict_tiers?: Array<{ tier?: string; description?: string; escalation_logic?: string }>;
    conflict_generation?: { startup_template?: string };
    conflict_resolution?: { main_methods?: string[]; satisfaction_amplification?: string };
  };
  worldbuilding?: {
    framework?: { level_system?: string; power_system?: string; rule_system?: string };
    reveal_rhythm?: string;
    setting_craft?: { no_stacking?: string };
  };
  growth_stages?: {
    growth_path_type?: string;
    path_rationale?: string;
    stages?: Array<{
      stage_name?: string; volume_scope?: string; core_task?: string;
      protagonist_state?: { power_level?: string; mentality?: string; circumstance?: string; resources?: string };
      conflict_type?: string; rhythm_feature?: string;
      stage_end_signal?: string; hook_to_next?: string;
    }>;
    stage_structure_rule?: { universal_formula?: string; sync_rule?: string; payoff_rule?: string };
  };
}

export interface ChapterDeconstructRequest {
  original_text: string;
  stage?: "novice" | "growing" | "mature";
}

export interface ChapterDeconstructResponse {
  chapters: ChapterAnalysis[];
  batch_patterns: BatchPattern[];
  global_stats?: {
    total_chapters: number;
    total_chars: number;
    avg_satisfaction_per_chapter: number;
    avg_suspense_per_chapter: number;
    rhythm_distribution: Record<string, string>;
  };
  // synthesis output fields
  chapter_summary_stats?: Record<string, unknown>;
  universal_chapter_formula?: Record<string, unknown>;
  motivation_patterns?: Record<string, unknown>;
  tension_system?: Record<string, unknown>;
  craft_library?: CraftTechnique[];
  material_pool?: Record<string, unknown>;
  replication_manual?: {
    single_chapter_workflow?: string[];
    rhythm_allocation?: string;
    hook_placement?: string;
    common_mistakes?: string[];
    quality_checklist?: string[];
  };
}

export interface ChapterAnalysis {
  chapter_id?: string;
  chapter_title?: string;
  quantitative_data?: {
    total_chars?: number;
    structure_ratio?: { buildup_chars?: number; conflict_chars?: number; explosion_chars?: number; closure_chars?: number };
    content_density?: { info_points?: number; satisfaction_points?: number; suspense_points?: number; conflict_nodes?: number };
    rhythm_type?: string;
    rhythm_design?: string;
  };
  motivation_analysis?: {
    protagonist_motivation?: { core_drive?: string; main_line_link?: string; decisions?: string[] };
    secondary_motivations?: Array<{ character?: string; motivation?: string }>;
    behavior_rationality?: string;
    micro_growth?: string;
  };
  plot_design?: {
    chapter_core_task?: string;
    plot_template?: { opening_method?: string; mid_logic?: string; closing_design?: string };
    turning_points?: Array<{ buildup?: string; trigger?: string; logic?: string }>;
    detail_selection?: { detailed?: string; skipped?: string };
    linkage?: { prev_chapter?: string; next_chapter?: string; long_line?: string };
  };
  tension_design?: {
    satisfaction_nodes?: Array<{ tier?: string; type?: string; buildup_process?: string; amplification?: string; emotion_trigger?: string; position_hint?: string }>;
    conflict_detail?: { ignition_point?: string; escalation?: string; closure?: string; tension_technique?: string };
    suspense_design?: { new_suspense?: string[]; retention_technique?: string };
  };
  material_craft?: {
    meme_materials?: Array<{ type?: string; content?: string; reuse_value?: string }>;
    scene_craft?: { entry_method?: string; concise_method?: string };
    dialogue_craft?: { template?: string };
    psychology_craft?: { technique?: string };
  };
  foreshadowing?: {
    new_foreshadowing?: Array<{ type?: string; content?: string; target?: string }>;
    payoff_this_chapter?: Array<{ original_setup?: string; this_payoff?: string }>;
  };
  ending_design?: {
    closure_method?: string;
    hook_type?: string;
    hook_content?: string;
    hook_intensity?: string;
    retention_logic?: string;
  };
}

export interface BatchPattern {
  batch?: number;
  chapter_range?: string;
  rhythm_pattern?: string;
  recurring_techniques?: string[];
  structure_formula?: string;
  material_summary?: string[];
  replication_guide?: string;
}

export interface CraftTechnique {
  technique?: string;
  frequency?: string;
  applicable_chapters?: string;
  operation?: string;
  example_from_book?: string;
}

// ── API client ──

const API_BASE = ""; // same-origin

async function _fetch<T>(
  method: string,
  path: string,
  body?: unknown,
  timeoutMs = 60_000
): Promise<T | null> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  try {
    const res = await fetch(`${API_BASE}${path}`, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
      signal: controller.signal,
    });
    if (!res.ok) {
      console.warn(`API ${method} ${path} → ${res.status}`);
      return null;
    }
    return (await res.json()) as T;
  } catch (err: unknown) {
    const msg = err instanceof Error ? err.message : String(err);
    console.warn(`API ${method} ${path} failed: ${msg}`);
    return null;
  } finally {
    clearTimeout(timer);
  }
}

// ── Public API ──

/** Get LLM config from window settings (if user configured in UI) */
function _getLlmConfig(): Record<string, unknown> {
  const settings = (window as any).__llmSettings;
  if (!settings || !settings.api_key) return {};
  return {
    api_key: settings.api_key,
    base_url: settings.base_url || "https://api.openai.com/v1",
    model: settings.model || "gpt-4",
    mode: settings.mode || "api",  // 'api' | 'browser' | 'fallback'
  };
}

export const API = {
  /** Node 2: AI deep reading */
  deepRead(text: string, stage: string): Promise<DeepReadResponse | null> {
    return _fetch<DeepReadResponse>("POST", "/api/deep-read", {
      original_text: text,
      stage,
      llm_config: _getLlmConfig(),
    });
  },

  /** Node 3: Layered deconstruction */
  deconstruct(text: string, stage: string): Promise<DeconstructResponse | null> {
    return _fetch<DeconstructResponse>("POST", "/api/deconstruct", {
      original_text: text,
      stage,
      llm_config: _getLlmConfig(),
    });
  },

  /** Node 4 helper: strip test (cross-genre rewrite) */
  stripTest(element: string): Promise<StripTestResponse | null> {
    return _fetch<StripTestResponse>("POST", "/api/strip-test", {
      specific_element: element,
      llm_config: _getLlmConfig(),
    });
  },

  /** Node 5: Narrative skeleton */
  mapSkeleton(
    text: string,
    answers: Record<string, string>
  ): Promise<MapSkeletonResponse | null> {
    return _fetch<MapSkeletonResponse>("POST", "/api/map-skeleton", {
      original_text: text,
      user_answers: answers,
      llm_config: _getLlmConfig(),
    });
  },

  /** Node 7: Similarity validation */
  validate(input: ValidateRequest): Promise<ValidateResponse | null> {
    return _fetch<ValidateResponse>("POST", "/validate", input);
  },

  /** v2.0 Step 1: 全书宏观骨架解析 */
  macroAnalysis(text: string, stage: string): Promise<MacroAnalysisResponse | null> {
    return _fetch<MacroAnalysisResponse>("POST", "/api/macro-analysis", {
      original_text: text,
      stage,
      llm_config: _getLlmConfig(),
    }, 120_000);  // 大文本可能需要更长时间
  },

  /** v2.0 Step 1 SSE: 宏观分析流式进度 */
  macroAnalysisStream: _buildSSEStream<MacroAnalysisResponse>("/api/macro-analysis/stream"),

  /** v2.0 Step 2: 逐章精细化拆解 */
  chapterDeconstruct(text: string, stage: string): Promise<ChapterDeconstructResponse | null> {
    return _fetch<ChapterDeconstructResponse>("POST", "/api/chapter-deconstruct", {
      original_text: text,
      stage,
      llm_config: _getLlmConfig(),
    }, 120_000);
  },

  /** v2.0 Step 2 SSE: 逐章拆解流式进度 */
  chapterDeconstructStream: _buildSSEStream<ChapterDeconstructResponse>("/api/chapter-deconstruct/stream"),

  /** Session management */
  startSession(uid: number | string, title: string): Promise<StartSessionResponse | null> {
    return _fetch<StartSessionResponse>("POST", "/session/start", {
      user_id: uid,
      source_title: title,
    } satisfies StartSessionRequest);
  },
};
