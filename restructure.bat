@echo off
chcp 65001 >nul
echo ========================================
echo Deconstruct Studio 项目结构重组脚本
echo ========================================
echo.
echo [警告] 此脚本将移动文件，请确保已备份到 Git 分支！
echo.
pause

echo.
echo [1/6] 创建新目录...
if not exist "scripts" mkdir scripts
if not exist "test-results" mkdir test-results
if not exist "database" mkdir database
if not exist "references" mkdir references
echo ✓ 目录创建完成

echo.
echo [2/6] 移动测试脚本到 scripts/...
move auto_test.py scripts\ >nul 2>&1 && echo ✓ auto_test.py
move auto_test_cdp.py scripts\ >nul 2>&1 && echo ✓ auto_test_cdp.py
move auto_test_v2.py scripts\ >nul 2>&1 && echo ✓ auto_test_v2.py
move auto_test_v3.py scripts\ >nul 2>&1 && echo ✓ auto_test_v3.py
move frontend_e2e_test.py scripts\ >nul 2>&1 && echo ✓ frontend_e2e_test.py
move test_api_flow.py scripts\ >nul 2>&1 && echo ✓ test_api_flow.py
move test_chapter_chunking.py scripts\ >nul 2>&1 && echo ✓ test_chapter_chunking.py
move test_deconstruct_guiren.py scripts\ >nul 2>&1 && echo ✓ test_deconstruct_guiren.py
move test_full_flow.py scripts\ >nul 2>&1 && echo ✓ test_full_flow.py
move generate_test_report.py scripts\ >nul 2>&1 && echo ✓ generate_test_report.py

echo.
echo [3/6] 移动测试结果到 test-results/...
move chunk_strategy_comparison.json test-results\ >nul 2>&1 && echo ✓ chunk_strategy_comparison.json
move chunk_test_10per.json test-results\ >nul 2>&1 && echo ✓ chunk_test_10per.json
move test_result_guiren.json test-results\ >nul 2>&1 && echo ✓ test_result_guiren.json
move test_report_final.html test-results\ >nul 2>&1 && echo ✓ test_report_final.html
move test_report_guiren.txt test-results\ >nul 2>&1 && echo ✓ test_report_guiren.txt

echo.
echo [4/6] 移动数据库文件到 database/...
move deconstruct_dev.db database\ >nul 2>&1 && echo ✓ deconstruct_dev.db
move deconstruct_dev.db-shm database\ >nul 2>&1 && echo ✓ deconstruct_dev.db-shm
move deconstruct_dev.db-wal database\ >nul 2>&1 && echo ✓ deconstruct_dev.db-wal
move test_mvp.db database\ >nul 2>&1 && echo ✓ test_mvp.db
move test_mvp2.db-shm database\ >nul 2>&1 && echo ✓ test_mvp2.db-shm
move test_mvp2.db-wal database\ >nul 2>&1 && echo ✓ test_mvp2.db-wal
move test_debug.db database\ >nul 2>&1 && echo ✓ test_debug.db

echo.
echo [5/6] 移动参考资料到 references/...
move "拆文.md" references\ >nul 2>&1 && echo ✓ 拆文.md
move "Deconstruct Studio项目文档.md" references\ >nul 2>&1 && echo ✓ Deconstruct Studio项目文档.md
move "拆文工坊产品与架构设计方案.md" references\ >nul 2>&1 && echo ✓ 拆文工坊产品与架构设计方案.md

echo.
echo [6/6] 清理空目录和临时文件...
if exist "__pycache__" rmdir /s /q __pycache__ 2>nul
if exist ".pytest_cache" rmdir /s /q .pytest_cache 2>nul
echo ✓ 清理完成

echo.
echo ========================================
echo 重组完成！
echo ========================================
echo.
echo 新结构：
echo   scripts/          - 测试脚本
echo   test-results/     - 测试结果
echo   database/         - 数据库文件
echo   references/       - 参考资料
echo.
echo 下一步：
echo   1. 检查 git status 确认文件移动
echo   2. 提交更改：git add . ^&^& git commit -m "refactor: restructure project layout"
echo   3. 如有问题，可回滚：git checkout backup-before-restructure
echo.
pause
