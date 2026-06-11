# 发布模块——完整测试方案

## 1. 风险分析

| 风险领域 | 风险点 | 等级 | 缓解策略 |
|---------|--------|------|---------|
| **代码完整性** | Edit/Write 工具截断文件导致语法错误 | P0 | 每次修改后编译验证 + 文件完整性校验 |
| **导入依赖** | `cryptography`、`playwright` 等外部包缺失 | P0 | import 处包 try/except 降级 |
| **变量作用域** | 全局 `_cookie_mgr`、`_scheduler` 未初始化 | P1 | 所有 API 入口检查 None |
| **选择器匹配** | Playwright 页面 DOM 结构与预期不符 | P1 | 多重选择器降级 + 失败截图 |
| **异步执行** | asyncio 事件循环管理不当导致浏览器泄漏 | P1 | try/finally 确保 close |
| **文件持久化** | Cookie 加密/解密密钥不一致 | P1 | 验证密钥文件存在 + 解密回环测试 |
| **前端兼容** | AbortSignal.timeout 在旧浏览器不支持 | P2 | 添加 polyfill 或降级方案 |

## 2. 测试策略与分层（Google 测试金字塔）

```
         ⬆  E2E（Playwright 浏览器自动化） 1 条
        ⬆⬆  集成（API 全链路） 10 条
       ⬆⬆⬆  组件（Scheduler / CookieManager） 15 条
      ⬆⬆⬆⬆  单元（Model / 工具函数） 25 条
     ⬆⬆⬆⬆⬆  编译+导入验证（每次修改后） 5 条
```

### L0：编译与导入验证（每次改动后运行，<5秒）
确保所有 Python 文件语法正确、无缺失导入。

### L1：单元测试（每次改动后运行，<10秒）
- Models 数据模型序列化/反序列化
- CookieJar 过期检测逻辑
- PublishTask 状态机
- 浏览器 SimulatedBrowser 全流程
- 文件完整性校验（无 null bytes、无截断）

### L2：组件测试（每次 API 变更后运行，<30秒）
- CookieManager 加密存储/加载/删除
- PublishScheduler 任务 CRUD/持久化/取消

### L3：集成测试（发布前运行，<60秒）
- Server API 全端点（任务/Cookie/执行）
- FastAPI 路由注册
- 主服务集成（ai_engine/server.py 导入）

### L4：E2E 测试（本机 Playwright 环境）
- 真实浏览器操作验证（需人工配合截图）

---

## 3. 测试用例

### L0：编译验证（auto_test_build.py）

```python
TEST_CASES = [
    ("publish/__init__.py", "verify __version__"),
    ("publish/models.py", "verify dataclass schemas"),
    ("publish/cookie_manager.py", "verify cryptography import"),
    ("publish/browser.py", "verify PlaywrightDriver class"),
    ("publish/scheduler.py", "verify PublishScheduler class"),
    ("publish/server.py", "verify FastAPI router"),
    ("publish/platforms/fanqie.py", "verify FanqieAdapter class"),
    ("publish/tools/chapter_uploader.py", "verify ChapterParser class"),
]
```

### L1：单元测试（auto_test_unit.py）

| # | 测试名 | 验证点 |
|---|--------|--------|
| 1.1 | Platform 枚举 | 4个平台、display_name、publish_type |
| 1.2 | AuthorNote 序列化 | to_dict / from_dict 往返 |
| 1.3 | Chapter 构造 | title/content/volume_name 默认值 |
| 1.4 | CookieJar 过期 | 无过期/已过期/未过期 三种状态 |
| 1.5 | CookieJar 序列化 | to_dict → from_dict 数据一致 |
| 1.6 | PublishTask 状态 | 默认 PENDING，可重试逻辑 |
| 1.7 | PublishQueueStats | 统计 total/pending/success/failed |
| 1.8 | SimulatedBrowser | navigate/click/fill/wait 全流程 |
| 1.9 | 文件完整性 | 所有 publish/*.py 无 null bytes、非空 |

### L2：组件测试（auto_test_component.py）

| # | 测试名 | 验证点 |
|---|--------|--------|
| 2.1 | CookieManager 初始化 | 目录创建、密钥生成 |
| 2.2 | CookieManager 保存/加载 | 写入后能正确读出 |
| 2.3 | CookieManager 多平台 | FANQIE/QIDIAN 互不干扰 |
| 2.4 | CookieManager 加密 | 文件无明文 Cookie |
| 2.5 | CookieManager 删除/清空 | delete/clear_all 正确 |
| 2.6 | Scheduler 添加/查询 | add_task → get_task |
| 2.7 | Scheduler 取消 | cancel_task 改状态 |
| 2.8 | Scheduler 持久化 | SQLite 重启后可恢复 |
| 2.9 | Scheduler 批量 | add_batch 批量创建 |
| 2.10 | Scheduler 每日统计 | get_daily_count |
| 2.11 | Scheduler 清除 | clear_tasks 清理 |

### L3：集成测试（auto_test_integration.py）

| # | 测试名 | 验证点 |
|---|--------|--------|
| 3.1 | add_publish_task | 创建任务返回 task_id |
| 3.2 | get_task_status | 按 ID 查询任务 |
| 3.3 | cancel_task | 取消 pending 任务 |
| 3.4 | get_queue_stats | 队列统计 |
| 3.5 | list_tasks | 任务列表 |
| 3.6 | add_batch_tasks | 批量 API |
| 3.7 | save_cookies | 保存 Cookie |
| 3.8 | get_cookies | 查询 Cookie |
| 3.9 | check_cookie_valid | 有效性检测 |
| 3.10 | execute_publish_now | 直接执行（模拟模式） |
| 3.11 | FastAPI 路由注册 | publish_router.routes 非空 |

### L4：E2E 测试（需本机 Playwright + 人工配合）

| # | 测试名 | 步骤 |
|---|--------|------|
| 4.1 | Cookie 登录 | 导航到作家后台 → 设置 Cookie → 验证登录态 → 截图 |
| 4.2 | 创建章节页可达 | 导航到 publish/ 页面 → 截图 → 识别关键元素 |
| 4.3 | 发布流程演练 | 填写标题/正文 → 下一步 → 全面检测 → 弹窗确认 |
| 4.4 | 定时发布设置 | 弹窗中设置日期时间 → 切换 AI 选项 |
| 4.5 | 完整发布链路 | 上传 TXT → 解析 → 逐章执行 → 验证结果 |

---

## 4. 自动化脚本（已存在）

| 脚本 | 覆盖 | 运行方式 |
|------|------|---------|
| `publish/tests/test_models.py` | L1 模型 | `python -m pytest` |
| `publish/tests/test_cookie_manager.py` | L2 组件 | `python -m pytest` |
| `publish/tests/test_scheduler.py` | L2 组件 | `python -m pytest` |
| `publish/tests/test_browser.py` | L1 模拟浏览器 | `python -m pytest` |
| `publish/tests/fanqie_e2e_test.py` | L4 E2E | `python fanqie_e2e_test.py`（需 Playwright） |

---

## 5. 发布质量卡点

| 关卡 | 检查项 | 通过标准 |
|------|--------|---------|
| **Gate 0** | 编译检查 | 所有 .py 文件编译通过 |
| **Gate 1** | 单元测试 | 全部通过 |
| **Gate 2** | 组件测试 | 全部通过 |
| **Gate 3** | 集成测试 | 全部通过 |
| **Gate 4** | 文件完整性 | 无 null 字节、关键函数存在 |
| **Gate 5** | E2E 截图 | 截图显示正确页面状态 |

---

## 6. 一键测试脚本

每次修改后运行：
```bash
cd E:\AI小说
python publish/tests/run_all.py
```
