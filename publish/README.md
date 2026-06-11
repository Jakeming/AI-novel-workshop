# 发布模块 (Publish Module)

## 概述

发布模块是 Deconstruct Studio 的创作流水线末端环节，负责将写好的小说章节自动发布到各大网文平台。

## V1 功能（当前）

- **网页发布**：支持番茄小说 (https://writer.zhangyue.com/)
- **Cookie 管理**：加密存储平台登录态，持久化免重复登录
- **批量发布**：一次添加多章，自动排队发布
- **定时发布**：指定时间自动发布章节
- **作者有话说**：在章节前后自动添加 PS / 作者说
- **任务队列持久化**：SQLite 存储任务状态，重启不丢失
- **57 个单元测试全部通过**

## V2 规划

- 软件发布：作家助手（起点 / QQ阅读 / 晋江）
- 多平台同步发布

## 模块结构

```
publish/
├── __init__.py              # 模块入口
├── models.py                # 数据模型
├── cookie_manager.py        # Cookie 加密存储
├── browser.py               # 浏览器驱动（Playwright / 模拟模式）
├── server.py                # API 接口（供 FastAPI 调用）
├── scheduler.py             # 发布任务队列与调度
├── platforms/
│   ├── __init__.py          # 平台适配器基类
│   └── fanqie.py            # 番茄小说适配器
└── tests/
    ├── test_models.py
    ├── test_cookie_manager.py
    ├── test_scheduler.py
    └── test_browser.py
```

## 使用方式

### 1. 安装依赖

```bash
# 浏览器自动化（可选，不安装则使用模拟模式测试）
pip install playwright
playwright install chromium
```

### 2. 集成到主服务

在 `server.py` 中添加：

```python
from publish.server import init_publish_module, start_scheduler

# 初始化（在应用启动时）
init_publish_module(data_dir="./data")

# 启动调度器
@app.on_event("startup")
async def startup():
    await start_scheduler()

@app.on_event("shutdown")
def shutdown():
    stop_scheduler()
```

### 3. 手动使用

```python
from publish.models import *
from publish.cookie_manager import CookieManager
from publish.scheduler import PublishScheduler

# Cookie 管理
mgr = CookieManager("./data")
mgr.save(Platform.FANQIE, cookies=[...], user_agent="...")
jar = mgr.load(Platform.FANQIE)

# 发布任务
scheduler = PublishScheduler("./data")
novel = NovelInfo(title="我的小说", platform=Platform.FANQIE)

# 单章发布
chapter = Chapter(
    title="第一章 穿越",
    content="正文内容...",
    author_note=AuthorNote(
        before_content="PS: 求推荐票！",
        after_content="感谢阅读，下章更精彩！",
    ),
)
task = scheduler.add_task(novel, chapter)

# 批量发布（每 30 分钟发一章）
chapters = [Chapter(title=f"第{i}章", content=f"...") for i in range(1, 11)]
tasks = scheduler.add_batch(novel, chapters, interval_minutes=30)

# 定时发布
from datetime import datetime, timedelta
task = scheduler.add_task(novel, chapter, scheduled_at=datetime.now() + timedelta(hours=2))
```

### 4. 番茄小说发布流程

1. **获取 Cookie**：登录 https://writer.zhangyue.com/，通过浏览器开发者工具复制 Cookie
2. **保存 Cookie**：`mgr.save(Platform.FANQIE, cookies)`
3. **创建任务**：`scheduler.add_task(novel, chapter)`
4. **启动调度器**：`await scheduler.start()`
5. **查看状态**：`scheduler.get_task(task_id)` 或 `scheduler.get_stats()`

> **注意**：番茄适配器中的 DOM 选择器（如按钮类名、输入框选择器）需要根据实际页面结构调整。建议先在浏览器中检查实际元素，然后更新 `fanqie.py` 中的选择器。

## 番茄适配器配置

`publish/platforms/fanqie.py` 中的选择器需要你根据番茄作家后台的实际 DOM 进行调整：

- 登录检测元素：`.user-info`, `.user-avatar` 等
- 章节标题输入框：`input[placeholder*="章节"]`
- 正文字输入框：`textarea`, `[contenteditable="true"]`
- 发布按钮：`text=发布`, `text=保存并发布` 等

如果你能提供番茄作家后台的页面结构截图或 HTML，我可以帮你精确配置这些选择器。
