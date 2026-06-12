"""
全流程可视化自动测试脚本
使用 Selenium 控制 Chrome 浏览器, 逐节点走完 7 节点工作流并截图
"""
import os, time, json, sys
from datetime import datetime
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.service import Service

# === 配置 ===
BASE_URL = "http://localhost:8000/app/"
NOVEL_FILE = "E:/xiaoshuo/贵人.txt"
SCREENSHOT_DIR = "C:/Users/96364/Desktop/test_screenshots"
CHROME_PATH = "C:/Program Files/Google/Chrome/Application/chrome.exe"
CHROMEDRIVER_PATH = "D:/Program/chromedriver-win64/chromedriver.exe"
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

results = []
def log(msg):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"[{ts}] {msg}")
    results.append(msg)

def ss(driver, name):
    path = os.path.join(SCREENSHOT_DIR, f"{name}.png")
    driver.save_screenshot(path)
    log(f"  截图保存: {name}.png")

# === 启动浏览器 ===
log("启动 Chrome 浏览器...")
options = webdriver.ChromeOptions()
options.add_argument("--start-maximized")
options.binary_location = CHROME_PATH

driver = webdriver.Chrome(service=Service(CHROMEDRIVER_PATH), options=options)
wait = WebDriverWait(driver, 10)

try:
    # === 打开页面 ===
    log(f"导航到 {BASE_URL}")
    driver.get(BASE_URL)
    time.sleep(2)
    ss(driver, "00_首页")

    # ============================
    # 节点1: 选文导入
    # ============================
    log("\n=== 节点1: 选文导入 ===")

    # 读取小说文件前3000字
    with open(NOVEL_FILE, "r", encoding="utf-8") as f:
        novel_text = f.read(3000)

    # 清空默认示例文本，填入《贵人》内容
    textarea = wait.until(EC.presence_of_element_located((By.ID, "sourceText")))
    textarea.clear()
    textarea.send_keys(novel_text)
    time.sleep(0.5)
    ss(driver, "01_填入文本")

    # 点击"已导入，开始精读"
    btn = driver.find_element(By.ID, "btnAdvance1")
    btn.click()
    log("  点击「已导入，开始精读」...")

    # 等待精读完成(按钮重新变为可用表示进度完成)
    time.sleep(3)
    ss(driver, "02_精读完成")

    # ============================
    # 节点2: AI深度精读
    # ============================
    log("\n=== 节点2: AI深度精读 ===")
    wait.until(EC.presence_of_element_located((By.ID, "btnAdvance2")))
    time.sleep(1)

    # 验证摘要存在
    summary_el = driver.find_element(By.CSS_SELECTOR, ".card p")
    summary_text = summary_el.text
    log(f"  摘要: {summary_text[:50]}...")

    # 验证情绪曲线图表
    canvas = driver.find_element(By.ID, "emotionChart")
    log(f"  情绪曲线图: {'已渲染' if canvas else '未找到'}")

    # 验证钩子标签
    hook_tags = driver.find_elements(By.CSS_SELECTOR, ".hook-tag")
    log(f"  钩子标签: {len(hook_tags)} 个")

    ss(driver, "03_深度精读")

    # 点击"确认，进入拆解"
    btn = driver.find_element(By.ID, "btnAdvance2")
    btn.click()
    log("  点击「确认，进入拆解」...")
    time.sleep(3)
    ss(driver, "04_拆解完成")

    # ============================
    # 节点3: 分层拆解
    # ============================
    log("\n=== 节点3: 分层拆解 ===")
    time.sleep(1)

    # 验证通用逻辑列表
    portable_items = driver.find_elements(By.CSS_SELECTOR, ".list-card:first-child li")
    log(f"  通用逻辑: {len(portable_items)} 条")
    for item in portable_items[:3]:
        log(f"    - {item.text[:40]}...")

    specific_items = driver.find_elements(By.CSS_SELECTOR, ".list-card:last-child li")
    log(f"  专属桥段: {len(specific_items)} 条")

    ss(driver, "05_分层拆解")

    # 点击"确认，进入灵气筛选"
    btn = driver.find_element(By.XPATH, "//button[contains(text(),'灵气筛选')]")
    btn.click()
    log("  点击「确认，进入灵气筛选」...")
    time.sleep(1)
    ss(driver, "06_灵气筛选")

    # ============================
    # 节点4: 灵气筛选
    # ============================
    log("\n=== 节点4: 灵气筛选 ===")

    # 点击第一个"情境剥离测试"按钮
    strip_btns = driver.find_elements(By.XPATH, "//button[contains(text(),'情境剥离测试')]")
    if strip_btns:
        strip_btns[0].click()
        log("  点击第1个「情境剥离测试」...")
        time.sleep(3)
        ss(driver, "07_剥离测试结果")

    # 点击"筛选完成，生成骨架"
    btn = driver.find_element(By.ID, "btnAdvance4")
    btn.click()
    log("  点击「筛选完成，生成骨架」...")
    time.sleep(3)
    ss(driver, "08_骨架生成完成")

    # ============================
    # 节点5: 生成骨架
    # ============================
    log("\n=== 节点5: 生成骨架 ===")
    time.sleep(1)

    skeleton_text = driver.find_element(By.CSS_SELECTOR, ".skeleton-text")
    log(f"  文字骨架: {skeleton_text.text[:60]}...")

    mermaid = driver.find_element(By.CSS_SELECTOR, ".mermaid-placeholder")
    log(f"  Mermaid流程图: {'已显示' if mermaid.text else '空'}")

    ss(driver, "09_骨架")

    # 点击"骨架确认，开始仿写"
    btn = driver.find_element(By.XPATH, "//button[contains(text(),'仿写')]")
    btn.click()
    log("  点击「骨架确认，开始仿写」...")
    time.sleep(1)
    ss(driver, "10_仿写界面")

    # ============================
    # 节点6: 仿写重构
    # ============================
    log("\n=== 节点6: 仿写重构 ===")

    # 填写三问自检
    q1 = driver.find_element(By.ID, "q1")
    q1.send_keys("原文是失恋后南下打工，我改为考研落榜后北漂")

    q2 = driver.find_element(By.ID, "q2")
    q2.send_keys("原文主角为生存挣扎，我主角为证明自己")

    q3 = driver.find_element(By.ID, "q3")
    q3.send_keys("原文是坚持带来事业成功，我改为接受失败也是一种成长")
    log("  三问自检已填写")

    # 填写仿写内容
    editor = driver.find_element(By.ID, "editor")
    imitation_text = """2005年春天，我拖着行李箱站在北京西站出口，身上只剩五百块钱。
三个月前考研成绩公布，我以三分之差落榜。女朋友家里嫌我没出息，逼着她跟我分了手。
那一刻我站在北京的天桥上，看着车水马龙，不知道该去哪里。
但我告诉自己，既然来了，就不能灰溜溜回去。就算从最底层干起，我也要在这座城市站稳脚跟。"""
    editor.send_keys(imitation_text)
    log(f"  仿写内容已填写 ({len(imitation_text)} 字)")

    ss(driver, "11_仿写填写")

    # 提交校验
    btn = driver.find_element(By.XPATH, "//button[contains(text(),'提交校验')]")
    btn.click()
    log("  点击「提交校验」...")
    time.sleep(3)
    ss(driver, "12_校验结果")

    # ============================
    # 节点7: 校验复盘
    # ============================
    log("\n=== 节点7: 校验复盘 ===")
    time.sleep(1)

    # 获取判定结果
    verdict_badge = driver.find_element(By.CSS_SELECTOR, ".verdict-badge")
    log(f"  判定结果: {verdict_badge.text}")

    # 验证雷达图
    radar = driver.find_element(By.ID, "radarChart")
    log(f"  雷达图: {'已渲染' if radar else '未找到'}")

    # 读取相似度数据
    progress_bars = driver.find_elements(By.CSS_SELECTOR, "progress")
    if progress_bars:
        vals = [p.get_attribute("value") for p in progress_bars]
        log(f"  三维相似度: {vals}")

    ss(driver, "13_校验复盘")

    # ============================
    # 完成
    # ============================
    log("\n" + "="*50)
    log("🎉 全流程可视化测试完成!")
    log(f"截图目录: {SCREENSHOT_DIR}")

except Exception as e:
    log(f"\n❌ 测试失败: {e}")
    import traceback
    traceback.print_exc()
    ss(driver, "99_错误状态")

finally:
    # 等待 3 秒后关闭
    time.sleep(3)
    driver.quit()

# 输出结果汇总
print("\n" + "="*50)
print("测试结果汇总:")
for r in results:
    print(f"  {r}")
