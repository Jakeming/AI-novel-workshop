"""
browser_llm.py — 浏览器自动化调用免费 AI 网站（测试用）。

原理：
  用 Playwright 打开免费 AI 网站（DeepSeek/Kimi/ChatGPT 等），
  自动填入 prompt，获取回复。不需要 API Key。

改进（v2）：
  - 不再依赖死 CSS 选择器，改用智能检测
  - 键盘操作（Ctrl+V 粘贴，Enter 提交）代替点击
  - 支持自动探测页面结构
  - --detect 模式可查看页面元素

用法：
  # 首次使用：检测页面元素（手动登录后运行）
  python browser_llm.py "你好" --site deepseek --detect

  # 正常使用
  python browser_llm.py "分析这段文本" --site deepseek

  # 查看支持的站点
  python browser_llm.py --list
"""
import sys, os, json, time, logging, re
from pathlib import Path

_log = logging.getLogger(__name__)

SITES = {
    "deepseek": {
        "url": "https://chat.deepseek.com/",
        "name": "DeepSeek",
    },
    "kimi": {
        "url": "https://kimi.moonshot.cn/",
        "name": "Kimi",
    },
    "doubao": {
        "url": "https://www.doubao.com/chat/",
        "name": "豆包",
    },
    "chatgpt": {
        "url": "https://chatgpt.com/",
        "name": "ChatGPT",
    },
}

# ===== 智能输入框检测 =====

def _detect_input(page) -> str | None:
    """Smart detection of text input element. Tries multiple strategies."""
    strategies = [
        # 1. Common textarea selectors
        "textarea",
        "textarea[placeholder*='输入']",
        "textarea[placeholder*='提问']",
        "textarea[placeholder*='消息']",
        "textarea[placeholder*='说点什么']",
        # 2. Div with contenteditable
        "div[contenteditable='true']",
        "div[contenteditable='']",
        # 3. Rich text editors
        "div.ProseMirror",
        "div[role='textbox']",
        # 4. Input fields
        "input[type='text']",
        # 5. Generic large input areas
        "[contenteditable]",
    ]
    for sel in strategies:
        try:
            el = page.query_selector(sel)
            if el:
                tag = el.evaluate("el => el.tagName + '.' + (el.className || '')")
                visible = el.is_visible()
                rect = el.bounding_box()
                if visible and rect and rect["width"] > 100:
                    _log.info("  检测到输入框: %s (tag: %s, 大小: %.0fx%.0f)", sel, tag, rect["width"], rect["height"])
                    return sel
        except Exception:
            continue
    return None

def _detect_submit(page) -> str | None:
    """Find submit button near the input area."""
    strategies = [
        "button[type='submit']",
        "button.send-btn",
        "button:has(svg)",
        "button:last-of-type",
        "div[role='button']",
        "button",
    ]
    for sel in strategies:
        try:
            els = page.query_selector_all(sel)
            for el in els:
                if el.is_visible():
                    text = el.inner_text().strip()
                    rect = el.bounding_box()
                    if rect and rect["width"] < 80 and rect["height"] < 80:
                        _log.info("  检测到提交按钮: %s (text: '%s', 大小: %.0fx%.0f)", sel, text[:20], rect["width"], rect["height"])
                        return sel
        except Exception:
            continue
    return None

def _detect_response_areas(page) -> list[str]:
    """Find areas that likely contain AI responses."""
    candidates = []
    patterns = [
        ".markdown-body", "div.markdown", "div.message:last-child",
        "div[class*='message']", "div[class*='answer']", "div[class*='response']",
        "div[class*='content']", "div[class*='result']",
    ]
    for sel in patterns:
        try:
            els = page.query_selector_all(sel)
            for el in els:
                text = el.inner_text().strip()
                if len(text) > 50:
                    candidates.append((sel, len(text)))
        except Exception:
            continue
    candidates.sort(key=lambda x: -x[1])
    return [c[0] for c in candidates[:3]]

def ask_free_ai(prompt: str, site: str = "deepseek", headless: bool = False,
                detect: bool = False) -> str:
    """
    通过浏览器自动化调用免费 AI 网站。

    参数:
        prompt: 发送给 AI 的提示词
        site: 目标网站 deepseek/kimi/doubao/chatgpt
        headless: 无头模式（默认 False，可以看到浏览器操作）
        detect: 检测模式，打印页面结构不发送

    返回:
        AI 回复文本
    """
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise RuntimeError("需要 Playwright:\n  pip install playwright\n  playwright install chromium")

    if site not in SITES:
        raise ValueError(f"不支持的站点: {site}，可选: {list(SITES.keys())}")

    cfg = SITES[site]
    _log.info("=" * 50)
    _log.info("打开 %s (%s)", cfg["name"], cfg["url"])
    _log.info("=" * 50)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = browser.new_context(
            viewport={"width": 1280, "height": 800},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/125.0.0.0 Safari/537.36"
            ),
            storage_state="ai_session.json" if os.path.exists("ai_session.json") else None,
        )
        page = context.new_page()

        try:
            # 导航
            page.goto(cfg["url"], timeout=45000, wait_until="domcontentloaded")
            time.sleep(3)  # 等 JS 加载

            # ===== 检测模式 =====
            if detect:
                _log.info("\n🔍 页面结构检测:")
                # 获取所有可见的 textarea
                for el in page.query_selector_all("textarea, [contenteditable], [role='textbox'], input[type='text']"):
                    try:
                        tag = el.evaluate("e => e.tagName + '.' + (e.className || '')")
                        rect = el.bounding_box()
                        visible = el.is_visible()
                        ph = el.get_attribute("placeholder") or ""
                        _log.info("  [输入] %s placeholder='%s' visible=%s size=%.0fx%.0f",
                                  tag, ph, visible, rect["width"] if rect else 0, rect["height"] if rect else 0)
                    except:
                        pass
                for el in page.query_selector_all("button, [role='button'], div[class*='send'], div[class*='submit']"):
                    try:
                        text = el.inner_text().strip()[:30]
                        rect = el.bounding_box()
                        if text:
                            _log.info("  [按钮] '%s' size=%.0fx%.0f", text, rect["width"] if rect else 0, rect["height"] if rect else 0)
                    except:
                        pass

                _log.info("\n⚠️  请在打开的浏览器中手动登录（如果尚未登录）")
                _log.info("   登录完成后按 Enter 继续...")
                input()
                _log.info("继续...")
                time.sleep(1)

            # ===== 检测输入框 =====
            _log.info("\n📝 检测输入框...")
            input_sel = _detect_input(page)

            if not input_sel:
                _log.warning("  未能自动检测输入框")

                # 最后手段：列出所有可交互元素
                _log.info("  尝试查找所有可输入元素...")
                for el in page.query_selector_all("*"):
                    try:
                        tag = el.evaluate("e => e.tagName")
                        if tag in ("TEXTAREA", "INPUT", "DIV"):
                            ce = el.get_attribute("contenteditable")
                            ro = el.get_attribute("role")
                            if ce or ro == "textbox" or tag == "TEXTAREA":
                                rect = el.bounding_box()
                                if rect and rect["width"] > 100:
                                    _log.info("    发现: <%s> contenteditable=%s role=%s", tag, ce, ro)
                    except:
                        pass
                raise RuntimeError("未找到输入框。请用 --detect 模式查看页面结构")

            _log.info("  找到输入框: %s", input_sel)

            # ===== 填入 prompt =====
            _log.info("✍️ 填入提示词 (%s 字符)...", len(prompt))
            page.click(input_sel)
            time.sleep(0.3)

            # 先清空
            page.keyboard.press("Control+a")
            time.sleep(0.1)
            page.keyboard.press("Delete")
            time.sleep(0.1)

            # 填入（分块粘贴避免丢失）
            chunk_size = 1000
            for i in range(0, len(prompt), chunk_size):
                chunk = prompt[i:i + chunk_size]
                page.keyboard.type(chunk, delay=5)
                time.sleep(0.05)

            time.sleep(0.5)

            # ===== 提交 =====
            _log.info("🚀 提交...")
            # 优先 Enter
            try:
                page.keyboard.press("Enter")
            except Exception:
                pass

            # 等待回复开始
            _log.info("⏳ 等待 AI 回复...")
            # ===== 获取回复 =====
            MAX_WAIT = 120
            STAGNATION_LIMIT = 15
            response_text = ""
            last_len = 0
            stagnant_seconds = 0

            for second in range(MAX_WAIT):
                time.sleep(1)

                # 检查是否还在生成
                # 方法1: 找"停止"按钮
                still_generating = False
                for stop_text in ["停止", "Stop", "停止生成", "■"]:
                    try:
                        btn = page.query_selector(f"button:has-text('{stop_text}')")
                        if btn and btn.is_visible():
                            still_generating = True
                            break
                    except:
                        pass

                # 方法2: 找 loading 指示器
                if not still_generating:
                    for spinner_sel in [".ds-loading", "svg.loading", "[class*=spinner]", "[class*=loading]"]:
                        try:
                            if page.query_selector(spinner_sel):
                                still_generating = True
                                break
                        except:
                            pass

                # 尝试获取最新回复 — 优先找聊天消息区
                new_text = ""
                # 方法A: 找所有可见的大段文本
                for chat_sel in [
                    "div[class*=message]:last-child",
                    "div[class*=chat] div[class*=content]",
                    "div[class*=answer]",
                    "div.markdown-body",
                    "div[class*=conversation]",
                ]:
                    try:
                        els = page.query_selector_all(chat_sel)
                        for el in els:
                            t = el.inner_text().strip()
                            if len(t) > len(new_text) and len(t) > 20:
                                new_text = t
                    except:
                        pass

                # 方法B: 获取所有可见文本的 body（排除输入框）
                if not new_text:
                    try:
                        body = page.inner_text("body")
                        input_el = page.query_selector(input_sel)
                        input_text = input_el.inner_text() if input_el else ""
                        body = body.replace(input_text, "").strip()
                        # 只取 prompt 之后的内容
                        markers = [prompt[:30], "你好", "你"]
                        for m in markers:
                            if m in body:
                                after = body.split(m, 1)[-1].strip()
                                if len(after) > len(new_text):
                                    new_text = after
                    except:
                        pass

                # 更新结果
                if len(new_text) > len(response_text):
                    response_text = new_text
                    stagnant_seconds = 0
                else:
                    stagnant_seconds += 1

                # 进度
                if second % 3 == 0:
                    status = "生成中..." if still_generating else "等待中..."
                    _log.info("  %ss %s (已获 %s 字符, 停滞 %ss)",
                              second, status, len(response_text), stagnant_seconds)

                # 退出条件：有内容且停滞超过阈值
                if len(response_text) > 30 and stagnant_seconds >= STAGNATION_LIMIT:
                    if not still_generating:
                        _log.info("  ✅ 回复稳定，提前结束")
                        break
                    elif stagnant_seconds > STAGNATION_LIMIT + 10:
                        _log.info("  ✅ 生成停滞超过 %ss，停止等待", STAGNATION_LIMIT + 10)
                        break

            if not response_text:
                # 最后尝试：直接复制页面全文
                try:
                    response_text = page.inner_text("body")
                except:
                    pass

            if not response_text:
                raise TimeoutError(f"在 {MAX_WAIT} 秒内未获取到 AI 回复")

            # 保存 session
            try:
                context.storage_state(path="ai_session.json")
            except:
                pass

            _log.info("📊 回复长度: %s 字符", len(response_text))
            return response_text

        finally:
            if not detect:
                _log.info("关闭浏览器...")
                browser.close()

def ask_free_ai_stream(prompt: str, site: str = "deepseek", on_chunk=None) -> str:
    """流式版本（兼容旧接口）"""
    result = ask_free_ai(prompt, site)
    if on_chunk:
        for line in result.split("\n"):
            on_chunk(line)
    return result

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    if "--list" in sys.argv:
        print("支持的站点:")
        for k, v in SITES.items():
            print(f"  {k:12s} → {v['url']}")
        sys.exit(0)

    if len(sys.argv) < 2:
        print("用法:")
        print("  python browser_llm.py <prompt> [--site deepseek|kimi|doubao|chatgpt] [--detect]")
        print("  python browser_llm.py --list")
        sys.exit(1)

    prompt = sys.argv[1]
    site = "deepseek"
    detect_mode = "--detect" in sys.argv

    if "--site" in sys.argv:
        idx = sys.argv.index("--site")
        if idx + 1 < len(sys.argv):
            site = sys.argv[idx + 1]

    if detect_mode:
        # 无头 + 检测：先打开让用户手动登录
        _log.info("🔍 检测模式 — 将打开浏览器窗口")
        _log.info("   请在浏览器中手动登录 %s", site)
        _log.info("   登录完成后该脚本会继续...")
        ask_free_ai(prompt, site, headless=False, detect=True)
    else:
        result = ask_free_ai(prompt, site, headless=False)
        print("\n" + "=" * 50)
        print("AI 回复:")
        print(result)
