"""
safe_edit.py — 安全修改自动化工具

用法:
    python publish/tools/safe_edit.py              # 备份 + 测试
    python publish/tools/safe_edit.py --restore    # 回滚到上个备份
    python publish/tools/safe_edit.py --status     # 查看当前状态
    python publish/tools/safe_edit.py --watch      # 监控模式（每30秒自动检测+测试）

流程:
    1. 自动备份当前所有核心文件
    2. 提示你可以开始修改代码
    3. 修改完成后运行完整测试
    4. 测试通过 ✅ 或 失败 → 提示回滚
"""
import sys
import os
import time
import subprocess
import datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent.parent
BACKUP_TOOL = PROJECT / "publish" / "tools" / "backup.py"
TEST_TOOL = PROJECT / "publish" / "tests" / "run_all.py"

COLOR_GREEN = "\033[92m"
COLOR_RED = "\033[91m"
COLOR_YELLOW = "\033[93m"
COLOR_CYAN = "\033[96m"
COLOR_RESET = "\033[0m"


def print_banner(text):
    print(f"\n{COLOR_CYAN}{'='*50}{COLOR_RESET}")
    print(f"{COLOR_CYAN}{text}{COLOR_RESET}")
    print(f"{COLOR_CYAN}{'='*50}{COLOR_RESET}\n")


def run_cmd(cmd, capture=True):
    """运行命令并返回结果"""
    try:
        result = subprocess.run(cmd, shell=True, capture_output=capture, text=True, cwd=PROJECT)
        return result
    except Exception as e:
        return type("R", (), {"returncode": -1, "stdout": "", "stderr": str(e)})()


def do_backup():
    """创建备份"""
    print_banner("📦 步骤1: 创建代码备份")
    result = run_cmd(f"python {BACKUP_TOOL} backup")
    if result.returncode == 0:
        print(f"{COLOR_GREEN}✅ 备份完成{COLOR_RESET}")
        return True
    else:
        print(f"{COLOR_RED}❌ 备份失败: {result.stderr}{COLOR_RESET}")
        return False


def do_test():
    """运行全部测试"""
    print_banner("🧪 步骤3: 运行全量测试")
    result = run_cmd(f"python {TEST_TOOL}")
    if result.returncode == 0:
        # 提取测试结果行
        for line in result.stdout.split("\n"):
            if "📊" in line or "通过" in line:
                print(f"  {line}")
        print(f"\n{COLOR_GREEN}✅ 全部测试通过{COLOR_RESET}")
        return True
    else:
        for line in result.stdout.split("\n"):
            if "❌" in line or "📊" in line or "失败" in line or "失败详情" in line:
                print(f"  {line}")
        # Also show stderr
        if result.stderr:
            for line in result.stderr.split("\n")[-5:]:
                if line.strip():
                    print(f"  {COLOR_RED}{line}{COLOR_RESET}")
        print(f"\n{COLOR_RED}❌ 测试失败{COLOR_RESET}")
        return False


def do_restore():
    """回滚到最新备份"""
    print_banner("⏪ 回滚到最新备份")
    result = run_cmd(f"python {BACKUP_TOOL} restore latest")
    if result.returncode == 0:
        print(f"{COLOR_GREEN}✅ 回滚完成{COLOR_RESET}")
        return True
    else:
        print(f"{COLOR_RED}❌ 回滚失败{COLOR_RESET}")
        return False


def show_status():
    """显示当前状态"""
    print_banner("📊 当前状态")

    # 显示最新备份
    result = run_cmd(f"python {BACKUP_TOOL} list")
    print(f"\n{result.stdout}")

    # 运行测试
    print(f"\n{COLOR_YELLOW}运行测试中...{COLOR_RESET}")
    test_ok = do_test()

    return test_ok


def watch_mode():
    """监控模式：每30秒检测文件变化并自动测试"""
    import hashlib

    print_banner("👀 监控模式已启动 (每30秒检测)")
    print("  按 Ctrl+C 停止\n")

    files = [
        "publish/server.py",
        "publish/scheduler.py",
        "publish/cookie_manager.py",
        "publish/browser.py",
        "publish/models.py",
        "publish/platforms/fanqie.py",
        "frontend/publish.html",
    ]

    hashes = {}
    for f in files:
        fp = PROJECT / f
        if fp.exists():
            hashes[f] = hashlib.md5(fp.read_bytes()).hexdigest()

    try:
        while True:
            changed = []
            for f in files:
                fp = PROJECT / f
                if fp.exists():
                    h = hashlib.md5(fp.read_bytes()).hexdigest()
                    if f in hashes and hashes[f] != h:
                        changed.append(f)
                    hashes[f] = h

            if changed:
                ts = datetime.datetime.now().strftime("%H:%M:%S")
                print(f"\n{COLOR_YELLOW}[{ts}] 检测到修改: {', '.join(changed)}{COLOR_RESET}")
                do_backup()
                if not do_test():
                    print(f"\n{COLOR_YELLOW}⚠️  测试失败，输入 'r' 回滚，输入 'c' 继续: {COLOR_RESET}", end="")
                    try:
                        cmd = input().strip().lower()
                        if cmd == "r":
                            do_restore()
                        elif cmd == "c":
                            print("  继续监控...")
                    except:
                        pass
                else:
                    print(f"\n{COLOR_GREEN}✅ 一切正常，继续监控...{COLOR_RESET}")

            time.sleep(30)
    except KeyboardInterrupt:
        print(f"\n{COLOR_YELLOW}监控已停止{COLOR_RESET}")


def main():
    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "--restore" or cmd == "-r":
            do_restore()
            return
        elif cmd == "--status" or cmd == "-s":
            show_status()
            return
        elif cmd == "--watch" or cmd == "-w":
            watch_mode()
            return
        elif cmd == "--help" or cmd == "-h":
            print(__doc__)
            return

    # Default: backup → prompt edit → test → offer rollback
    print_banner("🔧 安全修改流程")

    if not do_backup():
        sys.exit(1)

    print(f"\n{COLOR_YELLOW}✏️  现在可以修改代码了")
    print(f"   修改完成后，输入 't' 运行测试")
    print(f"   输入 'r' 回滚到备份")
    print(f"   直接回车退出{COLOR_RESET}\n")

    while True:
        try:
            cmd = input("  操作 (t=测试, r=回滚, q=退出): ").strip().lower()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if cmd == "t":
            ok = do_test()
            if ok:
                print(f"\n{COLOR_GREEN}🎉 全部通过！可以重启服务器了{COLOR_RESET}")
                print(f"   如果后续发现问题: python publish/tools/backup.py restore latest\n")
            else:
                print(f"\n{COLOR_YELLOW}⚠️  要回滚吗？输入 'r' 回滚，其他键跳过{COLOR_RESET}")
            continue

        elif cmd == "r":
            do_restore()
            print(f"\n{COLOR_GREEN}已回滚到备份版本{COLOR_RESET}")
            break

        elif cmd == "q":
            print(f"\n{COLOR_YELLOW}退出{COLOR_RESET}")
            break

    print(f"\n{COLOR_CYAN}💡 提示: 如果后续发现问题，运行 python publish/tools/backup.py restore latest{COLOR_RESET}")


if __name__ == "__main__":
    main()
