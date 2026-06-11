# 番茄作家后台页面结构分析报告

基于用户提供的 `https://fanqienovel.com/main/writer/` HTML 分析。

## 1. 登录状态检测

| 选择器 | 类型 | 说明 |
|--------|------|------|
| `.slogin-user-avatar` | CSS | 用户头像容器（登录后存在） |
| `.slogin-user-avatar__info__name` | CSS | 用户昵称文本 → "入波波" |
| `.slogin-user-avatar__info__avatar` | CSS | 用户头像 img |
| `.muye-header-user` | CSS | 头部用户区域 |
| `.muye-header-logo-content` | CSS | 头部"作家专区"文本 |

⚠️ 注意：页面使用 Arco Design 组件库，类名可能经过 hash。
实际运行时建议用 `text=作家专区` 或 `text=入波波` 作为辅助验证。

## 2. 页面导航

| 选择器/路径 | 说明 |
|---|---|
| `.muye-header-nav-item` | 顶部导航项："番茄小说网"/"作家课堂"/"作家福利"/"消息通知" |
| `.new-nav` | 左侧导航栏容器 |
| `.new-nav-item` | 左侧导航项 |
| `.new-nav-item_active` | 当前激活的导航项 |
| `.new-nav-item-content` | 导航项文本：工作台/作品管理/数据中心/收益分析/互动管理 |

## 3. 作品管理区

### 小说卡片
```
.home-book-item          → 每本小说的卡片
  .info-content-title    → 小说标题文本
  .info-content          → 小说信息区
  .right-btns            → 操作按钮区
```

### 关键操作链接
| 路径 | 说明 |
|---|---|
| `/main/writer/{novel_id}/publish/?enter_from=newchapter_0` | **创建章节页** |
| `/main/writer/chapter-manage/{novel_id}&{novel_name}?type=1` | **章节管理页** |
| `/main/writer/book-manage` | 作品管理列表 |

### 按钮文本
| 文本 | 说明 |
|---|---|
| `创建章节` | 主操作按钮（`.arco-btn-primary`） |
| `章节管理` | 次级按钮（`.arco-btn-secondary`） |
| `作品相关` | 下拉菜单按钮（`.button-list-more`） |
| `创建新书` | 创建新作品按钮（`.write-button`） |

## 4. URL 模式

```
作家后台首页:   https://fanqienovel.com/main/writer/
创建章节:      https://fanqienovel.com/main/writer/{novel_id}/publish/
章节管理:      https://fanqienovel.com/main/writer/chapter-manage/{novel_id}&{novel_name}?type=1
有话说管理:    https://fanqienovel.com/main/writer/message?tab=author_note
作品管理:      https://fanqienovel.com/main/writer/book-manage
作家课堂:      https://fanqienovel.com/main/writer/zone/tutorial
作家福利:      https://fanqienovel.com/welfare
帮助中心:      https://fanqienovel.com/writer/zone/help
```

## 5. 发布页面未知区域

⚠️ **需要你补充**：创建章节页 `/main/writer/{novel_id}/publish/` 的 HTML。

当前适配器中的选择器为**推测值**，需要实际页面验证：
- 章节标题输入框: `input[placeholder*="章节标题"]` 等
- 正文字输入框: `[class*="chapter-content"] textarea` 等
- 作者有话说输入框: `[class*="author-note"] textarea` 等
- 发布按钮: `text=发布` / `text=保存并发布` 等

## 6. Cookie 结构

```json
{"name": "ttwid", "value": "1|TR6wBH3Ynqw...|1770690643|c0f5e4c6..."}
{"name": "ttcid", "value": "94bf994e14434bc283ce522a6d81470527"}
{"name": "tt_scid", "value": "DnqTN6axV2p3ayZ5T5Y4zERmAYZV0N5d..."}
```

Cookie 域名: `.fanqienovel.com`
