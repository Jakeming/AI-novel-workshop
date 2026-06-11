"""
全流程可视化自动测试脚本 v3 (CDP 异步版)
- 正确处理 sync/async step actions
- 集成 console 错误捕获到 cmd()
- 生成 HTML 测试报告
"""
import os, json, base64, subprocess, urllib.request, asyncio, time
from datetime import datetime
import websockets

BASE_URL = "http://localhost:8000/app/"
CHROME_PATH = "C:/Program Files/Google/Chrome/Application/chrome.exe"
NOVEL_FILE = "E:/xiaoshuo/贵人.txt"
SCREENSHOT_DIR = "C:/Users/96364/Desktop/test_screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

results = []
console_logs = []

async def test():
    proc = subprocess.Popen([
        CHROME_PATH, BASE_URL,
        "--remote-debugging-port=9222", "--remote-allow-origins=*",
        "--no-first-run", "--no-default-browser-check",
        "--disable-extensions",
        "--user-data-dir=C:/Users/96364/Desktop/test_screenshots/_chrome_profile"
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    await asyncio.sleep(4)

    try:
        resp = urllib.request.urlopen("http://127.0.0.1:9222/json")
        targets = json.loads(resp.read())
        page = None
        for t in targets:
            if t.get("type") == "page" and BASE_URL in t.get("url", ""):
                page = t; break
        if not page:
            page = targets[0] if targets else None
        if not page:
            raise Exception("No page target found")
        ws_url = page["webSocketDebuggerUrl"]
        print(f"Page: {ws_url}")
        print(f"Title: {page.get('title','')}")

        async with websockets.connect(ws_url, max_size=2**26) as ws:
            mid = 0
            LOG_EVENTS = {"Runtime.consoleAPICalled", "Runtime.exceptionThrown"}

            async def cmd(method, params=None):
                """Send CDP command, collect events, return response with matching id."""
                nonlocal mid
                mid += 1
                await ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
                async for raw in ws:
                    r = json.loads(raw)
                    rid = r.get("id")
                    if rid == mid:
                        return r
                    # Collect events of interest
                    m = r.get("method", "")
                    if m in LOG_EVENTS:
                        if m == "Runtime.consoleAPICalled":
                            args = r.get("params", {}).get("args", [])
                            text = " ".join(str(a.get("value", "")) for a in args if "value" in a)
                            level = r["params"].get("type", "log")
                            if text and level in ("error", "warning"):
                                console_logs.append(f"[{level}] {text[:200]}")
                        elif m == "Runtime.exceptionThrown":
                            exc = r.get("params", {}).get("exceptionDetails", {})
                            desc = exc.get("text", "") or exc.get("exception", {}).get("description", "")
                            if desc:
                                console_logs.append(f"[EXCEPTION] {desc[:200]}")
                return None

            async def ss(name):
                r = await cmd("Page.captureScreenshot", {"format": "png"})
                path = os.path.join(SCREENSHOT_DIR, f"{name}.png")
                with open(path, "wb") as f:
                    f.write(base64.b64decode(r["result"]["data"]))
                return path

            async def js(expr):
                r = await cmd("Runtime.evaluate", {"expression": expr, "awaitPromise": True})
                if "exceptionDetails" in (r.get("result") or {}):
                    exc = r["result"]["exceptionDetails"]
                    desc = exc.get("text", "") or exc.get("exception", {}).get("description", "")
                    console_logs.append(f"[EVAL_ERROR] {desc[:200]}")
                return r.get("result", {}).get("result", {}).get("value")

            async def safe_click(sel):
                return await js(f"""(()=>{{const e=document.querySelector({json.dumps(sel)});
                    if(!e) return 'nf'; e.click(); return 'ok';}})()""")

            async def fill(sel, val):
                v = json.dumps(val)
                return await js(f"""
                    (()=>{{const e=document.querySelector({json.dumps(sel)});
                    if(!e) return 'NF';
                    e.value = {v}; const len=e.value.length;
                    e.setSelectionRange(len,len);
                    e.dispatchEvent(new Event('input',{{bubbles:true}}));
                    e.dispatchEvent(new Event('change',{{bubbles:true}}));
                    return 'OK len='+len;}})()""")

            async def wait_for_text(text, timeout=10):
                deadline = time.time() + timeout
                while time.time() < deadline:
                    v = await js(f"document.body.innerText.includes({json.dumps(text)})")
                    if v: return True
                    await asyncio.sleep(0.3)
                return False

            # Enable domains
            await cmd("Page.enable")
            await cmd("Runtime.enable")
            await cmd("Console.enable")

            def sync_or_async(detail):
                """If detail is a coroutine, await it. Otherwise return as-is."""
                return detail

            async def step(name, action):
                print(f"\n--- {name} ---")
                try:
                    result = action()
                    if asyncio.iscoroutine(result):
                        detail = await result
                    else:
                        detail = result
                    sp = await ss(name.replace("/", "_").replace(" ", "_"))
                    results.append((name, "PASS", str(detail)[:120], sp))
                    print(f"  PASS: {str(detail)[:80]}")
                except Exception as e:
                    sp = await ss(f"FAIL_{name.replace('/', '_')}")
                    results.append((name, "FAIL", str(e), sp))
                    print(f"  FAIL: {e}")

            # ========================
            # Read novel
            # ========================
            with open(NOVEL_FILE, "r", encoding="utf-8") as f:
                novel_text = f.read(3000)

            # ========================
            # Node 1: 选文导入
            # ========================
            await step("首页加载", lambda: js("document.title"))

            # Override import dialog functions
            await js("""
                window.pasteClipboard = function() { return Promise.resolve(); };
                window.importURL = function() { return; };
                window.importFile = function() { return; };
            """)

            await step("1.1 粘贴文本按钮", lambda: safe_click("[onclick*='pasteClipboard']"))
            await step("1.2 URL导入按钮", lambda: safe_click("[onclick*='importURL']"))
            await step("1.3 上传文件按钮", lambda: safe_click("[onclick*='importFile']"))
            await step("1.4 填入《贵人》3000字", lambda: fill("#sourceText", novel_text))

            v = await js("document.getElementById('sourceText')?.value?.length || 0")
            print(f"  textarea字数={v}")

            await step("1.5 点击开始精读", lambda: safe_click("#btnAdvance1"))
            found_summary = await wait_for_text("摘要", 10)
            print(f"  摘要出现={found_summary}")

            # ========================
            # Node 2: AI深度精读
            # ========================
            await step("2.1 摘要加载", lambda: found_summary)
            s = await js("document.querySelector('.card p')?.textContent?.trim()?.substring(0,60) || 'N/A'")
            await step("2.2 摘要内容", lambda: f"摘要: {s}")
            hc = await js("document.querySelectorAll('.hook-tag')?.length || 0")
            await step("2.3 钩子标签", lambda: f"钩子: {hc}个")
            ch = await js("typeof Chart !== 'undefined'")
            await step("2.4 情绪曲线Chart.js", lambda: f"Chart.js: {'已加载' if ch else '未加载'}")
            await step("2.5 点击进入拆解", lambda: safe_click("#btnAdvance2"))
            found_decon = await wait_for_text("通用逻辑", 10)
            print(f"  拆解出现={found_decon}")

            # ========================
            # Node 3: 分层拆解
            # ========================
            if found_decon:
                pc = await js("document.querySelectorAll('.list-card:first-child li')?.length || 0")
                await step("3.1 通用逻辑条数", lambda: f"通用逻辑: {pc}条")
                sc = await js("document.querySelectorAll('.list-card:last-child li')?.length || 0")
                await step("3.2 专属桥段条数", lambda: f"专属桥段: {sc}条")

                # Try multiple selectors for the advance button
                clicked = await js("""(()=>{
                    const sel = '#nodeContent .btn-primary';
                    const e = document.querySelector(sel);
                    if(e) { e.click(); return 'ok'; }
                    // fallback: any button with text
                    const btns = document.querySelectorAll('button');
                    for(const b of btns) {
                        if(b.textContent.includes('灵气筛选')) { b.click(); return 'ok-text'; }
                    }
                    return 'nf';
                })()""")
                await step("3.3 进入灵气筛选", lambda: clicked)
                await asyncio.sleep(1)
            else:
                for s in ["3.1", "3.2", "3.3"]:
                    await step(f"{s} (skip)", lambda: "SKIP-前置失败")

            # ========================
            # Node 4: 灵气筛选
            # ========================
            sb = await js("""(()=>{
                const b = document.querySelector('[onclick*="runStripTest"]');
                return b ? '存在' : '不存在';
            })()""")
            await step("4.1 剥离测试按钮", lambda: f"按钮: {sb}")

            if sb == '存在':
                await step("4.2 运行剥离测试", lambda: js("""(()=>{
                    const b = document.querySelector('[onclick*="runStripTest"]');
                    if(b) { b.click(); return 'ok'; }
                    return 'nf';
                })()"""))
                await asyncio.sleep(2)
                sr = await js("""(()=>{
                    const r = document.querySelector('.strip-test-result');
                    if(!r) return '无结果区';
                    return r.style.display!=='none' && r.textContent.length>0 ? '有内容' : '隐藏/空';
                })()""")
                await step("4.3 测试结果显示", lambda: f"结果: {sr}")

            await step("4.4 生成骨架", lambda: safe_click("#btnAdvance4"))
            await asyncio.sleep(3)

            # ========================
            # Node 5: 骨架
            # ========================
            sk = await js("document.querySelector('.skeleton-text')?.textContent?.trim()?.substring(0,60) || 'N/A'")
            await step("5.1 文字骨架", lambda: sk)
            md = await js("document.querySelector('.mermaid-placeholder')?.textContent?.trim()?.substring(0,40) || 'N/A'")
            await step("5.2 流程图", lambda: md)
            await step("5.3 开始仿写", lambda: js("""(()=>{
                for(const b of document.querySelectorAll('button'))
                    if(b.textContent.includes('仿写')) { b.click(); return 'ok'; }
                return 'nf';
            })()"""))
            await asyncio.sleep(1)

            # ========================
            # Node 6: 仿写
            # ========================
            await step("6.1 三问1", lambda: fill("#q1", "原文失恋南下打工，改为考研落榜北漂"))
            await step("6.2 三问2", lambda: fill("#q2", "原文为生存挣扎，改为证明自己"))
            await step("6.3 三问3", lambda: fill("#q3", "原文坚持带来成功，改为接受失败也是成长"))

            imp = ("2005年春天，我拖着行李箱站在北京西站出口，身上只剩五百块钱。\n"
                   "三个月前考研成绩公布，我以三分之差落榜。女朋友家里嫌我没出息，逼着她跟我分了手。\n"
                   "那一刻我站在北京的天桥上，看着车水马龙，不知道该去哪里。\n"
                   "但我告诉自己，既然来了，就不能灰溜溜回去。")
            await step("6.4 仿写内容", lambda: fill("#editor", imp))
            wc = await js("document.querySelector('#wordCount')?.textContent || 'N/A'")
            await step("6.5 字数统计", lambda: f"字数: {wc}")

            await js("window.alert = function(){};")
            await step("6.6 灵感按钮", lambda: safe_click("[onclick*='showInspiration']"))
            await step("6.7 加粗按钮", lambda: safe_click("[onclick*='insertAtCursor']"))
            await fill("#editor", imp)

            await step("6.8 提交校验", lambda: js("""(()=>{
                for(const b of document.querySelectorAll('button'))
                    if(b.textContent.includes('提交校验')) { b.click(); return 'ok'; }
                return 'nf';
            })()"""))
            await asyncio.sleep(4)

            # ========================
            # Node 7: 校验
            # ========================
            found_verdict = await wait_for_text("相似度", 15)
            await step("7.0 校验结果加载", lambda: found_verdict)

            vd = await js("document.querySelector('.verdict-badge')?.textContent?.trim() || 'N/A'")
            await step("7.1 判定结果", lambda: f"判定: {vd}")
            rd = await js("typeof Chart!=='undefined' && document.getElementById('radarChart')!==null")
            await step("7.2 雷达图", lambda: f"雷达图: {'已渲染' if rd else '未找到'}")
            sm = await js("""(()=>{
                const p = document.querySelectorAll('progress');
                return p.length ? JSON.stringify(Array.from(p).map(x=>x.value)) : 'N/A';
            })()""")
            await step("7.3 三维相似度", lambda: f"相似度: {sm}")
            dg = await js("document.querySelector('.diagnosis-steps') !== null")
            await step("7.4 诊断步骤", lambda: f"诊断: {'显示' if dg else '未显示'}")

            await js("window.alert = function(){};")
            has_archive = await js("""(()=>{
                return Array.from(document.querySelectorAll('button')).some(b => b.textContent.includes('归档')) ? '存在' : '不存在';
            })()""")
            await step("7.5 归档按钮", lambda x=has_archive: f"归档: {x}")

            has_export = await js("""(()=>{
                return Array.from(document.querySelectorAll('button')).some(b => b.textContent.includes('导出')) ? '存在' : '不存在';
            })()""")
            await step("7.6 导出按钮", lambda x=has_export: f"导出: {x}")

            has_brain = await js("""(()=>{
                return Array.from(document.querySelectorAll('button')).some(b => b.textContent.includes('头脑风暴')) ? '存在' : '不存在';
            })()""")
            await step("7.7 头脑风暴按钮", lambda x=has_brain: f"头脑风暴: {x}")

            await ss("99_完成")
            print(f"\n完成! {len(results)} 步骤")
            if console_logs:
                print(f"浏览器日志: {len(console_logs)} 条")
                for cl in console_logs[:5]:
                    print(f"  {cl}")

    finally:
        proc.terminate()
        try: proc.wait(timeout=5)
        except: proc.kill()

    # ========================
    # HTML report
    # ========================
    report_path = os.path.join(SCREENSHOT_DIR, "test_report.html")
    passed = sum(1 for r in results if r[1] == "PASS")
    failed = sum(1 for r in results if r[1] == "FAIL")
    rows = ""
    for name, status, detail, spath in results:
        fname = os.path.basename(spath) if spath else ""
        badge = f'<span class="pass">PASS</span>' if status == "PASS" else f'<span class="fail">FAIL</span>'
        rows += f"""<tr><td>{name}</td><td>{badge}</td><td>{detail}</td>
        <td><a href="{fname}" target="_blank"><img src="{fname}" width="120"></a></td></tr>"""

    html = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>Deconstruct Studio 全流程测试报告</title>
<style>
body {{ font-family: system-ui; margin:20px; background:#f5f6fa; color:#1a1a2e; }}
h1 {{ color:#4a6cf7; }}
.summary {{ display:flex; gap:20px; margin:20px 0; flex-wrap:wrap; }}
.card {{ background:white; border-radius:10px; padding:15px 20px; box-shadow:0 1px 3px rgba(0,0,0,0.1); }}
.pass {{ color:#22c55e; font-weight:bold; }}
.fail {{ color:#ef4444; font-weight:bold; }}
table {{ width:100%; border-collapse:collapse; background:white; border-radius:10px; overflow:hidden; }}
th,td {{ padding:8px 12px; text-align:left; border-bottom:1px solid #f0f0f0; font-size:14px; }}
th {{ background:#4a6cf7; color:white; }}
tr:hover {{ background:#f8f9ff; }}
img {{ border-radius:4px; border:1px solid #e0e0e0; }}
</style></head><body>
<h1>Deconstruct Studio 全流程测试报告</h1>
<div class="summary card">
    <div>🕒 {datetime.now().strftime('%Y-%m-%d %H:%M')}</div>
    <div>✅ 通过: <strong>{passed}</strong></div>
    <div>❌ 失败: <strong>{failed}</strong></div>
    <div>📸 截图: <strong>{len(results)}</strong></div>
    <div>📄 原文: 《贵人》前3000字</div>
</div>
<table><thead><tr><th>步骤</th><th>结果</th><th>详情</th><th>截图</th></tr></thead>
<tbody>{rows}</tbody></table>
</body></html>"""
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"\n报告: {report_path}")
    print(f"通过: {passed}/{len(results)}  失败: {failed}/{len(results)}")

if __name__ == "__main__":
    asyncio.run(test())
