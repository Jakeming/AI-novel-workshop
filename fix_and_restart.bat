@echo off
chcp 65001 >nul
echo ========================================
echo Deconstruct Studio 一键修复脚本
echo ========================================
echo.
echo [修复内容]
echo   1. Chart.js 加载问题
echo   2. 启用浏览器 AI 模式
echo   3. 前端 API 配置注入
echo   4. 重新构建前端
echo   5. 重启服务
echo.
pause

echo.
echo [1/5] 修复 Chart.js 加载问题...
set "INDEX_FILE=E:\AI小说\frontend\index.html"

REM 备份原文件
copy "%INDEX_FILE%" "%INDEX_FILE%.bak" >nul 2>&1

REM 使用 PowerShell 替换 Chart.js 引入行
powershell -Command "(Get-Content '%INDEX_FILE%' -Raw) -replace '<script src=\"https://cdn.jsdelivr.net/npm/chart.js@4.5.0/dist/chart.umd.js\" defer></script>', '<script src=\"https://cdn.jsdelivr.net/npm/chart.js@4.5.0/dist/chart.umd.js\"></script><script>window.addEventListener(''load'', function() { if (typeof Chart === ''undefined'') { console.warn(''⚠️ Chart.js 加载失败''); } else { console.log(''✅ Chart.js 加载成功''); } });</script>' | Set-Content '%INDEX_FILE%'"

if %errorlevel% equ 0 (
    echo ✓ Chart.js 加载修复完成
) else (
    echo ✗ Chart.js 加载修复失败，请手动修改
)

echo.
echo [2/5] 启用浏览器 AI 模式...
set "BAT_FILE=E:\AI小说\ai_engine\start_server.bat"

REM 备份原文件
copy "%BAT_FILE%" "%BAT_FILE%.bak" >nul 2>&1

REM 添加浏览器 AI 配置
(
echo @echo off
echo set LLM_API_KEY=sk-9465dc0350d04939b0e1e8c836cad26a
echo set LLM_BASE_URL=https://api.deepseek.com/v1
echo set LLM_MODEL=deepseek-chat
echo set LLM_JSON_MODE=0
echo set OPENAI_API_KEY=sk-9465dc0350d04939b0e1e8c836cad26a
echo.
echo REM 启用浏览器 AI 模式（无 API Key 时使用）
echo set LLM_MODE=browser
echo set FREE_AI_SITE=deepseek
echo.
echo python E:\AI小说\ai_engine\server.py
) > "%BAT_FILE%"

echo ✓ 浏览器 AI 模式已启用

echo.
echo [3/5] 更新前端 API 配置注入...
set "API_FILE=E:\AI小说\frontend\src\api.ts"

REM 备份原文件
copy "%API_FILE%" "%API_FILE%.bak" >nul 2>&1

REM 使用 PowerShell 在 API 对象前插入 _getLlmConfig 函数
powershell -Command "$content = Get-Content '%API_FILE%' -Raw; $insert = @'\n\n/** Get LLM config from window settings (if user configured in UI) */\nfunction _getLlmConfig(): Record<string, unknown> {\n  const settings = (window as any).__llmSettings;\n  if (!settings || !settings.api_key) return {};\n  return {\n    api_key: settings.api_key,\n    base_url: settings.base_url || \"https://api.openai.com/v1\",\n    model: settings.model || \"gpt-4\",\n    mode: settings.mode || \"api\",  // 'api' | 'browser' | 'fallback'\n  };\n}\n'@; $newContent = $content -replace '(export const API = \{)', ($insert + '\n$1'); Set-Content '%API_FILE%' $newContent -NoNewline"

REM 为每个 API 方法添加 llm_config 参数
powershell -Command "$content = Get-Content '%API_FILE%' -Raw; $content = $content -replace '(original_text: text,\s+stage,)\s+\} satisfies DeepReadRequest\);', '$1\n      llm_config: _getLlmConfig(),\n    });'; $content = $content -replace '(original_text: text,\s+stage,)\s+\} satisfies DeconstructRequest\);', '$1\n      llm_config: _getLlmConfig(),\n    });'; $content = $content -replace '(specific_element: element,)\s+\} satisfies StripTestRequest\);', '$1\n      llm_config: _getLlmConfig(),\n    });'; $content = $content -replace '(user_answers: answers,)\s+\} satisfies MapSkeletonRequest\);', '$1\n      llm_config: _getLlmConfig(),\n    });'; Set-Content '%API_FILE%' $content -NoNewline"

echo ✓ 前端 API 配置注入完成

echo.
echo [4/5] 重新构建前端...
cd /d E:\AI小说\frontend
call npm run build
if %errorlevel% equ 0 (
    echo ✓ 前端构建成功
) else (
    echo ✗ 前端构建失败，请先运行 npm install
    pause
    exit /b 1
)

echo.
echo [5/5] 停止旧服务并重启...

REM 查找并杀死占用 8000 端口的进程
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8000') do (
    taskkill /F /PID %%a >nul 2>&1
    echo ✓ 已停止旧服务 (PID: %%a)
)

timeout /t 2 /nobreak >nul

echo.
echo 启动新服务...
cd /d E:\AI小说\ai_engine
start "" cmd /k "title Deconstruct Studio AI Engine && start_server.bat"

echo.
echo ========================================
echo 修复完成！
echo ========================================
echo.
echo 下一步操作：
echo   1. 等待服务启动（约 5-10 秒）
echo   2. 打开浏览器访问 http://localhost:8000/app
echo   3. 点击顶部 ⚙️ API 按钮
echo   4. 选择 LLM 模式：浏览器自动化（免费）
echo   5. 选择免费 AI 站点：DeepSeek
echo   6. 保存设置
echo   7. 输入测试文本，开始精读
echo.
echo 如果仍有问题，可以恢复备份：
echo   copy "%INDEX_FILE%.bak" "%INDEX_FILE%"
echo   copy "%BAT_FILE%.bak" "%BAT_FILE%"
echo   copy "%API_FILE%.bak" "%API_FILE%"
echo.
pause
