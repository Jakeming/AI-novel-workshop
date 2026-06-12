"""
全流程可视化自动测试脚本 (CDP 同步版)
通过 Chrome DevTools Protocol 直接控制浏览器，无需 chromedriver
"""
import os, time, json, base64, subprocess, urllib.request
from datetime import datetime
from websocket import create_connection

BASE_URL = "http://localhost:8000/app/"
CHROME_PATH = "C:/Program Files/Google/Chrome/Application/chrome.exe"
NOVEL_FILE = "E:/xiaoshuo/贵人.txt"
SCREENSHOT_DIR = "C:/Users/96364/Desktop/test_screenshots"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

results = []
def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")
    results.append(msg)

class CDP:
    def __init__(self, ws_url):
        self._ws = create_connection(ws_url, timeout=30)
        self._id = 0
        self._sid = None

    def _next_id(self):
        self._id += 1
        return self._id

    def _recv(self):
        return json.loads(self._ws.recv())

    def send(self, method, params=None):
        """Send command to the attached target (uses sessionId if attached)"""
        if params is None: params = {}
        msg = {"id": self._next_id(), "method": method, "params": params}
        if self._sid:
            msg["sessionId"] = self._sid
        self._ws.send(json.dumps(msg))
        # Keep reading until we get a response with matching id
        while True:
            resp = self._recv()
            if resp.get("id") == msg["id"]:
                return resp
            # Events (like Target.attachedToTarget) are silently consumed

    def attach_new_page(self):
        """Create a new page tab and attach to it"""
        msg = {"id": self._next_id(), "method": "Target.createTarget",
               "params": {"url": "about:blank"}}
        self._ws.send(json.dumps(msg))
        r = self._recv()
        target_id = r["result"]["targetId"]

        # Attach with flatten=True - response comes as event
        msg = {"id": self._next_id(), "method": "Target.attachToTarget",
               "params": {"targetId": target_id, "flatten": True}}
        self._ws.send(json.dumps(msg))
        # Consume events until we get the response
        while True:
            resp = self._recv()
            if resp.get("id") == msg["id"]:
                # Regular response with sessionId
                self._sid = resp["result"]["sessionId"]
                break
            if resp.get("method") == "Target.attachedToTarget":
                # Event-based response
                self._sid = resp["params"]["sessionId"]
                break
        log(f"  标签页已创建, sessionId={self._sid[:8]}...")
        return target_id

    def navigate(self, url):
        self.send("Page.enable")
        self.send("Page.navigate", {"url": url})
        time.sleep(2)

    def screenshot(self, name):
        r = self.send("Page.captureScreenshot", {"format": "png"})
        path = os.path.join(SCREENSHOT_DIR, f"{name}.png")
        with open(path, "wb") as f:
            f.write(base64.b64decode(r["result"]["data"]))
        log(f"  [截图] {name}.png")

    def click(self, selector):
        r = self.send("Runtime.evaluate", {
            "expression": f"""
                (()=>{{ const e=document.querySelector({json.dumps(selector)});
                if(e){{ e.click(); return 'ok' }} return 'nf' }})()"""})
        return r.get("result", {}).get("result", {}).get("value")

    def fill(self, selector, value):
        v = json.dumps(value)
        self.send("Runtime.evaluate", {
            "expression": f"""
                const e=document.querySelector({json.dumps(selector)});
                if(e){{ e.value={v}; e.dispatchEvent(new Event('input',{{bubbles:true}}));
                e.dispatchEvent(new Event('change',{{bubbles:true}})); }}"""})

    def text(self, selector):
        r = self.send("Runtime.evaluate", {
            "expression": f"""(()=>{{ const e=document.querySelector({json.dumps(selector)});
                return e ? e.textContent.trim().substring(0,200) : '' }})()"""})
        return r.get("result", {}).get("result", {}).get("value", "")

    def texts(self, selector):
        r = self.send("Runtime.evaluate", {
            "expression": f"""JSON.stringify(Array.from(document.querySelectorAll(
                {json.dumps(selector)})).map(e=>e.textContent.trim()))"""})
        return json.loads(r.get("result", {}).get("result", {}).get("value", "[]"))

    def eval(self, js):
        r = self.send("Runtime.evaluate", {"expression": js})
        return r.get("result", {}).get("result", {}).get("value")

    def wait_selector(self, selector, timeout=10):
        deadline = time.time() + timeout
        while time.time() < deadline:
            v = self.eval(f"document.querySelector({json.dumps(selector)}) !== null")
            if v: return True
            time.sleep(0.3)
        return False

    def close(self):
        self._ws.close()


def run():
    log("启动 Chrome...")
    chrome = subprocess.Popen(
        [CHROME_PATH, "--remote-debugging-port=9222",
         "--remote-allow-origins=*",
         "--no-first-run", "--no-default-browser-check",
         "--disable-extensions",
         "--user-data-dir=C:/Users/96364/Desktop/test_screenshots/_chrome_profile"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)

    try:
        # Get WebSocket URL
        log("获取 CDP WebSocket URL...")
        resp = urllib.request.urlopen("http://127.0.0.1:9222/json/version")
        ws_url = json.loads(resp.read())["webSocketDebuggerUrl"]
        log(f"  WS URL: {ws_url}")

        cdp = CDP(ws_url)
        cdp.attach_new_page()

        # === 首页 ===
        log(f"\n导航至 {BASE_URL}")
        cdp.navigate(BASE_URL)
        time.sleep(1)
        cdp.screenshot("00_首页")

        # === 读小说 ===
        with open(NOVEL_FILE, "r", encoding="utf-8") as f:
            novel = f.read(3000)

        # ============================
        # 节点1: 选文导入
        # ============================
        log("\n=== 节点1: 选文导入 ===")
        cdp.fill("#sourceText", novel)
        log(f"  已填入《贵人》前 {len(novel)} 字")
        cdp.click("#btnAdvance1")
        log("  点击「已导入，开始精读」")
        time.sleep(3)
        cdp.screenshot("01_精读完成")

        # ============================
        # 节点2: 深度精读
        # ============================
        log("\n=== 节点2: AI深度精读 ===")
        cdp.wait_selector("#btnAdvance2", 5)
        s = cdp.text(".card p")
        log(f"  摘要: {s[:50]}...")
        hooks = cdp.texts(".hook-tag")
        log(f"  钩子: {len(hooks)} 个")
        cdp.screenshot("02_深度精读")
        cdp.click("#btnAdvance2")
        log("  点击「确认，进入拆解」")
        time.sleep(3)
        cdp.screenshot("03_拆解完成")

        # ============================
        # 节点3: 分层拆解
        # ============================
        log("\n=== 节点3: 分层拆解 ===")
        time.sleep(1)
        pl = cdp.texts(".list-card:first-child li")
        log(f"  通用逻辑: {len(pl)} 条")
        for t in pl[:3]:
            log(f"    - {t[:40]}...")
        se = cdp.texts(".list-card:last-child li")
        log(f"  专属桥段: {len(se)} 条")
        cdp.screenshot("04_分层拆解")
        cdp.eval("document.querySelector('.card + div .btn-primary')?.click()")
        log("  进入灵气筛选...")
        time.sleep(1)
        cdp.screenshot("05_灵气筛选")

        # ============================
        # 节点4: 灵气筛选
        # ============================
        log("\n=== 节点4: 灵气筛选 ===")
        has_strip = cdp.eval(
            "document.querySelector('[onclick*=\"runStripTest\"]') !== null")
        if has_strip:
            cdp.eval("document.querySelector('[onclick*=\"runStripTest\"]')?.click()")
            time.sleep(3)
            cdp.screenshot("06_剥离测试")
        cdp.click("#btnAdvance4")
        log("  点击「筛选完成，生成骨架」")
        time.sleep(3)
        cdp.screenshot("07_骨架生成完成")

        # ============================
        # 节点5: 生成骨架
        # ============================
        log("\n=== 节点5: 生成骨架 ===")
        time.sleep(1)
        sk = cdp.text(".skeleton-text")
        log(f"  文字骨架: {sk[:60]}...")
        cdp.screenshot("08_骨架")
        cdp.eval("""
            document.querySelectorAll('button').forEach(b => {
                if(b.textContent.includes('仿写')) b.click()
            })
        """)
        log("  点击「骨架确认，开始仿写」")
        time.sleep(1)
        cdp.screenshot("09_仿写界面")

        # ============================
        # 节点6: 仿写重构
        # ============================
        log("\n=== 节点6: 仿写重构 ===")
        cdp.fill("#q1", "原文失恋南下打工，改为考研落榜北漂")
        cdp.fill("#q2", "原文为生存挣扎，改为证明自己")
        cdp.fill("#q3", "原文坚持带来成功，改为接受失败也是成长")
        log("  三问自检已填写")
        imp = ("2005年春天，我拖着行李箱站在北京西站出口，身上只剩五百块钱。\n"
               "三个月前考研成绩公布，我以三分之差落榜。女朋友家里嫌我没出息，逼着她跟我分了手。\n"
               "那一刻我站在北京的天桥上，看着车水马龙，不知道该去哪里。\n"
               "但我告诉自己，既然来了，就不能灰溜溜回去。")
        cdp.fill("#editor", imp)
        log(f"  仿写已填写 ({len(imp)}字)")
        cdp.screenshot("10_仿写填写")
        cdp.eval("""
            document.querySelectorAll('button').forEach(b => {
                if(b.textContent.includes('提交校验')) b.click()
            })
        """)
        log("  点击「提交校验」")
        time.sleep(3)
        cdp.screenshot("11_校验中")

        # ============================
        # 节点7: 校验复盘
        # ============================
        log("\n=== 节点7: 校验复盘 ===")
        time.sleep(1)
        v = cdp.text(".verdict-badge")
        log(f"  判定: {v}")
        sims = cdp.eval(
            "JSON.stringify(Array.from(document.querySelectorAll('progress')).map(p=>p.value))")
        log(f"  相似度数值: {sims}")
        cdp.screenshot("12_校验复盘")

        log(f"\n{'='*50}")
        log("全流程可视化测试完成!")
        log(f"截图保存至: {SCREENSHOT_DIR}")

        cdp.close()

    finally:
        chrome.terminate()
        try: chrome.wait(timeout=5)
        except: chrome.kill()

    print(f"\n结果汇总:")
    for r in results:
        print(f"  {r}")

if __name__ == "__main__":
    run()
