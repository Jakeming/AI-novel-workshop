"""
tests/conftest.py — 测试配置
"""
import sys
from pathlib import Path

# 将项目根目录加入 sys.path，确保 publish 模块可导入
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
