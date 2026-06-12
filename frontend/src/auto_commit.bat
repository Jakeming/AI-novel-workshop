@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

echo ========================================
echo 智能 Git 自动提交工具
echo ========================================
echo.

REM 检查是否在 Git 仓库中
if not exist ".git" (
    echo ❌ 错误：当前目录不是 Git 仓库
    pause
    exit /b 1
)

REM 获取当前时间
for /f "tokens=2 delims==" %%I in ('wmic os get localdatetime /value') do set datetime=%%I
set YEAR=%datetime:~0,4%
set MONTH=%datetime:~4,2%
set DAY=%datetime:~6,2%
set HOUR=%datetime:~8,2%
set MINUTE=%datetime:~10,2%
set TIMESTAMP=%YEAR%-%MONTH%-%DAY% %HOUR%:%MINUTE%

echo [1/6] 检查 Git 状态...
git status --short > temp_status.txt
set /p STATUS=<temp_status.txt
del temp_status.txt

if "%STATUS%"=="" (
    echo ✓ 没有需要提交的更改
    pause
    exit /b 0
)

echo ✓ 检测到更改
echo.

echo [2/6] 分析改动类型...
set MODIFIED_FILES=0
set ADDED_FILES=0
set DELETED_FILES=0
set RENAMED_FILES=0

for /f "tokens=1" %%A in ('git status --short') do (
    if "%%A"=="M" set /a MODIFIED_FILES+=1
    if "%%A"=="A" set /a ADDED_FILES+=1
    if "%%A"=="D" set /a DELETED_FILES+=1
    if "%%A"=="R" set /a RENAMED_FILES+=1
)

echo   - 修改的文件: %MODIFIED_FILES%
echo   - 新增的文件: %ADDED_FILES%
echo   - 删除的文件: %DELETED_FILES%
echo   - 重命名的文件: %RENAMED_FILES%
echo.

echo [3/6] 收集提交信息...
echo.
echo 请选择改动类型（输入数字）：
echo   1. ✨ 新功能 (feat)
echo   2. 🐛 Bug 修复 (fix)
echo   3. 📝 文档更新 (docs)
echo   4. 💄 样式调整 (style)
echo   5. ♻️  代码重构 (refactor)
echo   6. ⚡ 性能优化 (perf)
echo   7. ✅ 测试相关 (test)
echo   8. 🔧 构建/工具 (build/chore)
echo   9. 🚀 部署相关 (deploy)
echo.
set /p CHANGE_TYPE=请输入选项 (1-9): 

if "%CHANGE_TYPE%"=="1" set TYPE_PREFIX=feat
if "%CHANGE_TYPE%"=="2" set TYPE_PREFIX=fix
if "%CHANGE_TYPE%"=="3" set TYPE_PREFIX=docs
if "%CHANGE_TYPE%"=="4" set TYPE_PREFIX=style
if "%CHANGE_TYPE%"=="5" set TYPE_PREFIX=refactor
if "%CHANGE_TYPE%"=="6" set TYPE_PREFIX=perf
if "%CHANGE_TYPE%"=="7" set TYPE_PREFIX=test
if "%CHANGE_TYPE%"=="8" set TYPE_PREFIX=chore
if "%CHANGE_TYPE%"=="9" set TYPE_PREFIX=deploy

if "%TYPE_PREFIX%"=="" (
    echo ❌ 无效选项，使用默认类型 chore
    set TYPE_PREFIX=chore
)

echo.
set /p SHORT_DESC=简短描述（一句话概括改动）: 

if "!SHORT_DESC!"=="" (
    echo ❌ 描述不能为空
    pause
    exit /b 1
)

echo.
echo 解决的问题/Bug/需求（可选，直接回车跳过）：
set /p ISSUE_DESC=

echo.
echo 关键技术细节（可选，直接回车跳过）：
set /p TECH_DETAILS=

echo.
echo [4/6] 生成提交信息...

REM 构建提交消息
set COMMIT_MSG=!TYPE_PREFIX!: !SHORT_DESC!

if not "!ISSUE_DESC!"=="" (
    set COMMIT_MSG=!COMMIT_MSG!
    
    set COMMIT_MSG=!COMMIT_MSG!
    set COMMIT_MSG=!COMMIT_MSG!解决: !ISSUE_DESC!
)

if not "!TECH_DETAILS!"=="" (
    set COMMIT_MSG=!COMMIT_MSG!
    
    set COMMIT_MSG=!COMMIT_MSG!技术细节: !TECH_DETAILS!
)

set COMMIT_MSG=!COMMIT_MSG!
set COMMIT_MSG=!COMMIT_MSG!时间: !TIMESTAMP!

echo.
echo 预览提交信息：
echo ────────────────────────────────────────
echo !COMMIT_MSG!
echo ────────────────────────────────────────
echo.

set /p CONFIRM=确认提交？(Y/N): 
if /i not "!CONFIRM!"=="Y" (
    echo ❌ 已取消提交
    pause
    exit /b 0
)

echo.
echo [5/6] 添加文件到暂存区...
git add .

echo.
echo [6/6] 执行提交...
echo !COMMIT_MSG! | git commit -F -

if %errorlevel% equ 0 (
    echo.
    echo ========================================
    echo ✅ 提交成功！
    echo ========================================
    echo.
    echo 提交哈希: 
    git log -1 --format="%%h"
    echo.
    echo 查看最近提交:
    git log -1 --stat
) else (
    echo.
    echo ❌ 提交失败
)

pause
