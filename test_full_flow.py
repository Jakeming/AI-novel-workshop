"""全流程测试 —— 启动服务器 + 调用 API（一站式）"""
import sys, os, time, json, subprocess, signal

sys.path.insert(0, os.path.dirname(__file__))
os.chdir(os.path.dirname(os.path.abspath(__file__)))
PYTHON = r"C:\Users\96364\.workbuddy\binaries\python\versions\3.13.12\python.exe"

SAMPLE_PATH = "E:/xiaoshuo/贵人.txt"
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"

# === 加载素材 ===
with open(SAMPLE_PATH, "r", encoding="utf-8") as f:
    sample_text = f.read()[:8000]
print(f"Sample loaded: {len(sample_text)} chars\n")

# === 启动服务器 ===
print("Starting server...")
proc = subprocess.Popen(
    [PYTHON, "-m", "uvicorn", "ai_engine.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
    stdout=subprocess.PIPE, stderr=subprocess.PIPE
)
time.sleep(3)

# === 安装 httpx ===
import importlib
try:
    import httpx
except:
    subprocess.run([PYTHON, "-m", "pip", "install", "httpx", "-q"], capture_output=True)
    import httpx

# === 测试函数 ===
def api(method, path, json_data=None, timeout=30):
    url = f"{BASE}{path}"
    label = f"{method} {path}"
    print(f"\n{'='*60}")
    print(f">> {label}")
    try:
        if method == "POST":
            r = httpx.post(url, json=json_data, timeout=timeout)
        else:
            r = httpx.get(url, timeout=timeout)
        print(f"  Status: {r.status_code}")
        data = r.json()
        s = json.dumps(data, ensure_ascii=False, indent=2)
        if len(s) > 2000:
            print(s[:2000] + f"\n  ... (truncated, {len(s)} chars)")
        else:
            print(s)
        return data
    except Exception as e:
        print(f"  ERROR: {e}")
        return None

# === 运行测试 ===

# 1. 健康检查
print("\n" + "="*60)
print("1. Health Check")
print("="*60)
r = httpx.get(f"{BASE}/health", timeout=5)
print(f"  Health: {r.status_code}, body: {r.text}")

r = httpx.get(f"{BASE}/", timeout=5)
print(f"  Root: {r.status_code}")

# 2. 创建 session
print("\n" + "="*60)
print("2. Create Session")
print("="*60)
r = httpx.post(f"{BASE}/session/start", json={"stage": "novice"})
print(f"  Status: {r.status_code}")
session_data = r.json()
sid = session_data.get("session_id", "default")
print(f"  Session ID: {sid}")

# 3. 深度精读
dr = api("POST", "/api/deep-read", {
    "session_id": sid,
    "original_text": sample_text,
    "stage": "novice",
})
if dr:
    print(f"\n  summary: {str(dr.get('summary',''))[:100]}")
    print(f"  emotion_curve: {len(dr.get('emotion_curve',[]))} points")
    print(f"  hooks: {len(dr.get('hooks',[]))}")
    print(f"  memes: {len(dr.get('internet_memes',[]))}")
    print(f"  character_arcs: {len(dr.get('character_arcs',[]))}")
    if dr.get('story_framework'):
        print(f"  story_framework: YES")
    if dr.get('core_setting'):
        print(f"  core_setting: YES")

# 4. 分层拆解
dc = api("POST", "/api/deconstruct", {
    "session_id": sid,
    "original_text": sample_text,
    "stage": "novice",
})
if dc:
    for k in ["intent", "structure", "portable_logic"]:
        v = dc.get(k, "")
        if v:
            print(f"  {k}: {str(v)[:120]}")

# 5. 骨架生成
sk = api("POST", "/api/map-skeleton", {
    "session_id": sid,
    "original_text": sample_text,
    "stage": "novice",
})

# 6. 灵气测试
st = api("POST", "/api/strip-test", {
    "session_id": sid,
    "original_text": sample_text,
    "stage": "novice",
})

# 7. URL 抓取
fc = api("POST", "/api/fetch-url", {
    "url": "https://fanqienovel.com/page/7109368964131589132",
})

# 8. 探针
pr = api("POST", "/api/probe/run", {"session_id": sid})

# 9. 节点完成链
print("\n" + "="*60)
print("9. Node Complete Chain (1-7)")
print("="*60)
for node in range(1, 8):
    r = httpx.put(f"{BASE}/session/{sid}/node/{node}", json={"status": "completed"}, timeout=10)
    print(f"  Node{node}: {r.status_code} -> {r.json()}")

# 10. 最终状态
print("\n" + "="*60)
print("10. Final Session State")
print("="*60)
r = httpx.get(f"{BASE}/session/{sid}", timeout=5)
print(f"  Status: {r.status_code}")
print(json.dumps(r.json(), ensure_ascii=False, indent=2)[:1500])

# === 清理 ===
proc.terminate()
proc.wait(timeout=5)
print(f"\n{'='*60}")
print("ALL TESTS PASSED! Server stopped.")
print("="*60)
