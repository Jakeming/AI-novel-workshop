"""测试拆文后端 API 流程 —— 使用小说素材"""
import sys, os, time, json, httpx, asyncio

sys.path.insert(0, os.path.dirname(__file__))

BASE = "http://127.0.0.1:8000"
SAMPLE_PATH = "E:/xiaoshuo/贵人.txt"

def load_sample(max_chars=8000):
    with open(SAMPLE_PATH, "r", encoding="utf-8") as f:
        return f.read()[:max_chars]

async def call(client, name, method, path, payload):
    print(f"\n{'='*60}")
    print(f"[{name}] {method} {path}")
    print(f"{'='*60}")
    try:
        if method == "POST":
            r = await client.post(path, json=payload, timeout=90)
        else:
            r = await client.get(path, timeout=90)
        print(f"状态码: {r.status_code}")
        data = r.json()
        # 截断过长输出
        s = json.dumps(data, ensure_ascii=False, indent=2)
        if len(s) > 2000:
            print(s[:2000] + "\n... (截断，共 " + str(len(s)) + " 字符)")
        else:
            print(s)
        return data
    except Exception as e:
        print(f"错误: {e}")
        return None

async def main():
    text = load_sample(8000)
    print(f"已加载文本片段: {len(text)} 字符\n")

    async with httpx.AsyncClient(base_url=BASE) as client:
        # 1. 检查服务器健康
        print("--- 1. 服务器健康检查 ---")
        try:
            r = await client.get("/", timeout=5)
            print(f"GET / → {r.status_code}")
        except Exception as e:
            print(f"服务器未启动! {e}")
            return

        # 2. 创建 session
        print("\n--- 2. 创建 session ---")
        r = await client.post("/api/sessions", json={"stage": "novice"})
        session = r.json()
        print(f"Session ID: {session.get('session_id', 'N/A')}")
        sid = session.get("session_id", "default")

        # 3. 深度精读
        print("\n--- 3. 深度精读 (deep_read) ---")
        dr = await call(client, "深度精读", "POST", "/api/deep-read", {
            "session_id": sid,
            "original_text": text,
            "stage": "novice",
        })
        if dr:
            summary = dr.get("summary", "")
            ec = dr.get("emotion_curve", [])
            hooks = dr.get("hooks", [])
            pf = dr.get("paragraph_functions", [])
            print(f"\n摘要: {summary[:100]}..." if summary else "摘要: (空)")
            print(f"情绪曲线点数: {len(ec)}")
            print(f"钩子数: {len(hooks)}")
            print(f"段落功能数: {len(pf)}")
            # 网文专项字段
            for key in ["internet_memes", "story_framework", "character_arcs", "core_setting", "opening_hook", "commercial_rhythm"]:
                val = dr.get(key)
                if val:
                    print(f"{key}: {json.dumps(val, ensure_ascii=False)[:120]}")

        # 4. 分层拆解
        print("\n--- 4. 分层拆解 (deconstruct) ---")
        dc = await call(client, "分层拆解", "POST", "/api/deconstruct", {
            "session_id": sid,
            "original_text": text,
            "stage": "novice",
        })
        if dc:
            for key in ["intent", "structure", "plot", "language", "portable_logic", "specific_elements"]:
                val = dc.get(key)
                if val:
                    print(f"{key}: {json.dumps(val, ensure_ascii=False)[:150]}")

        # 5. 骨架生成
        print("\n--- 5. 骨架生成 (map_skeleton) ---")
        sk = await call(client, "骨架生成", "POST", "/api/map-skeleton", {
            "session_id": sid,
            "original_text": text,
            "stage": "novice",
        })

        # 6. 灵气测试
        print("\n--- 6. 灵气测试 (strip_test) ---")
        st = await call(client, "灵气测试", "POST", "/api/strip-test", {
            "session_id": sid,
            "original_text": text,
            "stage": "novice",
        })

        # 7. 取 url
        print("\n--- 7. 取 url ---")
        await call(client, "取URL", "POST", "/api/fetch-url", {
            "url": "https://fanqienovel.com/page/7109368964131589132",
        })

        # 8. 运行探针
        print("\n--- 8. 运行探针 ---")
        await call(client, "运行探针", "POST", "/api/probe/run", {
            "session_id": sid,
        })

        # 9. 完整节点操作链
        print("\n--- 9. 节点完成操作 ---")
        for node in [1, 2, 3, 4, 5, 6, 7]:
            r = await client.put(f"/api/sessions/{sid}/nodes/{node}", json={"status": "completed"})
            print(f"  节点 {node}: {r.status_code}")

        # 10. 最终 session 状态
        print("\n--- 10. 最终 session 状态 ---")
        r = await client.get(f"/api/sessions/{sid}")
        print(json.dumps(r.json(), ensure_ascii=False, indent=2)[:800])

    print("\n\n✅ API 流程测试完成!")

asyncio.run(main())
