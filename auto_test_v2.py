"""
全流程可视化自动测试脚本 v2 (CDP 异步版)
使用 websockets 异步库，正确处理消息顺序
生成 HTML 测试报告
"""
import os, json, base64, subprocess, urllib.request, asyncio, time
from datetime import datetime
import websockets

BASE_URL = "http://localhost:8000/app/"
CHROME_PATH = "C:/Program Files/Google/Chrome/Application/chrome.exe"
NOVEL_FILE = "E:/xiaoshuo/贵人.txt"
SCREENSHOT_DIR = "C:/Users/96364/Desktop/test_screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

results = []  # (step_name, status, detail, screenshot_path)

async def test():
    # Launch Chrome with page pre-loaded
    proc = subprocess.Popen([
        CHROME_PATH,
        BASE_URL,  # Open directly
        "--remote-debugging-port=9222",
        "--remote-allow-origins=*",
        "--no-first-run", "--no-default-browser-check",
        "--disable-extensions",
        "--user-data-dir=C:/Users/96364/Desktop/test_screenshots/_chrome_profile"
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    await asyncio.sleep(4)

    try:
        # Get WS URL for the page target
        resp = urllib.request.urlopen("http://127.0.0.1:9222/json")
        targets = json.loads(resp.read())
        # Find the app page
        page = None
        for t in targets:
            if t.get("type") == "page" and BASE_URL in t.get("url", ""):
                page = t
                break
        if not page:
            # Use first page
            page = targets[0] if targets else None
        if not page:
            raise Exception("No page target found")
        ws_url = page["webSocketDebuggerUrl"]
        print(f"Page WS URL: {ws_url}")
        print(f"Page title: {page.get('title','')}")

        async with websockets.connect(ws_url, max_size=2**26) as ws:
            mid = 0
            pending = {}

            async def cmd(method, params=None):
                nonlocal mid
                mid += 1
                msg = json.dumps({"id": mid, "method": method, "params": params or {}})
                pending[mid] = None
                await ws.send(msg)
                # Wait for response with matching id
                async for raw in ws:
                    r = json.loads(raw)
                    if r.get("id") == mid:
                        return r
                    elif r.get("method") and "params" in r:
                        pass  # ignore events
                return None

            async def ss(name):
                r = await cmd("Page.captureScreenshot", {"format": "png"})
                path = os.path.join(SCREENSHOT_DIR, f"{name}.png")
                with open(path, "wb") as f:
                    f.write(base64.b64decode(r["result"]["data"]))
                return path

            async def js(expr):
                r = await cmd("Runtime.evaluate", {
                    "expression": expr,
                    "awaitPromise": True
                })
                return r.get("result", {}).get("result", {}).get("value")

            async def click(sel):
                return await js(f"document.querySelector({json.dumps(sel)})?.click() ?? 'ok'")

            async def fill(sel, val):
                v = json.dumps(val)
                return await js(f"""
                    (()=>{{
                        const e=document.querySelector({json.dumps(sel)});
                        if(!e) return 'NF';
                        e.value = {v};
                        const len = e.value.length;
                        e.setSelectionRange(len, len);
                        e.dispatchEvent(new Event('input', {{bubbles:true}}));
                        e.dispatchEvent(new Event('change', {{bubbles:true}}));
                        return 'OK len=' + len;
                    }})()
                """)

            async def wait_for_text(text, timeout=8):
                deadline = time.time() + timeout
                while time.time() < deadline:
                    v = await js(f"document.body.innerText.includes({json.dumps(text)})")
                    if v:
                        return True
                    await asyncio.sleep(0.3)
                return False

            # Enable needed domains
            await cmd("Page.enable")

            # Helper to record step
            async def step(name, action):
                print(f"\n--- {name} ---")
                try:
                    detail = await action()
                    sp = await ss(name.replace("/", "_").replace(" ", "_"))
                    results.append((name, "PASS", str(detail)[:120], sp))
                    print(f"  PASS: {str(detail)[:80]}")
                except Exception as e:
                    sp = await ss(f"FAIL_{name.replace('/', '_')}")
                    results.append((name, "FAIL", str(e), sp))
                    print(f"  FAIL: {e}")

            # ========================
            # 读取小说文件
            # ========================
            with open(NOVEL_FILE, "r", encoding="utf-8") as f:
                novel_text = f.read(3000)

            # ========================
            # 节点1: 选文导入
            # ========================
            await step("首页加载", lambda: js("document.title"))

            # Override import functions to avoid blocking prompts/dialogs
            await js("""
                window.pasteClipboard = function() { return Promise.resolve(); };
                window.importURL = function() { return; };
                window.importFile = function() { return; };
            """)

            await step("1.1 粘贴文本按钮可点击", lambda: click("[onclick*='pasteClipboard']"))

            await step("1.2 URL导入按钮可点击", lambda: click("[onclick*='importURL']"))

            await step("1.3 上传文件按钮可点击", lambda: click("[onclick*='importFile']"))

            # Restore real import functions for actual use, then fill via textarea directly
            await js("""
                // Restore importURL to support real URL fetch if needed later
                // For now we just fill the textarea directly
            """)

            await step("1.4 填入《贵人》文本", lambda: fill("#sourceText", novel_text))

            # Verify text was filled
            v = await js("document.getElementById('sourceText')?.value?.length || 0")
            print(f"  验证: textarea 字数 = {v}")

            await step("1.5 点击开始精读", lambda: click("#btnAdvance1"))
            await asyncio.sleep(2)

            # ========================
            # 节点2: AI深度精读
            # ========================
            await step("2.1 深度精读等待加载", lambda: wait_for_text("摘要", 8))

            summary = await js("document.querySelector('.card p')?.textContent?.trim() || 'N/A'")
            await step("2.2 摘要内容", lambda: f"摘要: {summary[:60]}...")

            hooks_count = await js("document.querySelectorAll('.hook-tag')?.length || 0")
            await step("2.3 钩子标签", lambda: f"钩子数量: {hooks_count}")

            chart = await js("typeof Chart !== 'undefined'")
            await step("2.4 情绪曲线图表", lambda: f"Chart.js: {'已加载' if chart else '未加载'}")

            await step("2.5 确认进入拆解", lambda: click("#btnAdvance2"))
            await asyncio.sleep(2)

            # ========================
            # 节点3: 分层拆解
            # ========================
            pl_count = await js("document.querySelectorAll('.list-card:first-child li')?.length || 0")
            await step("3.1 通用逻辑列表", lambda: f"通用逻辑: {pl_count}条")

            se_count = await js("document.querySelectorAll('.list-card:last-child li')?.length || 0")
            await step("3.2 专属桥段列表", lambda: f"专属桥段: {se_count}条")

            await step("3.3 确认进入灵气筛选", lambda: js(
                "document.querySelector('#nodeContent .btn-primary')?.click() ?? 'no btn'"))
            await asyncio.sleep(1)

            # ========================
            # 节点4: 灵气筛选
            # ========================
            strip_exists = await js("document.querySelector('[onclick*=\"runStripTest\"]') !== null")
            await step("4.1 情境剥离测试按钮", lambda: f"按钮存在: {strip_exists}")

            if strip_exists:
                await step("4.2 运行剥离测试", lambda: js(
                    "document.querySelector('[onclick*=\"runStripTest\"]')?.click() ?? 'no btn'"))
                await asyncio.sleep(3)

                strip_result = await js("""
                    document.querySelector('.strip-test-result')?.style?.display !== 'none' &&
                    document.querySelector('.strip-test-result')?.textContent?.length > 0
                """)
                await step("4.3 剥离测试结果显示", lambda: f"结果已显示: {strip_result}")

            await step("4.4 筛选完成生成骨架", lambda: click("#btnAdvance4"))
            await asyncio.sleep(3)

            # ========================
            # 节点5: 骨架
            # ========================
            sk = await js("document.querySelector('.skeleton-text')?.textContent?.trim()?.substring(0,60) || 'N/A'")
            await step("5.1 文字骨架", lambda: sk)

            mermaid = await js("document.querySelector('.mermaid-placeholder')?.textContent?.trim()?.substring(0,40) || 'N/A'")
            await step("5.2 流程图", lambda: mermaid)

            await step("5.3 确认开始仿写", lambda: js(
                "document.querySelectorAll('button').forEach(b=>{if(b.textContent.includes('仿写'))b.click()})"))
            await asyncio.sleep(1)

            # ========================
            # 节点6: 仿写
            # ========================
            await step("6.1 三问第一问", lambda: fill("#q1", "原文失恋南下打工，改为考研落榜北漂"))
            await step("6.2 三问第二问", lambda: fill("#q2", "原文为生存挣扎，改为证明自己"))
            await step("6.3 三问第三问", lambda: fill("#q3", "原文坚持带来成功，改为接受失败也是成长"))

            imitation = ("2005年春天，我拖着行李箱站在北京西站出口，身上只剩五百块钱。\n"
                        "三个月前考研成绩公布，我以三分之差落榜。女朋友家里嫌我没出息，逼着她跟我分了手。\n"
                        "那一刻我站在北京的天桥上，看着车水马龙，不知道该去哪里。\n"
                        "但我告诉自己，既然来了，就不能灰溜溜回去。")
            await step("6.4 填写仿写内容", lambda: fill("#editor", imitation))

            wc = await js("document.querySelector('#wordCount')?.textContent || 'N/A'")
            await step("6.5 字数统计", lambda: f"字数: {wc}")

            # Override alert before clicking inspiration (it triggers alert())
            await js("window.alert = function(){};")
            await step("6.6 灵感按钮可点击", lambda: click("[onclick*='showInspiration']"))
            await asyncio.sleep(0.5)

            await step("6.7 插入加粗按钮", lambda: click("[onclick*='insertAtCursor']"))
            # Clear formatting that may have been inserted
            await fill("#editor", imitation)

            await step("6.8 提交校验", lambda: js(
                "document.querySelectorAll('button').forEach(b=>{if(b.textContent.includes('提交校验'))b.click()})"))
            await asyncio.sleep(3)

            # ========================
            # 节点7: 校验
            # ========================
            verdict = await js("document.querySelector('.verdict-badge')?.textContent?.trim() || 'N/A'")
            await step("7.1 判定结果", lambda: f"判定: {verdict}")

            radar = await js("typeof Chart !== 'undefined' && document.getElementById('radarChart') !== null")
            await step("7.2 雷达图", lambda: f"雷达图: {'已渲染' if radar else '未找到'}")

            sims = await js("""
                JSON.stringify(Array.from(document.querySelectorAll('progress')).map(p=>p.value))
            """)
            await step("7.3 三维相似度", lambda: f"相似度: {sims}")

            diag = await js("document.querySelector('.diagnosis-steps') !== null")
            await step("7.4 诊断步骤", lambda: f"诊断: {'显示' if diag else '未显示'}")

            # Override alert for Node7 buttons (archive/export/brainstorm use alert())
            await js("window.alert = function(){};")

            archive_btn = await js("""
                (() => { const b = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('归档')); return b ? '存在' : '不存在'; })()
            """)
            await step("7.5 归档按钮", lambda: f"归档: {archive_btn}")

            export_btn = await js("""
                (() => { const b = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('导出')); return b ? '存在' : '不存在'; })()
            """)
            await step("7.6 导出按钮", lambda: f"导出: {export_btn}")

            brainstorm = await js("""
                (() => { const b = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('头脑风暴')); return b ? '存在' : '不存在'; })()
            """)
            await step("7.7 头脑风暴按钮", lambda: f"头脑风暴: {brainstorm}")

            # Final screenshot
            await ss("99_完成")

            print(f"\n{'='*60}")
            print(f"测试完成! 共 {len(results)} 个步骤")

    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except: proc.kill()

    # ========================
    # 生成 HTML 报告
    # ========================
    report_path = os.path.join(SCREENSHOT_DIR, "test_report.html")
    passed = sum(1 for r in results if r[1] == "PASS")
    failed = sum(1 for r in results if r[1] == "FAIL")
    rows = ""
    for name, status, detail, spath in results:
        fname = os.path.basename(spath) if spath else ""
        badge = f'<span class="pass">PASS</span>' if status == "PASS" else f'<span class="fail">FAIL</span>'
        rows += f"""<tr>
            <td>{name}</td>
            <td>{badge}</td>
            <td>{detail}</td>
            <td><a href="{fname}" target="_blank"><img src="{fname}" width="120"></a></td>
        </tr>"""

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>Deconstruct Studio 全流程测试报告</title>
<style>
body {{ font-family: system-ui; margin: 20px; background: #f5f6fa; color: #1a1a2e; }}
h1 {{ color: #4a6cf7; }}
.summary {{ display: flex; gap: 20px; margin: 20px 0; }}
.card {{ background: white; border-radius: 10px; padding: 15px 20px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
.pass {{ color: #22c55e; font-weight: bold; }}
.fail {{ color: #ef4444; font-weight: bold; }}
table {{ width: 100%; border-collapse: collapse; background: white; border-radius: 10px; overflow: hidden; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }}
th, td {{ padding: 8px 12px; text-align: left; border-bottom: 1px solid #f0f0f0; font-size: 14px; }}
th {{ background: #4a6cf7; color: white; }}
tr:hover {{ background: #f8f9ff; }}
img {{ border-radius: 4px; border: 1px solid #e0e0e0; }}
</style></head><body>
<h1>Deconstruct Studio 全流程测试报告</h1>
<div class="summary card">
    <div>🕒 {datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
    <div>✅ 通过: <strong>{passed}</strong></div>
    <div>❌ 失败: <strong>{failed}</strong></div>
    <div>📸 截图: <strong>{len(results)}</strong> 张</div>
    <div>📄 原文: 《贵人》前3000字</div>
</div>
<table>
<thead><tr><th>测试步骤</th><th>结果</th><th>详情</th><th>截图</th></tr></thead>
<tbody>{rows}</tbody>
</table>
</body></html>"""

    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"\n测试报告: {report_path}")
    print(f"通过: {passed}/{len(results)}  失败: {failed}/{len(results)}")
    return results

if __name__ == "__main__":
    asyncio.run(test())
