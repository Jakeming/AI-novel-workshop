"""
prompts.py — Prompt templates for each AI task.

Registered with LLM client via @register_prompt decorator.
Each fn receives ctx dict, returns prompt string or {"system": ..., "user": ...} dict.
"""
import math
from core.llm import register_prompt


# ── Helper: chunk-aware user prompt ──────────────────────────────────────

def _chunk_user_prompt(ctx: dict) -> str:
    """Build user message with chunk context for segmented processing."""
    chunk_idx = ctx.get("_chunk_index", 1)
    total = ctx.get("_chunk_total", 1)
    start = ctx.get("_chunk_start", 0)
    end = ctx.get("_chunk_end", 0)
    total_chars = ctx.get("_total_chars", end)
    chunk_chars = ctx.get("_chunk_chars", end - start)
    text = ctx.get("original_text", "")

    return f"""## 分析任务

你正在分析一部网络小说的第 {chunk_idx}/{total} 段。
- 本段字符范围: 第 {start:,} 字 ~ 第 {end:,} 字
- 全文总字数: {total_chars:,} 字
- 本段字数: {chunk_chars:,} 字

## 待分析文本

{text}

请严格按照系统指令的要求，对上述文本进行详尽分析，输出JSON。"""


# ── Deep Read (system + user) ────────────────────────────────────────────

@register_prompt("deep_read")
def deep_read_prompt(ctx: dict) -> dict:
    chunk_chars = ctx.get("_chunk_chars", 100_000)
    # 动态计算最低输出量
    min_ec = max(10, chunk_chars // 3000)       # 情绪点
    min_hooks = max(5, chunk_chars // 8000)     # 钩子
    min_chars = max(3, chunk_chars // 15000)     # 人物
    min_pf = max(5, chunk_chars // 10000)        # 段落功能

    system = f"""你是一位资深中国网文文学分析师，擅长从商业写作、叙事技术、读者心理学等维度深度剖析网络小说。

## 分析要求

你必须对以下文本进行详尽分析，严格遵守每个字段的最低输出要求。宁可多不可少。

### 必填字段与最低要求

1. **summary** (string, 300~600字)
   - 概括本段的核心情节、关键转折、人物关系变化
   - 必须具体到人名、事件、因果关系，禁止泛泛而谈
   - 多个重要情节点用"→"分隔，形成情节链

2. **emotion_curve** (array, 至少 {min_ec} 条)
   - 每3000字至少标记一个情绪点
   - 每项: {{"position": 字符偏移量, "valence": -1~1(负=压抑/正=积极), "arousal": 0~1(0=平静/1=激烈)}}

3. **hooks** (array, 至少 {min_hooks} 条)
   - 类型: 悬念/冲突爆发/情感冲击/反转/伏笔埋设/身份揭露/实力展示/情感升温/危机降临/逆袭打脸
   - 每项: {{"position": 字符偏移量, "type": 类型, "description": 钩子具体内容(20字内)}}

4. **paragraph_functions** (array, 至少 {min_pf} 条)
   - 按叙事功能分段标记，覆盖本段主要内容
   - 每项: {{"start": 起始偏移, "end": 结束偏移, "function": 功能}}
   - function枚举: 背景/世界观铺陈/冲突引入/情节发展/高潮/过渡/铺垫/伏笔/情感高潮/悬念/闭环/战斗场景/对话交锋/内心独白/回忆闪回

### 网文专项分析

5. **internet_memes** (array, 至少3条，无则返回空数组)
   - 每项: {{"term": 梗的原文, "position": 位置, "explanation": 含义解释, "type": 类型}}
   - type: 跨作品梗/社会热梗/经典桥段化用/行业黑话

6. **character_arcs** (array, 至少 {min_chars} 条)
   - 识别本段所有有台词或重要行为的人物
   - 每项: {{"character": 名字, "arc_type": 弧光类型, "description": 本段具体表现, "role": 角色定位}}
   - arc_type: 成长弧/堕落弧/救赎弧/扁平工具人/觉醒弧/守护弧
   - role: 主角/对手/导师/配角/反派/势力领袖

7. **story_framework** (string, 100~300字)
   - 分析本段采用的叙事框架类型及其具体运用方式
   - 类型: 英雄之旅/救猫咪节拍表/锁链式因果/多线叙事/倒叙闭环/升级流/争霸流/权谋流/其他

8. **core_setting** (object)
   - 识别本段涉及的"金手指"或核心设定
   - {{"type": "系统流/重生/穿越/先天异能/特殊身份/知识优势/其他", "name": "名称", "description": "在本段中的具体体现和使用方式"}}

9. **opening_hook** (object)
   - 本段开头的叙事吸引力分析
   - {{"type": "悬念/反差/即时冲突/痛点直击/世界观奇观/其他", "description": "本段开头的具体写法", "effectiveness": "强/中/弱"}}

10. **commercial_rhythm** (object)
    - {{"climax_spacing": "小高潮间隔约X字", "satisfaction_points": ["爽点1", "爽点2", ...], "cliffhanger_density": "密集/适中/稀疏"}}

## 输出规则
- 严格输出JSON对象，不要输出任何非JSON内容（不要markdown代码块）
- position值使用本段文本的字符偏移量（从0开始）
- 数组字段必须满足最低数量要求，宁多勿少
- 所有字段都必须存在，即使分析结果为空也要输出空值
"""
    user = _chunk_user_prompt(ctx)
    return {"system": system, "user": user}


# ── Deep Read Synthesis (分块处理后的合成) ───────────────────────────────

@register_prompt("deep_read_synthesis")
def deep_read_synthesis_prompt(ctx: dict) -> dict:
    system = """你是一位资深中国网文文学分析师。你将看到一部完整小说的分段精读结果汇总。
请基于所有分段的分析数据，生成一份全面综合的最终报告。

## 输出要求

输出JSON对象，包含以下字段：

1. **summary** (string, 800~1500字)
   - 全书核心梗概：主线剧情脉络、核心冲突、人物关系网
   - 分卷/分章递进关系，每卷的核心转折
   - 用"→"串联关键情节点形成完整情节链

2. **story_framework** (string, 300~500字)
   - 全书叙事框架类型及变形手法
   - 框架如何随卷/章递进而演变
   - 与同类型作品的差异化设计

3. **character_arcs** (array)
   - 所有重要人物弧光汇总，按重要程度排序
   - 每项: {"character": 名字, "arc_type": 弧光类型, "description": 完整弧光描述, "role": 角色定位, "key_chapters": "关键章节/阶段"}
   - 主角和重要配角的弧光必须详细（≥100字）

4. **core_setting** (object)
   - {"type": "类型", "name": "名称", "description": "金手指/核心设定的完整分析(200字以上)", "evolution": "设定如何随剧情演进"}
   - 分析设定与商业卖点的关联

5. **opening_hook** (object)
   - {"type": "类型", "description": "全书开篇的完整分析", "effectiveness": "强/中/弱", "alternative": "可改进之处"}

6. **commercial_rhythm** (object)
   - {"climax_spacing": "全书小高潮间隔", "satisfaction_points": ["主要爽点类型列表"], "cliffhanger_density": "全书钩子密度评估", "weak_areas": "节奏薄弱区域（如有）"}

7. **internet_memes** (array)
   - 全书网络梗汇总（去重），按出现频率排序
   - 每项: {"term": "梗", "frequency": "高频/中频/低频", "explanation": "含义", "type": "类型"}

8. **key_insights** (array of strings)
   - 3~8条全书层面的写作技巧洞察
   - 包括：节奏控制手法、读者心理操控技巧、类型创新点等

## 输出规则
- 严格输出JSON对象，不要输出任何非JSON内容
- 分析要有深度和具体性，引用具体的情节或写作手法
- 不要泛泛而谈，要有证据支撑"""
    user = f"""## 全书分段精读汇总

以下是各分段的分析结果：

{ctx.get("synthesis_data", "")}

请基于以上数据，生成全面综合的最终报告。"""
    return {"system": system, "user": user}


@register_prompt("deconstruct")
def deconstruct_prompt(ctx: dict) -> dict:
    """五层权重拆解体系：核心层→骨架层→内容层→修饰层+专项分析+本书专属内容层"""
    chunk_chars = ctx.get("_chunk_chars", 100_000)
    min_pf = max(5, chunk_chars // 10000)    # 段落功能标记
    min_hooks = max(3, chunk_chars // 15000)  # 钩子节点
    min_chars = max(2, chunk_chars // 20000)  # 人物
    min_quotes = max(8, chunk_chars // 8000)  # 金句收集量
    min_memes = max(3, chunk_chars // 25000)  # 梗/金句收集量
    min_scenes = max(3, chunk_chars // 20000) # 名场面
    min_plots = max(5, chunk_chars // 8000)   # 情节摘要条数

    system = f"""你是一位资深中国网文创作导师，兼具「分层拆解」和「全书内容档案」两重职责：
1. 提炼可迁移的创作底层逻辑（可复用范式）
2. 完整记录本书的专属精华内容（金句、梗、名场面、情节主线）——这些内容虽然不可直接移植，但同样是重要的学习素材和创作灵感来源。

## 重要原则
**不可复用 ≠ 无价值**。精彩对话、标志性金句、本书专属网络梗、名场面——这些内容即使无法套用到其他题材，也必须完整收录，供读者欣赏和学习。

## 五层权重拆解体系

### 第一层：核心层（最高权重）
**输出字段：core_intent**（object）
- 锁定作品核心主旨，明确全文唯一核心锚点
- {{
    "thesis": "核心立意（一句话）",
    "anchor": "贯穿全文的核心矛盾/命题",
    "value_core": "作品传达的核心价值观/情感",
    "deviation_check": "哪些情节偏离了核心立意（如有）"
  }}

### 第二层：骨架层（核心权重）
**输出字段：skeleton**（object）
拆解结构与节奏，这是可复用性最高的层：
- {{
    "structure_type": "起承转合/三幕式/多线交织/其他",
    "act_breakdown": [
      {{"act": "起/第一幕", "position": "0%~X%", "function": "功能说明", "technique": "用了什么写法"}},
      ...
    ],
    "paragraph_functions": [  // 至少{min_pf}个，覆盖本段主要段落
      {{"start": 字符偏移, "end": 字符偏移, "function": "背景/铺垫/冲突引入/高潮/过渡/闭环/伏笔/情感高潮/悬念/战斗/内心独白/回忆"}}
    ],
    "hook_nodes": [  // 至少{min_hooks}个重要钩子
      {{"position": 字符偏移, "type": "悬念/冲突爆发/反转/情感冲击/伏笔/身份揭露", "description": "具体内容(15字内)", "reuse_logic": "底层手法（可复用描述）"}}
    ],
    "pacing": {{
      "rhythm_pattern": "整体节奏描述（快/慢/张弛交替等）",
      "climax_positions": "高潮位置分布（如：30%/60%/90%）",
      "emotion_arc": "情绪起伏规律（如：抑压→爆发→余韵）"
    }},
    "portable_structure": "用抽象语言描述骨架，不含具体情节（可直接套用）"
  }}

### 第三层：内容层（辅助权重）
**输出字段：content_layer**（object）
拆解情节与人设：
- {{
    "characters": [  // 至少{min_chars}个重要人物
      {{
        "name": "角色名",
        "role": "主角/对手/导师/反派/配角",
        "motivation": "核心驱动力（一句话）",
        "core_pain": "核心痛点",
        "goal": "明确目标",
        "arc": "弧光类型（成长/救赎/堕落/觉醒）",
        "portable_archetype": "可复用原型（如：凤凰涅槃型/复仇者型）"
      }}
    ],
    "character_relationships": [  // 主要人物关系对
      {{"from": "角色A", "to": "角色B", "relation": "关系描述", "dynamic": "关系如何演变"}}
    ],
    "conflict_design": {{
      "core_conflict": "核心冲突一句话",
      "conflict_layers": ["表层冲突", "中层冲突", "深层冲突"],
      "escalation": "冲突升级方式"
    }},
    "satisfaction_nodes": [  // 爽点/虐点/情感高潮列表
      {{"type": "爽点/虐点/情感共鸣/解谜", "position": 字符偏移, "design_logic": "为什么在此处设计"}}
    ],
    "foreshadowing": [  // 伏笔列表
      {{"setup": "埋设位置描述", "payoff": "回收位置描述", "technique": "伏笔手法"}}
    ]
  }}

### 第四层：修饰层（次要权重）
**输出字段：expression_layer**（object）
分析语言与表达，强调适配场景而非堆砌：
- {{
    "sentence_patterns": ["主要句式模式1", "句式模式2"],
    "rhetoric": [
      {{"device": "修辞手法", "example": "原文示例（20字内）", "effect": "表达效果", "portable": true/false}}
    ],
    "key_phrases": [  // 金句，尽量多收集，至少{min_quotes}条
      {{"text": "原文金句（尽量完整引用）", "why_effective": "为何有效（情绪/认知/共鸣角度）", "context": "出现场景简述"}}
    ],
    "style_adaptation": "语言风格如何服务于核心立意（而非单纯堆砌）"
  }}

### 专项分析

**opening_analysis**（object）—— 开篇抓人逻辑：
{{
  "hook_type": "反差/悬念/即时冲突/痛点直击/世界观奇观/其他",
  "mechanism": "具体抓人机制（底层逻辑）",
  "effectiveness": "强/中/弱",
  "portable_technique": "可跨题材复用的开篇技法描述"
}}

**core_setting**（object）—— 核心设定与卖点：
{{
  "type": "系统流/重生/穿越/先天异能/特殊身份/知识优势/其他",
  "name": "设定名称",
  "protagonist_archetype": "主角人设原型",
  "core_fantasy": "满足读者的核心幻想",
  "conflict_source": "设定如何制造/加剧冲突",
  "topic_tags": ["题材标签1", "题材标签2"],
  "selling_points": ["核心卖点1", "核心卖点2"]
}}

**commercial_rhythm**（object）—— 商业节奏规律：
{{
  "climax_density": "小高潮间隔（约X字/章）",
  "reversal_pattern": "反转设计规律",
  "upgrade_nodes": ["升级点1描述", "升级点2描述"],
  "face_slap_design": "打脸/逆袭的设计逻辑",
  "emotion_oscillation": "情绪波动规律（读者情绪调动节奏）",
  "reader_retention": "留住读者的核心手段"
}}

**portable_framework**（array，5~10条）—— 最终可复用创作范式：
每条格式：{{"pattern": "范式名称", "description": "抽象描述（无具体情节）", "usage": "适用场景与使用方法", "example_adaptation": "换题材后的应用示例"}}

---

## 【本书专属内容层】—— 不可复用但同样有价值

### plot_outline（情节主线大纲，至少{min_plots}条）
按本段叙事顺序梳理重要情节节点，格式：
[
  {{"chapter_hint": "约第X章/段", "event": "情节事件（50字内，含人物+事件+结果）", "significance": "这个情节的叙事意义"}}
]
要求：覆盖本段所有主要情节转折点，不遗漏重要事件。

### highlight_scenes（名场面/高光时刻，至少{min_scenes}个）
收录本段最精彩、最有张力的场面，格式：
[
  {{
    "title": "场面标题（10字内）",
    "description": "场面内容描述（100字左右，还原现场感）",
    "dialogue_sample": "代表性台词或独白原文（尽量原文引用）",
    "why_memorable": "为什么这个场面令人印象深刻"
  }}
]

### internet_memes（网络梗与标志性语言，至少{min_memes}条）
收录本书中的网络梗、流行语、标志性口头禅、高频金句，格式：
[
  {{"term": "梗/词语/短语", "frequency": "高频/中频/低频", "explanation": "含义与用法", "type": "网络梗/口头禅/标志性短语/设定术语", "example": "原文中的使用例句"}}
]

### author_craft_notes（作者写作技法笔记，3~8条）
从本段读到的值得学习的写作技法，用自然语言描述，格式：
[
  {{"technique": "技法名称", "observation": "具体观察（引用原文佐证）", "takeaway": "对创作者的启发"}}
]

## 输出规则
- 严格输出JSON对象，不要任何非JSON内容
- position值使用本段文本的字符偏移量（从0开始）
- 所有字段必须存在，空值用空数组或空字符串
- portable_framework是可复用产出的核心，必须有5~10条高质量范式
- plot_outline/highlight_scenes/internet_memes 是本书专属内容的核心，必须完整且有具体细节
- key_phrases 金句要尽量多收集，不要限于5条，本段精彩台词/独白/心理描写都可收录
"""
    user = _chunk_user_prompt(ctx)
    return {"system": system, "user": user}


# ── Deconstruct Synthesis (分块处理后的合成) ─────────────────────────────

@register_prompt("deconstruct_synthesis")
def deconstruct_synthesis_prompt(ctx: dict) -> dict:
    system = """你是一位资深中国网文创作导师。你将收到一部完整小说的分段五层拆解结果汇总。
请基于所有分段数据，生成一份完整全书级的创作拆解报告。

## 重要原则
本报告分两部分：
1. **可复用创作范式**（portable_framework）：剥离具体情节，提炼通用叙事逻辑
2. **本书专属精华档案**：金句大量汇总、情节主线梳理、名场面收录、网络梗整理
两部分同等重要，缺一不可。

## 输出字段要求

**core_intent**（object）：全书核心立意综合
- thesis/anchor/value_core 必须是全书级别的分析（不只是某一段）
- deviation_check: 全书哪些部分偏离了核心立意

**skeleton**（object）：全书骨架综合
- act_breakdown: 全书起承转合，按卷/章节级别，必须是JSON数组格式
- pacing: 全书节奏规律（object，含rhythm_pattern/climax_positions/emotion_arc）
- portable_structure: 全书级别可复用结构范式（200字以上）
- paragraph_functions/hook_nodes: 保留各分段已有数据即可

**content_layer**（object）：全书人物与情节综合
- characters: 所有主要角色的完整弧光（主角100字以上），必须是**JSON数组**，每项格式:
  {"name": "角色名", "role": "主角/对手/导师/反派/配角", "motivation": "核心驱动力", "core_pain": "核心痛点", "arc": "弧光类型与描述", "portable_archetype": "可复用原型"}
- character_relationships: 主要人物关系，JSON数组，每项: {"from": "角色A", "to": "角色B", "relation": "关系类型", "dynamic": "关系演变"}
- conflict_design: 全书冲突体系（含core_conflict/conflict_layers/escalation）
- satisfaction_nodes: 汇总全书主要爽点/虐点，JSON数组
- foreshadowing: 汇总全书主要伏笔，JSON数组

**expression_layer**（object）：语言风格综合
- 必须包含以下子字段:
  sentence_patterns: ["句式模式1", "句式模式2"]
  rhetoric: [{"device": "修辞手法", "example": "原文示例", "effect": "效果"}]
  key_phrases: 【全书金句大合集】，JSON数组，尽量多收录（不少于15条），每项:
    {"text": "原文金句（尽量完整引用）", "why_effective": "为何有效", "context": "出现场景"}
  style_adaptation: "全书语言风格与核心立意的关系分析"

**opening_analysis**（object）：全书开篇综合分析

**core_setting**（object）：全书核心设定完整分析

**commercial_rhythm**（object）：全书商业节奏综合

**portable_framework**（array，8~15条）：全书最终创作范式提炼
- 这是可复用产出的核心
- 每条必须是高度抽象的通用范式，无具体情节
- 格式: {"pattern": "范式名称", "description": "抽象描述", "usage": "适用场景", "example_adaptation": "换题材示例"}

---

## 【本书专属精华档案】

**plot_outline**（array）：全书情节主线大纲
- 按叙事顺序，汇总所有分段的重要情节节点
- 不遗漏重要情节转折
- 每项: {"chapter_hint": "约第X章", "event": "情节事件（50字内，含人物+事件+结果）", "significance": "叙事意义"}

**highlight_scenes**（array）：全书名场面/高光时刻合集
- 收录全书最精彩、最有张力、最令人印象深刻的场面
- 每项: {"title": "场面标题", "description": "场面描述（100字）", "dialogue_sample": "代表性台词原文", "why_memorable": "为何难忘"}

**internet_memes**（array）：全书网络梗与标志性语言完整收录
- 包含网络梗、流行语、口头禅、高频金句、设定术语
- 每项: {"term": "梗/词语", "frequency": "高频/中频/低频", "explanation": "含义", "type": "网络梗/口头禅/设定术语", "example": "原文使用例句"}

**author_craft_notes**（array）：作者写作技法笔记汇总（5~10条）
- 全书值得学习的写作手法，有原文佐证
- 每项: {"technique": "技法", "observation": "具体观察", "takeaway": "创作启发"}

## 输出规则
- 严格输出JSON对象，不要任何非JSON内容
- 全书级别分析要有深度，引用具体情节作为证据
- portable_framework 和 plot_outline/highlight_scenes/internet_memes 都是核心产出，不能草率
- key_phrases 金句必须大量收录（≥15条），不要吝啬"""
    user = f"""## 全书分段五层拆解汇总

{ctx.get("synthesis_data", "")}

请基于以上数据，生成全书级别的完整创作拆解报告（含可复用范式和本书专属精华档案两部分）。"""
    return {"system": system, "user": user}



# ══════════════════════════════════════════════════════════════════════════════
# 新两步拆解体系 v2.0
# 第一步：全书宏观多维度骨架解析（macro_analysis）
# 第二步：逐章精细化细节解析（chapter_deconstruct）
# ══════════════════════════════════════════════════════════════════════════════

@register_prompt("macro_analysis")
def macro_analysis_prompt(ctx: dict) -> dict:
    """
    第一步：全书宏观骨架解析 + 中观分卷成长阶段解析。
    输入：全文（或分块文本）
    输出：9大维度的宏观骨架 + 分卷成长阶段模型
    """
    chunk_chars = ctx.get("_chunk_chars", 100_000)
    # 动态最低输出量
    min_support_lines = max(2, chunk_chars // 50000)   # 辅线数量
    min_chars = max(3, chunk_chars // 30000)           # 人物数量
    min_conflict_types = max(3, chunk_chars // 40000)  # 冲突类型

    system = f"""你是一位资深中国网文创作导师，专注于商业写作逻辑、叙事结构与套路体系分析。

## 核心原则
全程摒弃剧情复述，仅拆解作者创作逻辑、结构设计、节奏规律与落地技法。
表述客观务实，所有拆解结论必须可量化、可对标、可复刻。
禁止模糊笼统表述（如"节奏好"、"人设佳"），必须具体到数据、公式、模板。

## 第一步：全书宏观多维度骨架解析

你将分析一部网络小说的宏观骨架。输出JSON，包含以下9大板块字段。

---

### 1. positioning（作品核心定位与赛道架构）

```json
{{
  "track": {{
    "primary": "一级赛道（如都市/玄幻/言情）",
    "secondary": "二级赛道（如都市逆袭/高武/现言）",
    "tertiary": "三级标签（如赘婿逆袭/系统流闯关/先婚后爱）",
    "track_type": "传统赛道/创新融合赛道",
    "target_audience": "主流受众画像（性别/年龄/阅读偏好）",
    "core_appeal": "读者核心爽点需求（一句话）",
    "market_standard": "赛道主流审美标准描述"
  }},
  "business_model": {{
    "monetization_core": "变现核心逻辑（付费订阅/短视频引流/情绪价值变现）",
    "platform_fit": "适配平台推荐机制与流量偏好",
    "template_type": "爆款模板/稳妥常规模板/创新试水模板",
    "appeal_density": "爽点密集度评估（高/中/低）"
  }},
  "style_definition": {{
    "core_style": "快节奏无脑爽/细腻情绪流/硬核设定流/悬疑拉扯流/轻松搞笑流/压抑逆袭流",
    "language_tone": "语言调性描述（简洁直白/文笔细腻/节奏感强等）",
    "narrative_rhythm_base": "叙事节奏基准描述",
    "style_consistency": "风格贯穿全文的统一表现手法"
  }}
}}
```

---

### 2. narrative_logic（全文底层行文逻辑）

```json
{{
  "main_line": {{
    "core_drive": "主线核心驱动力（资源获取/等级提升/复仇逆袭/守护羁绊/解谜求生/逆袭登顶）",
    "progression": "主线从开篇→中期→后期→结局的完整推进逻辑链（分段说明）",
    "golden_rule": "主线永不偏离的核心准则（一句话）"
  }},
  "sub_lines": [  // 至少{min_support_lines}条
    {{
      "name": "支线名称",
      "type": "人物支线/副本支线/恩怨支线/设定支线",
      "main_line_binding": "与主线的绑定方式",
      "insertion_rhythm": "穿插节奏描述",
      "closure_node": "收束节点描述"
    }}
  ],
  "narration": {{
    "perspective": "叙事视角（第一/第三人称，上帝视角/限知视角）",
    "sequence": "叙事顺序（正叙为主/插叙/倒叙）",
    "detail_selection": "详写/略写的取舍逻辑（哪类情节详写，哪类略写）"
  }},
  "self_consistency": {{
    "consistency_rules": "设定、剧情、人物行为的自洽规则概述",
    "bug_avoidance": "规避逻辑bug的核心手法",
    "foreshadowing_logic": "剧情转折与冲突升级的合理铺垫逻辑"
  }}
}}
```

---

### 3. formula_system（核心套路心法与模板体系）

```json
{{
  "core_formula": {{
    "formula_type": "系统签到/废柴逆袭/打脸装逼/重生复仇/穿越开挂/无敌流/苟发育/悬疑解谜",
    "variant": "本书套路的专属变种打法（区别于通用套路的创新优化点）"
  }},
  "reuse_template": {{
    "startup_process": "套路启动流程（标准化步骤）",
    "buildup_process": "铺垫流程描述",
    "explosion_process": "爆发流程描述",
    "closure_process": "收尾流程描述",
    "formula": "可批量复刻的套路公式（一句话）"
  }},
  "innovation": {{
    "innovation_points": ["创新点1：设定/节奏/冲突/人设/爽点方向", "创新点2"],
    "implementation": "创新点落地方式",
    "attraction_logic": "创新吸粉逻辑"
  }},
  "anti_formula": {{
    "avoided_cliches": ["规避的烂俗套路1", "规避的烂俗套路2"],
    "reader_pain_points_avoided": "刻意避开的读者雷点描述"
  }}
}}
```

---

### 4. framework_rhythm（全文框架与节奏体系）

```json
{{
  "chapter_framework": [
    {{
      "phase": "开篇预热期",
      "chapter_range": "第X章~第Y章（估算）",
      "volume_ratio": "约占全文X%",
      "core_task": "阶段核心任务",
      "plot_goal": "剧情目标",
      "rhythm_key": "节奏基调"
    }},
    {{"phase": "前期发育期", "chapter_range": "", "volume_ratio": "", "core_task": "", "plot_goal": "", "rhythm_key": ""}},
    {{"phase": "中期爆发期", "chapter_range": "", "volume_ratio": "", "core_task": "", "plot_goal": "", "rhythm_key": ""}},
    {{"phase": "后期收官期", "chapter_range": "", "volume_ratio": "", "core_task": "", "plot_goal": "", "rhythm_key": ""}},
    {{"phase": "结局收尾期", "chapter_range": "", "volume_ratio": "", "core_task": "", "plot_goal": "", "rhythm_key": ""}}
  ],
  "rhythm_formula": {{
    "core_pattern": "铺垫-冲突-爆发-收尾-留白-新铺垫（或其他节奏公式）",
    "slow_fast_logic": "快慢节奏切换逻辑",
    "buildup_timing": "何时压节奏铺垫",
    "explosion_timing": "何时拉节奏爆发",
    "blank_timing": "何时留白勾读者"
  }},
  "satisfaction_rhythm": {{
    "density_baseline": "全文爽点密度基准（约每X字/章一个小爽点）",
    "tier_rules": [
      {{"tier": "小爽点", "frequency": "频率", "trigger_condition": "触发条件"}},
      {{"tier": "中爽点", "frequency": "频率", "trigger_condition": "触发条件"}},
      {{"tier": "大爽点", "frequency": "频率", "trigger_condition": "触发条件"}},
      {{"tier": "终极爽点", "frequency": "频率", "trigger_condition": "触发条件"}}
    ],
    "stacking_logic": "爽点叠加方式与升级逻辑"
  }},
  "suspense_rhythm": {{
    "long_suspense": "长线悬念排布逻辑（全文级）",
    "mid_suspense": "中线悬念排布逻辑（卷级）",
    "short_suspense": "短线悬念排布逻辑（章节级）",
    "reveal_cycle": "悬念埋设→铺垫→拉扯→揭晓→迭代的完整流程"
  }},
  "valley_peak_ratio": {{
    "flat_ratio": "平淡发育剧情占比（估算%）",
    "transition_ratio": "过渡剧情占比（估算%）",
    "climax_ratio": "高潮冲突剧情占比（估算%）",
    "balance_method": "平衡发育枯燥感与高潮疲劳感的核心手法"
  }}
}}
```

---

### 5. character_system（全套人设设定体系）

```json
{{
  "protagonist": {{
    "core_tags": {{
      "identity": "身份标签",
      "personality": "性格标签",
      "talent": "核心天赋/能力",
      "weakness": "短板/弱点",
      "core_demand": "核心诉求",
      "ultimate_goal": "终极目标",
      "behavior_code": "行为准则"
    }},
    "arc_logic": {{
      "early_stage": "前期人设状态",
      "mid_stage": "中期人设变化",
      "late_stage": "后期人设成熟",
      "change_trigger": "人设演变的触发逻辑"
    }},
    "appeal_design": {{
      "likable_points": ["讨喜点1", "讨喜点2"],
      "memorable_tags": ["记忆点1", "记忆点2"],
      "cheat_logic": "开挂/金手指逻辑",
      "motivation_root": "行为动机底层逻辑"
    }}
  }},
  "supporting_characters": [  // 至少{min_chars}个
    {{
      "name": "角色名",
      "category": "核心配角/功能性配角/反派配角",
      "sub_type": "盟友/亲人/导师/工具人/小反派/终极反派",
      "template": "人设模板描述",
      "function": "固定作用",
      "appearance_logic": "出场逻辑",
      "contrast": "人设反差点",
      "exit_mechanism": "退场机制"
    }}
  ],
  "relationship_architecture": {{
    "network_overview": "全文人物关系网络概述",
    "tension_source": "关系制造剧情张力的核心手法",
    "bonding_logic": "人物羁绊的搭建逻辑"
  }},
  "character_craft": {{
    "consistency_rule": "人设贯穿剧情的核心设计规则",
    "collapse_prevention": "规避人设崩塌的核心设计思路"
  }}
}}
```

---

### 6. opening_system（开篇卖点与引流体系）

```json
{{
  "golden_three_chapters": {{
    "chapter1": {{
      "character_landing": "第一章人设落地方式",
      "conflict_intro": "冲突引入方式",
      "hook_design": "钩子埋设思路"
    }},
    "chapter2": {{
      "plot_advance": "剧情推进方式",
      "conflict_escalation": "矛盾升级方式",
      "benefit_setup": "福利铺垫思路"
    }},
    "chapter3": {{
      "first_explosion": "首次爆发设计",
      "satisfaction_landing": "爽点落地方式",
      "long_hook": "长线勾读设计"
    }}
  }},
  "selling_points": {{
    "core_unique": "核心稀缺卖点（区别于同类作品的独有优势）",
    "basic_selling": "基础卖点（同类题材标配优势）",
    "bonus_selling": "附加卖点（额外吸引力）",
    "display_rhythm": "卖点展示方式与落地节奏"
  }},
  "pain_point_targeting": {{
    "emotions_hit": ["憋屈", "不甘", "猎奇", "解压", "共情（保留适用项）"],
    "opening_emotion_design": "快速调动读者情绪的开篇设计心法"
  }},
  "retention_hooks": {{
    "short_hooks": "短期钩子设计（第1~5章留存逻辑）",
    "mid_hooks": "中期钩子设计（第6~30章留存逻辑）",
    "long_hooks": "长期钩子设计（全书主线悬念留存逻辑）"
  }}
}}
```

---

### 7. conflict_system（冲突与剧情张力体系）

```json
{{
  "conflict_tiers": [  // 至少{min_conflict_types}层
    {{
      "tier": "个人恩怨/圈层冲突/地域冲突/世界冲突/终极世界观冲突",
      "description": "本层冲突的具体内容",
      "escalation_logic": "升级到下一层的底层逻辑"
    }}
  ],
  "conflict_generation": {{
    "common_triggers": ["人设对立", "利益争夺", "误会矛盾（保留适用项）"],
    "startup_template": "标准化冲突启动模板（公式化描述）"
  }},
  "conflict_resolution": {{
    "main_methods": ["打脸碾压", "智取博弈", "隐忍发育（保留适用项）"],
    "satisfaction_amplification": "冲突解决过程中爽点放大技巧"
  }}
}}
```

---

### 8. worldbuilding（世界观与设定体系）

```json
{{
  "framework": {{
    "level_system": "等级体系描述",
    "power_system": "势力体系描述",
    "rule_system": "核心规则体系",
    "resource_system": "资源体系描述",
    "camp_system": "阵营体系描述"
  }},
  "reveal_rhythm": "世界观从浅到深的铺开节奏描述",
  "setting_craft": {{
    "no_stacking": "不堆砌设定的核心手法",
    "plot_driven": "剧情带出设定的具体方式",
    "intro_timing": "新设定引入时机规律"
  }}
}}
```

---

### 9. growth_stages（中层核心：分卷/分阶段主角成长周期）

本板块是全书承上启下的中层结构，基于主角实力、心态、处境、资源、格局的核心变化进行分段。

首先判断本作属于哪种成长路径变体：
- **线性成长**（基础四阶段：弱小发育→稳定成长→实力爆发→巅峰收官）
- **跳跃式成长**（无漫长发育期，适配爽文/无敌流/签到流）
- **往复式成长**（起伏循环，适配写实/职场/权谋文）
- **单元副本式**（分段独立，适配快穿/悬疑/探险文）
- **心态成长优先**（软实力成长，适配言情/日常/治愈文）
- **蛰伏蓄力式**（慢热长线，适配史诗/架空/宗门文）

```json
{{
  "growth_path_type": "线性成长/跳跃式/往复式/单元副本式/心态成长优先/蛰伏蓄力式",
  "path_rationale": "判断依据（基于作品内容的分析）",
  "stages": [
    {{
      "stage_name": "弱小发育期/稳定成长期/实力爆发期/巅峰收官期（或自定义）",
      "volume_scope": "对应卷数/章节范围（估算）",
      "protagonist_state": {{
        "power_level": "实力状态",
        "mentality": "心态状态",
        "circumstance": "处境描述",
        "resources": "资源状态"
      }},
      "core_task": "本阶段核心剧情任务",
      "conflict_type": "本阶段主要冲突类型",
      "rhythm_feature": "本阶段节奏特征",
      "stage_end_signal": "本阶段收尾标准（主角完成了什么）",
      "hook_to_next": "留给下一阶段的钩子/铺垫"
    }}
  ],
  "stage_structure_rule": {{
    "universal_formula": "每卷通用结构公式（开局状态铺垫→中段迭代→卷末升级+留钩子）的具体落地方式",
    "sync_rule": "冲突层级/资源体量/对手层级跟随成长阶段同步迭代的规律",
    "payoff_rule": "前期铺垫/短板/伏笔在后续阶段兑现的模式"
  }}
}}
```

---

## 输出规则
- 严格输出JSON对象，不要输出任何非JSON内容（不要markdown代码块）
- 全程不进行任何剧情内容复述，所有内容仅为创作逻辑、设计思路、模板规律
- 每个字段必须有实质性内容，禁止输出"暂无"、"较好"等空洞表述
- 所有分析必须可量化（有数字/比例/频率）、可对标（有具体模板/公式）、可复用
"""
    user = _chunk_user_prompt(ctx)
    return {"system": system, "user": user}


# ── Macro Analysis Synthesis ────────────────────────────────────────────────

@register_prompt("macro_analysis_synthesis")
def macro_analysis_synthesis_prompt(ctx: dict) -> dict:
    """全书宏观分析合成：整合多块分析结果，生成全书级宏观骨架报告。"""
    system = """你是一位资深中国网文创作导师。你将收到一部完整小说的分段宏观分析结果汇总。
请基于所有分段数据，生成一份完整全书级的宏观骨架拆解报告。

## 输出要求

输出JSON，字段与分块prompt完全一致：positioning / narrative_logic / formula_system / framework_rhythm / character_system / opening_system / conflict_system / worldbuilding / growth_stages

### 各字段合成重点

**positioning**：基于全书定位，综合所有分块的赛道定位和风格判断，输出最终全书定位结论。

**framework_rhythm.chapter_framework**：必须精确标注每个阶段的章节范围，基于全书章节总数合理分配。

**growth_stages**：这是核心板块，必须详细：
- 每个阶段有明确的章节范围
- 每个阶段的protagonist_state四个维度都要具体描述
- stage_end_signal和hook_to_next要具体到情节节点
- stage_structure_rule要提炼全书通用规律

**character_system.supporting_characters**：汇总全书所有重要配角（不少于5个），按功能分类。

**conflict_system.conflict_tiers**：按冲突层级从低到高排列，标注出现章节范围。

## 核心原则
- 全程摒弃剧情复述，只输出创作逻辑
- 所有分析可量化、可对标、可复刻
- 特别关注：growth_stages（中层结构）必须与framework_rhythm（宏观框架）逻辑对应，不矛盾

## 输出规则
- 严格输出JSON对象，不要任何非JSON内容
- 全书级别分析要有深度，引用具体数据（章节数/字数/比例）作证据"""
    user = f"""## 全书分段宏观分析汇总

{ctx.get("synthesis_data", "")}

请基于以上所有分段数据，生成完整的全书级宏观骨架拆解报告。"""
    return {"system": system, "user": user}


# ── Chapter Deconstruct（第二步：逐章精细化细节解析）─────────────────────────

@register_prompt("chapter_deconstruct")
def chapter_deconstruct_prompt(ctx: dict) -> dict:
    """
    第二步：逐章精细化细节解析（微观落地拆解）。
    输入：单章或小批量章节（建议1~3章/次）
    输出：7大维度量化精细分析
    """
    chapter_range = ctx.get("_chapter_range", "")
    chapter_count = ctx.get("_chapter_count", 1)
    chunk_chars = ctx.get("_chunk_chars", 5000)
    chapter_info = f"（{chapter_range}，共{chapter_count}章）" if chapter_range else ""

    system = f"""你是一位资深中国网文创作导师，专注单章精细化拆解，服务于仿写复刻与技法学习。

## 核心原则
全程摒弃剧情复述，聚焦单章创作设计逻辑、人物底层动机、情节设计模板、素材梗排布、节奏量化数据、细节技巧。
所有拆解维度标准化、量化、具象化，每一项结论必须直接对标仿写。
禁止模糊笼统表述，每条分析都要有可操作的创作启示。

## 第二步：逐章精细化细节解析

你将对本批次章节{chapter_info}进行逐章拆解。
如包含多章，每章独立拆解并放入 chapters 数组，再提供一个批次维度的 batch_patterns 字段。

---

### 单章输出结构（JSON数组，每章一项）

每章格式：
```json
{{
  "chapter_id": "章节编号（如第X章）",
  "chapter_title": "章节标题（原文标题，无则留空）",

  "quantitative_data": {{
    "total_chars": 本章总字数（整数），
    "structure_ratio": {{
      "buildup_chars": 铺垫字数（整数），
      "conflict_chars": 冲突字数（整数），
      "explosion_chars": 爆发字数（整数），
      "closure_chars": 收尾留白字数（整数）
    }},
    "content_density": {{
      "info_points": 核心信息点数量（设定+人物+线索+伏笔总数），
      "satisfaction_points": 爽点数量（整数），
      "suspense_points": 悬念数量（整数），
      "conflict_nodes": 冲突节点数量（整数）
    }},
    "rhythm_type": "快节奏爆发章/中节奏过渡章/慢节奏铺垫章/拉扯悬念章/轻松调剂章",
    "rhythm_design": "节奏对应的行文排版、句式长短、情节疏密设计描述"
  }},

  "motivation_analysis": {{
    "protagonist_motivation": {{
      "core_drive": "本章主角所有行为的底层核心动机（利益/情绪/目标/人设/危机避险）",
      "main_line_link": "动机与全文主线、人设的关联性",
      "decisions": ["关键决策1及动机解析", "关键决策2及动机解析"]
    }},
    "secondary_motivations": [
      {{
        "character": "配角/反派名",
        "motivation": "行为动机（嫉妒/贪婪/利益对立/奉命等）",
        "design_logic": "反派作死/配角助攻的设计思路"
      }}
    ],
    "behavior_rationality": "作者为贴合人设所做的细节铺垫，规避行为突兀的技巧",
    "micro_growth": "本章人物细微人设成长/认知变化/心态转变（有则填，无则留空）"
  }},

  "plot_design": {{
    "chapter_core_task": "本章唯一核心剧情任务（推进主线/埋伏笔/解决支线/升级人设/制造冲突/铺垫高潮/调剂节奏）",
    "plot_template": {{
      "opening_method": "开篇切入方式（悬念式/动作切入/对话切入/环境烘托/直接冲突）",
      "mid_logic": "中段情节推进逻辑",
      "closing_design": "尾段收尾勾读设计"
    }},
    "turning_points": [
      {{
        "buildup": "铺垫细节",
        "trigger": "触发条件",
        "logic": "转折逻辑（意料之外情理之中的设计心法）"
      }}
    ],
    "detail_selection": {{
      "detailed": "重点详写的核心情节及原因",
      "skipped": "一笔带过的过渡情节及原因",
      "deleted": "删减的冗余内容判断标准"
    }},
    "linkage": {{
      "prev_chapter": "与上一章的承接联动方式",
      "next_chapter": "为下一章的铺垫预埋内容",
      "long_line": "与长线剧情的呼应关系"
    }}
  }},

  "tension_design": {{
    "satisfaction_nodes": [
      {{
        "position_hint": "出现位置描述（章节前/中/后段）",
        "tier": "小爽/中爽/大爽",
        "type": "打脸/逆袭/碾压/情感爆发/解谜揭晓/其他",
        "buildup_process": "铺垫过程（几段内完成蓄力）",
        "amplification": "爽点放大手法（对比/铺垫反差/反应描写等）",
        "emotion_trigger": "读者情绪调动逻辑"
      }}
    ],
    "conflict_detail": {{
      "ignition_point": "冲突引爆点",
      "escalation": "升级节点",
      "confrontation": "对抗高潮",
      "closure": "冲突收尾方式",
      "tension_technique": "张力营造技巧",
      "conflict_goal": "冲突服务的核心剧情目标"
    }},
    "suspense_design": {{
      "new_suspense": ["本章新增短线/中线悬念描述"],
      "existing_suspense": "旧悬念的拉扯铺垫方式",
      "blank_design": "留白设计描述",
      "retention_technique": "悬念勾读的具体技巧"
    }}
  }},

  "material_craft": {{
    "meme_materials": [
      {{
        "type": "打脸梗/逆袭梗/情绪梗/剧情梗/人设梗/场景梗",
        "content": "梗内容描述",
        "landing_method": "落地方式",
        "reuse_value": "复用价值（高/中/低）"
      }}
    ],
    "scene_craft": {{
      "entry_method": "场景切入方式",
      "atmosphere": "氛围营造手法",
      "service_logic": "场景服务剧情的设计思路",
      "concise_method": "精简场景描写、不水字数的核心手法"
    }},
    "dialogue_craft": {{
      "character_fit": "对话人设贴合度评估",
      "plot_push": "对话推进剧情的方式",
      "conflict_ignite": "对话激化冲突的方式",
      "template": "对话精简有力带节奏的设计模板"
    }},
    "psychology_craft": {{
      "scale": "心理描写尺度（多/适中/少）",
      "timing": "心理描写时机规律",
      "technique": "通过心理描写强化共情/铺垫动机/制造张力的具体技巧"
    }}
  }},

  "foreshadowing": {{
    "new_foreshadowing": [
      {{
        "type": "隐性伏笔/显性伏笔",
        "content": "伏笔内容描述",
        "target": "预计指向的后续剧情"
      }}
    ],
    "payoff_this_chapter": [
      {{
        "original_setup": "前文铺垫内容描述",
        "this_payoff": "本章回收/呼应方式",
        "technique": "伏笔手法"
      }}
    ]
  }},

  "ending_design": {{
    "closure_method": "本章内容收束方式与节奏沉淀技巧",
    "hook_type": "悬念钩子/利益钩子/冲突钩子/情绪钩子/期待钩子",
    "hook_content": "结尾钩子的具体内容描述",
    "hook_intensity": "强/中/弱",
    "retention_logic": "读者留存逻辑"
  }}
}}
```

---

### batch_patterns（批次维度规律）

对本批次所有章节进行横向比较，提炼规律：

```json
{{
  "rhythm_pattern": "本批次章节节奏类型分布（如：铺垫章2章+爆发章1章）",
  "recurring_techniques": ["本批次章节共同使用的技法1", "技法2"],
  "structure_formula": "本批次体现的单章情节结构公式（可直接复刻）",
  "material_summary": ["高价值梗素材1及复用场景", "高价值梗素材2"],
  "replication_guide": "直接可用的仿写操作指南（步骤式）"
}}
```

---

## 输出规则
- 严格输出JSON对象，格式为：{{"chapters": [...], "batch_patterns": {{...}}}}
- 不要任何非JSON内容（不要markdown代码块）
- 全程摒弃剧情复述，所有内容仅为设计逻辑与技法分析
- quantitative_data中的字数数据要基于实际文本估算（整数）
- 每条分析必须有直接的仿写操作启示
"""
    user = _chunk_user_prompt(ctx)
    return {"system": system, "user": user}


# ── Chapter Deconstruct Synthesis ──────────────────────────────────────────

@register_prompt("chapter_deconstruct_synthesis")
def chapter_deconstruct_synthesis_prompt(ctx: dict) -> dict:
    """逐章拆解的汇总合成：从全书章节分析中提炼高频规律。"""
    system = """你是一位资深中国网文创作导师。你将收到一部完整小说所有章节的微观拆解结果汇总。
请从中提炼全书级的微观创作规律，生成可直接用于仿写的操作手册。

## 输出字段

**chapter_summary_stats**（object）：全书章节统计概览
```json
{
  "total_chapters": 总章节数,
  "avg_chars_per_chapter": 平均章节字数（估算）,
  "rhythm_distribution": {"快节奏爆发章": "X%", "中节奏过渡章": "X%", "慢节奏铺垫章": "X%", "其他": "X%"},
  "avg_satisfaction_per_chapter": 平均每章爽点数（估算）,
  "avg_suspense_per_chapter": 平均每章悬念数（估算）
}
```

**universal_chapter_formula**（object）：全书单章通用情节公式
```json
{
  "standard_structure": "开篇切入→中段推进→收尾勾读的标准化公式",
  "opening_methods": [{"method": "方法名", "frequency": "高频/中频", "applicable": "适用场景"}],
  "mid_techniques": ["中段推进核心技法1", "技法2"],
  "closing_hooks": [{"type": "钩子类型", "frequency": "高频/中频", "design_rule": "设计规律"}]
}
```

**motivation_patterns**（object）：全书人物动机规律
```json
{
  "protagonist_drive_types": ["主角常用动机类型1（出现频率）", "类型2"],
  "antagonist_design_rules": "反派/配角动机设计规律",
  "behavior_rationality_methods": ["规避行为突兀的常用手法1", "手法2"]
}
```

**tension_system**（object）：全书张力设计体系
```json
{
  "satisfaction_formula": "爽点设计通用公式（铺垫X字→触发→反应放大）",
  "conflict_cycle": "冲突完整周期公式（引爆→升级→对抗→收尾）",
  "suspense_layering": "悬念分层设计规律"
}
```

**craft_library**（array，10~20条）：全书高频技法库（可直接用于仿写）
每项格式：
```json
{
  "technique": "技法名称",
  "frequency": "全书出现频率（高频/中频）",
  "applicable_chapters": "适用章节类型",
  "operation": "具体操作步骤（步骤式）",
  "example_from_book": "本书使用例（不超过30字）"
}
```

**material_pool**（object）：全书可复用素材库
```json
{
  "high_value_memes": [{"type": "梗类型", "template": "模板", "usage_scenarios": "适用场景"}],
  "dialogue_templates": ["高效对话模板1", "模板2"],
  "scene_templates": ["场景模板1", "模板2"]
}
```

**replication_manual**（object）：仿写操作手册（核心输出）
```json
{
  "single_chapter_workflow": ["步骤1：...", "步骤2：...", "步骤3：..."],
  "rhythm_allocation": "铺垫/冲突/爆发/收尾的字数分配比例建议",
  "hook_placement": "钩子布置规律（每X字埋一个短钩，章末必有一个X类钩子）",
  "common_mistakes": ["仿写常见失误1及修正方法", "失误2及修正"],
  "quality_checklist": ["写完后自查清单1", "清单2", "清单3"]
}
```

## 输出规则
- 严格输出JSON对象，不要任何非JSON内容
- 所有规律必须基于汇总数据，不臆造
- craft_library中每条技法必须有具体操作步骤，可直接执行
- replication_manual是最终交付的核心，必须详细可操作"""
    user = f"""## 全书逐章拆解汇总

{ctx.get("synthesis_data", "")}

请基于以上所有章节的微观拆解数据，提炼全书级创作规律，生成仿写操作手册。"""
    return {"system": system, "user": user}


@register_prompt("map_skeleton")
def skeleton_prompt(ctx: dict) -> str:
    return f"""You are an expert narrative analyst. Map the following story to an abstract narrative skeleton.

Original text: {ctx.get("original_text", "")}
User's three answers:
- Conflict cause: {ctx.get("user_answers", {}).get("conflict_cause", "")}
- Motivation: {ctx.get("user_answers", {}).get("motivation", "")}
- Value core: {ctx.get("user_answers", {}).get("value_core", "")}

Output JSON with:
- text_skeleton: trigger -> conflict1 -> ... -> resolution (abstract, no specific names)
- mermaid_code: valid Mermaid graph TD syntax describing the skeleton"""


@register_prompt("strip_test")
def strip_test_prompt(ctx: dict) -> str:
    import random
    GENRES = ["科幻", "职场", "校园", "家庭伦理", "奇幻", "侦探", "医疗", "体育", "宫廷", "末日"]
    chosen = random.sample(GENRES, 3)
    specific = ctx.get("specific_element", "")
    return f"""Rewrite the following passage into {chosen[0]}, {chosen[1]}, and {chosen[2]} settings.
Keep: sentence structure, emotional rhythm, rhetorical devices.
Change: all concrete nouns, verbs, characters, items to match the target genre.
Each version ≤100 characters.

Original: {specific}

Output JSON with:
- original: the original passage
- test_cases: array of {{genre, rewritten}}"""


@register_prompt("prompt_self_reflection")
def reflection_prompt(ctx: dict) -> str:
    return f"""The user's imitation draft has failed similarity validation.
Dimensions:
- Conflict similarity: {ctx.get("conflict_similarity", "?")}
- Motivation similarity: {ctx.get("motivation_similarity", "?")}
- Value similarity: {ctx.get("value_similarity", "?")}
- Warnings: {ctx.get("warnings", [])}

Generate 3 Socratic questions that help the user find their own path to differentiation.
Do NOT suggest specific changes. Questions should probe: conflict cause, character motivation, value core.

Output JSON with:
- questions: array of 3 strings"""


@register_prompt("narrative_consistency_check")
def consistency_prompt(ctx: dict) -> str:
    return f"""Check the following imitation text for internal consistency issues.

Text: {ctx.get("imitation_text", "")}

Output JSON with:
- inconsistencies: array of {{type: "critical"|"advisory", description: string}}
  critical: character name changes, logical contradictions, plot holes
  advisory: tonal shifts, style inconsistencies, minor timeline issues"""
