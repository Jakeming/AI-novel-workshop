"""
backup.py — 发布模块备份/回滚工具

用法:
    python publish/tools/backup.py backup          # 创建新的备份
    python publish/tools/backup.py list             # 列出所有备份
    python publish/tools/backup.py restore latest   # 回滚到最新备份
    python publish/tools/backup.py restore <id>     # 回滚到指定备份
    python publish/tools/backup.py diff latest      # 查看与最新备份的差异
"""
import shutil, sys, os, datetime, glob, subprocess
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent.parent
BACKUP_DIR = PROJECT / "backups"

FILES = [
    "publish/server.py",
    "publish/scheduler.py",
    "publish/cookie_manager.py",
    "publish/browser.py",
    "publish/models.py",
    "publish/platforms/fanqie.py",
    "frontend/publish.html",
    "publish/tests/run_all.py",
]


def do_backup():
    ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    dst = BACKUP_DIR / ts
    dst.mkdir(parents=True, exist_ok=True)
    for f in FILES:
        src = PROJECT / f
        if src.exists():
            d = dst / f
            d.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, d)
            print(f"✅ {f}")
    print(f"\n📦 备份完成: {ts}")
    print(f"   目录: {dst}")


def do_list():
    dirs = sorted([d for d in BACKUP_DIR.iterdir() if d.is_dir()], reverse=True)
    if not dirs:
        print("暂无备份")
        return
    print(f"共 {len(dirs)} 个备份:")
    for i, d in enumerate(dirs):
        count = len(list(d.rglob("*.py")) + list(d.rglob("*.html")))
        print(f"  [{i}] {d.name} ({count} 个文件)")


def do_restore(target):
    dirs = sorted([d for d in BACKUP_DIR.iterdir() if d.is_dir()], reverse=True)
    if not dirs:
        print("❌ 没有可恢复的备份")
        return
    if target == "latest":
        src = dirs[0]
    else:
        try:
            idx = int(target)
            src = dirs[idx]
        except (ValueError, IndexError):
            print(f"❌ 无效的备份: {target}")
            return

    print(f"📦 从 {src.name} 恢复...")
    for f in FILES:
        backup_file = src / f
        if backup_file.exists():
            dest = PROJECT / f
            shutil.copy2(backup_file, dest)
            print(f"  ✅ {f}")
    print(f"\n✅ 恢复完成")


def do_diff(target):
    dirs = sorted([d for d in BACKUP_DIR.iterdir() if d.is_dir()], reverse=True)
    if not dirs:
        print("❌ 没有备份可比较")
        return
    src = dirs[0] if target == "latest" else dirs[int(target)]
    for f in FILES:
        backup_file = src / f
        current = PROJECT / f
        if backup_file.exists() and current.exists():
            result = subprocess.run(
                ["diff", "-u", str(backup_file), str(current)],
                capture_output=True, text=True
            )
            if result.stdout:
                print(f"\n=== {f} ===")
                print(result.stdout[:2000])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == "backup":
        do_backup()
    elif cmd == "list":
        do_list()
    elif cmd == "restore":
        do_restore(sys.argv[2] if len(sys.argv) > 2 else "latest")
    elif cmd == "diff":
        do_diff(sys.argv[2] if len(sys.argv) > 2 else "latest")
    else:
        print(f"未知命令: {cmd}")
