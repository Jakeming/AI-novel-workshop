# AI Engine — 测试工具集

## 文件说明

| 文件 | 用途 |
|------|------|
| `browser_llm.py` | 浏览器自动化调用免费 AI 网站替代付费 API |
| `run_tests.sh` | 批量测试脚本 |

## 免费 AI 测试

无需 OpenAI API Key，通过浏览器自动化操作免费 AI 网站。

### 安装

```bash
# 1. 安装 Playwright
pip install playwright
playwright install chromium

# 2. 首次使用：手动登录 AI 网站
python -c "from browser_llm import ask_free_ai; print(ask_free_ai('你好', headless=False))"
# 会打开浏览器窗口，手动登录后 session 自动保存

# 3. 后续使用（无头模式）
python browser_llm.py "分析这段文本的情绪曲线" --site kimi
```

### 支持的免费站点

| 站点 | 特点 | 建议用途 |
|------|------|---------|
| **Kimi (kimi.moonshot.cn)** | 速度快，支持长文本 | 默认，推荐 |
| **DeepSeek (chat.deepseek.com)** | 免费额度大 | 备选 |
| **Claude.ai** | 中文理解好 | 需手动登录 |

### 环境变量

```
FREE_AI_SITE=kimi        # 默认站点
```

## 批量测试

```bash
# 安装依赖后运行全部测试
python -m unittest discover -p "test_*.py" -v
```
