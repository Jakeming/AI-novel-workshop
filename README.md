# Deconstruct Studio (拆文工坊)

> AI 辅助拆解-仿写-校验闭环训练系统，实现从"看懂好文"到"写出好文"的能力迁移

## 📋 目录

- [项目概述](#项目概述)
- [核心功能](#核心功能)
- [技术架构](#技术架构)
- [文件分布](#文件分布)
- [快速启动](#快速启动)
- [API 接口](#api-接口)
- [测试覆盖](#测试覆盖)
- [下一步优化方向](#下一步优化方向)

---

## 项目概述

**Deconstruct Studio** 是一个为成长型创作者打造的 Web 应用，通过 7 节点工作流引导用户完成从选文到仿写校验的完整闭环：

1. **选文导入** - 支持剪贴板、URL、文件上传、手动输入
2. **AI 深度精读** - 情绪曲线、钩子位置、段落功能标注
3. **分层拆解** - 五层分析体系（核心/骨架/内容/修饰/专属）
4. **灵气筛选** - 跨题材脱衣测试验证可迁移性
5. **生成骨架** - 叙事骨架 + Mermaid 流程图
6. **仿写重构** - 三问自检 + 编辑器
7. **校验复盘** - 三维相似度检测 + 诊断引导

### 核心价值

- **AI 负责机械化分析**：自动提取情绪曲线、识别钩子、分类通用逻辑 vs 专属桥段
- **人类保留审美判断**：逐条确认通用逻辑、自主决定是否收录灵气
- **强制练习闭环**：冷却期机制防止思维定势，苏格拉底式提问引导自我突破

---

## 核心功能

### ✅ 已实现功能

#### 1. AI 引擎（Python FastAPI）

- **7 个 LLM 驱动任务**：
  - `deep_read` - 深度精读（摘要、情绪曲线、钩子、人物弧光、商业节奏）
  - `deconstruct` - 分层拆解（五层分析 + 专属内容层）
  - `map_skeleton` - 叙事骨架生成（文字版 + Mermaid）
  - `strip_test` - 跨题材脱衣测试（随机 3 个反差领域改写）
  - `check_similarity` - 相似度校验（骨架 Jaccard + 情绪 DTW + 嵌入余弦）
  - `prompt_self_reflection` - 苏格拉底式自省提问
  - `macro_analysis` - v2.0 全书宏观骨架解析（9 大维度）
  - `chapter_deconstruct` - v2.0 逐章精细化细节解析（7 大维度量化）

- **分块处理策略**：
  - 短文本（≤10 万字）：单次 LLM 调用
  - 长文本（>10 万字）：自动分块 + SSE 流式进度 + Synthesis 合成
  - `TextChunker`：按字符数分段（100,000 字/块，2,000 字重叠）
  - `ChapterAwareChunker`：按章节边界分段（20 章/块，无重叠）

- **Fallback 降级机制**：
  - 无 API Key 时自动生成基于输入特征的 mock 数据
  - 根据关键词猜测题材（科幻/奇幻/都市/古风/悬疑/言情）
  - 确定性伪随机输出（`random.seed(hash(text))`）

- **规则引擎**：
  - 冷却计时（连续失败触发 24h 冷却）
  - 频次控制（每日最多 1 次新稿提交）
  - 三阶段状态机（新手→成长→成熟）
  - 动态阈值放宽（`previous_failures ≥ 3` 时临时上调 10%）

- **守护服务（Guardian-AI）**：
  - 5 个监控探针：驳回死循环、灵气库污染、骨架多样性、滥用检测、速率限制
  - 批处理模式加载 `ProbeContext`，每轮周期运行

#### 2. 前端（TypeScript + Vite）

- **7 节点工作流 SPA**：
  - WorkflowController 状态机集中管理
  - UI 组件只读不写，`canEnter(node)` 封装跨节点依赖和冷却锁定
  - Chart.js 可视化（情绪曲线折线图、相似度雷达图）

- **四种文本导入方式**：
  - 剪贴板粘贴（`navigator.clipboard.readText()`）
  - URL 导入（后端抓取 + HTML 去标签）
  - 文件上传（`.md` / `.txt`，UTF-8）
  - 手动输入（实时字数统计）

- **LLM 设置机制**：
  - 前端顶部 ⚙️ 按钮配置 API Key / Base URL / Model
  - 保存到 `localStorage`，每次请求自动注入 `llm_config`
  - 后端 per-request OpenAI client 创建

#### 3. 发布模块（Publish Module）

- **网页发布**：番茄小说适配器（Playwright 浏览器自动化）
- **Cookie 管理**：加密存储平台登录态（AES 加密）
- **批量发布**：一次添加多章，自动排队发布
- **定时发布**：指定时间自动发布章节
- **作者有话说**：章节前后自动添加 PS / 作者说
- **任务队列持久化**：SQLite 存储任务状态，重启不丢失
- **57 个单元测试全部通过**

#### 4. 数据库

- **双实现**：`SqliteDB`（开发）和 `PostgresDB`（生产），通过 `db_from_config()` 选择
- **表结构**：users / sessions / drafts / skeletons / inspirations
- **关键操作**：
  - `create_session(user_id, source_title)` → 返回 session_id
  - `update_session_node(session_id, node)` → 标记节点完成
  - `save_draft(session_id, content[:500], verdict)` → 保存草稿
  - `get_probe_context(user_id)` → 加载探针上下文

---

## 技术架构

### 四层架构
┌─────────────────────┐ 
│ Frontend (SPA)      │ TypeScript + Vite + Chart.js
│ 7-node Workflow     │ WorkflowController 状态机 
└──────────┬──────────┘ 
           │ HTTP / SSE 
┌──────────▼──────────┐ 
│ AI Engine           │ Python FastAPI + Uvicorn 
│ (ai_engine/)        │ LLM Client + Prompt Registry
└──────────┬──────────┘ 
           │ Function Call
┌──────────▼──────────┐ 
│ Rule Engine         │ Python (rule-engine/) 
│ (rule-engine/)      │ Coolant + ThresholdTable 
└──────────┬──────────┘ 
           │ Batch Load 
┌──────────▼──────────┐
│ Guardian Service    │ Python (probe/) 
│ (probe/)            │ 5 Probes + ProbeContext 
└─────────────────────┘
### 技术栈

| 模块 | 语言/框架 | 版本 | 职责 |
|------|----------|------|------|
| **AI 引擎** | Python 3.12+ | FastAPI 0.110+, Uvicorn 0.27+ | 7 个 LLM 驱动的分析任务，无状态 |
| **规则引擎** | Python 3.12+ | Pydantic 2.0+ | 冷却计时、频次控制、三阶段状态机 |
| **前端** | TypeScript 5.9+ | Vite 8.0+, Jest 30.4+ | 7 节点工作流 SPA，状态机管理 |
| **发布模块** | Python 3.12+ | Playwright (可选) | 浏览器自动化发布到网文平台 |
| **数据库** | SQLite / PostgreSQL | - | 会话、草稿、用户状态持久化 |
| **LLM** | OpenAI SDK 1.0+ | DeepSeek / GPT-4 | 结构化输出（JSON Mode） |

### 设计决策

- **LLM 客户端使用深度模块模式**：一个 `llm.call(task_name, ctx) -> dict` 接口，内部封装 prompt 模板注册、重试/回退、结构化输出解析、token 跟踪
- **check_similarity 拆为 3 个子比较器**：骨架比较器（三元组 + Jaccard）、情绪比较器（序列 + DTW）、嵌入比较器（余弦相似度），由 `ValidationAggregator` 组合阈值判定
- **AI 引擎不输出冷却字段**：规则引擎独立管理冷却逻辑（ADR-0001）
- **Prompts 模板注册制**：每个任务一个 `@register_prompt` 装饰器函数，与 LLM 客户端解耦
- **WorkflowController 状态机模式**：UI 组件只读不写，7 节点状态集中管理
- **ProbeContext 批处理模式**：每轮探针周期批量加载数据，新增探针无需改数据库访问

---

## 文件分布
E:\AI小说 
├─E:\AI小说 
├── README.md # 项目总览文档（本文件）
├── PRD-deconstruct-studio-mvp.md # MVP 产品需求文档
├── Deconstruct Studio项目文档.md # 终极项目交付方案（v3.0 防弹版） 
├── 拆文工坊产品与架构设计方案.md # 完整产品与架构设计（含 7 节点详解）
├── CONTEXT-MAP.md # 领域上下文映射表
│ ├── ai_engine/ # 【核心】AI 引擎（FastAPI 服务）
│ ├── server.py # FastAPI 主服务（845 行）
│ ├── requirements.txt # Python 依赖（fastapi, uvicorn, openai, pydantic）
│ ├── start_server.bat # Windows 启动脚本（预设 DeepSeek API）
│ │ │ ├── core/ # 核心模块
│ │ ├── llm.py # LLM 客户端（OpenAI SDK 封装，JSON Mode，重试机制）
│ │ ├── db.py # 数据库抽象层（SQLite / PostgreSQL 双实现）
│ │ └── chunker.py # 分块处理器（TextChunker + ChapterAwareChunker + ResultMerger）
│ │ │ ├── models/ # 数据模型
│ │ └── schemas.py # Pydantic Schema（Stage, SimilarityInput, TaskRequest）
│ │ │ ├── tasks/ # 任务 Prompts
│ │ └── prompts.py # Prompt 模板注册（@register_prompt 装饰器，50.7KB）
│ │ │ ├── validation/ # 校验服务
│ │ ├── service.py # ValidationService 门面类
│ │ ├── aggregator.py # ValidationAggregator（三路比较器汇总）
│ │ └── comparators.py # 3 个比较器（SkeletonComparator, EmotionComparator, EmbeddingComparator）
│ │ │ ├── probe/ # 守护服务探针
│ │ ├── context.py # ProbeContextLoader + 5 个探针（RejectionLoop, InspirationPollution, SkeletonDiversity, Abuse, RateLimit）
│ │ └── init.py 
│ │ │ ├── testing/ # 测试工具
│ │ ├── browser_llm.py # 免费 AI 浏览器调用（DeepSeek / Kimi 等）
│ │ └── test_with_free_ai.py # 使用免费 AI 测试 
│ │ │ └── tests/ # 单元测试
│ ├── test_aggregator.py # 聚合器测试
│ ├── test_chunker.py # 分块器测试
│ ├── test_comparators.py # 比较器测试
│ ├── test_db.py # 数据库测试
│ ├── test_embedding.py # 嵌入测试
│ ├── test_probes.py # 探针测试 
│ ├── test_server.py # 服务端点测试
│ ├── test_skeleton.py # 骨架测试
│ └── test_skeleton_edge.py # 骨架边界测试
│ ├── frontend/ # 【核心】前端 SPA（TypeScript + Vite）
│ ├── package.json # Node 依赖（jest, ts-jest, vite, typescript）
│ ├── tsconfig.json # TypeScript 配置
│ ├── vite.config.ts # Vite 构建配置
│ ├── jest.config.ts # Jest 测试配置
│ ├── index.html # 入口 HTML
│ ├── publish.html # 发布页面（独立）
│ │ │ ├── src/ # 源代码 
│ │ ├── main.ts # 主入口（3.2KB） 
│ │ ├── api.ts # API 客户端（13.6KB，SSE 流式支持）
│ │ └── workflow/ # 工作流模块 
│ │ ├── controller.ts # WorkflowController 状态机
│ │ └── nodes/ # 7 个节点渲染器 
│ │ ├── node1_import.ts
│ │ ├── node2_deepread.ts
│ │ ├── node3_deconstruct.ts 
│ │ ├── node4_strip.ts
│ │ ├── node5_skeleton.ts
│ │ ├── node6_imitation.ts
│ │ └── node7_validation.ts
│ │ │ ├── dist/ # 构建产物（Vite 输出）
│ └── node_modules/ # Node 依赖
│ ├── publish/ # 【核心】发布模块
│ ├── README.md # 发布模块文档 
│ ├── init.py # 模块入口
│ ├── models.py # 数据模型（NovelInfo, Chapter, AuthorNote, PublishTask）
│ ├── cookie_manager.py # Cookie 加密存储（AES）
│ ├── browser.py # 浏览器驱动（Playwright / 模拟模式）
│ ├── server.py # API 接口（供 FastAPI 调用）
│ ├── scheduler.py # 发布任务队列与调度
│ │ │ ├── platforms/ # 平台适配器
│ │ ├── init.py # 基类（BasePlatform）
│ │ └── fanqie.py # 番茄小说适配器
│ │ │ └── tests/ # 单元测试（57 个全部通过）
│ ├── test_models.py 
│ ├── test_cookie_manager.py
│ ├── test_scheduler.py
│ └── test_browser.py
│ ├── rule-engine/ # 【核心】规则引擎
│ ├── coolant.py # 冷却计时器（Coolant 类，2.6KB）
│ └── tests/ # 单元测试
│ ├── test_coolant.py
│ └── ...
│ ├── docs/ # 文档 
│ ├── adr/ # Architecture Decision Records
│ │ ├── 0001-decouple-cooldown-from-ai-engine.md # ADR-0001：冷却逻辑解耦 
│ │ └── README.md
│ ├── agents/ # Agent 技能文档
│ │ ├── domain.md
│ │ ├── issue-tracker.md
│ │ └── triage-labels.md 
│ ├── schema.sql # 数据库 Schema
│ └── system-logic-flow.html # 系统全链路逻辑文档（574 行，交互式 HTML）
│ ├── contexts/拆文工坊/ # 领域上下文
│ └── CONTEXT.md # 拆文工坊领域上下文
│ ├── data/ # 运行时数据
│ ├── .cookies/ # 加密 Cookie 存储
│ │ ├── .cookie_key
│ │ └── fanqie_cookies.json.encrypted 
│ ├── fanqie_storage.json # 番茄小说存储
│ └── publish_queue.db # 发布任务队列（SQLite）
│ ├── backups/ # 备份目录
│ └── 20260601_034637/ # 自动备份快照
│ ├── .agents/skills/ # Qoder Agent Skills（40+ 个）
│ ├── caveman/SKILL.md # 极简通信模式
│ ├── design-an-interface/SKILL.md # 接口设计 
│ ├── diagnose/SKILL.md # 故障诊断
│ ├── tdd/SKILL.md # TDD 开发
│ ├── write-a-skill/SKILL.md # 编写 Skill
│ └── ... # 其他 Skills 
│ ├── .claude/ # Claude Code 配置 
│ └── launch.json 
│ ├── .github/workflows/ # GitHub Actions 
│ └── ci.yml # CI/CD 流水线
│ ├── .pytest_cache/ # pytest 缓存 
├── pycache/ # Python 字节码缓存
├── .gitignore # Git 忽略规则
├── skills-lock.json # Skills 锁定文件
├── ai_session.json # AI 会话状态
│ ├── auto_test.py # 自动化测试脚本
├── auto_test_cdp.py # CDP 协议测试 
├── auto_test_v2.py # 自动化测试 v2
├── auto_test_v3.py # 自动化测试 v3 
├── frontend_e2e_test.py # 前端 E2E 测试 
├── test_api_flow.py # API 流程测试
├── test_chapter_chunking.py # 章节分块测试
├── test_deconstruct_guiren.py # 《贵人》拆解测试
├── test_full_flow.py # 全流程测试
├── generate_test_report.py # 测试报告生成 
│ ├── chunk_strategy_comparison.json # 分块策略对比结果
├── chunk_test_10per.json # 10% 分块测试结果 
├── test_result_guiren.json # 《贵人》测试结果
├── test_report_final.html # 最终测试报告（HTML） 
├── test_report_guiren.txt # 《贵人》测试报告（文本）
│ ├── deconstruct_dev.db # 开发数据库（SQLite）
├── deconstruct_dev.db-shm # SQLite 共享内存 
├── deconstruct_dev.db-wal # SQLite WAL 日志
├── test_mvp.db # MVP 测试数据库
├── test_mvp2.db-shm # MVP2 数据库 SHM
├── test_mvp2.db-wal # MVP2 数据库 WAL
├── test_debug.db # 调试数据库
│ ├── deconstruct-studio-architecture-map.html # 架构地图（HTML）
└── old_index.html # 旧版首页（备份）─ README.md # 项目总览文档（本文件）
├── PRD-deconstruct-studio-mvp.md # MVP 产品需求文档
├── Deconstruct Studio项目文档.md # 终极项目交付方案（v3.0 防弹版）
├── 拆文工坊产品与架构设计方案.md # 完整产品与架构设计（含 7 节点详解） 
├── CONTEXT-MAP.md # 领域上下文映射表 
│ ├── ai_engine/ # 【核心】AI 引擎（FastAPI 服务）
│ ├── server.py # FastAPI 主服务（845 行）
│ ├── requirements.txt # Python 依赖（fastapi, uvicorn, openai, pydantic）
│ ├── start_server.bat # Windows 启动脚本（预设 DeepSeek API）
│ │ │ ├── core/ # 核心模块
│ │ ├── llm.py # LLM 客户端（OpenAI SDK 封装，JSON Mode，重试机制）
│ │ ├── db.py # 数据库抽象层（SQLite / PostgreSQL 双实现）
│ │ └── chunker.py # 分块处理器（TextChunker + ChapterAwareChunker + ResultMerger）
│ │ │ ├── models/ # 数据模型
│ │ └── schemas.py # Pydantic Schema（Stage, SimilarityInput, TaskRequest）
│ │ │ ├── tasks/ # 任务 Prompts
│ │ └── prompts.py # Prompt 模板注册（@register_prompt 装饰器，50.7KB） 
│ │ │ ├── validation/ # 校验服务
│ │ ├── service.py # ValidationService 门面类 
│ │ ├── aggregator.py # ValidationAggregator（三路比较器汇总） 
│ │ └── comparators.py # 3 个比较器（SkeletonComparator, EmotionComparator, EmbeddingComparator）
│ │ │ ├── probe/ # 守护服务探针 
│ │ ├── context.py # ProbeContextLoader + 5 个探针（RejectionLoop, InspirationPollution, SkeletonDiversity, Abuse, RateLimit）
│ │ └── init.py
│ │ │ ├── testing/ # 测试工具 
│ │ ├── browser_llm.py # 免费 AI 浏览器调用（DeepSeek / Kimi 等） 
│ │ └── test_with_free_ai.py # 使用免费 AI 测试
│ │ │ └── tests/ # 单元测试
│ ├── test_aggregator.py # 聚合器测试
│ ├── test_chunker.py # 分块器测试 
│ ├── test_comparators.py # 比较器测试
│ ├── test_db.py # 数据库测试
│ ├── test_embedding.py # 嵌入测试 
│ ├── test_probes.py # 探针测试
│ ├── test_server.py # 服务端点测试
│ ├── test_skeleton.py # 骨架测试
│ └── test_skeleton_edge.py # 骨架边界测试 
│ ├── frontend/ # 【核心】前端 SPA（TypeScript + Vite）
│ ├── package.json # Node 依赖（jest, ts-jest, vite, typescript）
│ ├── tsconfig.json # TypeScript 配置
│ ├── vite.config.ts # Vite 构建配置
│ ├── jest.config.ts # Jest 测试配置 
│ ├── index.html # 入口 HTML
│ ├── publish.html # 发布页面（独立）
│ │ │ ├── src/ # 源代码
│ │ ├── main.ts # 主入口（3.2KB）
│ │ ├── api.ts # API 客户端（13.6KB，SSE 流式支持）
│ │ └── workflow/ # 工作流模块 
│ │ ├── controller.ts # WorkflowController 状态机
│ │ └── nodes/ # 7 个节点渲染器
│ │ ├── node1_import.ts
│ │ ├── node2_deepread.ts 
│ │ ├── node3_deconstruct.ts 
│ │ ├── node4_strip.ts 
│ │ ├── node5_skeleton.ts 
│ │ ├── node6_imitation.ts 
│ │ └── node7_validation.ts 
│ │ │ ├── dist/ # 构建产物（Vite 输出） 
│ └── node_modules/ # Node 依赖 
│ ├── publish/ # 【核心】发布模块
│ ├── README.md # 发布模块文档
│ ├── init.py # 模块入口 
│ ├── models.py # 数据模型（NovelInfo, Chapter, AuthorNote, PublishTask）
│ ├── cookie_manager.py # Cookie 加密存储（AES）
│ ├── browser.py # 浏览器驱动（Playwright / 模拟模式）
│ ├── server.py # API 接口（供 FastAPI 调用）
│ ├── scheduler.py # 发布任务队列与调度
│ │ │ ├── platforms/ # 平台适配器
│ │ ├── init.py # 基类（BasePlatform） 
│ │ └── fanqie.py # 番茄小说适配器
│ │ │ └── tests/ # 单元测试（57 个全部通过）
│ ├── test_models.py 
│ ├── test_cookie_manager.py 
│ ├── test_scheduler.py
│ └── test_browser.py
│ ├── rule-engine/ # 【核心】规则引擎
│ ├── coolant.py # 冷却计时器（Coolant 类，2.6KB）
│ └── tests/ # 单元测试 
│ ├── test_coolant.py 
│ └── ...
│ ├── docs/ # 文档
│ ├── adr/ # Architecture Decision Records
│ │ ├── 0001-decouple-cooldown-from-ai-engine.md # ADR-0001：冷却逻辑解耦
│ │ └── README.md 
│ ├── agents/ # Agent 技能文档 
│ │ ├── domain.md 
│ │ ├── issue-tracker.md
│ │ └── triage-labels.md 
│ ├── schema.sql # 数据库 Schema
│ └── system-logic-flow.html # 系统全链路逻辑文档（574 行，交互式 HTML） 
│ ├── contexts/拆文工坊/ # 领域上下文
│ └── CONTEXT.md # 拆文工坊领域上下文
│ ├── data/ # 运行时数据
│ ├── .cookies/ # 加密 Cookie 存储
│ │ ├── .cookie_key 
│ │ └── fanqie_cookies.json.encrypted
│ ├── fanqie_storage.json # 番茄小说存储
│ └── publish_queue.db # 发布任务队列（SQLite）
│ ├── backups/ # 备份目录
│ └── 20260601_034637/ # 自动备份快照 
│ ├── .agents/skills/ # Qoder Agent Skills（40+ 个） 
│ ├── caveman/SKILL.md # 极简通信模式
│ ├── design-an-interface/SKILL.md # 接口设计 
│ ├── diagnose/SKILL.md # 故障诊断
│ ├── tdd/SKILL.md # TDD 开发
│ ├── write-a-skill/SKILL.md # 编写 Skill
│ └── ... # 其他 Skills
│ ├── .claude/ # Claude Code 配置
│ └── launch.json
│ ├── .github/workflows/ # GitHub Actions 
│ └── ci.yml # CI/CD 流水线 
│ ├── .pytest_cache/ # pytest 缓存 
├── pycache/ # Python 字节码缓存
├── .gitignore # Git 忽略规则 
├── skills-lock.json # Skills 锁定文件
├── ai_session.json # AI 会话状态
│ ├── auto_test.py # 自动化测试脚本 
├── auto_test_cdp.py # CDP 协议测试 
├── auto_test_v2.py # 自动化测试 v2 
├── auto_test_v3.py # 自动化测试 v3 
├── frontend_e2e_test.py # 前端 E2E 测试
├── test_api_flow.py # API 流程测试 
├── test_chapter_chunking.py # 章节分块测试 
├── test_deconstruct_guiren.py # 《贵人》拆解测试
├── test_full_flow.py # 全流程测试 
├── generate_test_report.py # 测试报告生成
│ ├── chunk_strategy_comparison.json # 分块策略对比结果 
├── chunk_test_10per.json # 10% 分块测试结果 
├── test_result_guiren.json # 《贵人》测试结果
├── test_report_final.html # 最终测试报告（HTML） 
├── test_report_guiren.txt # 《贵人》测试报告（文本）
│ ├── deconstruct_dev.db # 开发数据库（SQLite）
├── deconstruct_dev.db-shm # SQLite 共享内存 
├── deconstruct_dev.db-wal # SQLite WAL 日志 
├── test_mvp.db # MVP 测试数据库
├── test_mvp2.db-shm # MVP2 数据库 SHM 
├── test_mvp2.db-wal # MVP2 数据库 WAL 
├── test_debug.db # 调试数据库
│ ├── deconstruct-studio-architecture-map.html # 架构地图（HTML）
└── old_index.html # 旧版首页（备份）
### 核心模块说明

| 模块 | 路径 | 行数 | 职责 |
|------|------|------|------|
| **AI 引擎主服务** | `ai_engine/server.py` | 845 | FastAPI 路由、SSE 流式、Fallback 降级、归一化 |
| **Prompt 模板** | `ai_engine/tasks/prompts.py` | ~1500 | 7+ 个任务的 Prompt Builder（@register_prompt） |
| **分块处理器** | `ai_engine/core/chunker.py` | ~1800 | TextChunker + ChapterAwareChunker + ResultMerger |
| **LLM 客户端** | `ai_engine/core/llm.py` | ~200 | OpenAI SDK 封装、JSON Mode、重试机制 |
| **数据库层** | `ai_engine/core/db.py` | ~400 | SQLite / PostgreSQL 双实现 |
| **校验服务** | `ai_engine/validation/service.py` | ~150 | ValidationService 门面类 |
| **比较器** | `ai_engine/validation/comparators.py` | ~300 | 3 个比较器（骨架/情绪/嵌入） |
| **聚合器** | `ai_engine/validation/aggregator.py` | ~200 | ValidationAggregator（三路汇总 + 阈值判定） |
| **探针上下文** | `ai_engine/probe/context.py` | ~400 | ProbeContextLoader + 5 个探针 |
| **API 客户端** | `frontend/src/api.ts` | ~400 | HTTP / SSE 请求封装 |
| **工作流控制器** | `frontend/src/workflow/controller.ts` | ~300 | 7 节点状态机 |
| **发布调度器** | `publish/scheduler.py` | ~250 | 任务队列 + 定时发布 |
| **Cookie 管理器** | `publish/cookie_manager.py` | ~150 | AES 加密存储 |
| **冷却计时器** | `rule-engine/coolant.py` | ~80 | 冷却判定 + 频次控制 |

---

## 快速启动

### 前置要求

- **Python 3.12+**
- **Node.js 18+**（前端开发可选）
- **LLM API Key**（可选，无 Key 时使用 Fallback Mock 数据）

### 1. 安装依赖
AI 引擎依赖
cd ai_engine pip install -r requirements.txt
发布模块依赖（可选，需要浏览器自动化）
cd ../publish pip install playwright playwright install chromium
前端依赖（可选，仅开发时需要）
cd ../frontend npm install
### 2. 配置 LLM（可选）

编辑 `ai_engine/start_server.bat`：
set LLM_API_KEY=sk-your-api-key 
set LLM_BASE_URL=https://api.deepseek.com/v1 
set LLM_MODEL=deepseek-chat 
set LLM_JSON_MODE=1
或通过环境变量：
export LLM_API_KEY=sk-your-api-key 
export LLM_BASE_URL=https://api.openai.com/v1 
export LLM_MODEL=gpt-4
### 3. 启动服务

#### 方式 A：使用启动脚本（Windows）
cd ai_engine 
start_server.bat
#### 方式 B：直接运行
cd ai_engine 
python server.py
#### 方式 C：使用 Uvicorn
cd ai_engine 
uvicorn server:app --host 0.0.0.0 --port 8000 --reload
### 4. 访问应用

- **前端 SPA**：http://localhost:8000/app
- **API 文档**：http://localhost:8000/docs（Swagger UI）
- **健康检查**：http://localhost:8000/health

### 5. 前端开发（可选）
cd frontend 
npm run dev # 开发模式（热重载） 
npm run build # 构建生产版本 
npm test # 运行单元测试
---

## API 接口

### AI 引擎端点

| 端点 | 方法 | 用途 | 备注 |
|------|------|------|------|
| `/api/deep-read` | POST | 节点2：深度精读 | 同步调用，60s 超时 |
| `/api/deep-read/stream` | POST | 节点2：深度精读（SSE） | 流式进度，适合长文本 |
| `/api/deconstruct` | POST | 节点3：分层拆解 | 同步调用 |
| `/api/deconstruct/stream` | POST | 节点3：分层拆解（SSE） | 流式进度 |
| `/api/macro-analysis` | POST | v2.0：全书宏观骨架 | 9 大维度分析 |
| `/api/macro-analysis/stream` | POST | v2.0：宏观骨架（SSE） | 流式进度 |
| `/api/chapter-deconstruct` | POST | v2.0：逐章细节解析 | 7 大维度量化 |
| `/api/chapter-deconstruct/stream` | POST | v2.0：逐章解析（SSE） | 流式进度 |
| `/api/map-skeleton` | POST | 节点5：生成骨架 | 需传入三问答案 |
| `/api/strip-test` | POST | 节点4：脱衣测试 | 跨题材改写 |
| `/validate` | POST | 节点7：相似度校验 | 三路比较器 |
| `/session/start` | POST | 创建拆解会话 | 返回 session_id |
| `/session/{id}/node/{node}` | POST | 标记节点完成 | node: 1-7 |
| `/session/{id}` | GET | 获取会话详情 | 包含草稿历史 |
| `/probe/run` | POST | 运行守护探针 | 返回告警列表 |
| `/api/fetch-url` | POST | URL 文本抓取 | CORS 代理 |

### 发布模块端点

| 端点 | 方法 | 用途 |
|------|------|------|
| `/api/publish/task` | POST | 创建发布任务 |
| `/api/publish/task/{id}` | GET | 查询任务状态 |
| `/api/publish/batch` | POST | 批量发布 |
| `/api/publish/stats` | GET | 发布统计 |

### 请求示例

#### 深度精读（同步）
curl -X POST http://localhost:8000/api/deep-read 
-H "Content-Type: application/json" 
-d 
'{ "original_text": "这是一篇小说全文...", 
"stage": "novice",
"user_id": 1 
}'
#### 深度精读（SSE 流式）
javascript 
const eventSource = new EventSource('/api/deep-read/stream',
{ method: 'POST', 
headers: { 'Content-Type': 'application/json' },
body: JSON.stringify({ original_text: '...', stage: 'novice' }) 
});
eventSource.onmessage = (event) => { 
const data = JSON.parse(event.data); 
if (data.type === 'progress') { 
console.log(进度: ${data.chunk}/${data.total}); 
} else if (data.type === 'done') { 
console.log('完成:', data.data); 
eventSource.close(); 
}
};
#### 相似度校验
bash 
curl -X POST http://localhost:8000/validate 
-H "Content-Type: application/json" 
-d '{ "original_text": "原文...",
"imitation_text": "仿写稿...",
"user_answers": { 
"conflict_cause": "主角发现公司数据造假", 
"motivation": "赎罪",
"value_core": "真相与宽恕"
}, 
"stage": "growing", 
"previous_failures": 1, 
"allow_threshold_relaxation": false
}'
---

## 测试覆盖

### 单元测试


AI 引擎测试
cd ai_engine pytest tests/ -v
规则引擎测试
cd ../rule-engine pytest tests/ -v
发布模块测试（57 个全部通过）
cd ../publish pytest tests/ -v
### 测试文件清单

| 测试文件 | 覆盖模块 | 测试数量 |
|---------|---------|---------|
| `ai_engine/tests/test_chunker.py` | 分块器 | ~20 |
| `ai_engine/tests/test_comparators.py` | 3 个比较器 | ~15 |
| `ai_engine/tests/test_aggregator.py` | 聚合器 | ~10 |
| `ai_engine/tests/test_db.py` | 数据库 | ~12 |
| `ai_engine/tests/test_probes.py` | 5 个探针 | ~15 |
| `ai_engine/tests/test_server.py` | API 端点 | ~18 |
| `publish/tests/test_models.py` | 数据模型 | ~10 |
| `publish/tests/test_cookie_manager.py` | Cookie 管理 | ~8 |
| `publish/tests/test_scheduler.py` | 任务调度 | ~12 |
| `publish/tests/test_browser.py` | 浏览器驱动 | ~7 |
| `rule-engine/tests/test_coolant.py` | 冷却计时 | ~10 |

### E2E 测试


前端 E2E 测试
python frontend_e2e_test.py
全流程测试
python test_full_flow.py
API 流程测试
python test_api_flow.py
---

## 下一步优化方向

### 🎯 短期优化（1-2 周）

#### 1. 前端体验增强
- [ ] **Mermaid 流程图渲染**：集成 `mermaid.js`，将 `mermaid_code` 渲染为交互式流程图
- [ ] **情绪曲线交互**：点击曲线上的点跳转到原文对应位置
- [ ] **拖拽微调骨架**：节点5 允许用户拖拽调整流程图节点顺序
- [ ] **右键灵气检索**：节点6 编辑器中右键选中文字，检索个人灵气库
- [ ] **暗色模式**：支持亮/暗主题切换

#### 2. AI 引擎优化
- [ ] **Token 用量统计**：每次 LLM 调用记录 token 消耗，展示在响应中
- [ ] **Prompt 版本管理**：支持 prompt 模板的版本控制和 A/B 测试
- [ ] **缓存层**：对相同输入的 LLM 调用结果进行缓存（Redis / 内存）
- [ ] **错误日志增强**：记录 LLM 调用失败的详细上下文（prompt、response、error）

#### 3. 数据库优化
- [ ] **索引优化**：为 `sessions.user_id`、`drafts.session_id` 添加索引
- [ ] **分页查询**：`GET /session/{id}` 支持草稿分页（limit/offset）
- [ ] **数据导出**：实现 ZIP 打包导出功能（5 份标准文件）

### 🚀 中期优化（1-2 月）

#### 4. v2.0 两步拆解体系完善
- [ ] **macro_analysis 前端渲染**：实现 9 大维度的可视化展示
- [ ] **chapter_deconstruct 前端渲染**：实现 7 大维度的逐章表格
- [ ] **分卷成长阶段追踪**：展示主角在各卷的成长轨迹
- [ ] **拓扑聚类分析**：对公共骨架库进行聚类，识别常见叙事模式

#### 5. 发布模块扩展
- [ ] **多平台适配器**：起点、晋江、QQ 阅读平台适配器
- [ ] **软件发布**：集成作家助手 API（非网页发布）
- [ ] **多平台同步**：一次发布，同步到多个平台
- [ ] **发布日历**：可视化展示未来发布计划

#### 6. 守护服务增强
- [ ] **实时仪表盘**：Looker Studio 集成，展示 5 个探针的实时监控
- [ ] **自动修复**：部分探针触发后自动执行修复动作（如临时放宽阈值）
- [ ] **告警通知**：集成邮件/钉钉/企业微信告警
- [ ] **洗稿检测**：仿写稿与网络内容子串匹配 >70% 时自动驳回

#### 7. 离线模式
- [ ] **本地 LLM 集成**：Ollama 集成 `Llama 3 8B` 或 `Qwen-7B`
- [ ] **静态规则引擎**：本地模型失败 3 次后切换到关键词替换引擎
- [ ] **数字水印**：离线输出添加不可见水印，防止爬取
- [ ] **端到端加密**：云端同步时用户数据加密存储

### 💡 长期愿景（3-6 月）

#### 8. 社区功能
- [ ] **公共骨架库**：匿名贡献骨架，信誉分加权（PageRank 式）
- [ ] **创作者社区**：分享拆解心得、仿写作品、灵气笔记
- [ ] **专家评审**：内部签约作者或社区投票评分
- [ ] **协作拆解**：多人协作拆解同一篇文章，对比不同视角

#### 9. 商业化
- [ ] **免费版限制**：每月 3 次完整闭环，无限查看公共库
- [ ] **Pro 版（$9.9/月）**：无限拆解、高级诊断报告、团队协作
- [ ] **教育版**：学校/写作工坊批量折扣
- [ ] **AB 实验平台**：Firebase Remote Config 分流动态阈值组

#### 10. 桌面端（Electron）
- [ ] **Electron 打包**：Web 应用打包为桌面应用
- [ ] **本地优先存储**：IndexedDB 存储原始文章和仿写稿
- [ ] **离线可用**：无网络时仍可拆解（本地模型降级）
- [ ] **触控板反馈**：Apple 式触控板震动反馈

#### 11. 数据飞轮
- [ ] **灵感向量检索**：Milvus 集成，语义检索灵气库
- [ ] **个性化推荐**：基于用户历史拆解记录推荐相似文章
- [ ] **成长轨迹可视化**：展示用户从新手到成熟的成长曲线
- [ ] **创作中台**：统一库、多维度分析、双十一级别峰值保障

### 🔧 技术债务清理

- [ ] **代码注释规范化**：补充关键函数的 docstring
- [ ] **类型注解完善**：Python 函数添加 type hints
- [ ] **错误处理统一**：统一的异常处理和错误码规范
- [ ] **日志分级**：DEBUG/INFO/WARN/ERROR 分级日志
- [ ] **配置文件外置**：将硬编码的配置移到 `.env` 或 `config.yaml`
- [ ] **Docker 化**：编写 `Dockerfile` 和 `docker-compose.yml`
- [ ] **CI/CD 完善**：GitHub Actions 自动测试、构建、部署

---

## 相关文档

- **[PRD](./PRD-deconstruct-studio-mvp.md)** - MVP 产品需求文档
- **[项目交付方案](./Deconstruct\ Studio项目文档.md)** - v3.0 防弹版交付方案
- **[架构设计](./拆文工坊产品与架构设计方案.md)** - 完整产品与架构设计
- **[系统逻辑流程](./docs/system-logic-flow.html)** - 交互式 HTML 文档（574 行）
- **[ADR-0001](./docs/adr/0001-decouple-cooldown-from-ai-engine.md)** - 冷却逻辑解耦决策
- **[发布模块文档](./publish/README.md)** - 发布模块使用指南

---

## 许可证

本项目仅供学习和研究使用。

---

**最后更新**：2026-06-11  
**版本**：0.2.0  
**维护者**：Deconstruct Studio Team
