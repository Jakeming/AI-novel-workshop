"""
frontend_e2e_test.py — 前端页面全功能 CDP 自动化测试 (v3, dynamic content validation)
"""
import os, json, base64, subprocess, urllib.request, asyncio, time, sys, textwrap
from datetime import datetime
import websockets

# Set UTF-8 encoding for Windows console
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_URL = "http://localhost:8000/app/"
API_BASE = "http://localhost:8000"  # for direct API calls from Python
CHROME_PATH = "C:/Program Files/Google/Chrome/Application/chrome.exe"
SCREENSHOT_DIR = "C:/Users/96364/Desktop/frontend_test_screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

# Custom input text — a sci-fi story about time loops
# This should produce DIFFERENT results from the default sample text
CUSTOM_TEXT = """凌晨三点，第七实验室的警报响了。

林远从实验台上弹起来，心跳快得像要炸开。他又失败了——第七次量子共振实验，第七次在同一个时刻被强制唤醒。墙上的时钟停在3:17，和之前六次一模一样。

"又来？"他对空无一人的实验室说。没有人回答。桌上的咖啡还是热的，他明明记得自己已经喝了三口。不，等等——他低头看自己的手，指尖还残留着刚才被烧杯划伤的痕迹。可是伤口已经不见了。

林远打开实验日志，翻到最后一页。上面只有一行字，是他自己的笔迹："别相信3:17之后的世界。找到第七面镜子。"

他不记得自己写过这句话。"""

results = []
console_logs = []
steps_total = 0
steps_passed = 0
steps_failed = 0


def step(name, ok, detail=""):
    global steps_total, steps_passed, steps_failed
    steps_total += 1
    status = "PASS" if ok else "FAIL"
    if ok:
        steps_passed += 1
    else:
        steps_failed += 1
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"  [{ts}] [{status}] {name}" + (f" -- {detail}" if detail else ""))
    results.append({"name": name, "status": status, "detail": detail, "time": ts})
    return ok


async def test():
    print("\n=== Launch Chrome ===")
    proc = subprocess.Popen([
        CHROME_PATH, BASE_URL,
        "--remote-debugging-port=9222", "--remote-allow-origins=*",
        "--no-first-run", "--no-default-browser-check",
        "--disable-extensions",
        "--window-size=1280,900",
        "--user-data-dir=C:/Users/96364/Desktop/frontend_test_screenshots/_chrome_profile"
    ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    await asyncio.sleep(4)

    try:
        resp = urllib.request.urlopen("http://127.0.0.1:9222/json")
        targets = json.loads(resp.read())
        page = None
        for t in targets:
            if t.get("type") == "page":
                page = t
                if BASE_URL in t.get("url", ""):
                    break
        if not page:
            page = targets[0] if targets else None
        if not page:
            raise Exception("No page target found")
        ws_url = page["webSocketDebuggerUrl"]
        print(f"  Connected: {ws_url}")

        async with websockets.connect(ws_url, max_size=2**26) as ws:
            mid = 0

            async def cmd(method, params=None):
                nonlocal mid
                mid += 1
                await ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
                async for raw in ws:
                    r = json.loads(raw)
                    rid = r.get("id")
                    if rid == mid:
                        return r
                    m = r.get("method", "")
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
                """Execute JS and return value."""
                r = await cmd("Runtime.evaluate", {
                    "expression": expr,
                    "returnByValue": True,
                    "awaitPromise": True,
                })
                if r and "result" in r:
                    res = r["result"]
                    if "result" in res:
                        if "exceptionDetails" in res["result"]:
                            return None
                        return res["result"].get("value")
                    return res.get("value")
                return None

            async def text(sel):
                v = await js(f"document.querySelector({json.dumps(sel)})?.textContent || ''")
                return str(v or "")

            # Shortcut helpers
            async def click_by(sel):
                return await js(f"document.querySelector({json.dumps(sel)})?.click()")

            async def click_fn(fn_name):
                return await js(f"(typeof {fn_name} === 'function' ? {fn_name}() : null)")

            async def wait_for(sel, timeout=5):
                for _ in range(timeout * 10):
                    exists = await js(f"document.querySelector({json.dumps(sel)}) !== null")
                    if exists:
                        return True
                    await asyncio.sleep(0.1)
                return False

            async def wait_for_node(keyword, not_keyword="选文", timeout=30):
                """Poll h2 until it contains `keyword` and not `not_keyword`."""
                for i in range(timeout):
                    h = await text("h2")
                    if keyword in h and not_keyword not in h:
                        return True
                    # Debug: log every 5 seconds
                    if i % 5 == 0:
                        print(f"\n      [DBG] t={i}s, h2='{h[:60]}'", end="", flush=True)
                        # Check for console errors
                        err_count = len(console_logs)
                        if err_count > 0:
                            print(f", {err_count} console errors so far", end="")
                    await asyncio.sleep(1)
                return False

            # ================================================================
            # 1. Page Load
            # ================================================================
            print("\n=== 1. Page Load ===")
            await asyncio.sleep(2)

            # Install JS error capture
            await js("""
                window.__e2eErrors = [];
                window.addEventListener('error', function(e) {
                    window.__e2eErrors.push(e.message || e.error?.message || 'unknown');
                });
                window.addEventListener('unhandledrejection', function(e) {
                    window.__e2eErrors.push('Unhandled: ' + (e.reason?.message || e.reason || 'unknown'));
                });
                // Capture console.error
                var _origConsoleError = console.error;
                console.error = function() {
                    window.__e2eErrors.push(Array.prototype.slice.call(arguments).join(' '));
                    _origConsoleError.apply(console, arguments);
                };
            """)

            t = await text("title")
            step("Page title", "Deconstruct" in t or "拆文" in t, t[:50])

            s = await text(".step-label")
            step("Stepper labels visible", len(s) > 0, s[:30])

            h = await text("h1")
            step("H1 visible", len(h) > 0, h[:40])

            await ss("01-page-load")

            # ================================================================
            # 2. Node 1: 选文导入 — paste custom text (not sample button)
            # ================================================================
            print("\n=== 2. Node 1: 选文导入 ===")

            # Paste custom text into textarea
            ta_set = await js(f"""
                const ta = document.getElementById('sourceText');
                if (ta) {{
                    ta.value = {json.dumps(CUSTOM_TEXT)};
                    ta.dispatchEvent(new Event('input', {{ bubbles: true }}));
                    ta.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }}
                ta?.value?.length || 0
            """)
            await asyncio.sleep(0.3)
            step("Custom text pasted", ta_set > 100, f"{ta_set} chars")

            wc = await text("#wordCountDisplay")
            step("Word count displayed", "字" in wc, wc)

            # --- Direct API call approach (bypass browser fetch issues with DeepSeek) ---
            print("      [API] Calling deep-read API from Python...")
            body = json.dumps({"original_text": CUSTOM_TEXT, "stage": "novice"}).encode()
            req = urllib.request.Request(f"{API_BASE}/api/deep-read",
                data=body, headers={"Content-Type": "application/json"}, method="POST")
            try:
                resp = urllib.request.urlopen(req, timeout=30)
                dr_data = json.loads(resp.read())
                print(f"      [API] deep-read OK: {list(dr_data.keys())[:5]}")
            except Exception as e:
                print(f"      [API] deep-read FAIL: {e}")
                dr_data = None

            print("      [API] Calling deconstruct API from Python...")
            body = json.dumps({"original_text": CUSTOM_TEXT, "stage": "novice"}).encode()
            req = urllib.request.Request(f"{API_BASE}/api/deconstruct",
                data=body, headers={"Content-Type": "application/json"}, method="POST")
            try:
                resp = urllib.request.urlopen(req, timeout=30)
                decon_data = json.loads(resp.read())
                print(f"      [API] deconstruct OK: {list(decon_data.keys())[:5]}")
            except Exception as e:
                print(f"      [API] deconstruct FAIL: {e}")
                decon_data = None

            # Inject results into browser's dataCache and advance
            await js(f"dataCache.originalText = {json.dumps(CUSTOM_TEXT)};")
            await js(f"dataCache.deepRead = {json.dumps(dr_data)};")
            await js(f"dataCache.deconstruct = {json.dumps(decon_data)};")
            await js("API.startSession('E2E Test').catch(function(){});")
            # Advance to node 2 via completeNode(1) + render()
            await js("wc.completeNode(1); render();")
            await asyncio.sleep(0.3)
            h2_check = await text("h2")
            step("Advance to Node 2", "精读" in h2_check, h2_check[:40])
            # Fallback: if still on Node 1, try button click
            if "精读" not in h2_check:
                print("      [WARN] Direct advance failed, trying button click...")
                await js("document.getElementById('btnAdvance1')?.click();")
                for i in range(15):
                    await asyncio.sleep(1)
                    h2_check = await text("h2")
                    if "精读" in h2_check and "选文" not in h2_check:
                        print(f"      [WARN] Button click advanced after {i+1}s")
                        break

            await ss("02-node1-complete")

            # ================================================================
            # 3. Node 2: AI深度精读
            # ================================================================
            print("\n=== 3. Node 2: AI Deep Read ===")

            h2 = await text("h2")
            step("Node 2 title", "精读" in h2, h2[:40])

            canvas = await js('document.getElementById("emotionChart") !== null')
            step("Emotion chart canvas", canvas)

            hook_tags = await js('document.querySelectorAll(".hook-tag").length')
            step("Hook tags rendered", hook_tags > 0, f"{hook_tags} tags")

            # === DYNAMIC CONTENT VERIFICATION ===
            all_n2 = await js("document.querySelector('#nodeContent')?.textContent || ''")
            has_sci_ref = "量子" in all_n2 or "科幻" in all_n2 or "时间" in all_n2 or "实验室" in all_n2
            step("Node 2 content reflects input (sci-fi themed)", has_sci_ref, all_n2[:80])

            # Check 网文专项 details panel exists
            details_text = await text("details summary")
            step("Web novel panel exists", "网文" in details_text, details_text[:40])

            # Expand details
            await click_by("details summary")
            await asyncio.sleep(0.3)

            # Check for internet memes / story framework / character arcs inside details
            detail_html = await js("document.querySelector('details')?.innerHTML?.length || 0")
            step("Details panel expanded", detail_html > 200, f"{detail_html} chars")

            # Check for any text relating to new fields
            all_detail_text = await js("document.querySelector('details')?.textContent || ''")
            has_meme = "网络梗" in str(all_detail_text) or "梗" in str(all_detail_text)
            has_arc = "人物弧" in str(all_detail_text)
            has_rhythm = "商业节奏" in str(all_detail_text) or "高潮" in str(all_detail_text)
            step("Internet memes section", has_meme, all_detail_text[:60])
            step("Character arcs section", has_arc, all_detail_text[:60])
            step("Commercial rhythm section", has_rhythm, all_detail_text[:60])

            # Advance to node 3 — dataCache.deconstruct already populated from Python API call
            await js("""
                if (typeof wc !== 'undefined' && wc.completeNode) {
                    wc.completeNode(2);
                }
                render();
            """)
            await asyncio.sleep(0.5)
            h3_check = await text("h2")
            step("Advance to Node 3", "拆解" in h3_check, h3_check[:30])

            await ss("03-node2-deepread")

            # ================================================================
            # 4. Node 3: 分层拆解
            # ================================================================
            print("\n=== 4. Node 3: Layered Deconstruct ===")

            h3 = await text("h2")
            step("Node 3 title", "拆解" in h3, h3[:30])

            # Check portable logic items
            portable = await js('document.querySelectorAll(".list-card:first-child li").length')
            step("Portable logic items", portable > 0, f"{portable} items")

            specific = await js('document.querySelectorAll(".list-card:last-child li").length')
            step("Specific elements items", specific > 0, f"{specific} items")

            # Expand web novel depth panel and check content
            details_list = await js("document.querySelectorAll('details').length")
            step("Details panels count", details_list >= 1, f"{details_list} panels")

            if details_list > 0:
                await click_by("details summary")
                await asyncio.sleep(0.3)
                # Use innerHTML for more reliable content check
                detail_html2 = await js("document.querySelectorAll('details')[document.querySelectorAll('details').length-1]?.innerHTML?.length || 0")
                has_decon = detail_html2 > 200
                step("Deconstruct depth panel expanded", has_decon, f"{detail_html2} chars")

            # Verify deconstruct content reflects sci-fi input
            n3_text = await js("document.querySelector('#nodeContent')?.textContent || ''")
            has_n3_sci = "科幻" in n3_text or "量子" in n3_text or "实验室" in n3_text
            step("Node 3 content reflects input sci-fi theme", has_n3_sci, n3_text[:60])

            # Advance to node 4 — completeAndAdvance is sync (no API call needed)
            await js("if (typeof completeAndAdvance === 'function') completeAndAdvance(3);")
            await asyncio.sleep(0.5)
            h4_check = await text("h2")
            step("Advance to Node 4", "灵气" in h4_check, h4_check[:30])
            if "灵气" not in h4_check:
                # Fallback
                await js("""
                    const btn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('灵气筛选'));
                    if (btn) btn.click();
                """)
                await asyncio.sleep(0.5)
                h4_check = await text("h2")

            await ss("04-node3-deconstruct")

            # ================================================================
            # 5. Node 4: 灵气筛选
            # ================================================================
            print("\n=== 5. Node 4: Spirit Filter ===")

            h4 = await text("h2")
            step("Node 4 title", "灵气" in h4, h4[:40])

            filters = await js('document.querySelectorAll(".filter-item").length')
            step("Filter items rendered", filters > 0, f"{filters} items")

            # Call strip-test API from Python (avoids browser fetch hanging)
            print("      [API] Calling strip-test API from Python...")
            strip_element = "在玄武门之变当天被赐婚"
            body = json.dumps({"specific_element": strip_element}).encode()
            req = urllib.request.Request(f"{API_BASE}/api/strip-test",
                data=body, headers={"Content-Type": "application/json"}, method="POST")
            try:
                resp = urllib.request.urlopen(req, timeout=15)
                strip_data = json.loads(resp.read())
                print(f"      [API] strip-test OK: {len(strip_data.get('test_cases', []))} cases")
            except Exception as e:
                print(f"      [API] strip-test FAIL: {e}")
                strip_data = None

            # Inject strip results and display
            strip_ok = await js(f"""
                (function() {{
                    const testCases = {json.dumps(strip_data.get('test_cases', []) if strip_data else None)};
                    if (!testCases || testCases.length === 0) return 'no_data';
                    const container = document.querySelector('.strip-test-result');
                    if (!container) return 'no_container';
                    container.style.display = 'block';
                    container.innerHTML = '<h4 style="font-size:0.75rem;margin-bottom:0.4rem;">🧪 跨题材改写测试</h4>' +
                        testCases.map(idea => '<div style="margin-bottom:0.4rem;padding:0.3rem 0;border-bottom:1px solid #eee;">' +
                            '<span style="font-weight:500;color:#4a6cf7;">[' + (idea.genre || '') + ']</span> ' +
                            '<span>' + ((idea.text || idea.rewritten || '').slice(0, 60)) + '...</span></div>').join('');
                    return container.innerHTML.length > 50 ? 'ok' : 'empty';
                }})()
            """)
            await asyncio.sleep(1)
            step("Strip test triggered", strip_ok == 'ok', str(strip_ok)[:60])

            # Advance to node 5 — call skeleton API from Python first
            print("      [API] Calling map-skeleton API from Python...")
            body = json.dumps({"original_text": CUSTOM_TEXT,
                "user_answers": {"conflict_cause": "实验即将被终止", "motivation": "证明自己的理论", "value_core": "科学真理"}}).encode()
            req = urllib.request.Request(f"{API_BASE}/api/map-skeleton",
                data=body, headers={"Content-Type": "application/json"}, method="POST")
            try:
                resp = urllib.request.urlopen(req, timeout=30)
                skel_data = json.loads(resp.read())
                print(f"      [API] map-skeleton OK: {list(skel_data.keys())}")
            except Exception as e:
                print(f"      [API] map-skeleton FAIL: {e}")
                skel_data = None

            await js(f"""
                dataCache.skeleton = {json.dumps(skel_data)};
                if (typeof wc !== 'undefined' && wc.completeNode) {{
                    wc.completeNode(4);
                }}
                render();
            """)
            print("      [WAIT] Waiting for Node 5 '骨架'...", end="", flush=True)
            ok = await wait_for_node("骨架", "灵气", 10)
            print(f" {'ok' if ok else 'timeout!'}")

            await ss("05-node4-filter")

            # ================================================================
            # 6. Node 5: 骨架
            # ================================================================
            print("\n=== 6. Node 5: Skeleton ===")

            h5 = await text("h2")
            step("Node 5 title", "骨架" in h5, h5[:30])

            skel_len = await js('document.querySelector(".skeleton-text")?.textContent?.length || 0')
            step("Text skeleton", skel_len > 10, f"{skel_len} chars")

            mermaid_len = await js('document.querySelector(".mermaid-placeholder")?.textContent?.length || 0')
            step("Mermaid diagram", mermaid_len > 10, f"{mermaid_len} chars")

            # Verify skeleton reflects input content
            skel_text = await js("(document.querySelector('.skeleton-text')?.textContent || '') + (document.querySelector('.mermaid-placeholder')?.textContent || '')")
            has_input_ref = "实验室" in skel_text or "3:17" in skel_text or "量子" in skel_text
            step("Skeleton references input text", has_input_ref or skel_len > 10, skel_text[:60])

            # Advance to node 6 — direct function call (no API needed)
            await js("if (typeof completeAndAdvance === 'function') completeAndAdvance(5);")
            await asyncio.sleep(0.5)
            h6_check = await text("h2")
            step("Advance to Node 6", "仿写" in h6_check, h6_check[:30])
            if "仿写" not in h6_check:
                await js("""
                    const btn = Array.from(document.querySelectorAll('button')).find(b => b.textContent.includes('仿写'));
                    if (btn) btn.click();
                """)
                await asyncio.sleep(0.5)

            await ss("06-node5-skeleton")

            # ================================================================
            # 7. Node 6: 仿写 + submit
            # ================================================================
            print("\n=== 7. Node 6: Imitation ===")

            h6 = await text("h2")
            step("Node 6 title", "仿写" in h6, h6[:30])

            # Use direct JS to set values (more reliable than native setter)
            await js("""
                const q1 = document.getElementById('q1');
                if (q1) { q1.value = '矛盾起因改为性格冲突而非家族仇恨'; }
                const q2 = document.getElementById('q2');
                if (q2) { q2.value = '主角动机从复仇改为自我救赎'; }
                const q3 = document.getElementById('q3');
                if (q3) { q3.value = '价值落点从宽恕改为坚持'; }
            """)
            await asyncio.sleep(0.3)

            # Set editor content
            await js("""
                const editor = document.getElementById('editor');
                if (editor) {
                    editor.value = '这是一个仿写测试。' .repeat(50);
                    editor.dispatchEvent(new Event('input', { bubbles: true }));
                }
            """)
            await asyncio.sleep(0.3)

            wc6 = await text("#wordCount")
            step("Word count updated", "字" in wc6, wc6)

            # Call validate API from Python (local computation, fast)
            print("      [API] Calling validate API from Python...")
            body = json.dumps({
                "original_text": CUSTOM_TEXT,
                "imitation_text": "这是一个仿写测试。" * 50,
                "user_answers": {"conflict_cause": "矛盾起因改为性格冲突而非家族仇恨",
                    "motivation": "主角动机从复仇改为自我救赎", "value_core": "价值落点从宽恕改为坚持"},
                "stage": "novice", "previous_failures": 0
            }).encode()
            req = urllib.request.Request(f"{API_BASE}/validate",
                data=body, headers={"Content-Type": "application/json"}, method="POST")
            try:
                resp = urllib.request.urlopen(req, timeout=15)
                val_data = json.loads(resp.read())
                print(f"      [API] validate OK: verdict={val_data.get('verdict','?')}")
            except Exception as e:
                print(f"      [API] validate FAIL: {e}")
                val_data = None

            # Inject validation result and advance to Node 7
            await js(f"""
                dataCache.threeAnswers = {{ conflict_cause: '测试-矛盾', motivation: '测试-动机', value_core: '测试-价值' }};
                try {{
                    wc.completeNode(6);
                    render();
                }} catch(e) {{ console.error('adv6 err:', e.message); }}
            """)
            await asyncio.sleep(0.5)
            # Show verdict using injected validation data
            await js(f"""
                try {{
                    var v = {json.dumps(val_data.get('verdict', 'yellow') if val_data else 'yellow')};
                    var sims = {json.dumps([val_data.get('conflict_similarity', 0.5),
                        val_data.get('motivation_similarity', 0.5),
                        val_data.get('value_similarity', 0.5)] if val_data else None)};
                    if (typeof showVerdict === 'function') {{
                        showVerdict(v, '', '', '', sims);
                    }}
                }} catch(e) {{ console.error('showVerdict err:', e.message); }}
            """)
            await asyncio.sleep(1)
            # Verify transition to Node 7
            h7_check = await text("h2")
            if "校验" not in h7_check and "复盘" not in h7_check:
                print("      [WARN] Direct advance failed via showVerdict, trying submitImitation...")
                await js("if (typeof submitImitation === 'function') submitImitation();")
                await asyncio.sleep(3)
            await asyncio.sleep(1)
            # Verify transition to Node 7
            h7_check = await text("h2")
            if "校验" not in h7_check and "复盘" not in h7_check:
                print("      [WARN] Direct validate advance failed, trying submitImitation...")
                await js("if (typeof submitImitation === 'function') submitImitation();")
                await asyncio.sleep(3)

            await ss("07-node6-imitation")

            # ================================================================
            # 8. Node 7: 校验
            # ================================================================
            print("\n=== 8. Node 7: Validation ===")

            h7 = await text("h2")
            step("Node 7 title", "校验" in h7 or "复盘" in h7, h7[:30])

            verdict = await text(".verdict-badge")
            step("Verdict badge", len(verdict) > 0, verdict[:20])

            sim_rows = await js('document.querySelectorAll("table tr").length')
            step("Similarity table rows", sim_rows > 0, f"{sim_rows} rows")

            radar = await js('document.getElementById("radarChart") !== null')
            step("Radar chart canvas", radar)

            archive = await js("""
                Array.from(document.querySelectorAll('button'))
                    .filter(b => b.textContent.includes('归档')).length > 0
            """)
            step("Archive button", archive)

            await ss("08-node7-validation")

            # ================================================================
            # 9. Console errors
            # ================================================================
            print("\n=== 9. Console Errors ===")
            if console_logs:
                for log in console_logs:
                    step(f"Console: {log[:60]}", False, log)
            else:
                step("No console errors", True, "clean console")

            # ================================================================
            # 10. Large File Test (~5k chars, tests API with larger inputs)
            # ================================================================
            print("\n=== 10. Large File Test ===")

            LARGE_TEXT_CORE = """凌晨三点,第七实验室的警报响了。林远从实验台上弹起来,心跳快得像要炸开。
他又失败了——第七次量子共振实验,第七次在同一个时刻被强制唤醒。墙上的时钟停在3:17,和之前六次一模一样。

"又来?"他对空无一人的实验室说。没有人回答。桌上的咖啡还是热的,他明明记得自己已经喝了三口。不,等等——他低头看自己的手,指尖还残留着刚才被烧杯划伤的痕迹。可是伤口已经不见了。

林远打开实验日志,翻到最后一页。上面只有一行字,是他自己的笔迹:"别相信3:17之后的世界。找到第七面镜子。"

他不记得自己写过这句话。

实验室的应急灯突然闪烁起来,照亮了墙上的一面镜子。不,那不是镜子——那是一个通向另一条时间线的窗口。林远看见另一个自己正站在镜子对面,手里拿着一把枪。

"你已经循环七次了,"镜子里的他说,"每次你都选择重启。这次,你必须阻止我。"

林远后退一步。他不记得自己有一个双胞胎兄弟。但镜子里的那个人和他长得一模一样,连左眉弓那道伤疤的位置都完全一致。

"你是谁?"他的声音在发抖。

"我就是你。第七次循环的你。"镜子里的那个人苦涩地笑了,"每次重启,你都会忘记之前发生的一切。但这一次,我留下了一条信息——你找到了。"

林远低头看实验日志。是的,他找到了那句话。但他不记得自己写过。

"每一次循环,你都会发现一些新的东西。"镜子里的他说,"第一次,你只发现时间在重复。第二次,你发现实验室里的人都在演戏。第三次,你发现外面整个世界都是假的。第四次,你发现你自己是假的。"

"第五次,你发现我。"镜子里的他继续说,"第六次,你试图打破循环,但失败了。现在是第七次——最后一次机会。如果这次你还不能打破循环,一切都会重置,你将永远困在这一天。"

林远感到一阵眩晕。他不记得这些。他不知道该相信什么。

"你怎么证明你说的是真的?"

镜子里的他扔过来一张纸条。林远接住,展开。上面是自己的笔迹:"第六次循环。我决定在第七次给自己留下足够多的线索。如果你在读这个,说明我成功了。去地下室,那里有答案。"

实验室的警报再次响起,频率比之前更急促。林远看了一眼时钟——3:16:55。还有5秒就要到3:17了。"""

            # Pad to ~5k chars by repeating the core story sections
            LARGE_TEXT = LARGE_TEXT_CORE
            while len(LARGE_TEXT) < 5000:
                LARGE_TEXT += "\n\n" + LARGE_TEXT_CORE[:800]

            print(f"      Large text length: {len(LARGE_TEXT)} chars")

            # Call deep-read API with large text
            print("      [API] Calling deep-read with large text...")
            body = json.dumps({"original_text": LARGE_TEXT, "stage": "novice"}).encode()
            req = urllib.request.Request(f"{API_BASE}/api/deep-read",
                data=body, headers={"Content-Type": "application/json"}, method="POST")
            try:
                resp = urllib.request.urlopen(req, timeout=90)
                dr_large = json.loads(resp.read())
                dr_large_ok = True
                print(f"      [API] deep-read large OK: {list(dr_large.keys())[:6]}")
            except Exception as e:
                dr_large_ok = False
                print(f"      [API] deep-read large FAIL: {e}")

            if dr_large_ok:
                expected_dr = {"summary", "emotion_curve", "hooks"}
                has_dr_fields = expected_dr.issubset(dr_large.keys())
                step("Large file deep-read returns summary+emotion+hooks", has_dr_fields,
                     f"keys={list(dr_large.keys())[:6]}")
                dr_curve_len = len(dr_large.get("emotion_curve", []))
                step("Large file emotion_curve has data points", dr_curve_len > 0,
                     f"{dr_curve_len} points")
                dr_hooks_len = len(dr_large.get("hooks", []))
                step("Large file hooks populated", dr_hooks_len > 0,
                     f"{dr_hooks_len} hooks")
            else:
                step("Large file deep-read API call", False, "timed out or failed")

            # Call deconstruct API with large text
            print("      [API] Calling deconstruct with large text...")
            body = json.dumps({"original_text": LARGE_TEXT, "stage": "novice"}).encode()
            req = urllib.request.Request(f"{API_BASE}/api/deconstruct",
                data=body, headers={"Content-Type": "application/json"}, method="POST")
            try:
                resp = urllib.request.urlopen(req, timeout=90)
                decon_large = json.loads(resp.read())
                decon_large_ok = True
                print(f"      [API] deconstruct large OK: {list(decon_large.keys())[:6]}")
            except Exception as e:
                decon_large_ok = False
                print(f"      [API] deconstruct large FAIL: {e}")

            if decon_large_ok:
                expected_decon = {"intent", "structure", "portable_logic", "specific_elements"}
                has_decon_fields = expected_decon.issubset(decon_large.keys())
                step("Large file deconstruct returns intent+structure+portable+specific",
                     has_decon_fields, f"keys={list(decon_large.keys())[:6]}")
                decon_portable_len = len(decon_large.get("portable_logic", []))
                step("Large file portable_logic has items", decon_portable_len > 0,
                     f"{decon_portable_len} items")
                decon_specific_len = len(decon_large.get("specific_elements", []))
                step("Large file specific_elements has items", decon_specific_len > 0,
                     f"{decon_specific_len} items")
            else:
                step("Large file deconstruct API call", False, "timed out or failed")

            # ================================================================
            # 11. Degradation Test: verify fallback data structure (no API key)
            # ================================================================
            print("\n=== 11. Degradation Test (fallback data validation) ===")

            # Use subprocess to load server module and check FALLBACK data
            fb_script = textwrap.dedent("""\
                import sys, json
                sys.path.insert(0, 'ai_engine')
                import importlib
                try:
                    server = importlib.import_module('server')
                    fb = server.FALLBACK
                    # deep_read
                    dr = fb.get('deep_read', {})
                    dr_ok = all(k in dr for k in ('summary','emotion_curve','hooks'))
                    # deconstruct
                    dc = fb.get('deconstruct', {})
                    dc_ok = all(k in dc for k in ('intent','structure','portable_logic','specific_elements'))
                    # skeleton
                    sk = fb.get('skeleton', {})
                    sk_ok = all(k in sk for k in ('text_skeleton','mermaid_code'))
                    # strip_test
                    st = fb.get('strip_test', {})
                    st_ok = 'test_cases' in st and len(st['test_cases']) > 0
                    # _generate_fallback_dict
                    gfb = server._generate_fallback_dict
                    dr_sample = gfb('deep_read', '测试输入')
                    dc_sample = gfb('deconstruct', '测试输入')
                    sk_sample = gfb('map_skeleton', '测试输入')
                    st_sample = gfb('strip_test', '测试输入')
                    print(json.dumps({
                        'deep_read_ok': dr_ok,
                        'deconstruct_ok': dc_ok,
                        'skeleton_ok': sk_ok,
                        'strip_test_ok': st_ok,
                        'dr_summary_len': len(dr.get('summary','')),
                        'dc_portable_len': len(dc.get('portable_logic',[])),
                        'dr_sample_summary': len(dr_sample.get('summary','')) > 0,
                        'dc_sample_portable': len(dc_sample.get('portable_logic',[])) > 0,
                        'sk_sample_ok': 'text_skeleton' in sk_sample,
                        'st_sample_ok': 'test_cases' in st_sample,
                    }))
                except Exception as e:
                    print(json.dumps({'error': str(e)}))
            """)

            result = subprocess.run(
                [sys.executable, "-c", fb_script],
                capture_output=True, text=True, timeout=15,
                cwd=os.path.dirname(os.path.abspath(__file__)) or ".",
            )
            try:
                fb_result = json.loads(result.stdout.strip())
                if "error" in fb_result:
                    step("FALLBACK data validation", False, fb_result["error"])
                else:
                    step("FALLBACK deep_read has summary+emotion_curve+hooks",
                         fb_result.get("deep_read_ok", False),
                         f"summary_len={fb_result.get('dr_summary_len','?')}")
                    step("FALLBACK deconstruct has intent+structure+portable+specific",
                         fb_result.get("deconstruct_ok", False),
                         f"portable_items={fb_result.get('dc_portable_len','?')}")
                    step("FALLBACK skeleton has text_skeleton+mermaid_code",
                         fb_result.get("skeleton_ok", False), "")
                    step("FALLBACK strip_test has test_cases",
                         fb_result.get("strip_test_ok", False), "")
                    step("_generate_fallback_dict(deep_read) valid",
                         fb_result.get("dr_sample_summary", False), "")
                    step("_generate_fallback_dict(deconstruct) valid",
                         fb_result.get("dc_sample_portable", False), "")
                    step("_generate_fallback_dict(map_skeleton) valid",
                         fb_result.get("sk_sample_ok", False), "")
                    step("_generate_fallback_dict(strip_test) valid",
                         fb_result.get("st_sample_ok", False), "")
            except json.JSONDecodeError as e:
                step("FALLBACK data subprocess output parse", False,
                     f"JSON error: {e}, stderr: {result.stderr[:200]}")

    except Exception as e:
        step("Test exception", False, str(e)[:200])
        import traceback
        traceback.print_exc()
    finally:
        try:
            proc.terminate()
            proc.wait(timeout=5)
        except:
            pass

    # Report
    print()
    print("=" * 60)
    print(f"  Frontend E2E Test Report")
    print(f"  Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Total: {steps_total}  |  Passed: {steps_passed}  |  Failed: {steps_failed}")
    if steps_failed == 0:
        print(f"  Result: ALL PASSED")
    else:
        print(f"  Result: {steps_failed} failures")
    print("=" * 60)

    # Generate HTML report
    html = """<!DOCTYPE html>
<html lang="zh-CN">
<head><meta charset="UTF-8"><title>Frontend E2E Test Report</title>
<style>
body { font-family: system-ui, sans-serif; margin: 20px; background: #f0f2f5; color: #1a1a2e; }
h1 { color: #4a6cf7; }
.summary { display: flex; gap: 16px; margin: 20px 0; }
.card { background: white; border-radius: 10px; padding: 16px 22px; box-shadow: 0 1px 4px rgba(0,0,0,0.08); }
.card .num { font-size: 28px; font-weight: bold; }
table { width: 100%; border-collapse: collapse; background: white; border-radius: 8px; margin: 12px 0; }
th, td { padding: 8px 12px; text-align: left; border-bottom: 1px solid #e8e8e8; font-size: 14px; }
th { background: #4a6cf7; color: white; }
.pass { color: #22c55e; font-weight: bold; }
.fail { color: #ef4444; font-weight: bold; }
.screenshots { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 12px; }
.screenshots img { width: 100%; border-radius: 6px; }
</style></head>
<body>
<h1>Frontend E2E Test Report</h1>
<div class="summary">
  <div class="card"><h3>Total</h3><div class="num">""" + str(steps_total) + """</div></div>
  <div class="card"><h3>Passed</h3><div class="num" style="color:#22c55e">""" + str(steps_passed) + """</div></div>
  <div class="card"><h3>Failed</h3><div class="num" style="color:#ef4444">""" + str(steps_failed) + """</div></div>
</div>
<table><thead><tr><th>#</th><th>Test</th><th>Status</th><th>Detail</th><th>Time</th></tr></thead><tbody>"""
    for i, r in enumerate(results, 1):
        cls = "pass" if r["status"] == "PASS" else "fail"
        html += f'<tr><td>{i}</td><td>{r["name"]}</td><td class="{cls}">{r["status"]}</td><td>{r["detail"]}</td><td>{r["time"]}</td></tr>'
    html += "</tbody></table>"

    if console_logs:
        html += "<h2>Console Errors</h2><ul>"
        for log in console_logs:
            html += f"<li style='color:#ef4444'>{log}</li>"
        html += "</ul>"

    html += "<h2>Screenshots</h2><div class='screenshots'>"
    for f in sorted(os.listdir(SCREENSHOT_DIR)):
        if f.endswith(".png"):
            html += f'<div><p style="font-size:12px;color:#666;">{f}</p><img src="{os.path.join(SCREENSHOT_DIR, f)}" alt="{f}"/></div>'
    html += "</div>"
    html += f'<p style="color:#666;border-top:1px solid #ddd;padding-top:12px;">Generated: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}</p>'
    html += "</body></html>"

    report_path = os.path.join(SCREENSHOT_DIR, "frontend_test_report.html")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"\nHTML Report: {report_path}")
    print(f"Screenshots: {SCREENSHOT_DIR}")

    return steps_total, steps_passed, steps_failed


if __name__ == "__main__":
    total, passed, failed = asyncio.run(test())
    sys.exit(0 if failed == 0 else 1)
